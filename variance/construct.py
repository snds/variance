"""Cuts, knockouts and the FILL knockout rule, with fixed structure.

A boolean at every master would give each master its own point count, and
the font couldn't interpolate. So the structure is decided once, at the
default (wght 400, FILL 0), and every master only moves points
(research 01's rules; research 02's skeleton-space cut):

Cuts and knockout strokes
  A cutter's zone is its own outline grown by the gap (gap 0 for a
  knockout). Every stroke it cuts is split on its centre-line where the
  centre-line enters and leaves the zone. The pieces, and which segments
  each piece spans, come from the default; at other masters the crossing
  points move. A cut end is flat (butt), and each of its two corners slides
  along the stroke to the zone's edge, so the end follows the cutter's
  angle. A `cut` cuts the parts below it; a `knockout` stroke cuts every
  stroke. Hidden cutters and knockout strokes draw nothing themselves.

FILL knockout rule (research 05: flood, and details knock out)
  A part that sits wholly inside another stroke's counter is a detail. At
  FILL 1 the counter is flooded (it collapses, as before), the detail's ink
  collapses to nothing, and a twin of the detail, running the other way,
  opens to the detail's shape. So the detail becomes a white shape in a
  filled one. At FILL 0 the twin is collapsed and draws nothing.

Coordinates are the source's: 960 em, y down.
"""
import math
import numpy as np
from . import geom

SAMPLES = 48            # centre-line samples per segment when looking for crossings
SLIDE = 240             # how far a cut end's corner may slide to the zone edge, units

# ---- small geometry -------------------------------------------------------------

def split(s, t):
    """De Casteljau: segment s split at t -> (first, second)."""
    p0, c1, c2, p3 = s
    l = geom._lerp
    a = l(p0, c1, t); b = l(c1, c2, t); c = l(c2, p3, t)
    d = l(a, b, t); e = l(b, c, t); f = l(d, e, t)
    return (p0, a, d, f), (f, e, c, p3)

def sub(s, t0, t1):
    """The part of segment s between t0 and t1."""
    if t0 > 0: s = split(s, t0)[1]
    if t1 < 1: s = split(s, (t1 - t0) / (1 - t0) if t0 < 1 else 1.0)[0]
    return s

def winding(pts, polys):
    """Nonzero winding of each point (N, 2) against point contours."""
    pts = np.asarray(pts, float); w = np.zeros(len(pts), int)
    for poly in polys:
        P = np.asarray(poly, float)
        if len(P) < 3: continue
        A = P; B = np.roll(P, -1, axis=0)
        for (x0, y0), (x1, y1) in zip(A, B):
            up = (y0 <= pts[:, 1]) & (y1 > pts[:, 1]); dn = (y0 > pts[:, 1]) & (y1 <= pts[:, 1])
            if not (up | dn).any(): continue
            with np.errstate(divide="ignore", invalid="ignore"):
                xi = x0 + (pts[:, 1] - y0) * (x1 - x0) / (y1 - y0)
            right = xi > pts[:, 0]
            w += np.where(up & right, 1, 0) - np.where(dn & right, 1, 0)
    return w

def inside_poly(p, poly):
    return winding([p], [poly])[0] != 0

# ---- the cutter's zone at a master ------------------------------------------------

class Zone:
    """Where a cutter removes ink at one master."""
    def __init__(self, polys, half=None):
        self.polys = polys; self.half = half          # half: (point, normal) keeps only that side
    def inside(self, pts):
        pts = np.atleast_2d(np.asarray(pts, float))
        ins = winding(pts, self.polys) != 0
        if self.half is not None:
            (px, py), (nx, ny) = self.half
            ins &= ((pts[:, 0] - px) * nx + (pts[:, 1] - py) * ny) > 0
        return ins

def zone(icon, part, w, style):
    """The cutter's outline at wght w, grown by its gap."""
    role = part.get("role") or {}
    gap = float(role.get("cut", 0.0) or 0.0)
    polys = []
    for ci, (segs, closed, dot) in enumerate(icon.sk[part["id"]]):
        if part["kind"] == "stroke":
            W = icon.width(part, w)
            if dot is not None or not segs:
                polys.append(geom.dot_contour(dot or (0, 0), W / 2 + gap)); continue
            sd = [icon.sides(part, ci, si, w, style) for si in range(len(segs))]
            polys.extend(geom.stroke_contours(segs, closed, lambda si: sd[si][0] + gap, lambda si: sd[si][1] + gap,
                                              part.get("cap", "butt"), part.get("join", "round"), icon.ends(part, ci, w)[0]))
        elif segs:
            g = icon.solid_grow(w)
            polys.append(geom.solid_contour(segs, lambda si: g + gap))
    half = None
    if role.get("side") in ("left", "right"):
        sk = [s for segs, _, _ in icon.sk[part["id"]] for s in segs]
        if sk:
            a, b = sk[0][0], sk[-1][3]; t = (b[0] - a[0], b[1] - a[1]); L = math.hypot(*t) or 1.0
            nl = geom.left_of((t[0] / L, t[1] / L))
            n = nl if role["side"] == "left" else (-nl[0], -nl[1])
            half = (a, n)
    return Zone(polys, half)

# ---- crossings and pieces ------------------------------------------------------------

def _at(segs, u):
    n = len(segs); u = u % n if n else 0
    i = min(int(u), n - 1); return geom.bez(segs[i], u - i)

def crossings(segs, closed, z):
    """Parameters u (segment index + t) where the centre-line enters or
    leaves the zone, in order, each with True if it enters."""
    n = len(segs)
    us = np.concatenate([np.linspace(i, i + 1, SAMPLES, endpoint=False) for i in range(n)] + ([[n]] if not closed else []))
    pts = [_at(segs, u) if u < n else segs[-1][3] for u in us]
    ins = z.inside(pts)
    out = []
    m = len(us)
    pairs = range(m) if closed else range(m - 1)
    for k in pairs:
        k2 = (k + 1) % m
        if ins[k] == ins[k2]: continue
        a, b = us[k], us[k2] if k2 > k else us[k2] + n
        for _ in range(24):
            mid = (a + b) / 2
            q = _at(segs, mid) if mid < n or closed else segs[-1][3]
            if z.inside([q])[0] == ins[k]: a = mid
            else: b = mid
        out.append(((a + b) / 2 % n if closed else (a + b) / 2, bool(ins[k2])))
    out.sort(key=lambda x: x[0])
    return out, bool(ins[0])

def pieces(segs, closed, cr, start_in):
    """Runs of the centre-line outside the zone: [(u0, u1, cut0, cut1)],
    cut0/cut1 = True where that end is made by the cut. For a closed
    centre-line a run may wrap (u1 < u0)."""
    n = len(segs)
    if not cr:
        return [] if start_in else [(0.0, float(n), False, False)]
    out = []
    if closed:
        exits = [i for i, (u, enters) in enumerate(cr) if not enters]
        for i in exits:
            u0 = cr[i][0]; u1 = cr[(i + 1) % len(cr)][0]
            out.append((u0, u1, True, True))
        return out
    cur = None if start_in else 0.0; cut0 = False
    for u, enters in cr:
        if enters and cur is not None: out.append((cur, u, cut0, True)); cur = None
        elif not enters: cur = u; cut0 = True
    if cur is not None: out.append((cur, float(n), cut0, False))
    return out

def piece_segments(segs, closed, u0, u1, span):
    """The sub-curve from u0 to u1 as segments, over exactly the segment
    indices in `span` (fixed at the default). Each span segment takes the
    part of the run that falls on it; one the run misses shrinks to a point
    at the run's end, so the count never changes."""
    n = len(segs); base = span[0]
    def rel(u):
        r = u - base
        if closed: r = (r + n / 2) % n - n / 2
        return r
    r0 = rel(u0); r1 = rel(u1)
    if closed and r1 <= r0: r1 += n
    out = []
    for k, i in enumerate(span):
        t0 = min(1.0, max(0.0, r0 - k)); t1 = min(1.0, max(0.0, r1 - k))
        if t1 < t0: t1 = t0
        out.append(sub(segs[i], t0, t1))
    return out

def span_of(u0, u1, n, closed):
    """Segment indices a run from u0 to u1 covers."""
    if closed and u1 <= u0: u1 += n
    a = int(math.floor(u0 + 1e-9)); b = int(math.ceil(u1 - 1e-9)) - 1
    b = max(a, b)
    return [i % n for i in range(a, b + 1)]

def slide(p, t, z, forward=True):
    """Move side end p along t (or -t) to the nearest place where it meets
    the zone's edge. Returns p unchanged if there is none within SLIDE."""
    d = np.array(t, float) * (1 if forward else -1)
    ss = np.arange(-SLIDE, SLIDE + 1, 2.0)
    pts = np.asarray(p, float)[None, :] + ss[:, None] * d[None, :]
    ins = z.inside(pts)
    k = np.nonzero(~ins[:-1] & ins[1:])[0]        # outside, then inside, moving along d
    if not len(k): return p
    j = k[np.argmin(np.abs(ss[k]))]
    a, b = ss[j], ss[j + 1]
    for _ in range(16):
        m = (a + b) / 2
        if z.inside([np.asarray(p) + m * d])[0]: b = m
        else: a = m
    s = a                                           # the outside bound: on the edge, never in the gap
    return (p[0] + d[0] * s, p[1] + d[1] * s)

# ---- the plan, decided once at the default ----------------------------------------------

def plan(icon, style):
    """Topology of cuts and FILL details, from the default.
    Returns {"cuts": {(pid, ci): [piece]}, "cutters": [pid], "solid_hits": [(cutter, solid)],
    "details": {(pid, ci): host}, "issues": [...]}"""
    parts = icon.parts; P = {"cuts": {}, "cutters": [], "solid_hits": [], "details": {}, "issues": []}
    ids = [p["id"] for p in parts]
    for k, c in enumerate(parts):
        role = c.get("role") or {}
        is_cut = "cut" in role; is_ko_stroke = role.get("knockout") and c["kind"] == "stroke"
        if not (is_cut or is_ko_stroke): continue
        z = zone(icon, c, 400, style)
        targets = parts[:k] if is_cut else [q for q in parts if q is not c]
        if is_ko_stroke and not any(t["kind"] == "stroke" and not (t.get("role") or {}).get("knockout") and
                                    any(crossings(segs, closed, z)[0] for segs, closed, dot in icon.sk[t["id"]] if segs)
                                    for t in targets if t["id"] != c["id"]):
            continue        # a knockout that crosses no stroke stays a hole drawn the other way (inside a solid)
        P["cutters"].append(c["id"])
        for t in targets:
            tr = t.get("role") or {}
            if t["id"] == c["id"] or tr.get("knockout") or "cut" in tr and tr.get("hidden"): continue
            if t["kind"] != "stroke":
                # does the zone overlap the solid's area? test a grid of the zone's own box
                body = [geom.solid_contour(segs, lambda si: 0.0) for segs, closed, dot in icon.sk[t["id"]] if segs]
                zp = np.vstack([np.asarray(q, float) for q in z.polys if len(q)]) if z.polys else np.zeros((0, 2))
                if len(zp) and body:
                    (x0, y0), (x1, y1) = zp.min(0), zp.max(0)
                    gx, gy = np.meshgrid(np.linspace(x0, x1, 24), np.linspace(y0, y1, 24))
                    g = np.stack([gx.ravel(), gy.ravel()], 1)
                    if (z.inside(g) & (winding(g, body) != 0)).any(): P["solid_hits"].append((c["id"], t["id"]))
                continue
            for ci, (segs, closed, dot) in enumerate(icon.sk[t["id"]]):
                if dot is not None or not segs: continue
                cr, start_in = crossings(segs, closed, z)
                if not cr: continue
                key = (t["id"], ci)
                prev = P["cuts"].get(key)
                if prev is not None:
                    P["issues"].append(("two-cutters", t["id"], c["id"])); continue
                ps = pieces(segs, closed, cr, start_in)
                P["cuts"][key] = {"cutter": c["id"], "n": len(cr), "u_default": [u for u, _ in cr], "enters": [e for _, e in cr], "pieces": [
                    {"span": span_of(u0, u1, len(segs), closed), "cut0": c0, "cut1": c1,
                     "k0": _index(cr, u0), "k1": _index(cr, u1)} for u0, u1, c0, c1 in ps]}
    # FILL details: wholly inside another closed stroke's counter at the default
    counters = []
    for p in parts:
        if (p.get("role") or {}).get("open") or (p.get("role") or {}).get("knockout"): continue
        for ci, (segs, closed, dot) in enumerate(icon.sk[p["id"]]):
            if p["kind"] == "stroke" and closed and segs and (p["id"], ci) not in P["cuts"]:
                counters.append(((p["id"], ci), icon.counter_polygon(p, ci, style)))
            elif p["kind"] != "stroke" and icon.is_hole(p, ci):          # a hole in a filled shape closes at FILL 1 too
                counters.append(((p["id"], ci), icon.counter_polygon(p, ci, style)))
    for p in parts:
        r = p.get("role") or {}
        if r.get("knockout") or r.get("hidden") or p["id"] in P["cutters"]: continue
        for ci, (segs, closed, dot) in enumerate(icon.sk[p["id"]]):
            if (p["id"], ci) in P["cuts"]: continue
            outline = icon.part_contours(p, ci, {"wght": 400, "FILL": 0}, style)
            pts = [q for c, _ in outline for q in c]
            if not pts: continue
            if p["kind"] != "stroke" and icon.is_hole(p, ci): continue
            for host, poly in counters:
                if host == (p["id"], ci) or (host[0] == p["id"] and p["kind"] == "stroke"): continue
                if len(poly) >= 3 and all(winding(pts, [poly]) != 0):
                    P["details"][(p["id"], ci)] = host; break
    return P

def match(cr, cut, n, closed):
    """The master's crossings put in the default's order: each default
    crossing takes the master crossing of the same kind (enter or leave)
    nearest to it, keeping their order round the contour. Returns None when
    no such matching exists (the structure would change)."""
    want = cut.get("enters"); us0 = cut["u_default"]
    if len(cr) != len(us0): return None
    m = len(cr); best = None
    for r in (range(m) if closed else (0,)):
        cand = [cr[(i + r) % m] for i in range(m)]
        if want is not None and [e for _, e in cand] != want: continue
        cost = 0.0
        for (u, _), u0 in zip(cand, us0):
            d = abs(u - u0)
            if closed: d = min(d, n - d)
            cost += d
        if best is None or cost < best[0]: best = (cost, [u for u, _ in cand])
    return best[1] if best else None

def _index(cr, u):
    for i, (v, _) in enumerate(cr):
        if abs(v - u) < 1e-9: return i
    return None

def _onto_edge(a, b, z):
    """The two corners of a cut end. One still deep in the gap (its side
    lies wholly inside, as on a thick ring's inner edge) moves along the cut
    line from the other corner to where it meets the gap's edge."""
    ia, ib = z.inside(np.asarray([a, b], float))
    def edge(o, i):
        lo, hi = 0.0, 1.0
        for _ in range(20):
            m = (lo + hi) / 2; q = (o[0] + (i[0] - o[0]) * m, o[1] + (i[1] - o[1]) * m)
            if z.inside([q])[0]: hi = m
            else: lo = m
        return (o[0] + (i[0] - o[0]) * lo, o[1] + (i[1] - o[1]) * lo)
    if ia and not ib: a = edge(b, a)
    elif ib and not ia: b = edge(a, b)
    return a, b

def _trim(side, z, at_end):
    """Side points next to a cut end that still sit in the gap move onto the
    end, so the cut stays clean (no notch). Point count is unchanged."""
    idx = range(len(side) - 2, 0, -1) if at_end else range(1, len(side) - 1)
    e = side[-1] if at_end else side[0]
    ins = z.inside(np.asarray([side[k] for k in idx], float)) if len(side) > 2 else []
    for k, i in zip(idx, ins):
        if not i: break
        side[k] = e

def _round_back(side_l, side_r, p0, t, wl, wr, z, at_end):
    """Turn a flat cut end into a round one that still just meets the gap.
    p0 is where the centre-line enters the zone. The end's centre moves back
    along the line until a half circle of the line's width clears the zone;
    side points past the new end fold onto it."""
    if z.half is not None:
        (hx, hy), (nx, ny) = z.half
        if abs((p0[0] - hx) * nx + (p0[1] - hy) * ny) < 2.0:
            return False                      # cut by the one-sided zone's own edge: under the cutter's ink
    sg = 1 if at_end else -1; r = (wl + wr) / 2
    ang = np.linspace(0, 2 * np.pi, 24, endpoint=False)
    ring = np.column_stack([np.cos(ang), np.sin(ang)]) * r
    def clear(b):
        c = (p0[0] - sg * t[0] * b, p0[1] - sg * t[1] * b)
        return not z.inside(ring + np.asarray(c)).any()
    lo, hi = 0.0, 4.0 * r
    if not clear(hi): return False            # the end runs along the cutter (under it): leave it flat
    for _ in range(18):
        m = (lo + hi) / 2
        if clear(m): hi = m
        else: lo = m
    back = hi; c = (p0[0] - sg * t[0] * back, p0[1] - sg * t[1] * back)
    n = geom.left_of(t)
    na, nb = (c[0] + n[0] * wl, c[1] + n[1] * wl), (c[0] - n[0] * wr, c[1] - n[1] * wr)
    for side, q in ((side_l, na), (side_r, nb)):
        idx = range(len(side) - 1, -1, -1) if at_end else range(len(side))
        for k in idx:
            ahead = ((side[k][0] - c[0]) * t[0] + (side[k][1] - c[1]) * t[1]) * sg >= -1e-9
            if ahead and math.dist(side[k], c) <= back + 2 * r: side[k] = q
            else: break
        if at_end: side[-1] = q
        else: side[0] = q
    return True


def piece_ring(psegs, left, right, cap, join, cut0, cut1, ext, z, src=None, round_cut=False):
    """Outline of one piece of a cut stroke. A cut end is flat, with each
    corner slid along the stroke to the zone's edge; with `round_cut` it is a
    round cap whose tip meets the zone instead (how Tabler draws its "-off"
    icons). An original end keeps the part's cap and end setting
    (ext = (start, end))."""
    L = geom.offset_side(psegs, False, left, "left", join, like=src)
    R = geom.offset_side(psegs, False, right, "right", join, like=src)
    t0 = geom.tangent(psegs[0], 0.0); t1 = geom.tangent(psegs[-1], 1.0)
    n = len(psegs) - 1
    def extent(c, w, e):
        if c == "round": return e
        return (w if c == "square" else 0.0) + e
    if cut1:
        L[-1] = slide(L[-1], t1, z, True); R[-1] = slide(R[-1], t1, z, True); ce, xe = "butt", 0.0
        L[-1], R[-1] = _onto_edge(L[-1], R[-1], z)
        _trim(L, z, True); _trim(R, z, True)
        if round_cut and _round_back(L, R, psegs[-1][3], t1, left(n), right(n), z, True): ce = "round"
    else:
        ce = cap; xe = extent(cap, (left(n) + right(n)) / 2, ext[1])
    if cut0:
        L[0] = slide(L[0], t0, z, False); R[0] = slide(R[0], t0, z, False); cs, xs = "butt", 0.0
        L[0], R[0] = _onto_edge(L[0], R[0], z)
        _trim(L, z, False); _trim(R, z, False)
        if round_cut and _round_back(L, R, psegs[0][0], t0, left(0), right(0), z, False): cs = "round"
    else:
        cs = cap; xs = extent(cap, (left(0) + right(0)) / 2, ext[0])
    if xe < 0:
        L[-1] = (L[-1][0] + t1[0] * xe, L[-1][1] + t1[1] * xe); R[-1] = (R[-1][0] + t1[0] * xe, R[-1][1] + t1[1] * xe); xe = 0.0
    if xs < 0:
        L[0] = (L[0][0] - t0[0] * xs, L[0][1] - t0[1] * xs); R[0] = (R[0][0] - t0[0] * xs, R[0][1] - t0[1] * xs); xs = 0.0
    return list(L) + geom.cap_points(L[-1], R[-1], t1, ce, xe) + R[::-1] + geom.cap_points(R[0], L[0], (-t0[0], -t0[1]), cs, xs)
