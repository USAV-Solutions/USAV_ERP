"""Models module - Export all SQLAlchemy models."""
try:
    from app.models.entities import (
        Base,
        Brand,
        BundleComponent,
        BundleRole,
        Color,
        Condition,
        ConditionCode,
        Customer,
        IdentityType,
        InventoryItem,
        InventoryStatus,
        LCIDefinition,
        PhysicalClass,
        Platform,
        PlatformListing,
        PlatformSyncStatus,
        ProductFamily,
        ProductIdentity,
        ProductVariant,
        ZohoSyncMixin,
        ZohoSyncStatus,
    )
except ImportError as e:
    print(f"Failed to import from entities: {e}")
    raise

try:
    from app.models.user import User, UserRole
except ImportError as e:
    print(f"Failed to import from user: {e}")
    raise

try:
    from app.models.organization import (
        Department,
        ModuleConfig,
        Organization,
        Permission,
        Role,
        RolePermission,
    )
except ImportError as e:
    print(f"Failed to import from organization: {e}")
    raise

try:
    from app.models.orbit_core import (
        AutomationRule,
        DashboardLayout,
        DomainEvent,
        EmailAccount,
        EmailFilterRule,
        EmailMessage,
        ImportJob,
        IntegrationConnector,
        TaskItem,
        WorkspaceTabSession,
    )
except ImportError as e:
    print(f"Failed to import from orbit_core: {e}")
    raise

try:
    from app.modules.orders.models import (
        IntegrationState,
        IntegrationSyncStatus,
        Order,
        OrderItem,
        OrderPlatform,
        OrderStatus,
        OrderItemStatus,
        ShippingStatus,
        PhysicalScan,
    )
except ImportError as e:
    print(f"Failed to import from orders: {e}")
    raise

try:
    from app.modules.returns.models import (
        ReturnItem,
        ReturnNormalizedStatus,
        ReturnRecord,
        ReturnSyncState,
        ReturnZohoSyncStatus,
    )
except ImportError as e:
    print(f"Failed to import from returns: {e}")
    raise

try:
    from app.models.purchasing import (
        PurchaseDeliverStatus,
        PurchaseOrder,
        PurchaseOrderItem,
        PurchaseOrderItemStatus,
        Vendor,
    )
except ImportError as e:
    print(f"Failed to import from purchasing: {e}")
    raise

__all__ = [
    # Base
    "Base",
    # Enums
    "IdentityType",
    "PhysicalClass",
    "ConditionCode",
    "ZohoSyncStatus",
    "PlatformSyncStatus",
    "InventoryStatus",
    "BundleRole",
    "Platform",
    "UserRole",
    # Mixins
    "ZohoSyncMixin",
    # Lookup Models
    "Brand",
    "Color",
    "Condition",
    "LCIDefinition",
    # Core Models
    "ProductFamily",
    "ProductIdentity",
    "ProductVariant",
    "BundleComponent",
    "PlatformListing",
    "InventoryItem",
    "Customer",
    "User",
    # Organization & Dynamic RBAC Models
    "Organization",
    "Department",
    "Role",
    "Permission",
    "RolePermission",
    "ModuleConfig",
    # Orbit Stage 1 & Mail Models
    "DashboardLayout",
    "WorkspaceTabSession",
    "DomainEvent",
    "IntegrationConnector",
    "AutomationRule",
    "ImportJob",
    "TaskItem",
    "EmailAccount",
    "EmailMessage",
    "EmailFilterRule",
    # Order Models
    "IntegrationState",
    "IntegrationSyncStatus",
    "Order",
    "OrderItem",
    "OrderPlatform",
    "OrderStatus",
    "OrderItemStatus",
    "ReturnNormalizedStatus",
    "ReturnZohoSyncStatus",
    "ReturnSyncState",
    "ReturnRecord",
    "ReturnItem",
    # Purchasing Models
    "PurchaseDeliverStatus",
    "PurchaseOrderItemStatus",
    "Vendor",
    "PurchaseOrder",
    "PurchaseOrderItem",
]
