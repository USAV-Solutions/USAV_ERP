"""
Orbit Mail service layer:
- Fernet secret encryption for IMAP app passwords
- Google OAuth2 (Gmail) & Zoho Mail OAuth2 authorization/token exchange
- Gmail REST API, Zoho Mail REST API, and IMAP SSL inbox sync
- Working-hours AI agent task suggestion sweep
- Sample bilingual USAV inbox seeder for instant demo/testing
"""
import asyncio
import base64
import email
import hashlib
import imaplib
from datetime import datetime, timedelta, timezone
from email.header import decode_header
from email.utils import parseaddr, parsedate_to_datetime
from typing import Any, Optional
from urllib.parse import urlencode

import httpx
from cryptography.fernet import Fernet
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.orbit_core import DomainEvent, EmailAccount, EmailFilterRule, EmailMessage
from app.modules.orbit_workspace.mail_triage import (
    classify_email_macro,
    is_within_working_hours,
    suggest_task_from_email,
)


def _fernet() -> Fernet:
    digest = hashlib.sha256(settings.secret_key.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_secret(raw: str) -> str:
    return _fernet().encrypt(raw.encode("utf-8")).decode("utf-8")


def decrypt_secret(token: str) -> str:
    return _fernet().decrypt(token.encode("utf-8")).decode("utf-8")


def decrypt_secret_safe(value: Optional[str]) -> Optional[str]:
    """Decrypt a Fernet token, falling back to raw string for legacy unencrypted values."""
    if not value:
        return value
    try:
        return decrypt_secret(value)
    except Exception:
        return value


# ============================================================================
# OAUTH HELPERS (GOOGLE & ZOHO MAIL)
# ============================================================================

def get_mail_provider_status() -> dict[str, Any]:
    google_ready = bool(settings.google_mail_client_id and settings.google_mail_client_secret)
    zoho_client_id = settings.zoho_mail_client_id or settings.zoho_client_id
    zoho_secret = settings.zoho_mail_client_secret or settings.zoho_client_secret
    zoho_ready = bool(zoho_client_id and zoho_secret)
    return {
        "google_oauth_configured": google_ready,
        "zoho_oauth_configured": zoho_ready,
        "imap_available": True,
        "google_redirect_uri": settings.google_mail_redirect_uri or None,
        "zoho_redirect_uri": settings.zoho_mail_redirect_uri or None,
    }


def build_google_oauth_url(state: str, redirect_uri: str) -> str:
    params = {
        "client_id": settings.google_mail_client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": "openid email profile https://www.googleapis.com/auth/gmail.readonly",
        "access_type": "offline",
        "prompt": "consent",
        "state": state,
    }
    return f"https://accounts.google.com/o/oauth2/v2/auth?{urlencode(params)}"


async def exchange_google_code(code: str, redirect_uri: str) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=20.0) as client:
        tok_resp = await client.post(
            "https://oauth2.googleapis.com/token",
            data={
                "code": code,
                "client_id": settings.google_mail_client_id,
                "client_secret": settings.google_mail_client_secret,
                "redirect_uri": redirect_uri,
                "grant_type": "authorization_code",
            },
        )
        tok_resp.raise_for_status()
        tok = tok_resp.json()
        access_token = tok["access_token"]
        info_resp = await client.get(
            "https://www.googleapis.com/oauth2/v3/userinfo",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        info_resp.raise_for_status()
        info = info_resp.json()
        expires_at = datetime.now(timezone.utc) + timedelta(seconds=int(tok.get("expires_in", 3600)))
        return {
            "email_address": info["email"],
            "display_name": info.get("name") or info["email"],
            "access_token": access_token,
            "refresh_token": tok.get("refresh_token"),
            "expires_at": expires_at,
        }


def build_zoho_oauth_url(state: str, redirect_uri: str) -> str:
    client_id = settings.zoho_mail_client_id or settings.zoho_client_id
    params = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": "ZohoMail.messages.READ,ZohoMail.accounts.READ",
        "access_type": "offline",
        "prompt": "consent",
        "state": state,
    }
    return f"{settings.zoho_accounts_url}/oauth/v2/auth?{urlencode(params)}"


async def exchange_zoho_code(code: str, redirect_uri: str) -> dict[str, Any]:
    client_id = settings.zoho_mail_client_id or settings.zoho_client_id
    client_secret = settings.zoho_mail_client_secret or settings.zoho_client_secret
    async with httpx.AsyncClient(timeout=20.0) as client:
        tok_resp = await client.post(
            f"{settings.zoho_accounts_url}/oauth/v2/token",
            data={
                "code": code,
                "client_id": client_id,
                "client_secret": client_secret,
                "redirect_uri": redirect_uri,
                "grant_type": "authorization_code",
            },
        )
        tok_resp.raise_for_status()
        tok = tok_resp.json()
        access_token = tok["access_token"]
        acct_resp = await client.get(
            "https://mail.zoho.com/api/accounts",
            headers={"Authorization": f"Zoho-oauthtoken {access_token}"},
        )
        acct_resp.raise_for_status()
        data_list = acct_resp.json().get("data") or []
        first = data_list[0] if data_list else {}
        email_addr = first.get("primaryEmailAddress") or first.get("mailboxAddress") or "zoho-user@zoho.com"
        expires_at = datetime.now(timezone.utc) + timedelta(seconds=int(tok.get("expires_in", 3600)))
        return {
            "email_address": email_addr,
            "display_name": first.get("displayName") or email_addr,
            "external_account_id": str(first.get("accountId") or ""),
            "access_token": access_token,
            "refresh_token": tok.get("refresh_token"),
            "expires_at": expires_at,
        }


# ============================================================================
# MAIL SYNCERS (GMAIL REST, ZOHO MAIL REST, IMAP SSL)
# ============================================================================

def _decode_mime_header(value: Optional[str]) -> str:
    if not value:
        return ""
    parts = decode_header(value)
    out: list[str] = []
    for text_part, charset in parts:
        if isinstance(text_part, bytes):
            try:
                out.append(text_part.decode(charset or "utf-8", errors="replace"))
            except LookupError:
                out.append(text_part.decode("utf-8", errors="replace"))
        else:
            out.append(str(text_part))
    return "".join(out).strip()


def _extract_body_text(msg: email.message.Message) -> str:
    if msg.is_multipart():
        for part in msg.walk():
            ctype = part.get_content_type()
            disp = str(part.get("Content-Disposition") or "")
            if ctype == "text/plain" and "attachment" not in disp:
                payload = part.get_payload(decode=True)
                if payload:
                    charset = part.get_content_charset() or "utf-8"
                    return payload.decode(charset, errors="replace").strip()
        return ""
    payload = msg.get_payload(decode=True)
    if payload:
        charset = msg.get_content_charset() or "utf-8"
        return payload.decode(charset, errors="replace").strip()
    return ""


def _fetch_imap_sync(
    host: str,
    port: int,
    username: str,
    password: str,
    limit: int = 25,
) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    conn = imaplib.IMAP4_SSL(host, port)
    try:
        conn.login(username, password)
        conn.select("INBOX")
        _, data = conn.search(None, "ALL")
        msg_ids = (data[0] or b"").split()
        recent_ids = list(reversed(msg_ids[-limit:]))
        for mid in recent_ids:
            _, fetched = conn.fetch(mid, "(RFC822)")
            if not fetched or not isinstance(fetched[0], tuple):
                continue
            raw_bytes = fetched[0][1]
            parsed = email.message_from_bytes(raw_bytes)
            from_hdr = _decode_mime_header(parsed.get("From"))
            sender_name, sender_email = parseaddr(from_hdr)
            subject = _decode_mime_header(parsed.get("Subject"))
            body = _extract_body_text(parsed)
            date_hdr = parsed.get("Date")
            received_at: Optional[datetime] = None
            if date_hdr:
                try:
                    received_at = parsedate_to_datetime(date_hdr)
                    if received_at.tzinfo is None:
                        received_at = received_at.replace(tzinfo=timezone.utc)
                except Exception:
                    received_at = datetime.now(timezone.utc)
            ext_id = (parsed.get("Message-ID") or f"imap-{mid.decode()}").strip()[:250]
            items.append(
                {
                    "external_message_id": ext_id,
                    "thread_id": (parsed.get("In-Reply-To") or ext_id)[:250],
                    "sender_name": sender_name or sender_email,
                    "sender_email": sender_email,
                    "subject": subject[:500],
                    "snippet": body[:280].replace("\r", " ").replace("\n", " "),
                    "body_preview": body[:4000],
                    "received_at": received_at or datetime.now(timezone.utc),
                    "is_read": False,
                }
            )
    finally:
        try:
            conn.logout()
        except Exception:
            pass
    return items


async def _fetch_gmail_messages(account: EmailAccount, limit: int = 25) -> list[dict[str, Any]]:
    access_token = decrypt_secret_safe(account.oauth_access_token)
    refresh_token = decrypt_secret_safe(account.oauth_refresh_token)
    if not access_token:
        raise ValueError("Missing Gmail OAuth access token")

    async with httpx.AsyncClient(timeout=20.0) as client:
        # Refresh token if close to expiry
        if (
            account.token_expires_at
            and refresh_token
            and account.token_expires_at <= datetime.now(timezone.utc) + timedelta(minutes=2)
        ):
            r = await client.post(
                "https://oauth2.googleapis.com/token",
                data={
                    "client_id": settings.google_mail_client_id,
                    "client_secret": settings.google_mail_client_secret,
                    "refresh_token": refresh_token,
                    "grant_type": "refresh_token",
                },
            )
            if r.status_code == 200:
                tok = r.json()
                access_token = tok["access_token"]
                account.oauth_access_token = encrypt_secret(access_token)
                account.token_expires_at = datetime.now(timezone.utc) + timedelta(seconds=int(tok.get("expires_in", 3600)))

        headers = {"Authorization": f"Bearer {access_token}"}
        list_resp = await client.get(
            "https://gmail.googleapis.com/gmail/v1/users/me/messages",
            headers=headers,
            params={"maxResults": limit, "labelIds": "INBOX"},
        )
        list_resp.raise_for_status()
        msgs = list_resp.json().get("messages") or []
        results: list[dict[str, Any]] = []
        for m in msgs:
            mid = m["id"]
            detail = await client.get(
                f"https://gmail.googleapis.com/gmail/v1/users/me/messages/{mid}",
                headers=headers,
                params={"format": "metadata", "metadataHeaders": ["From", "Subject", "Date"]},
            )
            if detail.status_code != 200:
                continue
            payload = detail.json()
            hdrs = {h["name"].lower(): h["value"] for h in (payload.get("payload", {}).get("headers") or [])}
            sender_name, sender_email = parseaddr(hdrs.get("from", ""))
            date_str = hdrs.get("date")
            try:
                received_at = parsedate_to_datetime(date_str) if date_str else datetime.now(timezone.utc)
            except Exception:
                received_at = datetime.now(timezone.utc)
            snippet = str(payload.get("snippet") or "")
            results.append(
                {
                    "external_message_id": mid,
                    "thread_id": payload.get("threadId") or mid,
                    "sender_name": sender_name or sender_email,
                    "sender_email": sender_email,
                    "subject": str(hdrs.get("subject") or "")[:500],
                    "snippet": snippet[:400],
                    "body_preview": snippet[:4000],
                    "received_at": received_at,
                    "is_read": "UNREAD" not in (payload.get("labelIds") or []),
                }
            )
        return results


async def _fetch_zoho_messages(account: EmailAccount, limit: int = 25) -> list[dict[str, Any]]:
    access_token = decrypt_secret_safe(account.oauth_access_token)
    if not access_token or not account.external_account_id:
        raise ValueError("Missing Zoho Mail token or accountId")
    async with httpx.AsyncClient(timeout=20.0) as client:
        resp = await client.get(
            f"https://mail.zoho.com/api/accounts/{account.external_account_id}/messages/view",
            headers={"Authorization": f"Zoho-oauthtoken {access_token}"},
            params={"limit": limit},
        )
        resp.raise_for_status()
        data = resp.json().get("data") or []
        results: list[dict[str, Any]] = []
        for row in data:
            ts = row.get("receivedTime")
            try:
                received_at = datetime.fromtimestamp(int(ts) / 1000.0, tz=timezone.utc) if ts else datetime.now(timezone.utc)
            except Exception:
                received_at = datetime.now(timezone.utc)
            snippet = str(row.get("summary") or "")
            results.append(
                {
                    "external_message_id": str(row.get("messageId")),
                    "thread_id": str(row.get("threadId") or row.get("messageId")),
                    "sender_name": str(row.get("sender") or row.get("fromAddress") or ""),
                    "sender_email": str(row.get("fromAddress") or ""),
                    "subject": str(row.get("subject") or "")[:500],
                    "snippet": snippet[:400],
                    "body_preview": snippet[:4000],
                    "received_at": received_at,
                    "is_read": str(row.get("status", "1")) != "0",
                }
            )
        return results


async def sync_email_account(
    db: AsyncSession,
    account: EmailAccount,
    custom_rules: list[EmailFilterRule],
    limit: int = 25,
) -> int:
    """Pull messages from the account's provider, run Macro triage, and upsert into DB."""
    now = datetime.now(timezone.utc)
    if account.provider == "GMAIL_OAUTH":
        raw_items = await _fetch_gmail_messages(account, limit=limit)
    elif account.provider == "ZOHO_MAIL_OAUTH":
        raw_items = await _fetch_zoho_messages(account, limit=limit)
    elif account.provider == "IMAP":
        if not account.imap_host or not account.imap_username or not account.imap_password_enc:
            raise ValueError("IMAP host/username/password missing")
        password = decrypt_secret(account.imap_password_enc)
        raw_items = await asyncio.to_thread(
            _fetch_imap_sync,
            account.imap_host,
            account.imap_port or 993,
            account.imap_username,
            password,
            limit,
        )
    else:
        raw_items = []

    inserted = 0
    for item in raw_items:
        existing = (
            await db.execute(
                select(EmailMessage).where(
                    EmailMessage.account_id == account.id,
                    EmailMessage.external_message_id == item["external_message_id"],
                )
            )
        ).scalar_one_or_none()
        if existing is not None:
            continue
        bucket, reason, confidence = classify_email_macro(
            item.get("sender_email"),
            item.get("sender_name"),
            item.get("subject"),
            item.get("snippet"),
            custom_rules=custom_rules,
        )
        db.add(
            EmailMessage(
                organization_id=account.organization_id,
                account_id=account.id,
                external_message_id=item["external_message_id"],
                thread_id=item.get("thread_id"),
                sender_name=item.get("sender_name"),
                sender_email=item.get("sender_email"),
                subject=item.get("subject") or "",
                snippet=item.get("snippet"),
                body_preview=item.get("body_preview"),
                received_at=item.get("received_at"),
                is_read=bool(item.get("is_read", False)),
                folder="INBOX",
                triage_bucket=bucket,
                triage_reason=reason,
                triage_confidence=confidence,
            )
        )
        inserted += 1

    account.last_synced_at = now
    account.last_sync_status = "SYNCED"
    account.last_error = None
    await db.flush()
    return inserted


async def sync_all_active_email_accounts(
    db: AsyncSession,
    organization_id: int,
    respect_working_hours: bool = True,
    now_utc: Optional[datetime] = None,
) -> dict[str, int]:
    """Pull new messages for every active real (non-demo) email account in the org."""
    now = now_utc or datetime.now(timezone.utc)
    accounts = (
        await db.execute(
            select(EmailAccount).where(
                EmailAccount.organization_id == organization_id,
                EmailAccount.is_active.is_(True),
            )
        )
    ).scalars().all()
    rules = list(
        (
            await db.execute(
                select(EmailFilterRule).where(EmailFilterRule.organization_id == organization_id)
            )
        )
        .scalars()
        .all()
    )
    synced_accounts = 0
    new_messages = 0
    skipped = 0
    for acct in accounts:
        has_live_creds = (
            (acct.provider in ("GMAIL_OAUTH", "ZOHO_MAIL_OAUTH") and bool(acct.oauth_access_token))
            or (acct.provider == "IMAP" and bool(acct.imap_password_enc))
        )
        if not has_live_creds:
            skipped += 1
            continue
        if respect_working_hours and not is_within_working_hours(acct.working_hours_json, now_utc=now):
            skipped += 1
            continue
        try:
            new_messages += await sync_email_account(db, acct, rules, limit=15)
            synced_accounts += 1
        except Exception as exc:
            acct.last_sync_status = "ERROR"
            acct.last_error = str(exc)[:500]
            await db.flush()
    return {"synced_accounts": synced_accounts, "new_messages": new_messages, "skipped": skipped}


async def scan_emails_and_suggest_tasks(
    db: AsyncSession,
    organization_id: int,
    respect_working_hours: bool = True,
    now_utc: Optional[datetime] = None,
) -> dict[str, int]:
    """
    Scan unprocessed FOCUS / high-signal messages and attach AI task suggestions.
    When respect_working_hours=True, only runs for accounts currently inside working hours.
    """
    now = now_utc or datetime.now(timezone.utc)
    accounts = (
        await db.execute(
            select(EmailAccount).where(
                EmailAccount.organization_id == organization_id,
                EmailAccount.is_active.is_(True),
            )
        )
    ).scalars().all()

    active_account_ids: list[int] = []
    skipped_accounts = 0
    for acct in accounts:
        wh = acct.working_hours_json or {}
        if respect_working_hours and (
            not wh.get("auto_suggest_tasks", True)
            or not is_within_working_hours(wh, now_utc=now)
        ):
            skipped_accounts += 1
            continue
        active_account_ids.append(acct.id)

    if not active_account_ids:
        return {"scanned": 0, "suggested": 0, "skipped_accounts": skipped_accounts}

    msgs = (
        await db.execute(
            select(EmailMessage)
            .where(
                EmailMessage.organization_id == organization_id,
                EmailMessage.account_id.in_(active_account_ids),
                EmailMessage.triage_bucket.in_(("FOCUS", "SIGNAL")),
                EmailMessage.suggested_task_json.is_(None),
            )
            .order_by(EmailMessage.received_at.desc().nulls_last())
            .limit(30)
        )
    ).scalars().all()

    suggested = 0
    for msg in msgs:
        sug = suggest_task_from_email(
            subject=msg.subject,
            snippet=msg.snippet or "",
            sender_name=msg.sender_name,
            triage_bucket=msg.triage_bucket,
            now_utc=now,
        )
        msg.ai_processed_at = now
        if sug:
            msg.suggested_task_json = sug
            suggested += 1
            db.add(
                DomainEvent(
                    organization_id=organization_id,
                    module_key="task_calendar",
                    event_type="mail.task_suggested",
                    entity_type="email_message",
                    entity_id=str(msg.id),
                    severity="INFO",
                    title=f"AI Suggested Task: {sug['title'][:80]}",
                    summary_json={"priority": sug["priority"], "from": msg.sender_name},
                    occurred_at=now,
                )
            )
    await db.flush()
    return {"scanned": len(msgs), "suggested": suggested, "skipped_accounts": skipped_accounts}


# ============================================================================
# BILINGUAL USAV SAMPLE INBOX SEEDER
# ============================================================================

SAMPLE_USAV_EMAILS: tuple[dict[str, Any], ...] = (
    {
        "ext": "sample-usav-1",
        "sender_name": "Usav, Ajax",
        "sender_email": "ops@usavsolutions.com",
        "subject": "USAV Vietnam – Bổ sung quy trình Receiving Audit và điều chỉnh phân công công việc",
        "snippet": "Hi US Team, Please find below the PO Receiving Audit Report. 26 out of 42 unboxed POs (61.9%) are still missing receiving images.",
        "hours_ago": 2,
        "unread": True,
    },
    {
        "ext": "sample-usav-2",
        "sender_name": "Sơn, Usav",
        "sender_email": "son@usavsolutions.com",
        "subject": "KHẨN – Rà soát và ưu tiên xử lý đơn hàng trước Giáng sinh",
        "snippet": "Dear Anh Long, Em gửi danh sách đơn hàng cần ưu tiên xử lý hôm nay để kịp giao trước lễ.",
        "hours_ago": 4,
        "unread": True,
    },
    {
        "ext": "sample-usav-3",
        "sender_name": "Usav Solutions",
        "sender_email": "info@usavsolutions.com",
        "subject": "[TASK-VN] Create & Update Listings – Bose Companion 2 Series III Left Speaker (Brand New)",
        "snippet": "Hi Sơn and Vietnam Team, Please add the following task to Zoho Projects US-38 and assign to the appropriate team members.",
        "hours_ago": 6,
        "unread": True,
    },
    {
        "ext": "sample-usav-4",
        "sender_name": "Usav, Sơn",
        "sender_email": "son@usavsolutions.com",
        "subject": "URGENT – Daily Inventory Shortage & Purchasing Plan Report",
        "snippet": "Dear Anh Long, Em đã sửa lại hầu hết các review của Anh. Có vài mã đang thiếu số lượng on hand cần đặt thêm.",
        "hours_ago": 14,
        "unread": True,
    },
    {
        "ext": "sample-usav-5",
        "sender_name": "Usav Solutions",
        "sender_email": "info@usavsolutions.com",
        "subject": "Walmart seller",
        "snippet": "Verification code and marketplace seller account notification for USAV Solutions.",
        "hours_ago": 20,
        "unread": False,
    },
    {
        "ext": "sample-usav-6",
        "sender_name": "Bright Data",
        "sender_email": "noreply@brightdata.com",
        "subject": "Important Notice Regarding Service Restrictions",
        "snippet": "We are writing to notify you of an immediate change affecting access to your services.",
        "hours_ago": 36,
        "unread": True,
    },
    {
        "ext": "sample-usav-7",
        "sender_name": "Alibaba",
        "sender_email": "offers@alibaba.com",
        "subject": "nhu cầu lớn [Xu hướng]: Khám phá xu hướng trong ngành của bạn hôm nay",
        "snippet": "Unsubscribe anytime. Special promotional wholesale offers and trending products.",
        "hours_ago": 42,
        "unread": True,
    },
    {
        "ext": "sample-usav-8",
        "sender_name": "Alibaba",
        "sender_email": "deals@alibaba.com",
        "subject": "ESP32 S3: sản phẩm hiếm có [Hàng bán chạy]: sắp hết hàng",
        "snippet": "Giá thanh lý đặc biệt đang chờ bạn trên Alibaba. Unsubscribe.",
        "hours_ago": 60,
        "unread": True,
    },
)


async def seed_sample_usav_inbox(
    db: AsyncSession,
    organization_id: int,
    user_id: Optional[int],
    user_email: Optional[str] = None,
) -> dict[str, int]:
    """Create a realistic sample bilingual USAV inbox scoped to the calling user."""
    demo_addr = (user_email or f"demo-u{user_id or 0}@usavsolutions.com").strip().lower()
    acct = (
        await db.execute(
            select(EmailAccount).where(
                EmailAccount.organization_id == organization_id,
                EmailAccount.email_address == demo_addr,
                EmailAccount.provider == "IMAP",
            )
        )
    ).scalar_one_or_none()
    if acct is None:
        acct = EmailAccount(
            organization_id=organization_id,
            user_id=user_id,
            provider="IMAP",
            email_address=demo_addr,
            display_name="USAV Sample Inbox (Macro Demo)",
            imap_host="imap.gmail.com",
            imap_port=993,
            is_active=True,
            last_sync_status="DEMO",
            last_synced_at=datetime.now(timezone.utc),
        )
        db.add(acct)
        await db.flush()

    rules = list(
        (
            await db.execute(
                select(EmailFilterRule).where(EmailFilterRule.organization_id == organization_id)
            )
        )
        .scalars()
        .all()
    )
    now = datetime.now(timezone.utc)
    added = 0
    for item in SAMPLE_USAV_EMAILS:
        exists = (
            await db.execute(
                select(EmailMessage).where(
                    EmailMessage.account_id == acct.id,
                    EmailMessage.external_message_id == item["ext"],
                )
            )
        ).scalar_one_or_none()
        if exists:
            continue
        bucket, reason, confidence = classify_email_macro(
            item["sender_email"],
            item["sender_name"],
            item["subject"],
            item["snippet"],
            custom_rules=rules,
        )
        db.add(
            EmailMessage(
                organization_id=organization_id,
                account_id=acct.id,
                external_message_id=item["ext"],
                thread_id=item["ext"],
                sender_name=item["sender_name"],
                sender_email=item["sender_email"],
                subject=item["subject"],
                snippet=item["snippet"],
                body_preview=item["snippet"],
                received_at=now - timedelta(hours=int(item["hours_ago"])),
                is_read=not item["unread"],
                folder="INBOX",
                triage_bucket=bucket,
                triage_reason=reason,
                triage_confidence=confidence,
            )
        )
        added += 1
    await db.flush()
    scan_res = await scan_emails_and_suggest_tasks(
        db, organization_id, respect_working_hours=False, now_utc=now
    )
    return {"inserted": added, "suggested": scan_res["suggested"]}
