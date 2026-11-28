# Sample sets

Openly licensed icon sets the app offers as samples (New set → "Or try a sample set"),
so people can see how Variance handles sets they know. Each folder keeps its upstream
`LICENSE` file. `samples.json` lists them and where each came from.

| Folder | Set | License | What it tests |
|---|---|---|---|
| `lucide/` | Lucide | ISC | Strokes that import exactly |
| `tabler/` | Tabler Icons | MIT | The same concepts, drawn differently |
| `heroicons/` | Heroicons | MIT | Thinner (1.5 px) strokes |
| `phosphor/` | Phosphor Icons (regular) | MIT | Filled outlines, kept as solids |
| `material-symbols/` | Material Symbols (outlined) | Apache 2.0 | Filled outlines, scored against Google's wght 100 and 700 drawings in `refs/` |

The four newer sets use the same 38 concepts under Lucide's file names (for example
Material's `home` is saved as `house.svg`), so icons line up across sets.

The Material Symbols references are Google's published SVGs, used only to score against.
They are not Variance's numbers and are not shipped in any font Variance builds.
