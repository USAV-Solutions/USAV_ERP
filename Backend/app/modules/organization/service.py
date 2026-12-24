"""Service layer for Organization, Department, Dynamic RBAC, and Module Registry."""
import re
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.organization import (
    Department,
    ModuleConfig,
    Organization,
    Permission,
    Role,
    RolePermission,
)
from app.models.user import User, UserRole
from app.modules.organization.module_registry import (
    DEFAULT_DEPARTMENTS,
    LEGACY_ROLE_PERMISSIONS,
    MODULE_BY_KEY,
    MODULE_REGISTRY,
)


def slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.strip().lower()).strip("-")
    return slug or "item"


async def ensure_default_org_seeded(db: AsyncSession) -> Organization:
    """
    Idempotently ensure the default organization, canonical permissions,
    default departments, system roles, and module configs exist.
    """
    stmt = select(Organization).where(Organization.slug == "usav-solutions")
    org = (await db.execute(stmt)).scalar_one_or_none()
    if org is None:
        org = Organization(
            name="USAV Solutions",
            slug="usav-solutions",
            industry="E-Commerce & Electronics Refurbishment",
            settings_json={"brand_primary": "#1A3E93"},
            onboarding_completed=True,
        )
        db.add(org)
        await db.flush()

    # 1. Seed canonical permissions
    existing_perms = {
        p.key: p for p in (await db.execute(select(Permission))).scalars().all()
    }
    for mod in MODULE_REGISTRY:
        for spec in mod.permissions:
            if spec.key not in existing_perms:
                perm = Permission(key=spec.key, module_key=mod.key, description=spec.description)
                db.add(perm)
                existing_perms[spec.key] = perm
    await db.flush()

    # 2. Seed default departments
    existing_depts = {
        d.slug: d
        for d in (
            await db.execute(select(Department).where(Department.organization_id == org.id))
        )
        .scalars()
        .all()
    }
    for dept_spec in DEFAULT_DEPARTMENTS:
        if dept_spec["slug"] not in existing_depts:
            dept = Department(
                organization_id=org.id,
                name=dept_spec["name"],
                slug=dept_spec["slug"],
                description=dept_spec["description"],
                is_active=True,
            )
            db.add(dept)
            existing_depts[dept_spec["slug"]] = dept
    await db.flush()

    # 3. Seed system roles mapped to legacy UserRole values
    existing_roles = {
        r.slug: r
        for r in (
            await db.execute(select(Role).where(Role.organization_id == org.id))
        )
        .scalars()
        .all()
    }
    legacy_role_meta = [
        ("ADMIN", "Administrator", "admin", "administration", True),
        ("WAREHOUSE_OP", "Warehouse Operator", "warehouse-operator", "warehouse", False),
        ("PACKER", "Packer", "packer", "warehouse", False),
        ("SALES_REP", "Sales Representative", "sales-representative", "catalog-sales", False),
        ("ACCOUNTANT", "Accountant", "accountant", "finance", False),
    ]
    for legacy_key, name, slug, dept_slug, can_manage in legacy_role_meta:
        if slug not in existing_roles:
            role = Role(
                organization_id=org.id,
                department_id=existing_depts[dept_slug].id if dept_slug in existing_depts else None,
                name=name,
                slug=slug,
                description=f"System role mapped from legacy {legacy_key}.",
                legacy_role_key=legacy_key,
                is_system=True,
                can_manage_department_users=can_manage,
            )
            db.add(role)
            await db.flush()
            for perm_key in LEGACY_ROLE_PERMISSIONS.get(legacy_key, set()):
                if perm_key in existing_perms:
                    db.add(RolePermission(role_id=role.id, permission_id=existing_perms[perm_key].id))
            existing_roles[slug] = role
    await db.flush()

    # 4. Seed module configs
    existing_mods = {
        m.module_key: m
        for m in (
            await db.execute(select(ModuleConfig).where(ModuleConfig.organization_id == org.id))
        )
        .scalars()
        .all()
    }
    for mod in MODULE_REGISTRY:
        if mod.key not in existing_mods:
            mc = ModuleConfig(
                organization_id=org.id,
                module_key=mod.key,
                is_enabled=True,
                config_json=dict(mod.default_config),
            )
            db.add(mc)
    await db.flush()

    return org


async def get_user_effective_permissions(db: AsyncSession, user: User) -> set[str]:
    """
    Resolve effective permission keys for a user.
    - Superuser / legacy ADMIN gets all canonical permissions.
    - If user has a custom_role_id, use that role's permissions.
    - Otherwise fall back to LEGACY_ROLE_PERMISSIONS[user.role].
    """
    if user.is_superuser or user.role == UserRole.ADMIN:
        return set(LEGACY_ROLE_PERMISSIONS["ADMIN"])

    if user.custom_role_id is not None:
        stmt = (
            select(Permission.key)
            .join(RolePermission, RolePermission.permission_id == Permission.id)
            .where(RolePermission.role_id == user.custom_role_id)
        )
        keys = set((await db.execute(stmt)).scalars().all())
        return keys

    role_val = user.role.value if isinstance(user.role, UserRole) else str(user.role)
    return set(LEGACY_ROLE_PERMISSIONS.get(role_val, set()))


async def get_enabled_module_keys(db: AsyncSession, organization_id: int) -> list[str]:
    stmt = select(ModuleConfig.module_key).where(
        ModuleConfig.organization_id == organization_id,
        ModuleConfig.is_enabled.is_(True),
    )
    rows = list((await db.execute(stmt)).scalars().all())
    if not rows:
        return [m.key for m in MODULE_REGISTRY]
    return rows


async def load_role_with_permissions(db: AsyncSession, role_id: int) -> Optional[Role]:
    stmt = (
        select(Role)
        .options(selectinload(Role.role_permissions).selectinload(RolePermission.permission))
        .where(Role.id == role_id)
    )
    return (await db.execute(stmt)).scalar_one_or_none()


def serialize_role_permissions(role: Role) -> list[str]:
    return sorted(rp.permission.key for rp in role.role_permissions if rp.permission is not None)


async def is_department_manager(db: AsyncSession, user: User, department_id: int) -> bool:
    """Return True if user is an Admin/Superuser, or the assigned manager / manager-role holder of department_id."""
    if user.is_superuser or user.role == UserRole.ADMIN:
        return True

    dept = (await db.execute(select(Department).where(Department.id == department_id))).scalar_one_or_none()
    if dept is None:
        return False
    if dept.manager_user_id == user.id:
        return True

    if user.department_id == department_id and user.custom_role_id is not None:
        role = (await db.execute(select(Role).where(Role.id == user.custom_role_id))).scalar_one_or_none()
        if role and role.can_manage_department_users:
            return True

    return False


async def get_org_modules_view(db: AsyncSession, organization_id: int) -> list[dict]:
    configs = {
        mc.module_key: mc
        for mc in (
            await db.execute(select(ModuleConfig).where(ModuleConfig.organization_id == organization_id))
        )
        .scalars()
        .all()
    }
    result = []
    for spec in MODULE_REGISTRY:
        mc = configs.get(spec.key)
        result.append(
            {
                "module_key": spec.key,
                "name": spec.name,
                "section": spec.section,
                "description": spec.description,
                "is_enabled": mc.is_enabled if mc else True,
                "config_json": mc.config_json if mc else dict(spec.default_config),
                "permissions": [p.key for p in spec.permissions],
            }
        )
    return result
