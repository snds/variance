"""The worst-offender test set: 8 icons per library, scored at every weight.

    python bench/worst.py <cache dir> <work dir> [--rules] [--fit] [set ...]

Material and Phosphor's eight are the ones "Where Weights Break" named
(2026-11-30): their worst after Fit against the designer's own thin and bold.
Lucide, Tabler and Heroicons have no designer bold, so theirs are the eight
whose structure breaks earliest in our own bold (bench/structure.py).

For every icon and weight: the two-way edge score against the designer's
drawing where there is one (Material ships 100 to 700 in steps of 100,
Phosphor thin, light and bold), and the pieces and holes against wght 400.
Fit only ever sees wght 100 and 700; the weights between are a test of what
the font draws. Writes <work dir>/worst[-rules][-fit].json.
"""
import json, os, sys
from multiprocessing import Pool
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from variance import project as P, raster as R, model as M
from bench import structure as SS

WORST = {
    "material": ["transition_fade", "location_city", "tablet", "arrows_more_down", "lasso_select",
                 "lift_to_talk", "wb_shade", "flutter"],
    "phosphor": ["lock-laminated-open", "tornado", "circle-half-tilt", "circle-half", "thermometer-hot",
                 "globe-stand", "stack-overflow-logo", "motorcycle"],
    "lucide": ["plane-off", "bike", "bot-off", "bug-off", "fish", "mic-off", "umbrella-off", "align-end-vertical"],
    "tabler": ["album-off", "bolt-off", "brand-hbo", "cactus-off", "highlight-off", "radioactive-off", "scale-off",
               "subtitles-off"],
    "heroicons": ["academic-cap.16-solid", "building-library.24-solid", "cake.24-solid", "globe-europe-africa.24-outline",
                  "scissors.24-solid", "user-group.24-outline", "academic-cap.24-outline", "briefcase.24-solid"],
}
WEIGHTS = (100, 200, 300, 400, 500, 600, 700)
FIT_AT = (100, 700)          # what Fit and the weight curve may read

def files(cache, sid, name):
    """(source path, {wght: designer drawing}) for one icon."""
    if sid == "material":
        p = lambda w: os.path.join(cache, f"material-{w}", "package", "outlined", name + ".svg")
        return p(400), {w: p(w) for w in WEIGHTS if w != 400 and os.path.exists(p(w))}
    if sid == "phosphor":
        a = os.path.join(cache, "phosphor", "package", "assets")
        refs = {100: os.path.join(a, "thin", f"{name}-thin.svg"), 200: os.path.join(a, "light", f"{name}-light.svg"),
                700: os.path.join(a, "bold", f"{name}-bold.svg")}
        return os.path.join(a, "regular", name + ".svg"), refs
    if sid == "lucide": return os.path.join(cache, "lucide", "package", "icons", name + ".svg"), {}
    if sid == "tabler": return os.path.join(cache, "tabler", "package", "icons", "outline", name + ".svg"), {}
    base, style = name.split(".")
    return os.path.join(cache, "heroicons", "package", style.replace("-", "/", 1), base + ".svg"), {}

# Phosphor's light is drawn at about wght 229 on our axis (Where Weights Break)
PHOSPHOR_LIGHT = 229

def build(cache, work, sid, tag):
    root = os.path.join(work, f"worst-{sid}{tag}")
    st = P.Set.create(root, f"Worst {sid}")
    tests = {}
    for name in WORST[sid]:
        src, refs = files(cache, sid, name)
        slug = P.slug(name + ".svg")
        st.add_icon(name + ".svg", open(src).read())
        for w, p in refs.items():
            if w in FIT_AT: st.add_reference(slug, w, open(p).read())
        tests[slug] = {(PHOSPHOR_LIGHT if sid == "phosphor" and w == 200 else w): p for w, p in refs.items()}
    return st, tests

def score_icon(st, name, tests):
    ic = st.icon(name); out = {"name": name, "weights": {}}
    base = SS.topology(SS.at(ic, 400, st.style))
    alt = getattr(ic, "alt", None)
    if alt is not None:
        # past the swap the alternate is the glyph: its structure is the bar there
        base_alt = SS.topology(R.mask([c for c, _ in alt.outline({"wght": 400, "FILL": 0}, st.style)]))
        out["alternate"] = {"from": ic.alt_from, "steps": [s["why"] for s in st.settings(name)["alternate"]["steps"]]}
    ws = sorted(set(WEIGHTS) | set(tests))
    for w in ws:
        m = SS.at(ic, w, st.style)
        b = base_alt if alt is not None and w >= ic.alt_from else base
        row = {"topo": SS.topology(m), "same": SS.topology(m) == b}
        if w in tests:
            ref = R.mask(R.drawing_polys(open(tests[w]).read()))
            e1, e2 = R.edge_score(m, ref), R.edge_score(ref, m)
            row["edge"] = min(e1 or 0, e2 or 0); row["ref_topo"] = SS.topology(ref)
        out["weights"][str(w)] = row
    return out

def _job(a):
    root, name, tests, rules, fit, sid = a
    st = P.Set(root)
    if rules and fit and st.references(name):
        from variance import rules as RU
        RU.apply_with_fit(st, name)              # rules only where they help against the drawing
    else:
        if rules:
            from variance import rules as RU
            RU.apply(st, name)
        if fit and st.references(name):
            from variance import fit as FT
            FT.fit_placement(st, name)
    if rules and fit and st.references(name):
        # structure: an alternate past a weight where the designer's drawing
        # has different parts (alternates.py)
        from variance import alternates as AL
        AL.apply(st, name)
    return score_icon(st, name, tests)

def run(cache, work, sets, rules=False, fit=False):
    tag = ("-rules" if rules else "") + ("-fit" if fit else "")
    res = {}
    for sid in sets:
        st, tests = build(cache, work, sid, tag)
        if any(st.references(n) for n in st.names()):
            from variance import fit as FT
            FT.fit_weight_curve(st, st.names())
        with Pool(4) as pool:
            res[sid] = pool.map(_job, [(st.root, n, {int(k): v for k, v in tests[n].items()}, rules, fit, sid) for n in st.names()])
    json.dump(res, open(os.path.join(work, f"worst{tag}.json"), "w"), indent=1)
    return res

def passes(row, w):
    r = row["weights"].get(str(w))
    if r is None: return None
    return (r["edge"] >= 0.99) if "edge" in r else r["same"]

if __name__ == "__main__":
    args = sys.argv[1:]
    rules = "--rules" in args; fit = "--fit" in args
    args = [a for a in args if not a.startswith("--")]
    res = run(args[0], args[1], args[2:] or list(WORST), rules, fit)
    for sid, rows in res.items():
        allw = sum(all(passes(r, int(w)) is not False for w in r["weights"]) for r in rows)
        print(sid, f"{allw}/{len(rows)} clean at every weight")
        for r in rows:
            print("  ", r["name"], " ".join(f"{w}:{'%.0f%%' % (100 * v['edge']) if 'edge' in v else ''}{'' if v['same'] else '*'}" for w, v in r["weights"].items()))
