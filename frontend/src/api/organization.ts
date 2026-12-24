import apiClient from './axiosClient'

export interface OrganizationSummary {
  id: number
  name: string
  slug: string
  industry?: string | null
  settings_json: Record<string, unknown>
  onboarding_completed: boolean
}

export interface Department {
  id: number
  organization_id: number
  name: string
  slug: string
  description?: string | null
  manager_user_id?: number | null
  is_active: boolean
  created_at: string
  updated_at: string
}

export interface PermissionItem {
  id: number
  key: string
  module_key: string
  description?: string | null
}

export interface DynamicRole {
  id: number
  organization_id: number
  department_id?: number | null
  name: string
  slug: string
  description?: string | null
  legacy_role_key?: string | null
  is_system: boolean
  can_manage_department_users: boolean
  permissions: string[]
}

export interface ModuleConfigItem {
  module_key: string
  name: string
  section: string
  description: string
  is_enabled: boolean
  config_json: Record<string, unknown>
  permissions: string[]
}

export interface WorkspaceContext {
  organization: OrganizationSummary
  department?: Department | null
  custom_role?: DynamicRole | null
  legacy_role: string
  permissions: string[]
  enabled_modules: string[]
  can_manage_department_users: boolean
}

export async function fetchMyWorkspace(): Promise<WorkspaceContext> {
  const { data } = await apiClient.get<WorkspaceContext>('/org/me/workspace')
  return data
}

export async function listDepartments(): Promise<Department[]> {
  const { data } = await apiClient.get<Department[]>('/org/departments')
  return data
}

export async function createDepartment(payload: {
  name: string
  description?: string
  manager_user_id?: number | null
}): Promise<Department> {
  const { data } = await apiClient.post<Department>('/org/departments', payload)
  return data
}

export async function updateDepartment(
  id: number,
  payload: { name?: string; description?: string; manager_user_id?: number | null; is_active?: boolean }
): Promise<Department> {
  const { data } = await apiClient.patch<Department>(`/org/departments/${id}`, payload)
  return data
}

export async function deleteDepartment(id: number): Promise<void> {
  await apiClient.delete(`/org/departments/${id}`)
}

export async function createDepartmentUser(
  departmentId: number,
  payload: {
    username: string
    password: string
    email?: string
    full_name?: string
    custom_role_id?: number | null
    legacy_role?: string
  }
) {
  const { data } = await apiClient.post(`/org/departments/${departmentId}/users`, payload)
  return data
}

export async function listPermissions(): Promise<PermissionItem[]> {
  const { data } = await apiClient.get<PermissionItem[]>('/org/permissions')
  return data
}

export async function listRoles(): Promise<DynamicRole[]> {
  const { data } = await apiClient.get<DynamicRole[]>('/org/roles')
  return data
}

export async function createRole(payload: {
  name: string
  description?: string
  department_id?: number | null
  can_manage_department_users?: boolean
  permission_keys: string[]
}): Promise<DynamicRole> {
  const { data } = await apiClient.post<DynamicRole>('/org/roles', payload)
  return data
}

export async function updateRole(
  roleId: number,
  payload: {
    name?: string
    description?: string
    department_id?: number | null
    can_manage_department_users?: boolean
    permission_keys?: string[]
  }
): Promise<DynamicRole> {
  const { data } = await apiClient.patch<DynamicRole>(`/org/roles/${roleId}`, payload)
  return data
}

export async function deleteRole(roleId: number): Promise<void> {
  await apiClient.delete(`/org/roles/${roleId}`)
}

export async function listModules(): Promise<ModuleConfigItem[]> {
  const { data } = await apiClient.get<ModuleConfigItem[]>('/org/modules')
  return data
}

export async function updateModuleConfig(
  moduleKey: string,
  payload: { is_enabled?: boolean; config_json?: Record<string, unknown> }
): Promise<ModuleConfigItem> {
  const { data } = await apiClient.patch<ModuleConfigItem>(`/org/modules/${moduleKey}`, payload)
  return data
}
