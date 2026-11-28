import { useState, type FormEvent } from "react"
import {
  AppFrame, AppFrameFocus, AppLockup, Button, Dialog, DialogAction, DialogActions, DialogBody, DialogContent,
  DialogDescription, DialogHeader, DialogTitle, MetaItem, MetaList, PageHead, TextField,
} from "@unicron/ui"
import { api, ApiError } from "../api"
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
          <DialogBody>{fields}</DialogBody>
          <DialogActions>
            <DialogAction kind="cancel" type="button" onClick={() => onOpenChange(false)}>Cancel</DialogAction>
            <DialogAction kind="confirm" type="submit" loading={busy}>Create set</DialogAction>
          </DialogActions>
        </form>
      </DialogContent>
    </Dialog>
  )
}
