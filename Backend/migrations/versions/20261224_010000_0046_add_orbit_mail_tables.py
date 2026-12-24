"""add orbit mail tables (email_accounts, email_messages, email_filter_rules)

Revision ID: 0046
Revises: 0045
Create Date: 2026-12-24 01:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0046"
down_revision: Union[str, None] = "0045"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "email_accounts",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("organization_id", sa.BigInteger(), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=True),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("email_address", sa.String(length=255), nullable=False),
        sa.Column("display_name", sa.String(length=160), nullable=True),
        sa.Column("external_account_id", sa.String(length=160), nullable=True),
        sa.Column("oauth_access_token", sa.Text(), nullable=True),
        sa.Column("oauth_refresh_token", sa.Text(), nullable=True),
        sa.Column("token_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("imap_host", sa.String(length=255), nullable=True),
        sa.Column("imap_port", sa.Integer(), nullable=False, server_default="993"),
        sa.Column("imap_username", sa.String(length=255), nullable=True),
        sa.Column("imap_password_enc", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("working_hours_json", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_sync_status", sa.String(length=32), nullable=False, server_default="IDLE"),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "organization_id", "email_address", "provider",
            name="uq_email_accounts_org_addr_provider",
        ),
    )
    op.create_index("ix_email_accounts_organization_id", "email_accounts", ["organization_id"], unique=False)
    op.create_index("ix_email_accounts_email_address", "email_accounts", ["email_address"], unique=False)

    op.create_table(
        "email_messages",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("organization_id", sa.BigInteger(), nullable=False),
        sa.Column("account_id", sa.BigInteger(), nullable=False),
        sa.Column("external_message_id", sa.String(length=255), nullable=False),
        sa.Column("thread_id", sa.String(length=255), nullable=True),
        sa.Column("sender_name", sa.String(length=255), nullable=True),
        sa.Column("sender_email", sa.String(length=255), nullable=True),
        sa.Column("subject", sa.String(length=500), nullable=False, server_default=""),
        sa.Column("snippet", sa.Text(), nullable=True),
        sa.Column("body_preview", sa.Text(), nullable=True),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_read", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("is_starred", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("folder", sa.String(length=32), nullable=False, server_default="INBOX"),
        sa.Column("labels_json", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("triage_bucket", sa.String(length=16), nullable=False, server_default="FOCUS"),
        sa.Column("triage_reason", sa.String(length=255), nullable=True),
        sa.Column("triage_confidence", sa.Integer(), nullable=False, server_default="80"),
        sa.Column("ai_processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("suggested_task_json", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["account_id"], ["email_accounts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("account_id", "external_message_id", name="uq_email_messages_account_ext_id"),
    )
    op.create_index("ix_email_messages_organization_id", "email_messages", ["organization_id"], unique=False)
    op.create_index("ix_email_messages_account_id", "email_messages", ["account_id"], unique=False)
    op.create_index("ix_email_messages_sender_email", "email_messages", ["sender_email"], unique=False)
    op.create_index("ix_email_messages_received_at", "email_messages", ["received_at"], unique=False)
    op.create_index("ix_email_messages_folder", "email_messages", ["folder"], unique=False)
    op.create_index("ix_email_messages_triage_bucket", "email_messages", ["triage_bucket"], unique=False)

    op.create_table(
        "email_filter_rules",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("organization_id", sa.BigInteger(), nullable=False),
        sa.Column("name", sa.String(length=140), nullable=False),
        sa.Column("match_sender", sa.String(length=255), nullable=True),
        sa.Column("match_subject", sa.String(length=255), nullable=True),
        sa.Column("target_bucket", sa.String(length=16), nullable=False),
        sa.Column("auto_suggest_task", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("priority_override", sa.String(length=16), nullable=True),
        sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_email_filter_rules_organization_id", "email_filter_rules", ["organization_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_email_filter_rules_organization_id", table_name="email_filter_rules")
    op.drop_table("email_filter_rules")

    op.drop_index("ix_email_messages_triage_bucket", table_name="email_messages")
    op.drop_index("ix_email_messages_folder", table_name="email_messages")
    op.drop_index("ix_email_messages_received_at", table_name="email_messages")
    op.drop_index("ix_email_messages_sender_email", table_name="email_messages")
    op.drop_index("ix_email_messages_account_id", table_name="email_messages")
    op.drop_index("ix_email_messages_organization_id", table_name="email_messages")
    op.drop_table("email_messages")

    op.drop_index("ix_email_accounts_email_address", table_name="email_accounts")
    op.drop_index("ix_email_accounts_organization_id", table_name="email_accounts")
    op.drop_table("email_accounts")

