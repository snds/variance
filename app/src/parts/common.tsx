import { useId, type ReactNode } from "react"
import { Badge, type BadgeTone } from "@unicron/ui"
import type { Status } from "../api"

// The six statuses (Figma Flow map → "Icon status"). Colour always comes with the word.
export const STATUS: Record<Status, { word: string; tone: BadgeTone; why: string }> = {
  blocked: { word: "Blocked", tone: "critical", why: "A gate failed; the font can't build with it." },
  stale: { word: "Stale", tone: "warning", why: "The source changed under a fix." },
  review: { word: "Needs review", tone: "warning", why: "A warning, or the rule is unsure." },
  good: { word: "Looks good", tone: "neutral", why: "Gates pass, rule confident." },
  reviewed: { word: "Reviewed", tone: "success", why: "A designer accepted it." },
}
export const STATUS_ORDER: Status[] = ["blocked", "stale", "review", "good", "reviewed"]

export function StatusBadge({ status }: { status: Status }) {
  return <Badge tone={STATUS[status].tone}>{STATUS[status].word}</Badge>
}

/** An icon drawn from its outline path, in the 960-unit em box. */
export function Glyph({ d, size = 48, label }: { d?: string; size?: number; label?: string }) {
  return (
    <svg viewBox="0 0 960 960" width={size} height={size} role={label ? "img" : undefined} aria-label={label} aria-hidden={label ? undefined : true} className="block shrink-0">
      <path d={d || ""} fill="currentColor" fillRule="nonzero" />
    </svg>
  )
}

/** An axis control. Unicron has no slider yet, so this is a native range on the system's roles. */
export function AxisSlider({ label, value, min, max, step = 1, onChange, unit, width = 200 }: {
  label: string; value: number; min: number; max: number; step?: number; onChange: (v: number) => void; unit?: string; width?: number
}) {
  const id = useId()
  return (
    <div className="flex items-center gap-3">
      <label htmlFor={id} className="type-overline text-text-label">{label}</label>
      <input id={id} type="range" className="axis-range" style={{ width }} min={min} max={max} step={step} value={value} onChange={(e) => onChange(Number(e.target.value))} />
      <span className="type-meta text-text-body tabular-nums w-10">{value}{unit}</span>
    </div>
  )
}

/** A page section: a mono overline and its content, 16 inside, 32 between sections. */
export function Section({ title, children, action }: { title: string; children: ReactNode; action?: ReactNode }) {
  return (
    <section className="flex flex-col gap-4">
      <div className="flex items-baseline gap-4"><h2 className="type-overline text-text-label">{title}</h2><div className="flex-1" />{action}</div>
      {children}
    </section>
  )
}

export const pad4 = (n: number) => String(n).padStart(4, "0")
export const pct = (x: number | null | undefined) => (x == null ? "—" : `${Math.round(x * 100)}%`)
