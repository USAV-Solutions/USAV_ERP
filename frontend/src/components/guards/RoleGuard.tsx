import { Navigate, Outlet } from 'react-router-dom'
import { useAuth } from '../../hooks/useAuth'
import { UserRole } from '../../types/auth'
import { Box, CircularProgress } from '@mui/material'

interface RoleGuardProps {
  allowedRoles: UserRole[]
  requiredPermission?: string
  moduleKey?: string
  children?: React.ReactNode
}

export default function RoleGuard({
  allowedRoles,
  requiredPermission,
  moduleKey,
  children,
}: RoleGuardProps) {
  const { isAuthenticated, isLoading, hasRole, hasPermission, hasModule, workspace } = useAuth()

  if (isLoading) {
    return (
      <Box
        display="flex"
        justifyContent="center"
        alignItems="center"
        minHeight="100vh"
      >
        <CircularProgress />
      </Box>
    )
  }

  if (!isAuthenticated) {
    return <Navigate to="/login" replace />
  }

  if (moduleKey && !hasModule(moduleKey)) {
    return <Navigate to="/" replace />
  }

  const permitted =
    workspace && requiredPermission
      ? hasPermission(requiredPermission)
      : hasRole(allowedRoles)

  if (!permitted) {
    return <Navigate to="/" replace />
  }

  return children ? <>{children}</> : <Outlet />
}
