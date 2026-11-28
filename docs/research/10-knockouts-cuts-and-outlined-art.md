# 10 · Knockouts, cuts, and outlined art

**Answer first.** The knockout rule is built, and it clears every "detail lost at
FILL 1" review in the sample sets. Cuts (`cut gap=…`) and knockout strokes now
export. Outlined art (Material, Phosphor) no longer fills its counters, and
solids now get thinner at wght 100 and heavier at 700, the way strokes do. A new
check blocks any icon whose default master doesn't match its own drawing, so
this kind of fault can't pass as "Looks good" again.

## What changed

| Area | Before | Now |
|---|---|---|
| FILL knockout rule | Not built; details inside a closed shape were lost at FILL 1 | A detail wholly inside a counter (a stroke's or a filled shape's hole) turns into a knockout at FILL 1. Its own counter stays as ink, so a ring inside an eye fills as a white ring with a dark pupil |
| Cuts (`cut gap=1`) | Blocked as "not built" | Strokes are split where the cutter's zone crosses them. Pieces are fixed at the default; their ends follow the cutter's angle at every weight |
| Knockout strokes | Blocked | Cut through the strokes they cross; inside a filled shape they stay a hole drawn the other way (check-box tick) |
| Holes in filled shapes | Grew outward and were drawn as ink, so counters filled in (Material's house became a pentagon) | Read from the source's own fill. A hole's edge moves into the hole as weight grows and closes at FILL 1 |
| Weight on filled shapes | Grew the wrong way: solids got thinner as wght went up | Edges move outward with weight, by half the change in the drawing's own line weight (measured from the source; 60 units for Material, 80 for a 2 px stroke) |
| Tiny dot loops (`h.008v.008`) | Drawn as small squares | Read as round dots |
| Zero-area slivers (Material's `M220-140v-434 434Z`) | Drawn as a bar at other weights | Dropped |

## New and changed checks

- **Doesn't match the drawing** (`drift`). Compares the wght 400, FILL 0 master
  with the source as drawn, ignoring a 2-pixel edge band and any cut's gap.
  Warns at 1 px² of difference at 24 px, blocks at 10 px². With the old hole
  handling it reads about 190 px² on Material's and Phosphor's icons with
  counters, so it blocks them.
- **Knockout doesn't cut cleanly** (`unclean`). Now also checks that a cut's gap
  holds no ink, at every master. The FILL rule's own area is left out of this
  compare, because the rule draws it by construction.
- **Cut can't be built** (`unsupported`). Now only for what's still out of reach: a cut
  through a filled shape, or two cutters on one stroke.

## Measured on the sample sets

Each set was imported fresh with the code on `main` and then with this branch.

| Set | Good before | Good now | What cleared |
|---|---|---|---|
| Lucide (50) | 25 | 34 | The 9 icons that were in review only for "detail lost at FILL 1": camera, circle-alert, circle-check, circle-x, clock, eye, info, map-pin, settings |
| Tabler (38) | 18 | 24 | camera, clock, eye, key, map-pin, settings |
| Heroicons (38) | 29 | 33 | camera, eye, map-pin, settings |
| Phosphor (38) | 38* | 37 | *Before, all 38 read "good" while their counters were filled in. Now the masters are right; bell is flagged because its clapper's counter closes at wght 700, which is true |
| Material Symbols (38) | 0 | 3 | Edge match against Google's references rose from about 1% to a median of 26% at wght 100 and 78% at wght 700 |

Material still sits in review on its reference score. The width curve is a
placeholder (factor 0.34 at wght 100, 1.66 at 700), and Material's thin weight
isn't that curve. Fit to drawing (research 09) is the tool for closing that gap
per icon.

## What still needs a person

- **Lucide's 16 remaining reviews** are "rule unsure" (12) and "gap too tight"
  (5). They are judgment calls about which side of a stroke should hold, not
  construction faults.
- **FILL 0.5** is a midpoint between two designs: a counter shrinks to its centre
  while a detail's knockout grows from its centre. It reads oddly (Material's
  house shows a small house inside). This is the open FILL-midpoint decision.
- **A cut ring loses its FILL flood**, because its pieces are open strokes. Mark
  the cut ring's parent shape solid, or accept an outline at FILL 1.
- **Not built yet:** cuts through filled shapes, and two cutters on one stroke.
  Both block with a plain message.
- The learned anchor rule from research 07–09 was trained without knockouts.
  The app doesn't use that rule yet, so retraining it is research work for later.
