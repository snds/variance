# Variance

Turn SVG icons from any source (Figma, Illustrator, or hand-written) into a
variable icon font, with Google Material Symbols as the quality bar: the
`FILL`, `wght`, `GRAD` and `opsz` axes.

The core idea: **draw the skeleton, not the outline.** Each icon is stored as
centre-lines plus a few construction rules. Every master is generated from that
one source by fixed recipes, so masters match point-for-point by construction
and a rebuild gives a byte-identical font.

## Status

Research phase, with a first working app. See [docs/research](docs/research/) and the [decision log](docs/decisions.md).

| Doc | What it covers |
|---|---|
| [01 · Construction and idempotency](docs/research/01-construction-and-idempotency.md) | How to build icons for variability, the correction recipes, and what the prototype proved. A live version with the prototype font is [01-construction-and-idempotency.html](docs/research/01-construction-and-idempotency.html). |
| [02 · Boolean construction](docs/research/02-boolean-construction.md) | Five ways to build merges, cut-outs and clips from skeletons, tested against true booleans. Proof tables: [02-boolean-construction.html](docs/research/02-boolean-construction.html). |
| [03 · Rebuilding real icons](docs/research/03-rebuilding-real-icons.md) | The 20 hardest Material and 20 hardest Carbon icons rebuilt as Variance sources, and what Google's weights do. [HTML](docs/research/03-rebuilding-real-icons.html). |
| [04 · Correction fingerprints](docs/research/04-correction-fingerprints.md) | Every edge of all 4,004 Material Symbols across six masters: rules, five fix kinds, and the redraw list. [HTML](docs/research/04-correction-fingerprints.html). |
| [05 · Any icon set](docs/research/05-any-icon-set.md) | Six more sets (Lucide, Tabler, Phosphor, Fluent, Heroicons, Remix): an answer-key test of the fitter, weight and size patterns, and what FILL does. [HTML](docs/research/05-any-icon-set.html). |
| [06 · Closing the weight gap](docs/research/06-closing-the-weight-gap.md) | Dot primitive, a pen-only weight test on Phosphor, and a learned anchor rule for Material. [HTML](docs/research/06-closing-the-weight-gap.html). |
| [07 · Anchors in the generator](docs/research/07-anchors-in-the-generator.md) | The learned anchor rule built into the generator, scored on the 20 hardest Material icons at wght 100 and 700. [HTML](docs/research/07-anchors-in-the-generator.html). |
| [08 · Toward 100%](docs/research/08-toward-100.md) | Finer generator controls (per-segment sides, stroke ends, edge moves for solids and patches), two measuring fixes, and editor tooling for what can't be automated. [HTML](docs/research/08-toward-100.html). |
| [09 · All six masters, and fitting to a drawing](docs/research/09-all-masters-and-fit.md) | The controls at every master, a fit read straight off a drawing, angled ends, and where the learned rule stops. [HTML](docs/research/09-all-masters-and-fit.html). |
| [10 · Knockouts, cuts, and outlined art](docs/research/10-knockouts-cuts-and-outlined-art.md) | The FILL knockout rule, cuts and knockout strokes, and filled art that keeps its holes. |
| [11 · Scoreboard: 1000 icons per set](docs/research/11-scoreboard-1000-per-set.md) | What "match" means, per-set scores for Lucide, Tabler, Heroicons, Phosphor and Material, Fit to reference, and what can't reach 99%. |
| [12 · Rules for breaking weights](docs/research/12-rules-for-breaking-weights.md) | What designers do where parts collide at thin and bold, three rules that redraw those spots as source settings, alternate glyphs past a weight, and before/after on the worst 40 and on 1000 icons per set. |
| [13 · Rebuilding from intent](docs/research/13-rebuilding-from-intent.md) | Undoing an expanded slash (Tabler "-off": whole lines plus a one-sided cut with round ends), and why centre lines with one pen don't help outlined sets. |

## App

The whole flow from the [Figma design](https://www.figma.com/design/gGcCfBSbyppGqrKRHfljz5), built on Unicron: set up, import, library, review queue, editor with side pins and fit to a drawing, style, proof and variable-font export. See [app/README.md](app/README.md) to run it.

## Design

| Doc | What it covers |
|---|---|
| [App flows](docs/design/app-flows.md) | End-to-end flows, object model, key screens with wireframes ([HTML](docs/design/app-flows.html)), manual-fix tooling, and open decisions for the app. |

## Prototype

[`prototype/`](prototype/) builds a two-icon, four-axis variable font from
skeleton definitions. See its [README](prototype/README.md).

## Layout

- `docs/research/` — research write-ups, numbered.
- `prototype/` — throwaway proof code. The real pipeline will get its own package.
