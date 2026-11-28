# 11 · Scoreboard: 1000 icons per set

_Research note · 2026-11-28_

**Answer first.** Lucide, Tabler, and Heroicons match on 1000 of 1000 icons
each, from the generator alone. Phosphor and Material match their own drawing
on every icon too, but their designers draw the thin and bold weights by hand,
and the generator alone lands on those drawings for 44% of Phosphor and under
1% of Material. With Fit to reference, which places each icon on the
designer's own thin and bold drawings, that rises to
80% for Phosphor and 69% for Material. The rest are
redrawn parts, and they need a person.

## What "match" means

An icon matches when it passes every test it has:

| Test | Applies to | Passes when |
|---|---|---|
| **Exports** | every icon | No check blocks it. |
| **Source** | every icon | At wght 400, FILL 0, the generated master covers the same pixels as the icon's own drawing: IoU ≥ 0.99 (the share of pixels inked in either that are inked in both). A cut's gap is left out. |
| **Thin and bold** | sets that ship the designer's own drawing at another weight: Material (wght 100 and 700) and Phosphor (thin as 100, bold as 700) | At each of those weights, 99% of the edge pixels of each drawing lie within 0.25 px (at 24 px) of the other's edges. Both ways, so a missing part and an extra part both count. |

The thin and bold test uses edges, not IoU, because at wght 100 a stroke is
under 1 px wide. IoU 0.99 there would ask for edges right to 1/300 px, finer
than the rasteriser draws.

1000 icons per set are picked evenly across the alphabet, the same ones every
run (`bench/score.py`). Heroicons has only 324 outline icons, so its 1000 come
from 24 outline, 24 solid, 20 solid, and 16 solid together.

## Scoreboard

| Set | Licence | Scored with | Match | Exports | Source ≥ 0.99 | Thin within 0.25 px | Bold within 0.25 px |
|---|---|---|---|---|---|---|---|
| Lucide 1.83 | ISC | generator only | **1000 (100%)** | 1000 | 1000 | n/a | n/a |
| Tabler 3.53 (outline) | MIT | generator only | **1000 (100%)** | 1000 | 1000 | n/a | n/a |
| Heroicons 2.2 | MIT | generator only | **1000 (100%)** | 1000 | 1000 | n/a | n/a |
| Phosphor 2.1 | MIT | generator only | 444 (44.4%) | 1000 | 1000 | 976 | 453 |
| Phosphor 2.1 | MIT | generator + fit | 801 (80.1%) | 1000 | 1000 | 980 | 814 |
| Material Symbols 0.49 (outlined) | Apache-2.0 | generator only | 7 (0.7%) | 1000 | 1000 | 17 | 69 |
| Material Symbols 0.49 (outlined) | Apache-2.0 | generator + fit | 690 (69.0%) | 1000 | 1000 | 766 | 831 |

### Every icon in the set

Past 1000, the stroke sets were scored on every icon they ship. Heroicons
runs out at 1288 (all four styles), so it stops there.

| Set | Icons | Match | Exports | Source ≥ 0.99 |
|---|---|---|---|---|
| Heroicons 2.2 (all four styles) | 1288 | **1288 (100%)** | 1288 | 1288 |
| Lucide 1.83 | 2453 | **2453 (100%)** | 2453 | 2453 |
| Tabler 3.53 (outline) | 5509 | **5509 (100%)** | 5509 | 5509 |

The first full run found four misses, all fixed (listed below). Phosphor
(1512) and Material (3946) stay at 1000 for now: their limit is the
designer's redrawn weights, not the sample size, and the fit takes about 10
seconds an icon.

"Generator + fit" is kept apart on purpose. Fit reads the very drawing it is
then scored against, so it shows what the fix tooling can reach, not what the
generator does unaided.

At the start of this work the same 1000 scored 83.4% (Lucide), 81.0%
(Tabler), 95.2% (Heroicons), 0% (Phosphor), and 0% (Material).

## What closed the gap on stroke sets

- **Exact truth for round strokes.** The source is now drawn as every pixel
  within half the stroke width of the centre-line. Skia's stroke-and-union
  filled in nearly-closed shapes (a leaf's vein, a megaphone's mouth), so the
  old score counted some correct icons as misses.
- **Curves follow the source's own turn.** One offset sample per 3° of turn
  (4 to 64 per segment). Coarse sampling had cut corners off tight curves.
- **Swallowtails untangled.** Where a curve is tighter than the stroke's half
  width, the inside offset crosses itself. Those points now move to the
  midpoint of the good points either side.
- **Self-touching strokes** (a figure-8, a loop that grazes itself) are drawn
  as one capsule per segment, with a FILL patch so FILL 1 still fills.
- **Finer round caps and joins** (every 6° on a cap, 7.5° on a right-angle
  join). The coarser arcs cut enough off short dashes to fail IoU.
- **Open subpaths in filled shapes** are closed with a straight line, as SVG
  fills them (Tabler's `percentage-25`).
- **Sliver segments** under half a unit are folded into their neighbour, so
  they don't poke out a spike at a join (Heroicons' `user-plus`).
- **Holes in filled shapes** are judged by every edge, weighted by length.
  A short edge's probe could land in a neighbouring shape (Phosphor's
  `steering-wheel`).
- **A closed line smaller than its stroke** (Lucide's `skull` nose) is drawn
  as the union of its segments. Its inside offset turned inside out and cut a
  hole.
- **Rounding isn't a crossing.** Two pieces of one straight line read as
  crossing each other from float noise, which split Lucide's
  `mouse-pointer` into halves.
- **Anchored strokes at thin weights.** When a stroke holds its inner edge,
  its outer side can cross the centre-line at wght 100. Its round corners
  then twisted into loops (Tabler's `chart-radar`). That side now meets at
  the corner like an inside edge.

## What Fit to reference does

For each weight the set ships a drawing for, Fit writes three kinds of
setting to the icon, all of which a designer can also edit by hand:

| Setting | What it moves | Fitted by |
|---|---|---|
| `frame` | the whole glyph: resize about the em's centre, then move | matching bounding boxes, then a local search |
| `nudge` | one part: a move, and a resize about the part's own centre (a hole moves with the shape it's cut from) | a coarse grid, then a local search, kept only if the whole glyph fits better and the part itself does too |
| `edges` | one edge of a filled shape, along its own normal | a search out to 40% of the shape's smaller side |

Every setting is 0 at the default weight and interpolates between the weights
it was set at, so wght 400 still matches the source. None of them changes
structure: points move, they are never added.

Two things made Fit work on thin weights:

- **Edges must face the same way.** At wght 100 a line's two edges sit under
  1 px apart. An edge that only looks for "the nearest edge" can settle on the
  line's far side. Each point now counts only reference edges with ink on the
  same side as its own.
- **Both ways.** Our edges to theirs, and theirs to ours. One way alone let a
  part slide onto any nearby line, or the glyph shrink inside the reference.
- **Parts resize, and small parts travel.** Phosphor's bold draws a battery's
  bars shorter and moves dots up to 90 units apart. Parts now resize about
  their own centre, and small parts search 96 units out. A small pull toward
  no move breaks ties between identical parts, so the nearest answer wins.

After fitting, Fit keeps whichever of "everything", "placement only", or
"nothing" scores best at each weight, then drops any single shape's fixes that
lower the score.

## What can't reach 99%, and why

Phosphor misses 199 of 1000 and Material 310 of 1000 after the fit. By how
far the worst weight misses:

| Set | Under 90% of edges | 90–97% | 97–99% |
|---|---|---|---|
| Phosphor (bold, almost all) | 39 | 105 | 55 |
| Material (thin and bold) | 30 | 166 | 114 |

Looking through the misses, they fall into four kinds:

1. **Redrawn at that weight (most of the "under 90%").** The designer changes
   how many parts there are, or how they're arranged. Phosphor's bold
   `equalizer` and `headlights` respace their bars, `circle-half` loses a
   stripe, and `chat-dots` has two dots, not three. Material's thin
   `location-city` narrows its window columns, and `flutter` and
   `transition-fade` reshape whole parts. No placement of our parts can match
   these, because the parts aren't the same parts. This is design intent, not
   a generator fault.
2. **Ends that change length.** Material's thin arrows (`arrows-more-down`)
   draw their arms longer. An edge move pushes an edge along its own normal,
   which can't lengthen an open arm whose end is a curve, so the end stays
   short.
3. **Corner and end details (most of the 97–99%).** A corner radius that
   changes with weight, or a stroke end cut at a different angle (Phosphor's
   `link`, `checks`, `book`). These miss by a sliver at one or two places.
4. **Fit settling in the wrong place.** On a few icons (`thermometer-hot`,
   `tornado`) a part is moved onto a neighbouring line. The two-way score and
   the prune step keep most of these out, not all.

Kinds 1 and 2 can't reach 99% from the regular drawing alone. Kinds 3 and 4
could, with more fitting work or a person's touch.

## Tooling that would close the rest

- **Redraw a part at a weight (masters import).** When a designer has redrawn
  a part, the honest fix is to take their drawing for that part. Google's and
  Phosphor's weight SVGs aren't point-compatible with the regular weight
  (35 of 494 Material icons and 20 of 189 Phosphor icons share a command
  sequence), so this needs a compatibility tool: match each reference part to
  ours, resample it to our point structure, and store it as that part's
  setting at that weight. That stays inside the rule that fixes are source
  settings, not second drawings, as long as the result is stored as moves.
- **Per-edge handles in the editor.** The `edges` setting already exists. The
  editor needs a handle per edge, per weight, so a person can finish what Fit
  leaves.
- **End length per weight.** A setting that lengthens or shortens an open
  part along its own direction, for arms drawn longer at thin weights (kind 2).
  The stroke model already has end settings; filled art needs the same.

## Reproduce

```
python bench/fetch.py <cache dir>
python bench/score.py <cache dir> <work dir> --n 1000
python bench/score.py <cache dir> <work dir> phosphor material --n 1000 --fit
```

The scoreboard lands in `<work dir>/scoreboard.md`. Icon files are fetched
from npm and never committed.
