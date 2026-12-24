# Backend\app\modules\organization

## What This Folder Does
Implements Phase 1 of the Role-Based Agentic ERP: multi-org scaffolding (`Organization`), `Department` management and scoped manager delegation, dynamic `Role` / `Permission` RBAC, and per-organization `ModuleConfig` activation and fine-tuning under `/api/v1/org`.

## Typical Contents
- `module_registry.py`: Canonical ERP module catalog, permission keys, and legacy `UserRole` fallback mappings.
- `service.py`: Idempotent default org seeding (`ensure_default_org_seeded`), effective permission resolution, and department-manager checks.
- `schemas.py`: Pydantic v2 request/response schemas.
- `routes.py`: FastAPI endpoints for `/org/me/workspace`, `/org/departments`, `/org/departments/{id}/users`, `/org/roles`, `/org/permissions`, and `/org/modules`.

## Common Pitfalls
- Always keep `LEGACY_ROLE_PERMISSIONS` in `module_registry.py` aligned with any new module permission keys so existing USAV accounts without `custom_role_id` keep working seamlessly.
- The `admin` module cannot be disabled via `PATCH /org/modules/admin` to prevent accidental admin lockout.
- Department managers can create staff accounts only within their own `department_id` and cannot assign legacy `ADMIN` role.

## Child Folders
- (No child folders)
