"""
Authentication API endpoints.
Handles login, token generation, and user management.
"""
import asyncio
import secrets
import smtplib
from datetime import datetime, timezone
from email.message import EmailMessage as StdEmailMessage
from typing import Annotated, Optional
import logging

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import RedirectResponse
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AdminUser, CurrentUser, get_org_session_epoch, get_user_session_epoch
from app.core.config import settings
from app.core.database import get_db
from app.core.security import create_access_token, get_password_hash, verify_password
from app.models import User, UserRole
from app.models.orbit_core import DomainEvent, EmailAccount, EmailMessage, TaskItem
from app.models.organization import Department
from app.modules.orbit_workspace.mail_service import encrypt_secret
from app.modules.organization.service import ensure_default_org_seeded
from app.repositories.user import UserRepository
from app.modules.auth.schemas import (
    ApproveUserRequest,
    EmailRegisterRequest,
    EmailRegisterResponse,
    PaginatedResponse,
    PasswordChange,
    SeaTalkAppTokenResponse,
    SeaTalkCallbackRequest,
    SeaTalkCodeResponse,
    Token,
    UserCreate,
    UserResponse,
    UserUpdate,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])
logger = logging.getLogger(__name__)

# Default role assigned to first-time SeaTalk logins
SEATALK_DEFAULT_ROLE = UserRole.SALES_REP

# Cache for SeaTalk app access token
_seatalk_token_cache: dict[str, any] = {
    "token": None,
    "expires_at": None,
}


# ============================================================================
# HELPER FUNCTIONS
# ============================================================================

async def _generate_unique_username(
    email: Optional[str],
    full_name: Optional[str],
    seatalk_id: str,
    repo: UserRepository,
) -> str:
    """
    Generate a unique username for a new SeaTalk user.
    
    Tries multiple strategies in order:
    1. Email prefix (e.g., "john.smith" from "john.smith@company.com")
    2. First name + last initial (e.g., "john_s" from "John Smith")
    3. Name initials (e.g., "js" from "John Smith") - if < 3 chars, add counter
    4. SeaTalk ID prefix (e.g., "seatalk_e_x3bt5dvz")
    
    Ensures result matches pattern: ^[a-zA-Z0-9_.]+$ and is 3-50 chars.
    Adds numeric suffix if base username already exists.
    """
    import re
    
    candidates = []
    
    # Strategy 1: Email prefix (already alphanumeric with dots)
    if email and "@" in email:
        email_prefix = email.split("@")[0]
        # Validate it matches pattern and is 3+ chars
        if re.match(r"^[a-zA-Z0-9_.]{3,50}$", email_prefix):
            candidates.append(email_prefix)
    
    # Strategy 2: First name + last initial
    if full_name:
        parts = full_name.strip().split()
        if len(parts) >= 2:
            first = parts[0].lower()
            last_initial = parts[-1][0].lower() if parts[-1] else ""
            candidate = f"{first}_{last_initial}"
            if re.match(r"^[a-zA-Z][a-zA-Z0-9_]*$", candidate):
                candidates.append(candidate)
        elif len(parts) == 1:
            # Single name - use as is if valid
            simple = parts[0].lower()
            if re.match(r"^[a-zA-Z][a-zA-Z0-9_.]*$", simple) and len(simple) >= 3:
                candidates.append(simple)
    
    # Strategy 3: SeaTalk ID (shortened)
    if seatalk_id:
        seatalk_short = f"seatalk_{seatalk_id[:8]}"  # First 8 chars of ID
        if len(seatalk_short) >= 3:
            candidates.append(seatalk_short)
    
    # Try to find an available username from candidates
    for base_username in candidates:
        if not await repo.username_exists(base_username):
            return base_username
        
        # If base exists, try with numeric suffixes
        for counter in range(1, 100):
            candidate = f"{base_username}_{counter}"
            if not await repo.username_exists(candidate):
                return candidate
    
    # Fallback: use sequential counter with seatalk ID
    logger.warning(
        f"Could not generate username from email/name, using seatalk ID: {seatalk_id}"
    )
    fallback_base = f"seatalk_{seatalk_id[:6]}"
    for counter in range(1, 1000):
        username = f"{fallback_base}_{counter}"
        if not await repo.username_exists(username):
            return username
    
    # Should never reach here
    raise RuntimeError(f"Could not generate unique username for SeaTalk user {seatalk_id}")


# ============================================================================
# AUTHENTICATION ENDPOINTS
# ============================================================================

@router.post("/token", response_model=Token)
async def login_for_access_token(
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
    db: AsyncSession = Depends(get_db),
):
    """
    OAuth2 compatible token login.
    
    Authenticate with email or username and password, receive JWT access token.
    """
    repo = UserRepository(db)
    user = await repo.get_by_username_or_email(form_data.username)
    
    if not user or not verify_password(form_data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email/username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is pending administrator approval or disabled",
        )
    
    # Update last login timestamp
    user.last_login = datetime.now()
    await db.flush()
    
    # Create access token bound to org + per-user session epochs
    current_epoch = await get_org_session_epoch(db, user.organization_id)
    user_epoch = await get_user_session_epoch(db, user.organization_id, user.id)
    access_token = create_access_token(
        subject=user.id,
        role=user.role.value,
        extra_data={"username": user.username, "se": current_epoch, "use": user_epoch},
    )
    
    return Token(access_token=access_token, token_type="bearer")


def _send_smtp_email_sync(to_email: str, subject: str, body: str) -> None:
    msg = StdEmailMessage()
    msg["From"] = settings.smtp_from_email or settings.smtp_username
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.set_content(body)
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as server:
        if settings.smtp_use_tls:
            server.starttls()
        if settings.smtp_username and settings.smtp_password:
            server.login(settings.smtp_username, settings.smtp_password)
        server.send_message(msg)


async def _notify_admin_of_registration(
    db: AsyncSession,
    org_id: int,
    new_user: User,
    dept_name: Optional[str] = None,
) -> None:
    """Deliver an in-app Orbit Mail FOCUS prompt (and optional SMTP email) to the active Admin."""
    admin = (
        await db.execute(
            select(User)
            .where(User.role == UserRole.ADMIN, User.is_active.is_(True))
            .order_by(User.id.asc())
        )
    ).scalars().first()
    if admin is None:
        return

    edit_path = f"/admin/users?editUser={new_user.id}"
    full_link = f"{settings.orbit_frontend_base_url.rstrip('/')}{edit_path}" if settings.orbit_frontend_base_url else edit_path
    dept_label = dept_name or "Unassigned"
    subject = f"[APPROVAL NEEDED] New user {new_user.full_name} ({new_user.email}) — Edit Role"
    body = (
        f"A new user registered on Orbit by USAV Solutions:\n\n"
        f"Name: {new_user.full_name}\n"
        f"Email: {new_user.email}\n"
        f"Department: {dept_label}\n"
        f"Default Role: {new_user.role.value if hasattr(new_user.role, 'value') else new_user.role}\n\n"
        f"Open to edit role & approve: {full_link}\n"
    )

    sys_acct = (
        await db.execute(
            select(EmailAccount).where(
                EmailAccount.organization_id == org_id,
                EmailAccount.email_address == "notifications@orbit.usav.local",
                EmailAccount.provider == "SYSTEM",
            )
        )
    ).scalar_one_or_none()
    if sys_acct is None:
        sys_acct = EmailAccount(
            organization_id=org_id,
            user_id=admin.id,
            provider="SYSTEM",
            email_address="notifications@orbit.usav.local",
            display_name="Orbit System Alerts",
            is_active=True,
            last_sync_status="SYSTEM",
        )
        db.add(sys_acct)
        await db.flush()

    now = datetime.now(timezone.utc)
    db.add(
        EmailMessage(
            organization_id=org_id,
            account_id=sys_acct.id,
            external_message_id=f"reg-approval-{new_user.id}",
            thread_id=f"reg-approval-{new_user.id}",
            sender_name="Orbit Registration",
            sender_email="notifications@orbit.usav.local",
            subject=subject[:500],
            snippet=f"New user {new_user.full_name} ({new_user.email}) requested access ({dept_label}). Review role and approve.",
            body_preview=body,
            received_at=now,
            is_read=False,
            folder="INBOX",
            triage_bucket="FOCUS",
            triage_reason="Admin registration approval prompt",
            triage_confidence=100,
            ai_processed_at=now,
            suggested_task_json={
                "title": f"Edit role & approve: {new_user.full_name} ({new_user.email})",
                "description": f"Assign role & department for {new_user.email} ({dept_label}) and activate their account.",
                "priority": "HIGH",
                "module_key": "admin",
                "due_at": now.isoformat(),
                "action_url": edit_path,
                "status": "PENDING",
                "created_task_id": None,
                "generated_by": "system",
            },
        )
    )

    recipient = (settings.admin_notification_email or admin.email or "").strip()
    if settings.smtp_host and recipient:
        try:
            await asyncio.to_thread(_send_smtp_email_sync, recipient, subject, body)
        except Exception as exc:
            logger.warning("Admin registration SMTP email skipped: %s", exc)


@router.post("/users/{user_id}/revoke-sessions")
async def revoke_user_sessions(
    user_id: int,
    current_user: AdminUser,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Log out all active sessions for a single user by bumping their per-user epoch."""
    repo = UserRepository(db)
    target = await repo.get(user_id)
    if not target:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User {user_id} not found",
        )
    org = await ensure_default_org_seeded(db)
    settings_copy = dict(org.settings_json or {})
    user_epochs = dict(settings_copy.get("user_session_epochs") or {})
    new_user_epoch = int(user_epochs.get(str(user_id), 1)) + 1
    user_epochs[str(user_id)] = new_user_epoch
    settings_copy["user_session_epochs"] = user_epochs
    org.settings_json = settings_copy

    db.add(
        DomainEvent(
            organization_id=org.id,
            module_key="admin",
            event_type="auth.user_sessions_revoked",
            entity_type="user",
            entity_id=str(user_id),
            severity="WARNING",
            title=f"Sessions logged out for {target.username} by {current_user.username}",
            summary_json={"user_id": user_id, "user_session_epoch": new_user_epoch},
        )
    )
    await db.flush()
    return {
        "status": "REVOKED",
        "user_id": user_id,
        "user_session_epoch": new_user_epoch,
        "message": f"All active sessions for {target.username} have been logged out.",
    }


@router.post("/sessions/revoke-all")
async def revoke_all_sessions(
    current_user: AdminUser,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """
    Immediately log out every active session across all browsers/devices by
    bumping organizations.settings_json.session_epoch.
    """
    org = await ensure_default_org_seeded(db)
    settings_copy = dict(org.settings_json or {})
    new_epoch = int(settings_copy.get("session_epoch", 1)) + 1
    settings_copy["session_epoch"] = new_epoch
    settings_copy["sessions_revoked_at"] = datetime.now(timezone.utc).isoformat()
    org.settings_json = settings_copy

    db.add(
        DomainEvent(
            organization_id=org.id,
            module_key="admin",
            event_type="auth.sessions_revoked_all",
            entity_type="organization",
            entity_id=str(org.id),
            severity="WARNING",
            title=f"All active sessions logged out by {current_user.username}",
            summary_json={"session_epoch": new_epoch, "triggered_by": current_user.username},
        )
    )
    await db.flush()
    return {
        "status": "REVOKED",
        "session_epoch": new_epoch,
        "message": "All active sessions have been logged out.",
    }


def _infer_imap_host(email_addr: str, explicit_host: Optional[str]) -> Optional[str]:
    if explicit_host and explicit_host.strip():
        return explicit_host.strip()
    domain = email_addr.split("@")[-1].lower() if "@" in email_addr else ""
    if "gmail." in domain or "googlemail." in domain:
        return "imap.gmail.com"
    if "zoho." in domain or "usavshop.com" in domain:
        return "imap.zoho.com"
    if any(k in domain for k in ("outlook.", "hotmail.", "live.", "office365.")):
        return "outlook.office365.com"
    return None


@router.get("/departments-public")
async def list_public_departments(db: AsyncSession = Depends(get_db)) -> list[dict[str, str]]:
    """Return active department names/slugs for the self-registration dropdown."""
    org = await ensure_default_org_seeded(db)
    rows = (
        await db.execute(
            select(Department)
            .where(Department.organization_id == org.id, Department.is_active.is_(True))
            .order_by(Department.name.asc())
        )
    ).scalars().all()
    return [{"slug": d.slug, "name": d.name} for d in rows]


@router.post("/register", response_model=EmailRegisterResponse, status_code=status.HTTP_201_CREATED)
async def register_with_email(
    payload: EmailRegisterRequest,
    db: AsyncSession = Depends(get_db),
) -> EmailRegisterResponse:
    """
    Self-register a new individual user account via email.
    Accounts start inactive (PENDING_APPROVAL) until an Administrator approves them.
    Optionally binds a personal encrypted IMAP email account for auto-sync.
    """
    repo = UserRepository(db)
    email = payload.email.strip().lower()

    if await repo.email_exists(email):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"An account with email '{email}' is already registered.",
        )

    org = await ensure_default_org_seeded(db)
    dept_id: Optional[int] = None
    dept_name: Optional[str] = None
    if payload.department_slug:
        dept = (
            await db.execute(
                select(Department).where(
                    Department.organization_id == org.id,
                    Department.slug == payload.department_slug.strip().lower(),
                )
            )
        ).scalar_one_or_none()
        if dept:
            dept_id = dept.id
            dept_name = dept.name

    username = await _generate_unique_username(
        email=email,
        full_name=payload.full_name,
        seatalk_id=f"email_{secrets.token_hex(4)}",
        repo=repo,
    )

    user = User(
        username=username,
        email=email,
        full_name=payload.full_name.strip(),
        hashed_password=get_password_hash(payload.password),
        role=UserRole.WAREHOUSE_OP,
        organization_id=org.id,
        department_id=dept_id,
        is_active=False,
        is_superuser=False,
    )
    db.add(user)
    await db.flush()

    email_sync_configured = False
    if payload.connect_email_sync and payload.mail_app_password:
        host = _infer_imap_host(email, payload.imap_host)
        if not host:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Please specify an IMAP Host for this email provider.",
            )
        db.add(
            EmailAccount(
                organization_id=org.id,
                user_id=user.id,
                provider="IMAP",
                email_address=email,
                display_name=user.full_name or email,
                imap_host=host,
                imap_port=payload.imap_port,
                imap_username=email,
                imap_password_enc=encrypt_secret(payload.mail_app_password),
                is_active=True,
                last_sync_status="CONNECTED",
            )
        )
        email_sync_configured = True

    db.add(
        DomainEvent(
            organization_id=org.id,
            module_key="admin",
            event_type="auth.registration_pending",
            entity_type="user",
            entity_id=str(user.id),
            severity="WARNING",
            title=f"Approval Needed: {user.full_name} ({email})",
            summary_json={"email": email, "username": username, "email_sync_configured": email_sync_configured},
        )
    )
    db.add(
        TaskItem(
            organization_id=org.id,
            title=f"Approve new user: {user.full_name} ({email})",
            description="Review role and department assignment in User Management before activating.",
            module_key="admin",
            status="TODO",
            priority="HIGH",
            source_type="AGENT",
            linked_entity_type="user",
            linked_entity_id=str(user.id),
            action_url=f"/admin/users?editUser={user.id}",
        )
    )
    await _notify_admin_of_registration(db, org.id, user, dept_name=dept_name)
    await db.flush()
    await db.refresh(user)

    return EmailRegisterResponse(
        id=user.id,
        username=user.username,
        email=email,
        full_name=user.full_name or "",
        status="PENDING_APPROVAL",
        email_sync_configured=email_sync_configured,
        message="Account created and awaiting administrator approval. You can sign in once approved.",
    )


@router.get("/me", response_model=UserResponse)
async def get_current_user_info(
    current_user: CurrentUser,
):
    """Get current authenticated user's information."""
    return UserResponse.model_validate(current_user)


@router.post("/me/change-password", status_code=status.HTTP_204_NO_CONTENT)
async def change_own_password(
    password_data: PasswordChange,
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    """Change current user's password."""
    if not verify_password(password_data.current_password, current_user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect",
        )
    
    current_user.hashed_password = get_password_hash(password_data.new_password)
    await db.flush()


# ============================================================================
# SEATALK OAUTH ENDPOINTS
# ============================================================================

async def _get_seatalk_app_token() -> str:
    """
    Get SeaTalk app access token, using cached version if valid.
    Tokens are valid for 2 hours (7200 seconds).
    """
    global _seatalk_token_cache
    
    # Check if we have a valid cached token
    if (_seatalk_token_cache["token"] and 
        _seatalk_token_cache["expires_at"] and 
        datetime.now().timestamp() < _seatalk_token_cache["expires_at"]):
        logger.debug("[DEBUG.EXTERNAL_API] Using cached SeaTalk app access token")
        return _seatalk_token_cache["token"]
    
    # Request new token
    logger.debug("[DEBUG.EXTERNAL_API] Requesting new SeaTalk app access token")
    async with httpx.AsyncClient() as client:
        response = await client.post(
            f"{settings.seatalk_api_base_url}/auth/app_access_token",
            json={
                "app_id": settings.seatalk_app_id,
                "app_secret": settings.seatalk_app_secret,
            },
        )
        
        logger.debug(f"[DEBUG.EXTERNAL_API] SeaTalk app token response status: {response.status_code}")
        if response.status_code != 200:
            logger.error(f"Failed to obtain SeaTalk app access token: {response.text}")
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Failed to obtain SeaTalk app access token",
            )
        
        data = SeaTalkAppTokenResponse(**response.json())
        logger.debug(f"[DEBUG.EXTERNAL_API] SeaTalk app token response code: {data.code}")
        
        if data.code != 0 or not data.app_access_token:
            logger.error(f"SeaTalk API error: code {data.code}")
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"SeaTalk API error: code {data.code}",
            )
        
        # Cache the token (expire 5 minutes early for safety)
        _seatalk_token_cache["token"] = data.app_access_token
        _seatalk_token_cache["expires_at"] = (
            datetime.now().timestamp() + (data.expire or 7200) - 300
        )
        
        logger.debug("[DEBUG.EXTERNAL_API] SeaTalk app access token obtained and cached")
        return data.app_access_token


async def _get_seatalk_employee(code: str) -> SeaTalkCodeResponse:
    """
    Exchange authorization code for employee information.
    """
    logger.debug(f"[DEBUG.EXTERNAL_API] Getting SeaTalk employee with code: {code[:10]}...")
    app_token = await _get_seatalk_app_token()
    
    async with httpx.AsyncClient() as client:
        response = await client.get(
            f"{settings.seatalk_api_base_url}/open_login/code2employee",
            params={"code": code},
            headers={"Authorization": f"Bearer {app_token}"},
        )
        
        logger.debug(f"[DEBUG.EXTERNAL_API] SeaTalk code2employee response status: {response.status_code}")
        if response.status_code != 200:
            logger.error(f"Failed to verify SeaTalk authorization code: {response.text}")
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Failed to verify SeaTalk authorization code",
            )
        
        data = SeaTalkCodeResponse(**response.json())
        logger.debug(f"[DEBUG.EXTERNAL_API] SeaTalk code2employee response code: {data.code}")
        
        if data.code != 0 or not data.employee:
            logger.error(f"SeaTalk authentication failed: code {data.code}")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"SeaTalk authentication failed: code {data.code}",
            )
        
        return data


@router.get("/seatalk/login")
async def seatalk_login():
    """
    Initiate SeaTalk OAuth login flow.
    Redirects user to SeaTalk authorization endpoint.
    """
    state = secrets.token_urlsafe(16)
    
    auth_url = (
        f"{settings.seatalk_api_base_url}/oauth2/authorize?"
        f"app_id={settings.seatalk_app_id}&"
        f"redirect_uri={settings.seatalk_redirect_uri}&"
        f"scope=openid&"
        f"state={state}"
    )
    
    logger.debug(f"[DEBUG.INTERNAL_API] Initiating SeaTalk login with state: {state}")
    return RedirectResponse(url=auth_url)


@router.get("/seatalk/callback")
async def seatalk_callback(
    code: str = Query(..., description="Authorization code from SeaTalk"),
    state: str = Query(..., description="State parameter from SeaTalk"),
    db: AsyncSession = Depends(get_db),
):
    """
    SeaTalk OAuth callback handler.
    Exchanges authorization code for user token.
    """
    logger.debug(f"[DEBUG.INTERNAL_API] SeaTalk callback received with state: {state}")
    
    # Step 1: Get employee info from SeaTalk
    code_response = await _get_seatalk_employee(code)
    employee = code_response.employee
    
    logger.debug(f"[DEBUG.INTERNAL_API] SeaTalk employee retrieved: {employee.employee_code}")
    
    # Step 2: Get or create user from database
    repo = UserRepository(db)
    user = await repo.get_by_seatalk_id(employee.employee_code)
    
    if user:
        # Step 3: Update user if needed
        logger.debug(f"[DEBUG.INTERNAL_API] Existing user found for SeaTalk ID: {employee.employee_code}")
        if user.email != employee.email:
            user.email = employee.email
            logger.debug(f"[DEBUG.INTERNAL_API] Updated email for user {user.id}")
        if user.full_name != employee.name:
            user.full_name = employee.name
            logger.debug(f"[DEBUG.INTERNAL_API] Updated name for user {user.id}")
            await db.flush()
    
    if not user:
        # Step 4: Create new user
        logger.info(f"Creating new user for SeaTalk employee: {employee.employee_code}")
        # Generate a random placeholder password (user authenticates via SeaTalk)
        random_password = secrets.token_urlsafe(32)
        
        # Generate a refined username using multiple strategies
        username = await _generate_unique_username(
            email=employee.email,
            full_name=employee.name,
            seatalk_id=employee.employee_code,
            repo=repo,
        )
        
        logger.info(f"Creating user with username: {username}")
        user = User(
            username=username,
            email=employee.email,
            seatalk_id=employee.employee_code,
            full_name=employee.name,
            hashed_password=get_password_hash(random_password),
            role=SEATALK_DEFAULT_ROLE,
            is_active=True,
        )
        db.add(user)
        await db.flush()
        await db.refresh(user)
        logger.info(f"New user created with ID: {user.id} and username: {username}")
    
    # Check if user is active
    if not user.is_active:
        logger.warning(f"User account is disabled: {user.username}")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is disabled",
        )
    
    # Update last login timestamp
    user.last_login = datetime.now()
    await db.flush()
    
    logger.info(f"Generating access token for user: {user.username} (ID: {user.id})")
    # Create access token bound to org + per-user session epochs
    current_epoch = await get_org_session_epoch(db, user.organization_id)
    user_epoch = await get_user_session_epoch(db, user.organization_id, user.id)
    access_token = create_access_token(
        subject=user.id,
        role=user.role.value,
        extra_data={"username": user.username, "se": current_epoch, "use": user_epoch},
    )
    
    logger.info("SeaTalk login successful")
    return Token(access_token=access_token, token_type="bearer")


# ============================================================================
# USER MANAGEMENT ENDPOINTS (Admin only)
# ============================================================================

@router.get("/users", response_model=PaginatedResponse)
async def list_users(
    current_user: AdminUser,
    skip: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=1000)] = 100,
    role: Annotated[UserRole | None, Query(description="Filter by role")] = None,
    is_active: Annotated[bool | None, Query(description="Filter by active status")] = None,
    db: AsyncSession = Depends(get_db),
):
    """List all users (Admin only)."""
    repo = UserRepository(db)
    
    filters = {}
    if role is not None:
        filters["role"] = role
    if is_active is not None:
        filters["is_active"] = is_active
    
    items = await repo.get_multi(skip=skip, limit=limit, filters=filters, order_by="id")
    total = await repo.count(filters=filters)
    
    return PaginatedResponse(
        total=total,
        skip=skip,
        limit=limit,
        items=[UserResponse.model_validate(u) for u in items]
    )


@router.post("/users", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def create_user(
    user_data: UserCreate,
    current_user: AdminUser,
    db: AsyncSession = Depends(get_db),
):
    """Create a new user (Admin only). Roles are assigned by admins."""
    repo = UserRepository(db)
    
    # Check for existing username
    if await repo.username_exists(user_data.username):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Username '{user_data.username}' is already taken",
        )
    
    # Create user with hashed password
    user_dict = user_data.model_dump(exclude={"password"})
    user_dict["hashed_password"] = get_password_hash(user_data.password)
    
    user = await repo.create(user_dict)
    return UserResponse.model_validate(user)


@router.get("/users/{user_id}", response_model=UserResponse)
async def get_user(
    user_id: int,
    current_user: AdminUser,
    db: AsyncSession = Depends(get_db),
):
    """Get a specific user by ID (Admin only)."""
    repo = UserRepository(db)
    user = await repo.get(user_id)
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User {user_id} not found",
        )
    
    return UserResponse.model_validate(user)


@router.put("/users/{user_id}", response_model=UserResponse)
@router.patch("/users/{user_id}", response_model=UserResponse)
async def update_user(
    user_id: int,
    user_data: UserUpdate,
    current_user: AdminUser,
    db: AsyncSession = Depends(get_db),
):
    """Update a user (Admin only, supports both PUT and PATCH)."""
    repo = UserRepository(db)
    user = await repo.get(user_id)
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User {user_id} not found",
        )
    
    update_dict = user_data.model_dump(exclude_unset=True, exclude={"password"})
    
    # Handle password update separately
    if user_data.password:
        update_dict["hashed_password"] = get_password_hash(user_data.password)
    
    if update_dict:
        user = await repo.update(user, update_dict)
    
    return UserResponse.model_validate(user)


@router.delete("/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user(
    user_id: int,
    current_user: AdminUser,
    db: AsyncSession = Depends(get_db),
):
    """Delete a user (Admin only)."""
    repo = UserRepository(db)
    
    # Prevent self-deletion
    if user_id == current_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot delete your own account",
        )
    
    deleted = await repo.delete(user_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User {user_id} not found",
        )


@router.post("/users/{user_id}/deactivate", response_model=UserResponse)
async def deactivate_user(
    user_id: int,
    current_user: AdminUser,
    db: AsyncSession = Depends(get_db),
):
    """Deactivate a user account (Admin only)."""
    repo = UserRepository(db)
    user = await repo.get(user_id)
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User {user_id} not found",
        )
    
    # Prevent self-deactivation
    if user_id == current_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot deactivate your own account",
        )
    
    user = await repo.update(user, {"is_active": False})
    return UserResponse.model_validate(user)


@router.post("/users/{user_id}/activate", response_model=UserResponse)
async def activate_user(
    user_id: int,
    current_user: AdminUser,
    db: AsyncSession = Depends(get_db),
):
    """Activate a user account (Admin only)."""
    repo = UserRepository(db)
    user = await repo.get(user_id)
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User {user_id} not found",
        )
    
    user = await repo.update(user, {"is_active": True})
    return UserResponse.model_validate(user)


@router.post("/users/{user_id}/approve", response_model=UserResponse)
async def approve_user(
    user_id: int,
    payload: ApproveUserRequest,
    current_user: AdminUser,
    db: AsyncSession = Depends(get_db),
):
    """Approve a pending email-registered user account and optionally assign role/department."""
    repo = UserRepository(db)
    user = await repo.get(user_id)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User {user_id} not found",
        )
    updates: dict = {"is_active": True}
    if payload.role is not None:
        updates["role"] = payload.role
    if payload.department_id is not None:
        updates["department_id"] = payload.department_id
    if payload.custom_role_id is not None:
        updates["custom_role_id"] = payload.custom_role_id
    user = await repo.update(user, updates)

    if user.organization_id:
        db.add(
            DomainEvent(
                organization_id=user.organization_id,
                module_key="admin",
                event_type="auth.user_approved",
                entity_type="user",
                entity_id=str(user.id),
                severity="INFO",
                title=f"Approved user: {user.full_name or user.username} ({user.email or ''})",
                summary_json={"approved_by": current_user.username, "role": user.role.value if hasattr(user.role, "value") else str(user.role)},
            )
        )
        await db.flush()
    return UserResponse.model_validate(user)

