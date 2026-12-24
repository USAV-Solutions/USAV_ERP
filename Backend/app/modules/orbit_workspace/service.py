"""Service layer for Orbit Stage 1: connectors, dashboard layouts, cross-module summary."""
from datetime import date, datetime, timedelta, timezone
from typing import Any, Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.orbit_core import (
    AutomationRule,
    DashboardLayout,
    DomainEvent,
    IntegrationConnector,
    TaskItem,
)
from app.models.purchasing import PurchaseDeliverStatus, PurchaseOrder
from app.models.user import User
from app.modules.orbit_workspace.schemas import (
    DashboardWidgetItem,
    DomainEventOut,
    OrbitCrossModuleSummary,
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
        if spec["provider_key"] not in existing:
            conn = IntegrationConnector(
                organization_id=organization_id,
                provider_key=spec["provider_key"],
                display_name=spec["display_name"],
                category=spec["category"],
                mode=spec["mode"],
                is_enabled=True,
                has_credentials=spec["has_credentials"],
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


async def resolve_dashboard_layout(
    db: AsyncSession,
    organization_id: int,
    user: User,
    permissions: set[str],
) -> tuple[str, str, list[DashboardWidgetItem], list[str]]:
    """
    Resolve dashboard layout using fallback chain:
    User personal layout -> Role default layout -> System fallback.
    """
    system_widgets, available_ids = default_widgets_for_permissions(permissions)
    available_set = set(available_ids)

    # 1. User personal layout
    user_layout = (
        await db.execute(
            select(DashboardLayout)
            .where(
                DashboardLayout.organization_id == organization_id,
                DashboardLayout.user_id == user.id,
            )
            .order_by(DashboardLayout.updated_at.desc())
        )
    ).scalars().first()
    if user_layout and user_layout.widgets_json:
        filtered = _merge_saved_widgets(user_layout.widgets_json, system_widgets, available_set)
        return "USER", user_layout.name, filtered, available_ids

    # 2. Role default layout
    if user.custom_role_id is not None:
        role_layout = (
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
        if role_layout and role_layout.widgets_json:
            filtered = _merge_saved_widgets(role_layout.widgets_json, system_widgets, available_set)
            return "ROLE", role_layout.name, filtered, available_ids

    return "SYSTEM", "Default Orbit Workspace", system_widgets, available_ids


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
