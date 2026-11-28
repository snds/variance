import { useEffect, useState } from "react"
import { Badge, Button, Spinner } from "@unicron/ui"
import { findingKey, suggest, type Finding, type Suggestion, type Suggestions } from "../api"

/** One row of the issue list: a finding numbered once, when the icon opened, and whether it has since been fixed. */
export interface Issue { n: number; f: Finding; fixed: boolean; key: string }

/** Number the issues: what was wrong when the icon opened keeps its number; new ones are added after. */
export function numberIssues(opened: Finding[], now: Finding[]): Issue[] {
  const nowBy = new Map(now.map((f) => [findingKey(f), f]))
  const out: Issue[] = opened.map((f, i) => {
    const k = findingKey(f)
    return { n: i + 1, f: nowBy.get(k) ?? f, fixed: !nowBy.has(k), key: k }
  })
  const seen = new Set(out.map((x) => x.key))
  for (const f of now) {
    const k = findingKey(f)
    if (!seen.has(k)) { out.push({ n: out.length + 1, f, fixed: false, key: k }); seen.add(k) }
  }
  return out
}

const TITLE: Record<string, string> = {
  compat: "Masters don't match", unsupported: "Cut can't be built", unclean: "Knockout doesn't cut cleanly", drift: "Doesn't match the drawing", thin: "Stroke too thin", counter: "Counter closes",
  gap: "Gap too tight", unsure: "Rule unsure", score: "Off from your drawing", "fill-detail": "Detail lost at FILL 1", stale: "Fix lost its part",
}
export const issueTitle = (f: Finding) => TITLE[f.code] ?? f.code
export const whereWord = (f: Finding) => (f.loc ? (f.loc.FILL ? "FILL 1" : `wght ${f.loc.wght}`) : "")

// The number a finding is about, in the unit a designer reads.
function num(code: string, v: number | null | undefined) {
  if (v == null) return "?"
  return code === "counter" || code === "score" ? `${Math.round(v * 100)}%` : `${v.toFixed(2)} px`
}

/** The result line under a fix: does it clear the issue, by how much, and what else it does. */
export function resultLine(code: string, s: Suggestion) {
  const parts: string[] = []
  const moved = s.before != null && s.after != null ? `${num(code, s.before)} → ${num(code, s.after)}` : ""
  // Any decision settles "rule unsure", so the words say that; the preview shows which looks right.
  parts.push(code === "unsure" ? "Settles it" : s.clears ? "Clears it" : "Helps, but doesn't clear it")
  if (moved) parts.push(moved)
  if (s.also_fixes) parts.push(`also fixes ${s.also_fixes} more`)
  parts.push(s.new.length ? `adds ${s.new.length} new: ${s.new[0].replace(/`/g, "")}` : "nothing new")
  return parts.join(" · ")
}

export function IssuesPanel({ name, version, issues, selKey, onSelect, onTry, apply, busy }: {
  name: string; version: string; issues: Issue[]; selKey: string | null
  onSelect: (i: Issue) => void; onTry: (edits: Record<string, unknown>[] | null) => void
  apply: (s: Suggestion) => void; busy: boolean
}) {
  const open = issues.filter((i) => !i.fixed)
  const sel = issues.find((i) => i.key === selKey)
  const [sug, setSug] = useState<Suggestions | null>(null)
  const [loading, setLoading] = useState(false)
  // Ask for fixes whenever the selected issue or the icon changes. Each fix comes back already tried.
  useEffect(() => {
    if (!sel || sel.fixed) { setSug(null); return }
    let live = true; setLoading(true)
    suggest(name, sel.f).then((r) => { if (live) setSug(r) }).catch(() => { if (live) setSug(null) }).finally(() => { if (live) setLoading(false) })
    return () => { live = false }
  }, [name, version, selKey]) // eslint-disable-line react-hooks/exhaustive-deps

  const best = sug?.fixes.findIndex((s) => s.clears && !s.new.length) ?? -1
  return (
    <div className="flex flex-col gap-3">
      <div className="flex items-baseline gap-3">
        <h2 className="type-heading">{open.length === 0 ? "No issues left" : `${open.length} issue${open.length > 1 ? "s" : ""}`}</h2>
        <div className="flex-1" />
        {issues.length > open.length && <span className="type-meta text-text-label">{issues.length - open.length} fixed</span>}
      </div>
      {issues.length === 0 && <p className="type-caption text-text-secondary">Every check passes at every master. Nothing to fix.</p>}
      {open.length === 0 && issues.length > 0 && (
        <p className="type-caption text-text-secondary">Every issue this icon opened with is fixed, and each fix is a setting on the source. Accept it to mark it reviewed (A).</p>
      )}
      {issues.map((i) => {
        const on = i.key === selKey && !i.fixed
        return (
          <div key={i.key} className={`flex flex-col gap-2 p-3 rounded-(--radius) rule-box ${on ? "bg-primary-soft" : ""}`}>
            <button type="button" aria-expanded={on} onClick={() => onSelect(i)} className="flex items-center gap-2 text-left" disabled={i.fixed}>
              <Badge tone={i.fixed ? "success" : i.f.severity === "block" ? "critical" : "warning"}>{i.n}</Badge>
              <span className={`type-ui-emphasis flex-1 ${i.fixed ? "text-text-label line-through" : ""}`}>{issueTitle(i.f)}</span>
              <span className="type-meta text-text-label">{i.fixed ? "Fixed" : whereWord(i.f)}</span>
            </button>
            {!i.fixed && <p className="type-caption text-text-secondary">{i.f.text.replace(/`/g, "")}</p>}
            {on && (
              <div className="flex flex-col gap-2">
                {loading && !sug && <span className="flex items-center gap-2 type-caption text-text-secondary"><Spinner /> Trying fixes…</span>}
                {sug && sug.fixes.length > 0 && <h3 className="type-overline text-text-label pt-1">Try a fix // hover to preview</h3>}
                {sug && i.f.code === "unsure" && sug.fixes.length > 0 && <p className="type-caption text-text-secondary">Any choice settles it. Hover each one to see which looks right at this weight.</p>}
                {sug?.fixes.map((s, k) => (
                  <div key={k} className="flex flex-col gap-1 p-3 rounded-(--radius) rule-box bg-surface-ground hover:bg-state-hover"
                    onMouseEnter={() => onTry(s.edits)} onMouseLeave={() => onTry(null)} onFocus={() => onTry(s.edits)} onBlur={() => onTry(null)}>
                    <div className="flex items-start gap-2">
                      <span className="type-ui flex-1">{s.label.replace(/`/g, "")}</span>
                      <Button size="sm" variant={k === best ? "default" : "secondary"} disabled={busy} onClick={() => apply(s)}>Apply</Button>
                    </div>
                    <span className={`type-caption ${s.clears && !s.new.length ? "text-success-foreground" : "text-text-secondary"}`}>{resultLine(i.f.code, s)}</span>
                  </div>
                ))}
                {sug?.none && <p className="type-caption text-text-body p-3 rule-box rounded-(--radius)">{sug.none}</p>}
              </div>
            )}
          </div>
        )
      })}
    </div>
  )
}
