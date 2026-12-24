"""
Orbit Stage 1 core models:
- DashboardLayout (role defaults + personal customizable layouts)
- WorkspaceTabSession (browser-like persisted tabs per user)
- DomainEvent (cross-module event stream for Dashboard & alerts)
- IntegrationConnector (plug-and-play MANUAL / SHEET_IMPORT / API_PULL / WEBHOOK registry)
- AutomationRule (time-of-day scheduled rules with Non-API -> Live API auto-upgrade)
- ImportJob (unified CSV/Sheet/Watch-Folder/API ingestion log)
- TaskItem (core Task Calendar items spawned manually or by rules/agents)
"""
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class DashboardLayout(Base):
    """Stores customizable dashboard widget layouts per role or per user."""

    __tablename__ = "dashboard_layouts"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    organization_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role_id: Mapped[Optional[int]] = mapped_column(
        BigInteger, ForeignKey("roles.id", ondelete="CASCADE"), nullable=True, index=True
    )
    user_id: Mapped[Optional[int]] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False, default="Default")
    widgets_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    __table_args__ = (
        Index("ix_dashboard_layouts_org_role", "organization_id", "role_id"),
        Index("ix_dashboard_layouts_org_user", "organization_id", "user_id"),
    )


class WorkspaceTabSession(Base):
    """Persisted browser-like open tab session for each user."""

    __tablename__ = "workspace_tab_sessions"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    organization_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True, index=True
    )
    tabs_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    active_tab_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class DomainEvent(Base):
    """Lightweight cross-module event feed for Dashboard summaries and alerts."""

    __tablename__ = "domain_events"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    organization_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    module_key: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    event_type: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    entity_type: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    entity_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    severity: Mapped[str] = mapped_column(String(24), nullable=False, default="INFO")
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    summary_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )


class IntegrationConnector(Base):
    """
    Plug-and-play external connector registry.
    Allows switching any integration between MANUAL, SHEET_IMPORT, API_PULL, and WEBHOOK
    so downstream automation rules automatically adapt when APIs are added later.
    """

    __tablename__ = "integration_connectors"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    organization_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    provider_key: Mapped[str] = mapped_column(String(64), nullable=False)
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    category: Mapped[str] = mapped_column(
        String(32), nullable=False, default="CHANNEL"
    )  # CHANNEL | SHIPPING | ERP | EMAIL | SPREADSHEET
    mode: Mapped[str] = mapped_column(
        String(24), nullable=False, default="MANUAL"
    )  # MANUAL | SHEET_IMPORT | API_PULL | WEBHOOK
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    has_credentials: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    capabilities_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    config_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    last_sync_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_status: Mapped[str] = mapped_column(String(32), nullable=False, default="IDLE")
    last_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    automation_rules: Mapped[list["AutomationRule"]] = relationship(
        "AutomationRule", back_populates="connector"
    )

    __table_args__ = (
        UniqueConstraint("organization_id", "provider_key", name="uq_integration_connectors_org_provider"),
    )


class AutomationRule(Base):
    """
    Time-of-day scheduled automation rule assignable by user or AI Agent.
    Executes non-API fallback (watch folder / sheet / task reminder) today,
    and auto-upgrades to live connector sync when the linked connector enters API mode.
    """

    __tablename__ = "automation_rules"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    organization_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    module_key: Mapped[str] = mapped_column(String(64), nullable=False, default="task_calendar")
    connector_id: Mapped[Optional[int]] = mapped_column(
        BigInteger, ForeignKey("integration_connectors.id", ondelete="SET NULL"), nullable=True, index=True
    )
    trigger_type: Mapped[str] = mapped_column(
        String(32), nullable=False, default="SCHEDULE_DAILY"
    )  # SCHEDULE_DAILY | SCHEDULE_WEEKLY | EVENT
    schedule_time: Mapped[Optional[str]] = mapped_column(String(5), nullable=True)  # "HH:MM"
    schedule_days: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, default="America/Los_Angeles")
    non_api_action_type: Mapped[str] = mapped_column(
        String(40), nullable=False, default="CREATE_CALENDAR_TASK"
    )  # IMPORT_SHEET | IMPORT_WATCH_FOLDER | CREATE_CALENDAR_TASK
    api_action_type: Mapped[str] = mapped_column(
        String(40), nullable=False, default="CONNECTOR_SYNC"
    )  # CONNECTOR_SYNC | NONE
    auto_upgrade_on_api: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    action_config_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_by_agent: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    agent_prompt: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)
    next_run_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    last_run_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_run_status: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    last_run_summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    connector: Mapped[Optional["IntegrationConnector"]] = relationship(
        "IntegrationConnector", back_populates="automation_rules"
    )


class ImportJob(Base):
    """Unified ingestion job ledger for CSV uploads, sheets, watch folders, and API pulls."""

    __tablename__ = "import_jobs"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    organization_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    connector_id: Mapped[Optional[int]] = mapped_column(
        BigInteger, ForeignKey("integration_connectors.id", ondelete="SET NULL"), nullable=True
    )
    automation_rule_id: Mapped[Optional[int]] = mapped_column(
        BigInteger, ForeignKey("automation_rules.id", ondelete="SET NULL"), nullable=True
    )
    uploaded_by: Mapped[Optional[int]] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    target_module: Mapped[str] = mapped_column(String(64), nullable=False)
    source_type: Mapped[str] = mapped_column(
        String(32), nullable=False
    )  # CSV_UPLOAD | GOOGLE_SHEET | WATCH_FOLDER | API_PULL
    source_ref: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    column_mapping_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="PENDING"
    )  # PENDING | RUNNING | COMPLETED | FAILED | NEEDS_MANUAL_ACTION
    rows_processed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rows_failed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    result_summary_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class TaskItem(Base):
    """Task Calendar item created manually, by scheduled automation rules, or by AI agents."""

    __tablename__ = "task_items"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    organization_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    department_id: Mapped[Optional[int]] = mapped_column(
        BigInteger, ForeignKey("departments.id", ondelete="SET NULL"), nullable=True
    )
    assignee_id: Mapped[Optional[int]] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    module_key: Mapped[str] = mapped_column(String(64), nullable=False, default="task_calendar")
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="TODO", index=True
    )  # TODO | IN_PROGRESS | DONE | SNOOZED
    priority: Mapped[str] = mapped_column(
        String(16), nullable=False, default="MEDIUM"
    )  # LOW | MEDIUM | HIGH | URGENT
    due_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    source_type: Mapped[str] = mapped_column(
        String(32), nullable=False, default="MANUAL"
    )  # MANUAL | AUTOMATION_RULE | AGENT | EMAIL
    automation_rule_id: Mapped[Optional[int]] = mapped_column(
        BigInteger, ForeignKey("automation_rules.id", ondelete="SET NULL"), nullable=True
    )
    linked_entity_type: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    linked_entity_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    action_url: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


# ============================================================================
# ORBIT MAIL (MACRO-STYLE TRIAGE + OAUTH/IMAP + WORKING-HOURS TASK AGENT)
# ============================================================================

def _default_working_hours() -> dict[str, Any]:
    return {
        "enabled": True,
        "start": "08:00",
        "end": "18:00",
        "days": ["MON", "TUE", "WED", "THU", "FRI"],
        "timezone": "Asia/Ho_Chi_Minh",
        "auto_suggest_tasks": True,
    }


class EmailAccount(Base):
    """Connected mail account (Google OAuth, Zoho Mail OAuth, or IMAP/App Password)."""

    __tablename__ = "email_accounts"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    organization_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[Optional[int]] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    provider: Mapped[str] = mapped_column(
        String(32), nullable=False
    )  # GMAIL_OAUTH | ZOHO_MAIL_OAUTH | IMAP
    email_address: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    display_name: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    external_account_id: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    oauth_access_token: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    oauth_refresh_token: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    token_expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    imap_host: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    imap_port: Mapped[int] = mapped_column(Integer, nullable=False, default=993)
    imap_username: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    imap_password_enc: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    working_hours_json: Mapped[dict[str, Any]] = mapped_column(
        JSON, nullable=False, default=_default_working_hours
    )
    last_synced_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_sync_status: Mapped[str] = mapped_column(String(32), nullable=False, default="IDLE")
    last_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    messages: Mapped[list["EmailMessage"]] = relationship(
        "EmailMessage", back_populates="account", cascade="all, delete-orphan"
    )

    __table_args__ = (
        UniqueConstraint(
            "organization_id", "email_address", "provider",
            name="uq_email_accounts_org_addr_provider",
        ),
    )


class EmailMessage(Base):
    """Synced email message triaged into Macro-style Focus / Signal / Noise buckets."""

    __tablename__ = "email_messages"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    organization_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    account_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("email_accounts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    external_message_id: Mapped[str] = mapped_column(String(255), nullable=False)
    thread_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    sender_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    sender_email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, index=True)
    subject: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    snippet: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    body_preview: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    received_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    is_read: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_starred: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    folder: Mapped[str] = mapped_column(String(32), nullable=False, default="INBOX", index=True)
    labels_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    triage_bucket: Mapped[str] = mapped_column(
        String(16), nullable=False, default="FOCUS", index=True
    )  # FOCUS | SIGNAL | NOISE
    triage_reason: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    triage_confidence: Mapped[int] = mapped_column(Integer, nullable=False, default=80)
    ai_processed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    suggested_task_json: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    account: Mapped["EmailAccount"] = relationship("EmailAccount", back_populates="messages")

    __table_args__ = (
        UniqueConstraint("account_id", "external_message_id", name="uq_email_messages_account_ext_id"),
    )


class EmailFilterRule(Base):
    """Custom user-defined Macro filter rule overriding default Focus/Signal/Noise classification."""

    __tablename__ = "email_filter_rules"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    organization_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(140), nullable=False)
    match_sender: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    match_subject: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    target_bucket: Mapped[str] = mapped_column(String(16), nullable=False)  # FOCUS | SIGNAL | NOISE
    auto_suggest_task: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    priority_override: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
