"""
Canonical ERP Module Registry and Legacy Role Permission Mapping.

Every module declares its permission keys and default fine-tuning config so
both the backend RBAC engine and the Admin Organization Studio stay in sync.
"""
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class PermissionSpec:
    key: str
    description: str


@dataclass(frozen=True)
class ModuleSpec:
    key: str
    name: str
    section: str
    description: str
    permissions: tuple[PermissionSpec, ...]
    default_config: dict[str, Any] = field(default_factory=dict)


MODULE_REGISTRY: tuple[ModuleSpec, ...] = (
    ModuleSpec(
        key="dashboard",
        name="Dashboard & Analytics",
        section="Workspace",
        description="Executive KPIs, best-selling analytics, and customizable role dashboards.",
        permissions=(
            PermissionSpec("dashboard.view", "View workspace dashboard and metrics"),
            PermissionSpec("dashboard.customize_role", "Edit default dashboard layouts for a role"),
        ),
        default_config={"default_date_window_days": 30},
    ),
    ModuleSpec(
        key="task_calendar",
        name="Task Calendar",
        section="Workspace",
        description="Unified task schedule, SLA reminders, and scheduled automation triggers.",
        permissions=(
            PermissionSpec("task_calendar.view", "View tasks and calendar schedule"),
            PermissionSpec("task_calendar.manage", "Create, update, and complete tasks"),
        ),
        default_config={"default_timezone": "America/Los_Angeles"},
    ),
    ModuleSpec(
        key="orbit",
        name="Orbit Catalog Graph",
        section="Workspace",
        description="Interactive product family, variant, and listing relationship graph.",
        permissions=(
            PermissionSpec("orbit.view", "View Orbit catalog graph"),
            PermissionSpec("orbit.edit", "Modify catalog relationships and dedup reviews"),
        ),
        default_config={"enable_3d_galaxy": True},
    ),
    ModuleSpec(
        key="warehouse",
        name="Warehouse & Scanning",
        section="Warehouse",
        description="Warehouse operations, barcode scanning, photo station, AI diagnostics, and EOD verification.",
        permissions=(
            PermissionSpec("warehouse.view", "View warehouse operations and stock lookup"),
            PermissionSpec("warehouse.scan", "Operate barcode scanner and photo station"),
            PermissionSpec("warehouse.eod", "Perform end-of-day shipping verification"),
        ),
        default_config={"require_eod_photo": False, "enable_ai_diagnostics": True},
    ),
    ModuleSpec(
        key="inventory",
        name="Inventory Management",
        section="Catalog",
        description="Product families, identities, variants, stock levels, and Zoho inventory sync.",
        permissions=(
            PermissionSpec("inventory.view", "View product catalog and inventory stock"),
            PermissionSpec("inventory.write", "Create and edit products, variants, and stock"),
        ),
        default_config={"low_stock_threshold": 5},
    ),
    ModuleSpec(
        key="listings",
        name="Marketplace Listings",
        section="Catalog",
        description="Active marketplace listings and new listing creation workflows (eBay, Amazon, Walmart).",
        permissions=(
            PermissionSpec("listings.view", "View active marketplace listings"),
            PermissionSpec("listings.create", "Create and publish new marketplace listings"),
        ),
        default_config={"default_dispatch_days": 1},
    ),
    ModuleSpec(
        key="orders",
        name="Orders & Fulfillment",
        section="Operations",
        description="Multi-platform order management, tracking sync, FBA imports, and Zoho order sync.",
        permissions=(
            PermissionSpec("orders.view", "View orders and fulfillment status"),
            PermissionSpec("orders.manage", "Edit orders, resolve items, and trigger syncs"),
        ),
        default_config={"auto_hold_unmatched": True},
    ),
    ModuleSpec(
        key="returns",
        name="Returns & RMAs",
        section="Operations",
        description="Customer returns intake, RMA matching, and refund tracking.",
        permissions=(
            PermissionSpec("returns.view", "View return records and RMAs"),
            PermissionSpec("returns.manage", "Process and reconcile return records"),
        ),
        default_config={},
    ),
    ModuleSpec(
        key="purchasing",
        name="Purchasing & Vendors",
        section="Operations",
        description="Purchase orders, vendor management, and receiving workflows.",
        permissions=(
            PermissionSpec("purchasing.view", "View purchase orders and vendors"),
            PermissionSpec("purchasing.manage", "Create, edit, and receive purchase orders"),
        ),
        default_config={"delayed_po_alert_days": 6},
    ),
    ModuleSpec(
        key="accounting",
        name="Accounting & Finance",
        section="Finance",
        description="Financial reports and bank statement PDF-to-CSV conversion.",
        permissions=(
            PermissionSpec("accounting.view", "View accounting reports"),
            PermissionSpec("accounting.convert", "Use bank statement conversion tools"),
        ),
        default_config={},
    ),
    ModuleSpec(
        key="admin",
        name="Organization & Administration",
        section="Admin",
        description="Organization setup, departments, dynamic roles, API connectors, automations, and user management.",
        permissions=(
            PermissionSpec("users.manage_org", "Manage all users across the organization"),
            PermissionSpec("users.manage_dept", "Manage staff accounts within own department"),
            PermissionSpec("org.admin", "Manage departments, roles, permissions, and modules"),
            PermissionSpec("connectors.manage", "Manage API connectors and sheet/CSV imports"),
            PermissionSpec("automations.manage", "Create and manage scheduled automation rules"),
        ),
        default_config={},
    ),
)

MODULE_BY_KEY: dict[str, ModuleSpec] = {m.key: m for m in MODULE_REGISTRY}

ALL_PERMISSION_SPECS: tuple[PermissionSpec, ...] = tuple(
    perm for mod in MODULE_REGISTRY for perm in mod.permissions
)

ALL_PERMISSION_KEYS: set[str] = {p.key for p in ALL_PERMISSION_SPECS}

# Backwards-compatible mapping from legacy UserRole enum values to permission keys
LEGACY_ROLE_PERMISSIONS: dict[str, set[str]] = {
    "ADMIN": set(ALL_PERMISSION_KEYS),
    "WAREHOUSE_OP": {
        "dashboard.view",
        "task_calendar.view",
        "task_calendar.manage",
        "orbit.view",
        "warehouse.view",
        "warehouse.scan",
        "warehouse.eod",
        "orders.view",
        "returns.view",
        "purchasing.view",
    },
    "PACKER": {
        "task_calendar.view",
        "warehouse.view",
        "warehouse.scan",
        "warehouse.eod",
        "orders.view",
    },
    "SALES_REP": {
        "dashboard.view",
        "task_calendar.view",
        "task_calendar.manage",
        "orbit.view",
        "orbit.edit",
        "inventory.view",
        "inventory.write",
        "listings.view",
        "listings.create",
        "orders.view",
        "orders.manage",
        "returns.view",
        "returns.manage",
        "purchasing.view",
        "purchasing.manage",
    },
    "ACCOUNTANT": {
        "dashboard.view",
        "task_calendar.view",
        "accounting.view",
        "accounting.convert",
    },
    "SYSTEM_BOT": {
        "inventory.view",
        "orders.view",
        "orders.manage",
    },
}

DEFAULT_DEPARTMENTS: tuple[dict[str, str], ...] = (
    {"name": "Administration", "slug": "administration", "description": "Organization governance, IT, and access control."},
    {"name": "Warehouse", "slug": "warehouse", "description": "Receiving, scanning, photo QA, and end-of-day shipping."},
    {"name": "Catalog & Sales", "slug": "catalog-sales", "description": "Inventory curation, pricing, and marketplace listings."},
    {"name": "Operations", "slug": "operations", "description": "Order fulfillment, purchasing, and returns management."},
    {"name": "Finance", "slug": "finance", "description": "Accounting reports, reconciliation, and bank conversions."},
)
