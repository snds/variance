import { useEffect, useRef, useState } from "react"
import {
  AppFrame, AppFrameMain, AppFrameStatusLine, Badge, Banner, Button, Icon, Metric, Spinner, ToggleGroup, ToggleGroupItem, toast,
} from "@unicron/ui"
import { edit, type FitResult } from "../api"
import { pct } from "../parts/common"
import { go } from "../route"
import { useStore } from "../store"
import { useIcon } from "./Editor"

const MASTERS = [100, 400, 700]

/** 6D–6F: draw one master by hand once; Variance turns it into settings on the source. */
export function FitView({ name }: { name: string }) {
  const { state, refresh } = useStore()
  const [wght, setW] = useState(700)
  const { d, load } = useIcon(name, wght, 0)
  const [fit, setFit] = useState<FitResult | null>(null)
  const [busy, setBusy] = useState(false)
  const [over, setOver] = useState(false)
  const input = useRef<HTMLInputElement>(null)
  const has = !!d?.refs.includes(wght)
  const target = state?.set?.thresholds?.ref_score ?? 0.95

  // Run the fit as a preview as soon as there is a drawing. Nothing is written until Accept.
  useEffect(() => {
    setFit(null)
    if (!has) return
    setBusy(true)
    edit<FitResult>(name, { action: "fit", wght }).then(setFit).catch((e) => toast.error((e as Error).message)).finally(() => setBusy(false))
  }, [has, wght, name, d?.ref?.d])

  const addDrawing = async (f?: File) => {
    if (!f) return
    if (!/\.svg$/i.test(f.name)) { toast.error("That isn't an SVG file."); return }
    await edit(name, { action: "reference", wght, svg: await f.text() }); await load()
  }
  const copyMaster = () => {
    if (!d) return
    const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 960" width="24" height="24"><path d="${d.all_d}"/></svg>\n`
    const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([svg], { type: "image/svg+xml" })); a.download = `${name}@wght=${wght}.svg`; a.click()
  }
  const accept = async () => {
    await edit(name, { action: "fit", wght, apply: true }); await refresh()
    toast(`Fit accepted as settings on ${name}`); go(`/icon/${name}`)
  }

  const back = { label: `Editor // ${name}`, onBack: () => go(`/icon/${name}`) }
  const after = fit?.after ?? null
  const partial = fit && after != null && after < target
  return (
    <AppFrame>
      <AppFrameStatusLine back={back} crumbs={[{ label: state?.set?.name ?? "Set", href: "#/library" }, { label: name, href: `#/icon/${name}` }, { label: "Fit to a drawing" }]} />
      <AppFrameMain>
        <div className="flex flex-col gap-6 overflow-auto p-6">
          <div className="flex flex-wrap items-center gap-4">
            <h1 className="type-title">Fit to a drawing</h1>
            <span className="type-meta text-text-label">{name} // wght {wght}</span>
            <ToggleGroup aria-label="Master to fit" value={[String(wght)]} onValueChange={(v) => v[0] && setW(Number(v[0]))}>
              {MASTERS.map((w) => <ToggleGroupItem key={w} value={String(w)} size="sm">wght {w}{d?.refs.includes(w) ? " •" : ""}</ToggleGroupItem>)}
            </ToggleGroup>
            <div className="flex-1" />
            <Button variant="secondary" onClick={() => go(`/icon/${name}`)}>Cancel</Button>
            {has && <Button disabled={!fit || busy || !fit.sides && !fit.ends} disabledReason={fit && !fit.sides && !fit.ends ? "The fit found nothing to change." : undefined} onClick={() => void accept()}>{partial ? "Accept what fits" : "Accept fit"}</Button>}
          </div>

          {!d ? <div className="flex items-center gap-3 type-ui text-text-secondary"><Spinner /> Opening {name}…</div> : !has ? (
            // 6D: no drawing yet. Teach the one rule (same grid, same weight) and offer a head start.
            <div
              onDragOver={(e) => { e.preventDefault(); setOver(true) }} onDragLeave={() => setOver(false)}
              onDrop={(e) => { e.preventDefault(); setOver(false); void addDrawing(e.dataTransfer.files[0]) }}
              className={`flex flex-col items-center gap-4 px-6 py-20 text-center border border-dashed ${over ? "border-text-body bg-primary-soft" : "border-line-rule"}`}
            >
              <Icon name="upload" size={32} />
              <p className="type-subtitle">Drop an SVG of {name} drawn at weight {wght}</p>
              <p className="type-caption text-text-secondary max-w-prose">Draw it on the same 24 px grid. Variance turns your drawing into settings on the source; it never keeps it as a second drawing. The file stays as a reference for scoring.</p>
              <div className="flex gap-2">
                <Button variant="secondary" onClick={() => input.current?.click()}>Choose file</Button>
                <Button variant="ghost" onClick={copyMaster}>Save {name} at {wght} to draw over</Button>
              </div>
              <input ref={input} type="file" accept=".svg" hidden onChange={(e) => { void addDrawing(e.target.files?.[0]); e.target.value = "" }} />
            </div>
          ) : (
            <>
              {/* 6E/6F: three panes answer three questions in order. */}
              <div className="grid gap-6" style={{ gridTemplateColumns: "repeat(3, minmax(0, 1fr))" }}>
                <Pane label="Your drawing"><path className="c-ink" d={d.ref?.d} /></Pane>
                <Pane label="Variance after the fit" chip={fit ? (partial ? <Badge tone="warning">Partly matches</Badge> : <Badge tone="success">Matches</Badge>) : undefined}>
                  <path className="c-ink" d={fit?.after_d || d.all_d} />
                </Pane>
                <Pane label="Difference" legend>
                  <path className="c-only-yours" d={d.ref?.d} />
                  <path className="c-only-ours" d={fit?.after_d || d.all_d} style={{ mixBlendMode: "multiply", opacity: 0.6 }} />
                </Pane>
              </div>
              <div className="flex flex-wrap items-center gap-12 rule-box px-6 py-4">
                <Metric label="Before the fit" value={pct(fit?.before)} />
                <Metric label="After the fit" value={busy ? "…" : pct(after)} tone={partial ? "down" : "up"} />
                <div className="flex flex-1 flex-col gap-1">
                  <span className="type-ui-emphasis">Edges within 0.25 px of your drawing</span>
                  <span className="type-caption text-text-secondary">
                    {busy ? "Fitting…" : !fit ? "" : !fit.sides && !fit.ends ? "The source already matches as well as settings can." :
                      `Accept writes ${fit.sides} side setting${fit.sides === 1 ? "" : "s"} and ${fit.ends} end setting${fit.ends === 1 ? "" : "s"} as Manual settings at wght ${wght}. Which side holds carries along weight.`}
                  </span>
                </div>
              </div>
              {partial && <Banner tone="warning" title="Some of your drawing can't be made with settings" body={`${pct(after)} of edges match; the target is ${pct(target)}. Where your drawing changes a part's shape (a slot for a dot, an angled end), settings can't follow. Change the source file and re-import for those, then fit again.`} />}
              <div className="flex gap-2">
                <Button variant="ghost" size="sm" onClick={() => input.current?.click()}>Replace drawing</Button>
                <input ref={input} type="file" accept=".svg" hidden onChange={(e) => { void addDrawing(e.target.files?.[0]); e.target.value = "" }} />
              </div>
            </>
          )}
        </div>
      </AppFrameMain>
    </AppFrame>
  )
}

function Pane({ label, chip, legend, children }: { label: string; chip?: React.ReactNode; legend?: boolean; children: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-3">
      <div className="flex items-center gap-2"><span className="type-overline text-text-label">{label}</span><div className="flex-1" />{chip}</div>
      <div className="glyph-stage aspect-square bg-surface-raised rule-box"><svg viewBox="-40 -40 1040 1040" aria-hidden>{children}</svg></div>
      {legend && <div className="flex gap-4 type-caption text-text-secondary"><span className="flex items-center gap-2"><span className="size-3 bg-info" /> Only yours</span><span className="flex items-center gap-2"><span className="size-3 bg-critical-text" /> Only ours</span><span>Both: dark</span></div>}
    </div>
  )
}
