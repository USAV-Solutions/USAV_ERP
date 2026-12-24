import React, { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { fetchWorkspaceTabs, saveWorkspaceTabs, WorkspaceTabItem } from '../api/orbit'
import { MODULE_NAV_REGISTRY } from '../config/moduleRegistry'

const STORAGE_KEY = 'orbit_workspace_tabs_v1'
const PINNED_DASHBOARD_TAB: WorkspaceTabItem = {
  id: 'tab-dashboard',
  path: '/',
  title: 'Dashboard',
  icon_key: 'dashboard',
  pinned: true,
}

interface OrbitTabsContextValue {
  tabs: WorkspaceTabItem[]
  activeTabId: string
  openTab: (path: string, title?: string, iconKey?: string) => void
  closeTab: (id: string) => void
  closeOtherTabs: (id: string) => void
  switchTab: (id: string) => void
}

const OrbitTabsContext = createContext<OrbitTabsContextValue | undefined>(undefined)

function tabIdFromPath(path: string): string {
  if (path === '/') return PINNED_DASHBOARD_TAB.id
  return `tab-${path.replace(/[^a-zA-Z0-9]+/g, '-').replace(/^-|-$/g, '').toLowerCase()}`
}

function resolveNavMeta(pathname: string): { title: string; icon_key: string } {
  const match = MODULE_NAV_REGISTRY.find((item) => item.path === pathname)
  if (match) return { title: match.title, icon_key: match.iconKey }
  const clean = pathname.split('/').filter(Boolean).pop() || 'Workspace'
  return {
    title: clean.replace(/[-_]/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase()),
    icon_key: 'dashboard',
  }
}

function normalizeTabs(rawTabs: WorkspaceTabItem[]): WorkspaceTabItem[] {
  const seen = new Set<string>([PINNED_DASHBOARD_TAB.id])
  const cleaned: WorkspaceTabItem[] = [PINNED_DASHBOARD_TAB]
  for (const t of rawTabs) {
    if (!t || !t.path || seen.has(t.id) || t.path === '/') continue
    seen.add(t.id)
    cleaned.push({ ...t, pinned: false })
  }
  return cleaned.slice(0, 12)
}

export function OrbitTabsProvider({ children }: { children: React.ReactNode }) {
  const location = useLocation()
  const navigate = useNavigate()
  const hydratedRef = useRef(false)
  const saveTimerRef = useRef<number | null>(null)

  const [tabs, setTabs] = useState<WorkspaceTabItem[]>(() => {
    try {
      const saved = window.localStorage.getItem(STORAGE_KEY)
      if (saved) {
        const parsed = JSON.parse(saved)
        if (Array.isArray(parsed.tabs)) {
          return normalizeTabs(parsed.tabs)
        }
      }
    } catch {
      // ignore storage parse failures
    }
    return [PINNED_DASHBOARD_TAB]
  })
  const [activeTabId, setActiveTabId] = useState<string>(() => tabIdFromPath(location.pathname))

  // Hydrate once from backend session
  useEffect(() => {
    if (hydratedRef.current) return
    hydratedRef.current = true
    fetchWorkspaceTabs()
      .then((res) => {
        if (res.tabs && res.tabs.length > 0) {
          setTabs((prev) => {
            const merged = normalizeTabs([...res.tabs, ...prev])
            return merged
          })
        }
      })
      .catch(() => {
        // Offline or unmigrated DB gracefully stays on localStorage
      })
  }, [])

  // Sync route changes into browser tabs
  useEffect(() => {
    const pathname = location.pathname
    const fullPath = pathname + (location.search || '')
    const id = tabIdFromPath(pathname)
    const meta = resolveNavMeta(pathname)
    setActiveTabId(id)
    setTabs((prev) => {
      const existingIdx = prev.findIndex((t) => t.id === id)
      if (existingIdx >= 0) {
        if (prev[existingIdx].path === fullPath) return prev
        const next = [...prev]
        next[existingIdx] = { ...next[existingIdx], path: fullPath }
        return next
      }
      return normalizeTabs([
        ...prev,
        { id, path: fullPath, title: meta.title, icon_key: meta.icon_key, pinned: false },
      ])
    })
  }, [location.pathname, location.search])

  // Persist tabs to localStorage + debounced backend PUT
  useEffect(() => {
    try {
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify({ tabs, active_tab_id: activeTabId }))
    } catch {
      // ignore quota errors
    }
    if (saveTimerRef.current) {
      window.clearTimeout(saveTimerRef.current)
    }
    saveTimerRef.current = window.setTimeout(() => {
      saveWorkspaceTabs({ tabs, active_tab_id: activeTabId }).catch(() => {
        // silent background sync
      })
    }, 1200)
    return () => {
      if (saveTimerRef.current) window.clearTimeout(saveTimerRef.current)
    }
  }, [tabs, activeTabId])

  // Alt+1 .. Alt+9 quick tab switching
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (!e.altKey || e.ctrlKey || e.metaKey) return
      const num = parseInt(e.key, 10)
      if (num >= 1 && num <= 9 && tabs[num - 1]) {
        e.preventDefault()
        const target = tabs[num - 1]
        setActiveTabId(target.id)
        navigate(target.path)
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [tabs, navigate])

  const openTab = useCallback(
    (path: string, title?: string, iconKey?: string) => {
      const basePath = path.split('?')[0] || '/'
      const id = tabIdFromPath(basePath)
      const meta = resolveNavMeta(basePath)
      setTabs((prev) => {
        const existing = prev.find((t) => t.id === id)
        if (existing) {
          return prev.map((t) => (t.id === id ? { ...t, path, title: title || t.title } : t))
        }
        return normalizeTabs([
          ...prev,
          { id, path, title: title || meta.title, icon_key: iconKey || meta.icon_key, pinned: false },
        ])
      })
      setActiveTabId(id)
      navigate(path)
    },
    [navigate]
  )

  const switchTab = useCallback(
    (id: string) => {
      const target = tabs.find((t) => t.id === id)
      if (!target) return
      setActiveTabId(target.id)
      navigate(target.path)
    },
    [tabs, navigate]
  )

  const closeTab = useCallback(
    (id: string) => {
      if (id === PINNED_DASHBOARD_TAB.id) return
      setTabs((prev) => {
        const idx = prev.findIndex((t) => t.id === id)
        if (idx < 0) return prev
        const next = prev.filter((t) => t.id !== id)
        if (activeTabId === id) {
          const fallback = next[Math.max(0, idx - 1)] || PINNED_DASHBOARD_TAB
          setActiveTabId(fallback.id)
          navigate(fallback.path)
        }
        return next
      })
    },
    [activeTabId, navigate]
  )

  const closeOtherTabs = useCallback(
    (id: string) => {
      setTabs((prev) => {
        const keep = prev.filter((t) => t.pinned || t.id === id)
        const target = keep.find((t) => t.id === id) || PINNED_DASHBOARD_TAB
        setActiveTabId(target.id)
        navigate(target.path)
        return keep
      })
    },
    [navigate]
  )

  return (
    <OrbitTabsContext.Provider value={{ tabs, activeTabId, openTab, closeTab, closeOtherTabs, switchTab }}>
      {children}
    </OrbitTabsContext.Provider>
  )
}

export function useOrbitTabs() {
  const ctx = useContext(OrbitTabsContext)
  if (!ctx) {
    throw new Error('useOrbitTabs must be used inside OrbitTabsProvider')
  }
  return ctx
}
