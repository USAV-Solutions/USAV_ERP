"""Organization, Department, Dynamic RBAC, and Module Registry module."""
from app.modules.organization.routes import router as organization_router

__all__ = ["organization_router"]
