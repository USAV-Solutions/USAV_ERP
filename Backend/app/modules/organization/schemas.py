"""Pydantic schemas for Organization, Department, Dynamic RBAC, and Module Config APIs."""
from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field


class OrgBaseSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True, str_strip_whitespace=True)


class PermissionOut(OrgBaseSchema):
    id: int
    key: str
    module_key: str
    description: Optional[str] = None


class OrganizationOut(OrgBaseSchema):
    id: int
    name: str
    slug: str
    industry: Optional[str] = None
    settings_json: dict[str, Any] = Field(default_factory=dict)
    onboarding_completed: bool = False


class DepartmentOut(OrgBaseSchema):
    id: int
    organization_id: int
    name: str
    slug: str
    description: Optional[str] = None
    manager_user_id: Optional[int] = None
    is_active: bool = True
    created_at: datetime
    updated_at: datetime


class DepartmentCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    slug: Optional[str] = Field(None, max_length=80)
    description: Optional[str] = None
    manager_user_id: Optional[int] = None


class DepartmentUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=2, max_length=100)
    description: Optional[str] = None
    manager_user_id: Optional[int] = None
    is_active: Optional[bool] = None


class RoleOut(OrgBaseSchema):
    id: int
    organization_id: int
    department_id: Optional[int] = None
    name: str
    slug: str
    description: Optional[str] = None
    legacy_role_key: Optional[str] = None
    is_system: bool = False
    can_manage_department_users: bool = False
    permissions: list[str] = Field(default_factory=list)


class RoleCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    slug: Optional[str] = Field(None, max_length=80)
    description: Optional[str] = None
    department_id: Optional[int] = None
    can_manage_department_users: bool = False
    permission_keys: list[str] = Field(default_factory=list)


class RoleUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=2, max_length=100)
    description: Optional[str] = None
    department_id: Optional[int] = None
    can_manage_department_users: Optional[bool] = None
    permission_keys: Optional[list[str]] = None


class ModuleConfigOut(BaseModel):
    module_key: str
    name: str
    section: str
    description: str
    is_enabled: bool
    config_json: dict[str, Any] = Field(default_factory=dict)
    permissions: list[str] = Field(default_factory=list)


class ModuleConfigUpdate(BaseModel):
    is_enabled: Optional[bool] = None
    config_json: Optional[dict[str, Any]] = None


class DepartmentUserCreate(BaseModel):
    username: str = Field(..., min_length=3, max_length=50, pattern=r"^[a-zA-Z0-9_.]+$")
    password: str = Field(..., min_length=8, max_length=100)
    email: Optional[str] = None
    full_name: Optional[str] = Field(None, max_length=100)
    custom_role_id: Optional[int] = None
    legacy_role: str = "WAREHOUSE_OP"


class WorkspaceContextOut(BaseModel):
    organization: OrganizationOut
    department: Optional[DepartmentOut] = None
    custom_role: Optional[RoleOut] = None
    legacy_role: str
    permissions: list[str]
    enabled_modules: list[str]
    can_manage_department_users: bool = False
