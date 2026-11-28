"""Score 1000 icons per set and write a scoreboard.

    python bench/score.py <cache dir> <work dir> [set ...] [--n 1000] [--jobs 4] [--fit]

<cache dir> is what bench/fetch.py filled. For each set, 1000 icons are
picked evenly across the alphabet (the same ones every run), imported into
a Variance set in <work dir>/<set>/, and scored. Results go to
<work dir>/<set>.json and <work dir>/scoreboard.md.

What "match" means (stated in the scoreboard):
  source  : at wght 400 FILL 0 the master covers the same pixels as the
            icon's own drawing: IoU >= 0.99 (the share of pixels inked in
            either that are inked in both), with any cut's gap left out.
  refs    : where the set ships the designer's own drawing at another
            weight (Material at 100 and 700, Phosphor thin and bold), 99% of
            the edge pixels of each lie within 0.25 px (at 24 px) of the
            other's at that weight. Edges, not IoU: at wght 100 a stroke is
            under 1 px wide, so IoU 0.99 would ask for edges right to
            1/300 px, finer than the rasteriser.
  exports : no blocking finding.
An icon matches when it exports and meets every test it has.

--fit scores a second copy of each set (<work dir>/<set>-fit/) after Fit to
reference has placed each icon on the designer's own thin and bold drawings
(a resize and move per weight, a nudge per part, a move per edge). That is
reported apart from the generator-only score: it uses the answer it's
scored against, so it shows what the fix tooling can reach, not what the
generator does unaided.
"""
import json, os, re, sys, time
from multiprocessing import Pool
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from variance import project as P, checks as C, raster as R, model as M

MATCH = 0.99

def _svgs(d):
    return sorted(f for f in os.listdir(d) if f.endswith(".svg")) if os.path.isdir(d) else []

def _even(items, n):
    if len(items) <= n: return list(items)
    step = len(items) / n
    return [items[int(i * step)] for i in range(n)]

def sources(cache, sid, n):
    """[(name, source svg path, {wght: ref path}, fill ref path or None)]"""
    out = []
    if sid == "lucide":
        d = os.path.join(cache, "lucide", "package", "icons")
        out = [(f[:-4], os.path.join(d, f), {}, None) for f in _svgs(d)]
    elif sid == "tabler":
        d = os.path.join(cache, "tabler", "package", "icons", "outline")
        fd = os.path.join(cache, "tabler", "package", "icons", "filled")
        out = [(f[:-4], os.path.join(d, f), {}, None) for f in _svgs(d)]
    elif sid == "heroicons":
        for style in ("24/outline", "24/solid", "20/solid", "16/solid"):
            d = os.path.join(cache, "heroicons", "package", style)
            tag = style.replace("/", "-")
            out += [(f"{f[:-4]}.{tag}", os.path.join(d, f), {}, None) for f in _svgs(d)]
    elif sid == "phosphor":
        a = os.path.join(cache, "phosphor", "package", "assets")
        for f in _svgs(os.path.join(a, "regular")):
            b = f[:-4]
            refs = {w: os.path.join(a, st, f"{b}-{st}.svg") for w, st in ((100, "thin"), (700, "bold"))}
            fill = os.path.join(a, "fill", f"{b}-fill.svg")
            out.append((b, os.path.join(a, "regular", f), {w: p for w, p in refs.items() if os.path.exists(p)},
                        fill if os.path.exists(fill) else None))
    elif sid == "material":
        d = {w: os.path.join(cache, f"material-{w}", "package", "outlined") for w in (100, 400, 700)}
        for f in _svgs(d[400]):
            if f.endswith("-fill.svg"): continue
            b = f[:-4]
            refs = {w: os.path.join(d[w], f) for w in (100, 700) if os.path.exists(os.path.join(d[w], f))}
            fill = os.path.join(d[400], f"{b}-fill.svg")
            out.append((b, os.path.join(d[400], f), refs, fill if os.path.exists(fill) else None))
    return _even(out, n)

def iou(a, b):
    u = (a | b).sum()
    return float((a & b).sum() / u) if u else 1.0

def score_one(args):
    root, name, fill_ref, fit = args
    st = P.Set(root)
    try:
        if fit and st.references(name):
            from variance import fit as FT
            FT.fit_placement(st, name)
        ic = st.icon(name); style = st.style
        fs = C.findings(st, name)
        status = C.status(st, name, fs)
        row = {"name": name, "status": status,
               "codes": sorted({f["code"] for f in fs if f["severity"] != "info"}),
               "blocks": sorted({f["code"] for f in fs if f["severity"] == "block"})}
        o = ic.outline({"wght": 400, "FILL": 0}, style)
        src = R.source_mask(ic.parts, skip_hidden=True)
        font = R.mask([c for c, _ in o])
        keep = ~C.cut_gaps(ic, style, 400)
        row["src_iou"] = iou(src & keep, font & keep)
        for w, path in st.references(name).items():
            ref = R.mask(R.drawing_polys(open(path).read()))
            m = R.mask([c for c, _ in M.at(ic, {"wght": w, "FILL": 0}, style)])
            row[f"ref{w}_iou"] = iou(ref, m)
            # both ways: the reference's edges near ours, and ours near the reference's
            e1, e2 = R.edge_score(m, ref), R.edge_score(ref, m)
            row[f"ref{w}_edge"] = min(e for e in (e1, e2) if e is not None) if (e1 is not None or e2 is not None) else None
        if fill_ref:
            ref = R.mask(R.drawing_polys(open(fill_ref).read()))
            m = R.mask([c for c, _ in M.at(ic, {"wght": 400, "FILL": 1}, style)])
            row["fill_iou"] = iou(ref, m)
        return row
    except Exception as e:
        return {"name": name, "status": "error", "error": f"{type(e).__name__}: {e}", "codes": ["error"], "blocks": ["error"]}

def matches(r):
    if r["status"] in ("blocked", "error"): return False
    keys = ["src_iou"] + [k for k in r if re.match(r"ref\d+_edge$", k)]
    return all((r.get(k) or 0) >= MATCH for k in keys)

def run(cache, work, sid, n, jobs, fit=False):
    tag = sid + ("-fit" if fit else "")
    root = os.path.join(work, tag)
    picks = sources(cache, sid, n)
    st = P.Set.create(root, f"Bench {sid}") if not os.path.exists(os.path.join(root, "set.json")) else P.Set(root)
    fills = {}
    for name, path, refs, fill in picks:
        slug = P.slug(name + ".svg")
        if slug not in st.names():
            r = st.add_icon(name + ".svg", open(path).read())
            if r["result"] == "failed": continue
        for w, rp in refs.items(): st.add_reference(slug, w, open(rp).read())
        fills[slug] = fill
    names = [nm for nm in st.names() if nm in fills]
    if any(st.references(nm) for nm in names):
        # one curve for the whole set, from its own thin and bold drawings
        from variance import fit as FT
        print(sid, "weight curve", FT.fit_weight_curve(st, names))
    t = time.time()
    with Pool(jobs) as pool:
        rows = pool.map(score_one, [(root, nm, fills[nm], fit) for nm in names], chunksize=4)
    failed = len(picks) - len(names)
    json.dump({"set": sid, "fit": fit, "picked": len(picks), "import_failed": failed, "rows": rows,
               "seconds": round(time.time() - t)}, open(os.path.join(work, tag + ".json"), "w"), indent=0)
    return rows, failed, len(picks)

def summary(rows, failed, picked):
    ok = sum(matches(r) for r in rows)
    s = {"picked": picked, "import_failed": failed, "match": ok, "match_pct": ok / picked if picked else 0,
         "exports": sum(r["status"] not in ("blocked", "error") for r in rows),
         "good": sum(r["status"] in ("good", "reviewed") for r in rows),
         "src_99": sum(r.get("src_iou", 0) >= MATCH for r in rows)}
    for k in ("ref100_iou", "ref700_iou", "fill_iou", "ref100_edge", "ref700_edge"):
        v = [r[k] for r in rows if r.get(k) is not None]
        if v:
            s[k + "_median"] = float(np.median(v)); s[k + "_99"] = sum(x >= MATCH for x in v); s[k + "_n"] = len(v)
    codes = {}
    for r in rows:
        for c in r.get("codes", []): codes[c] = codes.get(c, 0) + 1
    s["codes"] = dict(sorted(codes.items(), key=lambda kv: -kv[1]))
    return s

def scoreboard(work):
    """Every <set>.json in <work dir>, as one table."""
    lines = ["# Scoreboard", "", "Match: exports, IoU >= 0.99 with the source at wght 400 FILL 0, and where the set ships",
             "the designer's thin and bold drawings, 99% of edges within 0.25 px of them both ways (see bench/score.py).", "",
             "| Set | Scored with | Icons | Match | Match % | Exports | Source 99% | wght 100 edges 99% | wght 700 edges 99% |",
             "|---|---|---|---|---|---|---|---|---|"]
    for f in sorted(os.listdir(work)):
        if not f.endswith(".json"): continue
        d = json.load(open(os.path.join(work, f)))
        s = summary(d["rows"], d["import_failed"], d["picked"])
        ref = lambda w: f"{s[f'ref{w}_edge_99']} of {s[f'ref{w}_edge_n']}" if f"ref{w}_edge_n" in s else "n/a"
        lines.append(f"| {d['set']} | {'generator + fit' if d.get('fit') else 'generator only'} | {d['picked']} | {s['match']} | "
                     f"{100 * s['match_pct']:.1f}% | {s['exports']} | {s['src_99']} | {ref(100)} | {ref(700)} |")
    open(os.path.join(work, "scoreboard.md"), "w").write("\n".join(lines) + "\n")

if __name__ == "__main__":
    fit = "--fit" in sys.argv
    argv = [a for a in sys.argv if a != "--fit"]
    args = [a for a in argv[1:] if not a.startswith("--")]
    opts = dict(zip(argv[1::1], argv[2::1]))
    n = int(opts.get("--n", 1000)); jobs = int(opts.get("--jobs", 4))
    cache, work = args[0], args[1]
    sets = [a for a in args[2:] if a not in (str(n), str(jobs))] or ["lucide", "tabler", "heroicons", "phosphor", "material"]
    os.makedirs(work, exist_ok=True)
    for sid in sets:
        rows, failed, picked = run(cache, work, sid, n, jobs, fit)
        print(sid + (" (fit)" if fit else ""), json.dumps(summary(rows, failed, picked)))
    scoreboard(work)
