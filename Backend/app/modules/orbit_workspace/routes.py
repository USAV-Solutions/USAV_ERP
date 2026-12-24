"""REST routes for Orbit Stage 1: Dashboard layouts/tabs, Connectors, CSV bridge, Automations, and Task Calendar."""
import csv
import io
import json
from datetime import datetime, timezone
from typing import Annotated, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_permission
from app.core.database import get_db
from app.models.orbit_core import (
    AutomationRule,
    DashboardLayout,
    DomainEvent,
    ImportJob,
    IntegrationConnector,
    TaskItem,
    WorkspaceTabSession,
)
from app.models.user import User
from app.modules.orbit_workspace.agent_rule_drafter import draft_automation_rule
from app.modules.orbit_workspace.scheduler import (
    compute_next_run_at,
    execute_automation_rule,
    is_api_auto_mode,
)
from app.modules.orbit_workspace.schemas import (
    AgentDraftRuleRequest,
    AgentDraftRuleResponse,
    AiDashboardLayoutRequest,
    AiDashboardLayoutResponse,
    AutomationRuleCreate,
    AutomationRuleOut,
    AutomationRuleUpdate,
    AutomationRunResult,
    ConnectorOut,
    ConnectorUpdate,
    DashboardLayoutResponse,
    DashboardLayoutSaveRequest,
    DashboardLayoutSelectRequest,
    ImportJobOut,
    OrbitCrossModuleSummary,
    TaskItemCreate,
    TaskItemOut,
    TaskItemUpdate,
    WorkspaceTabSessionPayload,
)
from app.modules.orbit_workspace.mail_routes import mail_router
from app.modules.orbit_workspace.service import (
    ensure_default_connectors_seeded,
    generate_ai_dashboard_layout,
    get_cross_module_summary,
    list_builtin_dashboard_presets,
    resolve_dashboard_layout_bundle,
)
from app.modules.organization.service import ensure_default_org_seeded, get_user_effective_permissions

router = APIRouter(tags=["Orbit Workspace"])
router.include_router(mail_router)


def _serialize_rule(rule: AutomationRule, connector: Optional[IntegrationConnector]) -> AutomationRuleOut:
    return AutomationRuleOut(
        id=rule.id,
        organization_id=rule.organization_id,
        name=rule.name,
        description=rule.description,
        module_key=rule.module_key,
        connector_id=rule.connector_id,
        connector_provider_key=connector.provider_key if connector else None,
        connector_mode=connector.mode if connector else None,
        effective_mode="API_AUTO" if is_api_auto_mode(rule, connector) else "NON_API",
        trigger_type=rule.trigger_type,
        schedule_time=rule.schedule_time,
        schedule_days=list(rule.schedule_days or []),
        timezone=rule.timezone,
        non_api_action_type=rule.non_api_action_type,
        api_action_type=rule.api_action_type,
        auto_upgrade_on_api=rule.auto_upgrade_on_api,
        action_config_json=dict(rule.action_config_json or {}),
        created_by_agent=rule.created_by_agent,
        agent_prompt=rule.agent_prompt,
        is_enabled=rule.is_enabled,
        next_run_at=rule.next_run_at,
        last_run_at=rule.last_run_at,
        last_run_status=rule.last_run_status,
        last_run_summary=rule.last_run_summary,
        created_at=rule.created_at,
        updated_at=rule.updated_at,
    )


# ============================================================================
# DASHBOARD LAYOUTS, TABS & CROSS-MODULE SUMMARY
# ============================================================================

async def _build_layout_response(db: AsyncSession, org_id: int, user: User, perms: set[str]) -> DashboardLayoutResponse:
    bundle = await resolve_dashboard_layout_bundle(db, org_id, user, perms)
    can_role_default = ("dashboard.customize_role" in perms) or ("org.admin" in perms)
    return DashboardLayoutResponse(
        source=bundle["source"],
        name=bundle["name"],
        active_layout_id=bundle["active_layout_id"],
        active_preset_key=bundle["active_preset_key"],
        active_kind=bundle["active_kind"],
        widgets=bundle["widgets"],
        available_widget_ids=bundle["available_widget_ids"],
        can_save_role_default=can_role_default,
        saved_layouts=bundle["saved_layouts"],
    )


@router.get("/dashboard/layout", response_model=DashboardLayoutResponse)
async def get_dashboard_layout(
    user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> DashboardLayoutResponse:
    org = await ensure_default_org_seeded(db)
    org_id = user.organization_id or org.id
    perms = await get_user_effective_permissions(db, user)
    return await _build_layout_response(db, org_id, user, perms)


@router.put("/dashboard/layout", response_model=DashboardLayoutResponse)
async def save_dashboard_layout(
    payload: DashboardLayoutSaveRequest,
    user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> DashboardLayoutResponse:
    org = await ensure_default_org_seeded(db)
    org_id = user.organization_id or org.id
    perms = await get_user_effective_permissions(db, user)
    widgets_raw = [w.model_dump() for w in payload.widgets]
    if widgets_raw:
        cfg = dict(widgets_raw[0].get("config") or {})
        cfg["_layout_kind"] = payload.kind
        widgets_raw[0]["config"] = cfg

    if payload.save_as_role_default:
        if "dashboard.customize_role" not in perms and "org.admin" not in perms:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not permitted to save role default dashboard layouts.",
            )
        if user.custom_role_id is not None:
            existing = (
                await db.execute(
                    select(DashboardLayout).where(
                        DashboardLayout.organization_id == org_id,
                        DashboardLayout.role_id == user.custom_role_id,
                        DashboardLayout.user_id.is_(None),
                    )
                )
            ).scalars().first()
            if existing:
                existing.name = payload.name
                existing.widgets_json = widgets_raw
                existing.is_default = True
            else:
                db.add(
                    DashboardLayout(
                        organization_id=org_id,
                        role_id=user.custom_role_id,
                        user_id=None,
                        name=payload.name,
                        widgets_json=widgets_raw,
                        is_default=True,
                    )
                )
            await db.flush()
    else:
        user_rows = (
            await db.execute(
                select(DashboardLayout).where(
                    DashboardLayout.organization_id == org_id,
                    DashboardLayout.user_id == user.id,
                )
            )
        ).scalars().all()
        target = None
        if not payload.create_new and payload.layout_id is not None:
            target = next((r for r in user_rows if r.id == payload.layout_id), None)
        elif not payload.create_new:
            target = next((r for r in user_rows if r.is_default), None)

        for r in user_rows:
            r.is_default = False

        if target is not None:
            target.name = payload.name
            target.widgets_json = widgets_raw
            target.is_default = True
        else:
            db.add(
                DashboardLayout(
                    organization_id=org_id,
                    role_id=None,
                    user_id=user.id,
                    name=payload.name,
                    widgets_json=widgets_raw,
                    is_default=True,
                )
            )
        await db.flush()

    return await _build_layout_response(db, org_id, user, perms)


@router.post("/dashboard/layout/select", response_model=DashboardLayoutResponse)
async def select_dashboard_layout(
    payload: DashboardLayoutSelectRequest,
    user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> DashboardLayoutResponse:
    org = await ensure_default_org_seeded(db)
    org_id = user.organization_id or org.id
    perms = await get_user_effective_permissions(db, user)

    user_rows = (
        await db.execute(
            select(DashboardLayout).where(
                DashboardLayout.organization_id == org_id,
                DashboardLayout.user_id == user.id,
            )
        )
    ).scalars().all()

    if payload.layout_id is not None:
        found = next((r for r in user_rows if r.id == payload.layout_id), None)
        if found is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Layout not found")
        for r in user_rows:
            r.is_default = (r.id == found.id)
        await db.flush()
    elif payload.preset_key == "role_ai_default":
        for r in user_rows:
            r.is_default = False
        await db.flush()
    elif payload.preset_key:
        presets = list_builtin_dashboard_presets(user, perms)
        preset = next((p for p in presets if p.preset_key == payload.preset_key), None)
        if preset is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Preset not found")
        for r in user_rows:
            r.is_default = False
        existing_same = next((r for r in user_rows if r.name == preset.name), None)
        widgets_raw = [w.model_dump() for w in preset.widgets]
        if widgets_raw:
            cfg = dict(widgets_raw[0].get("config") or {})
            cfg["_layout_kind"] = "AI"
            widgets_raw[0]["config"] = cfg
        if existing_same:
            existing_same.widgets_json = widgets_raw
            existing_same.is_default = True
        else:
            db.add(
                DashboardLayout(
                    organization_id=org_id,
                    role_id=None,
                    user_id=user.id,
                    name=preset.name,
                    widgets_json=widgets_raw,
                    is_default=True,
                )
            )
        await db.flush()

    return await _build_layout_response(db, org_id, user, perms)


@router.delete("/dashboard/layout/{layout_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_dashboard_layout(
    layout_id: int,
    user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> None:
    org = await ensure_default_org_seeded(db)
    org_id = user.organization_id or org.id
    row = await db.get(DashboardLayout, layout_id)
    if row is None or row.organization_id != org_id or row.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Layout not found")
    await db.delete(row)
    await db.flush()


@router.post("/dashboard/layout/ai-generate", response_model=AiDashboardLayoutResponse)
async def ai_generate_dashboard_layout(
    payload: AiDashboardLayoutRequest,
    user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> AiDashboardLayoutResponse:
    org = await ensure_default_org_seeded(db)
    org_id = user.organization_id or org.id
    perms = await get_user_effective_permissions(db, user)
    name, description, widgets, parser_used = generate_ai_dashboard_layout(payload.prompt, perms)

    saved_resp: Optional[DashboardLayoutResponse] = None
    if payload.save_immediately:
        user_rows = (
            await db.execute(
                select(DashboardLayout).where(
                    DashboardLayout.organization_id == org_id,
                    DashboardLayout.user_id == user.id,
                )
            )
        ).scalars().all()
        for r in user_rows:
            r.is_default = False
        db.add(
            DashboardLayout(
                organization_id=org_id,
                role_id=None,
                user_id=user.id,
                name=name,
                widgets_json=[w.model_dump() for w in widgets],
                is_default=True,
            )
        )
        await db.flush()
        saved_resp = await _build_layout_response(db, org_id, user, perms)

    return AiDashboardLayoutResponse(
        name=name,
        description=description,
        widgets=widgets,
        parser_used=parser_used,
        saved_layout=saved_resp,
    )


@router.post("/dashboard/layout/reset", response_model=DashboardLayoutResponse)
async def reset_dashboard_layout(
    user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> DashboardLayoutResponse:
    org = await ensure_default_org_seeded(db)
    org_id = user.organization_id or org.id
    rows = (
        await db.execute(
            select(DashboardLayout).where(
                DashboardLayout.organization_id == org_id,
                DashboardLayout.user_id == user.id,
            )
        )
    ).scalars().all()
    for row in rows:
        row.is_default = False
    await db.flush()
    perms = await get_user_effective_permissions(db, user)
    return await _build_layout_response(db, org_id, user, perms)


@router.get("/dashboard/orbit-summary", response_model=OrbitCrossModuleSummary)
async def orbit_dashboard_summary(
    user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> OrbitCrossModuleSummary:
    org = await ensure_default_org_seeded(db)
    org_id = user.organization_id or org.id
    await ensure_default_connectors_seeded(db, org_id)
    return await get_cross_module_summary(db, org_id)


@router.get("/dashboard/tabs", response_model=WorkspaceTabSessionPayload)
async def get_workspace_tabs(
    user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> WorkspaceTabSessionPayload:
    row = (
        await db.execute(select(WorkspaceTabSession).where(WorkspaceTabSession.user_id == user.id))
    ).scalar_one_or_none()
    if row is None:
        return WorkspaceTabSessionPayload(tabs=[], active_tab_id=None)
    return WorkspaceTabSessionPayload(tabs=row.tabs_json or [], active_tab_id=row.active_tab_id)


@router.put("/dashboard/tabs", response_model=WorkspaceTabSessionPayload)
async def save_workspace_tabs(
    payload: WorkspaceTabSessionPayload,
    user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> WorkspaceTabSessionPayload:
    org = await ensure_default_org_seeded(db)
    org_id = user.organization_id or org.id
    row = (
        await db.execute(select(WorkspaceTabSession).where(WorkspaceTabSession.user_id == user.id))
    ).scalar_one_or_none()
    tabs_raw = [t.model_dump() for t in payload.tabs[:20]]
    if row is None:
        row = WorkspaceTabSession(
            organization_id=org_id,
            user_id=user.id,
            tabs_json=tabs_raw,
            active_tab_id=payload.active_tab_id,
        )
        db.add(row)
    else:
        row.tabs_json = tabs_raw
        row.active_tab_id = payload.active_tab_id
    await db.flush()
    return payload


# ============================================================================
# CONNECTOR HUB & UNIVERSAL SHEET / CSV BRIDGE
# ============================================================================

@router.get("/admin/connectors", response_model=list[ConnectorOut])
async def list_connectors(
    user: Annotated[User, Depends(require_permission("org.admin", "connectors.manage", "automations.manage"))],
    db: AsyncSession = Depends(get_db),
) -> list[ConnectorOut]:
    org = await ensure_default_org_seeded(db)
    org_id = user.organization_id or org.id
    connectors = await ensure_default_connectors_seeded(db, org_id)
    return [ConnectorOut.model_validate(c) for c in connectors]


@router.patch("/admin/connectors/{connector_id}", response_model=ConnectorOut)
async def update_connector(
    connector_id: int,
    payload: ConnectorUpdate,
    user: Annotated[User, Depends(require_permission("org.admin", "connectors.manage"))],
    db: AsyncSession = Depends(get_db),
) -> ConnectorOut:
    org = await ensure_default_org_seeded(db)
    org_id = user.organization_id or org.id
    connector = await db.get(IntegrationConnector, connector_id)
    if connector is None or connector.organization_id != org_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Connector not found")

    old_mode = connector.mode
    if payload.mode is not None:
        connector.mode = payload.mode
    if payload.is_enabled is not None:
        connector.is_enabled = payload.is_enabled
    if payload.has_credentials is not None:
        connector.has_credentials = payload.has_credentials
    if payload.config_json is not None:
        connector.config_json = payload.config_json

    if payload.mode is not None and payload.mode != old_mode:
        upgraded = payload.mode in ("API_PULL", "WEBHOOK")
        db.add(
            DomainEvent(
                organization_id=org_id,
                module_key="admin",
                event_type="connector.mode_changed",
                entity_type="integration_connector",
                entity_id=str(connector.id),
                severity="INFO",
                title=(
                    f"{connector.display_name} switched to {payload.mode}"
                    + (" (auto-upgrades rules)" if upgraded else "")
                ),
                summary_json={"old_mode": old_mode, "new_mode": payload.mode, "provider": connector.provider_key},
            )
        )
    await db.flush()
    return ConnectorOut.model_validate(connector)


@router.get("/admin/connectors/import-jobs", response_model=list[ImportJobOut])
async def list_import_jobs(
    user: Annotated[User, Depends(require_permission("org.admin", "connectors.manage", "automations.manage"))],
    db: AsyncSession = Depends(get_db),
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
) -> list[ImportJobOut]:
    org = await ensure_default_org_seeded(db)
    org_id = user.organization_id or org.id
    rows = (
        await db.execute(
            select(ImportJob)
            .where(ImportJob.organization_id == org_id)
            .order_by(ImportJob.created_at.desc())
            .limit(limit)
        )
    ).scalars().all()
    return [ImportJobOut.model_validate(r) for r in rows]


@router.post("/admin/connectors/import-jobs/upload", response_model=ImportJobOut, status_code=status.HTTP_201_CREATED)
async def upload_csv_import_job(
    user: Annotated[User, Depends(require_permission("org.admin", "connectors.manage"))],
    file: UploadFile = File(...),
    target_module: str = Form("orders"),
    connector_id: Optional[int] = Form(None),
    column_mapping_json: str = Form("{}"),
    db: AsyncSession = Depends(get_db),
) -> ImportJobOut:
    org = await ensure_default_org_seeded(db)
    org_id = user.organization_id or org.id
    now = datetime.now(timezone.utc)

    try:
        mapping = json.loads(column_mapping_json or "{}")
        if not isinstance(mapping, dict):
            mapping = {}
    except json.JSONDecodeError:
        mapping = {}

    raw_bytes = await file.read()
    try:
        decoded = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        decoded = raw_bytes.decode("latin-1", errors="replace")

    reader = csv.reader(io.StringIO(decoded))
    headers = next(reader, [])
    rows = [r for r in reader if any(cell.strip() for cell in r)]
    sample_rows = [dict(zip(headers, r)) for r in rows[:3]] if headers else []

    job = ImportJob(
        organization_id=org_id,
        connector_id=connector_id,
        uploaded_by=user.id,
        target_module=target_module,
        source_type="CSV_UPLOAD",
        source_ref=file.filename or "upload.csv",
        column_mapping_json=mapping,
        status="COMPLETED",
        rows_processed=len(rows),
        rows_failed=0,
        result_summary_json={
            "filename": file.filename or "upload.csv",
            "headers": headers,
            "sample_rows": sample_rows,
        },
        started_at=now,
        finished_at=now,
    )
    db.add(job)
    db.add(
        DomainEvent(
            organization_id=org_id,
            module_key=target_module,
            event_type="import.csv_uploaded",
            entity_type="import_job",
            entity_id=None,
            severity="INFO",
            title=f"CSV Imported: {file.filename or 'upload.csv'} ({len(rows)} rows)",
            summary_json={"target_module": target_module, "headers": headers[:12], "rows": len(rows)},
            occurred_at=now,
        )
    )
    await db.flush()
    return ImportJobOut.model_validate(job)


# ============================================================================
# SCHEDULED AUTOMATION RULES & AI RULE DRAFTER
# ============================================================================

@router.get("/automations/rules", response_model=list[AutomationRuleOut])
async def list_automation_rules(
    user: Annotated[User, Depends(require_permission("task_calendar.view", "automations.manage", "org.admin"))],
    db: AsyncSession = Depends(get_db),
) -> list[AutomationRuleOut]:
    org = await ensure_default_org_seeded(db)
    org_id = user.organization_id or org.id
    connectors = {
        c.id: c
        for c in (
            await db.execute(
                select(IntegrationConnector).where(IntegrationConnector.organization_id == org_id)
            )
        )
        .scalars()
        .all()
    }
    rules = (
        await db.execute(
            select(AutomationRule)
            .where(AutomationRule.organization_id == org_id)
            .order_by(AutomationRule.created_at.desc())
        )
    ).scalars().all()
    return [_serialize_rule(r, connectors.get(r.connector_id) if r.connector_id else None) for r in rules]


@router.post("/automations/rules", response_model=AutomationRuleOut, status_code=status.HTTP_201_CREATED)
async def create_automation_rule(
    payload: AutomationRuleCreate,
    user: Annotated[User, Depends(require_permission("task_calendar.manage", "automations.manage", "org.admin"))],
    db: AsyncSession = Depends(get_db),
) -> AutomationRuleOut:
    org = await ensure_default_org_seeded(db)
    org_id = user.organization_id or org.id

    connector: Optional[IntegrationConnector] = None
    if payload.connector_id is not None:
        connector = await db.get(IntegrationConnector, payload.connector_id)
        if connector is None or connector.organization_id != org_id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Connector not found")

    next_run = compute_next_run_at(
        payload.trigger_type, payload.schedule_time, payload.schedule_days, payload.timezone
    )
    rule = AutomationRule(
        organization_id=org_id,
        name=payload.name,
        description=payload.description,
        module_key=payload.module_key,
        connector_id=payload.connector_id,
        trigger_type=payload.trigger_type,
        schedule_time=payload.schedule_time,
        schedule_days=payload.schedule_days,
        timezone=payload.timezone,
        non_api_action_type=payload.non_api_action_type,
        api_action_type=payload.api_action_type,
        auto_upgrade_on_api=payload.auto_upgrade_on_api,
        action_config_json=payload.action_config_json,
        created_by_agent=payload.created_by_agent,
        agent_prompt=payload.agent_prompt,
        is_enabled=payload.is_enabled,
        next_run_at=next_run if payload.is_enabled else None,
    )
    db.add(rule)
    db.add(
        DomainEvent(
            organization_id=org_id,
            module_key=rule.module_key,
            event_type="automation.rule_created",
            entity_type="automation_rule",
            severity="INFO",
            title=f"Automation created: {rule.name}",
            summary_json={"schedule_time": rule.schedule_time, "created_by_agent": rule.created_by_agent},
        )
    )
    await db.flush()
    return _serialize_rule(rule, connector)


@router.patch("/automations/rules/{rule_id}", response_model=AutomationRuleOut)
async def update_automation_rule(
    rule_id: int,
    payload: AutomationRuleUpdate,
    user: Annotated[User, Depends(require_permission("task_calendar.manage", "automations.manage", "org.admin"))],
    db: AsyncSession = Depends(get_db),
) -> AutomationRuleOut:
    org = await ensure_default_org_seeded(db)
    org_id = user.organization_id or org.id
    rule = await db.get(AutomationRule, rule_id)
    if rule is None or rule.organization_id != org_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Automation rule not found")

    update_data = payload.model_dump(exclude_unset=True)
    for k, v in update_data.items():
        setattr(rule, k, v)

    rule.next_run_at = (
        compute_next_run_at(
            rule.trigger_type, rule.schedule_time, list(rule.schedule_days or []), rule.timezone
        )
        if rule.is_enabled
        else None
    )
    connector = await db.get(IntegrationConnector, rule.connector_id) if rule.connector_id else None
    await db.flush()
    return _serialize_rule(rule, connector)


@router.delete("/automations/rules/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_automation_rule(
    rule_id: int,
    user: Annotated[User, Depends(require_permission("task_calendar.manage", "automations.manage", "org.admin"))],
    db: AsyncSession = Depends(get_db),
) -> None:
    org = await ensure_default_org_seeded(db)
    org_id = user.organization_id or org.id
    rule = await db.get(AutomationRule, rule_id)
    if rule is None or rule.organization_id != org_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Automation rule not found")
    await db.delete(rule)
    await db.flush()


@router.post("/automations/rules/{rule_id}/run", response_model=AutomationRunResult)
async def run_automation_rule_now(
    rule_id: int,
    user: Annotated[User, Depends(require_permission("task_calendar.manage", "automations.manage", "org.admin"))],
    db: AsyncSession = Depends(get_db),
) -> AutomationRunResult:
    org = await ensure_default_org_seeded(db)
    org_id = user.organization_id or org.id
    rule = await db.get(AutomationRule, rule_id)
    if rule is None or rule.organization_id != org_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Automation rule not found")
    connector = await db.get(IntegrationConnector, rule.connector_id) if rule.connector_id else None
    result = await execute_automation_rule(db, rule, connector)
    return AutomationRunResult(**result)


@router.post("/automations/agent/draft-rule", response_model=AgentDraftRuleResponse)
async def agent_draft_automation_rule(
    payload: AgentDraftRuleRequest,
    user: Annotated[User, Depends(require_permission("task_calendar.manage", "automations.manage", "org.admin"))],
    db: AsyncSession = Depends(get_db),
) -> AgentDraftRuleResponse:
    org = await ensure_default_org_seeded(db)
    org_id = user.organization_id or org.id
    connectors = await ensure_default_connectors_seeded(db, org_id)
    connector_dicts = [
        {
            "id": c.id,
            "provider_key": c.provider_key,
            "display_name": c.display_name,
            "mode": c.mode,
            "config_json": c.config_json or {},
        }
        for c in connectors
    ]
    return draft_automation_rule(payload.prompt, connector_dicts, tz_name=payload.timezone)


# ============================================================================
# TASK CALENDAR
# ============================================================================

@router.get("/tasks", response_model=list[TaskItemOut])
async def list_tasks(
    user: Annotated[User, Depends(require_permission("task_calendar.view", "task_calendar.manage"))],
    db: AsyncSession = Depends(get_db),
    status_filter: Annotated[Optional[str], Query(alias="status")] = None,
) -> list[TaskItemOut]:
    org = await ensure_default_org_seeded(db)
    org_id = user.organization_id or org.id
    stmt = select(TaskItem).where(TaskItem.organization_id == org_id)
    if status_filter:
        stmt = stmt.where(TaskItem.status == status_filter)
    stmt = stmt.order_by(TaskItem.due_at.asc().nulls_last(), TaskItem.created_at.desc()).limit(200)
    rows = (await db.execute(stmt)).scalars().all()
    return [TaskItemOut.model_validate(r) for r in rows]


@router.post("/tasks", response_model=TaskItemOut, status_code=status.HTTP_201_CREATED)
async def create_task(
    payload: TaskItemCreate,
    user: Annotated[User, Depends(require_permission("task_calendar.manage", "org.admin"))],
    db: AsyncSession = Depends(get_db),
) -> TaskItemOut:
    org = await ensure_default_org_seeded(db)
    org_id = user.organization_id or org.id
    task = TaskItem(
        organization_id=org_id,
        title=payload.title,
        description=payload.description,
        module_key=payload.module_key,
        department_id=payload.department_id or user.department_id,
        assignee_id=payload.assignee_id or user.id,
        priority=payload.priority,
        due_at=payload.due_at,
        source_type="MANUAL",
        linked_entity_type=payload.linked_entity_type,
        linked_entity_id=payload.linked_entity_id,
        action_url=payload.action_url,
    )
    db.add(task)
    await db.flush()
    return TaskItemOut.model_validate(task)


@router.patch("/tasks/{task_id}", response_model=TaskItemOut)
async def update_task(
    task_id: int,
    payload: TaskItemUpdate,
    user: Annotated[User, Depends(require_permission("task_calendar.view", "task_calendar.manage"))],
    db: AsyncSession = Depends(get_db),
) -> TaskItemOut:
    org = await ensure_default_org_seeded(db)
    org_id = user.organization_id or org.id
    task = await db.get(TaskItem, task_id)
    if task is None or task.organization_id != org_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(task, k, v)
    await db.flush()
    return TaskItemOut.model_validate(task)


@router.delete("/tasks/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_task(
    task_id: int,
    user: Annotated[User, Depends(require_permission("task_calendar.manage", "org.admin"))],
    db: AsyncSession = Depends(get_db),
) -> None:
    org = await ensure_default_org_seeded(db)
    org_id = user.organization_id or org.id
    task = await db.get(TaskItem, task_id)
    if task is None or task.organization_id != org_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")
    await db.delete(task)
    await db.flush()
