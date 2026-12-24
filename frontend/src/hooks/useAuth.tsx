import { createContext, useContext, useState, useEffect, useCallback, ReactNode } from 'react'
import axios from 'axios'
import { User, UserRole, LoginCredentials, AuthResponse } from '../types/auth'
import { fetchMyWorkspace, WorkspaceContext } from '../api/organization'

interface AuthContextType {
  user: User | null
  workspace: WorkspaceContext | null
  isAuthenticated: boolean
  isLoading: boolean
  login: (credentials: LoginCredentials) => Promise<void>
  loginWithToken: (token: string) => Promise<void>
  logout: () => void
  hasRole: (roles: UserRole[]) => boolean
  hasPermission: (permission: string) => boolean
  hasModule: (moduleKey: string) => boolean
  refreshWorkspace: () => Promise<void>
}

const AuthContext = createContext<AuthContextType | undefined>(undefined)

// Decode JWT to extract user info
function decodeToken(token: string): { sub: string; role: UserRole; username?: string; exp?: number } | null {
  try {
    const base64Url = token.split('.')[1]
    const base64 = base64Url.replace(/-/g, '+').replace(/_/g, '/')
    const jsonPayload = decodeURIComponent(
      atob(base64)
        .split('')
        .map((c) => '%' + ('00' + c.charCodeAt(0).toString(16)).slice(-2))
        .join('')
    )
    return JSON.parse(jsonPayload)
  } catch {
    return null
  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [workspace, setWorkspace] = useState<WorkspaceContext | null>(null)
  const [isLoading, setIsLoading] = useState(true)

  const clearAuth = () => {
    localStorage.removeItem('access_token')
    localStorage.removeItem('user')
    setUser(null)
    setWorkspace(null)
  }

  const refreshWorkspace = useCallback(async () => {
    const token = localStorage.getItem('access_token')
    if (!token) return
    try {
      const ws = await fetchMyWorkspace()
      setWorkspace(ws)
    } catch {
      // Gracefully ignore if backend hasn't migrated /org/me/workspace yet
    }
  }, [])

  const persistDecodedUser = (token: string) => {
    const decoded = decodeToken(token)
    if (!decoded) {
      return false
    }

    const userData: User = {
      id: parseInt(decoded.sub) || 0,
      username: decoded.username || decoded.sub,
      role: decoded.role,
      is_active: true,
    }
    setUser(userData)
    localStorage.setItem('user', JSON.stringify(userData))
    return true
  }

  useEffect(() => {
    const bootstrapAuth = async () => {
      const token = localStorage.getItem('access_token')

      if (!token) {
        setIsLoading(false)
        return
      }

      const decoded = decodeToken(token)
      const nowInSeconds = Math.floor(Date.now() / 1000)
      if (!decoded?.exp || decoded.exp <= nowInSeconds) {
        clearAuth()
        setIsLoading(false)
        return
      }

      const savedUser = localStorage.getItem('user')
      if (savedUser) {
        try {
          setUser(JSON.parse(savedUser))
        } catch {
          localStorage.removeItem('user')
        }
      } else {
        persistDecodedUser(token)
      }

      try {
        const response = await axios.get<User>('/api/v1/auth/me', {
          headers: {
            Authorization: `Bearer ${token}`,
          },
        })
        setUser(response.data)
        localStorage.setItem('user', JSON.stringify(response.data))
        await refreshWorkspace()
      } catch {
        clearAuth()
      } finally {
        setIsLoading(false)
      }
    }

    void bootstrapAuth()
  }, [refreshWorkspace])

  const login = async (credentials: LoginCredentials) => {
    const formData = new URLSearchParams()
    formData.append('username', credentials.username)
    formData.append('password', credentials.password)

    const response = await axios.post<AuthResponse>('/api/v1/auth/token', formData, {
      headers: {
        'Content-Type': 'application/x-www-form-urlencoded',
      },
    })

    const { access_token } = response.data
    localStorage.setItem('access_token', access_token)
    persistDecodedUser(access_token)
    await refreshWorkspace()
  }

  const loginWithToken = async (token: string) => {
    localStorage.setItem('access_token', token)
    persistDecodedUser(token)
    await refreshWorkspace()
  }

  const logout = () => {
    clearAuth()
  }

  const hasRole = useCallback(
    (roles: UserRole[]) => {
      if (!user) return false
      return roles.includes(user.role)
    },
    [user]
  )

  const hasPermission = useCallback(
    (permission: string) => {
      if (!user) return false
      if (user.is_superuser || user.role === 'ADMIN') return true
      if (workspace) {
        return workspace.permissions.includes(permission)
      }
      return false
    },
    [user, workspace]
  )

  const hasModule = useCallback(
    (moduleKey: string) => {
      if (!workspace) return true
      return workspace.enabled_modules.includes(moduleKey)
    },
    [workspace]
  )

  return (
    <AuthContext.Provider
      value={{
        user,
        workspace,
        isAuthenticated: !!user,
        isLoading,
        login,
        loginWithToken,
        logout,
        hasRole,
        hasPermission,
        hasModule,
        refreshWorkspace,
      }}
    >
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth() {
  const context = useContext(AuthContext)
  if (context === undefined) {
    throw new Error('useAuth must be used within an AuthProvider')
  }
  return context
}
