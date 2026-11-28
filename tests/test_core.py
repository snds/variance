"""Core checks for the app's engine. Run: .venv/bin/python -m unittest discover -s tests"""
import os, sys, json, shutil, tempfile, unittest, glob
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from variance import project as P, model as M, fontbuild as F, fit as FT, raster as R, checks as C, server as SV
from fontTools.ttLib import TTFont

EX = os.path.join(ROOT, "examples", "lucide")

class Core(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.st = P.Set.create(os.path.join(cls.tmp, "set"), "Test Icons")
        for f in sorted(glob.glob(os.path.join(EX, "*.svg"))):
            r = cls.st.add_icon(os.path.basename(f), open(f).read())
            assert r["result"] != "failed", r

    @classmethod
    def tearDownClass(cls): shutil.rmtree(cls.tmp)

    def test_masters_share_structure(self):
        """Research 01's rule: same contours and point counts at every master, both styles."""
        for style in M.STYLES:
            for n in self.st.names():
                ic = self.st.icon(n)
                counts = {tuple(len(c) for c, _ in ic.outline(l, style)) for l in M.masters()}
                self.assertEqual(len(counts), 1, f"{n} ({style})")

    def test_pins_keep_structure(self):
        st = self.st; n = "lock"
        SV.edit(st, n, {"action": "pin", "part": "path2", "ci": 0, "si": 0, "side": "left", "scope": "along", "wght": 700})
        ic = st.icon(n)
        counts = {tuple(len(c) for c, _ in ic.outline(l, st.style)) for l in M.masters()}
        self.assertEqual(len(counts), 1)
        l, r, why = ic.sides(ic.parts[1], 0, 0, 700, st.style)
        self.assertEqual(why["tier"], "Manual")
        self.assertAlmostEqual(l, ic.parts[1]["width"] / 2)
        SV.edit(st, n, {"action": "clear", "part": "path2"})
        self.assertEqual(st.icon(n).sides(ic.parts[1], 0, 0, 700, st.style)[2]["tier"], "Context")

    def test_build_is_reproducible(self):
        a = F.build(self.st); b = F.build(self.st)
        self.assertTrue(a["ok"]); self.assertEqual(a["sha256"], b["sha256"]); self.assertTrue(b["same_as_last"])
        f = TTFont(os.path.join(self.st.builds_dir(), a["file"]))
        self.assertEqual(sorted(x.axisTag for x in f["fvar"].axes), ["FILL", "wght"])
        self.assertIn("lock", f.getGlyphOrder())

    def test_fit_to_a_drawing(self):
        st = self.st; ref = open(os.path.join(ROOT, "examples", "lock@wght=700.svg")).read()
        st.add_reference("lock", 700, ref)
        polys = R.drawing_polys(ref); ic = st.icon("lock")
        before = FT.score(ic, st.style, 700, polys)
        r = SV.edit(st, "lock", {"action": "fit", "wght": 700, "apply": True})
        self.assertGreater(r["after"], before + 0.3)
        self.assertGreater(r["after"], 0.95)
        SV.edit(st, "lock", {"action": "clear", "part": "path2"}); SV.edit(st, "lock", {"action": "clear", "part": "rect1"})

    def test_reimport_keeps_settings_and_flags_stale(self):
        st = self.st
        SV.edit(st, "check", {"action": "pin", "part": "path1", "ci": 0, "si": 1, "side": "right", "scope": "along", "wght": 700})
        st.add_icon("check.svg", open(os.path.join(EX, "check.svg")).read())     # same file: merge keeps the pin
        self.assertIn("path1", st.settings("check").get("sides", {}))
        # a source with a different structure: the fix no longer has its segment
        st.add_icon("check.svg", '<svg viewBox="0 0 24 24"><path d="M4 12h16" stroke="#000" stroke-width="2" fill="none"/></svg>')
        fs = C.findings(st, "check")
        self.assertEqual(C.status(st, "check", fs), "stale")
        st.add_icon("check.svg", open(os.path.join(EX, "check.svg")).read())

    def test_open_format_on_disk(self):
        root = self.st.root
        self.assertTrue(os.path.exists(os.path.join(root, "set.json")))
        src = open(os.path.join(root, "icons", "lock", "source.svg")).read()
        self.assertIn('stroke-linecap="round"', src)           # live strokes, not outlines
        before = open(os.path.join(root, "set.json"), "rb").read()
        self.st.save_meta()
        self.assertEqual(before, open(os.path.join(root, "set.json"), "rb").read())

if __name__ == "__main__":
    unittest.main()


def test_reimport_preview_and_exclude(tmp_path):
    """Re-import preview names what happens to each part; excluded and unreviewed icons can stay out of a build."""
    import os
    from variance import project as P, fontbuild as F
    ex = os.path.join(os.path.dirname(__file__), "..", "examples", "lucide")
    st = P.Set.create(str(tmp_path / "s"), "T")
    for n in ("house.svg", "lock.svg"):
        st.add_icon(n, open(os.path.join(ex, n)).read())
    s = st.settings("house"); s["sides"] = {"path1": {"0.0": {"hold": {"*": "left"}}}}; st.save_settings("house", s)
    text = open(os.path.join(ex, "house.svg")).read()
    rows = {r["part"]: r for r in st.preview_import("house.svg", text)["parts"]}
    assert rows["path1"]["outcome"] == "same" and rows["path1"]["settings"] == 1
    rows = {r["part"]: r for r in st.preview_import("house.svg", text.replace('stroke-width="2"', 'stroke-width="2.5"'))["parts"]}
    assert rows["path1"]["outcome"] == "restyled"
    assert st.preview_import("new_one.svg", text)["result"] == "new"
    s = st.settings("lock"); s["exclude"] = True; st.save_settings("lock", s)
    b = F.build(st)
    assert b["ok"] and b["icons"] == 1 and b["excluded"][0]["name"] == "lock"

def test_findings_located_and_fixes_tried(tmp_path):
    """Every warning has a spot on the glyph; suggested fixes are tried before they're offered;
    preview changes nothing on disk; deciding a side clears 'rule unsure'."""
    import os
    from variance import project as P, checks as C, suggest as SG, server as SV
    ex = os.path.join(os.path.dirname(__file__), "..", "examples", "lucide")
    st = P.Set.create(str(tmp_path / "s"), "T")
    for n in ("sun.svg", "calendar.svg"):
        st.add_icon(n, open(os.path.join(ex, n)).read())
    fs = C.findings(st, "sun")
    gap = next(f for f in fs if f["code"] == "gap")
    assert gap["where"] and gap["value"] < gap["limit"] and gap["other"]
    r = SG.suggest(st, "sun", gap)
    assert r["fixes"] and r["fixes"][0]["clears"] and r["fixes"][0]["after"] >= gap["limit"]
    before = st.settings("sun")
    pv = SV.preview(st, "sun", {"edits": r["fixes"][0]["edits"], "wght": 700})
    assert pv["after"] < pv["before"] and st.settings("sun") == before
    SV.edit(st, "sun", {"action": "batch", "edits": r["fixes"][0]["edits"]})
    assert len(C.findings(st, "sun")) == pv["after"]
    un = next(f for f in C.findings(st, "calendar") if f["code"] == "unsure")
    SV.edit(st, "calendar", {"action": "batch", "edits": SG.suggest(st, "calendar", un)["fixes"][0]["edits"]})
    assert not any(f["code"] == "unsure" and f["part"] == un["part"] for f in C.findings(st, "calendar"))

def test_sample_sets(tmp_path):
    """Every sample imports without failures, keeps its license, and reopening doesn't re-import."""
    from variance import samples as SM
    rows = SM.listing(str(tmp_path))
    assert [r["id"] for r in rows] == ["lucide", "tabler", "heroicons", "phosphor", "material-symbols"]
    for r in rows:
        assert all(r["preview"]) and r["license"]
        st, created = SM.open_sample(str(tmp_path), r["id"])
        assert created and len(st.names()) == r["icons"] and os.path.exists(os.path.join(st.root, "LICENSE"))
    st, created = SM.open_sample(str(tmp_path), "material-symbols")
    assert not created and sorted(st.references("house")) == [100, 700]
