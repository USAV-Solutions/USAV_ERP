"""Unit tests for Orbit Stage 1: scheduler, dual-mode execution, AI rule drafter, and routes."""
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.models.orbit_core import AutomationRule, DomainEvent, ImportJob, IntegrationConnector, TaskItem
from app.modules.orbit_workspace import orbit_workspace_router
from app.modules.orbit_workspace.agent_rule_drafter import draft_automation_rule
from app.modules.orbit_workspace.scheduler import compute_next_run_at, execute_automation_rule


def test_orbit_router_exposes_stage1_endpoints():
    paths = {route.path for route in orbit_workspace_router.routes}
    assert "/dashboard/layout" in paths
    assert "/dashboard/layout/reset" in paths
    assert "/dashboard/orbit-summary" in paths
    assert "/dashboard/tabs" in paths
    assert "/admin/connectors" in paths
    assert "/admin/connectors/{connector_id}" in paths
    assert "/admin/connectors/import-jobs/upload" in paths
    assert "/automations/rules" in paths
    assert "/automations/rules/{rule_id}/run" in paths
    assert "/automations/agent/draft-rule" in paths
    assert "/tasks" in paths


def test_compute_next_run_at_daily_weekday_and_tz_fallback():
    now = datetime(2026, 12, 25, 10, 0, 0, tzinfo=timezone.utc)  # Friday 10:00 UTC

    # Same day later in UTC
    next_daily = compute_next_run_at("SCHEDULE_DAILY", "12:30", [], "UTC", now_utc=now)
    assert next_daily == datetime(2026, 12, 25, 12, 30, 0, tzinfo=timezone.utc)

    # Past time on Friday for weekdays -> jumps to Monday 08:30 UTC
    next_weekday = compute_next_run_at(
        "SCHEDULE_WEEKLY", "08:30", ["MON", "TUE", "WED", "THU", "FRI"], "UTC", now_utc=now
    )
    assert next_weekday == datetime(2026, 12, 28, 8, 30, 0, tzinfo=timezone.utc)

    # Invalid timezone gracefully falls back to UTC without crashing
    next_fallback = compute_next_run_at("SCHEDULE_DAILY", "11:00", [], "Invalid/Timezone_XYZ", now_utc=now)
    assert next_fallback == datetime(2026, 12, 25, 11, 0, 0, tzinfo=timezone.utc)


def test_draft_automation_rule_deterministic_nl_parsing():
    connectors = [
        {
            "id": 9,
            "provider_key": "shipstation",
            "display_name": "ShipStation",
            "mode": "SHEET_IMPORT",
            "config_json": {"watch_folder": "C:/drops", "file_glob": "*shipstation*.csv"},
        }
    ]
    res = draft_automation_rule(
        "Every weekday at 8:30 AM import ShipStation CSV",
        connectors,
        tz_name="UTC",
    )
    assert res.matched_provider_key == "shipstation"
    assert res.draft.connector_id == 9
    assert res.draft.schedule_time == "08:30"
    assert res.draft.trigger_type == "SCHEDULE_WEEKLY"
    assert res.draft.schedule_days == ["MON", "TUE", "WED", "THU", "FRI"]
    assert res.draft.non_api_action_type == "IMPORT_WATCH_FOLDER"
    assert res.draft.auto_upgrade_on_api is True
    assert res.draft.created_by_agent is True


@pytest.mark.asyncio
async def test_execute_rule_non_api_task_and_missing_watch_folder():
    added = []
    db = AsyncMock()
    db.add = MagicMock(side_effect=added.append)
    db.flush = AsyncMock()

    # 1. CREATE_CALENDAR_TASK spawns TaskItem + DomainEvent
    rule_task = AutomationRule(
        id=1,
        organization_id=1,
        name="Morning Ops Check",
        module_key="task_calendar",
        trigger_type="SCHEDULE_DAILY",
        schedule_time="08:00",
        schedule_days=[],
        timezone="UTC",
        non_api_action_type="CREATE_CALENDAR_TASK",
        api_action_type="CONNECTOR_SYNC",
        auto_upgrade_on_api=True,
        action_config_json={"task_title": "Check unshipped orders", "action_url": "/orders"},
        is_enabled=True,
    )
    now = datetime(2026, 12, 24, 8, 0, 0, tzinfo=timezone.utc)
    res1 = await execute_automation_rule(db, rule_task, None, now_utc=now)
    assert res1["execution_mode"] == "NON_API"
    assert res1["status"] == "COMPLETED"
    assert any(isinstance(obj, TaskItem) and obj.title == "Check unshipped orders" for obj in added)
    assert any(isinstance(obj, DomainEvent) for obj in added)

    # 2. IMPORT_WATCH_FOLDER with missing path -> NEEDS_MANUAL_ACTION + HIGH priority TaskItem
    added.clear()
    connector_sheet = IntegrationConnector(
        id=10,
        organization_id=1,
        provider_key="shipstation",
        display_name="ShipStation",
        category="SHIPPING",
        mode="SHEET_IMPORT",
        is_enabled=True,
        has_credentials=False,
    )
    rule_folder = AutomationRule(
        id=2,
        organization_id=1,
        name="ShipStation CSV Import",
        module_key="orders",
        connector_id=10,
        trigger_type="SCHEDULE_DAILY",
        schedule_time="08:30",
        schedule_days=[],
        timezone="UTC",
        non_api_action_type="IMPORT_WATCH_FOLDER",
        api_action_type="CONNECTOR_SYNC",
        auto_upgrade_on_api=True,
        action_config_json={"watch_folder": "Z:/nonexistent_orbit_folder_xyz", "file_glob": "*.csv"},
        is_enabled=True,
    )
    res2 = await execute_automation_rule(db, rule_folder, connector_sheet, now_utc=now)
    assert res2["execution_mode"] == "NON_API"
    assert res2["status"] == "NEEDS_MANUAL_ACTION"
    assert any(isinstance(obj, ImportJob) and obj.status == "NEEDS_MANUAL_ACTION" for obj in added)
    assert any(isinstance(obj, TaskItem) and obj.priority == "HIGH" for obj in added)


@pytest.mark.asyncio
async def test_execute_rule_auto_upgrades_when_connector_switches_to_api():
    added = []
    db = AsyncMock()
    db.add = MagicMock(side_effect=added.append)
    db.flush = AsyncMock()

    connector_api = IntegrationConnector(
        id=10,
        organization_id=1,
        provider_key="shipstation",
        display_name="ShipStation",
        category="SHIPPING",
        mode="API_PULL",
        is_enabled=True,
        has_credentials=True,
    )
    rule = AutomationRule(
        id=2,
        organization_id=1,
        name="ShipStation Daily Sync",
        module_key="orders",
        connector_id=10,
        trigger_type="SCHEDULE_DAILY",
        schedule_time="08:30",
        schedule_days=[],
        timezone="UTC",
        non_api_action_type="IMPORT_WATCH_FOLDER",
        api_action_type="CONNECTOR_SYNC",
        auto_upgrade_on_api=True,
        action_config_json={},
        is_enabled=True,
    )
    now = datetime(2026, 12, 24, 8, 30, 0, tzinfo=timezone.utc)
    res = await execute_automation_rule(db, rule, connector_api, now_utc=now)
    assert res["execution_mode"] == "API_AUTO"
    assert res["status"] == "COMPLETED"
    assert connector_api.last_status == "SYNCED"
    assert connector_api.last_sync_at == now
    assert any(isinstance(obj, ImportJob) and obj.source_type == "API_PULL" for obj in added)
    assert any(isinstance(obj, DomainEvent) and obj.event_type == "automation.api_sync_triggered" for obj in added)


def test_orbit_mail_routes_registered():
    paths = {route.path for route in orbit_workspace_router.routes}
    assert "/mail/providers/status" in paths
    assert "/mail/oauth/google/start" in paths
    assert "/mail/oauth/zoho/start" in paths
    assert "/mail/accounts/imap" in paths
    assert "/mail/messages" in paths
    assert "/mail/agent/scan" in paths
    assert "/mail/messages/{message_id}/approve-task" in paths


def test_macro_triage_bilingual_and_custom_rules():
    from app.modules.orbit_workspace.mail_triage import classify_email_macro

    # Bilingual internal / urgent -> FOCUS
    b1, _, _ = classify_email_macro("son@usavsolutions.com", "Sơn, Usav", "KHẨN – Rà soát đơn hàng", "Ưu tiên xử lý")
    assert b1 == "FOCUS"

    b2, _, _ = classify_email_macro("info@usavsolutions.com", "Usav", "[TASK-VN] Create Listings", "Bose")
    assert b2 == "FOCUS"

    # Platform alert -> SIGNAL
    b3, _, _ = classify_email_macro("noreply@brightdata.com", "Bright Data", "Important Notice Regarding Service Restrictions", "")
    assert b3 == "SIGNAL"

    # Promotional -> NOISE
    b4, _, _ = classify_email_macro("offers@alibaba.com", "Alibaba", "nhu cầu lớn [Xu hướng]: Khám phá", "Unsubscribe")
    assert b4 == "NOISE"

    # Custom rule overrides default
    rule = SimpleNamespace(is_enabled=True, name="VIP Vendor", match_sender="alibaba.com", match_subject=None, target_bucket="FOCUS")
    b5, reason5, conf5 = classify_email_macro("offers@alibaba.com", "Alibaba", "nhu cầu lớn", "", custom_rules=[rule])
    assert b5 == "FOCUS"
    assert "VIP Vendor" in reason5
    assert conf5 == 99


def test_working_hours_gating_and_task_suggestion():
    from app.modules.orbit_workspace.mail_triage import is_within_working_hours, suggest_task_from_email

    wh = {"enabled": True, "start": "08:00", "end": "18:00", "days": ["MON", "TUE", "WED", "THU", "FRI"], "timezone": "UTC"}
    # Friday 10:00 UTC -> inside
    assert is_within_working_hours(wh, datetime(2026, 12, 25, 10, 0, tzinfo=timezone.utc)) is True
    # Friday 20:00 UTC -> outside
    assert is_within_working_hours(wh, datetime(2026, 12, 25, 20, 0, tzinfo=timezone.utc)) is False
    # Saturday 10:00 UTC -> outside
    assert is_within_working_hours(wh, datetime(2026, 12, 26, 10, 0, tzinfo=timezone.utc)) is False

    # Urgent Vietnamese email produces URGENT task in orders module
    sug = suggest_task_from_email(
        subject="KHẨN – Rà soát và ưu tiên xử lý đơn hàng",
        snippet="Danh sách đơn hàng cần xử lý",
        sender_name="Sơn, Usav",
        triage_bucket="FOCUS",
        now_utc=datetime(2026, 12, 25, 10, 0, tzinfo=timezone.utc),
    )
    assert sug is not None
    assert sug["priority"] == "URGENT"
    assert sug["module_key"] == "orders"
    assert sug["status"] == "PENDING"

    # NOISE email produces no task suggestion
    assert suggest_task_from_email("Alibaba sale", "Unsubscribe", "Alibaba", "NOISE") is None


def test_ai_dashboard_layout_generator_and_role_defaults():
    from app.models.user import UserRole
    from app.modules.orbit_workspace.service import generate_ai_dashboard_layout, role_ai_default_layout

    perms = {"dashboard.view", "task_calendar.view", "purchasing.view"}

    admin_def = role_ai_default_layout(SimpleNamespace(role=UserRole.ADMIN), perms)
    assert "Executive" in admin_def.name

    wh_def = role_ai_default_layout(SimpleNamespace(role=UserRole.WAREHOUSE_OP), perms)
    assert "Floor" in wh_def.name
    wh_by_id = {w.widget_id: w for w in wh_def.widgets}
    assert wh_by_id["best_selling_analytics"].visible is False

    name, desc, widgets, parser = generate_ai_dashboard_layout(
        "Focus on delayed POs and today's tasks, hide sales table",
        perms,
    )
    by_id = {w.widget_id: w for w in widgets}
    assert "POs" in name and "Tasks" in name
    assert by_id["delayed_po_alerts"].visible is True
    assert by_id["task_calendar_today"].visible is True
    assert by_id["best_selling_analytics"].visible is False
    assert parser in ("deterministic", "gemini")
