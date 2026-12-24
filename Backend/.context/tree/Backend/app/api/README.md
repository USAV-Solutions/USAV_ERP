# Backend\app\api

## What This Folder Does
API composition layer and shared dependency utilities for route-level auth and request handling.

## Typical Contents
- Python modules, schemas, or support assets scoped to this domain.
- Folder-specific logic that should remain cohesive inside this boundary.

## Common Pitfalls
- Editing this folder without checking sibling tests and schema/type contracts.
- Making cross-layer changes here but forgetting migration/frontend alignment.
- Eagerly importing domain routers inside `app/api/__init__.py` can trigger circular imports when modules import `app.api.deps`; keep router wiring lazy via `get_api_router()`.
- `deps.py` provides `require_permission(*permission_keys)` alongside legacy `require_roles(...)`; dynamic permission evaluation checks `custom_role_id` first and falls back to `LEGACY_ROLE_PERMISSIONS[user.role]`.
- `get_api_router()` includes `orbit_workspace_router` for Orbit Stage 1 dashboard layouts/tabs, connectors, CSV bridge, scheduled automations, AI rule drafter, and task calendar endpoints.
- `deps.py` enforces `organizations.settings_json.session_epoch` against JWT `"se"` claim in `get_current_user()`, allowing `POST /api/v1/auth/sessions/revoke-all` to log out all active sessions immediately without a DB migration, and `user_session_epochs[user_id]` against `"use"` for per-user revocation (`POST /api/v1/auth/users/{user_id}/revoke-sessions`).

## Child Folders
- `routes/`

## Agent Navigation Hint
- Read this file first.
- Then open only the child folder docs needed for your current task.
