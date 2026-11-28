import { useEffect, useState, type FormEvent } from "react"
import {
  AppFrame, AppFrameFocus, AppLockup, Badge, Button, Dialog, DialogAction, DialogActions, DialogBody, DialogContent,
  DialogDescription, DialogHeader, DialogTitle, MetaItem, MetaList, PageHead, Spinner, TextField, Tile, toast,
} from "@unicron/ui"
import { api, ApiError } from "../api"
import { Glyph } from "../parts/common"
import { go } from "../route"
import { useStore } from "../store"

const folderFor = (home: string | null, name: string) =>
  `${home ?? "~/Variance"}/${name.trim().toLowerCase().replace(/[^a-z0-9_]+/g, "-").replace(/^-+|-+$/g, "") || "…"}`

/** The form both entries share: name the set; the folder and axes follow from it. */
function useNewSet(onDone: () => void) {
  const { state, refresh } = useStore()
  const [name, setName] = useState("")
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const submit = async (e?: FormEvent) => {
    e?.preventDefault()
    if (!name.trim()) { setError("Give the set a name."); return }
    setBusy(true)
    try { await api("/api/sets/new", { name }); await refresh(); onDone(); go("/import") }
    catch (err) { setError((err as ApiError).message) }
    finally { setBusy(false) }
  }
  const fields = (
    <div className="flex flex-col gap-6">
      <TextField
        label="Name" value={name} autoFocus placeholder="Product icons"
        onChange={(e) => { setName(e.target.value); setError(null) }}
        error={error ?? undefined} invalid={!!error}
        helper={error ? undefined : "The font's family name too. You can change it later."}
      />
      <MetaList>
        <MetaItem label="Folder"><span className="type-code-inline break-all">{folderFor(state?.home ?? null, name)}</span></MetaItem>
        <MetaItem label="Axes">wght 100–700 // FILL 0–1</MetaItem>
        <MetaItem label="Next">opsz and GRAD</MetaItem>
      </MetaList>
    </div>
  )
  return { fields, submit, busy }
}

interface Sample {
  id: string; name: string; kind: string; license: string; tests: string; icons: number; refs: boolean; opened: boolean; preview: string[]
}

/** 1D/1E: openly licensed sample sets, so people can see how Variance handles sets they know.
 *  Picking one creates its set (or reopens it, keeping any fixes) and lands on the library. */
export function Samples({ onDone }: { onDone: () => void }) {
  const { refresh } = useStore()
  const [list, setList] = useState<Sample[] | null>(null)
  const [busy, setBusy] = useState<string | null>(null)
  useEffect(() => { api<{ samples: Sample[] }>("/api/samples").then((r) => setList(r.samples)).catch(() => setList([])) }, [])
  if (list && !list.length) return null
  const open = async (s: Sample) => {
    setBusy(s.id)
    try {
      await api("/api/sets/sample", { id: s.id }); await refresh(); onDone(); go("/library")
      toast(s.opened ? `Opened Sample · ${s.name}` : `Imported ${s.icons} ${s.name} icons${s.refs ? " and Google's reference drawings" : ""}`)
    } catch (e) { toast.error((e as Error).message) } finally { setBusy(null) }
  }
  return (
    <section className="flex flex-col gap-4" aria-label="Sample sets">
      <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1">
        <h2 className="type-subtitle">Or try a sample set</h2>
        <span className="type-caption text-text-label">Each opens as its own set. Licenses stay with the icons.</span>
      </div>
      {!list ? <span className="flex items-center gap-2 type-caption text-text-secondary"><Spinner /> Loading samples…</span> : (
        <div className="grid gap-3" style={{ gridTemplateColumns: "repeat(auto-fill, minmax(180px, 1fr))" }}>
          {list.map((s) => (
            <Tile key={s.id} edge="none" aria-busy={busy === s.id} onClick={() => { if (!busy) void open(s) }} aria-label={`${s.name} sample, ${s.icons} icons, ${s.license} license${s.opened ? ", already opened" : ""}`}>
              <div className="flex w-full flex-col items-start gap-2 text-left">
                <div className="flex gap-2 text-text-body">{s.preview.map((d, i) => <Glyph key={i} d={d} size={24} />)}</div>
                <div className="flex w-full items-center gap-2">
                  <span className="type-ui-emphasis flex-1">{s.name}</span>
                  {busy === s.id ? <Spinner /> : <Badge tone="neutral">{s.license}</Badge>}
                </div>
                <span className="type-caption text-text-secondary">{s.icons} icons // {s.kind}</span>
                <span className="type-caption text-text-label">{s.opened ? "Already opened. Picking it reopens your copy." : s.tests}</span>
              </div>
            </Tile>
          ))}
        </div>
      )}
    </section>
  )
}

// 1A + 1C: first run, one centred column with no chrome.
export function NewSet() {
  const { fields, submit, busy } = useNewSet(() => {})
  return (
    <AppFrame focus>
      <AppFrameFocus lockup={<AppLockup name="Variance" />} folio="New set">
        <form className="flex flex-col gap-8" onSubmit={submit}>
          <PageHead size="md" overline="Welcome" title="Start an icon set" />
          <p className="type-body text-text-secondary">
            A set is a folder of plain SVG and JSON files. Variance turns it into a variable icon font with weight and fill axes.
          </p>
          {fields}
          <Button type="submit" loading={busy}>Create set</Button>
        </form>
        <div className="pt-10"><Samples onDone={() => {}} /></div>
      </AppFrameFocus>
    </AppFrame>
  )
}

// 1B: the same form as a dialog, from the set switcher.
export function NewSetDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (o: boolean) => void }) {
  const { fields, submit, busy } = useNewSet(() => onOpenChange(false))
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent size="form">
        <form onSubmit={submit} className="contents">
          <DialogHeader>
            <DialogTitle>New set</DialogTitle>
            <DialogDescription>A new folder beside your other sets. Nothing else changes.</DialogDescription>
          </DialogHeader>
          <DialogBody><div className="flex flex-col gap-8">{fields}<Samples onDone={() => onOpenChange(false)} /></div></DialogBody>
          <DialogActions>
            <DialogAction kind="cancel" type="button" onClick={() => onOpenChange(false)}>Cancel</DialogAction>
            <DialogAction kind="confirm" type="submit" loading={busy}>Create set</DialogAction>
          </DialogActions>
        </form>
      </DialogContent>
    </Dialog>
  )
}
