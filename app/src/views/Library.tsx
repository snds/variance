import { useEffect, useRef, useState } from "react"
import { AppFrameColumn, AppFramePageHead, Button, EmptyState, FilterChip, FilterChipGroup, Skeleton, Tile } from "@unicron/ui"
import { glyphs, type Loc, type Status } from "../api"
import { AxisSlider, Glyph, STATUS, STATUS_ORDER, StatusBadge } from "../parts/common"
import { go, href } from "../route"
import { useStore } from "../store"

/** Glyph outlines for the whole set at one location, newest request wins. */
export function useGlyphs(loc: Loc, key: unknown) {
  const [g, setG] = useState<Record<string, string> | null>(null)
  const seq = useRef(0)
  useEffect(() => {
    const id = ++seq.current
    const t = setTimeout(() => { glyphs(loc).then((r) => { if (id === seq.current) setG(r) }).catch(() => {}) }, 16)
    return () => clearTimeout(t)
  }, [loc.wght, loc.FILL, key]) // eslint-disable-line react-hooks/exhaustive-deps
  return g
}

export function LibraryView() {
  const { state, queue } = useStore()
  const [loc, setLoc] = useState<Loc>({ wght: 400, FILL: 0 })
  const [filter, setFilter] = useState<Status | "">("")
  const icons = state?.icons ?? []
  const g = useGlyphs(loc, state)
  const c = state?.counts ?? {}

  if (!icons.length) {
    return (
      <AppFrameColumn aria-label="Library">
        <AppFramePageHead title="Library" />
        <EmptyState overline="Empty set" title="No icons yet" body="Import SVGs drawn with live strokes, from Figma, Illustrator or by hand. Outlined files work too; they import as fitted solids." actionLabel="Import SVGs" onAction={() => go("/import")} />
      </AppFrameColumn>
    )
  }
  const shown = icons.filter((i) => !filter || i.status === filter)
  const open = queue.filter((i) => !i.deferred).length
  const blocked = c.blocked ?? 0
  const meta = [`${icons.length} icons`, blocked ? `${blocked} block${blocked === 1 ? "s" : ""} export` : null, open ? `${open} to review` : "nothing to review"].filter(Boolean).join(" // ")
  return (
    <AppFrameColumn aria-label="Library">
      <AppFramePageHead
        title="Library" meta={meta} metaPosition="below"
        actions={<><Button variant="secondary" render={<a href={href("/import")} />}>Import</Button>{open > 0 && <Button render={<a href={href("/queue")} />}>Review {open}</Button>}</>}
      />
      <div className="flex flex-col gap-6 pb-12">
        <div className="flex flex-wrap items-center gap-x-8 gap-y-3 rule-b pb-4">
          <AxisSlider label="wght" value={loc.wght} min={100} max={700} onChange={(w) => setLoc({ ...loc, wght: w })} />
          <AxisSlider label="FILL" value={loc.FILL} min={0} max={1} step={0.05} width={120} onChange={(f) => setLoc({ ...loc, FILL: f })} />
          <span className="type-caption text-text-label">{state?.set?.next_axes.join(" and ")} next</span>
          <div className="flex-1" />
          <FilterChipGroup label="Status" value={filter || null} onValueChange={(v) => setFilter((v || "") as Status | "")}>
            {STATUS_ORDER.filter((s) => c[s]).map((s) => <FilterChip key={s} value={s} count={c[s]}>{STATUS[s].word}</FilterChip>)}
          </FilterChipGroup>
        </div>
        {shown.length === 0 ? (
          <EmptyState size="sm" title={`No icons are ${STATUS[filter as Status]?.word.toLowerCase()}`} body="Clear the filter to see the whole set." actionLabel="Show all" onAction={() => setFilter("")} />
        ) : (
          <div className="grid gap-4" style={{ gridTemplateColumns: "repeat(auto-fill, minmax(132px, 1fr))" }}>
            {shown.map((i) => (
              <Tile key={i.name} edge="none" href={href(`/icon/${i.name}`)} aria-label={`${i.name}, ${STATUS[i.status].word}`}>
                <div className="flex flex-col gap-3">
                  <div className="flex h-16 items-center justify-center text-text-body">
                    {g ? <Glyph d={g[i.name]} size={56} /> : <Skeleton className="size-14" />}
                  </div>
                  <div className="flex flex-col items-start gap-2">
                    <span className="type-ui truncate max-w-full">{i.name}</span>
                    <StatusBadge status={i.status} />
                  </div>
                </div>
              </Tile>
            ))}
          </div>
        )}
      </div>
    </AppFrameColumn>
  )
}
