"""Suggested fixes for one finding, each tried before it is offered.

For a finding, build a few candidate settings (pin a side, shorten an end, set
an exact width), apply each to a copy of the icon's settings, re-run the
checks, and report what happened: does it clear the issue, what does the
number become, and does it cause a new issue. Nothing is saved here; the app
applies a candidate's `edits` through the normal edit endpoint.
"""
import copy
import numpy as np
from scipy.spatial import cKDTree
from . import geom, model as M, checks as C

# Issues no setting can fix, in plain words.
NO_FIX = {
    "compat": "The masters can't be matched point for point. This comes from the source drawing: redraw the part, or leave the icon out of builds.",
    "unsupported": "This cut can't be built: a cut through a filled shape, or two cutters on one stroke. Draw the filled shape as a stroke, or merge the cutters into one layer.",
    "unclean": "The knockout or cut draws differently from the booleans. Usually a knockout sits over two overlapping parts; move it so it only covers one, or make it a cut on the part it should remove ink from.",
    "drift": "The master strays from your drawing. If a counter filled in, check the source's holes run opposite to the outside (or re-export with live strokes). If a detail is missing, it may be thinner than the joins allow.",
    "fill-detail": "This detail only partly sits inside the shape around it, so the FILL rule can't tell what to knock out. Move it fully inside, mark the outer shape open, or accept that FILL 1 loses it.",
    "score": "Fit to the drawing turns your reference into settings. Open Fit to compare and apply.",
}

def key(f):
    """Identity of an issue across trials: same kind, same place."""
    loc = f.get("loc") or {}
    return (f["code"], f.get("part"), f.get("other"), f.get("ci"), f.get("si") if f["code"] == "thin" else None, loc.get("wght"), loc.get("FILL"))

def _part(ic, pid):
    return next(p for p in ic.parts if p["id"] == pid)

def side_toward(ic, pid, ci, target):
    """Which side ('left'/'right') of a contour faces `target`, judged at the
    point of the contour nearest to it."""
    segs = ic.sk[pid][ci][0]; best = None
    for s in segs:
        for k in range(9):
            t = k / 8; p = geom.bez(s, t); d = (p[0] - target[0]) ** 2 + (p[1] - target[1]) ** 2
            if best is None or d < best[0]: best = (d, s, t, p)
    _, s, t, p = best; nl = geom.left_of(geom.tangent(s, t))
    return "left" if nl[0] * (target[0] - p[0]) + nl[1] * (target[1] - p[1]) > 0 else "right"

def _nearest_contour(ic, pid, target):
    best = None
    for ci, (segs, closed, dot) in enumerate(ic.sk[pid]):
        pts = [geom.bez(s, k / 6) for s in segs for k in range(7)] or ([dot] if dot else [])
        for p in pts:
            d = (p[0] - target[0]) ** 2 + (p[1] - target[1]) ** 2
            if best is None or d < best[0]: best = (d, ci)
    return best[1] if best else 0

def _pin(pid, ci, side):
    return {"action": "pin", "part": pid, "ci": ci, "si": 0, "side": side, "scope": "along", "all_segments": True}

def _edge_name(ic, pid, ci, side, other=None):
    segs, closed, _ = ic.sk[pid][ci]
    if closed and _part(ic, pid)["kind"] == "stroke":
        return "inner edge" if ic.counter_side(pid, ci) == side else "outer edge"
    return f"edge facing `{other}`" if other else f"{side} edge"

# ---- measuring --------------------------------------------------------------------

def _gap(st, ic, a, b):
    o = ic.outline({"wght": 700, "FILL": 0}, st.style); P = {}
    for c, i in o:
        if i["role"] == "ink": P.setdefault(i["part"], []).extend(c)
    if a not in P or b not in P: return None
    return float(cKDTree(np.asarray(P[a])).query(np.asarray(P[b]))[0].min()) / 40

def measure(st, ic, f):
    """The number a finding is about, measured on `ic` (px, or a ratio)."""
    try:
        if f["code"] == "gap": return round(_gap(st, ic, f["other"], f["part"]), 2)
        if f["code"] == "thin":
            l, r, _ = ic.sides(_part(ic, f["part"]), f["ci"], f["si"], 100, st.style); return round((l + r) / 40, 2)
    except Exception:
        return None
    return None

# ---- candidates -------------------------------------------------------------------

def candidates(st, ic, f):
    code = f["code"]; out = []
    pid = f.get("part"); where = f.get("where")
    if code == "gap" and where:
        for p, other in ((f["part"], f["other"]), (f["other"], f["part"])):
            part = _part(ic, p)
            if part["kind"] != "stroke": continue
            ci = _nearest_contour(ic, p, where); segs, closed, dot = ic.sk[p][ci]
            if not segs: continue
            side = side_toward(ic, p, ci, where)
            out.append((f"Keep the {_edge_name(ic, p, ci, side, other)} of `{p}` still", [_pin(p, ci, side)]))
            if not closed:       # shorten the end nearest the gap, at wght 700
                ends = [segs[0][0], segs[-1][3]]
                which = int(np.argmin([(e[0] - where[0]) ** 2 + (e[1] - where[1]) ** 2 for e in ends]))
                cur = list(ic.ends(part, ci, 700)[0]); need = max(8.0, (f.get("limit", 0.5) - f.get("value", 0)) * 40)
                for amt in (need + 6, need * 2 + 10):
                    e = cur[:]; e[which] = round(cur[which] - amt, 1)
                    out.append((f"Shorten `{p}` at its {'start' if which == 0 else 'end'} by {amt / 40:.2f} px at wght 700",
                                [{"action": "ends", "part": p, "ci": ci, "wght": 700, "start": e[0], "end": e[1]}]))
    elif code == "unsure":
        ci = f.get("ci") or 0
        out.append((f"Keep `{pid}` centred (the rule's guess is right)", [_pin(pid, ci, "centre")]))
        if f.get("toward"):
            near = side_toward(ic, pid, ci, f["toward"]); far = "right" if near == "left" else "left"
            out.append((f"Keep the edge facing `{f['other']}` still", [_pin(pid, ci, near)]))
            out.append((f"Keep the edge away from `{f['other']}` still", [_pin(pid, ci, far)]))
    elif code == "thin":
        part = _part(ic, pid); l, r, _ = ic.sides(part, f["ci"], f["si"], 100, st.style)
        half = f.get("limit", 0.5) * 40 / 2 + 1
        out.append((f"Make `{pid}` {2 * max(l, half) / 40:.2f} px wide at wght 100",
                    [{"action": "amount", "part": pid, "ci": f["ci"], "si": f["si"], "wght": 100, "left": round(max(l, half), 1), "right": round(max(r, half), 1)}]))
        out.append((f"Keep `{pid}` centred", [_pin(pid, f["ci"], "centre")]))
    elif code == "counter":
        ci = f.get("ci") or 0
        for side in ("left", "right"):
            out.append((f"Keep the {_edge_name(ic, pid, ci, side)} of `{pid}` still", [_pin(pid, ci, side)]))
        out.append((f"Keep `{pid}` centred", [_pin(pid, ci, "centre")]))
    elif code == "stale":
        e = {"action": "clear", "part": pid}
        if f.get("ci") is not None: e.update(ci=f["ci"], si=f.get("si"))
        out.append(("Drop the fix and let the rule decide", [e]))
    return out

def suggest(st, name, f):
    """Try each candidate; return them best first, with what each one does."""
    if f["code"] in NO_FIX and f["code"] != "stale":
        return {"fixes": [], "none": NO_FIX[f["code"]]}
    ic0 = st.icon(name); fs0 = C.findings(st, name); k0 = {key(x) for x in fs0}
    before = measure(st, ic0, f)
    rows = []; seen = set()
    for label, edits in candidates(st, ic0, f):
        s = copy.deepcopy(ic0.settings)
        from .server import apply_edit
        for e in edits: apply_edit(st, name, s, e)
        sig = repr(sorted(s.items()))
        if sig in seen: continue        # two labels, same result
        seen.add(sig)
        ic = M.Icon(name, ic0.parts, s); fs = C.findings(st, name, ic); ks = {key(x) for x in fs}
        clears = key(f) not in ks
        new = [x["text"] for x in fs if key(x) not in k0]
        fixed_too = len([k for k in k0 if k not in ks]) - (1 if clears else 0)
        rows.append({"label": label, "edits": edits, "clears": clears, "new": new, "also_fixes": max(0, fixed_too),
                     "before": before, "after": measure(st, ic, f), "issues_after": len(fs)})
    # offer what helps: if anything clears it, drop what doesn't; never offer what makes it worse
    if any(r["clears"] for r in rows): rows = [r for r in rows if r["clears"]]
    rows = [r for r in rows if r["clears"] or r["after"] is None or r["before"] is None or r["after"] > r["before"]]
    # best first: clears with nothing new, then clears, then by the number moved
    rows.sort(key=lambda r: (not r["clears"], len(r["new"]), -(r["also_fixes"]), -((r["after"] or 0) - (r["before"] or 0))))
    return {"fixes": rows[:3], "none": None if rows else "No setting Variance tried clears this one. Try the controls below, or accept it as is.",
            "issues_before": len(fs0)}
