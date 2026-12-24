"""Unit tests for Organization, Department, Dynamic RBAC, and Module Registry (Phase 1)."""
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.models.user import UserRole
from app.modules.organization import organization_router
from app.modules.organization.module_registry import (
    ALL_PERMISSION_KEYS,
    LEGACY_ROLE_PERMISSIONS,
    MODULE_BY_KEY,
    MODULE_REGISTRY,
)
from app.modules.organization.service import (
    get_user_effective_permissions,
    is_department_manager,
    slugify,
)


def _mock_scalar_result(value):
    result = MagicMock()
    result.scalar_one_or_none.return_value = value
    return result


def _mock_scalars_all_result(values):
    scalars = MagicMock()
    scalars.all.return_value = values
    result = MagicMock()
    result.scalars.return_value = scalars
    return result


def test_module_registry_and_legacy_role_permissions():
    assert len(MODULE_REGISTRY) >= 10
    assert "admin" in MODULE_BY_KEY
    assert "org.admin" in ALL_PERMISSION_KEYS
    assert LEGACY_ROLE_PERMISSIONS["ADMIN"] == ALL_PERMISSION_KEYS
    assert "warehouse.scan" in LEGACY_ROLE_PERMISSIONS["PACKER"]
    assert "org.admin" not in LEGACY_ROLE_PERMISSIONS["PACKER"]
    assert slugify("Catalog & Sales!") == "catalog-sales"


def test_organization_router_exposes_expected_endpoints():
    paths = {route.path for route in organization_router.routes}
    assert "/org/me/workspace" in paths
    assert "/org/departments" in paths
    assert "/org/departments/{department_id}/users" in paths
    assert "/org/roles" in paths
    assert "/org/permissions" in paths
    assert "/org/modules" in paths


@pytest.mark.asyncio
async def test_effective_permissions_legacy_fallback_and_custom_role_override():
    db = AsyncMock()

    # 1. Legacy ADMIN gets all permissions without DB query
    admin = SimpleNamespace(id=1, role=UserRole.ADMIN, is_superuser=False, custom_role_id=None)
    assert await get_user_effective_permissions(db, admin) == ALL_PERMISSION_KEYS

    # 2. Legacy PACKER without custom_role_id falls back to LEGACY_ROLE_PERMISSIONS
    packer = SimpleNamespace(id=2, role=UserRole.PACKER, is_superuser=False, custom_role_id=None)
    assert await get_user_effective_permissions(db, packer) == LEGACY_ROLE_PERMISSIONS["PACKER"]

    # 3. User with custom_role_id resolves dynamic permissions from DB
    db.execute.return_value = _mock_scalars_all_result(["orders.view", "users.manage_dept"])
    custom_user = SimpleNamespace(id=3, role=UserRole.WAREHOUSE_OP, is_superuser=False, custom_role_id=42)
    effective = await get_user_effective_permissions(db, custom_user)
    assert effective == {"orders.view", "users.manage_dept"}


@pytest.mark.asyncio
async def test_department_manager_scoping():
    db = AsyncMock()

    # Admin always allowed
    admin = SimpleNamespace(id=1, role=UserRole.ADMIN, is_superuser=False, department_id=None, custom_role_id=None)
    assert await is_department_manager(db, admin, 10) is True

    # Assigned department manager allowed for own dept, denied for another dept
    mgr = SimpleNamespace(id=7, role=UserRole.WAREHOUSE_OP, is_superuser=False, department_id=10, custom_role_id=None)
    db.execute.return_value = _mock_scalar_result(SimpleNamespace(id=10, manager_user_id=7))
    assert await is_department_manager(db, mgr, 10) is True

    db.execute.return_value = _mock_scalar_result(SimpleNamespace(id=20, manager_user_id=99))
    assert await is_department_manager(db, mgr, 20) is False

    # User with a custom role having can_manage_department_users=True in dept 10
    role_mgr = SimpleNamespace(id=8, role=UserRole.WAREHOUSE_OP, is_superuser=False, department_id=10, custom_role_id=55)
    db.execute.side_effect = [
        _mock_scalar_result(SimpleNamespace(id=10, manager_user_id=None)),
        _mock_scalar_result(SimpleNamespace(id=55, can_manage_department_users=True)),
    ]
    assert await is_department_manager(db, role_mgr, 10) is True
