import React, { useState, useMemo } from 'react'
import {
  Box,
  Paper,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  Checkbox,
  Typography,
  IconButton,
  Tooltip,
  TextField,
  InputAdornment,
  Chip,
  LinearProgress,
  Button,
  Fade,
  alpha,
  useTheme,
} from '@mui/material'
import {
  Search,
  RefreshCw,
  Rows3,
  Rows2,
  X,
  Inbox,
} from 'lucide-react'
import { USAV_COLORS } from '../../theme'
import TablePaginationWithPageJump from './TablePaginationWithPageJump'

export type TableDensity = 'compact' | 'comfortable'

export interface TabFilter {
  id: string
  label: string
  count?: number
  color?: 'primary' | 'warning' | 'error' | 'success' | 'default'
}

export interface ErpColumn<T> {
  id: string
  label: string
  minWidth?: number
  width?: number | string
  align?: 'left' | 'center' | 'right'
  frozen?: 'left' | 'right'
  render?: (row: T, index: number) => React.ReactNode
  getValue?: (row: T) => any
}

export interface ErpTableProps<T> {
  columns: ErpColumn<T>[]
  data: T[]
  getRowId: (row: T) => string | number
  totalCount: number
  page: number
  rowsPerPage: number
  onPageChange: (page: number) => void
  onRowsPerPageChange: (rowsPerPage: number) => void
  isLoading?: boolean
  selectedId?: string | number | null
  onRowClick?: (row: T) => void
  // Tab triage filters
  tabs?: TabFilter[]
  activeTab?: string
  onTabChange?: (tabId: string) => void
  // Search
  searchQuery?: string
  onSearchChange?: (query: string) => void
  searchPlaceholder?: string
  // Selection
  selectable?: boolean
  selectedRows?: (string | number)[]
  onSelectionChange?: (selectedIds: (string | number)[]) => void
  renderBulkActions?: (selectedCount: number, clearSelection: () => void) => React.ReactNode
  // Header Actions
  onRefresh?: () => void
  headerActions?: React.ReactNode
  emptyMessage?: string
  emptySubtext?: string
}

export default function ErpTable<T>({
  columns,
  data,
  getRowId,
  totalCount,
  page,
  rowsPerPage,
  onPageChange,
  onRowsPerPageChange,
  isLoading = false,
  selectedId,
  onRowClick,
  tabs,
  activeTab,
  onTabChange,
  searchQuery,
  onSearchChange,
  searchPlaceholder = 'Search records...',
  selectable = false,
  selectedRows = [],
  onSelectionChange,
  renderBulkActions,
  onRefresh,
  headerActions,
  emptyMessage = 'No records found',
  emptySubtext = 'Try adjusting your search query or filters.',
}: ErpTableProps<T>) {
  const theme = useTheme()
  const isDark = theme.palette.mode === 'dark'
  const [density, setDensity] = useState<TableDensity>('compact')

  const headerBg = isDark ? USAV_COLORS.dark.surfaceSubtle : USAV_COLORS.neutral.surfaceSubtle
  const rowSelectedBg = alpha(theme.palette.primary.main, isDark ? 0.14 : 0.07)
  const rowActiveBg = alpha(theme.palette.primary.main, isDark ? 0.2 : 0.1)
  const stickyCellBg = (isCurrentActive: boolean, isRowSelected: boolean) => {
    if (isCurrentActive) return isDark ? '#1E2538' : '#EEF2FA'
    if (isRowSelected) return isDark ? '#1B2130' : '#F4F7FD'
    return theme.palette.background.paper
  }

  const isAllSelected = useMemo(() => {
    if (!selectable || data.length === 0) return false
    return data.every((row) => selectedRows.includes(getRowId(row)))
  }, [selectable, data, selectedRows, getRowId])

  const isIndeterminate = useMemo(() => {
    if (!selectable || data.length === 0) return false
    const matchCount = data.filter((row) => selectedRows.includes(getRowId(row))).length
    return matchCount > 0 && matchCount < data.length
  }, [selectable, data, selectedRows, getRowId])

  const handleSelectAll = (event: React.ChangeEvent<HTMLInputElement>) => {
    if (!onSelectionChange) return
    if (event.target.checked) {
      const pageIds = data.map((row) => getRowId(row))
      const combined = Array.from(new Set([...selectedRows, ...pageIds]))
      onSelectionChange(combined)
    } else {
      const pageIdSet = new Set(data.map((row) => getRowId(row)))
      onSelectionChange(selectedRows.filter((id) => !pageIdSet.has(id)))
    }
  }

  const handleRowCheckbox = (id: string | number, event: React.MouseEvent) => {
    event.stopPropagation()
    if (!onSelectionChange) return
    if (selectedRows.includes(id)) {
      onSelectionChange(selectedRows.filter((rId) => rId !== id))
    } else {
      onSelectionChange([...selectedRows, id])
    }
  }

  const densityStyles = useMemo(() => {
    if (density === 'compact') {
      return {
        cellPadding: '6px 10px',
        rowHeight: 36,
        fontSize: '0.8125rem',
      }
    }
    return {
      cellPadding: '10px 14px',
      rowHeight: 46,
      fontSize: '0.85rem',
    }
  }, [density])

  return (
    <Box sx={{ display: 'flex', flexDirection: 'column', width: '100%', gap: 1.5, position: 'relative' }}>
      {/* ── 1. SEGMENTED TRIAGE TABS ── */}
      {tabs && tabs.length > 0 && (
        <Box
          sx={{
            display: 'flex',
            alignItems: 'center',
            gap: 0.75,
            overflowX: 'auto',
            pb: 1,
            borderBottom: `1px solid ${theme.palette.divider}`,
          }}
        >
          {tabs.map((tab) => {
            const isActive = activeTab === tab.id
            return (
              <Button
                key={tab.id}
                onClick={() => onTabChange && onTabChange(tab.id)}
                size="small"
                sx={{
                  textTransform: 'none',
                  borderRadius: '7px',
                  px: 1.4,
                  py: 0.45,
                  fontSize: '0.8rem',
                  fontWeight: isActive ? 600 : 500,
                  color: isActive ? theme.palette.primary.main : theme.palette.text.secondary,
                  backgroundColor: isActive
                    ? alpha(theme.palette.primary.main, isDark ? 0.16 : 0.09)
                    : 'transparent',
                  border: `1px solid ${
                    isActive
                      ? alpha(theme.palette.primary.main, isDark ? 0.35 : 0.25)
                      : 'transparent'
                  }`,
                  '&:hover': {
                    backgroundColor: isActive
                      ? alpha(theme.palette.primary.main, isDark ? 0.2 : 0.12)
                      : theme.palette.action.hover,
                    color: isActive ? theme.palette.primary.main : theme.palette.text.primary,
                  },
                }}
              >
                {tab.label}
                {typeof tab.count === 'number' && (
                  <Chip
                    label={tab.count}
                    size="small"
                    sx={{
                      ml: 0.85,
                      height: 18,
                      fontSize: '0.69rem',
                      fontWeight: 600,
                      fontVariantNumeric: 'tabular-nums',
                      backgroundColor: isActive
                        ? theme.palette.primary.main
                        : theme.palette.action.hover,
                      color: isActive ? '#FFFFFF' : theme.palette.text.secondary,
                    }}
                  />
                )}
              </Button>
            )
          })}
        </Box>
      )}

      {/* ── 2. COMPACT TOOLBAR (Search, Density, Refresh, Actions) ── */}
      <Box
        sx={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          gap: 1.25,
          flexWrap: 'wrap',
        }}
      >
        <Box sx={{ display: 'flex', alignItems: 'center', gap: 0.85, flex: 1, minWidth: 260 }}>
          {onSearchChange && (
            <TextField
              size="small"
              placeholder={searchPlaceholder}
              value={searchQuery ?? ''}
              onChange={(e) => onSearchChange(e.target.value)}
              InputProps={{
                startAdornment: (
                  <InputAdornment position="start">
                    <Search size={15} strokeWidth={1.75} style={{ color: theme.palette.text.secondary }} />
                  </InputAdornment>
                ),
                endAdornment: searchQuery ? (
                  <InputAdornment position="end">
                    <IconButton size="small" onClick={() => onSearchChange('')} sx={{ p: 0.3 }}>
                      <X size={14} strokeWidth={1.75} />
                    </IconButton>
                  </InputAdornment>
                ) : null,
              }}
              sx={{
                width: { xs: '100%', sm: 320 },
                '& .MuiOutlinedInput-root': {
                  height: 34,
                  fontSize: '0.825rem',
                },
              }}
            />
          )}

          {onRefresh && (
            <Tooltip title="Refresh data">
              <IconButton
                size="small"
                onClick={onRefresh}
                sx={{
                  width: 34,
                  height: 34,
                  border: `1px solid ${theme.palette.divider}`,
                  borderRadius: '7px',
                  backgroundColor: theme.palette.background.paper,
                  color: theme.palette.text.secondary,
                  '&:hover': {
                    backgroundColor: theme.palette.action.hover,
                    color: theme.palette.text.primary,
                  },
                }}
              >
                <RefreshCw size={15} strokeWidth={1.75} />
              </IconButton>
            </Tooltip>
          )}

          <Tooltip title={`Switch to ${density === 'compact' ? 'Comfortable' : 'Compact'} density`}>
            <IconButton
              size="small"
              onClick={() => setDensity((d) => (d === 'compact' ? 'comfortable' : 'compact'))}
              sx={{
                width: 34,
                height: 34,
                border: `1px solid ${theme.palette.divider}`,
                borderRadius: '7px',
                backgroundColor: theme.palette.background.paper,
                color: theme.palette.text.secondary,
                '&:hover': {
                  backgroundColor: theme.palette.action.hover,
                  color: theme.palette.text.primary,
                },
              }}
            >
              {density === 'compact' ? (
                <Rows3 size={15} strokeWidth={1.75} />
              ) : (
                <Rows2 size={15} strokeWidth={1.75} />
              )}
            </IconButton>
          </Tooltip>
        </Box>

        {headerActions && (
          <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>{headerActions}</Box>
        )}
      </Box>

      {/* ── 3. DATA TABLE CONTAINER ── */}
      <Paper
        elevation={0}
        sx={{
          borderRadius: '10px',
          overflow: 'hidden',
          border: `1px solid ${theme.palette.divider}`,
          backgroundColor: theme.palette.background.paper,
          position: 'relative',
        }}
      >
        {isLoading && (
          <LinearProgress
            sx={{
              position: 'absolute',
              top: 0,
              left: 0,
              right: 0,
              height: 2,
              zIndex: 5,
              backgroundColor: alpha(theme.palette.primary.main, 0.14),
              '& .MuiLinearProgress-bar': {
                backgroundColor: theme.palette.primary.main,
              },
            }}
          />
        )}

        <TableContainer sx={{ maxHeight: 'calc(100vh - 280px)', minHeight: 280 }}>
          <Table stickyHeader size={density === 'compact' ? 'small' : 'medium'}>
            <TableHead>
              <TableRow>
                {selectable && (
                  <TableCell
                    padding="checkbox"
                    sx={{
                      width: 44,
                      position: 'sticky',
                      left: 0,
                      zIndex: 3,
                      backgroundColor: headerBg,
                      borderRight: `1px solid ${theme.palette.divider}`,
                    }}
                  >
                    <Checkbox
                      size="small"
                      checked={isAllSelected}
                      indeterminate={isIndeterminate}
                      onChange={handleSelectAll}
                    />
                  </TableCell>
                )}

                {columns.map((col) => {
                  const isFrozenLeft = col.frozen === 'left'
                  const isFrozenRight = col.frozen === 'right'

                  return (
                    <TableCell
                      key={col.id}
                      align={col.align || 'left'}
                      sx={{
                        width: col.width,
                        minWidth: col.minWidth || 100,
                        backgroundColor: headerBg,
                        ...(isFrozenLeft && {
                          position: 'sticky',
                          left: selectable ? 44 : 0,
                          zIndex: 3,
                          borderRight: `1px solid ${theme.palette.divider}`,
                        }),
                        ...(isFrozenRight && {
                          position: 'sticky',
                          right: 0,
                          zIndex: 3,
                          borderLeft: `1px solid ${theme.palette.divider}`,
                        }),
                      }}
                    >
                      {col.label}
                    </TableCell>
                  )
                })}
              </TableRow>
            </TableHead>

            <TableBody>
              {data.length === 0 && !isLoading ? (
                <TableRow>
                  <TableCell
                    colSpan={columns.length + (selectable ? 1 : 0)}
                    sx={{ py: 8, textAlign: 'center', borderBottom: 'none' }}
                  >
                    <Box sx={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 1 }}>
                      <Inbox size={36} strokeWidth={1.4} style={{ color: theme.palette.text.secondary, opacity: 0.6 }} />
                      <Typography variant="subtitle2" sx={{ fontWeight: 600 }}>
                        {emptyMessage}
                      </Typography>
                      <Typography variant="body2" color="text.secondary" sx={{ maxWidth: 360 }}>
                        {emptySubtext}
                      </Typography>
                    </Box>
                  </TableCell>
                </TableRow>
              ) : (
                data.map((row, index) => {
                  const rowId = getRowId(row)
                  const isRowSelected = selectedRows.includes(rowId)
                  const isCurrentActive = selectedId === rowId

                  return (
                    <TableRow
                      key={String(rowId)}
                      hover
                      onClick={() => onRowClick && onRowClick(row)}
                      selected={isCurrentActive}
                      sx={{
                        cursor: onRowClick ? 'pointer' : 'default',
                        height: densityStyles.rowHeight,
                        backgroundColor: isCurrentActive
                          ? rowActiveBg
                          : isRowSelected
                          ? rowSelectedBg
                          : undefined,
                      }}
                    >
                      {selectable && (
                        <TableCell
                          padding="checkbox"
                          onClick={(e) => handleRowCheckbox(rowId, e)}
                          sx={{
                            padding: densityStyles.cellPadding,
                            position: 'sticky',
                            left: 0,
                            zIndex: 2,
                            backgroundColor: stickyCellBg(isCurrentActive, isRowSelected),
                            borderRight: `1px solid ${theme.palette.divider}`,
                          }}
                        >
                          <Checkbox size="small" checked={isRowSelected} />
                        </TableCell>
                      )}

                      {columns.map((col) => {
                        const isFrozenLeft = col.frozen === 'left'
                        const isFrozenRight = col.frozen === 'right'

                        return (
                          <TableCell
                            key={col.id}
                            align={col.align || 'left'}
                            sx={{
                              padding: densityStyles.cellPadding,
                              fontSize: densityStyles.fontSize,
                              ...(isFrozenLeft && {
                                position: 'sticky',
                                left: selectable ? 44 : 0,
                                zIndex: 2,
                                backgroundColor: stickyCellBg(isCurrentActive, isRowSelected),
                                borderRight: `1px solid ${theme.palette.divider}`,
                                fontWeight: 600,
                              }),
                              ...(isFrozenRight && {
                                position: 'sticky',
                                right: 0,
                                zIndex: 2,
                                backgroundColor: stickyCellBg(isCurrentActive, isRowSelected),
                                borderLeft: `1px solid ${theme.palette.divider}`,
                              }),
                            }}
                          >
                            {col.render
                              ? col.render(row, index)
                              : col.getValue
                              ? col.getValue(row)
                              : (row as any)[col.id]}
                          </TableCell>
                        )
                      })}
                    </TableRow>
                  )
                })
              )}
            </TableBody>
          </Table>
        </TableContainer>

        {/* ── 4. PAGINATION FOOTER ── */}
        <Box
          sx={{
            borderTop: `1px solid ${theme.palette.divider}`,
            px: 2,
            py: 0.5,
            backgroundColor: theme.palette.background.paper,
          }}
        >
          <TablePaginationWithPageJump
            count={totalCount}
            page={page}
            rowsPerPage={rowsPerPage}
            rowsPerPageOptions={[10, 25, 50, 100]}
            onPageChange={onPageChange}
            onRowsPerPageChange={onRowsPerPageChange}
          />
        </Box>
      </Paper>

      {/* ── 5. FLOATING BULK ACTION ISLAND ── */}
      {selectable && selectedRows.length > 0 && (
        <Fade in={selectedRows.length > 0}>
          <Box
            sx={{
              position: 'fixed',
              bottom: 24,
              left: '50%',
              transform: 'translateX(-50%)',
              zIndex: 1300,
              display: 'flex',
              alignItems: 'center',
              gap: 1.75,
              px: 2.25,
              py: 1,
              borderRadius: '999px',
              backgroundColor: isDark ? '#232733' : '#18181B',
              border: `1px solid ${isDark ? 'rgba(255,255,255,0.14)' : 'rgba(255,255,255,0.08)'}`,
              boxShadow: '0 18px 40px -10px rgba(0, 0, 0, 0.45)',
              color: '#FFFFFF',
            }}
          >
            <Typography variant="body2" sx={{ fontWeight: 600, fontSize: '0.82rem', fontVariantNumeric: 'tabular-nums' }}>
              {selectedRows.length} selected
            </Typography>

            <Box sx={{ height: 16, width: '1px', backgroundColor: 'rgba(255, 255, 255, 0.18)' }} />

            {renderBulkActions &&
              renderBulkActions(selectedRows.length, () =>
                onSelectionChange && onSelectionChange([])
              )}

            <Tooltip title="Clear selection">
              <IconButton
                size="small"
                onClick={() => onSelectionChange && onSelectionChange([])}
                sx={{
                  color: 'rgba(255, 255, 255, 0.72)',
                  '&:hover': { color: '#FFFFFF', backgroundColor: 'rgba(255, 255, 255, 0.1)' },
                  p: 0.5,
                }}
              >
                <X size={15} strokeWidth={1.75} />
              </IconButton>
            </Tooltip>
          </Box>
        </Fade>
      )}
    </Box>
  )
}
