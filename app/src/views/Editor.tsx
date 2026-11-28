import { useCallback, useEffect, useState } from "react"
import {
  AppFrame, AppFrameMain, AppFrameStatusLine, Badge, Banner, Button, Checkbox, EmptyState, Label, NativeSelect, NativeSelectOption,
  Separator, Spinner, StatusItem, TextField, ToggleGroup, ToggleGroupItem, ToggleRow, toast,
} from "@unicron/ui"
import { edit, iconDetail, type Contour, type Finding, type IconDetail, type Part, type Segment } from "../api"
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

  // Open on the worst finding: its part, segment and master.
  useEffect(() => {
    if (!d || sel.part) return
    const f = d.findings.find((x) => x.part) as Finding | undefined
    setSel({ part: f?.part || d.parts[0]?.id || null, ci: f?.ci ?? 0, si: f?.si ?? 0, side: null })
    if (f?.loc && (f.loc.wght !== wght || f.loc.FILL !== FILL) && MASTERS.includes(f.loc.wght)) { setW(f.loc.wght); setF(f.loc.FILL) }
  }, [d]) // eslint-disable-line react-hooks/exhaustive-deps

  const next = queue.find((i) => i.name !== name && !i.deferred)
  const change = async (body: Record<string, unknown>, msg?: string) => {
    try { const r = await edit(name, body); if (msg) toast(msg); await Promise.all([refresh(), load()]); return r }
    catch (e) { toast.error((e as Error).message) }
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
      else return
      e.preventDefault()
    }
    window.addEventListener("keydown", on)
    return () => window.removeEventListener("keydown", on)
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
        <StatusItem text="1 2 3 weights // A accept // N next" short="Keys: 1 2 3, A, N" />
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
                : <Button size="sm" disabled={d.status === "blocked"} disabledReason={d.status === "blocked" ? "Blocked icons can't be accepted. Fix the blocker, or leave the icon out of builds." : undefined} onClick={() => void accept()}>{next ? "Accept, next icon" : "Accept"}</Button>}
            </div>
            <div className="grid min-h-0 flex-1" style={{ gridTemplateColumns: "220px minmax(0,1fr) 340px" }}>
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
                  <ToggleGroup aria-label="Layers" variant="outline" multiple value={Object.entries(layers).filter(([, v]) => v).map(([k]) => k)} onValueChange={(v) => setLayers({ skeleton: v.includes("skeleton"), sides: v.includes("sides"), ref: v.includes("ref"), grid: v.includes("grid") })}>
                    <ToggleGroupItem value="skeleton" size="sm">Skeleton</ToggleGroupItem>
                    <ToggleGroupItem value="sides" size="sm">Sides</ToggleGroupItem>
                    <ToggleGroupItem value="ref" size="sm">Drawing</ToggleGroupItem>
                    <ToggleGroupItem value="grid" size="sm">Pixels</ToggleGroupItem>
                  </ToggleGroup>
                </div>
                <Canvas d={d} sel={sel} setSel={setSel} layers={layers} />
                <Findings d={d} onOpen={(f) => {
                  if (f.part) setSel({ part: f.part, ci: f.ci ?? 0, si: f.si ?? 0, side: null })
                  if (f.loc && MASTERS.includes(f.loc.wght)) { setW(f.loc.wght); setF(f.loc.FILL) }
                }} />
              </div>
              <div className="min-h-0 overflow-auto p-6">
                <Inspector d={d} part={part} sel={sel} wght={wght} FILL={FILL} scope={scope} setScope={setScope} change={change} />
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

function Canvas({ d, sel, setSel, layers }: { d: IconDetail; sel: Sel; setSel: (s: Sel) => void; layers: Layers }) {
  const part = d.parts.find((p) => p.id === sel.part)
  const showRef = layers.ref && d.ref
  return (
    <div className="glyph-stage mx-auto aspect-square w-full max-w-[560px] bg-surface-raised rule-box">
      <svg viewBox="-40 -40 1040 1040" role="img" aria-label={`${d.name} at wght ${d.loc.wght}, FILL ${d.loc.FILL}`}>
        {layers.grid && <g className="c-grid">{Array.from({ length: 25 }, (_, i) => <g key={i}><line className={i % 4 ? "" : "key"} x1={i * 40} y1={0} x2={i * 40} y2={960} /><line className={i % 4 ? "" : "key"} x1={0} y1={i * 40} x2={960} y2={i * 40} /></g>)}</g>}
        {showRef && <path className="c-ref" d={d.ref!.d} />}
        <path className={`c-ink ${showRef ? "dim" : ""}`} d={d.all_d} />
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
      </svg>
    </div>
  )
}

const sideWord = (c: Contour, side: "left" | "right" | "centre") =>
  side === "centre" ? "Centred" : c.closed ? (c.counter_side === side ? "Counter side" : "Outer side") : side === "left" ? "Left side" : "Right side"

function Findings({ d, onOpen }: { d: IconDetail; onOpen: (f: Finding) => void }) {
  if (!d.findings.length) return <p className="type-caption text-text-secondary">No findings. Every check passes at every master.</p>
  return (
    <div className="flex flex-col">
      <h2 className="type-overline text-text-label pb-2">Findings // {d.findings.length}</h2>
      {d.findings.map((f, i) => (
        <button key={i} type="button" onClick={() => onOpen(f)} className="flex items-start gap-3 py-2 text-left rule-t hover:bg-state-hover">
          <Badge tone={f.severity === "block" ? "critical" : "warning"}>{f.severity === "block" ? "Blocks" : "Warning"}</Badge>
          <span className="type-caption flex-1">{f.text}</span>
          {f.loc && <span className="type-meta text-text-label">wght {f.loc.wght}{f.loc.FILL ? " // FILL 1" : ""}</span>}
        </button>
      ))}
    </div>
  )
}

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

function Inspector({ d, part, sel, wght, FILL, scope, setScope, change }: {
  d: IconDetail; part?: Part; sel: Sel; wght: number; FILL: number; scope: "along" | "here"; setScope: (s: "along" | "here") => void
  change: (b: Record<string, unknown>, m?: string) => Promise<unknown>
}) {
  const [all, setAll] = useState(false)
  const [amt, setAmt] = useState<[number | null, number | null]>([null, null])
  const [ends, setEnds] = useState<[number | null, number | null]>([null, null])
  const [sib, setSib] = useState("")
  const c = part?.contours[sel.ci] ?? part?.contours[0]
  const s: Segment | undefined = c?.segments[sel.si] ?? c?.segments[0]
  useEffect(() => { setAmt([s?.left ?? null, s?.right ?? null]); setEnds([c?.ends?.start ?? null, c?.ends?.end ?? null]) }, [s?.left, s?.right, c?.ends?.start, c?.ends?.end])

  const head = <h2 className="type-overline text-text-label">Inspector // wght {wght}{FILL ? " // FILL 1" : ""}</h2>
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
            <ToggleGroupItem key={side} value={side} size="sm" onClick={() => pinTo(side)}>{side === "centre" ? "Centred" : `Hold ${sideWord(c, side).replace(" side", "").toLowerCase()}`}</ToggleGroupItem>
          ))}
        </ToggleGroup>
        <Label variant="choice" className="flex items-center gap-2"><Checkbox checked={all} onCheckedChange={(v) => setAll(!!v)} /> Every segment of this contour</Label>
        <p className="type-caption text-text-secondary">A pin is intent: which side holds carries along wght. The amount still follows the rule unless you set one below.</p>
      </div>

      <div className="flex flex-col gap-3">
        <h3 className="type-overline text-text-label">Exact amount at wght {wght}</h3>
        <div className="grid grid-cols-2 gap-3">
          <TextField type="number" label={c.closed ? (c.counter_side === "left" ? "Counter" : "Outer") : "Left"} value={amt[0]} step={0.5} onValueChange={(v) => setAmt([v, amt[1]])} />
          <TextField type="number" label={c.closed ? (c.counter_side === "right" ? "Counter" : "Outer") : "Right"} value={amt[1]} step={0.5} onValueChange={(v) => setAmt([amt[0], v])} />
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
            <TextField type="number" label="Start" value={ends[0]} step={1} onValueChange={(v) => setEnds([v, ends[1]])} />
            <TextField type="number" label="End" value={ends[1]} step={1} onValueChange={(v) => setEnds([ends[0], v])} />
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
