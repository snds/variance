"""Where an icon's structure breaks: pieces and holes per weight.

    python bench/structure.py <cache dir> <work dir> [set ...] [--n 1000]

"Clean" at a weight means the same number of pieces (separate inked shapes)
and holes (enclosed empty areas) as at wght 400. This is the test for sets
that ship one weight (Lucide, Tabler, Heroicons): no designer bold to match,
so the bar is that our own bold doesn't close a gap or fill a hole.
Writes <work dir>/<set>-structure.json.
"""
import json, os, sys
from multiprocessing import Pool
import numpy as np
from scipy import ndimage as ndi

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from variance import project as P, raster as R, model as M

WEIGHTS = (100, 150, 200, 250, 300, 350, 400, 450, 500, 550, 600, 650, 700)
EIGHT = np.ones((3, 3), bool)

from variance.fit import topology       # what a reader would see: specks under 0.25 px² don't count

def at(ic, w, style, fill=0):
    return R.mask([c for c, _ in M.at(ic, {"wght": w, "FILL": fill}, style)])

def profile(ic, style, weights=WEIGHTS):
    return {w: topology(at(ic, w, style)) for w in weights}

def clean_to(prof, base=400):
    """Heaviest weight with every weight from 400 up to it matching 400's topology."""
    top = base
    for w in sorted(k for k in prof if k > base):
        if prof[w] != prof[base]: break
        top = w
    return top

def thin_clean(prof, base=400):
    low = base
    for w in sorted((k for k in prof if k < base), reverse=True):
        if prof[w] != prof[base]: break
        low = w
    return low

def _one(args):
    root, name = args
    st = P.Set(root)
    try:
        ic = st.icon(name); pr = profile(ic, st.style)
        return {"name": name, "profile": {str(k): v for k, v in pr.items()}, "clean_to": clean_to(pr), "thin_to": thin_clean(pr)}
    except Exception as e:
        return {"name": name, "error": f"{type(e).__name__}: {e}"}

if __name__ == "__main__":
    from bench import score as SC
    argv = sys.argv[1:]; n = 1000
    if "--n" in argv: i = argv.index("--n"); n = int(argv[i + 1]); del argv[i:i + 2]
    cache, work = argv[0], argv[1]; sets = argv[2:] or ["lucide", "tabler", "heroicons"]
    for sid in sets:
        root = os.path.join(work, sid)
        if not os.path.exists(os.path.join(root, "set.json")):
            stt = P.Set.create(root, f"Bench {sid}")
            for name, path, refs, fill in SC.sources(cache, sid, n):
                stt.add_icon(name + ".svg", open(path).read())
        names = P.Set(root).names()
        with Pool(4) as pool: rows = pool.map(_one, [(root, nm) for nm in names], chunksize=8)
        json.dump(rows, open(os.path.join(work, f"{sid}-structure.json"), "w"))
        ok = [r for r in rows if "clean_to" in r]
        print(sid, len(ok), {w: sum(r["clean_to"] >= w for r in ok) for w in (500, 550, 600, 650, 700)})
