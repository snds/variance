"""Rebuild a source the way a designer would have built it, from what the
drawing shows.

Many icons arrive already "expanded": the result of a boolean is drawn, not
the boolean. An "-off" icon's lines stop short on both sides of the slash;
the designer drew a whole line and cut it with the slash. Kept as drawn, the
gap is fixed ink, so a heavier slash closes it. Rebuilt as a whole line plus
a cutting slash, the gap is a rule (`cut gap=`), measured from the slash at
every weight, and it stays open.

Every rebuild is a pure function of the parts, and is used only when the
result still draws the original at the default (the caller checks).
"""
import math
import numpy as np
from . import geom, source as S

SLASH_MIN = 0.55          # a slash spans at least this share of the icon's diagonal
REACH = 3.0               # an end belongs to the gap within this many line widths of the slash
TURN = math.radians(50)   # bridged ends must face each other within this


def _segs_d(segs, nd=2):
    p = segs[0][0]; out = [f"M{p[0]:.{nd}f} {p[1]:.{nd}f}"]
    for s in segs:
        out.append("C" + " ".join(f"{q[0]:.{nd}f} {q[1]:.{nd}f}" for q in s[1:]))
    return "".join(out)


def find_slash(parts):
    """Index of the part that is the slash: a single straight stroke across
    most of the icon. None if there isn't one."""
    best = None
    for i, p in enumerate(parts):
        if p["kind"] != "stroke" or (p.get("role") or {}): continue
        sk = geom.contours_of(p["d"])
        if len(sk) != 1: continue
        segs, closed, dot = sk[0]
        if closed or dot is not None or not all(geom.is_line(s) for s in segs): continue
        a, b = segs[0][0], segs[-1][3]
        L = math.dist(a, b)
        dx, dy = abs(b[0] - a[0]), abs(b[1] - a[1])
        if L < SLASH_MIN * S.EM * math.sqrt(2) or min(dx, dy) < 0.5 * max(dx, dy): continue
        if best is None or L > best[1]: best = (i, L)
    return best[0] if best else None


def _side(a, b, p):
    return (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])


def _dist_line(a, b, p):
    L = math.dist(a, b) or 1.0
    return abs(_side(a, b, p)) / L


def rebuild_off(parts):
    """(new parts, report) with the lines a slash broke joined back up and
    the slash turned into a cut. (parts, None) when nothing to do."""
    k = find_slash(parts)
    if k is None: return parts, None
    slash = parts[k]; W = slash["width"]
    (segs0, _, _), = geom.contours_of(slash["d"])
    A, B = segs0[0][0], segs0[-1][3]
    # every open contour's two ends, with the direction pointing out of the line
    ends = []
    for i, p in enumerate(parts):
        if i == k or p["kind"] != "stroke" or (p.get("role") or {}) or abs(p["width"] - W) > 0.5: continue
        for ci, (segs, closed, dot) in enumerate(geom.contours_of(p["d"])):
            if closed or dot is not None or not segs: continue
            for at_end in (False, True):
                s = segs[-1] if at_end else segs[0]
                pt = s[3] if at_end else s[0]
                t = geom.tangent(s, 1.0 if at_end else 0.0)
                out = t if at_end else (-t[0], -t[1])
                if _dist_line(A, B, pt) <= REACH * W:
                    ends.append({"part": i, "ci": ci, "end": at_end, "pt": pt, "out": out, "segs": segs})
    # pair ends across the slash that face each other
    pairs, used = [], set()
    cand = []
    for x in range(len(ends)):
        for y in range(x + 1, len(ends)):
            e, f = ends[x], ends[y]
            if (e["part"], e["ci"]) == (f["part"], f["ci"]): continue
            # the bridge must cross the slash, or start under it (Tabler cuts on one side only)
            se, sf = _side(A, B, e["pt"]), _side(A, B, f["pt"]); Lab = math.dist(A, B)
            under = min(abs(se), abs(sf)) / Lab <= W / 2
            if se * sf > 0 and not under: continue
            v = (f["pt"][0] - e["pt"][0], f["pt"][1] - e["pt"][1]); L = math.hypot(*v)
            if L < 1 or L > 2 * REACH * W: continue
            u = (v[0] / L, v[1] / L)
            ang = lambda a, b: math.acos(max(-1.0, min(1.0, a[0] * b[0] + a[1] * b[1])))
            if ang(e["out"], u) > TURN or ang(f["out"], (-u[0], -u[1])) > TURN: continue
            cand.append((L, x, y))
    for L, x, y in sorted(cand):
        if x in used or y in used: continue
        used |= {x, y}; pairs.append((ends[x], ends[y]))
    if not pairs: return parts, None
    # the gap: ink clearance between the slash and the broken ends that show
    # one (an end under the slash shows none); which side it is on
    gaps, sides = [], []
    for e, f in pairs:
        for g in (e, f):
            d = _dist_line(A, B, g["pt"])
            if d <= W / 2 + 1: continue
            reach = W / 2 if parts[g["part"]].get("cap", "butt") != "butt" else 0.0
            gaps.append(d - W / 2 - reach); sides.append("left" if _side(A, B, g["pt"]) < 0 else "right")
    gap = max(0.0, float(np.median(gaps))) if gaps else 0.0
    side = sides[0] if sides and len(set(sides)) == 1 and len(sides) < 2 * len(pairs) else None
    # chain contours through the bridges
    chains = {}
    for i, p in enumerate(parts):
        if i == k or p["kind"] != "stroke": continue
        for ci, c in enumerate(geom.contours_of(p["d"])):
            chains[(i, ci)] = c
    link = {}
    for e, f in pairs:
        link[(e["part"], e["ci"], e["end"])] = f; link[(f["part"], f["ci"], f["end"])] = e

    def rev(segs): return [(s[3], s[2], s[1], s[0]) for s in reversed(segs)]

    def bridge(p, op, q, oq):
        L = math.dist(p, q) / 3
        return (p, (p[0] + op[0] * L, p[1] + op[1] * L), (q[0] + oq[0] * L, q[1] + oq[1] * L), q)

    done, merged = set(), {}
    for key, (segs, closed, dot) in chains.items():
        if key in done or closed or dot is not None or not segs: continue
        if (key[0], key[1], False) not in link and (key[0], key[1], True) not in link: continue
        # walk back from this contour's start to a free end (or all the way round a ring)
        x = (key[0], key[1], False); seen = {key}
        while x in link:
            y = link[x]; c = (y["part"], y["ci"])
            if c in seen: break
            seen.add(c); x = (c[0], c[1], not y["end"])
        # walk forward from end x: entering a contour by its start draws it as is
        cur, enter_end = (x[0], x[1]), x[2]
        out_segs, visited, ring = [], [], False
        while True:
            visited.append(cur)
            sg = chains[cur][0]
            out_segs += rev(sg) if enter_end else list(sg)
            y = link.get((cur[0], cur[1], not enter_end))
            last = out_segs[-1]; tl = geom.tangent(last, 1.0)
            if y is None: break
            nk = (y["part"], y["ci"])
            if nk in visited:
                first = out_segs[0]; t0 = geom.tangent(first, 0.0)
                out_segs.append(bridge(last[3], tl, first[0], (-t0[0], -t0[1]))); ring = True
                break
            s2 = chains[nk][0]; s2 = rev(s2) if y["end"] else s2
            t2 = geom.tangent(s2[0], 0.0)
            out_segs.append(bridge(last[3], tl, s2[0][0], (-t2[0], -t2[1])))
            cur, enter_end = nk, y["end"]
        done |= set(visited)
        merged.setdefault(min(visited)[0], []).append((out_segs, ring, set(visited)))
    if not merged: return parts, None
    gone = set().union(*[v for lst in merged.values() for _, _, v in lst])
    new = []
    for i, p in enumerate(parts):
        if i == k: continue
        if p["kind"] != "stroke":
            new.append(p); continue
        keep = []
        for ci, (segs, closed, dot) in enumerate(geom.contours_of(p["d"])):
            if (i, ci) in gone: continue
            if dot is not None: keep.append(f"M{dot[0]:.2f} {dot[1]:.2f}L{dot[0]:.2f} {dot[1]:.2f}")
            else: keep.append(_segs_d(segs) + ("Z" if closed else ""))
        for segs, ring, _ in merged.get(i, []):
            if ring:
                # start the ring far from the slash, so no piece wraps round its start
                j = max(range(len(segs)), key=lambda q: _dist_line(A, B, segs[q][0]))
                segs = segs[j:] + segs[:j]
            keep.append(_segs_d(segs) + ("Z" if ring else ""))
        if keep: new.append(dict(p, d="".join(keep)))
    role = {"cut": round(gap, 1), "round": True}
    if side: role["side"] = side
    new.append(dict(slash, role=role))
    return new, {"bridges": len(pairs), "gap_px": round(gap * 24 / S.EM, 2), "side": side or "both"}
