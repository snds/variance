"""Rebuild outlined icons from design intent, then score them at every weight.

    python -m bench.intent <cache dir> <work dir> [set ...] [--names a,b] [--n N]

An outlined icon (Phosphor, Material, Heroicons solid) arrives as filled
shapes. Today Variance keeps those as solids and moves their edges with
weight. A designer rebuilding the icon would do what research 05's fitter
does: find the strokes the shape was drawn with (a centre line and a pen),
treat a filled shape as an outline with a fill, and make the cut-outs
booleans. This bench runs that fitter (prototype/rebuild/extract.py), turns
its parts into a Variance source, and scores the result exactly as
bench/worst.py scores the plain import, with the rules and Fit on.

A rebuild is used only where it reproduces the drawing at wght 400 (IoU
0.99, the same bar as every import); otherwise the icon keeps its solids.
Writes <work dir>/intent-<set>.json.
"""
import json, os, re, sys
from multiprocessing import Pool
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "prototype", "rebuild"))
import pathops
from fontTools.pens.transformPen import TransformPen
from fontTools.svgLib.path.parser import parse_path
from variance import project as P, raster as R, source as S
from bench import worst as W

# the pen each set draws with, and how its corners and ends are made
STYLE = {"phosphor": ("round", "round"), "material": ("butt", "miter"), "heroicons": ("round", "round")}


def outline_up(parts):
    """The ink of an imported (solid) icon as one pathops path, y up for the fitter."""
    ink, ko = pathops.Path(), pathops.Path()
    for p in parts:
        if p["kind"] != "solid" or (p.get("role") or {}).get("hidden"): continue
        q = pathops.Path(); parse_path(p["d"], TransformPen(q.getPen(), (1, 0, 0, -1, 0, S.EM)))
        q.fillType = pathops.FillType.WINDING; q.simplify()
        if (p.get("role") or {}).get("knockout"): ko = pathops.op(ko, q, pathops.PathOp.UNION)
        else: ink = pathops.op(ink, q, pathops.PathOp.UNION)
    return pathops.op(ink, ko, pathops.PathOp.DIFFERENCE)


def _flip(d):
    """Path data from the fitter's y-up grid to the source's y-down grid.
    Arcs become curves; an open centre line stays open."""
    from fontTools.pens.svgPathPen import SVGPathPen
    pen = SVGPathPen(None, ntos=lambda v: f"{v:.2f}".rstrip("0").rstrip("."))
    parse_path(d, TransformPen(pen, (1, 0, 0, -1, 0, S.EM)))
    return pen.getCommands()


def to_variance(parts, W0):
    """The fitter's parts as Variance parts (y down, roles in Variance's words)."""
    out = []
    for i, p in enumerate(parts):
        if p.get("patch") and p["patch"].get("area", 0) < 4: continue
        role = {"knockout": True} if (p.get("role") or {}).get("knockout") else {}
        pid = re.sub(r"[^a-z0-9_-]", "", p["id"].lower()) or f"p{i}"
        if p["kind"] == "stroke":
            w = p["width"] + (p.get("extra") or 0.0) if p.get("dot") else p["width"]
            out.append({"id": pid, "kind": "stroke", "d": _flip(p["d"]), "width": round(w, 2),
                        "cap": p.get("cap", "round"), "join": p.get("join", "round"), "role": role})
        else:
            out.append({"id": pid, "kind": "solid", "d": _flip(p["d"]), "role": role})
    return out


def rebuild_icon(st, name, sid):
    """Rebuild one imported icon in place. Returns a short report."""
    import extract as X
    ic = st.icon(name); W0 = ic.solid_weight()
    if any(p["kind"] == "stroke" for p in ic.parts):
        from variance import intent as IN, model as M
        new, rep = IN.rebuild_off(ic.parts)
        if rep is None: return {"rebuilt": False, "why": "no slash gaps"}
        t = M.Icon(name, new, {}); t.curve = ic.curve
        a = R.mask([c for c, _ in t.outline({"wght": 400, "FILL": 0}, st.style)]); b = R.source_mask(ic.parts)
        iou = float((a & b).sum() / max((a | b).sum(), 1))
        if iou < 0.99: return {"rebuilt": False, "why": f"default IoU {iou:.3f}", **rep}
        st.save_source(name, new); st.save_settings(name, {})
        return {"rebuilt": True, "iou": round(iou, 4), **rep}
    cap, join = STYLE.get(sid, ("round", "round"))
    up = outline_up(ic.parts)
    contours = __import__("source").to_contours(up)
    if cap == "round":
        # research 06: pen-drawn sets fit best with round-ended centre lines
        # (the exact-fit v2 path assumes butt ends)
        X.stroke_parts_v2 = lambda mask, outline, W_, grid, join_, prefix: X.stroke_parts_from_mask(mask, W_, grid, "round", join_, prefix)
    parts, _ = X.rebuild(contours, W0, grid=0, cap=cap, join=join)
    if os.environ.get("PATCH", "1") == "1":
        # what the strokes don't explain stays as drawn: a filled patch (or a
        # cut-out) that moves with weight like any solid. A designer would
        # nudge these by hand.
        import residual as RS
        parts, _ = RS.close_gap(parts, contours, W0)
    vp = to_variance(parts, W0)
    n_str = sum(p["kind"] == "stroke" for p in vp)
    if not n_str: return {"rebuilt": False, "why": "no strokes found"}
    a = R.source_mask(vp); b = R.source_mask(ic.parts)
    iou = float((a & b).sum() / max((a | b).sum(), 1))
    if iou < 0.99: return {"rebuilt": False, "why": f"default IoU {iou:.3f}", "strokes": n_str}
    st.save_source(name, vp); st.save_settings(name, {})          # settings name the old parts
    from fontTools.pens.areaPen import AreaPen
    patch = sum(abs(p["patch"]["area"]) for p in parts if p.get("patch")); ink = float(b.sum()) * (960 / R.RES) ** 2
    return {"rebuilt": True, "iou": round(iou, 4), "strokes": n_str, "solids": len(vp) - n_str, "W": round(W0, 1),
            "patch_share": round(patch / max(ink, 1), 3)}


def _job(a):
    root, name, tests, sid, intent = a
    st = P.Set(root)
    rep = {"rebuilt": False}
    if intent:
        try: rep = rebuild_icon(st, name, sid)
        except Exception as e: rep = {"rebuilt": False, "why": f"{type(e).__name__}: {e}"[:160]}
    out = W._job((root, name, tests, True, bool(tests), sid))
    out["intent"] = rep
    return out


if __name__ == "__main__":
    args = sys.argv[1:]; names = None
    if "--names" in args: i = args.index("--names"); names = args[i + 1].split(","); del args[i:i + 2]
    sweep = "--sweep" in args; args = [a for a in args if a != "--sweep"]
    cache, work = args[:2]; sets = args[2:] or ["phosphor", "material", "heroicons"]
    for sid in sets:
        sel = names or W.WORST[sid]
        if sweep:
            from bench import score as SC
            sel = [n for n, _, _, _ in SC.sources(cache, sid, 1000)]
            if sid in ("lucide", "tabler"): sel = [n for n in sel if "-off" in n]
        if sid == "heroicons" and not names: sel = [n for n in sel if "solid" in n]
        if sid in ("lucide", "tabler") and not names: sel = [n for n in sel if n.endswith("-off")]
        res = {}
        for tag, intent in (("plain", False), ("intent", True)):
            root = os.path.join(work, f"intent-{sid}-{tag}" + ("-sweep" if sweep else ""))
            import shutil
            if os.path.isdir(root): shutil.rmtree(root)            # this bench's own scratch set
            st = P.Set.create(root, f"Intent {sid}"); tests = {}
            for n in sel:
                src, refs = W.files(cache, sid, n); slug = P.slug(n + ".svg")
                st.add_icon(n + ".svg", open(src).read())
                for w, p in refs.items():
                    if w in W.FIT_AT: st.add_reference(slug, w, open(p).read())
                tests[slug] = {(W.PHOSPHOR_LIGHT if sid == "phosphor" and w == 200 else w): p for w, p in refs.items()}
            if any(st.references(x) for x in st.names()):
                from variance import fit as FT
                FT.fit_weight_curve(st, st.names())
            with Pool(4) as pool:
                res[tag] = pool.map(_job, [(root, x, tests[x], sid, intent) for x in st.names() if x in tests])
        json.dump(res, open(os.path.join(work, f"intent-{sid}" + ("-sweep" if sweep else "") + ".json"), "w"), indent=1)
        pl = {r["name"]: r for r in res["plain"]}
        print(sid)
        for r in res["intent"]:
            p = pl[r["name"]]
            def s(x): return " ".join(f"{w}:{'%.0f' % (100 * v['edge']) if 'edge' in v else ''}{'' if v['same'] else '*'}" for w, v in x["weights"].items())
            print(f"  {r['name']:28} {r['intent']}")
            print(f"     plain  {s(p)}\n     intent {s(r)}", flush=True)
