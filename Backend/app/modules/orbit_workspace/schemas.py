"""Pydantic v2 schemas for Orbit Stage 1 workspace APIs."""
from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


# ============================================================================
# DASHBOARD LAYOUTS & BROWSER-LIKE TABS
# ============================================================================

class DashboardWidgetItem(BaseModel):
    widget_id: str
    visible: bool = True
    col_span: int = Field(default=12, ge=4, le=12)
    order: int = 0
    config: dict[str, Any] = Field(default_factory=dict)


class SavedDashboardLayoutSummary(BaseModel):
    id: Optional[int] = None
    preset_key: Optional[str] = None
    name: str
    kind: Literal["ROLE_AI_DEFAULT", "AI", "CUSTOM", "PRESET"] = "CUSTOM"
    description: Optional[str] = None
    is_active: bool = False
    widgets: list[DashboardWidgetItem] = Field(default_factory=list)


class DashboardLayoutResponse(BaseModel):
    source: Literal["USER", "ROLE", "SYSTEM"]
    name: str
    active_layout_id: Optional[int] = None
    active_preset_key: Optional[str] = None
    active_kind: str = "ROLE_AI_DEFAULT"
    widgets: list[DashboardWidgetItem]
    available_widget_ids: list[str]
    can_save_role_default: bool = False
    saved_layouts: list[SavedDashboardLayoutSummary] = Field(default_factory=list)


class DashboardLayoutSaveRequest(BaseModel):
    name: str = "Default"
    widgets: list[DashboardWidgetItem]
    save_as_role_default: bool = False
    layout_id: Optional[int] = None
    create_new: bool = False
    kind: Literal["AI", "CUSTOM"] = "CUSTOM"


class DashboardLayoutSelectRequest(BaseModel):
    layout_id: Optional[int] = None
    preset_key: Optional[str] = None


class AiDashboardLayoutRequest(BaseModel):
    prompt: str = Field(..., min_length=3, max_length=600)
    save_immediately: bool = True


class AiDashboardLayoutResponse(BaseModel):
    name: str
    description: str
    widgets: list[DashboardWidgetItem]
    parser_used: str = "deterministic"
    saved_layout: Optional[DashboardLayoutResponse] = None


class WorkspaceTabItem(BaseModel):
    id: str
    path: str
    title: str
    icon_key: Optional[str] = None
    pinned: bool = False


class WorkspaceTabSessionPayload(BaseModel):
    tabs: list[WorkspaceTabItem] = Field(default_factory=list)
    active_tab_id: Optional[str] = None


class DomainEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    module_key: str
    event_type: str
    entity_type: Optional[str] = None
    entity_id: Optional[str] = None
    severity: str
    title: str
    summary_json: dict[str, Any] = Field(default_factory=dict)
    occurred_at: datetime


class OrbitCrossModuleSummary(BaseModel):
    due_tasks_today: int = 0
    open_tasks: int = 0
    unmatched_orders: int = 0
    delayed_pos: int = 0
    active_connectors: int = 0
    api_connectors_count: int = 0
    sheet_or_manual_connectors_count: int = 0
    active_automations: int = 0
    recent_events: list[DomainEventOut] = Field(default_factory=list)


# ============================================================================
# CONNECTORS & UNIVERSAL SHEET / CSV BRIDGE
# ============================================================================

ConnectorMode = Literal["MANUAL", "SHEET_IMPORT", "API_PULL", "WEBHOOK"]
ConnectorCategory = Literal["CHANNEL", "SHIPPING", "ERP", "EMAIL", "SPREADSHEET"]


class ConnectorOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    organization_id: int
    provider_key: str
    display_name: str
    category: str
    mode: str
    is_enabled: bool
    has_credentials: bool
    capabilities_json: list[str] = Field(default_factory=list)
    config_json: dict[str, Any] = Field(default_factory=dict)
    last_sync_at: Optional[datetime] = None
    last_status: str
    last_error: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class ConnectorUpdate(BaseModel):
    mode: Optional[ConnectorMode] = None
    is_enabled: Optional[bool] = None
    has_credentials: Optional[bool] = None
    config_json: Optional[dict[str, Any]] = None


class ImportJobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    organization_id: int
    connector_id: Optional[int] = None
    automation_rule_id: Optional[int] = None
    uploaded_by: Optional[int] = None
    target_module: str
    source_type: str
    source_ref: Optional[str] = None
    column_mapping_json: dict[str, Any] = Field(default_factory=dict)
    status: str
    rows_processed: int
    rows_failed: int
    result_summary_json: dict[str, Any] = Field(default_factory=dict)
    error_message: Optional[str] = None
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    created_at: datetime


class CsvImportPreviewRequest(BaseModel):
    headers: list[str]
    target_module: str


# ============================================================================
# SCHEDULED AUTOMATION RULES & AI RULE DRAFTER
# ============================================================================

TriggerType = Literal["SCHEDULE_DAILY", "SCHEDULE_WEEKLY", "EVENT"]
NonApiActionType = Literal["IMPORT_SHEET", "IMPORT_WATCH_FOLDER", "CREATE_CALENDAR_TASK"]
ApiActionType = Literal["CONNECTOR_SYNC", "NONE"]


class AutomationRuleCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=160)
    description: Optional[str] = None
    module_key: str = "task_calendar"
    connector_id: Optional[int] = None
    trigger_type: TriggerType = "SCHEDULE_DAILY"
    schedule_time: Optional[str] = Field(default="08:30", pattern=r"^\d{2}:\d{2}$")
    schedule_days: list[str] = Field(default_factory=lambda: ["MON", "TUE", "WED", "THU", "FRI"])
    timezone: str = "America/Los_Angeles"
    non_api_action_type: NonApiActionType = "CREATE_CALENDAR_TASK"
    api_action_type: ApiActionType = "CONNECTOR_SYNC"
    auto_upgrade_on_api: bool = True
    action_config_json: dict[str, Any] = Field(default_factory=dict)
    created_by_agent: bool = False
    agent_prompt: Optional[str] = None
    is_enabled: bool = True


class AutomationRuleUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=160)
    description: Optional[str] = None
    module_key: Optional[str] = None
    connector_id: Optional[int] = None
    trigger_type: Optional[TriggerType] = None
    schedule_time: Optional[str] = Field(default=None, pattern=r"^\d{2}:\d{2}$")
    schedule_days: Optional[list[str]] = None
    timezone: Optional[str] = None
    non_api_action_type: Optional[NonApiActionType] = None
    api_action_type: Optional[ApiActionType] = None
    auto_upgrade_on_api: Optional[bool] = None
    action_config_json: Optional[dict[str, Any]] = None
    is_enabled: Optional[bool] = None


class AutomationRuleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    organization_id: int
    name: str
    description: Optional[str] = None
    module_key: str
    connector_id: Optional[int] = None
    connector_provider_key: Optional[str] = None
    connector_mode: Optional[str] = None
    effective_mode: str = "NON_API"  # API_AUTO | NON_API
    trigger_type: str
    schedule_time: Optional[str] = None
    schedule_days: list[str] = Field(default_factory=list)
    timezone: str
    non_api_action_type: str
    api_action_type: str
    auto_upgrade_on_api: bool
    action_config_json: dict[str, Any] = Field(default_factory=dict)
    created_by_agent: bool
    agent_prompt: Optional[str] = None
    is_enabled: bool
    next_run_at: Optional[datetime] = None
    last_run_at: Optional[datetime] = None
    last_run_status: Optional[str] = None
    last_run_summary: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class AutomationRunResult(BaseModel):
    rule_id: int
    execution_mode: str  # API_AUTO | NON_API
    status: str
    summary: str
    import_job_id: Optional[int] = None
    task_item_id: Optional[int] = None
    next_run_at: Optional[datetime] = None


class AgentDraftRuleRequest(BaseModel):
    prompt: str = Field(..., min_length=3, max_length=1000)
    timezone: str = "America/Los_Angeles"


class AgentDraftRuleResponse(BaseModel):
    draft: AutomationRuleCreate
    matched_provider_key: Optional[str] = None
    matched_connector_mode: Optional[str] = None
    non_api_explanation: str
    api_upgrade_explanation: str
    parser_used: str = "deterministic"


# ============================================================================
# TASK CALENDAR
# ============================================================================

TaskStatus = Literal["TODO", "IN_PROGRESS", "DONE", "SNOOZED"]
TaskPriority = Literal["LOW", "MEDIUM", "HIGH", "URGENT"]


class TaskItemCreate(BaseModel):
    title: str = Field(..., min_length=2, max_length=255)
    description: Optional[str] = None
    module_key: str = "task_calendar"
    department_id: Optional[int] = None
    assignee_id: Optional[int] = None
    priority: TaskPriority = "MEDIUM"
    due_at: Optional[datetime] = None
    linked_entity_type: Optional[str] = None
    linked_entity_id: Optional[str] = None
    action_url: Optional[str] = None


class TaskItemUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=2, max_length=255)
    description: Optional[str] = None
    status: Optional[TaskStatus] = None
    priority: Optional[TaskPriority] = None
    due_at: Optional[datetime] = None
    assignee_id: Optional[int] = None
    action_url: Optional[str] = None


class TaskItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    organization_id: int
    department_id: Optional[int] = None
    assignee_id: Optional[int] = None
    title: str
    description: Optional[str] = None
    module_key: str
    status: str
    priority: str
    due_at: Optional[datetime] = None
    source_type: str
    automation_rule_id: Optional[int] = None
    linked_entity_type: Optional[str] = None
    linked_entity_id: Optional[str] = None
    action_url: Optional[str] = None
    created_at: datetime
    updated_at: datetime
