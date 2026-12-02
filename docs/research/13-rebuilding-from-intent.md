# 13 · Rebuilding from intent

_Research note · 2026-12-01_

**Answer first.** Rebuilding an icon the way its designer built it helps
where the designer really built it that way, and only there.

- **Tabler's "-off" icons: yes.** Tabler draws a whole line, cuts it with the
  slash, and ships the result. Variance can now undo that: it joins the
  broken line back up and makes the slash a cut with a gap on one side and
  round ends. 65 of the 94 "-off" icons in the 1000-icon sample rebuild to
  the original drawing (IoU ≥ 0.99). Icons clean at every weight go from 51
  to 56 (10 fixed, 5 broken). The slash gap now holds at bold.
- **Outlined art (Phosphor, Material, Heroicons solid): not yet.** Research
  05's fitter finds the centre lines and pens, but the result lands *further*
  from the designers' own thin and bold than today's filled shapes do. On
  Material's `arrows_more_down`, wght 100 drops from 72% to 58% of edges.
  These designers don't thin or thicken with one pen. Material keeps its
  counters and moves outside edges, and Phosphor redraws its bolds.
- **Lucide's "-off" icons are redraws.** The designer removes whole parts
  under the slash, so no join brings back the original. The check catches it
  and keeps the drawing as it is.

## Sean's method, and what Variance already did

A designer rebuilding an icon:

1. Breaks the drawing into source shapes.
2. Gives each one a stroke on the outside, inside, or centre of the shape.
3. Fills the shapes that were filled.
4. Cuts out what was cut out, with booleans.

Variance's source format already holds all of that:

| Designer's step | In a Variance source |
|---|---|
| A stroked shape | A `stroke` part: centre line, width, cap, join |
| Inside, outside, or centre stroke | Per-segment side widths (`sides`), which hold one side still (research 08). The rules in research 12 set these from the gaps. |
| A filled shape | A `solid` part. Its edges move by half the change in line weight, like a centre stroke plus fill. |
| A cut-out | A `knockout` part (subtracts with its own width at every weight), or a `cut` with a gap (research 02, 10) |

What was missing is the import step. Stroke sets arrive with their real
centre lines, so they already come in this way. Outlined sets arrive as
filled shapes, and Variance kept them as solids. An icon whose boolean was
already applied ("expanded") kept the result, not the boolean.

## "-off" icons: undo the expanded slash

`variance/intent.py` → `rebuild_off(parts)`. It is a pure function of the
source, and it is used only when the result still draws the original.

1. **Find the slash.** A single straight stroke across most of the icon, at
   a slant.
2. **Find the broken ends.** These are line ends within three line widths of
   the slash.
3. **Pair them across the slash.** Two ends pair when they face each other
   (within 50°) and the line between them crosses the slash or starts under
   it. Tabler cuts on one side only: one end stops short, and the other
   runs under the slash.
4. **Bridge each pair.** A straight line for straight ends, and a curve
   following both ends' directions for corners. Chains of pieces become one
   line, or a closed ring (Tabler's `album-off` is one rounded square again).
5. **Turn the slash into a cut.** The gap is the measured clearance (0.83 px
   on Tabler, the same on every icon). `side=left` when every visible gap is
   on one side. The new role word `round` makes the cut ends round caps
   whose tip meets the gap, as Tabler draws them. Before, cut ends could only
   be flat.

The cut is measured from the slash at every weight, so when the slash gets
heavier at bold, the line ends move back and the gap stays.

| Tabler "-off", 1000-icon sample | |
|---|---|
| Icons | 94 |
| Rebuilt (draws the original, IoU ≥ 0.99) | 65 |
| Kept as drawn (rebuild didn't match) | 25 |
| No slash gap found | 4 |
| Clean at every weight, as drawn | 51 |
| Clean at every weight, rebuilt | **56** (10 fixed, 5 broken) |
| Weights clean (of 658) | 565 → 578 |

The five that broke (`heart-off`, `chart-pie-off`, `mushroom-off`,
`pepper-off`, `flask-2-off`) are bridges through a sharp point or along a
curve. The bridge's curve is close at regular but not at the extremes. These
would be a person's call in the editor. Because of them, the rebuild is a
function the editor can offer, not something import does on its own.

## Outlined art: centre lines and a pen

`bench/intent.py` runs research 05's fitter on the worst outlined icons, with
the same rules and Fit as research 12, and scores both versions against the
designers' thin and bold.

| Set | Worst icons | Rebuild draws the original | Better at thin or bold |
|---|---|---|---|
| Phosphor | 8 | 2 (strokes alone are 98.4–99.6% of the drawing) | 0. `lock-laminated-open` bold 100% → 96%; `thermometer-hot` 76% → 59% |
| Material | 8 | 1 with strokes alone; 1 of 1 tried with patches | 0. `tablet` 100% → 97% at wght 100; `arrows_more_down` 72% → 58% |
| Heroicons solid | 5 | 0 (59–94%). The shapes are blobs, not strokes | n/a |

"Patches" are research 05's fix-up shapes. Where strokes don't explain the
drawing, what's left stays as a filled shape or a cut-out, which a designer
would nudge by hand. With patches, every rebuild draws the original exactly.
That isn't the problem.

The problem is that a single pen is the wrong model for these designers.
Research 06 already showed this for Phosphor bold: a pen change alone gets
54% of icons, about what an ideal outline offset gets. Material is further
from a pen. It keeps counters still and moves outside edges (research 04,
07), which is what its solids plus Fit already capture. A centre line with
one pen moves both sides of every line, so it lands further away.

## What would help outlined sets

- **The alignment choice, per shape.** Sean's outside, inside, or centre
  stroke matters more for these sets than the centre line itself. On
  Material it's the learned anchor rule from research 07–09, which isn't in
  the app yet. That rule, trained on Material's own masters and applied to
  solids, is the next step for Material's thin weights.
- **Cut-outs as knockouts on solids.** Material and Heroicons draw details as
  holes in a filled shape. The fitter already rebuilds them as knockout
  strokes, so a hole can hold its width while the solid around it thickens.
  It needs the same "use it only where it beats the drawing" check as the
  rules have.
- **Phosphor's bolds stay redraws.** The alternates in research 12 already
  cover the structural ones.

## Changes

- `variance/intent.py`: `rebuild_off`.
- `variance/construct.py`: round cut ends (`_round_back`). A cut end's
  centre moves back until a half circle of the line's width clears the gap.
  Ends cut by a one-sided cut's own edge (under the slash) stay flat.
- `variance/source.py`: the `round` role word (`cut gap=0.83 side=left
  round`), read and written.
- `variance/project.py`: `Set.save_source` (replace a source with a rebuild
  of the same drawing).
- `prototype/rebuild/refine.py`: a whole ring written as one arc started and
  ended at the same point, which SVG draws as nothing. It is now two arcs.
- `bench/intent.py`: the bench above (`--sweep` for the 1000-icon sample).
- `tests/test_intent.py`: finds the slash and the gap, draws the original,
  holds the gap at bold, is pure and idempotent, and round-trips the role
  word.

## Reproduce

```sh
pip install scikit-image==0.26.0 skan==0.13.1            # the fitter's own needs (prototype/requirements.txt)
python3 -m bench.intent <cache> <work> tabler --sweep    # the "-off" table
python3 -m bench.intent <cache> <work> phosphor material heroicons
python3 -m unittest discover -s tests
```
