"""Sample sets the app offers on first run: openly licensed sets in examples/,
each with its LICENSE kept beside the icons (see examples/README.md)."""
import json, os, re
from . import geom, project as P, raster as R

EXAMPLES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "examples")

def _meta():
    p = os.path.join(EXAMPLES, "samples.json")
    return json.load(open(p)) if os.path.exists(p) else {"order": [], "sets": {}}

def _svgs(sid):
    d = os.path.join(EXAMPLES, sid)
    return sorted(f for f in os.listdir(d) if f.endswith(".svg")) if os.path.isdir(d) else []

def _preview(sid, name):
    # The set's own drawing, not Variance's master, so the card shows the set as its authors drew it.
    try:
        return geom.path_d(R.drawing_polys(open(os.path.join(EXAMPLES, sid, name + ".svg")).read()))
    except Exception:
        return ""

def folder(home, sid):
    return os.path.join(home, "sample-" + sid)

def listing(home=None):
    m = _meta(); out = []
    for sid in m["order"]:
        s = m["sets"].get(sid)
        files = _svgs(sid)
        if not s or not files: continue
        refs = os.path.isdir(os.path.join(EXAMPLES, sid, "refs"))
        out.append(dict(s, id=sid, icons=len(files), refs=refs,
                        opened=bool(home) and os.path.exists(os.path.join(folder(home, sid), "set.json")),
                        preview=[_preview(sid, n) for n in s.get("preview", [])]))
    return out

def open_sample(home, sid):
    """Create the sample's set in `home` and import it, or reopen it if it's
    already there (so fixes made in it are kept)."""
    m = _meta()
    if sid not in m["sets"] or not _svgs(sid): raise KeyError(sid)
    root = folder(home, sid)
    if os.path.exists(os.path.join(root, "set.json")): return P.Set(root), False
    st = P.Set.create(root, "Sample · " + m["sets"][sid]["name"])
    src = os.path.join(EXAMPLES, sid)
    for f in _svgs(sid): st.add_icon(f, open(os.path.join(src, f)).read())
    lic = os.path.join(src, "LICENSE")
    if os.path.exists(lic): P.write_if_changed(os.path.join(root, "LICENSE"), open(lic, "rb").read())
    rd = os.path.join(src, "refs")
    if os.path.isdir(rd):
        for f in sorted(os.listdir(rd)):
            mm = re.match(r"(.+)@wght=(\d+)\.svg$", f)
            if mm and P.slug(mm.group(1)) in st.names(): st.add_reference(P.slug(mm.group(1)), int(mm.group(2)), open(os.path.join(rd, f)).read())
    return st, True
