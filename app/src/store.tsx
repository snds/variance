import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react"
import { api, type AppState, type IconSummary, type Status } from "./api"

// One shared copy of /api/state. Every view reads it; every change calls refresh().
interface Store {
  state: AppState | null
  error: string | null
  refresh: () => Promise<AppState | null>
  queue: IconSummary[]
}
const Ctx = createContext<Store | null>(null)

export const OPEN: Status[] = ["blocked", "stale", "review"]

/** The review queue: open icons, worst first (blocked, then risk, then name). Deferred ones go last. */
export function queueOf(icons: IconSummary[] = []) {
  return icons
    .filter((i) => OPEN.includes(i.status))
    .sort((a, b) => Number(a.deferred) - Number(b.deferred) || Number(b.status === "blocked") - Number(a.status === "blocked") || b.risk - a.risk || a.name.localeCompare(b.name))
}

export function StoreProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<AppState | null>(null)
  const [error, setError] = useState<string | null>(null)
  const refresh = useCallback(async () => {
    try {
      const s = await api<AppState>("/api/state"); setState(s); setError(null); return s
    } catch (e) { setError((e as Error).message); return null }
  }, [])
  useEffect(() => { void refresh() }, [refresh])
  const value = useMemo(() => ({ state, error, refresh, queue: queueOf(state?.icons) }), [state, error, refresh])
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}

export function useStore() {
  const s = useContext(Ctx)
  if (!s) throw new Error("useStore outside StoreProvider")
  return s
}
