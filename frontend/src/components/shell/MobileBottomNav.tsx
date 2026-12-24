import { Box, Typography, alpha, useTheme } from '@mui/material'
import { Boxes, CalendarClock, LayoutDashboard, Menu, ScanBarcode, ShoppingBag } from 'lucide-react'
import { useLocation, useNavigate } from 'react-router-dom'
import { useAuth } from '../../hooks/useAuth'

interface MobileBottomNavProps {
  onOpenMenu: () => void
}

export default function MobileBottomNav({ onOpenMenu }: MobileBottomNavProps) {
  const theme = useTheme()
  const location = useLocation()
  const navigate = useNavigate()
  const { user } = useAuth()

  const isWarehouse = user?.role === 'PACKER' || user?.role === 'WAREHOUSE_OP'

  const items = isWarehouse
    ? [
        { label: 'Home', path: '/', icon: <LayoutDashboard size={19} strokeWidth={1.8} /> },
        { label: 'Tasks', path: '/tasks', icon: <CalendarClock size={19} strokeWidth={1.8} /> },
        { label: 'Scan', path: '/scan', icon: <ScanBarcode size={21} strokeWidth={2} />, primary: true },
        { label: 'Orders', path: '/orders', icon: <ShoppingBag size={19} strokeWidth={1.8} /> },
      ]
    : [
        { label: 'Home', path: '/', icon: <LayoutDashboard size={19} strokeWidth={1.8} /> },
        { label: 'Tasks', path: '/tasks', icon: <CalendarClock size={19} strokeWidth={1.8} /> },
        { label: 'Orders', path: '/orders', icon: <ShoppingBag size={19} strokeWidth={1.8} />, primary: true },
        { label: 'Stock', path: '/catalog/inventory', icon: <Boxes size={19} strokeWidth={1.8} /> },
      ]

  return (
    <Box
      component="nav"
      sx={{
        display: { xs: 'flex', sm: 'none' },
        position: 'fixed',
        bottom: 0,
        left: 0,
        right: 0,
        zIndex: theme.zIndex.appBar + 10,
        height: 62,
        px: 1,
        pb: 'env(safe-area-inset-bottom, 0px)',
        alignItems: 'center',
        justifyContent: 'space-around',
        borderTop: `1px solid ${theme.palette.divider}`,
        backgroundColor: alpha(theme.palette.background.paper, 0.96),
        backdropFilter: 'blur(12px)',
      }}
    >
      {items.map((item) => {
        const active = location.pathname === item.path
        return (
          <Box
            key={item.path}
            onClick={() => navigate(item.path)}
            role="button"
            sx={{
              display: 'flex',
              flexDirection: 'column',
              alignItems: 'center',
              justifyContent: 'center',
              gap: 0.25,
              minWidth: 56,
              height: 48,
              borderRadius: '10px',
              cursor: 'pointer',
              color: active ? theme.palette.primary.main : theme.palette.text.secondary,
              backgroundColor: item.primary && active ? alpha(theme.palette.primary.main, 0.12) : 'transparent',
            }}
          >
            {item.icon}
            <Typography sx={{ fontSize: '0.66rem', fontWeight: active ? 700 : 500, lineHeight: 1 }}>
              {item.label}
            </Typography>
          </Box>
        )
      })}
      <Box
        onClick={onOpenMenu}
        role="button"
        sx={{
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          justifyContent: 'center',
          gap: 0.25,
          minWidth: 56,
          height: 48,
          borderRadius: '10px',
          cursor: 'pointer',
          color: theme.palette.text.secondary,
        }}
      >
        <Menu size={19} strokeWidth={1.8} />
        <Typography sx={{ fontSize: '0.66rem', fontWeight: 500, lineHeight: 1 }}>More</Typography>
      </Box>
    </Box>
  )
}
