# Variance app

A local web app over the `variance` Python package. It runs on your machine with
`python -m variance serve`; everything you change is written to the set folder as
plain SVG and JSON, so git can track it.

Built on [Unicron](https://github.com/snds/unicron) (`@unicron/ui` 2.10.1 and
`@unicron/tokens` 2.3.0, installed from Unicron's GitHub Release files), with React 19,
Vite and Tailwind 4. The screens follow the Figma flow in
[Variance · App flows](https://www.figma.com/design/gGcCfBSbyppGqrKRHfljz5).

## Run

Build the app once, then start Variance:

```sh
cd /absolute/path/to/variance/app && pnpm install && pnpm build
cd /absolute/path/to/variance && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt && .venv/bin/python -m variance serve
```

It opens http://127.0.0.1:8960/. With no folder named, sets live in `~/Variance`, and the
first run asks you to name one. `serve /path/to/a/set` opens that set directly.

To work on the app itself, run `pnpm dev` in `app/` beside the Python server. It serves
on http://127.0.0.1:5190/ and passes `/api` and `/builds` to port 8960.

## Screens

| Stage | Screen | States |
|---|---|---|
| 1 Set up | First run, New set dialog (from the set switcher) | empty name, name already taken |
| 2 Import | Drop zone, import report, re-import dialog | empty, importing with a count, report with notes, failed files |
| 3–4 Style and library | Style cards, library grid at any wght and FILL | empty set, filtered to nothing, folder missing |
| 5 Triage | Review queue: reason filters, J K A F D keys, select several, undo | all reviewed, deferred |
| 6 Fix | Editor (a focus mode): parts, canvas with side pins, inspector with the tier chain, scope, amounts, ends, match a sibling, leave out of builds | blocked banner, stale fix banner |
| 6 Fit | Fit to a drawing: three panes and the before and after score | no drawing yet, full match, partial match |
| 7–8 Proof | Waterfall at real sizes from the exported font, light and dark, compare with the last build | no build yet, nothing changed |
| 9–10 Export | Outputs, include icons in review, result with SHA-256, changelog, left out | blocked, building, done, same as the last build |

## Not yet

- **Planned in the flow, shown as planned or disabled:** Learn from my set, retraining
  from fixes (7B), end shape, single-edge moves on solids, WOFF2 and static exports,
  re-attaching a stale fix (you can drop it).
- **Batch fix** is batch accept and batch defer for rows that share a reason. Applying the
  same pin to many icons comes later.
- **Variance's own theme.** It uses Unicron's default; the console warns about a missing
  `data-theme`, which is expected until Variance has an identity colour.
- **Unicron gaps** worked around here: there is no slider yet, so the axis controls are a
  native range drawn on Unicron's roles (`src/index.css`).
