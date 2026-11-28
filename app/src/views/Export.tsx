import { useState } from "react"
import {
  AppFrameColumn, AppFramePageHead, Banner, Button, Checkbox, CopyButton, Label, MetaItem, MetaList, Separator, Spinner, ToggleRow, toast,
} from "@unicron/ui"
import { api, type Build } from "../api"
import { pad4, Section } from "../parts/common"
import { href } from "../route"
import { useStore } from "../store"

// 9A–9D: what to make (left), what will be in it (right), then the result with its fingerprint.
export function ExportView() {
  const { state, refresh } = useStore()
  const [includeReview, setIncludeReview] = useState(true)
  const [building, setBuilding] = useState(false)
  const [result, setResult] = useState<Build | null>(null)
  const [error, setError] = useState<string | null>(null)
  const icons = state?.icons ?? []
  const blocked = icons.filter((i) => i.status === "blocked" && !i.excluded)
  const left = icons.filter((i) => i.excluded)
  const review = icons.filter((i) => (i.status === "review" || i.status === "stale") && !i.excluded)
  const ships = icons.length - blocked.length - left.length - (includeReview ? 0 : review.length)
  const lb = result ?? state?.last_build ?? null

  const build = async () => {
    setBuilding(true); setError(null)
    try {
      const r = await api<Build>("/api/build", { include_review: includeReview })
      if (r.ok === false) { setError(r.error ?? "The build failed."); return }
      setResult(r); await refresh()
      toast(r.same_as_last ? `Same as build ${pad4(r.number)}: nothing changed` : `Build ${pad4(r.number)} is ready`)
    } catch (e) { setError((e as Error).message) } finally { setBuilding(false) }
  }
  const changelog = lb ? [
    `Build ${pad4(lb.number)} // ${lb.family}`,
    ...(["added", "changed", "removed"] as const).map((k) => `${k[0].toUpperCase()}${k.slice(1)} (${lb.changelog[k].length}): ${lb.changelog[k].map((n) => `${n} ${lb.codepoints[n] ?? ""}`.trim()).join(", ") || "none"}`),
  ].join("\n") : ""

  return (
    <AppFrameColumn aria-label="Export">
      <AppFramePageHead
        title="Export" metaPosition="below"
        meta={building ? "Building…" : blocked.length ? `${blocked.length} icon${blocked.length > 1 ? "s" : ""} block${blocked.length > 1 ? "" : "s"} export` : "Nothing blocks export"}
        actions={<Button loading={building} disabled={ships === 0} disabledReason={ships === 0 ? "No icon can ship yet." : undefined} onClick={() => void build()}>
          {building ? "Building…" : blocked.length ? `Build without ${blocked.length === 1 ? blocked[0].name : `${blocked.length} blocked`}` : "Build font"}
        </Button>}
      />
      <div className="grid gap-12 pb-12" style={{ gridTemplateColumns: "minmax(260px, 320px) minmax(0, 1fr)" }}>
        <div className="flex flex-col gap-8">
          <Section title="Outputs">
            <div className="flex flex-col gap-3">
              <Label variant="choice" className="flex items-start gap-3"><Checkbox checked disabled /> <span>Variable font (TTF)<span className="block type-caption text-text-secondary">FILL and wght axes, ligatures, Private Use code points</span></span></Label>
              <Label variant="choice" className="flex items-start gap-3"><Checkbox checked disabled /> <span>Masters and a .designspace<span className="block type-caption text-text-secondary">Six master fonts any font tool can open</span></span></Label>
              <Label variant="choice" className="flex items-start gap-3 opacity-50"><Checkbox disabled /> <span>Web font (WOFF2), static fonts, SVG per weight<span className="block type-caption text-text-secondary">Planned</span></span></Label>
            </div>
          </Section>
          <Section title="Icons">
            <ToggleRow label={`Include icons still in review (${review.length})`} description="They ship as generated. You can review them later." checked={includeReview} onCheckedChange={setIncludeReview} disabled={building} />
            <p className="type-caption text-text-secondary">Blocked icons never ship.</p>
          </Section>
        </div>

        <div className="flex flex-col gap-8">
          {error && <Banner tone="critical" title="The build didn't finish" body={`${error} Nothing in your set changed.`} />}
          {blocked.length > 0 && (
            <Banner tone="warning" title={blocked.length === 1 ? `${blocked[0].name} can't go in this build` : `${blocked.length} icons can't go in this build`}
              body={`${blocked[0].findings.find((f) => f.severity === "block")?.text ?? ""} Fix it in the editor, or build without it.`}
              action={<Button variant="secondary" size="sm" render={<a href={href(`/icon/${blocked[0].name}`)} />}>Open in editor</Button>} />
          )}
          {building && <div className="flex items-center gap-3 type-ui text-text-secondary"><Spinner /> Checking, drawing six masters, merging them into one variable font…</div>}

          {lb && !building && (
            <div className={`flex flex-col gap-4 rule-box p-6 ${result ? "bg-success-surface" : ""}`}>
              <h2 className="type-subtitle">{result ? `Build ${pad4(lb.number)} ready` : `Last build: ${pad4(lb.number)}`}</h2>
              <MetaList>
                <MetaItem label="File"><a className="type-code-inline underline underline-offset-4 break-all" href={`/builds/${encodeURI(lb.file)}`} download>{lb.file}</a></MetaItem>
                <MetaItem label="Size">{(lb.bytes / 1024).toFixed(1)} KB</MetaItem>
                <MetaItem label="Icons">{lb.icons}</MetaItem>
                <MetaItem label="Same as the build before">{lb.same_as_last ? "Yes, byte for byte" : "No"}</MetaItem>
              </MetaList>
              <div className="flex items-center gap-2"><span className="type-meta text-text-label">SHA-256</span><span className="type-code-inline break-all">{lb.sha256}</span><CopyButton text={lb.sha256} label="Copy the hash" /></div>
              <p className="type-caption text-text-secondary">A rebuild with no source change gives the same hash, so you can trust it without comparing files. Saved in {state?.set?.root}/builds/{pad4(lb.number)}/ with build.json.</p>
            </div>
          )}

          {lb && !building && (
            <Section title="Changelog" action={<CopyButton text={changelog} label="Copy changelog" />}>
              <MetaList>
                {(["added", "changed", "removed"] as const).map((k) => (
                  <MetaItem key={k} label={`${k[0].toUpperCase()}${k.slice(1)} (${lb.changelog[k].length})`}>{lb.changelog[k].join(", ") || "—"}</MetaItem>
                ))}
              </MetaList>
              <p className="type-caption text-text-label">Written for the people who use the font: names and code points, not settings.</p>
            </Section>
          )}
          {lb && lb.excluded.length > 0 && !building && (
            <Section title={`Left out (${lb.excluded.length})`}>
              <div className="flex flex-col">
                {lb.excluded.map((x) => (
                  <div key={x.name} className="flex gap-4 py-2 rule-b"><a className="type-ui underline underline-offset-4 w-40" href={href(`/icon/${x.name}`)}>{x.name}</a><span className="type-caption text-text-secondary flex-1">{x.why.join(" ")}</span></div>
                ))}
              </div>
            </Section>
          )}
          {!lb && !building && (
            <Section title="This build">
              <MetaList>
                <MetaItem label="Icons">{ships} of {icons.length}</MetaItem>
                <MetaItem label="Masters">wght 100, 400, 700 × FILL 0, 1</MetaItem>
                <MetaItem label="Ligatures">Typing an icon's name draws it</MetaItem>
              </MetaList>
            </Section>
          )}
          <Separator />
        </div>
      </div>
    </AppFrameColumn>
  )
}
