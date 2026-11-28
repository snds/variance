"""Edge cases from the 1000-per-set benchmark: each drawn as the source draws it.
Run: .venv/bin/python -m unittest discover -s tests"""
import os, sys, shutil, tempfile, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from variance import project as P, model as M, raster as R

STROKE = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#000" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
ICONS = {
    # a closed line smaller than its stroke (Lucide's skull nose): solid, no hole
    "nose": STROKE + '<circle cx="6" cy="6" r="3"/><path d="M12.5 17 L12 16 L11.5 17 Z"/></svg>',
    # short dashes: the round caps must keep their area
    "dashes": STROKE + '<path d="M5 12h2"/><path d="M11 12h2"/><path d="M17 12h2"/></svg>',
    # an open subpath in a filled shape fills as if closed (Tabler's percentage-25)
    "quarter": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path fill="#000" d="M21 12 A9 9 0 0 0 12 3 M12 3 L12 12 L21 12"/></svg>',
    # a sliver closing segment (Heroicons' user-plus): no spike at the join
    "sliver": STROKE.replace('stroke-width="2"', 'stroke-width="1.5"') + '<path d="M3 19.235v-.11a6.375 6.375 0 0 1 12.75 0v.109A12.318 12.318 0 0 1 9.374 21c-2.331 0-4.512-.645-6.374-1.766Z"/></svg>',
    # a straight edge sampled into collinear pieces is not a crossing (Lucide's mouse-pointer)
    "pointer": STROKE + '<path d="M4.037 4.688a.495.495 0 0 1 .651-.651l16 6.5a.5.5 0 0 1-.063.947l-6.124 1.58a2 2 0 0 0-1.438 1.435l-1.579 6.126a.5.5 0 0 1-.947.063z"/></svg>',
}

class Shapes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.st = P.Set.create(os.path.join(cls.tmp, "set"), "Shapes")
        for n, svg in ICONS.items():
            assert cls.st.add_icon(n + ".svg", svg)["result"] != "failed", n

    @classmethod
    def tearDownClass(cls): shutil.rmtree(cls.tmp)

    def test_default_matches_source(self):
        for n in self.st.names():
            ic = self.st.icon(n)
            a = R.mask([c for c, _ in ic.outline({"wght": 400, "FILL": 0}, self.st.style)])
            b = R.source_mask(ic.parts)
            self.assertGreaterEqual((a & b).sum() / (a | b).sum(), 0.99, n)

    def test_structure_matches(self):
        for n in self.st.names():
            ic = self.st.icon(n)
            self.assertEqual(len({tuple(len(c) for c, _ in ic.outline(l, self.st.style)) for l in M.masters()}), 1, n)

    def test_pointer_not_split(self):
        ic = self.st.icon("pointer")
        self.assertFalse(ic.self_crossing(ic.parts[0]["id"], 0))

if __name__ == "__main__":
    unittest.main()
