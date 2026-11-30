"""Rules (rules.py), alternates (alternates.py) and the Fit guard.
Run: .venv/bin/python -m unittest discover -s tests"""
import os, sys, shutil, tempfile, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from variance import project as P, model as M, raster as R, rules as RU, alternates as A, fit as F, fontbuild as FB

STROKE = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#000" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
ICONS = {
    # two lines 1 px apart (edge to edge): our bold closes that gap without the rule
    "pair": STROKE + '<path d="M5 9h14"/><path d="M5 12h14"/></svg>',
    # a line whose end stops just short of another (an "-off" icon's slash)
    "near": STROKE + '<path d="M4 20 20 4"/><path d="M4 9h7.4"/></svg>',
}
FILLED = {
    # a row of four bars, filled art (Phosphor's tornado, simplified)
    "bars": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path fill="#000" d="M4 4h16v2H4zM4 9h16v2H4zM4 14h16v2H4zM4 19h16v2H4z"/></svg>',
}

def topo(ic, w, style):
    return F.topology(R.mask([c for c, _ in M.at(ic, {"wght": w, "FILL": 0}, style)]))

class Rules(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.st = P.Set.create(os.path.join(cls.tmp, "set"), "Rules")
        for n, svg in dict(ICONS, **FILLED).items():
            assert cls.st.add_icon(n + ".svg", svg)["result"] != "failed", n

    @classmethod
    def tearDownClass(cls): shutil.rmtree(cls.tmp)

    def test_gaps_close_without_rules(self):
        # the problem the rule solves: our own bold closes these gaps
        for n in ICONS:
            self.assertNotEqual(topo(self.st.icon(n), 700, self.st.style), topo(self.st.icon(n), 400, self.st.style), n)

    def test_keep_gaps(self):
        for n in ICONS:
            RU.apply(self.st, n)
            ic = self.st.icon(n)
            self.assertEqual(topo(ic, 700, self.st.style), topo(ic, 400, self.st.style), n)
            self.assertEqual(topo(ic, 100, self.st.style), topo(ic, 400, self.st.style), n)

    def test_rules_leave_default_alone(self):
        RU.apply(self.st, "pair")
        ic = self.st.icon("pair")
        a = R.mask([c for c, _ in ic.outline({"wght": 400, "FILL": 0}, self.st.style)])
        self.assertGreaterEqual((a & R.source_mask(ic.parts)).sum() / (a | R.source_mask(ic.parts)).sum(), 0.99)

    def test_rules_are_tagged_and_rerun_cleanly(self):
        RU.apply(self.st, "pair"); s1 = self.st.settings("pair")
        RU.apply(self.st, "pair"); s2 = self.st.settings("pair")
        self.assertEqual(s1, s2)
        for segs in s1.get("sides", {}).values():
            for e in segs.values(): self.assertEqual(e["by"], "rule:keep-gaps")

    def test_row_found_and_dropped(self):
        ic = self.st.icon("bars")
        rows = A.rows(ic)
        self.assertEqual(len(rows[0]), 4)
        cands = [c for c in A.candidates(ic) if c["ops"][0]["op"] == "drop"]
        parts = A.build_parts(ic.parts, cands[0]["ops"])
        self.assertEqual(A.build_parts(ic.parts, cands[0]["ops"]), parts)          # pure
        alt = M.Icon("bars.alt", parts, {}); alt.curve = ic.curve
        self.assertEqual(topo(alt, 400, self.st.style)[0], 3)

    def test_alternate_in_font(self):
        ic = self.st.icon("bars")
        cand = next(c for c in A.candidates(ic) if c["ops"][0]["op"] == "drop")
        s = self.st.settings("bars"); s["alternate"] = {"steps": [cand], "from": 550, "settings": {}}
        self.st.save_settings("bars", s)
        ic = self.st.icon("bars")
        self.assertEqual(topo(ic, 500, self.st.style)[0], 4)
        self.assertEqual(topo(ic, 600, self.st.style)[0], 3)                        # swapped in
        r1 = FB.build(self.st); shutil.rmtree(self.st.builds_dir()); r2 = FB.build(self.st)
        self.assertTrue(r1["ok"]); self.assertEqual(r1["sha256"], r2["sha256"])     # reproducible
        from fontTools.ttLib import TTFont
        f = TTFont(os.path.join(self.st.builds_dir(), "0001", [x for x in os.listdir(os.path.join(self.st.builds_dir(), "0001")) if x.endswith(".ttf")][0]))
        self.assertIn("bars.alt", f.getGlyphOrder())
        self.assertIn("rvrn", [fr.FeatureTag for fr in f["GSUB"].table.FeatureList.FeatureRecord])

class RulesAgainstDrawing(unittest.TestCase):
    def test_never_worse_than_fit_alone(self):
        # the designer's bold merges the pair; with a drawing, the rules may stay only if they don't lose to Fit alone
        tmp = tempfile.mkdtemp()
        try:
            st = P.Set.create(os.path.join(tmp, "set"), "Drawn")
            st.add_icon("pair.svg", ICONS["pair"])
            st.add_reference("pair", 700, STROKE.replace('stroke-width="2"', 'stroke-width="3.2"') + '<path d="M5 9h14"/><path d="M5 12h14"/></svg>')
            F.fit_placement(st, "pair"); plain = RU.quality(st, "pair")
            st.save_settings("pair", {})
            kept = RU.apply_with_fit(st, "pair")
            self.assertGreaterEqual(RU.quality(st, "pair"), plain)
            tags = [e.get("by") for segs in st.settings("pair").get("sides", {}).values() for e in segs.values()]
            self.assertEqual(kept, any(str(t).startswith("rule:") for t in tags))
        finally: shutil.rmtree(tmp)

if __name__ == "__main__":
    unittest.main()
