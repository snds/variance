"""Cuts, knockouts, the FILL knockout rule, and outlined (filled) art.
Run: .venv/bin/python -m unittest discover -s tests"""
import os, sys, shutil, tempfile, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from variance import project as P, model as M, raster as R, checks as C

HEAD = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#000" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
ICONS = {
    # a ring cut by a slash with a 1 px gap
    "bell-off": HEAD + '<circle id="ring" cx="12" cy="12" r="8"/><path id="slash cut gap=1" d="M4 4 L20 20"/></svg>',
    # two closed strokes cut by one slash; the pupil's pieces move round the contour as weight grows
    "eye-off": HEAD + '<path id="lid" d="M2 12 C5 6 19 6 22 12 C19 18 5 18 2 12 Z"/><circle id="pupil" cx="12" cy="12" r="3"/>'
               '<path id="slash cut gap=1" d="M3 3 L21 21"/></svg>',
    # a knockout stroke inside a filled shape
    "check-box": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><rect id="box" x="3" y="3" width="18" height="18" rx="2" fill="#000"/>'
                 '<path id="tick knockout" d="M8 12 L11 15 L16 9" fill="none" stroke="#000" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    # details wholly inside a closed stroke: the FILL rule
    "info-dot": HEAD + '<circle id="ring" cx="12" cy="12" r="10"/><path id="stem" d="M12 16 L12 12"/><path id="dot" d="M12 8 L12 8"/></svg>',
    # outlined art: an outer square with a square hole (opposite winding), as Material and Phosphor ship
    "frame": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="M4 4 H20 V20 H4 Z M8 8 V16 H16 V8 Z" fill="#000"/></svg>',
}

def ink_at(ic, loc, style, x, y):
    """Is the font's nonzero fill inked at (x, y) in 24-px units?"""
    m = R.mask([c for c, _ in ic.outline(loc, style)])
    return bool(m[int(y * 40 / 2), int(x * 40 / 2)])

class Knockouts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.st = P.Set.create(os.path.join(cls.tmp, "set"), "Knockouts")
        for n, svg in ICONS.items():
            r = cls.st.add_icon(n + ".svg", svg)
            assert r["result"] != "failed", r

    @classmethod
    def tearDownClass(cls): shutil.rmtree(cls.tmp)

    def test_all_pass_checks(self):
        for n in self.st.names():
            fs = C.findings(self.st, n)
            self.assertNotEqual(C.status(self.st, n, fs), "blocked", (n, [f["text"] for f in fs if f["severity"] == "block"]))

    def test_structure_matches(self):
        for n in self.st.names():
            ic = self.st.icon(n)
            counts = {tuple(len(c) for c, _ in ic.outline(l, self.st.style)) for l in M.masters()}
            self.assertEqual(len(counts), 1, n)

    def test_cut_leaves_a_gap(self):
        ic = self.st.icon("bell_off")
        # along the ring, just past the slash's edge, sits the 1 px gap at every weight
        for w in (100, 400, 700):
            d = (ic.width(ic.parts[1], w) / 40 / 2 + 0.5) * 0.7071
            x = y = 12 - 8 * 0.7071
            self.assertFalse(ink_at(ic, {"wght": w, "FILL": 0}, self.st.style, x + d, y - d), w)
            self.assertTrue(ink_at(ic, {"wght": w, "FILL": 0}, self.st.style, 4.75, 12), w)       # the ring itself (anchored: its inner edge holds)

    def test_knockout_in_a_solid(self):
        ic = self.st.icon("check_box")
        self.assertFalse(ink_at(ic, {"wght": 400, "FILL": 0}, self.st.style, 11, 15))     # the tick's corner is cut out
        self.assertTrue(ink_at(ic, {"wght": 400, "FILL": 0}, self.st.style, 6, 6))        # the box is filled

    def test_fill_rule_keeps_the_detail(self):
        ic = self.st.icon("info_dot")
        self.assertTrue(ink_at(ic, {"wght": 400, "FILL": 0}, self.st.style, 12, 14))      # stem is ink in the outline
        self.assertFalse(ink_at(ic, {"wght": 400, "FILL": 1}, self.st.style, 12, 14))     # and a hole in the filled disc
        self.assertTrue(ink_at(ic, {"wght": 400, "FILL": 1}, self.st.style, 7, 12))       # the counter is filled

    def test_outlined_art_keeps_its_hole(self):
        ic = self.st.icon("frame")
        for w in (100, 400, 700):
            self.assertFalse(ink_at(ic, {"wght": w, "FILL": 0}, self.st.style, 12, 12), w)   # the hole stays open
        # and it thickens with weight: the wall's inner edge moves into the hole
        self.assertFalse(ink_at(ic, {"wght": 100, "FILL": 0}, self.st.style, 8.6, 12))
        self.assertTrue(ink_at(ic, {"wght": 700, "FILL": 0}, self.st.style, 8.6, 12))
        self.assertTrue(ink_at(ic, {"wght": 400, "FILL": 1}, self.st.style, 12, 12))      # FILL 1 closes it

    def test_filled_in_counter_is_caught(self):
        """If holes are ever lost again, the drift check blocks the icon."""
        ic = self.st.icon("frame")
        real = M.Icon.solid_holes
        try:
            M.Icon.solid_holes = lambda self, pid: set()
            ic2 = M.Icon(ic.name, ic.parts, ic.settings)
            fs = C.findings(self.st, "frame", ic2)
            self.assertIn("drift", [f["code"] for f in fs if f["severity"] == "block"])
        finally:
            M.Icon.solid_holes = real

if __name__ == "__main__":
    unittest.main()
