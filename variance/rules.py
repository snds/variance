"""Rules: the judgment calls a designer makes when an icon changes weight,
written as source settings.

Every rule reads the source at the default weight and writes settings the
editor already knows (a side's width, an end's length, an edge's move), tagged
`by: "rule:<name>"`. Nothing here draws a second master: masters still come
from the source by a pure function, and a designer can see and change every
value a rule wrote.

The rules come from what Material's and Phosphor's designers do in their own
thin and bold drawings (bench/designers.py, research 12):

  keep-gaps     A gap between two parts doesn't close. Material's bold keeps
                its narrowest gap at 0.94 of the regular's; Phosphor's at
                0.77. The edges that face a gap hold still, and the stroke
                grows on its other side instead.
  keep-bridges  The dual at thin weights: a narrow neck of a filled shape
                thins in proportion, never to nothing.

Rules that change structure (dropping one of a repeated row, filling a small
counter) can't be settings on one glyph, because a variable font's masters
must share their parts. They are alternates: see alternates.py.
"""
import math
import numpy as np
from . import geom, model as M, raster as R

# How much of a gap's regular width survives at the heaviest weight, from each
# set's own designer drawings (median narrowest gap, bold / regular). Sets with
# no designer bold use Phosphor's: a hand-drawn uniform-stroke set, like them.
GAP_KEEP = {"material": 0.94, "phosphor": 0.77, "default": 0.77}
HEAVY = 700
THIN = 100
SAMPLES = (0.15, 0.27, 0.39, 0.5, 0.61, 0.73, 0.85)
PX = 960.0 / R.RES


def _ink(mask, pts):
    pts = np.asarray(pts, float)
    ix = np.clip((pts[:, 0] / PX).astype(int), 0, R.RES - 1); iy = np.clip((pts[:, 1] / PX).astype(int), 0, R.RES - 1)
    inside = (pts[:, 0] >= 0) & (pts[:, 0] < 960) & (pts[:, 1] >= 0) & (pts[:, 1] < 960)
    return mask[iy, ix] & inside


def gap_from(mask, p, d, limit):
    """Width (units) of the empty run that starts just past edge point p and
    goes along d, ending in ink within `limit`. None if p doesn't face empty
    space there, or nothing is reached (open space isn't a gap)."""
    t = np.arange(1.5, limit + 1.5, 1.0)
    q = np.column_stack([p[0] + d[0] * t, p[1] + d[1] * t])
    hit = _ink(mask, q)
    if hit[0] or hit[1]: return None          # ink right away: an inside corner, not a gap
    k = np.argmax(hit)
    return float(t[k]) if hit[k] else None


def ink_from(mask, p, d, limit):
    """Thickness (units) of the ink run from edge point p inward along d."""
    t = np.arange(1.0, limit + 1.0, 1.0)
    q = np.column_stack([p[0] + d[0] * t, p[1] + d[1] * t])
    out = ~_ink(mask, q)
    k = np.argmax(out)
    return float(t[k]) if out[k] else None


def _contour_d(part, ci):
    """Path data of one contour of a part."""
    sk = geom.contours_of(part["d"])
    segs, closed, dot = sk[ci]
    if dot is not None or not segs: return None
    p = segs[0][0]; out = [f"M{p[0]:.2f} {p[1]:.2f}"]
    for sg in segs: out.append("C" + " ".join(f"{q[0]:.2f} {q[1]:.2f}" for q in sg[1:]))
    if closed: out.append("Z")
    return "".join(out)


class Others:
    """For one element (a contour of a stroke, or a whole filled part), the
    distance from anywhere to the nearest ink of everything else, with the
    direction to it. A gap is often met at an angle (a line's end beside a
    slash), which a ray along the normal misses."""
    def __init__(self, ic):
        from scipy import ndimage as ndi
        self.ic = ic; self.ndi = ndi; self._c = {}
        self.parts = [p for p in ic.parts if not (p.get("role") or {}).get("hidden")]

    def _masks(self):
        """One mask per element, drawn once: a contour of a stroke, or a
        whole filled part. Knockouts take ink away from everything."""
        if not hasattr(self, "_m"):
            self._m = {}; ko = np.zeros((R.RES, R.RES), bool)
            for p in self.parts:
                if (p.get("role") or {}).get("knockout"):
                    ko |= R.source_mask([dict(p, role={})]); continue
                if p["kind"] != "stroke":
                    self._m[(p["id"], None)] = R.source_mask([p]); continue
                for cj in range(len(self.ic.sk[p["id"]])):
                    d = _contour_d(p, cj)
                    if d: self._m[(p["id"], cj)] = R.source_mask([dict(p, d=d)])
                    else:
                        dot = self.ic.sk[p["id"]][cj][2]
                        if dot is not None:
                            self._m[(p["id"], cj)] = R.source_mask([dict(p, d=f"M{dot[0]:.2f} {dot[1]:.2f}L{dot[0]:.2f} {dot[1]:.2f}")])
            self._ko = ko
        return self._m

    def field(self, pid, ci):
        key = (pid, ci)
        if key not in self._c:
            ms = self._masks()
            m = np.zeros((R.RES, R.RES), bool)
            for k, v in ms.items():
                if k != key: m |= v
            m &= ~self._ko
            if not m.any(): self._c[key] = None
            else:
                dist, idx = self.ndi.distance_transform_edt(~m, return_indices=True)
                self._c[key] = (dist * PX, idx)
        return self._c[key]

    def gap(self, pid, ci, p, d, limit, edge_off=0.0):
        """Distance from edge point p to other ink lying toward d (within 60
        degrees of it), or None."""
        f = self.field(pid, ci)
        if f is None: return None
        dist, idx = f
        c, r = int(np.clip(p[0] / PX, 0, R.RES - 1)), int(np.clip(p[1] / PX, 0, R.RES - 1))
        g = float(dist[r, c]) - edge_off
        if g > limit or g <= 1.0: return None
        q = ((idx[1][r, c] + 0.5) * PX, (idx[0][r, c] + 0.5) * PX)
        v = (q[0] - p[0], q[1] - p[1]); L = math.hypot(*v) or 1.0
        return g if (v[0] * d[0] + v[1] * d[1]) / L >= 0.5 else None


def _min(*xs):
    xs = [x for x in xs if x is not None]
    return min(xs) if xs else None


def _side_gap(gaps):
    """One gap for a segment side from its samples: it faces a gap when at
    least two samples reach ink; the narrow end of that is what closes."""
    g = [x for x in gaps if x is not None]
    if len(g) < 2: return None
    return float(np.percentile(g, 25))


def keep_gaps(ic, style, ratio):
    """Settings that keep every gap at `ratio` of its default width or more
    at the heaviest weight. Returns {"sides", "ends", "holds"} to merge into
    the icon's settings, and a list of what it did (for the report)."""
    base = M.Icon(ic.name, ic.parts, {}); base.curve = ic.curve
    mask = R.source_mask(ic.parts, skip_hidden=True)
    oth = Others(base)
    sides, ends, holds, notes, joins = {}, {}, {}, [], {}
    for part in ic.parts:
        role = part.get("role") or {}
        if role.get("hidden") or role.get("knockout"): continue
        pid = part["id"]
        if part["kind"] == "stroke":
            W0 = part["width"]; W = base.width(part, HEAVY); lim = 3.0 * W0
            for ci, (segs, closed, dot) in enumerate(base.sk[pid]):
                if not segs or dot is not None: continue
                for si, sg in enumerate(segs):
                    dl, dr, _ = base.sides(part, ci, si, HEAVY, style)
                    gl, gr = [], []
                    for t in SAMPLES:
                        c = geom.bez(sg, t); n = geom.left_of(geom.tangent(sg, t))
                        pl = (c[0] + n[0] * W0 / 2, c[1] + n[1] * W0 / 2); pr = (c[0] - n[0] * W0 / 2, c[1] - n[1] * W0 / 2)
                        gl.append(_min(gap_from(mask, pl, n, lim), oth.gap(pid, ci, c, n, lim, W0 / 2)))
                        gr.append(_min(gap_from(mask, pr, (-n[0], -n[1]), lim), oth.gap(pid, ci, c, (-n[0], -n[1]), lim, W0 / 2)))
                    g = {"l": _side_gap(gl), "r": _side_gap(gr)}
                    d = {"l": dl, "r": dr}; new = dict(d)
                    for s in ("l", "r"):
                        if g[s] is None: continue
                        allow = W0 / 2 + (1 - ratio) * g[s] / 2      # each side of a gap takes half the closing
                        if d[s] > allow + 0.5: new[s] = allow
                    if new == d: continue
                    # growth a held side gives up goes to the other side when that one is free
                    for s, o in (("l", "r"), ("r", "l")):
                        if new[s] < d[s] and g[o] is None: new[o] = d[o] + (d[s] - new[s])
                    sides.setdefault(pid, {})[f"{ci}.{si}"] = {"amount": {str(HEAVY): [round(new["l"], 1), round(new["r"], 1)]},
                                                               "by": "rule:keep-gaps"}
                    notes.append(("side", pid, ci, si, g))
                if closed: continue
                # keep-joins: an end that runs into other ink at the default (a leg
                # meeting a body) still meets it at the thinnest weight. Both lines
                # thin, so the end reaches on by the change in width.
                Wt = base.width(part, THIN); et = [0.0, 0.0]
                for k, (sg, t, sign) in enumerate(((segs[0], 0.0, -1), (segs[-1], 1.0, 1))):
                    p = geom.bez(sg, t)
                    f = oth.field(pid, ci)
                    if f is None: continue
                    c_, r_ = int(np.clip(p[0] / PX, 0, R.RES - 1)), int(np.clip(p[1] / PX, 0, R.RES - 1))
                    reach0 = W0 / 2 if part.get("cap", "butt") != "butt" else 0.0
                    if f[0][r_, c_] <= reach0 + 1.0:
                        et[k] = round(W0 - Wt, 1)
                if any(et):
                    joins.setdefault(pid, {})[str(ci)] = {str(THIN): et}
                    notes.append(("join", pid, ci, et))
                if part.get("cap", "butt") == "butt": continue
                # open ends: a round or square cap reaches half the width past the end
                e = [0.0, 0.0]; hit = False
                for k, (sg, t, sign) in enumerate(((segs[0], 0.0, -1), (segs[-1], 1.0, 1))):
                    if et[k]: continue                       # a joined end isn't facing a gap
                    p = geom.bez(sg, t); tg = geom.tangent(sg, t); dv = (tg[0] * sign, tg[1] * sign)
                    tip = (p[0] + dv[0] * W0 / 2, p[1] + dv[1] * W0 / 2)
                    gaps = [gap_from(mask, (tip[0] + n * o[0], tip[1] + n * o[1]), dv, lim)
                            for o in ((dv[1], -dv[0]),) for n in (-W0 / 4, 0.0, W0 / 4)]
                    # the round end's whole half circle, toward any other ink
                    gg = _min(_side_gap(gaps), oth.gap(pid, ci, p, dv, lim, W0 / 2))
                    if gg is None: continue
                    sl = (sides.get(pid, {}).get(f"{ci}.{0 if k == 0 else len(segs) - 1}") or {}).get("amount", {}).get(str(HEAVY))
                    wl = sum(sl) if sl else (lambda a: a[0] + a[1])(base.sides(part, ci, 0 if k == 0 else len(segs) - 1, HEAVY, style)[:2])
                    reach = wl / 2                       # how far the cap reaches past the end at HEAVY
                    allow = W0 / 2 + (1 - ratio) * gg / 2
                    if reach > allow + 0.5:
                        e[k] = round(allow - reach, 1); hit = True
                if hit:
                    ends.setdefault(pid, {})[str(ci)] = {str(HEAVY): e}
                    notes.append(("end", pid, ci, e))
        else:
            g0 = base.solid_grow(HEAVY)
            if g0 <= 0: continue
            lim = max(3.0 * base.solid_weight(), 60.0)
            for ci, (segs, closed, dot) in enumerate(base.sk[pid]):
                if not segs or base.degenerate(pid, ci): continue
                hole = ci in base.solid_holes(pid)
                pts0 = [geom.bez(sg, 0) for sg in segs]
                sgn = 1.0 if geom.signed_area(pts0) > 0 else -1.0
                for si, sg in enumerate(segs):
                    gs = []
                    for t in SAMPLES:
                        p = geom.bez(sg, t); n = geom.left_of(geom.tangent(sg, t))
                        n = (n[0] * sgn, n[1] * sgn)             # outward of the contour
                        d = (-n[0], -n[1]) if hole else n         # from ink into empty
                        # which side is empty is read off the mask, not assumed
                        if _ink(mask, [(p[0] + d[0] * 3, p[1] + d[1] * 3)])[0]: d = (-d[0], -d[1])
                        gs.append(_min(gap_from(mask, p, d, lim), oth.gap(pid, None, p, d, lim)))
                    gg = _side_gap(gs)
                    if gg is None: continue
                    allow = (1 - ratio) * gg / 2
                    if g0 > allow + 0.5:
                        mv = round(allow - g0, 1)                 # back from the full grow
                        holds[f"{pid}.{ci}.{si}"] = {str(HEAVY): -mv if hole else mv}
                        notes.append(("edge", pid, ci, si, gg))
    for pid, cs in joins.items():
        for ci, t in cs.items(): ends.setdefault(pid, {}).setdefault(ci, {}).update(t)
    return {"sides": sides, "ends": ends, "holds": holds}, notes


def keep_bridges(ic, style, floor=None):
    """At the thinnest weight a filled shape's edges move in by half the line
    weight's change. A neck narrower than the line weight would vanish: it
    thins in proportion to itself instead (to `floor` x its own width, by
    default the weight curve's own thin factor)."""
    base = M.Icon(ic.name, ic.parts, {}); base.curve = ic.curve
    f = floor if floor is not None else M.piecewise(THIN, ic.curve)
    g0 = base.solid_grow(THIN)
    if g0 >= 0: return {}, []
    mask = R.source_mask(ic.parts, skip_hidden=True)
    holds, notes = {}, []
    lim = 2.0 * base.solid_weight()
    for part in ic.parts:
        if part["kind"] == "stroke" or (part.get("role") or {}).get("hidden"): continue
        pid = part["id"]
        for ci, (segs, closed, dot) in enumerate(base.sk[pid]):
            if not segs or base.degenerate(pid, ci): continue
            hole = ci in base.solid_holes(pid)
            pts0 = [geom.bez(sg, 0) for sg in segs]
            sgn = 1.0 if geom.signed_area(pts0) > 0 else -1.0
            for si, sg in enumerate(segs):
                th = []
                for t in SAMPLES:
                    p = geom.bez(sg, t); n = geom.left_of(geom.tangent(sg, t)); n = (n[0] * sgn, n[1] * sgn)
                    d = n if hole else (-n[0], -n[1])              # from the edge into the ink
                    if not _ink(mask, [(p[0] + d[0] * 2, p[1] + d[1] * 2)])[0]: d = (-d[0], -d[1])
                    th.append(ink_from(mask, p, d, lim))
                th = [x for x in th if x is not None]
                if len(th) < 2: continue
                t = float(np.percentile(th, 25))
                allow = -(1 - f) * t / 2                          # each edge of the neck takes half the thinning
                if g0 < allow - 0.5:
                    mv = round(allow - g0, 1)
                    holds[f"{pid}.{ci}.{si}"] = {str(THIN): -mv if hole else mv}
                    notes.append(("bridge", pid, ci, si, t))
    return {"holds": holds}, notes


def ratio_for(st):
    return (st.meta or {}).get("rules", {}).get("gap_keep") or GAP_KEEP.get(_family(st), GAP_KEEP["default"])


def _family(st):
    n = ((st.meta or {}).get("name") or "").lower()
    for k in ("material", "phosphor"):
        if k in n: return k
    return "default"


WEIGHTS = (100, 200, 300, 400, 500, 600, 700)


def broken(st, name):
    """Weights where the icon's visible pieces and holes differ from wght 400's."""
    from .fit import topology
    ic = st.icon(name)
    t = {w: topology(R.mask([c for c, _ in M.at(ic, {"wght": w, "FILL": 0}, st.style)])) for w in WEIGHTS}
    return {w for w in WEIGHTS if t[w] != t[400]}


def _merge(sets, gaps, bridges, keep):
    """`sets` with the rule output for parts in `keep` written in."""
    import copy
    sets = copy.deepcopy(sets)
    for pid, segs in gaps["sides"].items():
        if pid not in keep: continue
        for key, ent in segs.items():
            mine = sets.setdefault("sides", {}).setdefault(pid, {})
            if key not in mine: mine[key] = ent                    # a designer's setting wins
    ends = {pid: v for pid, v in gaps["ends"].items() if pid in keep}
    if ends: sets["rule_ends"] = ends
    holds = {}
    for src in (gaps["holds"], bridges.get("holds", {})):
        for k, t in src.items():
            if k.split(".")[0] in keep: holds.setdefault(k, {}).update(t)
    if holds: sets["holds"] = holds
    return sets


def apply(st, name, ratio=None, guard=True):
    """Run the rules on one icon and save what they wrote. Earlier rule
    settings are replaced; a designer's own settings are kept and win.

    The guard: a rule may not break a weight that was clean without it (a
    held side can open a pinhole where two lines join). If the full set of
    rules does, each part's rules are tried alone and kept only if they break
    nothing, so one bad part doesn't cost the rest."""
    ic = st.icon(name); style = st.style
    ratio = ratio if ratio is not None else ratio_for(st)
    gaps, n1 = keep_gaps(ic, style, ratio)
    bridges, n2 = keep_bridges(ic, style)
    sets = dict(st.settings(name))
    # drop what rules wrote last time
    t = sets.get("sides") or {}
    for pid in list(t):
        t[pid] = {s: e for s, e in t[pid].items() if not str(e.get("by", "")).startswith("rule:")}
        if not t[pid]: t.pop(pid)
    if "sides" in sets and not sets["sides"]: sets.pop("sides")
    sets.pop("holds", None); sets.pop("rule_ends", None)
    pids = set(gaps["sides"]) | set(gaps["ends"]) | {k.split(".")[0] for k in list(gaps["holds"]) + list(bridges.get("holds", {}))}
    keep = set(pids); dropped = []
    if guard and pids:
        st.save_settings(name, sets); was = broken(st, name)
        st.save_settings(name, _merge(sets, gaps, bridges, keep))
        if broken(st, name) - was:
            keep = set()
            for pid in sorted(pids):
                st.save_settings(name, _merge(sets, gaps, bridges, keep | {pid}))
                if broken(st, name) - was: dropped.append(pid)
                else: keep.add(pid)
    st.save_settings(name, _merge(sets, gaps, bridges, keep))
    return {"keep_gaps": len(n1), "keep_bridges": len(n2), "ratio": ratio, "dropped": dropped}


def quality(st, name):
    """How well the icon does across the weight axis: weights that pass
    (99% of edges within 0.25 px of the designer's drawing where there is
    one, else the same pieces and holes as wght 400), then the edge scores
    as a tiebreak."""
    refs = st.references(name); ic = st.icon(name); bad = broken(st, name)
    ok, total = 0, 0.0
    for w in WEIGHTS:
        if w == 400: continue
        if w in refs:
            e = R.edge_score(R.mask([c for c, _ in M.at(ic, {"wght": w, "FILL": 0}, st.style)]),
                             R.mask(R.drawing_polys(open(refs[w]).read())))
            ok += e >= 0.99; total += e
        else: ok += w not in bad
    return ok, total


def apply_with_fit(st, name, ratio=None):
    """For an icon with designer drawings: Fit to reference with the rules
    and without them, and keep whichever lands closer. A rule written from
    a set's median can hold open a gap this one designer closed."""
    from . import fit as FT
    import copy
    s0 = copy.deepcopy(st.settings(name))
    FT.fit_placement(st, name); plain = copy.deepcopy(st.settings(name)); q0 = quality(st, name)
    st.save_settings(name, s0); apply(st, name, ratio); FT.fit_placement(st, name); q1 = quality(st, name)
    if q0 > q1:
        st.save_settings(name, plain); return False
    return True
