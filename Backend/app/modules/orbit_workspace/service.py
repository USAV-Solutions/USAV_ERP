"""Service layer for Orbit Stage 1: connectors, dashboard layouts, cross-module summary."""
from datetime import date, datetime, timedelta, timezone
import json
import re
from typing import Any, Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.orbit_core import (
    AutomationRule,
    DashboardLayout,
    DomainEvent,
    IntegrationConnector,
    TaskItem,
)
from app.models.purchasing import PurchaseDeliverStatus, PurchaseOrder
from app.models.user import User, UserRole
from app.modules.orbit_workspace.schemas import (
    DashboardWidgetItem,
    DomainEventOut,
    OrbitCrossModuleSummary,
    SavedDashboardLayoutSummary,
)
from app.modules.orders.models import OrderItem, OrderItemStatus

DEFAULT_CONNECTORS: tuple[dict[str, Any], ...] = (
    {
        "provider_key": "shipstation",
        "display_name": "ShipStation",
        "category": "SHIPPING",
        "mode": "SHEET_IMPORT",
        "has_credentials": False,
        "capabilities_json": ["shipping.labels", "shipping.tracking_import"],
        "config_json": {"watch_folder": "", "file_glob": "*shipstation*.csv"},
    },
    {
        "provider_key": "amazon_sp",
        "display_name": "Amazon SP-API",
        "category": "CHANNEL",
        "mode": "SHEET_IMPORT",
        "has_credentials": False,
        "capabilities_json": ["channel.orders", "channel.fba_inventory", "channel.returns"],
        "config_json": {"watch_folder": "", "file_glob": "*amazon*.csv"},
    },
    {
        "provider_key": "ebay_usav",
        "display_name": "eBay (USAV)",
        "category": "CHANNEL",
        "mode": "API_PULL",
        "has_credentials": True,
        "capabilities_json": ["channel.orders", "channel.listings"],
        "config_json": {},
    },
    {
        "provider_key": "ebay_mekong",
        "display_name": "eBay (Mekong)",
        "category": "CHANNEL",
        "mode": "API_PULL",
        "has_credentials": True,
        "capabilities_json": ["channel.orders", "channel.listings"],
        "config_json": {},
    },
    {
        "provider_key": "ebay_dragon",
        "display_name": "eBay (Dragon)",
        "category": "CHANNEL",
        "mode": "API_PULL",
        "has_credentials": True,
        "capabilities_json": ["channel.orders", "channel.listings"],
        "config_json": {},
    },
    {
        "provider_key": "ecwid",
        "display_name": "Ecwid Store",
        "category": "CHANNEL",
        "mode": "API_PULL",
        "has_credentials": True,
        "capabilities_json": ["channel.orders", "channel.listings", "channel.price_sync"],
        "config_json": {},
    },
    {
        "provider_key": "walmart",
        "display_name": "Walmart Marketplace",
        "category": "CHANNEL",
        "mode": "API_PULL",
        "has_credentials": True,
        "capabilities_json": ["channel.orders", "channel.listings"],
        "config_json": {},
    },
    {
        "provider_key": "zoho",
        "display_name": "Zoho Inventory & Books",
        "category": "ERP",
        "mode": "API_PULL",
        "has_credentials": True,
        "capabilities_json": ["erp.items", "erp.orders", "erp.purchase_orders", "erp.contacts"],
        "config_json": {},
    },
    {
        "provider_key": "google_sheets",
        "display_name": "Google Sheets Bridge",
        "category": "SPREADSHEET",
        "mode": "SHEET_IMPORT",
        "has_credentials": False,
        "capabilities_json": ["sheet.import", "sheet.export"],
        "config_json": {"sheet_url": ""},
    },
    {
        "provider_key": "gmail_imap",
        "display_name": "Gmail / IMAP Email",
        "category": "EMAIL",
        "mode": "MANUAL",
        "has_credentials": False,
        "capabilities_json": ["comms.email_intake", "comms.task_extract"],
        "config_json": {"imap_host": ""},
    },
)

SYSTEM_WIDGETS: list[tuple[str, str, int]] = [
    ("orbit_quick_modules", "dashboard.view", 12),
    ("task_calendar_today", "task_calendar.view", 6),
    ("automation_pulse", "dashboard.view", 6),
    ("delayed_po_alerts", "purchasing.view", 12),
    ("best_selling_analytics", "dashboard.view", 12),
]


async def ensure_default_connectors_seeded(
    db: AsyncSession,
    organization_id: int,
) -> list[IntegrationConnector]:
    """Idempotently seed Orbit's default connector rows for an organization."""
    existing = {
        c.provider_key: c
        for c in (
            await db.execute(
                select(IntegrationConnector).where(
                    IntegrationConnector.organization_id == organization_id
                )
            )
        )
        .scalars()
        .all()
    }
    created_any = False
    for spec in DEFAULT_CONNECTORS:
        mode = spec["mode"]
        has_credentials = spec["has_credentials"]
        if spec["provider_key"] == "shipstation" and settings.shipstation_api_key:
            mode = "API_PULL"
            has_credentials = True
        if spec["provider_key"] not in existing:
            conn = IntegrationConnector(
                organization_id=organization_id,
                provider_key=spec["provider_key"],
                display_name=spec["display_name"],
                category=spec["category"],
                mode=mode,
                is_enabled=True,
                has_credentials=has_credentials,
                capabilities_json=list(spec["capabilities_json"]),
                config_json=dict(spec["config_json"]),
            )
            db.add(conn)
            existing[spec["provider_key"]] = conn
            created_any = True
    if created_any:
        await db.flush()
    return sorted(existing.values(), key=lambda c: (c.category, c.display_name))


def default_widgets_for_permissions(permissions: set[str]) -> tuple[list[DashboardWidgetItem], list[str]]:
    available = [wid for wid, perm, _ in SYSTEM_WIDGETS if perm in permissions]
    widgets: list[DashboardWidgetItem] = []
    for idx, (wid, perm, col_span) in enumerate(SYSTEM_WIDGETS):
        if perm in permissions:
            widgets.append(
                DashboardWidgetItem(widget_id=wid, visible=True, col_span=col_span, order=idx)
            )
    return widgets, available


def _build_widget_list(
    specs: list[tuple[str, int, bool]],
    available_set: set[str],
) -> list[DashboardWidgetItem]:
    items: list[DashboardWidgetItem] = []
    seen: set[str] = set()
    order = 0
    for wid, col_span, visible in specs:
        if wid in available_set and wid not in seen:
            items.append(DashboardWidgetItem(widget_id=wid, visible=visible, col_span=col_span, order=order))
            seen.add(wid)
            order += 1
    for wid, _, col_span in SYSTEM_WIDGETS:
        if wid in available_set and wid not in seen:
            items.append(DashboardWidgetItem(widget_id=wid, visible=False, col_span=col_span, order=order))
            seen.add(wid)
            order += 1
    return items


def role_ai_default_layout(user: User, permissions: set[str]) -> SavedDashboardLayoutSummary:
    """AI-tailored default dashboard preset chosen automatically by user role."""
    _, available_ids = default_widgets_for_permissions(permissions)
    avail = set(available_ids)
    role_val = user.role.value if isinstance(user.role, UserRole) else str(user.role)

    if role_val == "SALES_REP":
        name = "AI Default — Sales & Revenue"
        desc = "Prioritizes revenue KPIs, best-selling SKUs, and platform performance."
        specs = [
            ("best_selling_analytics", 12, True),
            ("orbit_quick_modules", 12, True),
            ("task_calendar_today", 6, True),
            ("automation_pulse", 6, True),
            ("delayed_po_alerts", 12, False),
        ]
    elif role_val in ("WAREHOUSE_OP", "PACKER"):
        name = "AI Default — Floor Operations"
        desc = "Focused on today's tasks, delayed POs, and quick floor module shortcuts."
        specs = [
            ("task_calendar_today", 6, True),
            ("delayed_po_alerts", 6, True),
            ("orbit_quick_modules", 12, True),
            ("automation_pulse", 12, True),
            ("best_selling_analytics", 12, False),
        ]
    elif role_val == "ACCOUNTANT":
        name = "AI Default — Finance & Margins"
        desc = "Highlights gross margin analytics, returns, and pending tasks."
        specs = [
            ("best_selling_analytics", 12, True),
            ("task_calendar_today", 12, True),
            ("orbit_quick_modules", 12, False),
            ("automation_pulse", 6, False),
            ("delayed_po_alerts", 12, False),
        ]
    else:
        name = "AI Default — Executive"
        desc = "Full cross-module view for Administrators and leadership."
        specs = [
            ("orbit_quick_modules", 12, True),
            ("task_calendar_today", 6, True),
            ("automation_pulse", 6, True),
            ("delayed_po_alerts", 12, True),
            ("best_selling_analytics", 12, True),
        ]

    return SavedDashboardLayoutSummary(
        id=None,
        preset_key="role_ai_default",
        name=name,
        kind="ROLE_AI_DEFAULT",
        description=desc,
        is_active=False,
        widgets=_build_widget_list(specs, avail),
    )


def list_builtin_dashboard_presets(user: User, permissions: set[str]) -> list[SavedDashboardLayoutSummary]:
    """Return built-in AI layout presets filtered by user's live permissions."""
    _, available_ids = default_widgets_for_permissions(permissions)
    avail = set(available_ids)
    role_default = role_ai_default_layout(user, permissions)

    presets = [
        role_default,
        SavedDashboardLayoutSummary(
            id=None,
            preset_key="ai_ops_purchasing",
            name="Operations & Purchasing Focus",
            kind="PRESET",
            description="Delayed PO alerts, tasks, and automation pulse front and center.",
            widgets=_build_widget_list(
                [
                    ("delayed_po_alerts", 12, True),
                    ("task_calendar_today", 6, True),
                    ("automation_pulse", 6, True),
                    ("orbit_quick_modules", 12, True),
                    ("best_selling_analytics", 12, False),
                ],
                avail,
            ),
        ),
        SavedDashboardLayoutSummary(
            id=None,
            preset_key="ai_sales_analytics",
            name="Sales & Revenue Focus",
            kind="PRESET",
            description="Clean view centered on revenue, margins, and top-selling SKUs.",
            widgets=_build_widget_list(
                [
                    ("best_selling_analytics", 12, True),
                    ("orbit_quick_modules", 12, True),
                    ("task_calendar_today", 6, False),
                    ("automation_pulse", 6, False),
                    ("delayed_po_alerts", 12, False),
                ],
                avail,
            ),
        ),
        SavedDashboardLayoutSummary(
            id=None,
            preset_key="ai_minimal_focus",
            name="Minimal Daily Focus",
            kind="PRESET",
            description="Distraction-free daily queue with tasks and live events only.",
            widgets=_build_widget_list(
                [
                    ("task_calendar_today", 6, True),
                    ("automation_pulse", 6, True),
                    ("orbit_quick_modules", 12, False),
                    ("delayed_po_alerts", 12, False),
                    ("best_selling_analytics", 12, False),
                ],
                avail,
            ),
        ),
    ]
    return presets


def _detect_saved_layout_kind(raw_items: list[dict[str, Any]], name: str) -> str:
    if raw_items and isinstance(raw_items[0], dict):
        cfg = raw_items[0].get("config") or {}
        if isinstance(cfg, dict) and cfg.get("_layout_kind") in ("AI", "CUSTOM"):
            return str(cfg["_layout_kind"])
    if "ai " in (name or "").lower() or name.startswith("AI:"):
        return "AI"
    return "CUSTOM"


def generate_ai_dashboard_layout(
    prompt: str,
    permissions: set[str],
) -> tuple[str, str, list[DashboardWidgetItem], str]:
    """
    Generate a tailored dashboard layout from natural language.
    Uses a fast deterministic parser first and optionally enhances via Gemini if configured.
    """
    _, available_ids = default_widgets_for_permissions(permissions)
    avail = set(available_ids)
    lower = prompt.lower()

    include_sales = any(k in lower for k in ("sales", "revenue", "profit", "margin", "best selling", "sku", "analytics"))
    include_po = any(k in lower for k in ("po", "purchasing", "delayed", "vendor", "receiving", "alert"))
    include_tasks = any(k in lower for k in ("task", "calendar", "todo", "reminder", "daily"))
    include_pulse = any(k in lower for k in ("automation", "event", "pulse", "connector", "api", "rule"))
    include_nav = any(k in lower for k in ("module", "quick", "navigation", "launcher", "shortcut"))

    hide_sales = any(k in lower for k in ("hide sales", "no sales", "without sales", "hide best", "hide table", "minimal", "compact", "clean"))
    hide_po = any(k in lower for k in ("hide po", "no po", "hide purchasing"))
    hide_pulse = any(k in lower for k in ("hide event", "hide automation", "no pulse"))
    hide_nav = any(k in lower for k in ("hide module", "no module", "minimal", "compact"))

    # If user didn't mention any specific focus, keep a balanced set
    explicit_any = include_sales or include_po or include_tasks or include_pulse or include_nav
    if not explicit_any:
        include_tasks = True
        include_pulse = True
        include_nav = True
        include_po = True
        include_sales = not hide_sales

    if hide_sales:
        include_sales = False
    if hide_po:
        include_po = False
    if hide_pulse:
        include_pulse = False
    if hide_nav:
        include_nav = False

    ordered: list[tuple[str, int, bool]] = []
    if include_po:
        ordered.append(("delayed_po_alerts", 12, True))
    if include_tasks and include_pulse:
        ordered.append(("task_calendar_today", 6, True))
        ordered.append(("automation_pulse", 6, True))
    elif include_tasks:
        ordered.append(("task_calendar_today", 12, True))
    elif include_pulse:
        ordered.append(("automation_pulse", 12, True))
    if include_nav:
        ordered.append(("orbit_quick_modules", 12, True))
    if include_sales:
        ordered.append(("best_selling_analytics", 12, True))

    if not ordered:
        ordered.append(("task_calendar_today", 12, True))

    # Build a crisp human-readable name
    tags: list[str] = []
    if include_po:
        tags.append("POs")
    if include_tasks:
        tags.append("Tasks")
    if include_sales:
        tags.append("Sales")
    if include_pulse:
        tags.append("Pulse")
    label = " + ".join(tags[:3]) if tags else "Custom"
    name = f"AI: {label} Focus"
    description = f"Created from prompt: \"{prompt.strip()[:120]}\""
    parser_used = "deterministic"

    widgets = _build_widget_list(ordered, avail)

    if settings.gemini_api_key:
        try:
            from google import genai  # type: ignore

            client = genai.Client(api_key=settings.gemini_api_key)
            sys_prompt = (
                "Return ONLY JSON with keys: name (max 48 chars), description (max 120 chars), "
                "widgets (list of {widget_id, visible, col_span (6 or 12), order}). "
                f"Allowed widget_ids: {sorted(avail)}. User request: {prompt}"
            )
            resp = client.models.generate_content(
                model=settings.gemini_model_name or "gemini-2.5-flash",
                contents=sys_prompt,
            )
            raw_text = (getattr(resp, "text", "") or "").strip()
            m = re.search(r"\{.*\}", raw_text, re.DOTALL)
            if m:
                parsed = json.loads(m.group(0))
                if parsed.get("name"):
                    name = str(parsed["name"])[:60]
                if parsed.get("description"):
                    description = str(parsed["description"])[:160]
                if isinstance(parsed.get("widgets"), list):
                    valid: list[DashboardWidgetItem] = []
                    seen: set[str] = set()
                    for idx, item in enumerate(parsed["widgets"]):
                        wid = item.get("widget_id")
                        if wid in avail and wid not in seen:
                            col = 6 if item.get("col_span") == 6 else 12
                            valid.append(
                                DashboardWidgetItem(
                                    widget_id=wid,
                                    visible=bool(item.get("visible", True)),
                                    col_span=col,
                                    order=idx,
                                )
                            )
                            seen.add(wid)
                    if valid:
                        widgets = valid
                        parser_used = "gemini"
        except Exception:
            pass

    if widgets:
        cfg = dict(widgets[0].config or {})
        cfg["_layout_kind"] = "AI"
        widgets[0].config = cfg

    return name, description, widgets, parser_used


async def resolve_dashboard_layout_bundle(
    db: AsyncSession,
    organization_id: int,
    user: User,
    permissions: set[str],
) -> dict[str, Any]:
    """Return active dashboard layout plus all selectable presets & saved layouts."""
    _, available_ids = default_widgets_for_permissions(permissions)
    available_set = set(available_ids)
    presets = list_builtin_dashboard_presets(user, permissions)
    role_ai_default = presets[0]

    user_rows = (
        await db.execute(
            select(DashboardLayout)
            .where(
                DashboardLayout.organization_id == organization_id,
                DashboardLayout.user_id == user.id,
            )
            .order_by(DashboardLayout.is_default.desc(), DashboardLayout.updated_at.desc())
        )
    ).scalars().all()

    active_row = next((r for r in user_rows if r.is_default), None) or (user_rows[0] if user_rows else None)

    saved_summaries: list[SavedDashboardLayoutSummary] = []
    for p in presets:
        saved_summaries.append(p.model_copy(update={"is_active": False}))
    for row in user_rows:
        merged = _merge_saved_widgets(row.widgets_json or [], role_ai_default.widgets, available_set)
        saved_summaries.append(
            SavedDashboardLayoutSummary(
                id=row.id,
                preset_key=None,
                name=row.name,
                kind=_detect_saved_layout_kind(row.widgets_json or [], row.name),  # type: ignore[arg-type]
                description="Saved personal layout",
                is_active=(active_row is not None and row.id == active_row.id),
                widgets=merged,
            )
        )

    if active_row and active_row.widgets_json:
        merged = _merge_saved_widgets(active_row.widgets_json, role_ai_default.widgets, available_set)
        return {
            "source": "USER",
            "name": active_row.name,
            "active_layout_id": active_row.id,
            "active_preset_key": None,
            "active_kind": _detect_saved_layout_kind(active_row.widgets_json, active_row.name),
            "widgets": merged,
            "available_widget_ids": available_ids,
            "saved_layouts": saved_summaries,
        }

    # Check org role default layout if no personal layout is active
    if user.custom_role_id is not None:
        role_row = (
            await db.execute(
                select(DashboardLayout)
                .where(
                    DashboardLayout.organization_id == organization_id,
                    DashboardLayout.role_id == user.custom_role_id,
                    DashboardLayout.user_id.is_(None),
                )
                .order_by(DashboardLayout.updated_at.desc())
            )
        ).scalars().first()
        if role_row and role_row.widgets_json:
            merged = _merge_saved_widgets(role_row.widgets_json, role_ai_default.widgets, available_set)
            return {
                "source": "ROLE",
                "name": role_row.name,
                "active_layout_id": role_row.id,
                "active_preset_key": None,
                "active_kind": "ROLE_AI_DEFAULT",
                "widgets": merged,
                "available_widget_ids": available_ids,
                "saved_layouts": saved_summaries,
            }

    # Mark AI Role Default as active
    saved_summaries[0].is_active = True
    return {
        "source": "SYSTEM",
        "name": role_ai_default.name,
        "active_layout_id": None,
        "active_preset_key": role_ai_default.preset_key,
        "active_kind": "ROLE_AI_DEFAULT",
        "widgets": role_ai_default.widgets,
        "available_widget_ids": available_ids,
        "saved_layouts": saved_summaries,
    }


async def resolve_dashboard_layout(
    db: AsyncSession,
    organization_id: int,
    user: User,
    permissions: set[str],
) -> tuple[str, str, list[DashboardWidgetItem], list[str]]:
    """Backwards-compatible tuple wrapper around resolve_dashboard_layout_bundle."""
    bundle = await resolve_dashboard_layout_bundle(db, organization_id, user, permissions)
    return bundle["source"], bundle["name"], bundle["widgets"], bundle["available_widget_ids"]


def _merge_saved_widgets(
    raw_items: list[dict[str, Any]],
    system_widgets: list[DashboardWidgetItem],
    available_set: set[str],
) -> list[DashboardWidgetItem]:
    result: list[DashboardWidgetItem] = []
    seen: set[str] = set()
    for raw in raw_items:
        wid = raw.get("widget_id")
        if wid in available_set and wid not in seen:
            result.append(DashboardWidgetItem.model_validate(raw))
            seen.add(wid)
    # Append any newly introduced permitted widgets not yet saved
    next_order = len(result)
    for sw in system_widgets:
        if sw.widget_id not in seen:
            result.append(sw.model_copy(update={"order": next_order}))
            next_order += 1
    result.sort(key=lambda w: w.order)
    return result


async def get_cross_module_summary(
    db: AsyncSession,
    organization_id: int,
) -> OrbitCrossModuleSummary:
    """Gather fast cross-module counts and recent domain events for the Dashboard."""
    now = datetime.now(timezone.utc)
    end_of_today = datetime(now.year, now.month, now.day, 23, 59, 59, tzinfo=timezone.utc)
    delayed_cutoff = date.today() - timedelta(days=6)

    open_tasks = int(
        (
            await db.execute(
                select(func.count(TaskItem.id)).where(
                    TaskItem.organization_id == organization_id,
                    TaskItem.status != "DONE",
                )
            )
        ).scalar()
        or 0
    )
    due_tasks_today = int(
        (
            await db.execute(
                select(func.count(TaskItem.id)).where(
                    TaskItem.organization_id == organization_id,
                    TaskItem.status != "DONE",
                    TaskItem.due_at.is_not(None),
                    TaskItem.due_at <= end_of_today,
                )
            )
        ).scalar()
        or 0
    )
    unmatched_orders = 0
    try:
        unmatched_orders = int(
            (
                await db.execute(
                    select(func.count(OrderItem.id)).where(OrderItem.status == OrderItemStatus.UNMATCHED)
                )
            ).scalar()
            or 0
        )
    except Exception:
        unmatched_orders = 0

    delayed_pos = 0
    try:
        delayed_pos = int(
            (
                await db.execute(
                    select(func.count(PurchaseOrder.id)).where(
                        PurchaseOrder.deliver_status == PurchaseDeliverStatus.UNRECEIVED,
                        PurchaseOrder.order_date <= delayed_cutoff,
                    )
                )
            ).scalar()
            or 0
        )
    except Exception:
        delayed_pos = 0

    connectors = (
        await db.execute(
            select(IntegrationConnector).where(IntegrationConnector.organization_id == organization_id)
        )
    ).scalars().all()
    active_connectors = sum(1 for c in connectors if c.is_enabled)
    api_count = sum(1 for c in connectors if c.is_enabled and c.mode in ("API_PULL", "WEBHOOK"))
    non_api_count = sum(1 for c in connectors if c.is_enabled and c.mode in ("MANUAL", "SHEET_IMPORT"))

    active_automations = int(
        (
            await db.execute(
                select(func.count(AutomationRule.id)).where(
                    AutomationRule.organization_id == organization_id,
                    AutomationRule.is_enabled.is_(True),
                )
            )
        ).scalar()
        or 0
    )

    events = (
        await db.execute(
            select(DomainEvent)
            .where(DomainEvent.organization_id == organization_id)
            .order_by(DomainEvent.occurred_at.desc())
            .limit(10)
        )
    ).scalars().all()

    return OrbitCrossModuleSummary(
        due_tasks_today=due_tasks_today,
        open_tasks=open_tasks,
        unmatched_orders=unmatched_orders,
        delayed_pos=delayed_pos,
        active_connectors=active_connectors,
        api_connectors_count=api_count,
        sheet_or_manual_connectors_count=non_api_count,
        active_automations=active_automations,
        recent_events=[DomainEventOut.model_validate(e) for e in events],
    )
