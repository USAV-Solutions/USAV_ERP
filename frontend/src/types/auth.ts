export type UserRole = 'ADMIN' | 'WAREHOUSE_OP' | 'PACKER' | 'SALES_REP' | 'ACCOUNTANT'

export interface User {
  id: number
  username: string
  role: UserRole
  is_active: boolean
  is_superuser?: boolean
  organization_id?: number | null
  department_id?: number | null
  custom_role_id?: number | null
}

export interface AuthResponse {
  access_token: string
  token_type: string
}

export interface LoginCredentials {
  username: string
  password: string
}
