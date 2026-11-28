import { useEffect, useState } from "react"
import { AppFrameColumn, AppFramePageHead, Badge, Button, EmptyState, Spinner, Switch, Label, Toggle } from "@unicron/ui"
import { AxisSlider, pad4, Section } from "../parts/common"
import { go } from "../route"
import { useStore } from "../store"

// 8A + 8B: a specimen, not a workbench. Drawn by the browser from the exported font file.
export function ProofView() {
  const { state } = useStore()
  const lb = state?.last_build
  const [wght, setW] = useState(400)
  const [filled, setFilled] = useState(false)
  const [compare, setCompare] = useState(false)
  const [font, setFont] = useState<"loading" | "ready" | "error">("loading")

  useEffect(() => {
    if (!lb) return
    setFont("loading")
    const ff = new FontFace(`VarianceProof${lb.number}`, `url(/builds/${encodeURI(lb.file)}?v=${lb.sha256.slice(0, 8)})`)
    ff.load().then((f) => { document.fonts.add(f); setFont("ready") }).catch(() => setFont("error"))
  }, [lb?.sha256]) // eslint-disable-line react-hooks/exhaustive-deps

  const scrub = () => {
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) return
    let t0 = 0
    const step = (t: number) => {
      t0 ||= t; const k = ((t - t0) / 2400) % 1
      setW(Math.round(100 + 600 * (0.5 - 0.5 * Math.cos(k * 2 * Math.PI))))
      if (t - t0 < 4800) requestAnimationFrame(step)
    }
    requestAnimationFrame(step)
  }

  if (!lb) {
    return (
      <AppFrameColumn aria-label="Proof">
        <AppFramePageHead title="Proof" />
        <EmptyState overline="No build yet" title="Build the font to proof it" body="Proof uses the real exported font, so what you see here is what ships." actionLabel="Go to Export" onAction={() => go("/export")} />
      </AppFrameColumn>
    )
  }
  const names = Object.keys(lb.codepoints || {})
  const changed = new Set([...(lb.changelog.changed || []), ...(lb.changelog.added || [])])
  const rows = compare ? names.filter((n) => changed.has(n)) : names
  const fs = { fontFamily: `VarianceProof${lb.number}`, fontVariationSettings: `'wght' ${wght}, 'FILL' ${filled ? 1 : 0}`, fontFeatureSettings: "'liga'" }
  const G = ({ n, px }: { n: string; px: number }) => <span style={{ ...fs, fontSize: px, lineHeight: 1 }} aria-label={n}>{n}</span>
  return (
    <AppFrameColumn aria-label="Proof">
      <AppFramePageHead
        title="Proof" metaPosition="below"
        meta={compare ? `Build ${pad4(lb.number)} // ${changed.size} changed since the last build` : `Build ${pad4(lb.number)} // ${lb.icons} icons // ${lb.sha256.slice(0, 12)}`}
        actions={<><Toggle pressed={compare} onPressedChange={setCompare} aria-label="Compare with the last build">Compare with last build</Toggle><Button onClick={() => go("/export")}>Export</Button></>}
      />
      <div className="flex flex-col gap-12 pb-12">
        <div className="flex flex-wrap items-center gap-x-8 gap-y-3 rule-b pb-4">
          <AxisSlider label="wght" value={wght} min={100} max={700} onChange={setW} />
          <div className="flex items-center gap-2"><Switch id="proof-fill" checked={filled} onCheckedChange={setFilled} /><Label variant="choice" htmlFor="proof-fill">Filled</Label></div>
          <Button variant="secondary" size="sm" onClick={scrub}>Scrub 100 → 700</Button>
          <div className="flex-1" />
          <span className="type-caption text-text-label">{font === "loading" ? <span className="flex items-center gap-2"><Spinner /> Loading the font</span> : font === "error" ? "The font file didn't load. Build again on Export." : "Rendered by the browser from the exported file, at real pixel sizes"}</span>
        </div>

        {compare && rows.length === 0 && <EmptyState size="sm" title="Nothing changed since the last build" body={lb.same_as_last ? `Build ${pad4(lb.number)} is byte for byte the same as the one before.` : "No icon's drawing changed; only the set around them did."} />}
        {rows.length > 0 && (
          <Section title="Size waterfall">
            <div className="flex flex-col">
              {rows.slice(0, 40).map((n) => (
                <div key={n} className="flex items-center gap-8 py-3 rule-b">
                  <span className="type-meta text-text-label w-32 truncate">{n}</span>
                  {[16, 20, 24, 32, 40].map((px) => <G key={px} n={n} px={px} />)}
                  <div className="flex-1" />
                  {compare && changed.has(n) && <Badge tone="warning">{lb.changelog.added.includes(n) ? "New" : "Changed"}</Badge>}
                </div>
              ))}
            </div>
          </Section>
        )}

        <Section title="In context // light and dark">
          <div className="grid gap-6" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))" }}>
            {(["light", "dark"] as const).map((g) => (
              <div key={g} className={`${g} flex flex-col gap-3 bg-surface-ground text-text-body rule-box p-6`}>
                <p className="type-ui flex items-center gap-2"><G n={names[0]} px={16} /> Your files are private</p>
                <p className="type-body flex items-center gap-2"><G n={names[1] ?? names[0]} px={20} /> Saved to favourites</p>
                <p className="type-body">Open <G n={names[2] ?? names[0]} px={20} /> settings, then choose <G n={names[3] ?? names[0]} px={20} /> to continue.</p>
                <span className="type-caption text-text-label">{g === "light" ? "Stone (light) ground" : "Graphite (dark) ground"} // typing an icon's name draws it</span>
              </div>
            ))}
          </div>
        </Section>

        <Section title="The set">
          <div className="grid gap-2" style={{ gridTemplateColumns: "repeat(auto-fill, minmax(72px, 1fr))" }}>
            {names.map((n) => <div key={n} className="flex flex-col items-center gap-2 py-3" title={n}><G n={n} px={32} /><span className="type-meta text-text-label truncate max-w-full">{n}</span></div>)}
          </div>
        </Section>
      </div>
    </AppFrameColumn>
  )
}
