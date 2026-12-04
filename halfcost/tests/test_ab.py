"""A/B harness tests."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from halfcost.ab_test import run_ab, write_reports  # noqa: E402


class TestAB(unittest.TestCase):
    def test_ab_all_variants_pass(self):
        with tempfile.TemporaryDirectory() as td:
            reports = run_ab(Path(td), variant="all", replicas=5, turns=20, base_seed=7)
            self.assertEqual(len(reports), 3)
            for r in reports:
                self.assertGreaterEqual(r.mean_token_reduction, 0.50)
                self.assertTrue(r.significant_p05)
                if r.variant in ("shock", "runtime"):
                    self.assertGreaterEqual(r.mean_token_reduction, 0.90)
            path = write_reports(reports, Path(td) / "out")
            self.assertTrue(path.exists())


if __name__ == "__main__":
    unittest.main()
