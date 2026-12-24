"""REST routes for Orbit Mail: OAuth sign-in, IMAP, Macro triage, and working-hours AI task suggestions."""
from datetime import datetime, timezone
from typing import Annotated, Any, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import RedirectResponse
from jose import JWTError, jwt
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_permission
from app.core.config import settings
from app.core.database import get_db
from app.models.orbit_core import (
    DomainEvent,
    EmailAccount,
    EmailFilterRule,
    EmailMessage,
    TaskItem,
)
from app.models.user import User
from app.modules.orbit_workspace.mail_service import (
    build_google_oauth_url,
    build_zoho_oauth_url,
    encrypt_secret,
    exchange_google_code,
    exchange_zoho_code,
    get_mail_provider_status,
    scan_emails_and_suggest_tasks,
    seed_sample_usav_inbox,
    sync_email_account,
)
from app.modules.orbit_workspace.schemas import TaskItemOut
from app.modules.organization.service import ensure_default_org_seeded

mail_router = APIRouter(prefix="/mail", tags=["Orbit Mail"])


# ============================================================================
# SCHEMAS
# ============================================================================

class EmailAccountOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    organization_id: int
    provider: str
    email_address: str
    display_name: Optional[str] = None
    imap_host: Optional[str] = None
    imap_port: int
    is_active: bool
    working_hours_json: dict[str, Any] = Field(default_factory=dict)
    last_synced_at: Optional[datetime] = None
    last_sync_status: str
    last_error: Optional[str] = None


class ImapConnectRequest(BaseModel):
    email_address: str
    display_name: Optional[str] = None
    imap_host: str = "imap.gmail.com"
    imap_port: int = 993
    imap_username: Optional[str] = None
    password: str = Field(..., min_length=1)


class EmailAccountUpdate(BaseModel):
    is_active: Optional[bool] = None
    display_name: Optional[str] = None
    working_hours_json: Optional[dict[str, Any]] = None


class EmailMessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    account_id: int
    sender_name: Optional[str] = None
    sender_email: Optional[str] = None
    subject: str
    snippet: Optional[str] = None
    body_preview: Optional[str] = None
    received_at: Optional[datetime] = None
    is_read: bool
    is_starred: bool
    folder: str
    triage_bucket: str
    triage_reason: Optional[str] = None
    triage_confidence: int
    suggested_task_json: Optional[dict[str, Any]] = None


class EmailMessageListResponse(BaseModel):
    items: list[EmailMessageOut]
    counts: dict[str, int]


class EmailMessagePatch(BaseModel):
    is_read: Optional[bool] = None
    is_starred: Optional[bool] = None
    triage_bucket: Optional[Literal["FOCUS", "SIGNAL", "NOISE"]] = None
    create_sender_rule: bool = False


class ApproveSuggestedTaskRequest(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    priority: Optional[Literal["LOW", "MEDIUM", "HIGH", "URGENT"]] = None
    module_key: Optional[str] = None


class EmailFilterRuleCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=140)
    match_sender: Optional[str] = None
    match_subject: Optional[str] = None
    target_bucket: Literal["FOCUS", "SIGNAL", "NOISE"]
    auto_suggest_task: bool = False
    priority_override: Optional[Literal["LOW", "MEDIUM", "HIGH", "URGENT"]] = None


class EmailFilterRuleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    match_sender: Optional[str] = None
    match_subject: Optional[str] = None
    target_bucket: str
    auto_suggest_task: bool
    priority_override: Optional[str] = None
    is_enabled: bool


# ============================================================================
# HELPERS
# ============================================================================

def _sign_oauth_state(user_id: int, org_id: int, provider: str) -> str:
    return jwt.encode(
        {"uid": user_id, "oid": org_id, "prov": provider},
        settings.secret_key,
        algorithm=settings.algorithm,
    )


def _verify_oauth_state(state: str) -> dict[str, Any]:
    return jwt.decode(state, settings.secret_key, algorithms=[settings.algorithm])


def _oauth_redirect_uri(request: Request, provider: str) -> str:
    if provider == "google" and settings.google_mail_redirect_uri:
        return settings.google_mail_redirect_uri
    if provider == "zoho" and settings.zoho_mail_redirect_uri:
        return settings.zoho_mail_redirect_uri
    base = str(request.base_url).rstrip("/")
    return f"{base}{settings.api_prefix}/mail/oauth/{provider}/callback"


def _frontend_mail_url(query: str = "") -> str:
    base = (settings.orbit_frontend_base_url or "").rstrip("/")
    return f"{base}/mail{('?' + query) if query else ''}"


# ============================================================================
# PROVIDERS & OAUTH FLOWS
# ============================================================================

@mail_router.get("/providers/status")
async def mail_providers_status() -> dict[str, Any]:
    return get_mail_provider_status()


@mail_router.get("/oauth/google/start")
async def google_oauth_start(
    request: Request,
    user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    if not settings.google_mail_client_id or not settings.google_mail_client_secret:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Google Mail OAuth is not configured on this server. Set GOOGLE_MAIL_CLIENT_ID and GOOGLE_MAIL_CLIENT_SECRET, or connect via IMAP App Password.",
        )
    org = await ensure_default_org_seeded(db)
    state = _sign_oauth_state(user.id, user.organization_id or org.id, "google")
    redirect_uri = _oauth_redirect_uri(request, "google")
    return {"auth_url": build_google_oauth_url(state, redirect_uri)}


@mail_router.get("/oauth/google/callback")
async def google_oauth_callback(
    request: Request,
    code: str,
    state: str,
    db: AsyncSession = Depends(get_db),
):
    try:
        claims = _verify_oauth_state(state)
    except JWTError:
        return RedirectResponse(url=_frontend_mail_url("oauth_error=invalid_state"))
    redirect_uri = _oauth_redirect_uri(request, "google")
    try:
        data = await exchange_google_code(code, redirect_uri)
    except Exception:
        return RedirectResponse(url=_frontend_mail_url("oauth_error=google_exchange_failed"))

    org_id = int(claims["oid"])
    user_id = int(claims["uid"])
    acct = (
        await db.execute(
            select(EmailAccount).where(
                EmailAccount.organization_id == org_id,
                EmailAccount.email_address == data["email_address"],
                EmailAccount.provider == "GMAIL_OAUTH",
            )
        )
    ).scalar_one_or_none()
    if acct is None:
        acct = EmailAccount(
            organization_id=org_id,
            user_id=user_id,
            provider="GMAIL_OAUTH",
            email_address=data["email_address"],
            display_name=data["display_name"],
        )
        db.add(acct)
    acct.oauth_access_token = encrypt_secret(data["access_token"])
    if data.get("refresh_token"):
        acct.oauth_refresh_token = encrypt_secret(data["refresh_token"])
    acct.token_expires_at = data["expires_at"]
    acct.is_active = True
    acct.last_sync_status = "CONNECTED"
    await db.flush()
    return RedirectResponse(url=_frontend_mail_url("connected=google"))


@mail_router.get("/oauth/zoho/start")
async def zoho_oauth_start(
    request: Request,
    user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    cid = settings.zoho_mail_client_id or settings.zoho_client_id
    csec = settings.zoho_mail_client_secret or settings.zoho_client_secret
    if not cid or not csec:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Zoho Mail OAuth is not configured on this server. Set ZOHO_MAIL_CLIENT_ID and ZOHO_MAIL_CLIENT_SECRET, or connect via IMAP App Password.",
        )
    org = await ensure_default_org_seeded(db)
    state = _sign_oauth_state(user.id, user.organization_id or org.id, "zoho")
    redirect_uri = _oauth_redirect_uri(request, "zoho")
    return {"auth_url": build_zoho_oauth_url(state, redirect_uri)}


@mail_router.get("/oauth/zoho/callback")
async def zoho_oauth_callback(
    request: Request,
    code: str,
    state: str,
    db: AsyncSession = Depends(get_db),
):
    try:
        claims = _verify_oauth_state(state)
    except JWTError:
        return RedirectResponse(url=_frontend_mail_url("oauth_error=invalid_state"))
    redirect_uri = _oauth_redirect_uri(request, "zoho")
    try:
        data = await exchange_zoho_code(code, redirect_uri)
    except Exception:
        return RedirectResponse(url=_frontend_mail_url("oauth_error=zoho_exchange_failed"))

    org_id = int(claims["oid"])
    user_id = int(claims["uid"])
    acct = (
        await db.execute(
            select(EmailAccount).where(
                EmailAccount.organization_id == org_id,
                EmailAccount.email_address == data["email_address"],
                EmailAccount.provider == "ZOHO_MAIL_OAUTH",
            )
        )
    ).scalar_one_or_none()
    if acct is None:
        acct = EmailAccount(
            organization_id=org_id,
            user_id=user_id,
            provider="ZOHO_MAIL_OAUTH",
            email_address=data["email_address"],
            display_name=data["display_name"],
        )
        db.add(acct)
    acct.external_account_id = data.get("external_account_id")
    acct.oauth_access_token = encrypt_secret(data["access_token"])
    if data.get("refresh_token"):
        acct.oauth_refresh_token = encrypt_secret(data["refresh_token"])
    acct.token_expires_at = data["expires_at"]
    acct.is_active = True
    acct.last_sync_status = "CONNECTED"
    await db.flush()
    return RedirectResponse(url=_frontend_mail_url("connected=zoho"))


def _user_can_access_account(acct: EmailAccount, user: User, org_id: int) -> bool:
    return acct.organization_id == org_id and (acct.user_id is None or acct.user_id == user.id)


async def _user_accessible_account_ids(db: AsyncSession, org_id: int, user_id: int) -> list[int]:
    rows = (
        await db.execute(
            select(EmailAccount.id).where(
                EmailAccount.organization_id == org_id,
                or_(EmailAccount.user_id == user_id, EmailAccount.user_id.is_(None)),
            )
        )
    ).scalars().all()
    return list(rows)


# ============================================================================
# ACCOUNTS & SYNC
# ============================================================================

@mail_router.get("/accounts", response_model=list[EmailAccountOut])
async def list_mail_accounts(
    user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> list[EmailAccountOut]:
    org = await ensure_default_org_seeded(db)
    org_id = user.organization_id or org.id
    rows = (
        await db.execute(
            select(EmailAccount)
            .where(
                EmailAccount.organization_id == org_id,
                or_(EmailAccount.user_id == user.id, EmailAccount.user_id.is_(None)),
            )
            .order_by(EmailAccount.created_at.desc())
        )
    ).scalars().all()
    return [EmailAccountOut.model_validate(r) for r in rows]


@mail_router.post("/accounts/imap", response_model=EmailAccountOut, status_code=status.HTTP_201_CREATED)
async def connect_imap_account(
    payload: ImapConnectRequest,
    user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> EmailAccountOut:
    org = await ensure_default_org_seeded(db)
    org_id = user.organization_id or org.id
    existing = (
        await db.execute(
            select(EmailAccount).where(
                EmailAccount.organization_id == org_id,
                EmailAccount.email_address == payload.email_address.strip().lower(),
                EmailAccount.provider == "IMAP",
            )
        )
    ).scalar_one_or_none()
    if existing is None:
        acct = EmailAccount(
            organization_id=org_id,
            user_id=user.id,
            provider="IMAP",
            email_address=payload.email_address.strip().lower(),
            display_name=payload.display_name or payload.email_address.strip().lower(),
            imap_host=payload.imap_host.strip(),
            imap_port=payload.imap_port,
            imap_username=(payload.imap_username or payload.email_address).strip(),
            imap_password_enc=encrypt_secret(payload.password),
            is_active=True,
            last_sync_status="CONNECTED",
        )
        db.add(acct)
    else:
        existing.display_name = payload.display_name or existing.display_name
        existing.imap_host = payload.imap_host.strip()
        existing.imap_port = payload.imap_port
        existing.imap_username = (payload.imap_username or payload.email_address).strip()
        existing.imap_password_enc = encrypt_secret(payload.password)
        existing.is_active = True
        acct = existing
    await db.flush()
    return EmailAccountOut.model_validate(acct)


@mail_router.patch("/accounts/{account_id}", response_model=EmailAccountOut)
async def update_mail_account(
    account_id: int,
    payload: EmailAccountUpdate,
    user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> EmailAccountOut:
    org = await ensure_default_org_seeded(db)
    org_id = user.organization_id or org.id
    acct = await db.get(EmailAccount, account_id)
    if acct is None or not _user_can_access_account(acct, user, org_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Mail account not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(acct, k, v)
    await db.flush()
    return EmailAccountOut.model_validate(acct)


@mail_router.delete("/accounts/{account_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_mail_account(
    account_id: int,
    user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> None:
    org = await ensure_default_org_seeded(db)
    org_id = user.organization_id or org.id
    acct = await db.get(EmailAccount, account_id)
    if acct is None or not _user_can_access_account(acct, user, org_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Mail account not found")
    await db.delete(acct)
    await db.flush()


@mail_router.post("/accounts/{account_id}/sync")
async def sync_account_now(
    account_id: int,
    user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    org = await ensure_default_org_seeded(db)
    org_id = user.organization_id or org.id
    acct = await db.get(EmailAccount, account_id)
    if acct is None or not _user_can_access_account(acct, user, org_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Mail account not found")
    rules = list(
        (await db.execute(select(EmailFilterRule).where(EmailFilterRule.organization_id == org_id)))
        .scalars()
        .all()
    )
    try:
        new_count = await sync_email_account(db, acct, rules)
        return {"status": "SYNCED", "new_messages": new_count}
    except Exception as exc:
        acct.last_sync_status = "ERROR"
        acct.last_error = str(exc)
        await db.flush()
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"Mail sync failed: {exc}")


@mail_router.post("/demo-seed")
async def seed_demo_inbox(
    user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> dict[str, int]:
    org = await ensure_default_org_seeded(db)
    return await seed_sample_usav_inbox(db, user.organization_id or org.id, user.id, user.email)


# ============================================================================
# MESSAGES, TRIAGE & AI TASK SUGGESTIONS
# ============================================================================

@mail_router.get("/messages", response_model=EmailMessageListResponse)
async def list_mail_messages(
    user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
    bucket: Annotated[str, Query()] = "ALL",
    account_id: Annotated[Optional[int], Query()] = None,
    only_starred: Annotated[bool, Query()] = False,
    only_suggested: Annotated[bool, Query()] = False,
    search: Annotated[Optional[str], Query()] = None,
) -> EmailMessageListResponse:
    org = await ensure_default_org_seeded(db)
    org_id = user.organization_id or org.id
    allowed_acct_ids = await _user_accessible_account_ids(db, org_id, user.id)
    if not allowed_acct_ids:
        return EmailMessageListResponse(items=[], counts={"ALL": 0, "FOCUS": 0, "SIGNAL": 0, "NOISE": 0, "SUGGESTED": 0})
    all_rows = (
        await db.execute(
            select(EmailMessage)
            .where(
                EmailMessage.organization_id == org_id,
                EmailMessage.account_id.in_(allowed_acct_ids),
            )
            .order_by(EmailMessage.received_at.desc().nulls_last(), EmailMessage.id.desc())
            .limit(200)
        )
    ).scalars().all()

    counts = {
        "ALL": len(all_rows),
        "FOCUS": sum(1 for r in all_rows if r.triage_bucket == "FOCUS"),
        "SIGNAL": sum(1 for r in all_rows if r.triage_bucket == "SIGNAL"),
        "NOISE": sum(1 for r in all_rows if r.triage_bucket == "NOISE"),
        "SUGGESTED": sum(
            1
            for r in all_rows
            if isinstance(r.suggested_task_json, dict) and r.suggested_task_json.get("status") == "PENDING"
        ),
    }

    filtered = all_rows
    if account_id is not None:
        filtered = [r for r in filtered if r.account_id == account_id]
    if bucket.upper() in ("FOCUS", "SIGNAL", "NOISE"):
        filtered = [r for r in filtered if r.triage_bucket == bucket.upper()]
    if only_starred:
        filtered = [r for r in filtered if r.is_starred]
    if only_suggested:
        filtered = [
            r
            for r in filtered
            if isinstance(r.suggested_task_json, dict) and r.suggested_task_json.get("status") == "PENDING"
        ]
    if search and search.strip():
        q = search.strip().lower()
        filtered = [
            r
            for r in filtered
            if q in (r.subject or "").lower()
            or q in (r.sender_name or "").lower()
            or q in (r.sender_email or "").lower()
            or q in (r.snippet or "").lower()
        ]

    return EmailMessageListResponse(
        items=[EmailMessageOut.model_validate(r) for r in filtered],
        counts=counts,
    )


@mail_router.patch("/messages/{message_id}", response_model=EmailMessageOut)
async def patch_mail_message(
    message_id: int,
    payload: EmailMessagePatch,
    user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> EmailMessageOut:
    org = await ensure_default_org_seeded(db)
    org_id = user.organization_id or org.id
    msg = await db.get(EmailMessage, message_id)
    allowed_acct_ids = set(await _user_accessible_account_ids(db, org_id, user.id))
    if msg is None or msg.organization_id != org_id or msg.account_id not in allowed_acct_ids:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Message not found")
    if payload.is_read is not None:
        msg.is_read = payload.is_read
    if payload.is_starred is not None:
        msg.is_starred = payload.is_starred
    if payload.triage_bucket is not None:
        msg.triage_bucket = payload.triage_bucket
        msg.triage_reason = f"Manually moved to {payload.triage_bucket}"
        if payload.create_sender_rule and msg.sender_email:
            db.add(
                EmailFilterRule(
                    organization_id=org_id,
                    name=f"Always {payload.triage_bucket}: {msg.sender_email}",
                    match_sender=msg.sender_email,
                    target_bucket=payload.triage_bucket,
                    auto_suggest_task=(payload.triage_bucket == "FOCUS"),
                    is_enabled=True,
                )
            )
    await db.flush()
    return EmailMessageOut.model_validate(msg)


@mail_router.post("/agent/scan")
async def trigger_mail_agent_scan(
    user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
    respect_working_hours: Annotated[bool, Query()] = False,
) -> dict[str, int]:
    org = await ensure_default_org_seeded(db)
    return await scan_emails_and_suggest_tasks(
        db,
        user.organization_id or org.id,
        respect_working_hours=respect_working_hours,
    )


@mail_router.post("/messages/{message_id}/approve-task", response_model=TaskItemOut)
async def approve_suggested_task(
    message_id: int,
    payload: ApproveSuggestedTaskRequest,
    user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> TaskItemOut:
    org = await ensure_default_org_seeded(db)
    org_id = user.organization_id or org.id
    msg = await db.get(EmailMessage, message_id)
    allowed_acct_ids = set(await _user_accessible_account_ids(db, org_id, user.id))
    if msg is None or msg.organization_id != org_id or msg.account_id not in allowed_acct_ids:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Message not found")

    sug = dict(msg.suggested_task_json or {})
    title = (payload.title or sug.get("title") or msg.subject or "Email Follow-Up")[:255]
    description = payload.description or sug.get("description") or (msg.snippet or "")
    priority = payload.priority or sug.get("priority") or "MEDIUM"
    module_key = payload.module_key or sug.get("module_key") or "task_calendar"
    due_raw = sug.get("due_at")
    due_at = None
    if due_raw:
        try:
            due_at = datetime.fromisoformat(str(due_raw))
        except ValueError:
            due_at = None

    task = TaskItem(
        organization_id=org_id,
        department_id=user.department_id,
        assignee_id=user.id,
        title=title,
        description=description,
        module_key=module_key,
        status="TODO",
        priority=priority,
        due_at=due_at,
        source_type="EMAIL",
        linked_entity_type="email_message",
        linked_entity_id=str(msg.id),
        action_url=str(sug.get("action_url") or "/mail"),
    )
    db.add(task)
    await db.flush()

    sug["status"] = "APPROVED"
    sug["created_task_id"] = task.id
    msg.suggested_task_json = sug
    db.add(
        DomainEvent(
            organization_id=org_id,
            module_key=module_key,
            event_type="mail.task_approved",
            entity_type="task_item",
            entity_id=str(task.id),
            severity="INFO",
            title=f"Approved Email Task: {task.title[:80]}",
            summary_json={"email_id": msg.id, "priority": task.priority},
        )
    )
    await db.flush()
    return TaskItemOut.model_validate(task)


@mail_router.post("/messages/{message_id}/dismiss-task", response_model=EmailMessageOut)
async def dismiss_suggested_task(
    message_id: int,
    user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> EmailMessageOut:
    org = await ensure_default_org_seeded(db)
    org_id = user.organization_id or org.id
    msg = await db.get(EmailMessage, message_id)
    allowed_acct_ids = set(await _user_accessible_account_ids(db, org_id, user.id))
    if msg is None or msg.organization_id != org_id or msg.account_id not in allowed_acct_ids:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Message not found")
    sug = dict(msg.suggested_task_json or {})
    sug["status"] = "DISMISSED"
    msg.suggested_task_json = sug
    await db.flush()
    return EmailMessageOut.model_validate(msg)


# ============================================================================
# CUSTOM MACRO FILTER RULES
# ============================================================================

@mail_router.get("/rules", response_model=list[EmailFilterRuleOut])
async def list_filter_rules(
    user: Annotated[User, Depends(require_permission("task_calendar.view", "org.admin"))],
    db: AsyncSession = Depends(get_db),
) -> list[EmailFilterRuleOut]:
    org = await ensure_default_org_seeded(db)
    org_id = user.organization_id or org.id
    rows = (
        await db.execute(
            select(EmailFilterRule)
            .where(EmailFilterRule.organization_id == org_id)
            .order_by(EmailFilterRule.created_at.desc())
        )
    ).scalars().all()
    return [EmailFilterRuleOut.model_validate(r) for r in rows]


@mail_router.post("/rules", response_model=EmailFilterRuleOut, status_code=status.HTTP_201_CREATED)
async def create_filter_rule(
    payload: EmailFilterRuleCreate,
    user: Annotated[User, Depends(require_permission("task_calendar.manage", "org.admin"))],
    db: AsyncSession = Depends(get_db),
) -> EmailFilterRuleOut:
    org = await ensure_default_org_seeded(db)
    org_id = user.organization_id or org.id
    rule = EmailFilterRule(
        organization_id=org_id,
        name=payload.name,
        match_sender=payload.match_sender,
        match_subject=payload.match_subject,
        target_bucket=payload.target_bucket,
        auto_suggest_task=payload.auto_suggest_task,
        priority_override=payload.priority_override,
        is_enabled=True,
    )
    db.add(rule)
    await db.flush()
    return EmailFilterRuleOut.model_validate(rule)


@mail_router.delete("/rules/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_filter_rule(
    rule_id: int,
    user: Annotated[User, Depends(require_permission("task_calendar.manage", "org.admin"))],
    db: AsyncSession = Depends(get_db),
) -> None:
    org = await ensure_default_org_seeded(db)
    org_id = user.organization_id or org.id
    rule = await db.get(EmailFilterRule, rule_id)
    if rule is None or rule.organization_id != org_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Filter rule not found")
    await db.delete(rule)
    await db.flush()
