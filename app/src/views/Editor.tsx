import { useCallback, useEffect, useMemo, useRef, useState } from "react"
import {
  AppFrame, AppFrameMain, AppFrameStatusLine, Badge, Banner, Button, Checkbox, EmptyState, Label, NativeSelect, NativeSelectOption,
  Separator, Spinner, StatusItem, TextField, ToggleGroup, ToggleGroupItem, ToggleRow, toast,
} from "@unicron/ui"
import { edit, iconDetail, preview as previewApi, type Contour, type Finding, type IconDetail, type Part, type Preview, type Segment, type Suggestion } from "../api"
import { IssuesPanel, numberIssues, whereWord, type Issue } from "./Issues"
import { STATUS, StatusBadge } from "../parts/common"
import { go } from "../route"
import { useStore } from "../store"

const MASTERS = [100, 400, 700]
type Layers = { skeleton: boolean; sides: boolean; ref: boolean; grid: boolean }
interface Sel { part: string | null; ci: number; si: number; side: "left" | "right" | null }

/** Editor state shared with the fit view: one icon at one master, reloaded after every change. */
export function useIcon(name: string, wght: number, FILL: number) {
  const [d, setD] = useState<IconDetail | null>(null)
  const [error, setError] = useState<string | null>(null)
  const load = useCallback(async () => {
    try { setD(await iconDetail(name, { wght, FILL })); setError(null) } catch (e) { setError((e as Error).message) }
  }, [name, wght, FILL])
  useEffect(() => { void load() }, [load])
  return { d, error, load }
}

export function EditorView({ name }: { name: string }) {
  const { state, queue, refresh } = useStore()
  const [wght, setW] = useState(400)
  const [FILL, setF] = useState(0)
  const { d, error, load } = useIcon(name, wght, FILL)
  const [sel, setSel] = useState<Sel>({ part: null, ci: 0, si: 0, side: null })
  const [layers, setLayers] = useState<Layers>({ skeleton: true, sides: true, ref: true, grid: true })
  const [scope, setScope] = useState<"along" | "here">("along")
  const [selKey, setSelKey] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  // What the icon looked like, and what was wrong, when it opened. Kept so every change can be
  // compared with where the designer started: a ghost on the canvas, "3 → 1 issues", fixed rows.
  const opened = useRef<{ name: string; findings: Finding[]; d: Record<string, string> } | null>(null)
  if (d && d.name === name && opened.current?.name !== name) opened.current = { name, findings: d.findings, d: {} }
  const here = `${wght}/${FILL}`
  if (d && opened.current && d.loc.wght === wght && d.loc.FILL === FILL && !(here in opened.current.d)) opened.current.d[here] = d.all_d
  const issues = useMemo(() => (d ? numberIssues(opened.current?.findings ?? d.findings, d.findings) : []), [d])
  const openIssues = issues.filter((i) => !i.fixed)

  // Live preview: the edits being tried (a hovered fix, a value being typed), run without saving.
  const [trying, setTrying] = useState<Record<string, unknown>[] | null>(null)
  const [pv, setPv] = useState<Preview | null>(null)
  useEffect(() => {
    if (!trying) { setPv(null); return }
    let live = true
    const t = setTimeout(() => { previewApi(name, trying, { wght, FILL }).then((r) => { if (live) setPv(r) }).catch(() => {}) }, 120)
    return () => { live = false; clearTimeout(t) }
  }, [trying, name, wght, FILL])
  useEffect(() => { setTrying(null) }, [d])

  // Hold B to see the icon as it was when it opened.
  const [holdB, setHoldB] = useState(false)
  const [showBefore, setShowBefore] = useState(true)

  const selectIssue = (i: Issue) => {
    setSelKey(i.key)
    const f = i.f
    if (f.part) setSel({ part: f.part, ci: f.ci ?? 0, si: f.si ?? 0, side: null })
    if (f.loc && MASTERS.includes(f.loc.wght)) { setW(f.loc.wght); setF(f.loc.FILL) }
  }
  // Open on the worst issue: its part, segment and the weight where it happens.
  useEffect(() => {
    if (!d || selKey) return
    const first = issues.find((i) => !i.fixed)
    if (first) selectIssue(first)
    else if (!sel.part) setSel({ part: d.parts[0]?.id || null, ci: 0, si: 0, side: null })
  }, [d]) // eslint-disable-line react-hooks/exhaustive-deps
  // When the selected issue is fixed, move on to the next open one.
  useEffect(() => {
    const cur = issues.find((i) => i.key === selKey)
    if (cur?.fixed) { const nx = issues.find((i) => !i.fixed); if (nx) selectIssue(nx); else setSelKey(null) }
  }, [issues]) // eslint-disable-line react-hooks/exhaustive-deps

  const next = queue.find((i) => i.name !== name && !i.deferred)
  const change = async (body: Record<string, unknown>, msg?: string) => {
    try { const r = await edit(name, body); if (msg) toast(msg); await Promise.all([refresh(), load()]); return r }
    catch (e) { toast.error((e as Error).message) }
  }
  const applyFix = async (s: Suggestion) => {
    setBusy(true); setTrying(null)
    await change({ action: "batch", edits: s.edits }, s.clears ? `Applied: ${s.label.replace(/`/g, "")}` : "Applied")
    setBusy(false)
  }
  const accept = async () => {
    await change({ action: "review", accept: true })
    toast(`Accepted ${name}`, { action: { label: "Undo", onClick: () => { void edit(name, { action: "review", accept: false }).then(() => refresh()) } } })
    go(next ? `/icon/${next.name}` : "/queue")
  }

  useEffect(() => {
    const on = (e: KeyboardEvent) => {
      if ((e.target as HTMLElement).closest("input, textarea, select, [role=dialog]") || e.metaKey || e.ctrlKey || e.altKey) return
      if (["1", "2", "3"].includes(e.key)) setW(MASTERS[Number(e.key) - 1])
      else if (e.key === "Escape") setSel((s) => ({ ...s, side: null }))
      else if (e.key === "a" && d && d.status !== "blocked" && d.status !== "reviewed") void accept()
      else if (e.key === "n" && next) go(`/icon/${next.name}`)
      else if (e.key === "b") setHoldB(true)
      else return
      e.preventDefault()
    }
    const off = (e: KeyboardEvent) => { if (e.key === "b") setHoldB(false) }
    window.addEventListener("keydown", on); window.addEventListener("keyup", off)
    return () => { window.removeEventListener("keydown", on); window.removeEventListener("keyup", off) }
  })

  const back = { label: "Review queue", onBack: () => go("/queue") }
  if (error && !d) {
    return (
      <AppFrame>
        <AppFrameStatusLine back={back} crumbs={[{ label: state?.set?.name ?? "Set", href: "#/library" }, { label: name }]} />
        <AppFrameMain><div className="p-12"><EmptyState tone="critical" overline="Can't open" title={`${name} didn't open`} body={error} actionLabel="Try again" onAction={() => void load()} /></div></AppFrameMain>
      </AppFrame>
    )
  }
  const part = d?.parts.find((p) => p.id === sel.part)
  const stale = d?.findings.filter((f) => f.code === "stale") ?? []
  const blockers = d?.findings.filter((f) => f.severity === "block") ?? []
  return (
    <AppFrame>
      <AppFrameStatusLine back={back} crumbs={[{ label: state?.set?.name ?? "Set", href: "#/library" }, { label: "Editor" }, { label: name }]}>
        <StatusItem text="1 2 3 weights // hold B before // A accept // N next" short="Keys: 1 2 3, B, A, N" />
      </AppFrameStatusLine>
      <AppFrameMain>
        {!d ? <div className="flex items-center gap-3 p-12 type-ui text-text-secondary"><Spinner /> Opening {name}…</div> : (
          <div className="flex h-full min-h-0 flex-col">
            {/* Head: name, status, code point, the way out. */}
            <div className="flex flex-wrap items-center gap-4 px-6 py-4 rule-b">
              <h1 className="type-title">{d.name}</h1>
              <StatusBadge status={d.status} />
              <span className="type-meta text-text-label">{d.cp}</span>
              <div className="flex-1" />
              <Button variant="ghost" size="sm" render={<a href={d.source_url} target="_blank" rel="noopener" />}>Source SVG</Button>
              <Button variant="secondary" size="sm" onClick={() => go(`/icon/${name}/fit`)}>Fit to a drawing</Button>
              {d.status === "reviewed"
                ? <Button variant="secondary" size="sm" onClick={() => void change({ action: "review", accept: false }, "Back in the queue")}>Reopen</Button>
                : <Button size="sm" variant={openIssues.length ? "secondary" : "default"} disabled={d.status === "blocked"} disabledReason={d.status === "blocked" ? "Blocked icons can't be accepted. Fix the blocker, or leave the icon out of builds." : undefined} onClick={() => void accept()}>{openIssues.length ? "Accept as is" : next ? "Accept, next icon" : "Accept"}</Button>}
            </div>
            <div className="grid min-h-0 flex-1" style={{ gridTemplateColumns: "200px minmax(0,1fr) 380px" }}>
              <Parts d={d} sel={sel} setSel={setSel} />
              <div className="flex min-h-0 flex-col gap-4 overflow-auto p-6 rule-l rule-r">
                {blockers.length > 0 && <Banner tone="critical" title={blockers.length === 1 ? "This icon blocks export" : `${blockers.length} problems block export`} body={blockers.map((b) => b.text).join(" ")} action={d.excluded ? undefined : <Button variant="secondary" size="sm" onClick={() => void change({ action: "exclude", on: true }, `${name} is left out of builds`)}>Leave out of builds</Button>} />}
                {stale.length > 0 && <Banner tone="warning" title="A fix lost its part" body={`${stale[0].text} The rest of the icon is fine.`} action={<Button variant="secondary" size="sm" onClick={() => void change({ action: "clear", part: stale[0].part, ...(stale[0].ci != null ? { ci: stale[0].ci, si: stale[0].si } : {}) }, "Stale fix dropped")}>Drop the fix</Button>} />}
                <div className="flex flex-wrap items-center gap-4">
                  <ToggleGroup aria-label="Weight master" value={[String(wght)]} onValueChange={(v) => v[0] && setW(Number(v[0]))}>
                    {MASTERS.map((w, i) => <ToggleGroupItem key={w} value={String(w)} aria-label={`wght ${w}, key ${i + 1}`}>wght {w}</ToggleGroupItem>)}
                  </ToggleGroup>
                  <ToggleGroup aria-label="Fill" value={[String(FILL)]} onValueChange={(v) => v[0] && setF(Number(v[0]))}>
                    {[0, 1].map((f) => <ToggleGroupItem key={f} value={String(f)}>FILL {f}</ToggleGroupItem>)}
                  </ToggleGroup>
                  <div className="flex-1" />
                  <ToggleGroup aria-label="Before" variant="outline" multiple value={showBefore ? ["before"] : []} onValueChange={(v) => setShowBefore(v.includes("before"))}>
                    <ToggleGroupItem value="before" size="sm">Before</ToggleGroupItem>
                  </ToggleGroup>
                  <ToggleGroup aria-label="Layers" variant="outline" multiple value={Object.entries(layers).filter(([, v]) => v).map(([k]) => k)} onValueChange={(v) => setLayers({ skeleton: v.includes("skeleton"), sides: v.includes("sides"), ref: v.includes("ref"), grid: v.includes("grid") })}>
                    <ToggleGroupItem value="skeleton" size="sm">Skeleton</ToggleGroupItem>
                    <ToggleGroupItem value="sides" size="sm">Sides</ToggleGroupItem>
                    <ToggleGroupItem value="ref" size="sm">Drawing</ToggleGroupItem>
                    <ToggleGroupItem value="grid" size="sm">Pixels</ToggleGroupItem>
                  </ToggleGroup>
                </div>
                <CanvasHead d={d} issues={issues} selKey={selKey} pv={pv} holdB={holdB} openedCount={opened.current?.findings.length ?? 0} wght={wght} FILL={FILL} />
                <Canvas d={d} sel={sel} setSel={setSel} layers={layers} issues={issues} selKey={selKey} onIssue={selectIssue}
                  ink={holdB ? opened.current?.d[here] : pv?.all_d} ghost={!holdB && showBefore && opened.current?.d[here] !== (pv?.all_d ?? d.all_d) ? opened.current?.d[here] : undefined}
                  wght={wght} FILL={FILL} previewing={!!pv} />
              </div>
              <div className="flex min-h-0 flex-col gap-6 overflow-auto p-6">
                <IssuesPanel name={name} version={`${d.all_d}|${JSON.stringify(d.findings)}|${JSON.stringify(d.parts)}`}
                  issues={issues} selKey={selKey} onSelect={selectIssue} onTry={setTrying} apply={(s) => void applyFix(s)} busy={busy} />
                <Separator />
                <h2 className="type-overline text-text-label">Or set it by hand</h2>
                <Inspector d={d} part={part} sel={sel} wght={wght} FILL={FILL} scope={scope} setScope={setScope} change={change} onTry={setTrying} />
              </div>
            </div>
          </div>
        )}
      </AppFrameMain>
    </AppFrame>
  )
}

function Parts({ d, sel, setSel }: { d: IconDetail; sel: Sel; setSel: (s: Sel) => void }) {
  return (
    <div className="flex min-h-0 flex-col gap-2 overflow-auto p-4">
      <h2 className="type-overline text-text-label px-2">Parts // {d.parts.length}</h2>
      {d.parts.map((p) => {
        const manual = p.contours.some((c) => c.segments.some((s) => s.tier === "Manual"))
        const flagged = d.findings.some((f) => f.part === p.id)
        const kind = p.kind === "stroke" ? `${p.contours.some((c) => c.closed) ? "closed" : "open"} stroke // ${p.cap}` : "solid"
        return (
          <button
            key={p.id} type="button" aria-pressed={p.id === sel.part}
            onClick={() => setSel({ part: p.id, ci: 0, si: 0, side: null })}
            className={`flex flex-col items-start gap-1 px-2 py-2 text-left rounded-(--radius) hover:bg-state-hover ${p.id === sel.part ? "bg-primary-soft edge-l" : ""}`}
          >
            <span className="flex items-center gap-2 type-ui">{p.id}{manual && <Badge tone="neutral">Manual</Badge>}{flagged && <span className="sr-only">has a finding</span>}{flagged && <span aria-hidden className="size-2 bg-warning" />}</span>
            <span className="type-caption text-text-label">{kind}</span>
          </button>
        )
      })}
      <p className="type-caption text-text-secondary px-2 pt-2">Pick a part, then click one of its dashed sides on the canvas to pin it.</p>
    </div>
  )
}

function midOf(d?: string) {
  const n = (d || "").replace(/[MLC]/g, " ").trim().split(/[\s,]+/).map(Number)
  const pts: [number, number][] = []
  for (let i = 0; i + 1 < n.length; i += 2) pts.push([n[i], n[i + 1]])
  return pts[Math.floor(pts.length / 2)] || [0, 0]
}

/** The line above the glyph: which weight it shows and why, and what the last change did to the issue count. */
function CanvasHead({ d, issues, selKey, pv, holdB, openedCount, wght, FILL }: {
  d: IconDetail; issues: Issue[]; selKey: string | null; pv: Preview | null; holdB: boolean; openedCount: number; wght: number; FILL: number
}) {
  const sel = issues.find((i) => i.key === selKey)
  const now = d.findings.length
  const at = FILL ? `FILL 1 at wght ${wght}` : `wght ${wght}`
  let msg = `Showing ${at}`
  if (sel?.f.loc && sel.f.loc.wght === wght && sel.f.loc.FILL === FILL) msg = `Showing ${at}, where issue ${sel.n} happens`
  if (pv) msg = "Preview, not saved. Hold B to see the icon as it opened"
  if (holdB) msg = "Before: the icon as it opened"
  const count = pv ? `${pv.before} → ${pv.after} issue${pv.after === 1 ? "" : "s"}` : openedCount !== now ? `${openedCount} → ${now} issue${now === 1 ? "" : "s"}` : `${now} issue${now === 1 ? "" : "s"}`
  const better = pv ? pv.after < pv.before : now < openedCount
  const worse = pv ? pv.after > pv.before : now > openedCount
  return (
    <div className="flex items-center gap-3">
      <span className={`type-caption ${pv || holdB ? "text-text-body" : "text-text-secondary"}`}>{msg}</span>
      <div className="flex-1" />
      <Badge tone={better ? "success" : worse ? "critical" : now ? "warning" : "neutral"}>{count}</Badge>
    </div>
  )
}

function Canvas({ d, sel, setSel, layers, issues, selKey, onIssue, ink, ghost, wght, FILL, previewing }: {
  d: IconDetail; sel: Sel; setSel: (s: Sel) => void; layers: Layers; issues: Issue[]; selKey: string | null; onIssue: (i: Issue) => void
  ink?: string; ghost?: string; wght: number; FILL: number; previewing: boolean
}) {
  const part = d.parts.find((p) => p.id === sel.part)
  const showRef = layers.ref && d.ref
  return (
    <div className="glyph-stage mx-auto aspect-square w-full max-w-[560px] bg-surface-raised rule-box">
      <svg viewBox="-40 -40 1040 1040" role="img" aria-label={`${d.name} at wght ${d.loc.wght}, FILL ${d.loc.FILL}`}>
        {layers.grid && <g className="c-grid">{Array.from({ length: 25 }, (_, i) => <g key={i}><line className={i % 4 ? "" : "key"} x1={i * 40} y1={0} x2={i * 40} y2={960} /><line className={i % 4 ? "" : "key"} x1={0} y1={i * 40} x2={960} y2={i * 40} /></g>)}</g>}
        {showRef && <path className="c-ref" d={d.ref!.d} />}
        {ghost && <path className="c-ghost" d={ghost} />}
        <path className={`c-ink ${showRef ? "dim" : ""} ${previewing ? "preview" : ""}`} d={ink ?? d.all_d} />
        {showRef && <path className="c-ref-line" d={d.ref!.d} />}
        {layers.skeleton && d.parts.flatMap((p) => p.contours.flatMap((c) => c.segments.map((s) => (
          <path key={`${p.id}.${c.ci}.${s.si}`} className={`c-skel ${p.id === sel.part ? "sel" : ""}`} d={s.d} onClick={() => setSel({ part: p.id, ci: c.ci, si: s.si, side: null })} />
        ))))}
        {part?.kind === "stroke" && layers.sides && part.contours.flatMap((c) => c.segments.flatMap((s) => (["left", "right"] as const).map((side) => {
          const held = s.tier === "Manual" && s.hold === side
          const on = sel.ci === c.ci && sel.si === s.si && sel.side === side
          const sd = s[`${side}_d`]
          const [mx, my] = midOf(sd)
          return (
            <g key={`${c.ci}.${s.si}.${side}`}>
              <path className={`c-side ${held ? "held" : ""} ${on ? "sel" : ""}`} d={sd} />
              <path className="c-hit" d={sd} tabIndex={0} role="button" aria-label={`${sideWord(c, side)}, segment ${c.ci}.${s.si}`}
                onClick={() => setSel({ part: part.id, ci: c.ci, si: s.si, side })}
                onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); setSel({ part: part.id, ci: c.ci, si: s.si, side }) } }} />
              {held && <rect className="c-pin" x={mx - 10} y={my - 10} width={20} height={20} />}
            </g>
          )
        })))}
        {/* Issues, numbered where they happen. Issues at another weight are faint until you go there. */}
        {issues.filter((i) => !i.fixed && i.f.where).map((i) => {
          const [x, y] = i.f.where!; const here = !i.f.loc || (i.f.loc.wght === wght && i.f.loc.FILL === FILL); const on = i.key === selKey
          return (
            <g key={i.key} className={`c-issue ${here ? "" : "away"} ${on ? "sel" : ""}`} role="button" tabIndex={0}
              aria-label={`Issue ${i.n}: ${i.f.text.replace(/`/g, "")}${here ? "" : ` (at ${whereWord(i.f)})`}`}
              onClick={() => onIssue(i)} onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onIssue(i) } }}>
              {on && <circle className={`c-issue-ring ${previewing ? "preview" : ""}`} cx={x} cy={y} r={64} />}
              <circle className="c-issue-dot" cx={x} cy={y} r={26} />
              <text x={x} y={y} dy="0.35em" textAnchor="middle">{i.n}</text>
            </g>
          )
        })}
      </svg>
    </div>
  )
}

const sideWord = (c: Contour, side: "left" | "right" | "centre") =>
  side === "centre" ? "Centred" : c.closed ? (c.counter_side === side ? "Counter side" : "Outer side") : side === "left" ? "Left side" : "Right side"

const TIERS = ["Style", "Context", "Manual"] as const
function TierChain({ tier }: { tier?: string }) {
  return (
    <div className="flex items-center gap-2" aria-label={`Set by ${tier}`}>
      {TIERS.map((t, i) => (
        <span key={t} className="flex items-center gap-2">
          {i > 0 && <span className="type-meta text-text-faint">→</span>}
          <span className={`type-meta px-1.5 ${t === tier ? "bg-text-body text-surface-ground" : "text-text-label"}`}>{t}</span>
        </span>
      ))}
    </div>
  )
}

function Inspector({ d, part, sel, wght, FILL, scope, setScope, change, onTry }: {
  d: IconDetail; part?: Part; sel: Sel; wght: number; FILL: number; scope: "along" | "here"; setScope: (s: "along" | "here") => void
  change: (b: Record<string, unknown>, m?: string) => Promise<unknown>; onTry: (edits: Record<string, unknown>[] | null) => void
}) {
  const [all, setAll] = useState(false)
  const [amt, setAmt] = useState<[number | null, number | null]>([null, null])
  const [ends, setEnds] = useState<[number | null, number | null]>([null, null])
  const [sib, setSib] = useState("")
  const c = part?.contours[sel.ci] ?? part?.contours[0]
  const s: Segment | undefined = c?.segments[sel.si] ?? c?.segments[0]
  useEffect(() => { setAmt([s?.left ?? null, s?.right ?? null]); setEnds([c?.ends?.start ?? null, c?.ends?.end ?? null]) }, [s?.left, s?.right, c?.ends?.start, c?.ends?.end])
  // Typing a value previews it live on the glyph; it's saved only with Set.
  const tryAmt = (v: [number | null, number | null]) => {
    setAmt(v)
    if (part && c && s && v[0] != null && v[1] != null && (v[0] !== s.left || v[1] !== s.right)) onTry([{ action: "amount", part: part.id, ci: c.ci, si: s.si, wght, left: v[0], right: v[1] }])
    else onTry(null)
  }
  const tryEnds = (v: [number | null, number | null]) => {
    setEnds(v)
    if (part && c && v[0] != null && v[1] != null && (v[0] !== c.ends?.start || v[1] !== c.ends?.end)) onTry([{ action: "ends", part: part.id, ci: c.ci, wght, start: v[0], end: v[1] }])
    else onTry(null)
  }

  const head = <h3 className="type-overline text-text-label">Selected part // wght {wght}{FILL ? " // FILL 1" : ""}</h3>
  if (!part) return <div className="flex flex-col gap-4">{head}<p className="type-caption text-text-secondary">Pick a part.</p></div>
  const tail = (
    <>
      <Separator />
      <div className="flex flex-col gap-3">
        <h3 className="type-overline text-text-label">Match a sibling</h3>
        {d.siblings.length ? (
          <div className="flex gap-2">
            <NativeSelect size="sm" aria-label="Sibling icon" value={sib || d.siblings[0]} onChange={(e) => setSib(e.target.value)}>
              {d.siblings.map((x) => <NativeSelectOption key={x} value={x}>{x}</NativeSelectOption>)}
            </NativeSelect>
            <Button variant="secondary" size="sm" onClick={async () => {
              const r = (await change({ action: "match", from: sib || d.siblings[0] })) as { copied?: number } | undefined
              toast(r?.copied ? `Copied settings for ${r.copied} part${r.copied > 1 ? "s" : ""}` : "No parts with matching names")
            }}>Copy settings</Button>
          </div>
        ) : <p className="type-caption text-text-secondary">No other icons yet.</p>}
        <p className="type-caption text-text-secondary">Copies manual settings onto parts with the same name.</p>
      </div>
      <Separator />
      <ToggleRow label="Leave out of builds" description={d.excluded ? "This icon is not in the font until you turn this off." : "Keep working on it without blocking export."}
        checked={d.excluded} onCheckedChange={(on) => void change({ action: "exclude", on }, on ? `${d.name} is left out of builds` : `${d.name} is back in builds`)} />
    </>
  )
  if (part.kind !== "stroke" || !c || !s) {
    return <div className="flex flex-col gap-6">{head}<div className="flex flex-col gap-1"><span className="type-ui-emphasis">{part.id}</span><span className="type-caption text-text-secondary">Solid. Solids grow by half the width change (Style). Moving single edges of a solid is planned.</span></div>{tail}</div>
  }
  const pinned = s.tier === "Manual" ? (s.hold ?? "") : ""
  const pinTo = (side: string) => {
    const off = pinned === side
    void change({ action: "pin", part: part.id, ci: c.ci, si: s.si, side: off ? null : side, scope, wght, all_segments: all },
      off ? "Pin removed" : `Pinned: ${sideWord(c, side as "left").toLowerCase()} holds${scope === "along" ? " along wght" : ` at wght ${wght}`}`)
  }
  return (
    <div className="flex flex-col gap-6">
      {head}
      <div className="flex flex-col gap-1">
        <span className="type-ui-emphasis">{part.id} <span className="type-meta text-text-label">// segment {c.ci}.{s.si}</span></span>
        <span className="type-caption text-text-secondary">{c.closed ? "Closed" : "Open"} stroke, {part.width_here} units here ({((part.width_here ?? 0) / 40).toFixed(2)} px at 24 px)</span>
      </div>
      <div className="flex flex-col gap-2">
        <TierChain tier={s.tier} />
        <p className="type-caption text-text-secondary">{s.why}{s.by && s.by !== "manual" ? ` // from ${s.by}` : ""}</p>
      </div>

      <div className="flex flex-col gap-3">
        <h3 className="type-overline text-text-label">Which side holds</h3>
        <ToggleGroup aria-label="Scope" value={[scope]} onValueChange={(v) => v[0] && setScope(v[0] as "along" | "here")}>
          <ToggleGroupItem value="along" size="sm">Along wght</ToggleGroupItem>
          <ToggleGroupItem value="here" size="sm">At {wght} only</ToggleGroupItem>
        </ToggleGroup>
        <ToggleGroup aria-label="Pin" value={pinned ? [pinned] : []} onValueChange={() => {}}>
          {(["left", "centre", "right"] as const).map((side) => (
            <ToggleGroupItem key={side} value={side} size="sm" onClick={() => pinTo(side)}
              onMouseEnter={() => pinned !== side && onTry([{ action: "pin", part: part.id, ci: c.ci, si: s.si, side, scope, wght, all_segments: all }])} onMouseLeave={() => onTry(null)}>{side === "centre" ? "Centred" : `Hold ${sideWord(c, side).replace(" side", "").toLowerCase()}`}</ToggleGroupItem>
          ))}
        </ToggleGroup>
        <Label variant="choice" className="flex items-center gap-2"><Checkbox checked={all} onCheckedChange={(v) => setAll(!!v)} /> Every segment of this contour</Label>
        <p className="type-caption text-text-secondary">A pin is intent: which side holds carries along wght. The amount still follows the rule unless you set one below.</p>
      </div>

      <div className="flex flex-col gap-3">
        <h3 className="type-overline text-text-label">Exact amount at wght {wght}</h3>
        <div className="grid grid-cols-2 gap-3">
          <TextField type="number" label={c.closed ? (c.counter_side === "left" ? "Counter" : "Outer") : "Left"} value={amt[0]} step={0.5} onValueChange={(v) => tryAmt([v, amt[1]])} />
          <TextField type="number" label={c.closed ? (c.counter_side === "right" ? "Counter" : "Outer") : "Right"} value={amt[1]} step={0.5} onValueChange={(v) => tryAmt([amt[0], v])} />
        </div>
        <div className="flex items-center gap-3">
          <Button variant="secondary" size="sm" disabled={amt[0] == null || amt[1] == null} onClick={() => void change({ action: "amount", part: part.id, ci: c.ci, si: s.si, wght, left: amt[0], right: amt[1] }, "Amount set")}>Set amount</Button>
          <span className="type-caption text-text-label">Units are 1/960 em; 40 = 1 px at 24 px.</span>
        </div>
      </div>

      {c.ends && (
        <div className="flex flex-col gap-3">
          <h3 className="type-overline text-text-label">Ends at wght {wght}</h3>
          <div className="grid grid-cols-2 gap-3">
            <TextField type="number" label="Start" value={ends[0]} step={1} onValueChange={(v) => tryEnds([v, ends[1]])} />
            <TextField type="number" label="End" value={ends[1]} step={1} onValueChange={(v) => tryEnds([ends[0], v])} />
          </div>
          <div className="flex items-center gap-3">
            <Button variant="secondary" size="sm" disabled={ends[0] == null || ends[1] == null} onClick={() => void change({ action: "ends", part: part.id, ci: c.ci, wght, start: ends[0], end: ends[1] }, "Ends set")}>Set ends</Button>
            <Badge tone="neutral">{c.ends.tier}</Badge>
          </div>
          <p className="type-caption text-text-secondary">{c.ends.why}. Plus is longer, minus is shorter. End shape is planned.</p>
        </div>
      )}

      <div className="flex gap-2">
        <Button variant="ghost" size="sm" onClick={() => void change({ action: "clear", part: part.id, ci: c.ci, si: s.si }, "Segment back to the rule")}>Reset segment</Button>
        <Button variant="ghost" size="sm" onClick={() => void change({ action: "clear", part: part.id }, "Part back to the rule")}>Reset part</Button>
      </div>
      {tail}
      <p className="type-caption text-text-faint">Status: {STATUS[d.status].why}</p>
    </div>
  )
}
