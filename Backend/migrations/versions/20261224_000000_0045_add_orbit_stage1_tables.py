"""add orbit stage 1 foundation tables

Revision ID: 0045
Revises: 0044
Create Date: 2026-12-24 00:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0045"
down_revision: Union[str, None] = "0044"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "dashboard_layouts",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("organization_id", sa.BigInteger(), nullable=False),
        sa.Column("role_id", sa.BigInteger(), nullable=True),
        sa.Column("user_id", sa.BigInteger(), nullable=True),
        sa.Column("name", sa.String(length=120), nullable=False, server_default="Default"),
        sa.Column("widgets_json", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["role_id"], ["roles.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_dashboard_layouts_organization_id", "dashboard_layouts", ["organization_id"], unique=False)
    op.create_index("ix_dashboard_layouts_role_id", "dashboard_layouts", ["role_id"], unique=False)
    op.create_index("ix_dashboard_layouts_user_id", "dashboard_layouts", ["user_id"], unique=False)
    op.create_index("ix_dashboard_layouts_org_role", "dashboard_layouts", ["organization_id", "role_id"], unique=False)
    op.create_index("ix_dashboard_layouts_org_user", "dashboard_layouts", ["organization_id", "user_id"], unique=False)

    op.create_table(
        "workspace_tab_sessions",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("organization_id", sa.BigInteger(), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("tabs_json", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("active_tab_id", sa.String(length=100), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", name="uq_workspace_tab_sessions_user_id"),
    )
    op.create_index("ix_workspace_tab_sessions_organization_id", "workspace_tab_sessions", ["organization_id"], unique=False)
    op.create_index("ix_workspace_tab_sessions_user_id", "workspace_tab_sessions", ["user_id"], unique=True)

    op.create_table(
        "domain_events",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("organization_id", sa.BigInteger(), nullable=False),
        sa.Column("module_key", sa.String(length=64), nullable=False),
        sa.Column("event_type", sa.String(length=80), nullable=False),
        sa.Column("entity_type", sa.String(length=64), nullable=True),
        sa.Column("entity_id", sa.String(length=64), nullable=True),
        sa.Column("severity", sa.String(length=24), nullable=False, server_default="INFO"),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("summary_json", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("occurred_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_domain_events_organization_id", "domain_events", ["organization_id"], unique=False)
    op.create_index("ix_domain_events_module_key", "domain_events", ["module_key"], unique=False)
    op.create_index("ix_domain_events_event_type", "domain_events", ["event_type"], unique=False)
    op.create_index("ix_domain_events_occurred_at", "domain_events", ["occurred_at"], unique=False)

    op.create_table(
        "integration_connectors",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("organization_id", sa.BigInteger(), nullable=False),
        sa.Column("provider_key", sa.String(length=64), nullable=False),
        sa.Column("display_name", sa.String(length=120), nullable=False),
        sa.Column("category", sa.String(length=32), nullable=False, server_default="CHANNEL"),
        sa.Column("mode", sa.String(length=24), nullable=False, server_default="MANUAL"),
        sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("has_credentials", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("capabilities_json", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("config_json", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("last_sync_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_status", sa.String(length=32), nullable=False, server_default="IDLE"),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "provider_key", name="uq_integration_connectors_org_provider"),
    )
    op.create_index("ix_integration_connectors_organization_id", "integration_connectors", ["organization_id"], unique=False)

    op.create_table(
        "automation_rules",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("organization_id", sa.BigInteger(), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("module_key", sa.String(length=64), nullable=False, server_default="task_calendar"),
        sa.Column("connector_id", sa.BigInteger(), nullable=True),
        sa.Column("trigger_type", sa.String(length=32), nullable=False, server_default="SCHEDULE_DAILY"),
        sa.Column("schedule_time", sa.String(length=5), nullable=True),
        sa.Column("schedule_days", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("timezone", sa.String(length=64), nullable=False, server_default="America/Los_Angeles"),
        sa.Column("non_api_action_type", sa.String(length=40), nullable=False, server_default="CREATE_CALENDAR_TASK"),
        sa.Column("api_action_type", sa.String(length=40), nullable=False, server_default="CONNECTOR_SYNC"),
        sa.Column("auto_upgrade_on_api", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("action_config_json", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("created_by_agent", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("agent_prompt", sa.Text(), nullable=True),
        sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("next_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_run_status", sa.String(length=32), nullable=True),
        sa.Column("last_run_summary", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["connector_id"], ["integration_connectors.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_automation_rules_organization_id", "automation_rules", ["organization_id"], unique=False)
    op.create_index("ix_automation_rules_connector_id", "automation_rules", ["connector_id"], unique=False)
    op.create_index("ix_automation_rules_is_enabled", "automation_rules", ["is_enabled"], unique=False)
    op.create_index("ix_automation_rules_next_run_at", "automation_rules", ["next_run_at"], unique=False)

    op.create_table(
        "import_jobs",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("organization_id", sa.BigInteger(), nullable=False),
        sa.Column("connector_id", sa.BigInteger(), nullable=True),
        sa.Column("automation_rule_id", sa.BigInteger(), nullable=True),
        sa.Column("uploaded_by", sa.BigInteger(), nullable=True),
        sa.Column("target_module", sa.String(length=64), nullable=False),
        sa.Column("source_type", sa.String(length=32), nullable=False),
        sa.Column("source_ref", sa.String(length=512), nullable=True),
        sa.Column("column_mapping_json", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="PENDING"),
        sa.Column("rows_processed", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("rows_failed", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("result_summary_json", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["connector_id"], ["integration_connectors.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["automation_rule_id"], ["automation_rules.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["uploaded_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_import_jobs_organization_id", "import_jobs", ["organization_id"], unique=False)

    op.create_table(
        "task_items",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("organization_id", sa.BigInteger(), nullable=False),
        sa.Column("department_id", sa.BigInteger(), nullable=True),
        sa.Column("assignee_id", sa.BigInteger(), nullable=True),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("module_key", sa.String(length=64), nullable=False, server_default="task_calendar"),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="TODO"),
        sa.Column("priority", sa.String(length=16), nullable=False, server_default="MEDIUM"),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("source_type", sa.String(length=32), nullable=False, server_default="MANUAL"),
        sa.Column("automation_rule_id", sa.BigInteger(), nullable=True),
        sa.Column("linked_entity_type", sa.String(length=64), nullable=True),
        sa.Column("linked_entity_id", sa.String(length=64), nullable=True),
        sa.Column("action_url", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["department_id"], ["departments.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["assignee_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["automation_rule_id"], ["automation_rules.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_task_items_organization_id", "task_items", ["organization_id"], unique=False)
    op.create_index("ix_task_items_assignee_id", "task_items", ["assignee_id"], unique=False)
    op.create_index("ix_task_items_status", "task_items", ["status"], unique=False)
    op.create_index("ix_task_items_due_at", "task_items", ["due_at"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_task_items_due_at", table_name="task_items")
    op.drop_index("ix_task_items_status", table_name="task_items")
    op.drop_index("ix_task_items_assignee_id", table_name="task_items")
    op.drop_index("ix_task_items_organization_id", table_name="task_items")
    op.drop_table("task_items")

    op.drop_index("ix_import_jobs_organization_id", table_name="import_jobs")
    op.drop_table("import_jobs")

    op.drop_index("ix_automation_rules_next_run_at", table_name="automation_rules")
    op.drop_index("ix_automation_rules_is_enabled", table_name="automation_rules")
    op.drop_index("ix_automation_rules_connector_id", table_name="automation_rules")
    op.drop_index("ix_automation_rules_organization_id", table_name="automation_rules")
    op.drop_table("automation_rules")

    op.drop_index("ix_integration_connectors_organization_id", table_name="integration_connectors")
    op.drop_table("integration_connectors")

    op.drop_index("ix_domain_events_occurred_at", table_name="domain_events")
    op.drop_index("ix_domain_events_event_type", table_name="domain_events")
    op.drop_index("ix_domain_events_module_key", table_name="domain_events")
    op.drop_index("ix_domain_events_organization_id", table_name="domain_events")
    op.drop_table("domain_events")

    op.drop_index("ix_workspace_tab_sessions_user_id", table_name="workspace_tab_sessions")
    op.drop_index("ix_workspace_tab_sessions_organization_id", table_name="workspace_tab_sessions")
    op.drop_table("workspace_tab_sessions")

    op.drop_index("ix_dashboard_layouts_org_user", table_name="dashboard_layouts")
    op.drop_index("ix_dashboard_layouts_org_role", table_name="dashboard_layouts")
    op.drop_index("ix_dashboard_layouts_user_id", table_name="dashboard_layouts")
    op.drop_index("ix_dashboard_layouts_role_id", table_name="dashboard_layouts")
    op.drop_index("ix_dashboard_layouts_organization_id", table_name="dashboard_layouts")
    op.drop_table("dashboard_layouts")

