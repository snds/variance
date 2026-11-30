"""Before and after the rules, on the 1000-icon samples.

    python bench/sweep.py <cache dir> <work dir> <tag> [--rules] [--fit] [set ...] [--n 1000]

Same scoring as bench/worst.py (every weight; edges against the designer's
drawing where there is one, else pieces and holes against wght 400), on the
same 1000 icons per set bench/score.py picks. Writes <work dir>/sweep-<tag>.json.
"""
import json, os, sys
from multiprocessing import Pool
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from variance import project as P
from bench import worst as W, score as SC

def build(cache, work, sid, tag, n):
    root = os.path.join(work, f"sweep-{sid}-{tag}")
    st = P.Set.create(root, f"Sweep {sid}")
    tests = {}
    for name, src, _, _ in SC.sources(cache, sid, n):
        _, refs = W.files(cache, sid, name) if sid in ("material", "phosphor") else (None, {})
        slug = P.slug(name + ".svg")
        if slug not in st.names():
            if st.add_icon(name + ".svg", open(src).read())["result"] == "failed": continue
        for w, p in refs.items():
            if w in W.FIT_AT and os.path.exists(p): st.add_reference(slug, w, open(p).read())
        tests[slug] = {(W.PHOSPHOR_LIGHT if sid == "phosphor" and w == 200 else w): p for w, p in refs.items() if os.path.exists(p)}
    return st, tests

def _safe(a):
    try: return W._job(a)
    except Exception as e: return {"name": a[1], "error": f"{type(e).__name__}: {e}", "weights": {}}

if __name__ == "__main__":
    args = sys.argv[1:]; n = 1000
    if "--n" in args: i = args.index("--n"); n = int(args[i + 1]); del args[i:i + 2]
    rules = "--rules" in args; fit = "--fit" in args
    args = [a for a in args if not a.startswith("--")]
    cache, work, tag = args[:3]; sets = args[3:] or list(W.WORST)
    out = os.path.join(work, f"sweep-{tag}.json")
    res = json.load(open(out)) if os.path.exists(out) else {}
    for sid in sets:
        st, tests = build(cache, work, sid, tag, n)
        if any(st.references(x) for x in st.names()):
            from variance import fit as FT
            FT.fit_weight_curve(st, st.names())
        with Pool(4) as pool:
            res[sid] = pool.map(_safe, [(st.root, x, {int(k): v for k, v in tests[x].items()}, rules, fit, sid)
                                        for x in st.names() if x in tests], chunksize=4)
        json.dump(res, open(out, "w"))
        ok = sum(1 for r in res[sid] if r.get("weights") and all(W.passes(r, int(w)) is not False for w in r["weights"]))
        print(sid, tag, f"{ok}/{len(res[sid])} clean at every weight", flush=True)
