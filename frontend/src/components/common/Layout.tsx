import React, { useEffect, useMemo, useState } from 'react'
import { Outlet, useNavigate, useLocation } from 'react-router-dom'
import {
  Avatar,
  Box,
  Button,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  Divider,
  Drawer,
  IconButton,
  ListItemIcon,
  Menu,
  MenuItem,
  TextField,
  Alert,
  Tooltip,
  Typography,
  alpha,
  useTheme,
} from '@mui/material'
import axiosClient from '../../api/axiosClient'
import {
  Orbit,
  LayoutDashboard,
  CalendarClock,
  Mail,
  Warehouse,
  ScanBarcode,
  Camera,
  Sparkles,
  PackageCheck,
  Boxes,
  Store,
  PlusCircle,
  ShoppingBag,
  RotateCcw,
  Truck,
  FileBarChart2,
  ArrowLeftRight,
  Users,
  Building2,
  Search,
  Sun,
  Moon,
  PanelLeftClose,
  PanelLeftOpen,
  Menu as MenuIcon,
  LogOut,
  KeyRound,
  ChevronRight,
  ChevronsUpDown,
} from 'lucide-react'
import { useAuth } from '../../hooks/useAuth'
import { useColorMode } from '../../context/ColorModeContext'
import { MONO_FONT_FAMILY, USAV_COLORS } from '../../theme'
import { MODULE_NAV_REGISTRY, ModuleNavItem, SECTION_ORDER } from '../../config/moduleRegistry'
import GlobalTrackingChip from '../tracking/GlobalTrackingChip'
import GlobalFbaImportChip from '../fba/GlobalFbaImportChip'
import CommandPalette, { CommandItem } from './CommandPalette'
import { OrbitTabsProvider } from '../../context/OrbitTabsContext'
import OrbitTabBar from '../shell/OrbitTabBar'
import MobileBottomNav from '../shell/MobileBottomNav'

const SIDEBAR_WIDTH = 240
const SIDEBAR_COLLAPSED_WIDTH = 62
const SIDEBAR_STORAGE_KEY = 'usav_sidebar_collapsed'

const ICON_MAP: Record<ModuleNavItem['iconKey'], React.ReactNode> = {
  dashboard: <LayoutDashboard size={16} strokeWidth={1.75} />,
  calendar: <CalendarClock size={16} strokeWidth={1.75} />,
  mail: <Mail size={16} strokeWidth={1.75} />,
  orbit: <Orbit size={16} strokeWidth={1.75} />,
  warehouse: <Warehouse size={16} strokeWidth={1.75} />,
  scan: <ScanBarcode size={16} strokeWidth={1.75} />,
  photo: <Camera size={16} strokeWidth={1.75} />,
  ai: <Sparkles size={16} strokeWidth={1.75} />,
  eod: <PackageCheck size={16} strokeWidth={1.75} />,
  inventory: <Boxes size={16} strokeWidth={1.75} />,
  listings: <Store size={16} strokeWidth={1.75} />,
  create_listing: <PlusCircle size={16} strokeWidth={1.75} />,
  orders: <ShoppingBag size={16} strokeWidth={1.75} />,
  returns: <RotateCcw size={16} strokeWidth={1.75} />,
  purchasing: <Truck size={16} strokeWidth={1.75} />,
  reports: <FileBarChart2 size={16} strokeWidth={1.75} />,
  bank: <ArrowLeftRight size={16} strokeWidth={1.75} />,
  org: <Building2 size={16} strokeWidth={1.75} />,
  users: <Users size={16} strokeWidth={1.75} />,
}

export default function Layout() {
  const theme = useTheme()
  const isDark = theme.palette.mode === 'dark'
  const { mode, toggleColorMode } = useColorMode()
  const { user, workspace, logout, hasRole, hasPermission, hasModule } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()

  const [mobileOpen, setMobileOpen] = useState(false)
  const [commandOpen, setCommandOpen] = useState(false)
  const [userMenuAnchor, setUserMenuAnchor] = useState<null | HTMLElement>(null)
  const [pwdDialogOpen, setPwdDialogOpen] = useState(false)
  const [currPwd, setCurrPwd] = useState('')
  const [newPwd, setNewPwd] = useState('')
  const [newPwdConfirm, setNewPwdConfirm] = useState('')
  const [pwdMsg, setPwdMsg] = useState<{ severity: 'success' | 'error'; text: string } | null>(null)
  const [collapsed, setCollapsed] = useState<boolean>(() => {
    if (typeof window === 'undefined') return false
    return window.localStorage.getItem(SIDEBAR_STORAGE_KEY) === 'true'
  })

  useEffect(() => {
    window.localStorage.setItem(SIDEBAR_STORAGE_KEY, String(collapsed))
  }, [collapsed])

  // Global keyboard shortcuts: Ctrl/Cmd+K for Command Palette, Ctrl/Cmd+B for Sidebar
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault()
        setCommandOpen((prev) => !prev)
      } else if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'b') {
        e.preventDefault()
        setCollapsed((prev) => !prev)
      }
    }
    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [])

  const visibleSections = useMemo(() => {
    const allowedItems = MODULE_NAV_REGISTRY.filter((item) => {
      if (!hasModule(item.moduleKey)) return false
      return workspace ? hasPermission(item.permission) : hasRole(item.roles)
    })

    return SECTION_ORDER.map((label) => ({
      label,
      items: allowedItems
        .filter((item) => item.section === label)
        .map((item) => ({ ...item, icon: ICON_MAP[item.iconKey] })),
    })).filter((section) => section.items.length > 0)
  }, [hasModule, hasPermission, hasRole, workspace])

  const currentBreadcrumb = useMemo(() => {
    for (const section of visibleSections) {
      const match = section.items.find((item) => item.path === location.pathname)
      if (match) {
        return { section: section.label, title: match.title }
      }
    }
    return { section: 'USAV', title: 'Workspace' }
  }, [visibleSections, location.pathname])

  const navCommands = useMemo<CommandItem[]>(() => {
    return visibleSections.flatMap((section) =>
      section.items.map((item) => ({
        id: `nav-${item.path}`,
        title: item.title,
        group: section.label,
        keywords: item.keywords,
        icon: item.icon,
        onSelect: () => {
          navigate(item.path)
          setCommandOpen(false)
          setMobileOpen(false)
        },
      }))
    )
  }, [visibleSections, navigate])

  const handleLogout = () => {
    setUserMenuAnchor(null)
    logout()
    navigate('/login')
  }

  const handleChangeOwnPassword = async () => {
    setPwdMsg(null)
    if (newPwd.length < 8) {
      setPwdMsg({ severity: 'error', text: 'New password must be at least 8 characters.' })
      return
    }
    if (newPwd !== newPwdConfirm) {
      setPwdMsg({ severity: 'error', text: 'New passwords do not match.' })
      return
    }
    try {
      await axiosClient.post('/auth/me/change-password', {
        current_password: currPwd,
        new_password: newPwd,
        new_password_confirm: newPwdConfirm,
      })
      setPwdMsg({ severity: 'success', text: 'Password updated successfully.' })
      setCurrPwd('')
      setNewPwd('')
      setNewPwdConfirm('')
    } catch (err: any) {
      setPwdMsg({ severity: 'error', text: err?.response?.data?.detail || 'Failed to change password.' })
    }
  }

  const sidebarWidth = collapsed ? SIDEBAR_COLLAPSED_WIDTH : SIDEBAR_WIDTH

  const renderSidebarContent = (isMobileDrawer = false) => {
    const isRail = !isMobileDrawer && collapsed

    return (
      <Box
        sx={{
          display: 'flex',
          flexDirection: 'column',
          height: '100%',
          userSelect: 'none',
          px: isRail ? 1 : 1.25,
          py: 1.25,
        }}
      >
        {/* Brand Header */}
        <Box
          sx={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: isRail ? 'center' : 'space-between',
            px: isRail ? 0 : 1,
            py: 0.75,
            mb: 1,
          }}
        >
          {!isRail ? (
            <Box
              onClick={() => navigate('/')}
              sx={{
                display: 'flex',
                alignItems: 'baseline',
                gap: 0.75,
                cursor: 'pointer',
              }}
            >
              <Typography
                sx={{
                  fontStyle: 'italic',
                  fontWeight: 900,
                  fontSize: '1.22rem',
                  letterSpacing: '0.02em',
                  color: theme.palette.primary.main,
                  lineHeight: 1,
                }}
              >
                Orbit
              </Typography>
              <Typography
                noWrap
                sx={{
                  fontSize: '0.62rem',
                  fontWeight: 500,
                  letterSpacing: '0.02em',
                  color: theme.palette.text.secondary,
                }}
              >
                by USAV Solutions
              </Typography>
            </Box>
          ) : (
            <Tooltip title="Orbit by USAV Solutions" placement="right">
              <Box
                onClick={() => navigate('/')}
                sx={{
                  width: 32,
                  height: 32,
                  borderRadius: '8px',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  cursor: 'pointer',
                  backgroundColor: alpha(theme.palette.primary.main, isDark ? 0.18 : 0.1),
                  color: theme.palette.primary.main,
                  fontStyle: 'italic',
                  fontWeight: 900,
                  fontSize: '0.88rem',
                }}
              >
                O
              </Box>
            </Tooltip>
          )}

          {!isMobileDrawer && !isRail && (
            <Tooltip title="Collapse sidebar (Ctrl+B)">
              <IconButton
                size="small"
                onClick={() => setCollapsed(true)}
                sx={{
                  color: theme.palette.text.secondary,
                  p: 0.6,
                  '&:hover': {
                    color: theme.palette.text.primary,
                    backgroundColor: theme.palette.action.hover,
                  },
                }}
              >
                <PanelLeftClose size={16} strokeWidth={1.75} />
              </IconButton>
            </Tooltip>
          )}
        </Box>

        {/* Quick Command Trigger */}
        <Box sx={{ mb: 1.5, px: isRail ? 0 : 0.25 }}>
          {isRail ? (
            <Tooltip title="Command Palette (Ctrl+K)" placement="right">
              <IconButton
                onClick={() => setCommandOpen(true)}
                sx={{
                  width: '100%',
                  height: 34,
                  borderRadius: '8px',
                  border: `1px solid ${theme.palette.divider}`,
                  backgroundColor: theme.palette.background.paper,
                  color: theme.palette.text.secondary,
                  '&:hover': {
                    color: theme.palette.text.primary,
                    borderColor: alpha(theme.palette.primary.main, 0.4),
                  },
                }}
              >
                <Search size={15} strokeWidth={1.75} />
              </IconButton>
            </Tooltip>
          ) : (
            <Box
              onClick={() => setCommandOpen(true)}
              role="button"
              tabIndex={0}
              onKeyDown={(e) => e.key === 'Enter' && setCommandOpen(true)}
              sx={{
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                px: 1.25,
                py: 0.7,
                borderRadius: '8px',
                cursor: 'pointer',
                border: `1px solid ${theme.palette.divider}`,
                backgroundColor: theme.palette.background.paper,
                color: theme.palette.text.secondary,
                transition: 'border-color 0.14s ease, background-color 0.14s ease',
                '&:hover': {
                  borderColor: alpha(theme.palette.primary.main, 0.45),
                  color: theme.palette.text.primary,
                },
              }}
            >
              <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
                <Search size={14} strokeWidth={1.75} />
                <Typography sx={{ fontSize: '0.79rem', fontWeight: 500 }}>
                  Search or jump...
                </Typography>
              </Box>
              <Box
                component="kbd"
                sx={{
                  fontFamily: MONO_FONT_FAMILY,
                  fontSize: '0.66rem',
                  px: 0.6,
                  py: 0.15,
                  borderRadius: '4px',
                  border: `1px solid ${theme.palette.divider}`,
                  backgroundColor: theme.palette.action.hover,
                  color: theme.palette.text.secondary,
                }}
              >
                ⌘K
              </Box>
            </Box>
          )}
        </Box>

        {/* Scrollable Navigation Sections */}
        <Box sx={{ flex: 1, overflowY: 'auto', overflowX: 'hidden', pr: 0.25 }}>
          {visibleSections.map((section, sectionIdx) => (
            <Box key={section.label} sx={{ mb: isRail ? 1 : 1.75 }}>
              {!isRail ? (
                <Typography
                  sx={{
                    px: 1,
                    pb: 0.5,
                    fontSize: '0.67rem',
                    fontWeight: 600,
                    letterSpacing: '0.06em',
                    textTransform: 'uppercase',
                    color: theme.palette.text.secondary,
                    opacity: 0.85,
                  }}
                >
                  {section.label}
                </Typography>
              ) : (
                sectionIdx > 0 && <Divider sx={{ my: 0.75, mx: 0.5 }} />
              )}

              <Box sx={{ display: 'flex', flexDirection: 'column', gap: '2px' }}>
                {section.items.map((item) => {
                  const isSelected = location.pathname === item.path
                  const button = (
                    <Box
                      key={item.path}
                      onClick={() => {
                        navigate(item.path)
                        setMobileOpen(false)
                      }}
                      sx={{
                        position: 'relative',
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: isRail ? 'center' : 'flex-start',
                        gap: 1.15,
                        px: isRail ? 0 : 1.1,
                        height: 33,
                        borderRadius: '7px',
                        cursor: 'pointer',
                        backgroundColor: isSelected
                          ? alpha(theme.palette.primary.main, isDark ? 0.16 : 0.09)
                          : 'transparent',
                        color: isSelected
                          ? theme.palette.primary.main
                          : theme.palette.text.secondary,
                        transition: 'background-color 0.12s ease, color 0.12s ease',
                        '&:hover': {
                          backgroundColor: isSelected
                            ? alpha(theme.palette.primary.main, isDark ? 0.2 : 0.12)
                            : theme.palette.action.hover,
                          color: isSelected
                            ? theme.palette.primary.main
                            : theme.palette.text.primary,
                        },
                        ...(isSelected &&
                          !isRail && {
                            '&::before': {
                              content: '""',
                              position: 'absolute',
                              left: 0,
                              top: 7,
                              bottom: 7,
                              width: '2.5px',
                              borderRadius: '0 3px 3px 0',
                              backgroundColor: theme.palette.primary.main,
                            },
                          }),
                      }}
                    >
                      <Box sx={{ display: 'flex', alignItems: 'center', flexShrink: 0 }}>
                        {item.icon}
                      </Box>
                      {!isRail && (
                        <Typography
                          noWrap
                          sx={{
                            fontSize: '0.825rem',
                            fontWeight: isSelected ? 600 : 500,
                            color: isSelected
                              ? theme.palette.primary.main
                              : theme.palette.text.primary,
                            letterSpacing: '-0.005em',
                          }}
                        >
                          {item.title}
                        </Typography>
                      )}
                    </Box>
                  )

                  return isRail ? (
                    <Tooltip key={item.path} title={item.title} placement="right" arrow>
                      {button}
                    </Tooltip>
                  ) : (
                    button
                  )
                })}
              </Box>
            </Box>
          ))}
        </Box>

        {/* Sidebar Footer: Expand button (when collapsed) + User Account */}
        <Box sx={{ pt: 1, borderTop: `1px solid ${theme.palette.divider}` }}>
          {!isMobileDrawer && isRail && (
            <Tooltip title="Expand sidebar (Ctrl+B)" placement="right">
              <IconButton
                size="small"
                onClick={() => setCollapsed(false)}
                sx={{
                  width: '100%',
                  mb: 0.75,
                  color: theme.palette.text.secondary,
                  '&:hover': {
                    color: theme.palette.text.primary,
                    backgroundColor: theme.palette.action.hover,
                  },
                }}
              >
                <PanelLeftOpen size={16} strokeWidth={1.75} />
              </IconButton>
            </Tooltip>
          )}

          <Box
            onClick={(e) => setUserMenuAnchor(e.currentTarget)}
            sx={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: isRail ? 'center' : 'space-between',
              gap: 1,
              px: isRail ? 0 : 0.85,
              py: 0.65,
              borderRadius: '8px',
              cursor: 'pointer',
              transition: 'background-color 0.12s ease',
              '&:hover': {
                backgroundColor: theme.palette.action.hover,
              },
            }}
          >
            <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, minWidth: 0 }}>
              <Avatar
                sx={{
                  width: 28,
                  height: 28,
                  fontSize: '0.76rem',
                  fontWeight: 700,
                  bgcolor: isDark ? USAV_COLORS.primary.darkModeDark : USAV_COLORS.primary.main,
                  color: '#FFFFFF',
                }}
              >
                {user?.username?.charAt(0).toUpperCase() || 'U'}
              </Avatar>
              {!isRail && (
                <Box sx={{ minWidth: 0 }}>
                  <Typography
                    noWrap
                    sx={{
                      fontSize: '0.8rem',
                      fontWeight: 600,
                      lineHeight: 1.2,
                      color: theme.palette.text.primary,
                    }}
                  >
                    {user?.username}
                  </Typography>
                  <Typography
                    noWrap
                    sx={{
                      fontSize: '0.67rem',
                      color: theme.palette.text.secondary,
                      textTransform: 'uppercase',
                      letterSpacing: '0.04em',
                    }}
                  >
                    {user?.role?.replace('_', ' ')}
                  </Typography>
                </Box>
              )}
            </Box>
            {!isRail && (
              <ChevronsUpDown
                size={14}
                strokeWidth={1.75}
                style={{ color: theme.palette.text.secondary, flexShrink: 0 }}
              />
            )}
          </Box>
        </Box>
      </Box>
    )
  }

  return (
    <OrbitTabsProvider>
    <Box
      sx={{
        display: 'flex',
        height: '100vh',
        width: '100vw',
        overflow: 'hidden',
        backgroundColor: theme.palette.background.default,
      }}
    >
      {/* Mobile Temporary Drawer */}
      <Drawer
        variant="temporary"
        open={mobileOpen}
        onClose={() => setMobileOpen(false)}
        ModalProps={{ keepMounted: true }}
        sx={{
          display: { xs: 'block', sm: 'none' },
          '& .MuiDrawer-paper': {
            boxSizing: 'border-box',
            width: SIDEBAR_WIDTH,
            backgroundColor: theme.palette.background.default,
          },
        }}
      >
        {renderSidebarContent(true)}
      </Drawer>

      {/* Desktop Quiet Frame Sidebar */}
      <Box
        component="aside"
        sx={{
          display: { xs: 'none', sm: 'block' },
          width: sidebarWidth,
          flexShrink: 0,
          height: '100%',
          transition: 'width 0.16s cubic-bezier(0.4, 0, 0.2, 1)',
        }}
      >
        {renderSidebarContent(false)}
      </Box>

      {/* Inset Rounded Main Workspace Canvas (Aside + Macro style) */}
      <Box
        sx={{
          flex: 1,
          minWidth: 0,
          display: 'flex',
          flexDirection: 'column',
          height: { xs: '100%', sm: 'calc(100vh - 14px)' },
          my: { xs: 0, sm: '7px' },
          mr: { xs: 0, sm: '7px' },
          borderRadius: { xs: 0, sm: '12px' },
          border: { xs: 'none', sm: `1px solid ${theme.palette.divider}` },
          backgroundColor: theme.palette.background.paper,
          overflow: 'hidden',
          boxShadow: isDark
            ? 'none'
            : '0 1px 3px rgba(15, 23, 42, 0.04)',
        }}
      >
        {/* Slim Workspace Topbar */}
        <Box
          component="header"
          sx={{
            height: 48,
            flexShrink: 0,
            px: { xs: 1.5, sm: 2.5 },
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            gap: 1.5,
            borderBottom: `1px solid ${theme.palette.divider}`,
            backgroundColor: theme.palette.background.paper,
          }}
        >
          {/* Left: Mobile Menu + Breadcrumb */}
          <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, minWidth: 0 }}>
            <IconButton
              size="small"
              onClick={() => setMobileOpen(true)}
              sx={{ display: { sm: 'none' }, color: theme.palette.text.secondary }}
            >
              <MenuIcon size={18} strokeWidth={1.75} />
            </IconButton>

            <Box sx={{ display: 'flex', alignItems: 'center', gap: 0.65, minWidth: 0 }}>
              <Typography
                noWrap
                sx={{
                  display: { xs: 'none', md: 'block' },
                  fontSize: '0.8rem',
                  fontWeight: 500,
                  color: theme.palette.text.secondary,
                }}
              >
                {currentBreadcrumb.section}
              </Typography>
              <Box
                sx={{
                  display: { xs: 'none', md: 'flex' },
                  alignItems: 'center',
                  color: theme.palette.text.secondary,
                  opacity: 0.55,
                }}
              >
                <ChevronRight size={13} strokeWidth={1.75} />
              </Box>
              <Typography
                noWrap
                sx={{
                  fontSize: '0.86rem',
                  fontWeight: 600,
                  letterSpacing: '-0.01em',
                  color: theme.palette.text.primary,
                }}
              >
                {currentBreadcrumb.title}
              </Typography>
            </Box>
          </Box>

          {/* Right: Background Task Pills + Theme Toggle */}
          <Box sx={{ display: 'flex', alignItems: 'center', gap: 0.75, flexShrink: 0 }}>
            <GlobalTrackingChip />
            <GlobalFbaImportChip />

            <Tooltip title={`Switch to ${mode === 'dark' ? 'Light' : 'Dark'} mode`}>
              <IconButton
                size="small"
                onClick={toggleColorMode}
                sx={{
                  width: 30,
                  height: 30,
                  border: `1px solid ${theme.palette.divider}`,
                  color: theme.palette.text.secondary,
                  '&:hover': {
                    color: theme.palette.text.primary,
                    backgroundColor: theme.palette.action.hover,
                  },
                }}
              >
                {mode === 'dark' ? (
                  <Sun size={15} strokeWidth={1.75} />
                ) : (
                  <Moon size={15} strokeWidth={1.75} />
                )}
              </IconButton>
            </Tooltip>
          </Box>
        </Box>

        {/* Browser-like Multi-Tab Bar (Desktop) */}
        <OrbitTabBar onNewTabClick={() => setCommandOpen(true)} />

        {/* Scrollable Page Content */}
        <Box
          component="main"
          sx={{
            flex: 1,
            overflowY: 'auto',
            p: { xs: 2, sm: 2.5, md: 3 },
            pb: { xs: 10, sm: 2.5, md: 3 },
          }}
        >
          <Outlet />
        </Box>
      </Box>

      {/* Mobile Thumb-Zone Bottom Nav */}
      <MobileBottomNav onOpenMenu={() => setMobileOpen(true)} />

      {/* Account Menu */}
      <Menu
        anchorEl={userMenuAnchor}
        open={Boolean(userMenuAnchor)}
        onClose={() => setUserMenuAnchor(null)}
        anchorOrigin={{ vertical: 'top', horizontal: 'right' }}
        transformOrigin={{ vertical: 'bottom', horizontal: 'left' }}
        PaperProps={{ sx: { minWidth: 200 } }}
      >
        <Box sx={{ px: 1.75, py: 1 }}>
          <Typography sx={{ fontSize: '0.82rem', fontWeight: 600 }}>
            {user?.username}
          </Typography>
          <Typography sx={{ fontSize: '0.72rem', color: theme.palette.text.secondary }}>
            {user?.role}
          </Typography>
        </Box>
        <Divider sx={{ my: 0.5 }} />
        <MenuItem
          onClick={() => {
            toggleColorMode()
            setUserMenuAnchor(null)
          }}
        >
          <ListItemIcon sx={{ minWidth: '28px !important', color: 'text.secondary' }}>
            {mode === 'dark' ? <Sun size={15} strokeWidth={1.75} /> : <Moon size={15} strokeWidth={1.75} />}
          </ListItemIcon>
          {mode === 'dark' ? 'Light Mode' : 'Dark Mode'}
        </MenuItem>
        <MenuItem
          onClick={() => {
            setPwdMsg(null)
            setPwdDialogOpen(true)
            setUserMenuAnchor(null)
          }}
        >
          <ListItemIcon sx={{ minWidth: '28px !important', color: 'text.secondary' }}>
            <KeyRound size={15} strokeWidth={1.75} />
          </ListItemIcon>
          Change Password
        </MenuItem>
        <MenuItem onClick={handleLogout} sx={{ color: 'error.main' }}>
          <ListItemIcon sx={{ minWidth: '28px !important', color: 'error.main' }}>
            <LogOut size={15} strokeWidth={1.75} />
          </ListItemIcon>
          Sign Out
        </MenuItem>
      </Menu>

      {/* Self-Service Change Password Dialog */}
      <Dialog open={pwdDialogOpen} onClose={() => setPwdDialogOpen(false)} maxWidth="xs" fullWidth>
        <DialogTitle>Change Password</DialogTitle>
        <DialogContent sx={{ display: 'flex', flexDirection: 'column', gap: 1.5, pt: '12px !important' }}>
          {pwdMsg && <Alert severity={pwdMsg.severity}>{pwdMsg.text}</Alert>}
          <TextField
            size="small"
            label="Current Password"
            type="password"
            value={currPwd}
            onChange={(e) => setCurrPwd(e.target.value)}
            fullWidth
          />
          <TextField
            size="small"
            label="New Password (min 8)"
            type="password"
            value={newPwd}
            onChange={(e) => setNewPwd(e.target.value)}
            fullWidth
          />
          <TextField
            size="small"
            label="Confirm New Password"
            type="password"
            value={newPwdConfirm}
            onChange={(e) => setNewPwdConfirm(e.target.value)}
            fullWidth
          />
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setPwdDialogOpen(false)}>Close</Button>
          <Button variant="contained" onClick={handleChangeOwnPassword}>
            Update Password
          </Button>
        </DialogActions>
      </Dialog>

      {/* Global Command Palette */}
      <CommandPalette
        open={commandOpen}
        onClose={() => setCommandOpen(false)}
        navCommands={navCommands}
        mode={mode}
        onToggleColorMode={toggleColorMode}
        onToggleSidebar={() => setCollapsed((prev) => !prev)}
        onLogout={handleLogout}
      />
    </Box>
    </OrbitTabsProvider>
  )
}
