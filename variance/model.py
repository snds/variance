"""From source + settings to masters, with every value's tier.

Token tiers for geometry (docs/design/app-flows.md):
  Style    the set's rule ("pen" or "anchored")           global
  Context  what the rule does for this kind of edge        semantic
  Manual   a designer's setting on one part                component
A lower tier wins. Every resolved value carries the tier it came from.

Widths here are PLACEHOLDERS, not Material's values (Material's internal
numbers are not public): a stroke drawn at width W0 is 0.34 W0 at wght 100
and 1.66 W0 at wght 700.
"""
import math
import numpy as np
from . import geom, source as S

AXES = {"wght": (100, 400, 700), "FILL": (0, 1)}
DEFAULT = {"wght": 400, "FILL": 0}
WIDTH_FACTOR = [(100, 0.34), (400, 1.0), (700, 1.66)]   # placeholder
MIN_WIDTH = 20          # 0.5 px at 24 px
MIN_GAP = 20            # 0.5 px
STYLES = {
    "pen": "Pen: every stroke widens and thins about its centre-line.",
    "anchored": "Anchored: counters hold still and outside edges move; lone strokes stay centred.",
}

def piecewise(x, table):
    if x <= table[0][0]: return table[0][1]
    for (x0, y0), (x1, y1) in zip(table, table[1:]):
        if x0 <= x <= x1: return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return table[-1][1]

def wkey(w): return str(int(round(w)))

class Icon:
    """One icon: its parts, parsed skeletons and settings."""
    def __init__(self, name, parts, settings=None):
        self.name = name; self.parts = parts; self.settings = settings or {}
        self.sk = {p["id"]: S.skeleton(p) for p in parts}
        self._counter = {}
        self.issues = set()     # structure problems met while drawing (construct.py)
        self.curve = WIDTH_FACTOR   # the set's weight curve: [(wght, width factor)]

    # ---- which contours of a filled shape are holes
    def solid_holes(self, pid):
        """Contours of a solid part that bound a hole, read from the source's
        own nonzero fill: just inside the contour (on the side its area
        lies) the source is empty. Decided once from the source."""
        key = ("holes", pid)
        if key not in self._counter:
            from . import construct as K
            sk = self.sk[pid]
            polys = [[geom.bez(s, k / 8) for s in segs for k in range(8)] for segs, closed, dot in sk if segs]
            holes = set()
            for ci, (segs, closed, dot) in enumerate(sk):
                if not segs or len(sk) < 2: continue
                poly = [geom.bez(s, k / 8) for s in segs for k in range(8)]
                inward = "left" if geom.signed_area(poly) < 0 else "right"   # y down: area < 0 runs anticlockwise on screen
                votes = 0
                # every edge votes by its length: a short edge's probe can land
                # in a neighbouring shape (Phosphor's steering wheel)
                for s0 in segs:
                    m = geom.bez(s0, 0.5); nl = geom.left_of(geom.tangent(s0, 0.5))
                    sg = 1 if inward == "left" else -1
                    probe = (m[0] + nl[0] * 2 * sg, m[1] + nl[1] * 2 * sg)
                    if not _inside(probe, poly): sg = -sg; probe = (m[0] + nl[0] * 2 * sg, m[1] + nl[1] * 2 * sg)
                    L = geom._seg_len(s0)
                    votes += L if K.winding([probe], polys)[0] == 0 else -L
                if votes > 0: holes.add(ci)
            self._counter[key] = holes
        return self._counter[key]

    def hole_parent(self, pid, ci):
        """The contour of the same part that a hole sits in (the smallest
        one around it), or None."""
        sk = self.sk[pid]; segs = sk[ci][0]
        p = geom.bez(segs[0], 0.0); best = None
        for cj, (sj, cl, d) in enumerate(sk):
            if cj == ci or not sj: continue
            poly = [geom.bez(s, k / 8) for s in sj for k in range(8)]
            if _inside(p, poly):
                a = abs(geom.signed_area(poly))
                if best is None or a < best[0]: best = (a, cj)
        return best[1] if best else None

    def keeps_counter(self, pid, ci, style):
        """A detail's own counter stays open at FILL 1: when the detail turns
        to a knockout, its counter is what shows as ink inside it."""
        if ci is None: return False
        return (pid, ci) in self.plan(style)["details"]

    def self_crossing(self, pid, ci):
        """Does this closed centre-line cross itself? From the source."""
        key = ("x", pid, ci)
        if key not in self._counter:
            segs = self.sk[pid][ci][0]
            pts = [geom.bez(s, (k + 0.37) / 8) for s in segs for k in range(8)]   # off the segment ends and middles
            n = len(pts); hit = False
            def cross(p1, p2, p3, p4):
                d = lambda a, b, c: (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
                a, b, c, e = d(p1, p2, p3), d(p1, p2, p4), d(p3, p4, p1), d(p3, p4, p2)
                tol = 1e-6 * ((p2[0] - p1[0]) ** 2 + (p2[1] - p1[1]) ** 2 + (p4[0] - p3[0]) ** 2 + (p4[1] - p3[1]) ** 2)
                if abs(a) <= tol and abs(b) <= tol: return False      # collinear (to rounding): not a crossing
                return a * b <= 0 and c * e <= 0             # <= : the line may cross right at a sample
            for i in range(n):
                for j in range(i + 2, n):
                    if i == 0 and j == n - 1: continue
                    if cross(pts[i], pts[(i + 1) % n], pts[j], pts[(j + 1) % n]): hit = True; break
                if hit: break
            self._counter[key] = hit
        return self._counter[key]

    def needs_union(self, part, ci):
        """Draw this round stroke as the union of its segments? Yes when one
        outline around it would overlap itself: the line runs back within a
        stroke width of itself, or an offset side overruns the line (a
        counter smaller than the stroke, a hairpin, a tiny closing segment).
        Decided once, from the source at its own width."""
        key = ("u", part["id"], ci)
        if key not in self._counter:
            from scipy.spatial import cKDTree
            segs, closed, _ = self.sk[part["id"]][ci]
            hw = part["width"] / 2
            hit = self.self_touching(part["id"], ci, part["width"])
            if not hit:
                cpts = []
                for sg in segs:
                    n = max(2, int(geom._seg_len(sg) / 2.0)); cpts.extend(geom.bez(sg, k / n) for k in range(n + 1))
                tree = cKDTree(np.asarray(cpts))
                areas = []
                for sd in ("left", "right"):
                    side = geom.offset_side(segs, closed, lambda si: hw, sd, part.get("join", "round"))
                    d, _ = tree.query(np.asarray(side, float))
                    if (d < hw * 0.96 - 0.5).any(): hit = True; break
                    areas.append(geom.signed_area(side))
                # a closed line smaller than its stroke: the inside offset turns inside
                # out and comes back bigger than the line (Lucide's skull's nose), so
                # neither side lies inside it and it would cut a hole
                if not hit and closed and len(areas) == 2:
                    a0 = abs(geom.signed_area(cpts))
                    if min(abs(a) for a in areas) >= a0 or areas[0] * areas[1] < 0: hit = True
            self._counter[key] = hit
        return self._counter[key]

    def self_touching(self, pid, ci, width):
        """Does this centre-line come back within a stroke width of itself,
        away from where it simply bends? From the source."""
        key = ("t", pid, ci)
        if key not in self._counter:
            from scipy.spatial import cKDTree
            segs, closed, _ = self.sk[pid][ci]
            pts, arc = [], []; acc = 0.0; prev = None
            for sg in segs:
                n = max(2, int(geom._seg_len(sg) / 8.0))
                for k in range(n + 1):
                    q = geom.bez(sg, k / n)
                    if prev is not None: acc += math.dist(prev, q)
                    pts.append(q); arc.append(acc); prev = q
            arc = np.asarray(arc); hit = False
            total = acc
            for i, j in cKDTree(np.asarray(pts)).query_pairs(width * 0.98):
                da = abs(arc[i] - arc[j])
                if closed: da = min(da, total - da)          # round the seam
                if da > width * 2.5: hit = True; break
            self._counter[key] = hit
        return self._counter[key]

    def inradius(self, pid, ci):
        """The widest a closed centre-line's inside gets: half the width of
        the biggest circle that fits in it, in units, from the source."""
        key = ("inr", pid, ci)
        if key not in self._counter:
            from . import raster as R
            from scipy import ndimage as ndi
            segs = self.sk[pid][ci][0]
            poly = [geom.bez(s, k / 16) for s in segs for k in range(16)]
            m = R.mask([poly])
            self._counter[key] = float(ndi.distance_transform_edt(m).max()) * (960.0 / R.RES) if m.any() else 0.0
        return self._counter[key]

    def degenerate(self, pid, ci):
        segs = self.sk[pid][ci][0]
        poly = [geom.bez(s, k / 8) for s in segs for k in range(8)]
        return len(segs) < 2 or abs(geom.signed_area(poly)) < 4.0     # a zero-area sliver some exports leave behind

    # ---- which side of a closed contour is its counter
    def counter_side(self, pid, ci):
        key = (pid, ci)
        if key not in self._counter:
            segs, closed, _ = self.sk[pid][ci]
            poly = [geom.bez(s, k / 8) for s in segs for k in range(8)]
            s0 = segs[0]; m = geom.bez(s0, 0.5); nl = geom.left_of(geom.tangent(s0, 0.5))
            probe = (m[0] + nl[0] * 2, m[1] + nl[1] * 2)
            self._counter[key] = "left" if _inside(probe, poly) else "right"
        return self._counter[key]

    def width(self, part, w):
        return part["width"] * piecewise(w, self.curve)

    # ---- resolution -----------------------------------------------------------
    def sides(self, part, ci, si, w, style):
        """(left, right, {"left": tier, "right": tier, "why": text}) for one segment."""
        W = self.width(part, w); W0 = part["width"]
        segs, closed, _ = self.sk[part["id"]][ci]
        ent = self.settings.get("sides", {}).get(part["id"], {}).get(f"{ci}.{si}")
        if ent:
            amt = ent.get("amount", {}).get(wkey(w))
            if amt is not None:
                return amt[0], amt[1], {"tier": "Manual", "why": f"Set by hand at wght {wkey(w)}", "by": ent.get("by", "manual")}
            hold = ent.get("hold", {})
            h = hold.get(wkey(w)) or hold.get("*")
            if h:
                return (*_held(h, W, W0), {"tier": "Manual", "why": f"Pinned: {h} side holds" + ("" if hold.get("*") == h else f" at wght {wkey(w)}"),
                                           "by": ent.get("by", "manual"), "hold": h})
        if style == "anchored" and closed and not part.get("role", {}).get("open"):
            c = self.counter_side(part["id"], ci)
            l, r = _held(c, W, W0)
            return l, r, {"tier": "Context", "why": "Closed stroke: the counter side holds", "hold": c}
        if style == "anchored":
            return W / 2, W / 2, {"tier": "Context", "why": "Lone stroke: centred"}
        return W / 2, W / 2, {"tier": "Style", "why": "Pen: centred"}

    def ends(self, part, ci, w):
        e = self.settings.get("ends", {}).get(part["id"], {}).get(str(ci), {}).get(wkey(w))
        if e is not None: return tuple(e), {"tier": "Manual", "why": f"End moved at wght {wkey(w)}"}
        e = (self.settings.get("rule_ends") or {}).get(part["id"], {}).get(str(ci), {}).get(wkey(w))
        if e is not None: return tuple(e), {"tier": "Context", "why": f"Rule: end held back so a gap stays open at wght {wkey(w)}"}
        return (0.0, 0.0), {"tier": "Style", "why": "Ends follow the width"}

    # ---- outlines ---------------------------------------------------------------
    def solid_grow(self, w):
        """How far a filled shape's edges move at wght w: half the change in
        its own line weight, so outlined art thins and thickens like strokes."""
        T = self.solid_weight()
        return (T * piecewise(w, self.curve) - T) / 2

    def solid_weight(self):
        """The line weight a filled (outlined) drawing was drawn at: twice the
        typical distance from its ridges to its edge, from the source alone.
        80 units (2 px at 24) when there's nothing to measure."""
        if getattr(self, "_solid_w", None) is None:
            from . import raster as R
            from scipy import ndimage as ndi
            solids = [p for p in self.parts if p["kind"] != "stroke" and not (p.get("role") or {}).get("knockout")]
            T = 80.0
            if solids:
                m = R.mask(R.parts_polys(solids))
                if m.sum() > 50:
                    d = ndi.distance_transform_edt(m)
                    ridge = (d == ndi.maximum_filter(d, size=5)) & (d >= 2)
                    if ridge.sum() >= 10:
                        T = float(np.clip(2 * np.median(d[ridge]) * (960.0 / R.RES), 20.0, 160.0))
                        T = round(T / 2) * 2.0          # steady to small raster changes
            self._solid_w = T
        return self._solid_w

    def counter_polygon(self, part, ci, style):
        """A closed stroke's counter at the default, as points."""
        for c, info in self.part_contours(part, ci, DEFAULT, style):
            if info["role"] == "counter": return c
        return []

    def is_hole(self, part, ci):
        return part["kind"] != "stroke" and ci in self.solid_holes(part["id"])

    def plan(self, style):
        """Cuts and FILL details, decided once at the default (construct.py)."""
        if getattr(self, "_plan_style", None) != style:
            from . import construct as K
            self._plan = K.plan(self, style); self._plan_style = style
        return self._plan

    def outline(self, loc, style):
        """[(contour points, info)] at a location. info: part, ci, role
        ('ink' | 'counter' | 'knockout'). Ink runs one way, counters and
        knockouts the other. Which contours to reverse is decided once, at the
        default location, and applied everywhere, so direction comes from the
        source, never from one master's geometry."""
        if getattr(self, "_flip_style", None) != style:
            base = self._raw(DEFAULT, style)
            self._flip = [(geom.signed_area(c) < 0) != (info["role"] != "ink") for c, info in base]
            self._flip_style = style
            for i, (c, info) in enumerate(base):     # a FILL twin runs against its detail, whatever its own shape
                if "twin_of" in info: self._flip[i] = self._flip[info["twin_of"]]
        raw = self._raw(loc, style)
        out = [((c[::-1] if f else c), info) for (c, info), f in zip(raw, self._flip)]
        return self.placed(out, loc.get("wght", 400))

    def edge_moves(self, pid, ci, w, n):
        """Extra outward move of each edge of a filled shape's contour at
        wght w (units, along the contour's own outside; 0 at the default):
        settings edges["pid.ci.si"][wkey]. Fit writes these from a
        reference; a designer can drag an edge to set one. Rules write
        holds["pid.ci.si"][wkey] (rules.py: an edge that faces a gap holds
        still); the two add."""
        out = [0.0] * n
        for table in (self.settings.get("edges") or {}, self.settings.get("holds") or {}):
            if not table: continue
            for si in range(n):
                t = table.get(f"{pid}.{ci}.{si}")
                if t: out[si] += piecewise(w, sorted([(400, 0.0)] + [(int(k), float(v)) for k, v in t.items()]))
        return out

    # ---- placement fixes: nudges per part and a frame per glyph, per weight
    def group_of(self, pid, ci):
        """The key a nudge is stored under: a filled shape's hole moves with
        the shape it's cut from; everything else by its own contour."""
        part = next((p for p in self.parts if p["id"] == pid), None)
        if part is not None and part["kind"] != "stroke" and ci is not None and ci in self.solid_holes(pid):
            par = self.hole_parent(pid, ci)
            if par is not None: ci = par
        return f"{pid}.{ci}"

    def group_centre(self, g):
        """Centre of a nudge group's bounding box, read from the source."""
        key = ("centre", g)
        if key not in self._counter:
            pts = [geom.bez(sg, t) for part in self.parts for ci, (segs, closed, dot) in enumerate(self.sk[part["id"]])
                   if self.group_of(part["id"], ci) == g for sg in segs for t in (0, .5)]
            if not pts:
                pts = [dot for part in self.parts for ci, (segs, closed, dot) in enumerate(self.sk[part["id"]])
                       if self.group_of(part["id"], ci) == g and dot] or [(480.0, 480.0)]
            xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
            self._counter[key] = ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2)
        return self._counter[key]

    def placed(self, contours, w):
        """Apply the icon's placement settings at wght w, interpolated
        between the weights they were set at (0 at the default):
          nudge[group][wkey] = [dx, dy]  moves one part, or
                     [dx, dy, sx, sy]   resizes it about its own centre
                                        (from the source) first
          frame[wkey] = [scale, dx, dy]  resizes the glyph about the em's
                                         centre, then moves it
        These are what Fit writes from a reference drawing, and what a
        designer edits by hand. Moving points never changes structure."""
        nudge = self.settings.get("nudge") or {}; frame = self.settings.get("frame") or {}
        if not nudge and not frame: return contours
        def at_w(table, zero):
            pts = sorted([(400, zero)] + [(int(k), v) for k, v in table.items()])
            return [piecewise(w, [(x, v[i]) for x, v in pts]) for i in range(len(zero))]
        out = []
        for c, info in contours:
            g = self.group_of(info["part"], info.get("ci")); t = nudge.get(g)
            if t:
                if any(len(v) > 2 for v in t.values()):
                    t = {k: list(v) + [1.0, 1.0][len(v) - 2:] for k, v in t.items()}
                    dx, dy, sx, sy = at_w(t, [0.0, 0.0, 1.0, 1.0]); cx, cy = self.group_centre(g)
                    c = [(cx + (x - cx) * sx + dx, cy + (y - cy) * sy + dy) for x, y in c]
                else:
                    dx, dy = at_w(t, [0.0, 0.0]); c = [(x + dx, y + dy) for x, y in c]
            out.append((c, info))
        if frame:
            s, dx, dy = at_w(frame, [1.0, 0.0, 0.0])
            out = [([(480 + (x - 480) * s + dx, 480 + (y - 480) * s + dy) for x, y in c], info) for c, info in out]
        return out

    def _raw(self, loc, style):
        from . import construct as K
        w = loc.get("wght", 400); fill = loc.get("FILL", 0)
        P = self.plan(style); out = []; zones = {}
        for part in self.parts:
            role = part.get("role") or {}
            if part["id"] in P["cutters"] and (role.get("hidden") or part["kind"] == "stroke" and role.get("knockout")):
                continue                                        # a hidden cutter or a knockout stroke only removes ink
            for ci, (segs, closed, dot) in enumerate(self.sk[part["id"]]):
                cut = P["cuts"].get((part["id"], ci))
                if cut:
                    cid = cut["cutter"]
                    if cid not in zones:
                        cp = next(q for q in self.parts if q["id"] == cid)
                        zones[cid] = K.zone(self, cp, w, style)
                    out.extend(self._pieces(part, ci, segs, closed, cut, zones[cid], w, style)); continue
                cs = self.part_contours(part, ci, loc, style)
                if (part["id"], ci) in P["details"]:
                    start = len(out)
                    out.extend((_collapse(c, fill) if fill else c, i) for c, i in cs)
                    for j, (c, i) in enumerate(cs):         # twins: collapsed at FILL 0, the detail's shape at FILL 1
                        out.append((list(reversed(_collapse(c, 1 - fill) if fill < 1 else c)),
                                    dict(i, role="knockout", twin_of=start + j, fill_rule=True)))
                    continue
                out.extend(cs)
        return out

    def part_contours(self, part, ci, loc, style):
        """One contour of one part, as drawn with no cuts and no FILL rule."""
        w = loc.get("wght", 400); fill = loc.get("FILL", 0)
        role = part.get("role") or {}
        segs, closed, dot = self.sk[part["id"]][ci]
        ko = bool(role.get("knockout"))
        info = {"part": part["id"], "ci": ci, "role": "knockout" if ko else "ink"}
        if part["kind"] == "stroke":
            W = self.width(part, w)
            if dot is not None or not segs:
                return [(geom.dot_contour(dot or (0, 0), W / 2), info)]
            sd = [self.sides(part, ci, si, w, style) for si in range(len(segs))]
            cs = geom.stroke_contours(segs, closed, lambda si: sd[si][0], lambda si: sd[si][1],
                                      part.get("cap", "butt"), part.get("join", "round"), self.ends(part, ci, w)[0])
            if closed and len(segs) >= 2 and self.self_crossing(part["id"], ci):
                # a closed line that crosses itself (an infinity sign) has no one
                # inside: draw it as two open halves with round ends, which meet
                # flush, so the ink is the line's and nothing else
                h = len(segs) // 2; out = []
                for a, b in ((0, h), (h, len(segs))):
                    out += [(c, info) for c in geom.stroke_contours(segs[a:b], False, lambda si, a=a: sd[a + si][0],
                                                                    lambda si, a=a: sd[a + si][1], "round", part.get("join", "round"))]
                return out
            if closed and part.get("cap") == "round" and part.get("join", "round") == "round" and len(segs) >= 2 \
                    and self.needs_union(part, ci):
                # a closed line whose sides come within a stroke width of each
                # other (a knife blade, a bowl with a rim): its inside offset
                # overruns the ink. Draw the line as the union of its segments,
                # and give FILL its own patch, the area inside the line, which
                # is a point at FILL 0 and the whole inside at FILL 1.
                out = []
                for i in range(len(segs)):
                    out += [(c, info) for c in geom.stroke_contours(
                        segs[i:i + 1], False, lambda si, i=i: sd[i][0], lambda si, i=i: sd[i][1], "round", "round")]
                if not role.get("open") and not ko:
                    patch = [geom.bez(sg, k / geom.steps_of(sg)) for sg in segs for k in range(geom.steps_of(sg))]
                    if geom.signed_area(patch) < 0: patch = patch[::-1]   # run the way ink runs (a point at the default can't say)
                    out.append((_collapse(patch, 1 - fill), dict(info, fill_patch=True)))
                return out
            if closed:
                side = self.counter_side(part["id"], ci)
                outer, inner = (cs[0], cs[1]) if side == "right" else (cs[1], cs[0])
                if fill and not role.get("open") and not self.keeps_counter(part["id"], ci, style):
                    inner = _collapse(inner, fill)
                return [(outer, info), (inner, dict(info, role="ink" if ko else "counter"))]
            if part.get("cap") == "round" and part.get("join", "round") == "round" and len(segs) >= 2 \
                    and self.needs_union(part, ci):
                # an open line that runs back alongside or across itself (a dome
                # closed by its own baseline, a hook): one outline around all of it
                # overlaps itself and cancels or fills under the winding rule.
                # Round ends and joins make the line the union of its segments,
                # each drawn alone, which is exactly what the drawing shows.
                e = self.ends(part, ci, w)[0]; n = len(segs); out = []
                for i in range(n):
                    out += [(c, info) for c in geom.stroke_contours(
                        segs[i:i + 1], False, lambda si, i=i: sd[i][0], lambda si, i=i: sd[i][1], "round", "round",
                        (e[0] if i == 0 else 0.0, e[1] if i == n - 1 else 0.0))]
                return out
            return [(cs[0], info)]
        if not segs or self.degenerate(part["id"], ci): return []
        g = self.solid_grow(w)
        if ci in self.solid_holes(part["id"]):
            # a hole in a filled shape: its edge is ink's edge, so it moves into
            # the hole as weight grows, and closes up at FILL 1 like a counter
            mv = self.edge_moves(part["id"], ci, w, len(segs))
            c = geom.solid_contour(segs, lambda si: -g + mv[si])
            if fill and not role.get("open") and not self.keeps_counter(part["id"], self.hole_parent(part["id"], ci), style):
                c = _collapse(c, fill)
            return [(c, dict(info, role="ink" if ko else "counter"))]
        mv = self.edge_moves(part["id"], ci, w, len(segs))
        return [(geom.solid_contour(segs, lambda si: g + mv[si]), info)]

    def _pieces(self, part, ci, segs, closed, cut, z, w, style):
        """A stroke contour split by a cutter: one open piece per run outside
        the zone. Which segments each piece spans is fixed at the default;
        only where it starts and ends moves."""
        from . import construct as K
        cr, _ = K.crossings(segs, closed, z)
        us = K.match(cr, cut, len(segs), closed)
        if us is None:
            # the cutter crosses a different number of times here: keep the
            # default's crossings so the structure holds, and say so
            self.issues.add(("crossings", part["id"], ci, w))
            us = cut["u_default"]
        n = len(segs); out = []
        cap = part.get("cap", "butt"); join = part.get("join", "round")
        for j, pc in enumerate(cut["pieces"]):
            u0 = us[pc["k0"]] if pc["k0"] is not None and pc["k0"] < len(us) else 0.0
            u1 = us[pc["k1"]] if pc["k1"] is not None and pc["k1"] < len(us) else float(n)
            ps = K.piece_segments(segs, closed, u0, u1, pc["span"])
            sd = [self.sides(part, ci, si, w, style) for si in pc["span"]]
            e = self.ends(part, ci, w)[0]
            ring = K.piece_ring(ps, lambda k: sd[k][0], lambda k: sd[k][1], cap, join,
                                pc["cut0"], pc["cut1"], (0.0 if pc["cut0"] else e[0], 0.0 if pc["cut1"] else e[1]), z,
                                src=[segs[i] for i in pc["span"]],
                                round_cut=bool((next(q for q in self.parts if q["id"] == cut["cutter"]).get("role") or {}).get("round")))
            out.append((ring, {"part": part["id"], "ci": ci, "role": "ink", "piece": j}))
        return out

def _held(side, W, W0):
    """Distances (left, right) when `side` holds still at its default place."""
    if side == "centre": return W / 2, W / 2
    if side == "left": return W0 / 2, W - W0 / 2
    return W - W0 / 2, W0 / 2

def _collapse(pts, t):
    cx = sum(p[0] for p in pts) / len(pts); cy = sum(p[1] for p in pts) / len(pts)
    return [(p[0] + (cx - p[0]) * t, p[1] + (cy - p[1]) * t) for p in pts]

def _inside(p, poly):
    x, y = p; ins = False; n = len(poly)
    for i in range(n):
        x0, y0 = poly[i]; x1, y1 = poly[(i + 1) % n]
        if (y0 > y) != (y1 > y):
            xi = x0 + (y - y0) * (x1 - x0) / (y1 - y0)
            if xi > x: ins = not ins
    return ins

def masters():
    """Master locations: every corner of the enabled axes, default first."""
    locs = [dict(DEFAULT)]
    for w in AXES["wght"]:
        for f in AXES["FILL"]:
            l = {"wght": w, "FILL": f}
            if l != DEFAULT: locs.append(l)
    return locs


def _mix(a, b, t):
    return [([(p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t) for p, q in zip(ca, cb)], ia) for (ca, ia), (cb, _) in zip(a, b)]

def at(icon, loc, style):
    """The outline the font will draw at any location: masters are built at
    the corners and everything between is interpolated, exactly as the
    variable font does it (masters share structure, so this is a plain mix)."""
    w = min(700, max(100, loc.get("wght", 400))); f = min(1, max(0, loc.get("FILL", 0)))
    if getattr(icon, "alt", None) is not None and w >= icon.alt_from:
        icon = icon.alt            # the font's rule swaps the alternate in here
    ws = AXES["wght"]
    if w <= ws[1]: w0, w1 = ws[0], ws[1]
    else: w0, w1 = ws[1], ws[2]
    tw = (w - w0) / (w1 - w0)
    def corner(wv, fv): return icon.outline({"wght": wv, "FILL": fv}, style)
    if f in (0, 1) and w in ws: return corner(w, f)
    lo = _mix(corner(w0, 0), corner(w1, 0), tw)
    if f == 0: return lo
    hi = _mix(corner(w0, 1), corner(w1, 1), tw)
    return _mix(lo, hi, f)
