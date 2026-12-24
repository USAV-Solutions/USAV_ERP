"""Unit tests for Email Login, Self-Registration, Admin Approval, and Per-User Mail Privacy."""
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.models.orbit_core import DomainEvent, EmailAccount, TaskItem
from app.models.user import User, UserRole
from app.modules.auth.routes import _infer_imap_host, register_with_email
from app.modules.auth.schemas import EmailRegisterRequest
from app.modules.orbit_workspace.mail_routes import _user_can_access_account
from app.repositories.user import UserRepository


@pytest.mark.asyncio
async def test_user_repo_get_by_username_or_email_prefers_email_with_at():
    session = AsyncMock()
    expected = SimpleNamespace(id=5, username="usav.hongquang", email="usav.hongquang@gmail.com")
    result = MagicMock()
    result.scalar_one_or_none.return_value = expected
    session.execute.return_value = result

    repo = UserRepository(session)
    found = await repo.get_by_username_or_email("USAV.HongQuang@Gmail.com")
    assert found is expected
    assert await repo.get_by_email("  USAV.HONGQUANG@gmail.com ") is expected


def test_infer_imap_host_presets():
    assert _infer_imap_host("alice@gmail.com", None) == "imap.gmail.com"
    assert _infer_imap_host("ops@usavshop.com", None) == "imap.zoho.com"
    assert _infer_imap_host("bob@outlook.com", None) == "outlook.office365.com"
    assert _infer_imap_host("team@custom.org", "mail.custom.org") == "mail.custom.org"
    assert _infer_imap_host("team@unknown.org", None) is None


def test_per_user_mail_privacy_guard():
    alice = SimpleNamespace(id=10)
    bob = SimpleNamespace(id=20)
    alice_acct = SimpleNamespace(organization_id=1, user_id=10)
    shared_acct = SimpleNamespace(organization_id=1, user_id=None)

    assert _user_can_access_account(alice_acct, alice, 1) is True
    assert _user_can_access_account(alice_acct, bob, 1) is False
    assert _user_can_access_account(shared_acct, bob, 1) is True
    assert _user_can_access_account(alice_acct, alice, 2) is False


@pytest.mark.asyncio
async def test_register_with_email_creates_pending_user_and_optional_imap_account(monkeypatch):
    added = []
    db = AsyncMock()
    db.add = MagicMock(side_effect=added.append)
    db.flush = AsyncMock()

    async def fake_refresh(obj):
        if getattr(obj, "id", None) is None:
            obj.id = 99

    db.refresh = AsyncMock(side_effect=fake_refresh)

    fake_org = SimpleNamespace(id=1, name="USAV Solutions")
    monkeypatch.setattr("app.modules.auth.routes.ensure_default_org_seeded", AsyncMock(return_value=fake_org))
    monkeypatch.setattr("app.modules.auth.routes.UserRepository.email_exists", AsyncMock(return_value=False))
    monkeypatch.setattr("app.modules.auth.routes.UserRepository.username_exists", AsyncMock(return_value=False))

    # Avoid hashing latency in unit test
    monkeypatch.setattr("app.modules.auth.routes.get_password_hash", lambda p: f"hashed:{p}")
    monkeypatch.setattr("app.modules.auth.routes._notify_admin_of_registration", AsyncMock())

    # Department lookup returns None
    dept_res = MagicMock()
    dept_res.scalar_one_or_none.return_value = None
    db.execute.return_value = dept_res

    payload = EmailRegisterRequest(
        email="New.Staff@gmail.com",
        full_name="New Staff",
        password="StrongPassword123",
        connect_email_sync=True,
        mail_app_password="abcd efgh ijkl mnop",
    )
    resp = await register_with_email(payload, db)
    assert resp.status == "PENDING_APPROVAL"
    assert resp.email == "new.staff@gmail.com"
    assert resp.email_sync_configured is True

    created_user = next(o for o in added if isinstance(o, User))
    assert created_user.is_active is False
    assert created_user.is_superuser is False
    assert created_user.role == UserRole.WAREHOUSE_OP

    created_mail = next(o for o in added if isinstance(o, EmailAccount))
    assert created_mail.imap_host == "imap.gmail.com"
    assert created_mail.imap_password_enc != "abcd efgh ijkl mnop"

    assert any(isinstance(o, DomainEvent) and o.event_type == "auth.registration_pending" for o in added)
    assert any(isinstance(o, TaskItem) and str(o.action_url).startswith("/admin/users?editUser=") for o in added)


def test_secret_encryption_roundtrip_and_legacy_fallback():
    from app.modules.orbit_workspace.mail_service import decrypt_secret_safe, encrypt_secret

    raw = "ya29.sample-oauth-token-secret"
    encrypted = encrypt_secret(raw)
    assert encrypted != raw
    assert decrypt_secret_safe(encrypted) == raw
    assert decrypt_secret_safe("legacy-plain-token") == "legacy-plain-token"
    assert decrypt_secret_safe(None) is None


@pytest.mark.asyncio
async def test_get_current_user_enforces_session_epoch(monkeypatch):
    from fastapi import HTTPException
    from app.api.deps import get_current_user

    db = AsyncMock()
    active_user = SimpleNamespace(id=2, username="admin", is_active=True, organization_id=1)
    user_res = MagicMock()
    user_res.scalar_one_or_none.return_value = active_user
    db.execute.return_value = user_res

    # Epoch is now 2
    monkeypatch.setattr("app.api.deps.get_org_session_epoch", AsyncMock(return_value=2))

    # 1. Legacy token without "se" -> 401
    monkeypatch.setattr("app.api.deps.decode_access_token", lambda _: {"sub": "2"})
    with pytest.raises(HTTPException) as exc1:
        await get_current_user("legacy-token", db)
    assert exc1.value.status_code == 401

    # 2. Stale epoch token ("se": 1) -> 401
    monkeypatch.setattr("app.api.deps.decode_access_token", lambda _: {"sub": "2", "se": 1})
    with pytest.raises(HTTPException) as exc2:
        await get_current_user("stale-token", db)
    assert exc2.value.status_code == 401

    # 3. Current epoch token ("se": 2) -> accepted
    monkeypatch.setattr("app.api.deps.decode_access_token", lambda _: {"sub": "2", "se": 2})
    resolved = await get_current_user("fresh-token", db)
    assert resolved is active_user


@pytest.mark.asyncio
async def test_get_current_user_enforces_per_user_session_epoch(monkeypatch):
    from fastapi import HTTPException
    from app.api.deps import get_current_user

    db = AsyncMock()
    active_user = SimpleNamespace(id=5, username="alice", is_active=True, organization_id=1)
    user_res = MagicMock()
    user_res.scalar_one_or_none.return_value = active_user
    db.execute.return_value = user_res

    monkeypatch.setattr("app.api.deps.get_org_session_epoch", AsyncMock(return_value=1))
    monkeypatch.setattr("app.api.deps.get_user_session_epoch", AsyncMock(return_value=3))

    monkeypatch.setattr("app.api.deps.decode_access_token", lambda _: {"sub": "5", "se": 1, "use": 2})
    with pytest.raises(HTTPException) as exc:
        await get_current_user("stale-user-token", db)
    assert exc.value.status_code == 401

    monkeypatch.setattr("app.api.deps.decode_access_token", lambda _: {"sub": "5", "se": 1, "use": 3})
    assert await get_current_user("valid-user-token", db) is active_user


@pytest.mark.asyncio
async def test_notify_admin_of_registration_creates_orbit_mail_focus_prompt(monkeypatch):
    from app.models.orbit_core import EmailMessage
    from app.modules.auth.routes import _notify_admin_of_registration

    added = []
    db = AsyncMock()
    db.add = MagicMock(side_effect=added.append)
    db.flush = AsyncMock()

    admin = SimpleNamespace(id=2, username="admin", email="usav.hongquang@gmail.com")
    admin_res = MagicMock()
    admin_scalars = MagicMock()
    admin_scalars.first.return_value = admin
    admin_res.scalars.return_value = admin_scalars

    sys_acct_res = MagicMock()
    sys_acct_res.scalar_one_or_none.return_value = SimpleNamespace(id=77)
    db.execute.side_effect = [admin_res, sys_acct_res]

    new_user = SimpleNamespace(id=12, full_name="Alice Ops", email="alice@usavsolutions.com", role=UserRole.WAREHOUSE_OP)
    await _notify_admin_of_registration(db, 1, new_user, dept_name="Warehouse")

    mail_msgs = [o for o in added if isinstance(o, EmailMessage)]
    assert len(mail_msgs) == 1
    assert mail_msgs[0].triage_bucket == "FOCUS"
    assert "/admin/users?editUser=12" in mail_msgs[0].body_preview
    assert mail_msgs[0].suggested_task_json["action_url"] == "/admin/users?editUser=12"
