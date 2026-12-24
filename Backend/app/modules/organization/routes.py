"""
Organization, Department, Dynamic RBAC, and Module Registry API endpoints.
Prefix: /api/v1/org
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import AdminUser, CurrentUser, require_permission
from app.core.database import get_db
from app.core.security import get_password_hash
from app.models.organization import (
    Department,
    ModuleConfig,
    Permission,
    Role,
    RolePermission,
)
from app.models.user import User, UserRole
from app.modules.auth.schemas import UserResponse
from app.modules.organization.module_registry import MODULE_BY_KEY
from app.modules.organization.schemas import (
    DepartmentCreate,
    DepartmentOut,
    DepartmentUpdate,
    DepartmentUserCreate,
    ModuleConfigOut,
    ModuleConfigUpdate,
    OrganizationOut,
    PermissionOut,
    RoleCreate,
    RoleOut,
    RoleUpdate,
    WorkspaceContextOut,
)
from app.modules.organization.service import (
    ensure_default_org_seeded,
    get_enabled_module_keys,
    get_org_modules_view,
    get_user_effective_permissions,
    is_department_manager,
    load_role_with_permissions,
    serialize_role_permissions,
    slugify,
)

router = APIRouter(prefix="/org", tags=["Organization & RBAC"])


@router.get("/me/workspace", response_model=WorkspaceContextOut)
async def get_my_workspace(
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    """Return the authenticated user's organization, department, role, effective permissions, and enabled modules."""
    org = await ensure_default_org_seeded(db)
    org_id = current_user.organization_id or org.id

    department = None
    if current_user.department_id:
        department = (
            await db.execute(select(Department).where(Department.id == current_user.department_id))
        ).scalar_one_or_none()

    custom_role_out = None
    can_manage_dept = current_user.is_superuser or current_user.role == UserRole.ADMIN
    if current_user.custom_role_id:
        role_obj = await load_role_with_permissions(db, current_user.custom_role_id)
        if role_obj:
            can_manage_dept = can_manage_dept or role_obj.can_manage_department_users
            custom_role_out = RoleOut(
                id=role_obj.id,
                organization_id=role_obj.organization_id,
                department_id=role_obj.department_id,
                name=role_obj.name,
                slug=role_obj.slug,
                description=role_obj.description,
                legacy_role_key=role_obj.legacy_role_key,
                is_system=role_obj.is_system,
                can_manage_department_users=role_obj.can_manage_department_users,
                permissions=serialize_role_permissions(role_obj),
            )

    if department and department.manager_user_id == current_user.id:
        can_manage_dept = True

    permissions = sorted(await get_user_effective_permissions(db, current_user))
    enabled_modules = await get_enabled_module_keys(db, org_id)

    return WorkspaceContextOut(
        organization=OrganizationOut.model_validate(org),
        department=DepartmentOut.model_validate(department) if department else None,
        custom_role=custom_role_out,
        legacy_role=current_user.role.value if isinstance(current_user.role, UserRole) else str(current_user.role),
        permissions=permissions,
        enabled_modules=enabled_modules,
        can_manage_department_users=can_manage_dept,
    )


# ============================================================================
# PERMISSIONS CATALOG
# ============================================================================

@router.get("/permissions", response_model=list[PermissionOut])
async def list_permissions(
    _: User = Depends(require_permission("org.admin", "users.manage_dept")),
    db: AsyncSession = Depends(get_db),
):
    await ensure_default_org_seeded(db)
    rows = (await db.execute(select(Permission).order_by(Permission.module_key, Permission.key))).scalars().all()
    return [PermissionOut.model_validate(p) for p in rows]


# ============================================================================
# DEPARTMENTS
# ============================================================================

@router.get("/departments", response_model=list[DepartmentOut])
async def list_departments(
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    org = await ensure_default_org_seeded(db)
    org_id = current_user.organization_id or org.id
    rows = (
        await db.execute(
            select(Department).where(Department.organization_id == org_id).order_by(Department.name)
        )
    ).scalars().all()
    return [DepartmentOut.model_validate(d) for d in rows]


@router.post("/departments", response_model=DepartmentOut, status_code=status.HTTP_201_CREATED)
async def create_department(
    payload: DepartmentCreate,
    current_user: AdminUser,
    db: AsyncSession = Depends(get_db),
):
    org = await ensure_default_org_seeded(db)
    org_id = current_user.organization_id or org.id
    slug = slugify(payload.slug or payload.name)

    existing = (
        await db.execute(
            select(Department).where(Department.organization_id == org_id, Department.slug == slug)
        )
    ).scalar_one_or_none()
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Department '{slug}' already exists")

    dept = Department(
        organization_id=org_id,
        name=payload.name,
        slug=slug,
        description=payload.description,
        manager_user_id=payload.manager_user_id,
        is_active=True,
    )
    db.add(dept)
    await db.flush()
    await db.refresh(dept)
    return DepartmentOut.model_validate(dept)


@router.patch("/departments/{department_id}", response_model=DepartmentOut)
async def update_department(
    department_id: int,
    payload: DepartmentUpdate,
    _: AdminUser,
    db: AsyncSession = Depends(get_db),
):
    dept = (await db.execute(select(Department).where(Department.id == department_id))).scalar_one_or_none()
    if not dept:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Department not found")

    for field_name, value in payload.model_dump(exclude_unset=True).items():
        setattr(dept, field_name, value)

    await db.flush()
    await db.refresh(dept)
    return DepartmentOut.model_validate(dept)


@router.delete("/departments/{department_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_department(
    department_id: int,
    _: AdminUser,
    db: AsyncSession = Depends(get_db),
):
    dept = (await db.execute(select(Department).where(Department.id == department_id))).scalar_one_or_none()
    if not dept:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Department not found")
    await db.delete(dept)
    await db.flush()


@router.post("/departments/{department_id}/users", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def create_department_user(
    department_id: int,
    payload: DepartmentUserCreate,
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    """
    Create a staff account scoped to a department.
    Allowed for Admins or the assigned Department Manager of `department_id`.
    """
    allowed = await is_department_manager(db, current_user, department_id)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only Administrators or the assigned Department Manager can add staff to this department",
        )

    dept = (await db.execute(select(Department).where(Department.id == department_id))).scalar_one_or_none()
    if not dept:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Department not found")

    existing_user = (
        await db.execute(select(User).where(User.username == payload.username))
    ).scalar_one_or_none()
    if existing_user:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Username already exists")

    # Non-admins cannot grant legacy ADMIN role via department delegation
    try:
        legacy_role = UserRole(payload.legacy_role)
    except ValueError:
        legacy_role = UserRole.WAREHOUSE_OP

    if legacy_role == UserRole.ADMIN and not (current_user.is_superuser or current_user.role == UserRole.ADMIN):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Department managers cannot create Administrator accounts",
        )

    user = User(
        username=payload.username,
        email=payload.email,
        full_name=payload.full_name,
        hashed_password=get_password_hash(payload.password),
        role=legacy_role,
        organization_id=dept.organization_id,
        department_id=dept.id,
        custom_role_id=payload.custom_role_id,
        is_active=True,
    )
    db.add(user)
    await db.flush()
    await db.refresh(user)
    return UserResponse.model_validate(user)


# ============================================================================
# ROLES & PERMISSIONS MATRIX
# ============================================================================

@router.get("/roles", response_model=list[RoleOut])
async def list_roles(
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    org = await ensure_default_org_seeded(db)
    org_id = current_user.organization_id or org.id
    stmt = (
        select(Role)
        .options(selectinload(Role.role_permissions).selectinload(RolePermission.permission))
        .where(Role.organization_id == org_id)
        .order_by(Role.name)
    )
    roles = (await db.execute(stmt)).scalars().all()
    return [
        RoleOut(
            id=r.id,
            organization_id=r.organization_id,
            department_id=r.department_id,
            name=r.name,
            slug=r.slug,
            description=r.description,
            legacy_role_key=r.legacy_role_key,
            is_system=r.is_system,
            can_manage_department_users=r.can_manage_department_users,
            permissions=serialize_role_permissions(r),
        )
        for r in roles
    ]


@router.post("/roles", response_model=RoleOut, status_code=status.HTTP_201_CREATED)
async def create_role(
    payload: RoleCreate,
    current_user: AdminUser,
    db: AsyncSession = Depends(get_db),
):
    org = await ensure_default_org_seeded(db)
    org_id = current_user.organization_id or org.id
    slug = slugify(payload.slug or payload.name)

    existing = (
        await db.execute(select(Role).where(Role.organization_id == org_id, Role.slug == slug))
    ).scalar_one_or_none()
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Role '{slug}' already exists")

    role = Role(
        organization_id=org_id,
        department_id=payload.department_id,
        name=payload.name,
        slug=slug,
        description=payload.description,
        is_system=False,
        can_manage_department_users=payload.can_manage_department_users,
    )
    db.add(role)
    await db.flush()

    if payload.permission_keys:
        perms = (
            await db.execute(select(Permission).where(Permission.key.in_(payload.permission_keys)))
        ).scalars().all()
        for perm in perms:
            db.add(RolePermission(role_id=role.id, permission_id=perm.id))
        await db.flush()

    loaded = await load_role_with_permissions(db, role.id)
    assert loaded is not None
    return RoleOut(
        id=loaded.id,
        organization_id=loaded.organization_id,
        department_id=loaded.department_id,
        name=loaded.name,
        slug=loaded.slug,
        description=loaded.description,
        legacy_role_key=loaded.legacy_role_key,
        is_system=loaded.is_system,
        can_manage_department_users=loaded.can_manage_department_users,
        permissions=serialize_role_permissions(loaded),
    )


@router.patch("/roles/{role_id}", response_model=RoleOut)
async def update_role(
    role_id: int,
    payload: RoleUpdate,
    _: AdminUser,
    db: AsyncSession = Depends(get_db),
):
    role = await load_role_with_permissions(db, role_id)
    if not role:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Role not found")

    data = payload.model_dump(exclude_unset=True)
    permission_keys = data.pop("permission_keys", None)

    for field_name, value in data.items():
        setattr(role, field_name, value)

    if permission_keys is not None:
        await db.execute(delete(RolePermission).where(RolePermission.role_id == role.id))
        if permission_keys:
            perms = (
                await db.execute(select(Permission).where(Permission.key.in_(permission_keys)))
            ).scalars().all()
            for perm in perms:
                db.add(RolePermission(role_id=role.id, permission_id=perm.id))

    await db.flush()
    reloaded = await load_role_with_permissions(db, role.id)
    assert reloaded is not None
    return RoleOut(
        id=reloaded.id,
        organization_id=reloaded.organization_id,
        department_id=reloaded.department_id,
        name=reloaded.name,
        slug=reloaded.slug,
        description=reloaded.description,
        legacy_role_key=reloaded.legacy_role_key,
        is_system=reloaded.is_system,
        can_manage_department_users=reloaded.can_manage_department_users,
        permissions=serialize_role_permissions(reloaded),
    )


@router.delete("/roles/{role_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_role(
    role_id: int,
    _: AdminUser,
    db: AsyncSession = Depends(get_db),
):
    role = (await db.execute(select(Role).where(Role.id == role_id))).scalar_one_or_none()
    if not role:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Role not found")
    if role.is_system:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="System roles cannot be deleted")
    await db.delete(role)
    await db.flush()


# ============================================================================
# MODULE REGISTRY & FINE-TUNING
# ============================================================================

@router.get("/modules", response_model=list[ModuleConfigOut])
async def list_modules(
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    org = await ensure_default_org_seeded(db)
    org_id = current_user.organization_id or org.id
    rows = await get_org_modules_view(db, org_id)
    return [ModuleConfigOut(**r) for r in rows]


@router.patch("/modules/{module_key}", response_model=ModuleConfigOut)
async def update_module_config(
    module_key: str,
    payload: ModuleConfigUpdate,
    current_user: AdminUser,
    db: AsyncSession = Depends(get_db),
):
    if module_key not in MODULE_BY_KEY:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Unknown module '{module_key}'")
    if module_key == "admin" and payload.is_enabled is False:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="The admin module cannot be disabled")

    org = await ensure_default_org_seeded(db)
    org_id = current_user.organization_id or org.id
    mc = (
        await db.execute(
            select(ModuleConfig).where(
                ModuleConfig.organization_id == org_id,
                ModuleConfig.module_key == module_key,
            )
        )
    ).scalar_one_or_none()

    if mc is None:
        mc = ModuleConfig(
            organization_id=org_id,
            module_key=module_key,
            is_enabled=payload.is_enabled if payload.is_enabled is not None else True,
            config_json=payload.config_json or dict(MODULE_BY_KEY[module_key].default_config),
        )
        db.add(mc)
    else:
        if payload.is_enabled is not None:
            mc.is_enabled = payload.is_enabled
        if payload.config_json is not None:
            mc.config_json = payload.config_json

    await db.flush()
    spec = MODULE_BY_KEY[module_key]
    return ModuleConfigOut(
        module_key=spec.key,
        name=spec.name,
        section=spec.section,
        description=spec.description,
        is_enabled=mc.is_enabled,
        config_json=mc.config_json,
        permissions=[p.key for p in spec.permissions],
    )
