import { useState } from "react"
import {
  AppFrame, AppFrameColumn, AppFrameFocus, AppFrameMain, AppFrameSidebar, AppFrameStatusLine, AppFrameSwitcher,
  AppLockup, Button, EmptyState, NavItem, NavSection, Spinner, StatusItem, toast,
} from "@unicron/ui"
import { api } from "./api"
import { pad4 } from "./parts/common"
import { go, useRoute, type Route } from "./route"
import { useStore } from "./store"
import { NewSet, NewSetDialog } from "./views/NewSet"
import { ImportView } from "./views/Import"
import { LibraryView } from "./views/Library"
import { QueueView } from "./views/Queue"
import { EditorView } from "./views/Editor"
import { FitView } from "./views/Fit"
import { StyleView } from "./views/Style"
import { ProofView } from "./views/Proof"
import { ExportView } from "./views/Export"

const TITLES: Record<Route["view"], string> = {
  import: "Import", library: "Library", queue: "Review queue", style: "Style", proof: "Proof", export: "Export", icon: "Editor",
}

export function App() {
  const { state, error, refresh, queue } = useStore()
  const route = useRoute()
  const [newSet, setNewSet] = useState(false)

  // Not reachable, or still loading: no chrome to show yet.
  if (!state) {
    return (
      <AppFrame focus>
        <AppFrameFocus lockup={<AppLockup name="Variance" />}>
          {error
            ? <EmptyState tone="critical" overline="Not connected" title="Variance isn't running" body={error} actionLabel="Check again" onAction={() => void refresh()} />
            : <div className="flex items-center gap-3 type-ui text-text-secondary"><Spinner /> Opening your set…</div>}
        </AppFrameFocus>
      </AppFrame>
    )
  }
  // First run (1A): no set open yet.
  if (!state.set && !state.missing) return <NewSet />

  // The editor and the fit are focus modes: no sidebar, a way back, the queue as "next".
  if (state.set && route.view === "icon") {
    return route.fit ? <FitView key={route.name} name={route.name} /> : <EditorView key={route.name} name={route.name} />
  }

  const open = queue.filter((i) => !i.deferred).length
  const sets = state.sets.length ? state.sets : state.set ? [{ root: state.set.root, name: state.set.name, icons: state.icons?.length ?? 0 }] : []
  const at = Math.max(0, sets.findIndex((s) => s.root === state.set?.root))
  const view = route.view
  const nav = (v: Route["view"], icon: Parameters<typeof NavItem>[0]["icon"], count?: number) => (
    <NavItem label={TITLES[v]} icon={icon} count={count || undefined} current={view === v} href={`#/${v}`} />
  )
  const lb = state.last_build

  const switchSet = async (root: string) => {
    try { await api("/api/sets/open", { root }); await refresh(); go("/library") }
    catch (e) { toast.error((e as Error).message) }
  }

  return (
    <AppFrame>
      <AppFrameSidebar
        lockup={<AppLockup name="Variance" />}
        switcher={sets.length ? (
          <AppFrameSwitcher
            overline={`Set // ${String(at + 1).padStart(2, "0")} of ${String(sets.length).padStart(2, "0")}`}
            title={state.set?.name ?? "No set"}
            label="Switch set"
            accountsLabel="Sets"
            accounts={sets.map((s) => ({ value: s.root, label: s.name, detail: `${s.icons} icons` }))}
            value={state.set?.root}
            onValueChange={(v) => void switchSet(v)}
            add={{ label: "New set…", onClick: () => setNewSet(true) }}
          />
        ) : undefined}
        footer={state.set ? <p className="type-meta text-text-label px-3 break-words">Saved as plain SVG and JSON in {state.set.root}</p> : undefined}
      >
        <NavSection title="Set">
          {nav("import", "document--import")}
          {nav("library", "grid", state.icons?.length)}
          {nav("queue", "list--checked", open)}
          {nav("style", "pen")}
        </NavSection>
        <NavSection title="Ship">
          {nav("proof", "view")}
          {nav("export", "download")}
        </NavSection>
      </AppFrameSidebar>
      <AppFrameStatusLine crumbs={[{ label: state.set?.name ?? "Set", href: "#/library" }, { label: TITLES[view] }]}>
        {state.set && <StatusItem text={state.set.style === "pen" ? "Pen style" : "Anchored style"} href="#/style" />}
        {lb && <StatusItem text={`Build ${pad4(lb.number)} // ${lb.icons} icons`} short={`Build ${pad4(lb.number)}`} href="#/export" />}
      </AppFrameStatusLine>
      <AppFrameMain>
        {state.missing ? <Missing root={state.missing} onRetry={() => void refresh()} /> :
          view === "import" ? <ImportView /> :
          view === "queue" ? <QueueView /> :
          view === "style" ? <StyleView /> :
          view === "proof" ? <ProofView /> :
          view === "export" ? <ExportView /> :
          <LibraryView />}
      </AppFrameMain>
      <NewSetDialog open={newSet} onOpenChange={setNewSet} />
    </AppFrame>
  )
}

// 4D: the set's folder moved or was deleted while the app was open.
function Missing({ root, onRetry }: { root: string; onRetry: () => void }) {
  return (
    <AppFrameColumn aria-label="Set folder missing">
      <EmptyState
        tone="critical" overline="Folder missing" title="Variance can't find this set's folder"
        body={<>It was at <span className="type-code-inline">{root}</span>. Nothing was lost if you moved it: put it back, or open it from where it is now. Variance only reads and writes that folder.</>}
        action={<Button variant="secondary" onClick={onRetry}>Check again</Button>}
      />
    </AppFrameColumn>
  )
}
