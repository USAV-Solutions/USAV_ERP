"""API module - Main API configuration."""
from fastapi import APIRouter

def get_api_router() -> APIRouter:
    """Build and return the main API router."""
    # Auth routes now come from the auth module
    from app.modules.auth import auth_router

    # Inventory routes come from the inventory module
    from app.modules.inventory.routes import (
        bundles_router,
        families_router,
        identities_router,
        images_router,
        inventory_router,
        listings_router,
        variants_router,
        zoho_router,
        brand_router,
        color_router,
        condition_router,
        lci_router,
        orbit_router,
    )
    from app.modules.purchasing.routes import router as purchasing_router
    from app.modules.organization import organization_router
    from app.modules.orbit_workspace import orbit_workspace_router

    # Create main API router
    api_router = APIRouter()

    # Include auth routes
    api_router.include_router(auth_router)

    # Include inventory module routes
    api_router.include_router(families_router)
    api_router.include_router(identities_router)
    api_router.include_router(variants_router)
    api_router.include_router(bundles_router)
    api_router.include_router(listings_router)
    api_router.include_router(inventory_router)
    api_router.include_router(images_router)
    api_router.include_router(zoho_router)
    api_router.include_router(orbit_router)
    # Lookup routes
    api_router.include_router(brand_router)
    api_router.include_router(color_router)
    api_router.include_router(condition_router)
    api_router.include_router(lci_router)
    api_router.include_router(purchasing_router)
    api_router.include_router(organization_router)
    api_router.include_router(orbit_workspace_router)

    return api_router


__all__ = ["get_api_router"]
