"""Fit to a drawing: turn a hand-drawn master into settings on the source.

For every stroke segment, look along the centre-line's normal on each side
and measure where the drawing's edge is. The median of those distances
becomes that segment's left and right setting at the drawing's weight. Open
ends are measured the same way along the stroke. The drawing itself is kept
only as a reference for scoring (docs/design/app-flows.md, "Fit to a drawing").
"""
import math
import numpy as np
from . import geom, raster as R, model as M

SAMPLES = (0.2, 0.35, 0.5, 0.65, 0.8)

def _ray(mask, p, d, limit, res=R.RES):
    """Distance (units) from p along d to the first pixel outside the ink,
    or None if p itself isn't on ink."""
    s = 960.0 / res
    def ink(q):
        c, r = int(q[0] / s), int(q[1] / s)
        return 0 <= r < res and 0 <= c < res and mask[r, c]
    if not ink(p): return None
    t = 0.0
    while t < limit:
        t += 1.0
        if not ink((p[0] + d[0] * t, p[1] + d[1] * t)): return t
    return None

def fit(icon, style, wght, ref_polys):
    """Settings that make `icon` at `wght` match the drawing. Returns
    (sides, ends): {part: {"c.s": [left, right]}}, {part: {c: [start, end]}}."""
    m = R.mask(ref_polys)
    sides, ends = {}, {}
    for part in icon.parts:
        if part["kind"] != "stroke": continue
        W = icon.width(part, wght); lim = max(3 * W, 120)
        for ci, (segs, closed, dot) in enumerate(icon.sk[part["id"]]):
            if not segs: continue
            for si, s in enumerate(segs):
                L, Rr = [], []
                for t in SAMPLES:
                    p = geom.bez(s, t); nl = geom.left_of(geom.tangent(s, t))
                    a = _ray(m, p, nl, lim); b = _ray(m, p, (-nl[0], -nl[1]), lim)
                    if a is not None and b is not None: L.append(a); Rr.append(b)
                if len(L) >= 2:
                    l, r = float(np.median(L)), float(np.median(Rr))
                    # a side that runs into a neighbouring part reads too far;
                    # cap it at twice the rule's half width
                    l, r = min(l, W * 1.25), min(r, W * 1.25)
                    sides.setdefault(part["id"], {})[f"{ci}.{si}"] = [round(l, 1), round(r, 1)]
            if not closed and part.get("cap") in ("butt", "square", "round"):
                base = W / 2 if part["cap"] in ("square", "round") else 0.0
                e = []
                for end, (seg, t, sign) in enumerate([(segs[0], 0.0, -1), (segs[-1], 1.0, 1)]):
                    p = geom.bez(seg, t); tg = geom.tangent(seg, t); d = (tg[0] * sign, tg[1] * sign)
                    x = _ray(m, p, d, lim)
                    e.append(round(max(-W, min(W, x - base)), 1) if x is not None else 0.0)
                if any(abs(v) > 2 for v in e):
                    ends.setdefault(part["id"], {})[str(ci)] = e
    return sides, ends

def apply(settings, sides, ends, wght, by="fit"):
    """Write a fit into settings as Manual amounts tagged with where they came from."""
    wk = M.wkey(wght)
    st = settings.setdefault("sides", {})
    for pid, segs in sides.items():
        for key, lr in segs.items():
            ent = st.setdefault(pid, {}).setdefault(key, {})
            ent.setdefault("amount", {})[wk] = lr; ent["by"] = by
    en = settings.setdefault("ends", {})
    for pid, cs in ends.items():
        for ci, se in cs.items():
            en.setdefault(pid, {}).setdefault(ci, {})[wk] = se
    return settings

def score(icon, style, wght, ref_polys, fill=0):
    ours = R.mask([c for c, _ in icon.outline({"wght": wght, "FILL": fill}, style)])
    return R.edge_score(ours, R.mask(ref_polys))


def line_weight(mask):
    """A drawing's typical line weight in units: twice the median distance
    from its ridges to its edge."""
    from scipy import ndimage as ndi
    d = ndi.distance_transform_edt(mask)
    ridge = (d == ndi.maximum_filter(d, size=5)) & (d >= 2)
    return 2 * float(np.median(d[ridge])) * (960.0 / R.RES) if ridge.sum() >= 10 else None

def fit_weight_curve(st, names=None):
    """Fit the set's weight curve from its own references: at each weight
    that has references, the median ratio of a reference's line weight to
    its source's. Stored in the set's meta as weight_curve. Returns the
    curve, or None when no icon has references."""
    ratios = {}
    for n in names or st.names():
        refs = st.references(n)
        if not refs: continue
        ic = st.icon(n)
        w0 = line_weight(R.source_mask(ic.parts, skip_hidden=True))
        if not w0: continue
        for w, path in refs.items():
            wr = line_weight(R.mask(R.drawing_polys(open(path).read())))
            if wr: ratios.setdefault(int(w), []).append(wr / w0)
    if not ratios: return None
    curve = dict(M.WIDTH_FACTOR); curve[400] = 1.0
    for w, v in ratios.items(): curve[w] = round(float(np.median(v)), 3)
    out = sorted(curve.items())
    st.meta["weight_curve"] = [list(x) for x in out]; st.save_meta()
    return out

def topology(m, min_area=100):
    """(pieces, holes) a reader would see: pieces 8-connected, holes not
    touching the border, each at least min_area pixels (0.25 px² at 24 px)."""
    from scipy import ndimage as ndi
    lab, n = ndi.label(m, structure=np.ones((3, 3), bool))
    pieces = int((ndi.sum(m, lab, range(1, n + 1)) >= min_area).sum()) if n else 0
    bg, k = ndi.label(~m)
    border = set(np.unique(np.concatenate([bg[0], bg[-1], bg[:, 0], bg[:, -1]])))
    sizes = ndi.sum(~m, bg, range(1, k + 1)) if k else []
    return pieces, int(sum(1 for i in range(1, k + 1) if i not in border and sizes[i - 1] >= min_area))

# ---- placement: fit a frame per glyph and nudges per part to a reference ----

def _edge_field(ref_polys):
    """Distance (units) from every pixel to the reference's nearest edge."""
    from scipy import ndimage as ndi
    e = R.edges(R.mask(ref_polys))
    return ndi.distance_transform_edt(~e) * (960.0 / R.RES)

def _cost(pts, field, cap=40.0):
    """Mean distance from points to the reference's edges, capped so one
    stray part can't dominate."""
    k = 960.0 / R.RES
    ix = np.clip((pts[:, 0] / k).astype(int), 0, R.RES - 1); iy = np.clip((pts[:, 1] / k).astype(int), 0, R.RES - 1)
    return float(np.minimum(field[iy, ix], cap).mean())

def _dense(c, step=6.0):
    """Points every `step` units along a closed contour, so long edges count
    for their length."""
    c = np.asarray(c, float); nxt = np.roll(c, -1, 0); out = [c]
    for a, b in zip(c, nxt):
        L = float(np.hypot(*(b - a)))
        if L > step:
            t = np.arange(step, L, step)[:, None] / L; out.append(a + (b - a) * t)
    return np.vstack(out)

def _dense_e(c, mine, step=6.0):
    """Points along a closed contour with, for each, the unit direction from
    our ink to empty space (read off our own mask)."""
    P = _dense(c, step); n = len(P)
    T = np.roll(P, -1, 0) - np.roll(P, 1, 0); L = np.hypot(T[:, 0], T[:, 1]); L[L == 0] = 1
    N = np.column_stack([-T[:, 1] / L, T[:, 0] / L])
    px = 960.0 / R.RES
    def ink(Q):
        ix = np.clip((Q[:, 0] / px).astype(int), 0, R.RES - 1); iy = np.clip((Q[:, 1] / px).astype(int), 0, R.RES - 1)
        return mine[iy, ix]
    vote = (ink(P - N * 4) & ~ink(P + N * 4)).sum() - (ink(P + N * 4) & ~ink(P - N * 4)).sum()
    return P, N if vote >= 0 else -N

def _sdf(ref_mask):
    """Signed distance (units) to the reference's edge: + outside the ink."""
    from scipy import ndimage as ndi
    return (ndi.distance_transform_edt(~ref_mask) - ndi.distance_transform_edt(ref_mask)) * (960.0 / R.RES)

def _placement_cost(sdf, ref_pts, cap=40.0):
    """How far a set of edge points sits from the reference, both ways: each
    of our points to the reference's nearest edge that faces the same way
    (ink on the same side), and each of its edge points to our nearest. One
    way alone lets a part slide onto any nearby line, or onto the far side
    of a thin one."""
    from scipy.spatial import cKDTree
    px = 960.0 / R.RES
    def at(Q):
        ix = np.clip((Q[:, 0] / px).astype(int), 0, R.RES - 1); iy = np.clip((Q[:, 1] / px).astype(int), 0, R.RES - 1)
        return sdf[iy, ix]
    def f(P, E):
        ok = at(P + E * 4) > at(P - E * 4)
        a = float(np.where(ok, np.minimum(np.abs(at(P)), cap), cap).mean())
        if not len(ref_pts): return a
        d, _ = cKDTree(P).query(ref_pts, distance_upper_bound=cap)
        return a + float(np.minimum(d, cap).mean())
    return f

PULL = 0.01          # cost per unit of a part's move, to break ties toward the nearest fit

def fit_placement(st, name, style=None, nudges=True):
    """For each reference weight: the frame (resize about the centre, then
    move) and per-part nudges that bring this icon's master onto the
    reference's edges. Written to the icon's settings; returns them."""
    from scipy.optimize import minimize
    style = style or st.style
    sets = dict(st.settings(name))
    for k in ("frame", "nudge", "edges"): sets.pop(k, None)
    frame, nudge = {}, {}
    for w, path in sorted(st.references(name).items()):
        ic = M.Icon(name, st.icon(name).parts, sets); ic.curve = st.curve()
        rm = R.mask(R.drawing_polys(open(path).read()))
        sdf = _sdf(rm)
        cs = ic.outline({"wght": w, "FILL": 0}, style)
        if not cs: continue
        mine = R.mask([c for c, _ in cs])
        groups = {}
        for c, info in cs:
            if len(c) < 2: continue
            groups.setdefault(ic.group_of(info["part"], info.get("ci")), []).append(_dense_e(c, mine))
        groups = {g: (np.vstack([p for p, _ in v]), np.vstack([e for _, e in v])) for g, v in groups.items()}
        allp = np.vstack([p for p, _ in groups.values()]); alle = np.vstack([e for _, e in groups.values()])
        ref_e = np.argwhere(R.edges(rm))[:, ::-1] * (960.0 / R.RES) + 960.0 / R.RES / 2
        if len(ref_e) > 3000: ref_e = ref_e[np.linspace(0, len(ref_e) - 1, 3000).astype(int)]
        pc = _placement_cost(sdf, ref_e)
        cost = lambda P: pc(P, alle)
        def frame_pts(P, s, dx, dy): return np.column_stack([480 + (P[:, 0] - 480) * s + dx, 480 + (P[:, 1] - 480) * s + dy])
        # start from matching bounding boxes, then refine
        if len(ref_e):
            (rx0, ry0), (rx1, ry1) = ref_e.min(0), ref_e.max(0)
            (ox0, oy0), (ox1, oy1) = allp.min(0), allp.max(0)
            s0 = float(np.clip(((rx1 - rx0) + (ry1 - ry0)) / max(1.0, (ox1 - ox0) + (oy1 - oy0)), 0.6, 1.4))
            c0 = 480 + (np.array([(ox0 + ox1) / 2, (oy0 + oy1) / 2]) - 480) * s0
            d0 = np.array([(rx0 + rx1) / 2, (ry0 + ry1) / 2]) - c0
        else:
            s0, d0 = 1.0, np.zeros(2)
        best = min([(1.0, 0.0, 0.0), (s0, d0[0], d0[1])], key=lambda v: cost(frame_pts(allp, *v)))
        r = minimize(lambda v: cost(frame_pts(allp, *v)), best, method="Nelder-Mead",
                     options={"xatol": 0.2, "fatol": 0.01, "maxiter": 200, "initial_simplex":
                              [best, (best[0] * 1.02, best[1], best[2]), (best[0], best[1] + 8, best[2]), (best[0], best[1], best[2] + 8)]})
        s, dx, dy = (float(x) for x in r.x)
        if cost(frame_pts(allp, s, dx, dy)) < cost(allp) - 0.05:
            frame[str(w)] = [round(s, 4), round(dx, 2), round(dy, 2)]
        else: s, dx, dy = 1.0, 0.0, 0.0
        # then each part on its own, within a small reach, judged with the rest of the glyph in place
        if nudges and len(groups) > 1:
            placed = {g: (frame_pts(P, s, dx, dy), E) for g, (P, E) in groups.items()}
            for g in sorted(placed, key=lambda g: len(placed[g][0])):
                restP = np.vstack([placed[h][0] for h in placed if h != g]); restE = np.vstack([placed[h][1] for h in placed if h != g])
                P, E = placed[g]; AE = np.vstack([restE, E])
                def cg(v): return pc(np.vstack([restP, P + np.asarray(v, float)]), AE)
                c0 = cg((0.0, 0.0))
                # a coarse grid first: thin lines make narrow valleys a local search misses.
                # Small parts (dots) can move far at bold weights, so they search wider. The
                # grid scores the part alone against the reference's edges near it, which is
                # fast; the whole glyph then decides.
                reach = 96 if np.ptp(P, axis=0).max() < 160 else 40
                lo, hi = P.min(0) - reach - 20, P.max(0) + reach + 20
                near = ref_e[np.all((ref_e >= lo) & (ref_e <= hi), axis=1)]
                local = _placement_cost(sdf, near)
                grid = [(gx, gy) for gx in range(-reach, reach + 1, 6) for gy in range(-reach, reach + 1, 6)]
                # a small pull toward no move: identical parts (three dots) tie, and the nearest
                # answer is the one that interpolates without parts crossing
                gl = sorted(grid, key=lambda v: local(P + np.asarray(v, float), E) + PULL * np.hypot(*v))[:5]
                gb = min(gl, key=cg)
                r = minimize(cg, gb, method="Nelder-Mead",
                             options={"xatol": 0.2, "fatol": 0.01, "maxiter": 120,
                                      "initial_simplex": [gb, (gb[0] + 3, gb[1]), (gb[0], gb[1] + 3)]})
                v = r.x
                # then let the part resize about its own centre too (a bar drawn shorter at bold)
                cx, cy = ic.group_centre(g); cf = np.array([480 + (cx - 480) * s + dx, 480 + (cy - 480) * s + dy])
                def tf(u): return cf + (P - cf) * np.array([u[2], u[3]]) + np.array([u[0], u[1]])
                def cg4(u):
                    if not (0.6 <= min(u[2], u[3]) and max(u[2], u[3]) <= 1.6): return 1e9
                    return pc(np.vstack([restP, tf(u)]), AE) + PULL * np.hypot(u[0], u[1])
                # from the best move, and from no move: a part that is both moved and
                # resized (a bar drawn shorter) can sit in another valley
                u = np.array([v[0], v[1], 1.0, 1.0]); cu = cg4(u)
                for st0 in ((v[0], v[1]), (0.0, 0.0)):
                    r4 = minimize(cg4, (st0[0], st0[1], 1.0, 1.0), method="Nelder-Mead",
                                  options={"xatol": 0.002, "fatol": 0.01, "maxiter": 300,
                                           "initial_simplex": [(st0[0], st0[1], 1, 1), (st0[0] + 6, st0[1], 1, 1), (st0[0], st0[1] + 6, 1, 1),
                                                               (st0[0], st0[1], 1.08, 1), (st0[0], st0[1], 1, 1.08)]})
                    if cg4(r4.x) < cu - 0.005: u, cu = r4.x, cg4(r4.x)
                own0 = pc(P, E); ownu = pc(tf(u), E)
                # small parts barely move the glyph's mean, so judge them by their own fit too
                if np.hypot(u[0], u[1]) <= reach * 1.5 and cu < c0 - 0.005 and ownu < own0 - 0.5:
                    placed[g] = (tf(u), E)
                    # nudges are applied before the frame, so undo its scale
                    val = [round(float(u[0] / s), 2), round(float(u[1] / s), 2)]
                    if abs(u[2] - 1) > 0.005 or abs(u[3] - 1) > 0.005: val += [round(float(u[2]), 4), round(float(u[3]), 4)]
                    nudge.setdefault(g, {})[str(w)] = val
    # then each edge of each filled shape along its own normal
    edges = {}
    for w, path in sorted(st.references(name).items()):
        ic = M.Icon(name, st.icon(name).parts, dict(sets, frame=frame, nudge=nudge)); ic.curve = st.curve()
        from scipy import ndimage as ndi
        rm = R.mask(R.drawing_polys(open(path).read())); px = 960.0 / R.RES
        sdf = (ndi.distance_transform_edt(~rm) - ndi.distance_transform_edt(rm)) * px   # + outside the ink, - inside
        def at(Q):
            ix = np.clip((Q[:, 0] / px).astype(int), 0, R.RES - 1); iy = np.clip((Q[:, 1] / px).astype(int), 0, R.RES - 1)
            return sdf[iy, ix]
        def edge_cost(Q, e, cap=20.0):
            """Distance to the reference's edge, counting only edges that face
            the same way (ink on the inside): a thin line has two edges close
            together, and an edge must not settle on the far one."""
            d = np.abs(at(Q)); ok = at(Q + e * 4) > at(Q - e * 4)
            return float(np.where(ok, np.minimum(d, cap), cap).mean())
        fr = frame.get(str(w), [1.0, 0.0, 0.0]); g = ic.solid_grow(w)
        for part in ic.parts:
            if part["kind"] == "stroke": continue
            for ci, (segs, closed, dot) in enumerate(ic.sk[part["id"]]):
                if not segs or ic.degenerate(part["id"], ci): continue
                hole = ci in ic.solid_holes(part["id"]); base = -g if hole else g
                pts0 = [geom.bez(sg, 0) for sg in segs]
                sgn = 1.0 if geom.signed_area(pts0) > 0 else -1.0       # outward = left for a clockwise contour
                grp = ic.group_of(part["id"], ci)
                nv = list((ic.settings.get("nudge") or {}).get(grp, {}).get(str(w), [0.0, 0.0])) + [1.0, 1.0]
                gc = np.array(ic.group_centre(grp))
                outl = np.array([geom.bez(sg2, t) for sg2 in segs for t in (0, .25, .5, .75)])
                held = ic.edge_moves(part["id"], ci, w, len(segs)) if ic.settings.get("holds") else [0.0] * len(segs)
                for si, sg in enumerate(segs):
                    ts = np.linspace(0.15, 0.85, 8)
                    P = np.array([geom.bez(sg, t) for t in ts]); N = np.array([geom.left_of(geom.tangent(sg, t)) for t in ts]) * sgn
                    P = gc + (P + N * (base + held[si]) - gc) * np.array(nv[2:4]) + np.array(nv[:2])
                    P = np.column_stack([480 + (P[:, 0] - 480) * fr[0] + fr[1], 480 + (P[:, 1] - 480) * fr[0] + fr[2]])
                    e = -N if hole else N                                  # from ink to empty
                    c0 = edge_cost(P, e)
                    # reach: up to 40% of the shape's own extent along this edge's normal,
                    # so an edge can't cross the shape (a bar's end can travel its length)
                    nm = N.mean(0); nm = nm / (np.hypot(*nm) or 1)
                    span = float(np.ptp(outl @ nm))
                    reach = float(np.clip(0.4 * span, 4.0, 120.0))
                    ds = np.arange(-reach, reach + 0.5, 1.0)
                    cs = [edge_cost(P + N * d * fr[0], e) for d in ds]
                    k = int(np.argmin(cs))
                    if abs(ds[k]) >= 1.0 and cs[k] < c0 - 0.3:
                        edges.setdefault(f"{part['id']}.{ci}.{si}", {})[str(w)] = round(float(ds[k]), 1)
    if edges: sets["edges"] = edges

    # keep a weight's fixes only where they raise the two-way edge score, and
    # never where they tear the art: a result whose pieces and holes match
    # neither the drawing's nor the unfitted master's is refused, however well
    # its edges score (Phosphor's motorcycle, Material's lift_to_talk)
    plain = M.Icon(name, st.icon(name).parts, {k: v for k, v in sets.items() if k not in ("frame", "nudge", "edges")})
    plain.curve = st.curve()
    memo = {}
    def two_way(settings, w, path):
        ic = M.Icon(name, st.icon(name).parts, settings); ic.curve = st.curve()
        if path not in memo:
            r = R.mask(R.drawing_polys(open(path).read()))
            memo[path] = (r, topology(r), topology(R.mask([c for c, _ in plain.outline({"wght": w, "FILL": 0}, style)])))
        r, tr, tp = memo[path]
        m = R.mask([c for c, _ in ic.outline({"wght": w, "FILL": 0}, style)])
        sc = min(R.edge_score(m, r) or 0, R.edge_score(r, m) or 0)
        t = topology(m)
        if t != tr and t != tp: return sc - 1.0
        return sc
    for w, path in sorted(st.references(name).items()):
        k = str(w)
        def drop(tab, nested): return ({g: {x: v for x, v in t.items() if x != k} for g, t in tab.items()} if nested
                                       else {x: v for x, v in tab.items() if x != k})
        full = dict(sets, frame=frame, nudge=nudge, edges=edges)
        placed = dict(sets, frame=frame, nudge=nudge, edges=drop(edges, True))
        none = dict(sets, frame=drop(frame, False), nudge=drop(nudge, True), edges=drop(edges, True))
        # nudges move one part on its own, and are what tears a redrawn icon;
        # the frame alone (with or without edges) is offered too
        fr_e = dict(sets, frame=frame, nudge=drop(nudge, True), edges=edges)
        fr = dict(sets, frame=frame, nudge=drop(nudge, True), edges=drop(edges, True))
        cands = [full, placed, fr_e, fr, none]
        scores = [two_way(c, w, path) for c in cands]
        pick = int(np.argmax(scores))                      # ties go to the fuller fix only if it's strictly better
        if pick in (1, 3, 4) and any(k in t for t in edges.values()):
            # the edges together lost (often by tearing the art): add them back one
            # at a time, biggest first, keeping each only if the whole gets better
            trial = {e: t.pop(k) for e, t in edges.items() if k in t}
            cur = scores[pick]
            for e, v in sorted(trial.items(), key=lambda kv: -abs(kv[1])):
                edges[e][k] = v
                sc = two_way(dict(cands[pick], edges=edges), w, path)
                if sc > cur + 1e-4: cur = sc
                else: edges[e].pop(k)
            if any(k in t for t in edges.values()):
                scores[pick] = cur
                cands[pick] = dict(cands[pick], edges=edges)
        if pick in (2, 3, 4):
            for t in nudge.values(): t.pop(k, None)
        if pick == 4:
            frame.pop(k, None)
        # then drop any one shape's fixes that hurt the whole (each edge was fit on its own)
        if pick < 4:
            cur = scores[pick]
            keys = sorted({e.rsplit(".", 1)[0] for e, t in edges.items() if k in t}) + [("n", g) for g, t in nudge.items() if k in t]
            for key in keys:
                if isinstance(key, tuple):
                    saved = {key[1]: nudge[key[1]].pop(k)}; tab = nudge
                else:
                    saved = {e: edges[e].pop(k) for e in edges if e.rsplit(".", 1)[0] == key and k in edges[e]}; tab = edges
                sc = two_way(dict(sets, frame=frame, nudge=nudge, edges=edges), w, path)
                if sc >= cur: cur = sc
                else:
                    for e, v in saved.items(): tab[e][k] = v
    nudge = {g: t for g, t in nudge.items() if t}; edges = {g: t for g, t in edges.items() if t}
    sets.pop("edges", None)
    if edges: sets["edges"] = edges
    if frame: sets["frame"] = frame
    if nudge: sets["nudge"] = nudge
    st.save_settings(name, sets)
    return {"frame": frame, "nudge": nudge, "edges": edges}
