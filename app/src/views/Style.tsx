import { useState } from "react"
import {
  AppFrameColumn, AppFramePageHead, Badge, Button, ConfirmDialog, Table, TableBody, TableCell, TableHead, TableHeader, TableRow, Tile, toast,
} from "@unicron/ui"
import { api } from "../api"
import { Glyph, Section } from "../parts/common"
import { useStore } from "../store"
import { useGlyphs } from "./Library"

const CARDS = [
  { key: "pen", title: "Pen", line: "Every stroke grows evenly on both sides, like a pen of a new width. Simple and predictable." },
  { key: "anchored", title: "Anchored", line: "Closed shapes keep their counters open: the outside grows, the inside holds. Closer to how Material Symbols behaves." },
] as const

// 3A + 7A: the set's rule (the global tier) and how each kind of edge moves (the semantic tier).
export function StyleView() {
  const { state, refresh } = useStore()
  const style = state?.set?.style ?? "anchored"
  const [ask, setAsk] = useState<string | null>(null)
  const sample = (state?.icons ?? []).slice(0, 4).map((i) => i.name)
  const g100 = useGlyphs({ wght: 100, FILL: 0 }, state), g400 = useGlyphs({ wght: 400, FILL: 0 }, state), g700 = useGlyphs({ wght: 700, FILL: 0 }, state)
  const change = async (s: string) => {
    await api("/api/style", { style: s }); await refresh()
    toast(`Style is now ${s === "pen" ? "Pen" : "Anchored"}. Every icon regenerated; manual settings kept.`)
  }
  return (
    <AppFrameColumn aria-label="Style">
      <AppFramePageHead title="Style" meta="The set's house rule. Changing it regenerates every icon and keeps your manual settings." metaPosition="below" />
      <div className="flex flex-col gap-12 pb-12">
        <Section title="Choose a style">
          <div className="grid gap-4" style={{ gridTemplateColumns: "repeat(auto-fill, minmax(260px, 1fr))" }}>
            {CARDS.map((c) => (
              <Tile key={c.key} selected={style === c.key} edge={style === c.key ? "primary" : "none"} onClick={() => style !== c.key && setAsk(c.key)} aria-label={`${c.title} style${style === c.key ? ", in use" : ""}`}>
                <div className="flex flex-col gap-3">
                  <div className="flex items-center gap-2"><span className="type-subtitle">{c.title}</span>{style === c.key && <Badge tone="success">In use</Badge>}</div>
                  <p className="type-caption text-text-secondary">{c.line}</p>
                  {style === c.key && sample.length > 0 && (
                    <div className="flex flex-col gap-2 pt-2">
                      {[g100, g400, g700].map((g, k) => (
                        <div key={k} className="flex items-center gap-3"><span className="type-meta text-text-label w-16">wght {[100, 400, 700][k]}</span>{sample.map((n) => <Glyph key={n} d={g?.[n]} size={28} />)}</div>
                      ))}
                    </div>
                  )}
                </div>
              </Tile>
            ))}
            <Tile edge="none" aria-disabled onClick={() => toast("Learn from my set is planned. It needs a second drawing of the set (a bold, a filled) to learn the rule from the pair.")}>
              <div className="flex flex-col gap-3 opacity-50">
                <div className="flex items-center gap-2"><span className="type-subtitle">Learn from my set</span><Badge tone="neutral">Planned</Badge></div>
                <p className="type-caption text-text-secondary">Import a second weight of your set and Variance learns the rule from the pair.</p>
              </div>
            </Tile>
          </div>
        </Section>

        <Section title="Contexts // how each kind of edge moves">
          <Table label="Contexts">
            <TableHeader><TableRow><TableHead>Context</TableHead><TableHead>wght 100</TableHead><TableHead>wght 400</TableHead><TableHead>wght 700</TableHead><TableHead>Set by</TableHead></TableRow></TableHeader>
            <TableBody>
              {style === "anchored" ? (
                <>
                  <Row c="Closed stroke, counter side" v={["holds", "as drawn", "holds"]} by="Context" />
                  <Row c="Closed stroke, outer side" v={["moves in", "as drawn", "moves out"]} by="Context" />
                  <Row c="Lone stroke, both sides" v={["centred", "as drawn", "centred"]} by="Context" />
                </>
              ) : <Row c="Every stroke, both sides" v={["centred", "as drawn", "centred"]} by="Style" />}
              <Row c="Stroke width, times the drawn width" v={["0.34", "1.00", "1.66"]} by="Placeholder" />
              <Row c="Dot or solid" v={["shrinks by half", "as drawn", "grows by half"]} by="Style" />
            </TableBody>
          </Table>
          <p className="type-caption text-text-label">Widths are placeholders, not Material's numbers; those are not public. The learned anchor rule from the research plugs in here next.</p>
        </Section>

        <Section title="Teach the rule">
          <div className="flex flex-wrap items-center gap-4">
            <Button variant="secondary" disabled disabledReason="Retraining from your fixes is planned. Until then, fixes stay on each icon as Manual settings.">Preview retraining</Button>
          </div>
        </Section>
      </div>
      <ConfirmDialog
        open={!!ask} onOpenChange={(o) => { if (!o) setAsk(null) }}
        title={`Switch to ${ask === "pen" ? "Pen" : "Anchored"}?`}
        description={`Every one of the ${state?.icons?.length ?? 0} icons regenerates with the new rule. Manual settings are kept, and you can switch back.`}
        confirmLabel="Switch style" onConfirm={async () => { if (ask) await change(ask); setAsk(null) }}
      />
    </AppFrameColumn>
  )
}

function Row({ c, v, by }: { c: string; v: string[]; by: string }) {
  return (
    <TableRow>
      <TableCell>{c}</TableCell>{v.map((x, i) => <TableCell key={i} className="text-text-secondary">{x}</TableCell>)}
      <TableCell><Badge tone="neutral">{by}</Badge></TableCell>
    </TableRow>
  )
}
