import apiClient from './axiosClient'

// ============================================================================
// DASHBOARD LAYOUTS, BROWSER TABS & CROSS-MODULE SUMMARY
// ============================================================================

export interface DashboardWidgetItem {
  widget_id: string
  visible: boolean
  col_span: number
  order: number
  config: Record<string, unknown>
}

export interface SavedDashboardLayoutSummary {
  id?: number | null
  preset_key?: string | null
  name: string
  kind: 'ROLE_AI_DEFAULT' | 'AI' | 'CUSTOM' | 'PRESET'
  description?: string | null
  is_active: boolean
  widgets: DashboardWidgetItem[]
}

export interface DashboardLayoutResponse {
  source: 'USER' | 'ROLE' | 'SYSTEM'
  name: string
  active_layout_id?: number | null
  active_preset_key?: string | null
  active_kind: string
  widgets: DashboardWidgetItem[]
  available_widget_ids: string[]
  can_save_role_default: boolean
  saved_layouts: SavedDashboardLayoutSummary[]
}

export interface WorkspaceTabItem {
  id: string
  path: string
  title: string
  icon_key?: string | null
  pinned?: boolean
}

export interface WorkspaceTabSessionPayload {
  tabs: WorkspaceTabItem[]
  active_tab_id?: string | null
}

export interface DomainEventItem {
  id: number
  module_key: string
  event_type: string
  entity_type?: string | null
  entity_id?: string | null
  severity: string
  title: string
  summary_json: Record<string, unknown>
  occurred_at: string
}

export interface OrbitCrossModuleSummary {
  due_tasks_today: number
  open_tasks: number
  unmatched_orders: number
  delayed_pos: number
  active_connectors: number
  api_connectors_count: number
  sheet_or_manual_connectors_count: number
  active_automations: number
  recent_events: DomainEventItem[]
}

export async function fetchDashboardLayout(): Promise<DashboardLayoutResponse> {
  const { data } = await apiClient.get<DashboardLayoutResponse>('/dashboard/layout')
  return data
}

export async function saveDashboardLayout(payload: {
  name?: string
  widgets: DashboardWidgetItem[]
  save_as_role_default?: boolean
  layout_id?: number | null
  create_new?: boolean
  kind?: 'AI' | 'CUSTOM'
}): Promise<DashboardLayoutResponse> {
  const { data } = await apiClient.put<DashboardLayoutResponse>('/dashboard/layout', payload)
  return data
}

export async function selectDashboardLayout(payload: {
  layout_id?: number | null
  preset_key?: string | null
}): Promise<DashboardLayoutResponse> {
  const { data } = await apiClient.post<DashboardLayoutResponse>('/dashboard/layout/select', payload)
  return data
}

export async function deleteDashboardLayout(layoutId: number): Promise<void> {
  await apiClient.delete(`/dashboard/layout/${layoutId}`)
}

export async function generateAiDashboardLayout(payload: {
  prompt: string
  save_immediately?: boolean
}): Promise<{
  name: string
  description: string
  widgets: DashboardWidgetItem[]
  parser_used: string
  saved_layout?: DashboardLayoutResponse | null
}> {
  const { data } = await apiClient.post('/dashboard/layout/ai-generate', payload)
  return data
}

export async function resetDashboardLayout(): Promise<DashboardLayoutResponse> {
  const { data } = await apiClient.post<DashboardLayoutResponse>('/dashboard/layout/reset')
  return data
}

export async function fetchOrbitSummary(): Promise<OrbitCrossModuleSummary> {
  const { data } = await apiClient.get<OrbitCrossModuleSummary>('/dashboard/orbit-summary')
  return data
}

export async function fetchWorkspaceTabs(): Promise<WorkspaceTabSessionPayload> {
  const { data } = await apiClient.get<WorkspaceTabSessionPayload>('/dashboard/tabs')
  return data
}

export async function saveWorkspaceTabs(payload: WorkspaceTabSessionPayload): Promise<WorkspaceTabSessionPayload> {
  const { data } = await apiClient.put<WorkspaceTabSessionPayload>('/dashboard/tabs', payload)
  return data
}

// ============================================================================
// CONNECTORS & SHEET / CSV BRIDGE
// ============================================================================

export type ConnectorMode = 'MANUAL' | 'SHEET_IMPORT' | 'API_PULL' | 'WEBHOOK'

export interface IntegrationConnectorItem {
  id: number
  organization_id: number
  provider_key: string
  display_name: string
  category: string
  mode: ConnectorMode
  is_enabled: boolean
  has_credentials: boolean
  capabilities_json: string[]
  config_json: Record<string, unknown>
  last_sync_at?: string | null
  last_status: string
  last_error?: string | null
  created_at: string
  updated_at: string
}

export interface ImportJobItem {
  id: number
  organization_id: number
  connector_id?: number | null
  automation_rule_id?: number | null
  uploaded_by?: number | null
  target_module: string
  source_type: string
  source_ref?: string | null
  column_mapping_json: Record<string, unknown>
  status: string
  rows_processed: number
  rows_failed: number
  result_summary_json: Record<string, unknown>
  error_message?: string | null
  started_at?: string | null
  finished_at?: string | null
  created_at: string
}

export async function listConnectors(): Promise<IntegrationConnectorItem[]> {
  const { data } = await apiClient.get<IntegrationConnectorItem[]>('/admin/connectors')
  return data
}

export async function updateConnector(
  connectorId: number,
  payload: {
    mode?: ConnectorMode
    is_enabled?: boolean
    has_credentials?: boolean
    config_json?: Record<string, unknown>
  }
): Promise<IntegrationConnectorItem> {
  const { data } = await apiClient.patch<IntegrationConnectorItem>(`/admin/connectors/${connectorId}`, payload)
  return data
}

export async function listImportJobs(limit = 25): Promise<ImportJobItem[]> {
  const { data } = await apiClient.get<ImportJobItem[]>('/admin/connectors/import-jobs', { params: { limit } })
  return data
}

export async function uploadCsvImportJob(payload: {
  file: File
  target_module: string
  connector_id?: number | null
  column_mapping_json?: Record<string, string>
}): Promise<ImportJobItem> {
  const form = new FormData()
  form.append('file', payload.file)
  form.append('target_module', payload.target_module)
  if (payload.connector_id != null) {
    form.append('connector_id', String(payload.connector_id))
  }
  if (payload.column_mapping_json) {
    form.append('column_mapping_json', JSON.stringify(payload.column_mapping_json))
  }
  const { data } = await apiClient.post<ImportJobItem>('/admin/connectors/import-jobs/upload', form, {
    headers: { 'Content-Type': 'multipart/form-data' },
  })
  return data
}

// ============================================================================
// SCHEDULED AUTOMATION RULES & AI RULE DRAFTER
// ============================================================================

export type NonApiActionType = 'IMPORT_SHEET' | 'IMPORT_WATCH_FOLDER' | 'CREATE_CALENDAR_TASK'
export type TriggerType = 'SCHEDULE_DAILY' | 'SCHEDULE_WEEKLY' | 'EVENT'

export interface AutomationRuleCreatePayload {
  name: string
  description?: string | null
  module_key: string
  connector_id?: number | null
  trigger_type: TriggerType
  schedule_time?: string | null
  schedule_days: string[]
  timezone: string
  non_api_action_type: NonApiActionType
  api_action_type: 'CONNECTOR_SYNC' | 'NONE'
  auto_upgrade_on_api: boolean
  action_config_json: Record<string, unknown>
  created_by_agent?: boolean
  agent_prompt?: string | null
  is_enabled?: boolean
}

export interface AutomationRuleItem extends AutomationRuleCreatePayload {
  id: number
  organization_id: number
  connector_provider_key?: string | null
  connector_mode?: string | null
  effective_mode: 'API_AUTO' | 'NON_API'
  is_enabled: boolean
  next_run_at?: string | null
  last_run_at?: string | null
  last_run_status?: string | null
  last_run_summary?: string | null
  created_at: string
  updated_at: string
}

export interface AutomationRunResult {
  rule_id: number
  execution_mode: 'API_AUTO' | 'NON_API'
  status: string
  summary: string
  import_job_id?: number | null
  task_item_id?: number | null
  next_run_at?: string | null
}

export interface AgentDraftRuleResponse {
  draft: AutomationRuleCreatePayload
  matched_provider_key?: string | null
  matched_connector_mode?: string | null
  non_api_explanation: string
  api_upgrade_explanation: string
  parser_used: string
}

export async function listAutomationRules(): Promise<AutomationRuleItem[]> {
  const { data } = await apiClient.get<AutomationRuleItem[]>('/automations/rules')
  return data
}

export async function createAutomationRule(payload: AutomationRuleCreatePayload): Promise<AutomationRuleItem> {
  const { data } = await apiClient.post<AutomationRuleItem>('/automations/rules', payload)
  return data
}

export async function updateAutomationRule(
  ruleId: number,
  payload: Partial<AutomationRuleCreatePayload>
): Promise<AutomationRuleItem> {
  const { data } = await apiClient.patch<AutomationRuleItem>(`/automations/rules/${ruleId}`, payload)
  return data
}

export async function deleteAutomationRule(ruleId: number): Promise<void> {
  await apiClient.delete(`/automations/rules/${ruleId}`)
}

export async function runAutomationRuleNow(ruleId: number): Promise<AutomationRunResult> {
  const { data } = await apiClient.post<AutomationRunResult>(`/automations/rules/${ruleId}/run`)
  return data
}

export async function draftAutomationRuleWithAgent(payload: {
  prompt: string
  timezone?: string
}): Promise<AgentDraftRuleResponse> {
  const { data } = await apiClient.post<AgentDraftRuleResponse>('/automations/agent/draft-rule', payload)
  return data
}

// ============================================================================
// TASK CALENDAR
// ============================================================================

export type TaskStatus = 'TODO' | 'IN_PROGRESS' | 'DONE' | 'SNOOZED'
export type TaskPriority = 'LOW' | 'MEDIUM' | 'HIGH' | 'URGENT'

export interface TaskItem {
  id: number
  organization_id: number
  department_id?: number | null
  assignee_id?: number | null
  title: string
  description?: string | null
  module_key: string
  status: TaskStatus
  priority: TaskPriority
  due_at?: string | null
  source_type: string
  automation_rule_id?: number | null
  linked_entity_type?: string | null
  linked_entity_id?: string | null
  action_url?: string | null
  created_at: string
  updated_at: string
}

export async function listTasks(status?: string): Promise<TaskItem[]> {
  const { data } = await apiClient.get<TaskItem[]>('/tasks', { params: status ? { status } : undefined })
  return data
}

export async function createTask(payload: {
  title: string
  description?: string
  module_key?: string
  priority?: TaskPriority
  due_at?: string | null
  action_url?: string | null
}): Promise<TaskItem> {
  const { data } = await apiClient.post<TaskItem>('/tasks', payload)
  return data
}

export async function updateTask(
  taskId: number,
  payload: {
    title?: string
    description?: string
    status?: TaskStatus
    priority?: TaskPriority
    due_at?: string | null
    action_url?: string | null
  }
): Promise<TaskItem> {
  const { data } = await apiClient.patch<TaskItem>(`/tasks/${taskId}`, payload)
  return data
}

export async function deleteTask(taskId: number): Promise<void> {
  await apiClient.delete(`/tasks/${taskId}`)
}

// ============================================================================
// ORBIT MAIL (MACRO-STYLE TRIAGE + OAUTH/IMAP + WORKING-HOURS TASK AGENT)
// ============================================================================

export type TriageBucket = 'FOCUS' | 'SIGNAL' | 'NOISE'

export interface MailProviderStatus {
  google_oauth_configured: boolean
  zoho_oauth_configured: boolean
  imap_available: boolean
  google_redirect_uri?: string | null
  zoho_redirect_uri?: string | null
}

export interface EmailWorkingHours {
  enabled: boolean
  start: string
  end: string
  days: string[]
  timezone: string
  auto_suggest_tasks: boolean
}

export interface EmailAccountItem {
  id: number
  organization_id: number
  provider: 'GMAIL_OAUTH' | 'ZOHO_MAIL_OAUTH' | 'IMAP' | string
  email_address: string
  display_name?: string | null
  imap_host?: string | null
  imap_port: number
  is_active: boolean
  working_hours_json: EmailWorkingHours
  last_synced_at?: string | null
  last_sync_status: string
  last_error?: string | null
}

export interface SuggestedTaskPayload {
  title: string
  description: string
  priority: TaskPriority
  module_key: string
  due_at?: string | null
  action_url?: string | null
  status: 'PENDING' | 'APPROVED' | 'DISMISSED'
  created_task_id?: number | null
  generated_by?: string
}

export interface EmailMessageItem {
  id: number
  account_id: number
  sender_name?: string | null
  sender_email?: string | null
  subject: string
  snippet?: string | null
  body_preview?: string | null
  received_at?: string | null
  is_read: boolean
  is_starred: boolean
  folder: string
  triage_bucket: TriageBucket
  triage_reason?: string | null
  triage_confidence: number
  suggested_task_json?: SuggestedTaskPayload | null
}

export interface EmailMessageListResponse {
  items: EmailMessageItem[]
  counts: {
    ALL: number
    FOCUS: number
    SIGNAL: number
    NOISE: number
    SUGGESTED: number
  }
}

export interface EmailFilterRuleItem {
  id: number
  name: string
  match_sender?: string | null
  match_subject?: string | null
  target_bucket: TriageBucket
  auto_suggest_task: boolean
  priority_override?: TaskPriority | null
  is_enabled: boolean
}

export async function fetchMailProviderStatus(): Promise<MailProviderStatus> {
  const { data } = await apiClient.get<MailProviderStatus>('/mail/providers/status')
  return data
}

export async function startGoogleMailOAuth(): Promise<{ auth_url: string }> {
  const { data } = await apiClient.get<{ auth_url: string }>('/mail/oauth/google/start')
  return data
}

export async function startZohoMailOAuth(): Promise<{ auth_url: string }> {
  const { data } = await apiClient.get<{ auth_url: string }>('/mail/oauth/zoho/start')
  return data
}

export async function listMailAccounts(): Promise<EmailAccountItem[]> {
  const { data } = await apiClient.get<EmailAccountItem[]>('/mail/accounts')
  return data
}

export async function connectImapAccount(payload: {
  email_address: string
  display_name?: string
  imap_host: string
  imap_port: number
  imap_username?: string
  password: string
}): Promise<EmailAccountItem> {
  const { data } = await apiClient.post<EmailAccountItem>('/mail/accounts/imap', payload)
  return data
}

export async function updateMailAccount(
  accountId: number,
  payload: { is_active?: boolean; display_name?: string; working_hours_json?: EmailWorkingHours }
): Promise<EmailAccountItem> {
  const { data } = await apiClient.patch<EmailAccountItem>(`/mail/accounts/${accountId}`, payload)
  return data
}

export async function deleteMailAccount(accountId: number): Promise<void> {
  await apiClient.delete(`/mail/accounts/${accountId}`)
}

export async function syncMailAccount(accountId: number): Promise<{ status: string; new_messages: number }> {
  const { data } = await apiClient.post(`/mail/accounts/${accountId}/sync`)
  return data
}

export async function seedSampleUsavInbox(): Promise<{ inserted: number; suggested: number }> {
  const { data } = await apiClient.post('/mail/demo-seed')
  return data
}

export async function listMailMessages(params: {
  bucket?: string
  account_id?: number
  only_starred?: boolean
  only_suggested?: boolean
  search?: string
}): Promise<EmailMessageListResponse> {
  const { data } = await apiClient.get<EmailMessageListResponse>('/mail/messages', { params })
  return data
}

export async function patchMailMessage(
  messageId: number,
  payload: {
    is_read?: boolean
    is_starred?: boolean
    triage_bucket?: TriageBucket
    create_sender_rule?: boolean
  }
): Promise<EmailMessageItem> {
  const { data } = await apiClient.patch<EmailMessageItem>(`/mail/messages/${messageId}`, payload)
  return data
}

export async function scanMailForTaskSuggestions(respectWorkingHours = false): Promise<{
  scanned: number
  suggested: number
  skipped_accounts: number
}> {
  const { data } = await apiClient.post('/mail/agent/scan', null, {
    params: { respect_working_hours: respectWorkingHours },
  })
  return data
}

export async function approveSuggestedTask(
  messageId: number,
  payload: { title?: string; description?: string; priority?: TaskPriority; module_key?: string }
): Promise<TaskItem> {
  const { data } = await apiClient.post<TaskItem>(`/mail/messages/${messageId}/approve-task`, payload)
  return data
}

export async function dismissSuggestedTask(messageId: number): Promise<EmailMessageItem> {
  const { data } = await apiClient.post<EmailMessageItem>(`/mail/messages/${messageId}/dismiss-task`)
  return data
}

export async function listMailRules(): Promise<EmailFilterRuleItem[]> {
  const { data } = await apiClient.get<EmailFilterRuleItem[]>('/mail/rules')
  return data
}

export async function createMailRule(payload: {
  name: string
  match_sender?: string
  match_subject?: string
  target_bucket: TriageBucket
  auto_suggest_task?: boolean
  priority_override?: TaskPriority
}): Promise<EmailFilterRuleItem> {
  const { data } = await apiClient.post<EmailFilterRuleItem>('/mail/rules', payload)
  return data
}

export async function deleteMailRule(ruleId: number): Promise<void> {
  await apiClient.delete(`/mail/rules/${ruleId}`)
}
