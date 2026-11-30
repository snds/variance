"""Alternates: a second glyph that swaps in past a weight, for the judgment
calls that change an icon's structure.

A variable font's masters must share their parts, so "three dots become two"
can't be a setting on one glyph. It can be a second glyph, swapped in past a
weight by the font's own rule (designspace rules -> an `rvrn` feature
variation, which browsers and current system text engines follow).

The alternate is still built from the source by a pure function: a recipe
of operations on the source's own contours, stored in the icon's settings:

  settings["alternate"] = {
      "from": 550,                      # the swap weight (on the wght axis)
      "ops": [{"op": "merge", "part": "path1", "holes": [2, 3]},
              {"op": "drop",  "part": "path1", "ci": 4},
              {"op": "fill",  "part": "path1", "ci": 3},
              {"op": "respace", "part": "path1", "row": [1, 2, 3, 4]}],
      "settings": {...},                # the alternate's own rule and Fit settings
      "by": "rule:structure"}

The operations are the cases Phosphor's and Material's designers use at
bold (research 12):

  drop     One of a repeated row goes (a tornado's seven bars become five,
           a stack's three bars two). The rest are respaced evenly across
           the row's span, ends kept.
  merge    Two neighbouring holes in a row become one: the bar between them
           goes (a half-circle's three stripes become two).
  fill     A small counter fills in (a thermometer's bulb: ring and dot
           become one solid disc).

Which operation, and on which member, is chosen against the designer's own
drawing when the set ships one; the font then needs only that much: the
alternate's parts. Everything else (its masters, Fit to the drawing) is the
same machinery as any icon.
"""
import itertools, math
import numpy as np
import pathops
from fontTools.svgLib.path.parser import parse_path
from . import geom, model as M, raster as R

SWITCH = 550


# ---- contours as path data ----------------------------------------------------

def _sub_d(d):
    """Path data split into its subpaths (one per contour, in order, the same
    order geom.contours_of reads them)."""
    import re
    out = []
    for m in re.finditer(r"[Mm][^Mm]*", d):
        s = m.group(0).strip()
        if s: out.append(s)
    return out


def _poly(segs, k=12):
    return [geom.bez(s, i / k) for s in segs for i in range(k)]


def _pathops(d):
    p = pathops.Path(); parse_path(d, p.getPen()); return p


def _d_of(path):
    """pathops Path -> SVG path data with curves kept."""
    pen = geom._Pen(); path.draw(pen); pen._flush(False)
    out = []
    for segs, closed in zip(pen.contours, pen.closed):
        if not segs: continue
        p = segs[0][0]; s = [f"M{p[0]:.2f} {p[1]:.2f}"]
        for sg in segs:
            if geom.is_line(sg): s.append(f"L{sg[3][0]:.2f} {sg[3][1]:.2f}")
            else: s.append("C" + " ".join(f"{q[0]:.2f} {q[1]:.2f}" for q in sg[1:]))
        s.append("Z"); out.append("".join(s))
    return "".join(out)


def _translate_d(d, dx, dy):
    from fontTools.pens.transformPen import TransformPen
    pen = geom._Pen(); parse_path(d, TransformPen(pen, (1, 0, 0, 1, dx, dy))); pen._flush(False)
    out = []
    for segs, closed in zip(pen.contours, pen.closed):
        if not segs: continue
        p = segs[0][0]; s = [f"M{p[0]:.2f} {p[1]:.2f}"]
        for sg in segs: s.append("C" + " ".join(f"{q[0]:.2f} {q[1]:.2f}" for q in sg[1:]))
        if closed: s.append("Z")
        out.append("".join(s))
    return "".join(out)


# ---- rows: repeated members evenly spaced along a line ------------------------

def members(ic):
    """Contours as row candidates: (pid, ci, kind, centre, size along x and y).
    kind is "ink" or "hole"; a hole carries its parent contour."""
    out = []
    for p in ic.parts:
        if (p.get("role") or {}).get("hidden"): continue
        for ci, (segs, closed, dot) in enumerate(ic.sk[p["id"]]):
            if dot is not None:
                out.append({"pid": p["id"], "ci": ci, "kind": "ink", "c": np.array(dot), "ext": np.zeros(2), "parent": None}); continue
            if not segs: continue
            pts = np.array(_poly(segs))
            hole = p["kind"] != "stroke" and ci in ic.solid_holes(p["id"])
            out.append({"pid": p["id"], "ci": ci, "kind": "hole" if hole else "ink",
                        "c": (pts.min(0) + pts.max(0)) / 2, "ext": pts.max(0) - pts.min(0),
                        "parent": ic.hole_parent(p["id"], ci) if hole else None})
    return out


def _thick(m):
    return m["t"]


def rows(ic, min_n=3):
    """Runs of three or more like contours (about the same stroke thickness:
    twice area over perimeter) whose centres step evenly: a tornado's bars, a
    fan of bars, a half-circle's stripes (as the holes between them), a row of
    dots. Each step may turn a little from the last, so a fan or an arc
    counts. Returns lists of (part, contour, kind), longest first."""
    ms = members(ic)
    for m in ms:
        if m["ext"].any():
            segs = ic.sk[m["pid"]][m["ci"]][0]; pts = _poly(segs)
            per = sum(math.dist(pts[i], pts[(i + 1) % len(pts)]) for i in range(len(pts)))
            m["t"] = 2 * abs(geom.signed_area(pts)) / max(per, 1.0)
        else: m["t"] = 0.0
    def like(a, b): return a["kind"] == b["kind"] and a["pid"] == b["pid"] and a["parent"] == b["parent"] \
        and abs(a["t"] - b["t"]) <= 0.35 * max(a["t"], b["t"], 1.0)
    found = []
    for a, b in itertools.permutations(range(len(ms)), 2):
        A, B = ms[a], ms[b]
        if not like(A, B): continue
        step = B["c"] - A["c"]; L = float(np.hypot(*step))
        if L < 8: continue
        run = [a, b]
        while True:
            st = ms[run[-1]]["c"] - ms[run[-2]]["c"]; want = ms[run[-1]]["c"] + st
            nxt = [k for k, m in enumerate(ms) if k not in run and like(m, ms[run[-1]]) and np.hypot(*(m["c"] - want)) < 0.3 * L]
            if not nxt: break
            run.append(min(nxt, key=lambda k: np.hypot(*(ms[k]["c"] - want))))
        if len(run) >= min_n: found.append(run)
    # bars: long members side by side with the same orientation, stepping
    # evenly across their length (a tornado's bars, which also shift sideways)
    for m in ms:
        m["u"] = None
        if m["ext"].any():
            pts = np.array(_poly(ic.sk[m["pid"]][m["ci"]][0])); q = pts - pts.mean(0)
            ev, vec = np.linalg.eigh(q.T @ q)
            if ev[1] > 4 * max(ev[0], 1e-6):
                m["u"] = vec[:, 1] * (1 if vec[0, 1] >= 0 else -1)
                m["w"] = float(np.ptp(q @ np.array([-m["u"][1], m["u"][0]])))     # width across the bar
    bars = [k for k, m in enumerate(ms) if m["u"] is not None]
    for a in bars:
        u = ms[a]["u"]; n = np.array([-u[1], u[0]])
        def like_bar(x, y): return x["kind"] == y["kind"] and x["pid"] == y["pid"] and x["parent"] == y["parent"] \
            and abs(x["w"] - y["w"]) <= 0.25 * max(x["w"], y["w"], 1.0)
        grp = sorted((k for k in bars if like_bar(ms[k], ms[a]) and abs(float(np.dot(ms[k]["u"], u))) > 0.97),
                     key=lambda k: float(np.dot(ms[k]["c"], n)))
        pos = [float(np.dot(ms[k]["c"], n)) for k in grp]
        i0 = grp.index(a)
        for j in range(i0 + 1, len(grp)):
            pitch = pos[j] - pos[i0]
            if pitch < 8: continue
            run = [grp[i0], grp[j]]; last = j
            for k in range(j + 1, len(grp)):
                if abs((pos[k] - pos[last]) - pitch) < 0.25 * pitch: run.append(grp[k]); last = k
            if len(run) >= min_n: found.append(run)
    found.sort(key=len, reverse=True); out, seen = [], []
    for r in found:
        s = set(r)
        if any(s <= t for t in seen): continue
        seen.append(s); out.append(r)
    return [[(ms[k]["pid"], ms[k]["ci"], ms[k]["kind"]) for k in r] for r in out]


# ---- operations -----------------------------------------------------------------

def build_parts(parts, ops):
    """The alternate's parts: the source's, with the recipe applied. Pure."""
    parts = [dict(p) for p in parts]
    byid = {p["id"]: p for p in parts}
    subs = {p["id"]: _sub_d(p["d"]) for p in parts}
    for op in ops:
        pid = op["part"]; sd = subs[pid]
        if op["op"] in ("drop", "fill"):
            sd[op["ci"]] = None
        elif op["op"] == "respace":
            row = [ci for ci in op["row"] if sd[ci] is not None]
            sk = [geom.contours_of(sd[ci])[0][0] for ci in row]
            cs = [np.mean(_poly(s), 0) if s else None for s in sk]
            if len(row) >= 2 and all(c is not None for c in cs):
                # even steps along the row, from its first member to its last;
                # each member keeps its offset across the row (a tornado's taper)
                c0, c1 = cs[0], cs[-1]; v = c1 - c0; L = float(np.hypot(*v)) or 1.0; u = v / L
                for k, ci in enumerate(row):
                    along = float(np.dot(cs[k] - c0, u))
                    dx, dy = u * (L * k / (len(row) - 1) - along)
                    if abs(dx) > 0.05 or abs(dy) > 0.05: sd[ci] = _translate_d(sd[ci], float(dx), float(dy))
        elif op["op"] == "rebar":
            # a row of holes between bars, rebuilt with n holes: the row's whole
            # span (holes and bars, inside the shape they're cut from) is cut by
            # n - 1 bars of the old bars' width, evenly spaced
            cis = [ci for ci in op["holes"] if sd[ci] is not None]
            polys = [_poly(geom.contours_of(sd[ci])[0][0]) for ci in cis]
            cen = [np.mean(p_, 0) for p_ in polys]
            u = cen[-1] - cen[0]; u = u / (np.hypot(*u) or 1.0); v = np.array([-u[1], u[0]])
            proj = [np.dot(np.array(p_), u) for p_ in polys]
            # bar width: the empty-of-hole run between neighbours, along the row
            bw = float(np.median([proj[k + 1].min() - proj[k].max() for k in range(len(cis) - 1)]))
            region = pathops.Path()
            for ci in cis: region = pathops.op(region, _pathops(sd[ci]), pathops.PathOp.UNION)
            hull = _hull([q for p_ in polys for q in p_])
            hp = pathops.Path(); hp.moveTo(*hull[0])
            for q in hull[1:]: hp.lineTo(*q)
            hp.close()
            region = pathops.op(region, hp, pathops.PathOp.UNION)
            if op.get("parent") is not None and sd[op["parent"]] is not None:
                region = pathops.op(region, _pathops(sd[op["parent"]]), pathops.PathOp.INTERSECTION)
            s0 = float(min(p_.min() for p_ in proj)); s1 = float(max(p_.max() for p_ in proj)); n = op["n"]
            h = (s1 - s0 - (n - 1) * bw) / n
            c0 = np.mean([q for p_ in polys for q in p_], 0); off = float(np.dot(c0, v))
            for k in range(1, n):
                a = s0 + k * h + (k - 1) * bw; b = a + bw
                corners = [u * a + v * (off - 2000), u * b + v * (off - 2000), u * b + v * (off + 2000), u * a + v * (off + 2000)]
                bp = pathops.Path(); bp.moveTo(*corners[0])
                for q in corners[1:]: bp.lineTo(*q)
                bp.close()
                region = pathops.op(region, bp, pathops.PathOp.DIFFERENCE)
            d = _d_of(region)
            sa = geom.signed_area(polys[0])
            fixed = []
            for sub in _sub_d(d):
                na = geom.signed_area(_poly(geom.contours_of(sub)[0][0]))
                fixed.append(_reverse_d(sub) if (sa > 0) != (na > 0) else sub)
            sd[cis[0]] = "".join(fixed)
            for ci in cis[1:]: sd[ci] = None
        elif op["op"] == "merge":
            i, j = op["holes"]
            hi, hj = _pathops(sd[i]), _pathops(sd[j])
            ptsi = _poly(geom.contours_of(sd[i])[0][0]); ptsj = _poly(geom.contours_of(sd[j])[0][0])
            hull = _hull(ptsi + ptsj)
            hp = pathops.Path(); hp.moveTo(*hull[0])
            for q in hull[1:]: hp.lineTo(*q)
            hp.close()
            u = pathops.op(pathops.op(hi, hj, pathops.PathOp.UNION), hp, pathops.PathOp.UNION)
            # stay inside the shape the holes are cut from
            par = op.get("parent")
            if par is not None and sd[par] is not None:
                u = pathops.op(u, _pathops(sd[par]), pathops.PathOp.INTERSECTION)
            d = _d_of(u)
            # a hole runs against its parent, as the source's own holes do
            sa = geom.signed_area(_poly(geom.contours_of(sd[i])[0][0]))
            na = geom.signed_area(_poly(geom.contours_of(d)[0][0])) if d else 0
            if d and (sa > 0) != (na > 0): d = _reverse_d(d)
            sd[i] = d; sd[j] = None
    out = []
    for p in parts:
        d = "".join(x for x in subs[p["id"]] if x)
        if d: out.append(dict(p, d=d))
    return out


def _reverse_d(d):
    segs = geom.contours_of(d)[0][0]
    rs = [(s[3], s[2], s[1], s[0]) for s in reversed(segs)]
    p = rs[0][0]; s = [f"M{p[0]:.2f} {p[1]:.2f}"] + ["C" + " ".join(f"{q[0]:.2f} {q[1]:.2f}" for q in sg[1:]) for sg in rs]
    return "".join(s) + "Z"


def _hull(pts):
    pts = sorted(set((round(x, 3), round(y, 3)) for x, y in pts))
    if len(pts) < 3: return pts
    def cross(o, a, b): return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lo, hi = [], []
    for p in pts:
        while len(lo) >= 2 and cross(lo[-2], lo[-1], p) <= 0: lo.pop()
        lo.append(p)
    for p in reversed(pts):
        while len(hi) >= 2 and cross(hi[-2], hi[-1], p) <= 0: hi.pop()
        hi.append(p)
    return lo[:-1] + hi[:-1]


# ---- candidates and choosing ------------------------------------------------------

def candidates(ic):
    """Single structural changes the rules know, each a recipe."""
    out = []
    for row in rows(ic):
        pid, _, kind = row[0]; cis = [ci for _, ci, _ in row]; n = len(cis)
        if kind == "hole":
            par = ic.hole_parent(pid, cis[0])
            out.append({"why": f"a row of {n} holes becomes {n - 1}, evenly spaced",
                        "ops": [{"op": "rebar", "part": pid, "holes": cis, "parent": par, "n": n - 1}]})
            for k in range(n - 1):
                out.append({"why": f"merge holes {cis[k]} and {cis[k + 1]} of a row of {n}",
                            "ops": [{"op": "merge", "part": pid, "holes": [cis[k], cis[k + 1]], "parent": par}]})
        else:
            # keep the row's two ends; drop one member, respace evenly
            for k in range(1, n - 1):
                keep = [c for c in cis if c != cis[k]]
                out.append({"why": f"drop {cis[k]} of a row of {n}, respace",
                            "ops": [{"op": "drop", "part": pid, "ci": cis[k]}, {"op": "respace", "part": pid, "row": keep}]})
            # or the last (a tapering row loses its smallest)
            keep = cis[:-1]
            out.append({"why": f"drop the end of a row of {n}, respace",
                        "ops": [{"op": "drop", "part": pid, "ci": cis[-1]}, {"op": "respace", "part": pid, "row": keep}]})
    for p in ic.parts:
        if p["kind"] == "stroke": continue
        for ci in sorted(ic.solid_holes(p["id"]), key=lambda c: ic.inradius(p["id"], c))[:3]:
            out.append({"why": f"fill hole {ci}", "ops": [{"op": "fill", "part": p["id"], "ci": ci}]})
    return out


def _score(parts, curve, style, w, ref_mask, settings=None):
    from . import fit as F
    ic = M.Icon("alt", parts, settings or {}); ic.curve = curve
    m = R.mask([c for c, _ in ic.outline({"wght": w, "FILL": 0}, style)])
    return min(R.edge_score(m, ref_mask) or 0, R.edge_score(ref_mask, m) or 0), F.topology(m)


def choose(st, name, w=700, ratio=None, max_ops=3):
    """Pick the recipe that brings the icon's structure at `w` to the
    designer's drawing at `w`: one operation at a time, each the one that
    scores best, until pieces and holes match (or nothing helps). Returns
    the recipe, or None when the structure already matches."""
    from . import fit as F, rules as RU
    refs = st.references(name)
    if w not in refs: return None
    ref = R.mask(R.drawing_polys(open(refs[w]).read())); want = F.topology(ref)
    ic = st.icon(name); style = st.style; curve = st.curve()
    ratio = ratio if ratio is not None else RU.ratio_for(st)
    def ruled(parts):
        tmp = M.Icon(name, parts, {}); tmp.curve = curve
        g, _ = RU.keep_gaps(tmp, style, ratio)
        sets = {"sides": g["sides"], "rule_ends": g["ends"], "holds": g["holds"]}
        return {k: v for k, v in sets.items() if v}
    parts = ic.parts; ops = []
    sc, topo = _score(parts, curve, style, w, ref, ruled(parts))
    if topo == want: return None
    for _ in range(max_ops):
        tmp = M.Icon(name, parts, {}); tmp.curve = curve
        best = None
        for cand in candidates(tmp):
            try:
                np_ = build_parts(parts, cand["ops"])
                s2, t2 = _score(np_, curve, style, w, ref, ruled(np_))
            except Exception:
                continue
            # closer in structure first, then edges
            dist = abs(t2[0] - want[0]) + abs(t2[1] - want[1])
            key = (dist, -s2)
            if best is None or key < best[0]: best = (key, cand, np_, s2, t2)
        if best is None: break
        cur = abs(topo[0] - want[0]) + abs(topo[1] - want[1])
        if best[0][0] >= cur: break                  # only a step that brings the structure closer
        # the recipe refers to contour numbers of the source; ops after the
        # first are built on the result, so contour numbers are re-read
        ops.append(best[1]); parts = best[2]; sc, topo = best[3], best[4]
        if topo == want: break
    if not ops: return None
    return {"steps": ops, "score": round(sc, 4), "topo": list(topo), "want": list(want)}


def parts_of(source_parts, alt):
    """Rebuild the alternate's parts from the source and its recipe."""
    parts = source_parts
    for step in alt["steps"]:
        parts = build_parts(parts, step["ops"])
    return parts


class AltView:
    """The alternate as a set-like view, so rules.apply and fit.fit_placement
    work on it unchanged: its parts, its own settings, and only the
    references at or past its swap weight."""
    def __init__(self, st, name):
        self.st, self.name = st, name
        self.meta = st.meta; self.style = st.style

    def _alt(self): return self.st.settings(self.name).get("alternate") or {}
    def curve(self): return self.st.curve()
    def icon(self, name):
        ic = M.Icon(name + ".alt", parts_of(self.st.icon(self.name).parts, self._alt()), self.settings(name))
        ic.curve = self.curve(); return ic
    def settings(self, name): return dict(self._alt().get("settings") or {})
    def save_settings(self, name, sets):
        s = dict(self.st.settings(self.name)); a = dict(s.get("alternate") or {}); a["settings"] = sets
        s["alternate"] = a; self.st.save_settings(self.name, s)
    def references(self, name):
        frm = self._alt().get("from", SWITCH)
        return {w: p for w, p in self.st.references(self.name).items() if w >= frm}


def apply(st, name, w=700, frm=SWITCH, fit=True):
    """Choose and store an alternate for one icon, run the rules on it, and
    Fit it to the drawings past its swap weight. Returns the recipe or None."""
    from . import rules as RU, fit as F
    s = dict(st.settings(name)); s.pop("alternate", None); st.save_settings(name, s)
    refs = st.references(name)
    if w not in refs: return None
    # the icon as it stands (rules and Fit applied) already matches: nothing to do
    ref = R.mask(R.drawing_polys(open(refs[w]).read()))
    def score(ic):
        m = R.mask([c for c, _ in ic.outline({"wght": w, "FILL": 0}, st.style)])
        return min(R.edge_score(m, ref) or 0, R.edge_score(ref, m) or 0)
    before = score(st.icon(name))
    if before >= 0.99: return None
    alt = choose(st, name, w)
    if alt is None: return None
    s = dict(st.settings(name)); s["alternate"] = dict(alt, **{"from": frm, "by": "rule:structure", "settings": {}})
    st.save_settings(name, s)
    view = AltView(st, name)
    RU.apply(view, name)
    if fit and view.references(name): F.fit_placement(view, name)
    # kept only if the alternate, placed, beats the icon it would replace
    if score(view.icon(name)) <= before:
        s = dict(st.settings(name)); s.pop("alternate", None); st.save_settings(name, s)
        return None
    return st.settings(name)["alternate"]
