import React, { useEffect, useMemo, useRef, useState } from 'react'
import {
  Box,
  Dialog,
  InputBase,
  Typography,
  useTheme,
  alpha,
} from '@mui/material'
import {
  Search,
  CornerDownLeft,
  Sun,
  Moon,
  PanelLeft,
  LogOut,
} from 'lucide-react'
import { MONO_FONT_FAMILY } from '../../theme'

export interface CommandItem {
  id: string
  title: string
  group: string
  keywords?: string
  icon: React.ReactNode
  shortcut?: string
  onSelect: () => void
}

interface CommandPaletteProps {
  open: boolean
  onClose: () => void
  navCommands: CommandItem[]
  mode: 'light' | 'dark'
  onToggleColorMode: () => void
  onToggleSidebar: () => void
  onLogout: () => void
}

export default function CommandPalette({
  open,
  onClose,
  navCommands,
  mode,
  onToggleColorMode,
  onToggleSidebar,
  onLogout,
}: CommandPaletteProps) {
  const theme = useTheme()
  const isDark = theme.palette.mode === 'dark'
  const [query, setQuery] = useState('')
  const [activeIndex, setActiveIndex] = useState(0)
  const inputRef = useRef<HTMLInputElement>(null)

  const actionCommands = useMemo<CommandItem[]>(
    () => [
      {
        id: 'action-toggle-theme',
        title: mode === 'dark' ? 'Switch to Light Mode' : 'Switch to Dark Mode',
        group: 'Actions',
        keywords: 'theme dark light appearance color mode',
        icon: mode === 'dark' ? <Sun size={15} strokeWidth={1.75} /> : <Moon size={15} strokeWidth={1.75} />,
        onSelect: () => {
          onToggleColorMode()
          onClose()
        },
      },
      {
        id: 'action-toggle-sidebar',
        title: 'Toggle Sidebar',
        group: 'Actions',
        keywords: 'sidebar collapse expand panel layout',
        icon: <PanelLeft size={15} strokeWidth={1.75} />,
        shortcut: 'Ctrl+B',
        onSelect: () => {
          onToggleSidebar()
          onClose()
        },
      },
      {
        id: 'action-logout',
        title: 'Sign Out',
        group: 'Actions',
        keywords: 'logout sign out exit account',
        icon: <LogOut size={15} strokeWidth={1.75} />,
        onSelect: () => {
          onClose()
          onLogout()
        },
      },
    ],
    [mode, onToggleColorMode, onToggleSidebar, onLogout, onClose]
  )

  const filtered = useMemo(() => {
    const all = [...navCommands, ...actionCommands]
    const q = query.trim().toLowerCase()
    if (!q) return all
    return all.filter((item) => {
      const haystack = `${item.title} ${item.group} ${item.keywords ?? ''}`.toLowerCase()
      return haystack.includes(q)
    })
  }, [navCommands, actionCommands, query])

  const grouped = useMemo(() => {
    const map = new Map<string, CommandItem[]>()
    for (const item of filtered) {
      const list = map.get(item.group) ?? []
      list.push(item)
      map.set(item.group, list)
    }
    return Array.from(map.entries())
  }, [filtered])

  useEffect(() => {
    if (open) {
      setQuery('')
      setActiveIndex(0)
      setTimeout(() => inputRef.current?.focus(), 20)
    }
  }, [open])

  useEffect(() => {
    setActiveIndex(0)
  }, [query])

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'ArrowDown') {
      e.preventDefault()
      setActiveIndex((prev) => (filtered.length === 0 ? 0 : (prev + 1) % filtered.length))
    } else if (e.key === 'ArrowUp') {
      e.preventDefault()
      setActiveIndex((prev) =>
        filtered.length === 0 ? 0 : (prev - 1 + filtered.length) % filtered.length
      )
    } else if (e.key === 'Enter') {
      e.preventDefault()
      const item = filtered[activeIndex]
      if (item) {
        item.onSelect()
      }
    }
  }

  let flatIndex = -1

  return (
    <Dialog
      open={open}
      onClose={onClose}
      maxWidth={false}
      PaperProps={{
        sx: {
          width: '100%',
          maxWidth: 540,
          m: 2,
          borderRadius: '12px',
          overflow: 'hidden',
          backgroundColor: theme.palette.background.paper,
          border: `1px solid ${theme.palette.divider}`,
          boxShadow: isDark
            ? '0 24px 64px rgba(0, 0, 0, 0.72)'
            : '0 24px 60px -12px rgba(15, 23, 42, 0.22)',
        },
      }}
      sx={{
        '& .MuiDialog-container': {
          alignItems: 'flex-start',
          pt: { xs: 6, sm: '12vh' },
        },
        '& .MuiBackdrop-root': {
          backgroundColor: isDark ? 'rgba(6, 7, 10, 0.65)' : 'rgba(15, 23, 42, 0.24)',
          backdropFilter: 'blur(3px)',
        },
      }}
    >
      {/* Search Input Row */}
      <Box
        onKeyDown={handleKeyDown}
        sx={{
          display: 'flex',
          alignItems: 'center',
          gap: 1.25,
          px: 2,
          py: 1.4,
          borderBottom: `1px solid ${theme.palette.divider}`,
        }}
      >
        <Search size={17} strokeWidth={1.75} style={{ color: theme.palette.text.secondary, flexShrink: 0 }} />
        <InputBase
          inputRef={inputRef}
          fullWidth
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Jump to page or run an action..."
          sx={{
            fontSize: '0.9rem',
            color: theme.palette.text.primary,
            '& input::placeholder': {
              color: theme.palette.text.secondary,
              opacity: 0.8,
            },
          }}
        />
        <Box
          component="kbd"
          sx={{
            fontFamily: MONO_FONT_FAMILY,
            fontSize: '0.68rem',
            px: 0.75,
            py: 0.25,
            borderRadius: '5px',
            border: `1px solid ${theme.palette.divider}`,
            color: theme.palette.text.secondary,
            backgroundColor: theme.palette.action.hover,
            flexShrink: 0,
          }}
        >
          ESC
        </Box>
      </Box>

      {/* Results List */}
      <Box sx={{ maxHeight: 380, overflowY: 'auto', p: 1 }}>
        {grouped.length === 0 ? (
          <Box sx={{ py: 5, textAlign: 'center' }}>
            <Typography variant="body2" color="text.secondary">
              No matching pages or actions for &ldquo;{query}&rdquo;
            </Typography>
          </Box>
        ) : (
          grouped.map(([groupName, items]) => (
            <Box key={groupName} sx={{ mb: 1, '&:last-child': { mb: 0 } }}>
              <Typography
                sx={{
                  px: 1.25,
                  py: 0.5,
                  fontSize: '0.68rem',
                  fontWeight: 600,
                  letterSpacing: '0.06em',
                  textTransform: 'uppercase',
                  color: theme.palette.text.secondary,
                }}
              >
                {groupName}
              </Typography>
              {items.map((item) => {
                flatIndex += 1
                const currentIdx = flatIndex
                const isActive = currentIdx === activeIndex
                return (
                  <Box
                    key={item.id}
                    onMouseEnter={() => setActiveIndex(currentIdx)}
                    onClick={() => item.onSelect()}
                    sx={{
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'space-between',
                      px: 1.25,
                      py: 0.85,
                      borderRadius: '7px',
                      cursor: 'pointer',
                      backgroundColor: isActive
                        ? alpha(theme.palette.primary.main, isDark ? 0.16 : 0.08)
                        : 'transparent',
                      color: isActive ? theme.palette.primary.main : theme.palette.text.primary,
                      transition: 'background-color 0.08s ease',
                    }}
                  >
                    <Box sx={{ display: 'flex', alignItems: 'center', gap: 1.25, minWidth: 0 }}>
                      <Box
                        sx={{
                          display: 'flex',
                          alignItems: 'center',
                          color: isActive ? theme.palette.primary.main : theme.palette.text.secondary,
                        }}
                      >
                        {item.icon}
                      </Box>
                      <Typography
                        noWrap
                        sx={{
                          fontSize: '0.84rem',
                          fontWeight: isActive ? 600 : 500,
                          color: isActive ? theme.palette.primary.main : theme.palette.text.primary,
                        }}
                      >
                        {item.title}
                      </Typography>
                    </Box>

                    <Box sx={{ display: 'flex', alignItems: 'center', gap: 0.75, flexShrink: 0 }}>
                      {item.shortcut && (
                        <Box
                          component="kbd"
                          sx={{
                            fontFamily: MONO_FONT_FAMILY,
                            fontSize: '0.68rem',
                            px: 0.7,
                            py: 0.2,
                            borderRadius: '4px',
                            border: `1px solid ${theme.palette.divider}`,
                            color: theme.palette.text.secondary,
                          }}
                        >
                          {item.shortcut}
                        </Box>
                      )}
                      {isActive && (
                        <CornerDownLeft size={13} strokeWidth={1.75} style={{ opacity: 0.7 }} />
                      )}
                    </Box>
                  </Box>
                )
              })}
            </Box>
          ))
        )}
      </Box>

      {/* Subtle Footer Hint */}
      <Box
        sx={{
          px: 2,
          py: 0.9,
          borderTop: `1px solid ${theme.palette.divider}`,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          backgroundColor: isDark ? alpha('#FFFFFF', 0.02) : alpha('#000000', 0.015),
        }}
      >
        <Typography sx={{ fontSize: '0.72rem', color: theme.palette.text.secondary }}>
          Use ↑ ↓ to navigate · Enter to select
        </Typography>
        <Typography
          sx={{
            fontSize: '0.7rem',
            fontFamily: MONO_FONT_FAMILY,
            color: theme.palette.text.secondary,
          }}
        >
          USAV Command
        </Typography>
      </Box>
    </Dialog>
  )
}
