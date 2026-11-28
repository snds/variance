"""Checks, findings, status and risk for one icon.

Blocking gates fail export; warnings send the icon to the review queue.
Every finding names the part, the location and, where there is one, the
control that owns it, so the editor can open on it.
"""
import math
import numpy as np
from scipy.spatial import cKDTree
from . import geom, model as M, raster as R

def _f(sev, code, text, part=None, loc=None, ci=None, si=None, control=None, where=None, **extra):
    """`where` is the spot on the glyph, in em units (960 box, y down), so the
    app can number it on the canvas. `value` (px) is what a fix should move."""
    w = [round(float(where[0]), 1), round(float(where[1]), 1)] if where is not None else None
    return dict({"severity": sev, "code": code, "text": text, "part": part, "loc": loc, "ci": ci, "si": si,
                 "control": control, "where": w}, **extra)

def _mid(pts):
    pts = np.asarray(pts); return pts.mean(axis=0)

def _held_contours(ic):
    """(part, ci) pairs where the designer has pinned or set a side by hand."""
    out = set()
    for pid, segs in (ic.settings.get("sides") or {}).items():
        for key, e in segs.items():
            if e.get("hold") or e.get("amount"):
                out.add((pid, int(key.split(".")[0])))
    return out

DRIFT_WARN, DRIFT_BLOCK = 400, 4000     # pixels at 480: 1 px² and 10 px² at 24 px

REASONS = {
    "drift": "Doesn't match the drawing",
    "compat": "Masters don't match",
    "unsupported": "Cut can't be built",
    "unclean": "Knockout doesn't cut cleanly",
    "thin": "Stroke too thin",
    "counter": "Counter closes",
    "gap": "Gap too tight",
    "unsure": "Rule unsure",
    "score": "Low score vs reference",
    "fill-detail": "Detail lost at FILL 1",
    "stale": "Fix lost its part",
}

def findings(st, name, ic=None):
    """All findings for an icon in a set `st` (project.Set). Pass `ic` to check
    trial settings without saving them (the app's live preview)."""
    ic = ic or st.icon(name); style = st.style; out = []
    th = st.meta.get("thresholds", {})
    min_w = th.get("min_width_px", 0.5) * 40; min_gap = th.get("min_gap_px", 0.5) * 40
    locs = M.masters()
    outs = {(l["wght"], l["FILL"]): ic.outline(l, style) for l in locs}

    # blocking: masters must share structure (true by construction; checked anyway)
    base = [len(c) for c, _ in outs[(400, 0)]]
    for k, o in outs.items():
        if [len(c) for c, _ in o] != base:
            out.append(_f("block", "compat", f"Point counts differ at wght {k[0]} FILL {k[1]}; the font can't interpolate.", loc={"wght": k[0], "FILL": k[1]}))
            break
    # cuts and knockouts: built with fixed structure (construct.py); block
    # only what that construction can't do, and check every master draws
    # what the booleans would
    plan = ic.plan(style)
    for cid, sid in plan["solid_hits"]:
        out.append(_f("block", "unsupported", f"`{cid}` cuts the filled shape `{sid}`. Cuts through filled shapes aren't built yet; "
                      f"draw `{sid}` as a stroke, or move the cut.", part=cid, other=sid))
    for kind, tid, cid in plan["issues"]:
        out.append(_f("block", "unsupported", f"`{tid}` is cut by more than one cutter (`{cid}` and another). Only one cutter per stroke is built yet.",
                      part=tid, other=cid))
    for kind, pid, ci, w in sorted(ic.issues):
        out.append(_f("block", "compat", f"The cut through `{pid}` crosses it a different number of times at wght {w} than at 400, "
                      "so its pieces can't match. Move the cutter or the stroke so they cross the same way at every weight.",
                      part=pid, loc={"wght": w, "FILL": 0}, ci=ci))
        break
    for l in locs:
        bad = clean(ic, outs[(l["wght"], l["FILL"])], style, l)
        if bad is not None:
            out.append(_f("block", "unclean", f"At wght {l['wght']} FILL {l['FILL']} the font would draw {bad / 400:.1f} px² (at 24 px) differently "
                          "from the intended shape: ink in a cut's gap, or a knockout over two overlapping parts or past the ink's edge.",
                          loc=dict(l)))
            break
    # the default master must look like the drawing it came from
    extra, missing, where = drift(ic, outs[(400, 0)], style)
    worst = max(extra, missing)
    if worst >= DRIFT_BLOCK or worst >= DRIFT_WARN:
        what = (f"{extra / 400:.1f} px² of ink the drawing doesn't have (a counter or hole filled in?)" if extra >= missing
                else f"{missing / 400:.1f} px² of the drawing missing (a thin detail or join lost?)")
        out.append(_f("block" if worst >= DRIFT_BLOCK else "warn", "drift",
                      f"At wght 400 FILL 0 the master doesn't match your drawing: {what}, at 24 px.",
                      loc={"wght": 400, "FILL": 0}, where=where))

    # stale: manual settings that point at parts or segments that no longer exist
    for pid, segs in (ic.settings.get("sides") or {}).items():
        if pid not in ic.sk:
            out.append(_f("warn", "stale", f"A fix was set on `{pid}`, which is no longer in the source. Re-attach or drop it.", part=pid)); continue
        for key in segs:
            ci, si = (int(x) for x in key.split("."))
            if ci >= len(ic.sk[pid]) or si >= len(ic.sk[pid][ci][0]):
                out.append(_f("warn", "stale", f"A fix on `{pid}` segment {key} no longer matches the source.", part=pid, ci=ci, si=si))

    # warnings
    for p in ic.parts:
        if p["kind"] != "stroke": continue
        for ci, (segs, closed, dot) in enumerate(ic.sk[p["id"]]):
            for si in range(len(segs)):
                l, r, why = ic.sides(p, ci, si, 100, style)
                if l + r < min_w:
                    out.append(_f("warn", "thin", f"`{p['id']}` is {(l + r) / 40:.2f} px wide at wght 100 (minimum {min_w / 40:g} px).",
                                  part=p["id"], loc={"wght": 100, "FILL": 0}, ci=ci, si=si, control="sides",
                                  where=geom.bez(segs[si], 0.5), value=round((l + r) / 40, 2), limit=min_w / 40))
                    break

    # counters: area of each counter at wght 700 against the default
    def counters(o):
        return {(i["part"], i["ci"]): abs(geom.signed_area(c)) * (1 if geom.signed_area(c) * geom.signed_area(o0c[(i["part"], i["ci"])]) > 0 else -1)
                for c, i in o if i["role"] == "counter"}
    o0c = {(i["part"], i["ci"]): c for c, i in outs[(400, 0)] if i["role"] == "counter"}
    a0 = {k: abs(geom.signed_area(c)) for k, c in o0c.items()}
    a7 = counters(outs[(700, 0)])
    for k, a in a7.items():
        if a0.get(k, 0) > 0 and a < 0.25 * a0[k]:
            out.append(_f("warn", "counter", f"The counter inside `{k[0]}` shrinks to {max(a, 0) / a0[k]:.0%} of its size at wght 700.",
                          part=k[0], loc={"wght": 700, "FILL": 0}, ci=k[1], control="sides",
                          where=_mid(o0c[k]), value=round(max(a, 0) / a0[k], 2), limit=0.25))

    # gaps between parts that are apart at the default
    def pts_by_part(o):
        d = {}
        for c, i in o:
            if i["role"] == "ink": d.setdefault(i["part"], []).extend(c)
        return {k: np.asarray(v) for k, v in d.items()}
    P0, P7 = pts_by_part(outs[(400, 0)]), pts_by_part(outs[(700, 0)])
    ids = [p["id"] for p in ic.parts if p["id"] in P0]
    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            d0 = cKDTree(P0[a]).query(P0[b])[0].min()
            if d0 < 30: continue     # touching or merged at the default: a merge, not a gap
            dd, ii = cKDTree(P7[a]).query(P7[b]); k = int(np.argmin(dd)); d7 = float(dd[k])
            if d7 < min_gap:
                spot = (P7[b][k] + P7[a][ii[k]]) / 2
                out.append(_f("warn", "gap", f"`{a}` and `{b}` come within {d7 / 40:.2f} px at wght 700 (minimum {min_gap / 40:g} px).",
                              part=b, other=a, loc={"wght": 700, "FILL": 0}, control="sides",
                              where=spot, value=round(d7 / 40, 2), limit=min_gap / 40))

    # FILL: details inside a flooded counter disappear (knockout rule not built yet)
    closed_parts = [(p["id"], ci) for p in ic.parts if p["kind"] == "stroke"
                    for ci, (segs, closed, _) in enumerate(ic.sk[p["id"]]) if closed and not (p.get("role") or {}).get("open")]
    if closed_parts and len(ic.parts) > 1:
        polys = {k: o0c[k] for k in closed_parts if k in o0c}
        for p in ic.parts:
            for ci, (segs, closed, dot) in enumerate(ic.sk[p["id"]]):
                pt = segs[0][0] if segs else dot
                if pt is None: continue
                if (p["id"], ci) in plan["details"] or (p.get("role") or {}).get("knockout") or p["id"] in plan["cutters"]:
                    continue                    # the FILL knockout rule turns it white at FILL 1
                for k, poly in polys.items():
                    if k[0] != p["id"] and _inside(pt, poly):
                        out.append(_f("warn", "fill-detail", f"`{p['id']}` sits inside `{k[0]}`'s counter, so it vanishes at FILL 1. "
                                      "It only partly sits inside, so the FILL knockout rule can't take it. Mark the counter `open`, or move it fully inside or out.", part=p["id"], loc={"wght": 400, "FILL": 1},
                                      where=pt))
                        break
                else: continue
                break

    # rule confidence (anchored only): an open stroke that meets a closed one
    if style == "anchored":
        owners = [(p["id"], geom.bez(s, k / 6)) for p in ic.parts if p["kind"] == "stroke"
                  for segs, closed, _ in ic.sk[p["id"]] if closed for s in segs for k in range(6)]
        closed_pts = [q for _, q in owners]
        if closed_pts:
            tree = cKDTree(np.asarray(closed_pts)); held = _held_contours(ic)
            for p in ic.parts:
                if p["kind"] != "stroke": continue
                for ci, (segs, closed, dot) in enumerate(ic.sk[p["id"]]):
                    if closed or not segs: continue
                    if (p["id"], ci) in held: continue      # the designer decided: no longer a guess
                    ends = [segs[0][0], segs[-1][3]]; dd, ii = tree.query(ends)
                    if min(dd) < p["width"] * 1.2:
                        j = 0 if dd[0] <= dd[1] else 1; si = 0 if j == 0 else len(segs) - 1
                        other, meet = owners[int(ii[j])]
                        out.append(_f("warn", "unsure", f"`{p['id']}` meets a closed shape. The rule keeps it centred, "
                                      "but which side should hold here is a guess.", part=p["id"], loc={"wght": 700, "FILL": 0},
                                      ci=ci, si=si, control="sides", where=ends[j], other=other, toward=[round(meet[0], 1), round(meet[1], 1)]))
                        break

    # reference scores
    for w, path in st.references(name).items():
        try:
            from . import fit as FT
            sc = FT.score(ic, style, w, R.drawing_polys(open(path).read()))
        except Exception as e:  # a bad reference file shouldn't break the icon
            out.append(_f("warn", "score", f"Reference at wght {w} couldn't be read ({e}).", loc={"wght": w, "FILL": 0})); continue
        if sc is not None and sc < st.meta.get("thresholds", {}).get("ref_score", 0.95):
            out.append(_f("warn", "score", f"{sc:.0%} of the reference's edges are within 0.25 px at wght {w}.",
                          loc={"wght": w, "FILL": 0}, control="fit", value=round(sc, 3)))
    return out

def _inside(p, poly):
    from .model import _inside as ins
    return ins(p, poly)

def clean(ic, outline, style, loc=None):
    """Pixels (at 480) where the font's nonzero fill differs from the true
    shape: every ink part, minus every knockout (parts and FILL twins).
    None if they agree. Only icons with knockouts or cuts are checked."""
    from . import raster as R
    if not any(i["role"] == "knockout" for _, i in outline) and not ic.plan(style)["cutters"]:
        return None
    by = {}
    kop = {p["id"] for p in ic.parts if (p.get("role") or {}).get("knockout")}   # from the source, not the outline
    solid = {p["id"] for p in ic.parts if p["kind"] != "stroke"}
    twin = []
    for c, i in outline:
        if i.get("fill_rule"): twin.append(c); continue
        isko = i["role"] == "knockout" or (i["part"] in kop and i["role"] != "counter")
        # a filled shape's holes belong with the shape; a stroke's contours stand alone
        by.setdefault((i["part"], None if i["part"] in solid else i.get("ci"), i.get("piece"), isko), []).append(c)
    ink = np.zeros((R.RES, R.RES), bool); ko = np.zeros_like(ink)
    for (pid, ci, pc, isko), cs in by.items():
        m = R.mask(cs)
        if isko: ko |= m
        else: ink |= m
    # where a FILL twin is open, the FILL rule draws the detail turned over;
    # that area is the rule's own construction and is left out of the compare
    tw = R.mask(twin) if twin else np.zeros_like(ink)
    truth = ink & ~ko
    P = ic.plan(style); cut_targets = {pid for pid, _ in P["cuts"]}
    if cut_targets and loc is not None:
        # a cut's gap must stay clear of the parts it cuts: take the zone out
        # of those parts' ink (the cutter itself keeps its own ink)
        from . import construct as K
        cy, cx = (np.mgrid[0:R.RES, 0:R.RES] + 0.5) * (960.0 / R.RES)
        grid = np.stack([cx.ravel(), cy.ravel()], 1)
        tgt = np.zeros_like(ink)
        for (pid, ci, pc, isko), cs in by.items():
            if pid in cut_targets and not isko: tgt |= R.mask(cs)
        gap = np.zeros_like(ink)
        for cid in {c["cutter"] for c in P["cuts"].values()}:
            cp = next(q for q in ic.parts if q["id"] == cid)
            gap |= K.zone(ic, cp, loc.get("wght", 400), style).inside(grid).reshape(ink.shape)
        rest = np.zeros_like(ink)
        for (pid, ci, pc, isko), cs in by.items():
            if pid not in cut_targets and not isko: rest |= R.mask(cs)
        truth = ((tgt & ~gap) | rest) & ~ko
    font = R.mask([c for c, _ in outline])
    diff = int(((truth ^ font) & ~tw).sum())
    return diff if diff > 40 else None

def cut_gaps(ic, style, w):
    """Pixels (at 480) inside any cutter's zone at wght w: where a cut
    removes ink, which the source drawing doesn't show."""
    from . import construct as K
    P = ic.plan(style); skip = np.zeros((R.RES, R.RES), bool)
    if P["cutters"]:
        cy, cx = (np.mgrid[0:R.RES, 0:R.RES] + 0.5) * (960.0 / R.RES)
        grid = np.stack([cx.ravel(), cy.ravel()], 1)
        for cid in P["cutters"]:
            cp = next(q for q in ic.parts if q["id"] == cid)
            skip |= K.zone(ic, cp, w, style).inside(grid).reshape(skip.shape)
    return skip

def drift(ic, outline, style):
    """How far the default master (wght 400, FILL 0) strays from the source
    as drawn: (extra, missing, where), in pixels at 480 (2 units each).
    extra = ink the source doesn't have (a counter filled in), missing = ink
    the master lost. A cut's gap is left out: the source draws no gaps."""
    from . import construct as K
    src = R.source_mask(ic.parts, skip_hidden=True)
    font = R.mask([c for c, _ in outline])
    skip = cut_gaps(ic, style, 400)
    # edges differ by a pixel or two between any two rasterisers: ignore a
    # 2-pixel band (4 units) along the source's edge
    from scipy import ndimage as ndi
    band = ndi.binary_dilation(src, iterations=2) & ~ndi.binary_erosion(src, iterations=2)
    keep = ~skip & ~band
    extra = font & ~src & keep; missing = src & ~font & keep
    ys, xs = np.nonzero(extra | missing)
    where = (float(xs.mean()) * 2, float(ys.mean()) * 2) if len(xs) else None
    return int(extra.sum()), int(missing.sum()), where

def status(st, name, fs):
    if any(f["severity"] == "block" for f in fs): return "blocked"
    rv = st.settings(name).get("review") or {}
    if any(f["code"] == "stale" for f in fs): return "stale"
    if rv.get("accepted") == st.fingerprint(name): return "reviewed"
    if any(f["severity"] == "warn" for f in fs): return "review"
    return "good"

def risk(fs):
    """Queue order: blocking first, then by how many and how serious the warnings are."""
    w = {"compat": 100, "unsupported": 90, "unclean": 85, "drift": 95, "stale": 60, "counter": 30, "gap": 25, "thin": 20, "score": 20, "unsure": 15, "fill-detail": 8}
    return sum(w.get(f["code"], 5) for f in fs)
