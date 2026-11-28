import { useRef, useState } from "react"
import {
  AppFrameColumn, AppFramePageHead, Badge, Banner, Button, Dialog, DialogAction, DialogActions, DialogBody, DialogContent,
  DialogDescription, DialogHeader, DialogTitle, Icon, Progress, Table, TableBody, TableCell, TableHead, TableHeader, TableRow, type BadgeTone,
} from "@unicron/ui"
import { api, readSvgFiles, type ImportRow, type PreviewRow } from "../api"
import { Section } from "../parts/common"
import { href } from "../route"
import { useStore } from "../store"

type Files = { name: string; text: string }[]
const RESULT: Record<ImportRow["result"], { word: string; tone: BadgeTone }> = {
  exact: { word: "Exact", tone: "success" },
  guesses: { word: "Guessed names", tone: "warning" },
  fitted: { word: "Fitted from outlines", tone: "warning" },
  merged: { word: "Merged", tone: "neutral" },
  failed: { word: "Failed", tone: "critical" },
}
const OUTCOME: Record<PreviewRow["parts"][number]["outcome"], { word: string; tone: BadgeTone; line: (n: number, lost?: number) => string }> = {
  same: { word: "Kept", tone: "success", line: (n) => `Same shape${n ? ` // ${n} setting${n > 1 ? "s" : ""} kept` : ""}` },
  restyled: { word: "Kept", tone: "success", line: (n) => `Same path, new stroke or cap${n ? ` // ${n} setting${n > 1 ? "s" : ""} kept` : ""}` },
  moved: { word: "Kept", tone: "success", line: (n) => `Redrawn // ${n} setting${n === 1 ? "" : "s"} kept on the new shape` },
  stale: { word: "Will be stale", tone: "warning", line: (n, lost) => `${lost ?? n} fix${(lost ?? n) === 1 ? "" : "es"} can't find ${(lost ?? n) === 1 ? "its" : "their"} segment` },
  removed: { word: "Removed", tone: "neutral", line: () => "Not in the new file // had no settings" },
  added: { word: "New", tone: "neutral", line: () => "New in this file" },
}

export function ImportView() {
  const { state, refresh } = useStore()
  const [busy, setBusy] = useState<{ done: number; total: number } | null>(null)
  const [report, setReport] = useState<ImportRow[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [over, setOver] = useState(false)
  const [review, setReview] = useState<{ files: Files; rows: PreviewRow[] } | null>(null)
  const input = useRef<HTMLInputElement>(null)

  const run = async (files: Files) => {
    setReview(null); setError(null); setReport(null)
    const rows: ImportRow[] = []
    setBusy({ done: 0, total: files.length })
    try {
      // In small batches, so the count moves on a big drop.
      for (let i = 0; i < files.length; i += 8) {
        const r = await api<{ rows: ImportRow[] }>("/api/import", { files: files.slice(i, i + 8) })
        rows.push(...r.rows); setBusy({ done: rows.length, total: files.length })
      }
      setReport(rows); await refresh()
    } catch (e) { setError((e as Error).message); if (rows.length) setReport(rows) }
    finally { setBusy(null) }
  }
  const take = async (list: File[]) => {
    const files = await readSvgFiles(list)
    if (!files.length) { setError("None of those were SVG files. Variance imports .svg only."); return }
    // 10A: re-importing changes settings, so show what happens to each part first.
    const p = await api<{ rows: PreviewRow[] }>("/api/import/preview", { files }).catch(() => null)
    const merges = p?.rows.filter((r) => r.result === "merge" && r.parts.some((x) => x.settings > 0 || x.outcome !== "same")) ?? []
    if (merges.length) setReview({ files, rows: merges }); else void run(files)
  }

  const empty = !state?.icons?.length
  return (
    <AppFrameColumn aria-label="Import">
      <AppFramePageHead title="Import" overline={empty ? "Step 1 // Bring your icons" : `${state?.icons?.length} icons in this set`} />
      <div className="flex flex-col gap-8 pb-12">
        {error && <Banner tone="critical" title="Nothing was imported" body={error} onDismiss={() => setError(null)} />}
        <div
          onDragOver={(e) => { e.preventDefault(); setOver(true) }}
          onDragLeave={() => setOver(false)}
          onDrop={(e) => { e.preventDefault(); setOver(false); void take([...e.dataTransfer.files]) }}
          className={`flex flex-col items-center gap-4 px-6 py-16 text-center border border-dashed ${over ? "border-text-body bg-primary-soft" : "border-line-rule"}`}
        >
          <Icon name="document--import" size={32} />
          {busy ? (
            <div className="flex w-full max-w-sm flex-col gap-3">
              <p className="type-ui">Importing {busy.done} of {busy.total} files…</p>
              <Progress value={busy.done} max={busy.total} tone="primary" />
              <p className="type-caption text-text-secondary">You can keep working. Each file becomes a source and its six masters.</p>
            </div>
          ) : (
            <>
              <p className="type-subtitle">Drop SVG files or a folder here</p>
              <p className="type-caption text-text-secondary max-w-prose">
                Live strokes import exactly. Outlined files work too; Variance fits a skeleton to them and tells you where it guessed.
                Re-importing a file with the same name merges: settings on parts that still exist are kept.
              </p>
              <Button variant="secondary" onClick={() => input.current?.click()}>Choose files</Button>
            </>
          )}
          <input ref={input} type="file" accept=".svg" multiple hidden onChange={(e) => { void take([...(e.target.files ?? [])]); e.target.value = "" }} />
        </div>

        {report && <Report rows={report} reasons={state?.set?.reasons ?? {}} />}
      </div>
      <ReimportDialog review={review} onCancel={() => setReview(null)} onConfirm={() => review && void run(review.files)} />
    </AppFrameColumn>
  )
}

function Report({ rows }: { rows: ImportRow[]; reasons: Record<string, string> }) {
  const failed = rows.filter((r) => r.result === "failed").length
  const guessed = rows.filter((r) => r.result === "guesses" || r.result === "fitted").length
  return (
    <Section
      title={`Import report // ${rows.length} files${failed ? ` // ${failed} failed` : ""}`}
      action={<div className="flex gap-2"><Button variant="secondary" size="sm" render={<a href={href("/library")} />}>Open library</Button><Button size="sm" render={<a href={href("/queue")} />}>Review queue</Button></div>}
    >
      {guessed > 0 && <p className="type-caption text-text-secondary">{guessed} file{guessed > 1 ? "s" : ""} needed a guess. Each note says what was guessed; fix a name now in the source file and re-import, or later in the editor.</p>}
      <Table label="Import report">
        <TableHeader><TableRow><TableHead>Icon</TableHead><TableHead>Result</TableHead><TableHead>Notes</TableHead></TableRow></TableHeader>
        <TableBody>
          {rows.map((r) => (
            <TableRow key={r.file}>
              <TableCell>{r.result === "failed" ? r.name : <a className="underline underline-offset-4" href={href(`/icon/${r.name}`)}>{r.name}</a>}</TableCell>
              <TableCell><Badge tone={RESULT[r.result].tone}>{RESULT[r.result].word}</Badge></TableCell>
              <TableCell className="text-text-secondary">{r.notes.length ? r.notes.map((n, i) => <div key={i}>{n.text}</div>) : "—"}</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </Section>
  )
}

function ReimportDialog({ review, onCancel, onConfirm }: { review: { files: Files; rows: PreviewRow[] } | null; onCancel: () => void; onConfirm: () => void }) {
  const rows = review?.rows ?? []
  const stale = rows.reduce((n, r) => n + r.parts.filter((p) => p.outcome === "stale").length, 0)
  return (
    <Dialog open={!!review} onOpenChange={(o) => { if (!o) onCancel() }}>
      <DialogContent size="review">
        <DialogHeader>
          <DialogTitle>{rows.length === 1 ? `${rows[0].file} changed` : `${rows.length} icons changed`}</DialogTitle>
          <DialogDescription>Variance matched the parts by name. Settings stay on parts that still exist; nothing is deleted.</DialogDescription>
        </DialogHeader>
        <DialogBody className="flex flex-col gap-6">
          {rows.map((r) => (
            <div key={r.name} className="flex flex-col gap-2">
              {rows.length > 1 && <h3 className="type-overline text-text-label">{r.name}</h3>}
              <Table label={`Parts of ${r.name}`}>
                <TableBody>
                  {r.parts.map((p) => (
                    <TableRow key={p.part}>
                      <TableCell className="type-ui-emphasis">{p.part}</TableCell>
                      <TableCell className="text-text-secondary">{OUTCOME[p.outcome].line(p.settings, p.lost)}</TableCell>
                      <TableCell className="text-right"><Badge tone={OUTCOME[p.outcome].tone}>{OUTCOME[p.outcome].word}</Badge></TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          ))}
          <p className="type-caption text-text-secondary">
            After import, changed icons go back to the queue with only what changed to check.
            {stale ? ` A stale fix waits for you to re-attach or drop it.` : ""}
          </p>
        </DialogBody>
        <DialogActions>
          <DialogAction kind="cancel" onClick={onCancel}>Not now</DialogAction>
          <DialogAction kind="confirm" onClick={onConfirm}>Import and review</DialogAction>
        </DialogActions>
      </DialogContent>
    </Dialog>
  )
}
