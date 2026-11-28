"""Fit to reference: placement (frame and nudges) and edge moves, fitted to the
designer's own drawing at another weight.
Run: .venv/bin/python -m unittest discover -s tests"""
import os, sys, shutil, tempfile, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from variance import project as P, model as M, raster as R, fit as FT

def frame_svg(x0, y0, x1, y1, t):
    """A square ring: an outer square with a square hole `t` in from it."""
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path fill="#000" d="'
            f'M{x0} {y0} H{x1} V{y1} H{x0} Z M{x0 + t} {y0 + t} V{y1 - t} H{x1 - t} V{y0 + t} Z"/></svg>')

def two_way(st, name, w):
    ic = st.icon(name)
    r = R.mask(R.drawing_polys(open(st.references(name)[w]).read()))
    m = R.mask([c for c, _ in M.at(ic, {"wght": w, "FILL": 0}, st.style)])
    return min(R.edge_score(m, r) or 0, R.edge_score(r, m) or 0)

class Fit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.st = P.Set.create(os.path.join(cls.tmp, "set"), "Fit")
        assert cls.st.add_icon("box.svg", frame_svg(4, 4, 20, 20, 2))["result"] != "failed"
        # the "designer's" bold: the same ring, drawn a little bigger and off to one side,
        # with its wall thicker on the left than the generator would make it
        cls.st.add_reference("box", 700, frame_svg(3, 3.5, 20.5, 21, 3.2))
        cls.before = two_way(cls.st, "box", 700)
        cls.fitted = FT.fit_placement(cls.st, "box")

    @classmethod
    def tearDownClass(cls): shutil.rmtree(cls.tmp)

    def test_fit_reaches_the_reference(self):
        self.assertLess(self.before, 0.9)
        self.assertGreaterEqual(two_way(self.st, "box", 700), 0.99)

    def test_default_untouched(self):
        """Fit only moves the weights it has drawings for; the default master
        still matches the source."""
        ic = self.st.icon("box")
        a = R.mask([c for c, _ in ic.outline({"wght": 400, "FILL": 0}, self.st.style)])
        b = R.source_mask(ic.parts)
        self.assertGreaterEqual((a & b).sum() / (a | b).sum(), 0.99)

    def test_structure_holds(self):
        ic = self.st.icon("box")
        counts = {tuple(len(c) for c, _ in ic.outline(l, self.st.style)) for l in M.masters()}
        self.assertEqual(len(counts), 1)

    def test_settings_saved(self):
        s = self.st.settings("box")
        self.assertTrue(s.get("frame") or s.get("edges"))
        self.assertTrue(all(set(t) <= {"700"} for t in (s.get("edges") or {}).values()))

if __name__ == "__main__":
    unittest.main()
