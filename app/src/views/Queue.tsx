import { useEffect, useMemo, useState } from "react"
import {
  AppFrameColumn, AppFramePageHead, Badge, Button, Checkbox, EmptyState, FilterChip, FilterChipGroup, Kbd, KbdGroup, ListRow, toast,
} from "@unicron/ui"
import { edit, glyphs, type IconSummary } from "../api"
import { Glyph, STATUS } from "../parts/common"
import { go, href } from "../route"
import { useStore } from "../store"

const where = (i: IconSummary) => {
  const f = i.findings.find((x) => x.severity === "block") || i.findings[0]
  return { f, loc: f?.loc ?? { wght: 400, FILL: 0 } }
}

export function QueueView() {
  const { state, queue, refresh } = useStore()
  const reasons = state?.set?.reasons ?? {}
  const [reason, setReason] = useState<string>("")
  const [sel, setSel] = useState(0)
  const [checked, setChecked] = useState<Set<string>>(new Set())
  const [g, setG] = useState<Record<string, Record<string, string>>>({})

  const active = queue.filter((i) => !i.deferred)
  const deferred = queue.filter((i) => i.deferred)
  const rows = reason === "deferred" ? deferred : active.filter((i) => !reason || i.reasons.includes(reason))
  const counts = useMemo(() => {
    const c: Record<string, number> = {}
    active.forEach((i) => i.reasons.forEach((r) => { c[r] = (c[r] || 0) + 1 }))
    return Object.entries(c).sort((a, b) => b[1] - a[1])
  }, [active])
  const cur = rows[Math.min(sel, rows.length - 1)]

  // Each row draws its icon at the location of its worst finding.
  const locs = useMemo(() => [...new Set(rows.map((i) => { const l = where(i).loc; return `${l.wght}|${l.FILL}` }))], [rows])
  useEffect(() => {
    locs.filter((k) => !g[k]).forEach((k) => {
      const [w, f] = k.split("|").map(Number)
      glyphs({ wght: w, FILL: f }).then((r) => setG((o) => ({ ...o, [k]: r }))).catch(() => {})
    })
  }, [locs.join(","), state]) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { setG({}) }, [state])

  const act = async (names: string[], what: "accept" | "defer" | "undefer") => {
    try {
      for (const n of names) {
        if (what === "accept") await edit(n, { action: "review", accept: true })
        else await edit(n, { action: "defer", on: what === "defer" })
      }
      await refresh(); setChecked(new Set())
      const label = names.length === 1 ? names[0] : `${names.length} icons`
      const undo = async () => {
        for (const n of names) {
          if (what === "accept") await edit(n, { action: "review", accept: false })
          else await edit(n, { action: "defer", on: what !== "defer" })
        }
        await refresh()
      }
      toast(what === "accept" ? `Accepted ${label}` : what === "defer" ? `Deferred ${label}` : `${label} back in the queue`, { action: { label: "Undo", onClick: () => void undo() } })
    } catch (e) { toast.error((e as Error).message) }
  }

  useEffect(() => {
    const on = (e: KeyboardEvent) => {
      if ((e.target as HTMLElement).closest("input, textarea, select, [role=dialog]") || e.metaKey || e.ctrlKey || e.altKey) return
      if (e.key === "j") setSel((s) => Math.min(s + 1, rows.length - 1))
      else if (e.key === "k") setSel((s) => Math.max(s - 1, 0))
      else if (!cur) return
      else if (e.key === "a" && cur.status !== "blocked") void act([cur.name], "accept")
      else if (e.key === "f") go(`/icon/${cur.name}`)
      else if (e.key === "d") void act([cur.name], cur.deferred ? "undefer" : "defer")
      else return
      e.preventDefault()
    }
    window.addEventListener("keydown", on)
    return () => window.removeEventListener("keydown", on)
  })

  // 5C: good news, said plainly, with the next step.
  if (!queue.length) {
    return (
      <AppFrameColumn aria-label="Review queue">
        <AppFramePageHead title="Review queue" />
        <EmptyState
          overline="All reviewed" title="Nothing to review"
          body={`Every icon passes its checks or a designer accepted it${state?.icons?.length ? ` (${state.icons.length} icons)` : ""}. Proof the set, then export.`}
          action={<div className="flex gap-2"><Button variant="secondary" render={<a href={href("/proof")} />}>Proof</Button><Button render={<a href={href("/export")} />}>Export</Button></div>}
        />
      </AppFrameColumn>
    )
  }
  const batch = [...checked].filter((n) => rows.some((r) => r.name === n))
  const canAccept = batch.filter((n) => rows.find((r) => r.name === n)?.status !== "blocked")
  return (
    <AppFrameColumn aria-label="Review queue">
      <AppFramePageHead
        title="Review queue" count={active.length} meta="Worst first" metaPosition="below"
        actions={<KbdGroup className="type-meta text-text-label"><Kbd>J</Kbd><Kbd>K</Kbd> move <Kbd>A</Kbd> accept <Kbd>F</Kbd> fix <Kbd>D</Kbd> defer</KbdGroup>}
      />
      <div className="flex flex-col gap-4 pb-12">
        <FilterChipGroup label="Reason" scroll value={reason || null} onValueChange={(v) => { setReason(v || ""); setSel(0); setChecked(new Set()) }}>
          {counts.map(([r, n]) => <FilterChip key={r} value={r} count={n}>{reasons[r] || r}</FilterChip>)}
          {deferred.length > 0 && <FilterChip value="deferred" count={deferred.length}>Deferred</FilterChip>}
        </FilterChipGroup>

        {batch.length > 0 && (
          <div className="flex items-center gap-4 rule-box px-4 py-3 bg-surface-raised">
            <span className="type-ui">{batch.length} selected</span>
            <span className="type-caption text-text-secondary">{reason && reason !== "deferred" ? `All share "${reasons[reason] || reason}".` : "Pick a reason above to select rows that share one."}</span>
            <div className="flex-1" />
            <Button variant="ghost" size="sm" onClick={() => setChecked(new Set())}>Clear</Button>
            <Button variant="secondary" size="sm" onClick={() => void act(batch, reason === "deferred" ? "undefer" : "defer")}>{reason === "deferred" ? "Back to queue" : "Defer"} {batch.length}</Button>
            <Button size="sm" disabled={!canAccept.length} disabledReason={canAccept.length ? undefined : "Blocked icons can't be accepted; fix them first."} onClick={() => void act(canAccept, "accept")}>Accept {canAccept.length}</Button>
          </div>
        )}
        {rows.length > 0 && reason && reason !== "deferred" && batch.length === 0 && (
          <Button variant="ghost" size="sm" className="self-start" onClick={() => setChecked(new Set(rows.map((r) => r.name)))}>Select all {rows.length} with this reason</Button>
        )}

        <div role="list" aria-label="Icons to review">
          {rows.map((i, k) => {
            const { f, loc } = where(i)
            const d = g[`${loc.wght}|${loc.FILL}`]?.[i.name]
            const codes = [...new Map(i.findings.map((x) => [x.code, x.severity])).entries()]
            return (
              <ListRow
                key={i.name} role="listitem" selected={k === sel}
                // The leading column holds a checkbox and the glyph, so widen the knob for it.
                style={{ ["--c-list-row-leading-width" as string]: "96px" }}
                onClick={() => setSel(k)}
                leading={
                  <div className="flex items-center gap-4">
                    <Checkbox aria-label={`Select ${i.name}`} checked={checked.has(i.name)} onCheckedChange={(c) => setChecked((s) => { const n = new Set(s); if (c) n.add(i.name); else n.delete(i.name); return n })} onClick={(e) => e.stopPropagation()} />
                    <div className="text-text-body"><Glyph d={d} size={40} label={`${i.name} at wght ${loc.wght}`} /></div>
                  </div>
                }
                index={String(k + 1).padStart(2, "0")}
                title={i.name}
                meta={`wght ${loc.wght}${loc.FILL ? " // FILL 1" : ""}`}
                detail={
                  <span className="flex flex-col gap-2">
                    <span className="flex flex-wrap gap-2">
                      {i.status === "blocked" || i.status === "stale" ? <Badge tone={STATUS[i.status].tone}>{STATUS[i.status].word}</Badge> : null}
                      {codes.map(([c, sev]) => <Badge key={c} tone={sev === "block" ? "critical" : "neutral"}>{reasons[c] || c}</Badge>)}
                    </span>
                    {f && <span className="type-caption text-text-secondary">{f.text}</span>}
                  </span>
                }
                action={
                  <div className="flex gap-2">
                    {i.status !== "blocked" && <Button variant="secondary" size="sm" onClick={(e) => { e.stopPropagation(); void act([i.name], "accept") }}>Accept</Button>}
                    <Button variant={i.status === "blocked" ? "secondary" : "ghost"} size="sm" onClick={(e) => { e.stopPropagation(); go(`/icon/${i.name}`) }}>Fix</Button>
                  </div>
                }
              />
            )
          })}
        </div>
        {rows.length === 0 && <EmptyState size="sm" title="No icons with this reason" body="Pick another reason, or clear the filter." actionLabel="Show all" onAction={() => setReason("")} />}
      </div>
    </AppFrameColumn>
  )
}
