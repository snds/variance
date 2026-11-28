// The app talks to `python -m variance serve` (variance/server.py). Same origin in production;
// Vite proxies /api and /builds in development.

export type Status = "blocked" | "review" | "good" | "reviewed" | "stale"
export type Severity = "block" | "warn"
export interface Loc { wght: number; FILL: number }
export interface Finding {
  severity: Severity; code: string; text: string
  part?: string | null; loc?: Loc | null; ci?: number | null; si?: number | null; control?: string | null
  /** The spot on the glyph, in em units (960 box, y down). */
  where?: [number, number] | null
  /** The measured number (px, or a ratio for counter and score) and the limit it fails. */
  value?: number; limit?: number; other?: string
}
/** One fix Variance tried for a finding, and what it did. Nothing is saved until it's applied. */
export interface Suggestion {
  label: string; edits: Record<string, unknown>[]; clears: boolean; new: string[]; also_fixes: number
  before: number | null; after: number | null; issues_after: number
}
export interface Suggestions { fixes: Suggestion[]; none: string | null; issues_before?: number }
export interface Preview { all_d: string; findings: Finding[]; before: number; after: number }
export interface IconSummary {
  name: string; status: Status; risk: number; reasons: string[]; findings: Finding[]; cp: string
  deferred: boolean; excluded: boolean
}
export interface Build {
  number: number; sha256: string; bytes: number; file: string; icons: number; family: string
  excluded: { name: string; why: string[] }[]
  changelog: { added: string[]; changed: string[]; removed: string[] }
  same_as_last: boolean; codepoints: Record<string, string>; ok?: boolean; error?: string
}
export interface SetRef { root: string; name: string; icons: number }
export interface AppState {
  home: string | null; sets: SetRef[]; missing?: string
  set: null | {
    name: string; style: "pen" | "anchored"; styles: Record<string, string>; root: string
    reasons: Record<string, string>; next_axes: string[]; thresholds: Record<string, number>
  }
  counts?: Partial<Record<Status, number>>; icons?: IconSummary[]; last_build?: Build | null
}
export interface Segment {
  si: number; d: string; left?: number; right?: number; tier?: "Style" | "Context" | "Manual"; why?: string
  hold?: string; by?: string; left_d?: string; right_d?: string; pinned?: Record<string, string>; amounts?: string[]
}
export interface Contour {
  ci: number; closed: boolean; dot: boolean; segments: Segment[]; counter_side?: "left" | "right"
  ends?: { start: number; end: number; tier: string; why: string }
}
export interface Part {
  id: string; kind: "stroke" | "solid"; role: Record<string, unknown>; width?: number; cap?: string; join?: string
  contours: Contour[]; width_here: number | null
}
export interface IconDetail extends IconSummary {
  loc: Loc; parts: Part[]; outline: { d: string; role: string; part: string }[]; all_d: string
  refs: number[]; ref: null | { wght: number; d: string; score: number | null }; siblings: string[]; source_url: string
}
export interface ImportRow {
  name: string; file: string; result: "exact" | "guesses" | "fitted" | "merged" | "failed"
  notes: { kind: string; text: string }[]; parts?: number
}
export interface PreviewRow {
  name: string; file: string; result: "new" | "merge" | "failed"; notes: { kind: string; text: string }[]
  parts: { part: string; outcome: "same" | "restyled" | "moved" | "stale" | "removed" | "added"; settings: number; lost?: number }[]
}
export interface FitResult { before: number | null; after: number | null; sides: number; ends: number; after_d: string; applied?: boolean; error?: string }

export class ApiError extends Error {
  constructor(message: string, public status: number, public field?: string) { super(message) }
}

export async function api<T>(path: string, body?: unknown): Promise<T> {
  let r: Response
  try {
    r = await fetch(path, body === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) })
  } catch {
    throw new ApiError("Variance isn't running. Start it again with `python -m variance serve`.", 0)
  }
  const j = await r.json().catch(() => ({}))
  if (!r.ok || (j && j.error)) throw new ApiError(j.error || `Request failed (${r.status})`, r.status, j.field)
  return j as T
}

export const glyphs = (loc: Loc) => api<Record<string, string>>(`/api/glyphs?wght=${loc.wght}&FILL=${loc.FILL}`)
export const iconDetail = (name: string, loc: Loc) => api<IconDetail>(`/api/icon/${name}?wght=${loc.wght}&FILL=${loc.FILL}`)
export const edit = <T = { ok: boolean }>(name: string, body: Record<string, unknown>) => api<T>(`/api/icon/${name}/edit`, body)

export async function readSvgFiles(files: File[]) {
  const svgs = files.filter((f) => /\.svg$/i.test(f.name))
  return Promise.all(svgs.map(async (f) => ({ name: f.name, text: await f.text() })))
}

export const suggest = (name: string, finding: Finding) => api<Suggestions>(`/api/icon/${name}/suggest`, { finding })
export const preview = (name: string, edits: Record<string, unknown>[], loc: Loc) =>
  api<Preview>(`/api/icon/${name}/preview`, { edits, ...loc })

/** Identity of a finding across reloads: same kind, same place. Mirrors variance/suggest.py `key`. */
export const findingKey = (f: Finding) =>
  [f.code, f.part ?? "", f.other ?? "", f.ci ?? "", f.code === "thin" ? f.si ?? "" : "", f.loc ? `${f.loc.wght}/${f.loc.FILL}` : ""].join("|")
