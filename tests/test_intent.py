"""Rebuilding from intent (intent.py) and round cut ends (construct.py).
Run: .venv/bin/python -m unittest discover -s tests"""
import os, sys, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from variance import source as S, intent as I, model as M, raster as R, fit as F

HEAD = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#000" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
# Tabler's way: a line broken where the slash crosses, with a gap on one side only
OFF = HEAD + '<path d="M12 3v5m0 4v8"/><path d="M3 3l18 18"/></svg>'

def mask(parts, w):
    return R.mask([c for c, _ in M.Icon("t", parts, {}).outline({"wght": w, "FILL": 0}, "anchored")])

class Intent(unittest.TestCase):
    def setUp(self):
        self.parts, _ = S.read_svg(OFF)
        self.new, self.rep = I.rebuild_off(self.parts)

    def test_found(self):
        self.assertEqual(self.rep["bridges"], 1)
        self.assertEqual(self.rep["side"], "left")
        self.assertAlmostEqual(self.rep["gap_px"], 0.83, places=2)
        slash = self.new[-1]
        self.assertTrue(slash["role"]["round"]); self.assertIn("cut", slash["role"])
        self.assertEqual(len([p for p in self.new if p["kind"] == "stroke"]), 2)   # one whole line + the slash

    def test_draws_the_original(self):
        a, b = mask(self.new, 400), R.source_mask(self.parts)
        self.assertGreaterEqual((a & b).sum() / (a | b).sum(), 0.99)

    def test_gap_holds_at_bold(self):
        # drawn as is, the heavier slash closes the gap; as a cut, it stays open
        self.assertNotEqual(F.topology(mask(self.parts, 700)), F.topology(mask(self.parts, 400)))
        self.assertEqual(F.topology(mask(self.new, 700)), F.topology(mask(self.new, 400)))

    def test_pure_and_idempotent(self):
        again, rep = I.rebuild_off(self.parts)
        self.assertEqual(again, self.new)
        self.assertIsNone(I.rebuild_off(self.new)[1])        # nothing left to rebuild

    def test_round_word_round_trips(self):
        back = S.read_source(S.write_svg(self.new))
        self.assertTrue(back[-1]["role"].get("round"))

    def test_no_slash_no_change(self):
        parts, _ = S.read_svg(HEAD + '<path d="M5 9h14"/></svg>')
        self.assertIsNone(I.rebuild_off(parts)[1])

if __name__ == "__main__":
    unittest.main()
