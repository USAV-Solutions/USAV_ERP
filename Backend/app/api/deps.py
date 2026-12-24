"""
Authentication dependencies for FastAPI route protection.
Provides get_current_user and role-based access control.
"""
from typing import Annotated, Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import decode_access_token
from app.models import User, UserRole

# OAuth2 scheme - expects token in Authorization header
oauth2_scheme = OAuth2PasswordBearer(
    tokenUrl="/api/v1/auth/token",
    auto_error=False,  # Don't auto-error, we handle it ourselves
)


async def get_org_session_epoch(
    db: AsyncSession,
    organization_id: Optional[int],
) -> int:
    """
    Read the active session_epoch for an organization (defaults to 1).
    Bumping session_epoch in organizations.settings_json immediately revokes
    all previously issued JWTs without requiring a DB migration.
    """
    from app.models.organization import Organization

    org = None
    if organization_id is not None:
        org = await db.get(Organization, organization_id)
    if org is None:
        stmt = select(Organization).where(Organization.slug == "usav-solutions")
        org = (await db.execute(stmt)).scalar_one_or_none()
    if org is None or not isinstance(org.settings_json, dict):
        return 1
    try:
        return int(org.settings_json.get("session_epoch", 1))
    except (TypeError, ValueError):
        return 1


async def get_user_session_epoch(
    db: AsyncSession,
    organization_id: Optional[int],
    user_id: int,
) -> int:
    """Read per-user session epoch from organizations.settings_json.user_session_epochs."""
    from app.models.organization import Organization

    org = None
    if organization_id is not None:
        org = await db.get(Organization, organization_id)
    if org is None:
        stmt = select(Organization).where(Organization.slug == "usav-solutions")
        org = (await db.execute(stmt)).scalar_one_or_none()
    if org is None or not isinstance(org.settings_json, dict):
        return 1
    epochs = org.settings_json.get("user_session_epochs")
    if not isinstance(epochs, dict):
        return 1
    try:
        return int(epochs.get(str(user_id), 1))
    except (TypeError, ValueError):
        return 1


async def get_current_user(
    token: Annotated[Optional[str], Depends(oauth2_scheme)],
    db: AsyncSession = Depends(get_db),
) -> User:
    """
    Dependency to get the current authenticated user from JWT token.
    
    Raises:
        HTTPException 401: If token is missing, invalid, or user not found
    """
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    
    if not token:
        raise credentials_exception
    
    payload = decode_access_token(token)
    if payload is None:
        raise credentials_exception
    
    user_id = payload.get("sub")
    if user_id is None:
        raise credentials_exception
    
    # Get user from database
    stmt = select(User).where(User.id == int(user_id))
    result = await db.execute(stmt)
    user = result.scalar_one_or_none()
    
    if user is None:
        raise credentials_exception
    
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is disabled",
        )

    current_epoch = await get_org_session_epoch(db, user.organization_id)
    if current_epoch > 1 and payload.get("se") != current_epoch:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session has been logged out. Please sign in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user_epoch = await get_user_session_epoch(db, user.organization_id, user.id)
    if user_epoch > 1 and payload.get("use") != user_epoch:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Your session was logged out by an administrator. Please sign in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    return user


async def get_current_user_optional(
    token: Annotated[Optional[str], Depends(oauth2_scheme)],
    db: AsyncSession = Depends(get_db),
) -> Optional[User]:
    """
    Optional user dependency - returns None if not authenticated.
    Useful for endpoints that work differently for authenticated vs anonymous users.
    """
    if not token:
        return None
    
    try:
        return await get_current_user(token, db)
    except HTTPException:
        return None


def require_roles(*allowed_roles: UserRole):
    """
    Factory for role-based access control dependency.
    
    Usage:
        @router.post("/admin-only")
        async def admin_endpoint(user: User = Depends(require_roles(UserRole.ADMIN))):
            ...
    """
    async def role_checker(
        current_user: Annotated[User, Depends(get_current_user)],
    ) -> User:
        # Superusers bypass role checks
        if current_user.is_superuser:
            return current_user
        
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access denied. Required role(s): {', '.join(r.value for r in allowed_roles)}",
            )
        
        return current_user
    
    return role_checker


def require_permission(*permission_keys: str):
    """
    Factory for dynamic permission-based access control.
    Evaluates custom role permissions first and falls back to legacy UserRole mappings.
    Passes if the user holds at least one of the listed permission_keys.
    """
    async def permission_checker(
        current_user: Annotated[User, Depends(get_current_user)],
        db: AsyncSession = Depends(get_db),
    ) -> User:
        if current_user.is_superuser or current_user.role == UserRole.ADMIN:
            return current_user

        from app.modules.organization.service import get_user_effective_permissions

        user_perms = await get_user_effective_permissions(db, current_user)
        if not any(key in user_perms for key in permission_keys):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access denied. Required permission(s): {', '.join(permission_keys)}",
            )
        return current_user

    return permission_checker


# Pre-built role dependencies for common use cases
async def require_admin(
    current_user: Annotated[User, Depends(get_current_user)],
) -> User:
    """Require ADMIN role."""
    if not current_user.is_superuser and current_user.role != UserRole.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required",
        )
    return current_user


async def require_admin_or_sales(
    current_user: Annotated[User, Depends(get_current_user)],
) -> User:
    """Require ADMIN or SALES_REP role."""
    if not current_user.is_superuser and current_user.role not in [UserRole.ADMIN, UserRole.SALES_REP]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin or Sales Rep access required",
        )
    return current_user


async def require_admin_or_warehouse(
    current_user: Annotated[User, Depends(get_current_user)],
) -> User:
    """Require ADMIN, WAREHOUSE_OP, or PACKER role."""
    if not current_user.is_superuser and current_user.role not in [UserRole.ADMIN, UserRole.WAREHOUSE_OP, UserRole.PACKER]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin, Warehouse Operator, or Packer access required",
        )
    return current_user


async def require_packer(
    current_user: Annotated[User, Depends(get_current_user)],
) -> User:
    """Require ADMIN, WAREHOUSE_OP, or PACKER role."""
    if not current_user.is_superuser and current_user.role not in [UserRole.ADMIN, UserRole.WAREHOUSE_OP, UserRole.PACKER]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Packer or Warehouse access required",
        )
    return current_user


# Type aliases for cleaner route signatures
CurrentUser = Annotated[User, Depends(get_current_user)]
OptionalUser = Annotated[Optional[User], Depends(get_current_user_optional)]
AdminUser = Annotated[User, Depends(require_admin)]
AdminOrSalesUser = Annotated[User, Depends(require_admin_or_sales)]
AdminOrWarehouseUser = Annotated[User, Depends(require_admin_or_warehouse)]
PackerUser = Annotated[User, Depends(require_packer)]
