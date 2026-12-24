# Backend\app\modules\orbit_workspace

## What This Folder Does
Orbit Stage 1 workspace APIs and background scheduler:
- Role-customizable Dashboard widget layouts with **AI Role Defaults**, built-in presets, multi-layout switching (`/dashboard/layout/select`, `DELETE /dashboard/layout/{id}`), natural-language AI layout generation (`/dashboard/layout/ai-generate`), and browser-like persisted workspace tab sessions.
- Cross-module Dashboard summary (`orbit-summary`) aggregating Task Calendar, unmatched orders, delayed POs, connector modes, and recent `DomainEvent` items.
- Plug-and-play `IntegrationConnector` Hub (`MANUAL | SHEET_IMPORT | API_PULL | WEBHOOK`) and Universal CSV/Sheet Bridge (`import_jobs`).
- Time-of-day scheduled `AutomationRule` engine (`scheduler.py`) with dual-mode execution (Non-API watch-folder/sheet/task reminder today, auto-upgrading to `API_AUTO` live sync once the linked connector switches to API mode).
- Natural-language AI rule drafter (`agent_rule_drafter.py`) with deterministic offline parsing and optional Gemini enrichment.
- Core Task Calendar CRUD (`/tasks`).
- Orbit Mail (`mail_triage.py`, `mail_service.py`, `mail_routes.py`) — Google OAuth2, Zoho Mail OAuth2, Fernet-encrypted IMAP passwords and OAuth tokens, per-user privacy (`user_id`), background auto-sync (`sync_all_active_email_accounts`), bilingual (EN/VI) Macro-style `FOCUS | SIGNAL | NOISE` triage, custom `EmailFilterRule` overrides, and working-hours AI agent task suggestions (`/mail/*`).

## Typical Contents
- `schemas.py` — Pydantic v2 request/response contracts.
- `scheduler.py` — `compute_next_run_at`, `execute_automation_rule`, lifespan polling loop, and throttled working-hours mail sweep.
- `agent_rule_drafter.py` — Deterministic + optional Gemini natural-language rule drafter.
- `mail_triage.py` — Bilingual Macro triage classifier, working-hours gate, and task suggestion extractor.
- `mail_service.py` — OAuth2 flows, Gmail/Zoho/IMAP syncers, Fernet encryption, and sample USAV inbox seeder.
- `mail_routes.py` — `/mail/*` FastAPI router included in `routes.py`.
- `service.py` — Default connector seeding, layout resolution, and cross-module summary queries.
- `routes.py` — FastAPI router mounted under `/api/v1`.

## Common Pitfalls
- Windows hosts may lack the `tzdata` package; `scheduler._get_tz()` intentionally falls back to UTC on `ZoneInfoNotFoundError`.
- `orbit_scheduler_enabled` defaults to `True` in `config.py`; set `ORBIT_SCHEDULER_ENABLED=false` to disable background polling in workerless environments.
- Never hardcode `if provider == "shipstation"` inside operational workflows; attach scheduled rules to `IntegrationConnector.id` with `auto_upgrade_on_api=True`.
- `database.py` exposes `async_session_factory` (not `AsyncSessionLocal`).

## Child Folders
- (No child folders)

## Agent Navigation Hint
- Read `scheduler.py` for rule execution and mode auto-upgrade logic, and `routes.py` for endpoint contracts.
