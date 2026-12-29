"""
USAV Inventory Database API
Main FastAPI Application

This is the central authority for all USAV product data,
implementing the Hub & Spoke middleware architecture.
"""
import logging
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import get_api_router
from app.core.config import settings
from app.core.database import close_db, engine
from app.modules.orders.routes import router as orders_router
from app.modules.orders.order_list.routes import router as order_list_router
from app.modules.returns.routes import router as returns_router
from app.modules.accounting.routes import router as accounting_router
from app.modules.dashboard.routes import router as dashboard_router
from app.modules.sync.endpoints import router as sync_router
from app.modules.tracking.routes import router as tracking_router
from app.modules.shipping.routes import router as shipping_router
from app.modules.fba.routes import router as fba_router
from app.integrations.zoho.webhooks import (
    register_webhook_handler,
    router as zoho_webhooks_router,
)
from app.integrations.zoho.sync_engine import (
    process_contact_inbound,
    process_item_inbound,
    process_order_inbound,
    register_sync_listeners,
)
from app.integrations.ecwid.webhooks import (
    register_ecwid_webhook_handler,
    router as ecwid_webhooks_router,
)
from app.integrations.ecwid.price_sync import sync_ecwid_price_to_shopify
from app.modules.orbit_workspace.scheduler import start_orbit_scheduler, stop_orbit_scheduler


logging.basicConfig(
    level=logging.DEBUG if settings.debug else logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
# Suppress very noisy multipart upload parser debug traces in development.
logging.getLogger("python_multipart").setLevel(logging.WARNING)
logging.getLogger("python_multipart.multipart").setLevel(logging.WARNING)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator:
    """
    Application lifespan handler.
    Manages startup and shutdown events.
    """
    # Startup
    print(f"🚀 Starting {settings.app_name} v{settings.app_version}")
    print(f"📊 Environment: {settings.environment}")
    print(f"🔗 Database: {settings.db_host}:{settings.db_port}/{settings.db_name}")

    # Register Zoho sync event listeners only when auto outbound sync is enabled.
    if settings.zoho_auto_outbound_sync_enabled:
        register_sync_listeners()
        logger = logging.getLogger(__name__)
        logger.info("Zoho auto outbound sync is ENABLED")
    else:
        logger = logging.getLogger(__name__)
        logger.info("Zoho auto outbound sync is DISABLED")

    # Register Zoho webhook handlers only when auto inbound sync is enabled.
    if settings.zoho_auto_inbound_sync_enabled:
        register_webhook_handler("item.created", process_item_inbound)
        register_webhook_handler("item.updated", process_item_inbound)
        register_webhook_handler("contact.created", process_contact_inbound)
        register_webhook_handler("contact.updated", process_contact_inbound)
        register_webhook_handler("salesorder.created", process_order_inbound)
        register_webhook_handler("salesorder.updated", process_order_inbound)
        logger.info("Zoho auto inbound sync is ENABLED")
    else:
        logger.info("Zoho auto inbound sync is DISABLED")

    # Register Ecwid webhook handlers when Shopify price sync is enabled.
    if settings.shopify_price_sync_enabled:
        register_ecwid_webhook_handler("product.updated", sync_ecwid_price_to_shopify)
        logger = logging.getLogger(__name__)
        logger.info("Ecwid to Shopify price sync is ENABLED")
    else:
        logger = logging.getLogger(__name__)
        logger.info("Ecwid to Shopify price sync is DISABLED")

    if settings.orbit_scheduler_enabled:
        start_orbit_scheduler()
        logger.info("Orbit automation scheduler is ENABLED")

    yield
    
    # Shutdown
    print("🛑 Shutting down...")
    await stop_orbit_scheduler()
    await close_db()
    print("✅ Database connections closed")


# Create FastAPI application
app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="""
## USAV Core Inventory Database API

This API serves as the **central authority** for all USAV product data.
It implements the Hub & Spoke middleware architecture where:

- **The Hub (This API):** Owns immutable Product Identity and physical inventory
- **The Spokes (Zoho, Amazon, eBay):** Receive data updates from the Hub

### Key Concepts

1. **Product Family**: High-level grouping (5-digit ECWID ID)
2. **Product Identity (Layer 1)**: Engineering layer - what an item IS
3. **Product Variant (Layer 2)**: Sales layer - sellable configurations
4. **Bundle Component**: Bill of Materials for bundles/kits
5. **Platform Listing**: External platform sync management
6. **Inventory Item**: Physical inventory tracking

### SKU Structure

Full SKU: `{product_id}-{type}-{lci}-{color}-{condition}`
Example: `00845-P-1-WY-N` (Product 845, Part 1, White, New)
    """,
    openapi_url=f"{settings.api_prefix}/openapi.json",
    docs_url=f"{settings.api_prefix}/docs",
    redoc_url=f"{settings.api_prefix}/redoc",
    lifespan=lifespan,
)

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Global exception handler
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """Handle unexpected errors gracefully."""
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "detail": "An unexpected error occurred",
            "error": str(exc) if settings.debug else "Internal server error",
        }
    )


# Health check endpoint (root level for Docker health checks)
@app.get("/health", tags=["Health"])
async def health_check():
    """
    Health check endpoint for load balancers and container orchestration.
    """
    return {
        "status": "healthy",
        "app": settings.app_name,
        "version": settings.app_version,
        "environment": settings.environment,
    }


@app.get("/health/db", tags=["Health"])
async def database_health():
    """
    Database connectivity health check.
    """
    try:
        async with engine.connect() as conn:
            await conn.execute("SELECT 1")
        return {"status": "healthy", "database": "connected"}
    except Exception as e:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"status": "unhealthy", "database": "disconnected", "error": str(e)}
        )


# Root endpoint
@app.get("/", tags=["Root"])
async def root():
    """API root - provides basic info and links."""
    return {
        "message": f"Welcome to {settings.app_name}",
        "version": settings.app_version,
        "docs": f"{settings.api_prefix}/docs",
        "health": "/health",
    }


# Include API router with prefix
app.include_router(get_api_router(), prefix=settings.api_prefix)
app.include_router(orders_router, prefix=settings.api_prefix)
app.include_router(order_list_router, prefix=settings.api_prefix)
app.include_router(returns_router, prefix=settings.api_prefix)
app.include_router(accounting_router, prefix=settings.api_prefix)
app.include_router(dashboard_router, prefix=settings.api_prefix)
app.include_router(sync_router, prefix=settings.api_prefix)
app.include_router(tracking_router, prefix=settings.api_prefix)
app.include_router(shipping_router, prefix=settings.api_prefix)
app.include_router(fba_router, prefix=settings.api_prefix)

# External webhooks live outside the API prefix so that static
# webhook URL configs stay simple (e.g. https://domain.com/webhooks/zoho, /webhooks/ecwid).
app.include_router(zoho_webhooks_router)
app.include_router(ecwid_webhooks_router)


if __name__ == "__main__":
    import uvicorn
    
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8080,
        reload=settings.debug,
    )
