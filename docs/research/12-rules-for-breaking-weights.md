# 12 · Rules for breaking weights

_Research note · 2026-11-30_

**Answer first.** At heavy and light weights, parts of an icon run into each
other: two lines merge, a slash closes onto a line end, a row of bars becomes
a block. Three rules now redraw those spots the way Material's and Phosphor's
designers do, as ordinary source settings. A fourth tool, alternates, handles
the cases no setting can fix: it swaps in a simpler glyph past wght 550.

On the 40 worst icons from [Where weights break](https://claude.ai/artifact/AxQtPD7g9YYQ6nAJQ1cSUU),
**18 of 40 are now clean at every weight**. None were before. On the
1000-icon samples, the rules fix **816 icons and break 48**
(table below). Every break is in Material or Phosphor, where a rule can
hold open a gap that this designer closed; Lucide, Tabler, and Heroicons
break none. What is still out of reach: Material's thin weights, where the
designer reshapes parts rather than thinning them.

Before/after strips for all 40: [Rules for breaking weights](https://claude.ai/artifact/2ixJD2GfYPXZsWwPtksm9x).

## What designers do

Read from the designers' own drawings, on the same 1000 icons per set as
[research 11](11-scoreboard-1000-per-set.md) (`bench/designers.py`):

| Set | Weight | Same pieces and holes as regular | Line weight | Narrowest gap |
|---|---|---|---|---|
| Material | 100 | 990 / 1000 | ×0.40 | ×1.22 |
| Material | 700 | 992 / 1000 | ×1.60 | **×0.94** |
| Phosphor | thin | 992 / 1000 | ×0.53 | ×1.45 |
| Phosphor | bold | 913 / 1000 | ×1.53 | **×0.77** |

"Narrowest gap" is the median, over icons, of the narrowest gap between two
pieces at that weight divided by the regular's. Two things follow.

- **Gaps barely close.** Material's bold keeps 94% of each gap; Phosphor's
  keeps 77%. The line gets heavier and the gap mostly doesn't, so the extra
  weight goes to the side of a line that faces away from the gap.
- **Parts rarely change, but when they do, it's at bold.** Material almost
  never changes an icon's parts. Phosphor's bold drops a piece in 34 icons
  and fills a hole in 52: a row of four bars becomes three, a small counter
  fills in.

Our own generator thickened every line evenly on both sides, so a gap of one
line width closed at 700. That is the whole failure in most of the worst 40.

## The rules

Each rule reads the source at wght 400 and writes settings the editor already
has: a side's width, an end's length, an edge's move. Each is tagged
`by: "rule:<name>"`, so the editor can show it and a designer can change it.
Nothing draws a second master. Code: `variance/rules.py`.

| Rule | What it does | Where the number comes from |
|---|---|---|
| **Keep gaps** | At wght 700, a side of a line (or an end, or the edge of a filled shape) that faces a gap holds still. The line grows on its free side instead. The gap ends at no less than the set's ratio of its regular width. | 0.94 for Material, 0.77 for Phosphor. Sets with no designer bold use 0.77 (hand-drawn uniform strokes, like Phosphor). |
| **Keep joins** | At wght 100, a line's end that touches other ink at regular (a leg meeting a body) reaches on by the change in width, so it still touches. | Geometry: both lines thin by the same amount. |
| **Keep bridges** | At wght 100, the narrow neck of a filled shape thins in proportion to itself rather than by the full line change, so it never vanishes. | The set's own weight curve at 100. |

A gap is found two ways: a ray straight out from the line, and a distance
field to "everything else" (one per contour), which catches a gap met at an
angle, like a slash stopping short of a line.

**The guard.** A held side can open a pinhole where two lines join. The first
sweep showed this on 21 Lucide icons (`grab`, `save`, `paintbrush`, …). Now
the rules can't break a weight that was clean without them. If the full set
breaks one, each part's rules are tried alone, and kept only if they break
nothing. With the guard, Lucide's breaks went from 21 to 0 and every fix
stayed.

**Against a drawing, the drawing decides.** A rule's ratio is the set's
median, and one designer sometimes closes a gap the median keeps open. So
where an icon has the designer's own thin and bold, Fit to reference runs
with the rules and without them, and the icon keeps whichever lands closer
(`rules.apply_with_fit`). This cut the icons the rules broke from 26 to 10 on
Phosphor and from 68 to 38 on Material, while keeping 134 of 135 fixes.

## Alternates: when the parts must change

A variable font's masters must share every point. So a rule that removes a
bar, or fills a counter, can't be a setting on one glyph. It ships as an
**alternate**: a second glyph, built from the source by a pure recipe, that
the font swaps in past wght 550 (a designspace rule, compiled to an `rvrn`
feature variation). Code: `variance/alternates.py`.

| Recipe step | What it does | Example |
|---|---|---|
| **Drop and respace** | Finds a row of repeated parts (even pitch, same size), drops one or more, and spreads the rest across the same span. | Phosphor `tornado`: 5 bars to 3. `stack-overflow-logo`: drops one bar. |
| **Rebar** | For a shape with a row of slots, recuts it with one fewer bar, evenly spaced. | Phosphor `lock-laminated-open`: 4 bars to 3. `circle-half`: 3 to 2. |
| **Merge** | Joins two parts that touch at bold into one. | |
| **Fill** | Fills a small counter. | |

Where the designer has a bold drawing, the recipe is chosen against it, and
the alternate is kept only if it scores better than the fitted glyph. Where
there is no drawing (Lucide, Tabler, Heroicons) nothing chooses a recipe yet.

**This goes past the v1 plan.** The [decision log](../decisions.md) says
"Small sizes: collapse only in v1. Alternate constructions come later." The
weight alternates here are the same mechanism, built early because the worst
Phosphor icons can't match without them. It's Sean's call whether they ship in
v1 or wait.

## Fit can't change the parts

[Fit to reference](09-all-masters-and-fit.md) moves edges to match a designer
drawing. On `lift_to_talk` it found edge moves of ±100 units that scored well
and tore the outline into a band. Fit now refuses any result whose pieces and
holes match neither the designer's drawing nor the plain generated master. If
the best result drops some edge moves, they are added back one at a time,
biggest first, while the result still passes.

## Results: the worst 40

"Clean" means: where the designer drew this weight (Material 100 to 700,
Phosphor thin and bold), 99% of edges within 0.25 px of the drawing. Elsewhere,
the same visible pieces and holes as wght 400 (area ≥ 0.25 px², so pinholes
don't count).

| Set | Icon | Weights clean | Worst edge score (designer weights) | Clean at every weight | Note |
|---|---|---|---|---|---|
| Material | `arrows_more_down` | 4 → 4 of 7 | 72% → 72% | no |  |
| Material | `flutter` | 3 → 4 of 7 | 81% → 81% | no |  |
| Material | `lasso_select` | 5 → 5 of 7 | 72% → 73% | no |  |
| Material | `lift_to_talk` | 1 → 1 of 7 | 77% → 85% | no |  |
| Material | `location_city` | 4 → 4 of 7 | 68% → 68% | no |  |
| Material | `tablet` | 4 → 6 of 7 | 71% → 98% | no |  |
| Material | `transition_fade` | 2 → 7 of 7 | 34% → 100% | yes |  |
| Material | `wb_shade` | 3 → 7 of 7 | 85% → 100% | yes |  |
| Phosphor | `circle_half` | 5 → 6 of 8 | 69% → 88% | no | alternate |
| Phosphor | `circle_half_tilt` | 5 → 5 of 8 | 68% → 87% | no | alternate |
| Phosphor | `globe_stand` | 7 → 8 of 8 | 72% → 100% | yes |  |
| Phosphor | `lock_laminated_open` | 7 → 8 of 8 | 58% → 100% | yes | alternate |
| Phosphor | `motorcycle` | 6 → 7 of 8 | 76% → 78% | no |  |
| Phosphor | `stack_overflow_logo` | 7 → 8 of 8 | 75% → 100% | yes | alternate |
| Phosphor | `thermometer_hot` | 6 → 7 of 8 | 69% → 76% | no | alternate |
| Phosphor | `tornado` | 6 → 8 of 8 | 60% → 100% | yes | alternate |
| Lucide | `align_end_vertical` | 6 → 7 of 7 | n/a | yes |  |
| Lucide | `bike` | 4 → 6 of 7 | n/a | no |  |
| Lucide | `bot_off` | 4 → 7 of 7 | n/a | yes |  |
| Lucide | `bug_off` | 2 → 7 of 7 | n/a | yes |  |
| Lucide | `fish` | 5 → 7 of 7 | n/a | yes |  |
| Lucide | `mic_off` | 5 → 7 of 7 | n/a | yes |  |
| Lucide | `plane_off` | 5 → 5 of 7 | n/a | no |  |
| Lucide | `umbrella_off` | 5 → 7 of 7 | n/a | yes |  |
| Tabler | `album_off` | 4 → 5 of 7 | n/a | no |  |
| Tabler | `bolt_off` | 2 → 4 of 7 | n/a | no |  |
| Tabler | `brand_hbo` | 4 → 7 of 7 | n/a | yes |  |
| Tabler | `cactus_off` | 3 → 6 of 7 | n/a | no |  |
| Tabler | `highlight_off` | 4 → 4 of 7 | n/a | no |  |
| Tabler | `radioactive_off` | 1 → 2 of 7 | n/a | no |  |
| Tabler | `scale_off` | 4 → 6 of 7 | n/a | no |  |
| Tabler | `subtitles_off` | 4 → 6 of 7 | n/a | no |  |
| Heroicons | `academic_cap_16_solid` | 2 → 3 of 7 | n/a | no |  |
| Heroicons | `academic_cap_24_outline` | 6 → 7 of 7 | n/a | yes |  |
| Heroicons | `briefcase_24_solid` | 3 → 7 of 7 | n/a | yes |  |
| Heroicons | `building_library_24_solid` | 3 → 7 of 7 | n/a | yes |  |
| Heroicons | `cake_24_solid` | 3 → 6 of 7 | n/a | no |  |
| Heroicons | `globe_europe_africa_24_outline` | 4 → 7 of 7 | n/a | yes |  |
| Heroicons | `scissors_24_solid` | 2 → 6 of 7 | n/a | no |  |
| Heroicons | `user_group_24_outline` | 4 → 7 of 7 | n/a | yes |  |

| Set | Clean at every weight |
|---|---|
| Material | 2 / 8 |
| Phosphor | 4 / 8 |
| Lucide | 6 / 8 |
| Tabler | 1 / 8 |
| Heroicons | 5 / 8 |
| **All** | **18 / 40** |

### Still out of reach

- **Material's thin weights.** `arrows_more_down`, `location_city`,
  `lasso_select`, and `flutter` are clean on parts but 68 to 81% on edges at
  wght 100 to 300. The designer reshapes parts there (shorter arrows, wider
  windows). That is a redraw, so it needs a person or a fitted setting per
  icon.
- **Heroicons solid at thin weights.** The line weight we infer for blob art
  is too large, so thin solids come out rough.
- **Phosphor `thermometer-hot`, `motorcycle`, `circle-half-tilt`.** The bold
  fills one counter, or reshapes, in ways no recipe yet covers.
- **The Material wght 200 dip** is the weight curve, not the rules. An axis
  remap (`avar`) fixes it. Not built in this round.

## Results: 1000 icons per set

Clean at every weight, before and after the rules, on the same 1000 icons
per set as research 11. Material and Phosphor are scored with Fit to
reference in both columns. For those two, the after column is the full sweep with
the guarded rules, then the icons whose result changed run again with
`apply_with_fit`.

| Set | Before | After | Fixed | Broke |
|---|---|---|---|---|
| Material | 595 / 1000 | **645 / 1000** | 88 | 38 |
| Phosphor | 787 / 1000 | **823 / 1000** | 46 | 10 |
| Lucide | 807 / 1000 | **927 / 1000** | 120 | 0 |
| Tabler | 472 / 1000 | **840 / 1000** | 368 | 0 |
| Heroicons | 653 / 1000 | **847 / 1000** | 194 | 0 |

## Reproduce

```sh
python3 bench/fetch.py <cache>                                  # sources and designer drawings
python3 bench/designers.py <cache> <work>                       # the designer table
python3 -m bench.worst <cache> <work> lucide tabler heroicons --rules
python3 -m bench.worst <cache> <work> material phosphor --rules --fit
python3 -m bench.sweep <cache> <work> after --rules --fit       # the 1000-icon table
python3 -m unittest discover -s tests
```

Builds stay reproducible with alternates in them: a rebuild with no source
change gives the same SHA-256 (`tests/test_rules.py`).
