"""Unit + integration tests for HalfCost foreverbox harness."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from halfcost import (  # noqa: E402
    ForeverBoxState,
    GrokRates,
    HalfCostEngine,
    NaiveEngine,
    PrefixPacker,
    ToolResultCache,
    estimate_cost_usd,
    tokens_from_text,
)
from halfcost.handoff import should_handoff, write_handoff  # noqa: E402
from halfcost.monitor import TokenMonitor, TurnLogger, TurnLogEntry, now_iso  # noqa: E402
from halfcost.pricing import quadratic_session_tokens  # noqa: E402


class TestPricing(unittest.TestCase):
    def test_tokens_from_text(self):
        self.assertEqual(tokens_from_text(""), 0)
        self.assertEqual(tokens_from_text("abcd"), 1)
        self.assertEqual(tokens_from_text("a" * 400), 100)

    def test_cache_cheaper_than_fresh(self):
        rates = GrokRates()
        fresh = estimate_cost_usd(fresh_input=100_000, cached_input=0, output=0, rates=rates)
        cached = estimate_cost_usd(fresh_input=0, cached_input=100_000, output=0, rates=rates)
        self.assertAlmostEqual(cached / fresh, rates.cache_ratio, places=5)

    def test_soft_cap_doubles(self):
        rates = GrokRates(soft_cap=200_000)
        under = estimate_cost_usd(
            fresh_input=10_000, cached_input=0, output=0, rates=rates, total_context=100_000
        )
        over = estimate_cost_usd(
            fresh_input=10_000, cached_input=0, output=0, rates=rates, total_context=200_000
        )
        self.assertAlmostEqual(over, under * 2.0, places=8)

    def test_quadratic_session(self):
        # 3 turns: 10 + 20 + 30 = 60
        self.assertEqual(quadratic_session_tokens(3, 10, 10), 60)


class TestPrefix(unittest.TestCase):
    def test_stable_prefix_unchanged(self):
        p = PrefixPacker(system="SYS", rules="R", soul="S", tools_schema="T")
        a, _ = p.pack(session_pointer="READ x", user_turn="hi")
        b, _ = p.pack(session_pointer="READ y", user_turn="bye")
        self.assertEqual(a, b)
        self.assertEqual(a, p.frozen_prefix)

    def test_cache_key_stable(self):
        p = PrefixPacker(system="SYS", cache_key="k")
        self.assertEqual(p.prompt_cache_key("s1"), p.prompt_cache_key("s1"))
        self.assertNotEqual(p.prompt_cache_key("s1"), p.prompt_cache_key("s2"))


class TestDiskCache(unittest.TestCase):
    def test_hit_miss(self):
        with tempfile.TemporaryDirectory() as td:
            c = ToolResultCache(Path(td))
            self.assertIsNone(c.get("inspect", {"step": 1}))
            digest = c.put("inspect", {"step": 1}, "BLOB" * 100)
            hit = c.get("inspect", {"step": 1})
            self.assertIsNotNone(hit)
            self.assertEqual(hit["digest"], digest)
            ptr = c.pointer(digest, "BLOB")
            self.assertIn("CACHE_HIT", ptr)
            self.assertNotIn("BLOB" * 10, ptr)
            self.assertGreater(c.hit_rate, 0)


class TestForeverBox(unittest.TestCase):
    def test_status_pointer_short(self):
        with tempfile.TemporaryDirectory() as td:
            box = ForeverBoxState(Path(td), job="j1")
            box.write_status("step-3", note="ok")
            ptr = box.status_pointer()
            self.assertIn("READ", ptr)
            self.assertIn("step-3", ptr)
            self.assertLess(len(ptr), 200)

    def test_artifact_one_liner(self):
        with tempfile.TemporaryDirectory() as td:
            box = ForeverBoxState(Path(td), job="j1")
            path = box.save_artifact("big.log", "x" * 50_000)
            line = box.one_line_report(path, "inspect done")
            self.assertIn("WROTE", line)
            self.assertLess(len(line), 300)


class TestHandoff(unittest.TestCase):
    def test_threshold(self):
        self.assertFalse(should_handoff(100, 40_000))
        self.assertTrue(should_handoff(40_000, 40_000))

    def test_write_latest(self):
        with tempfile.TemporaryDirectory() as td:
            p = write_handoff(Path(td), summary="done", next_actions=["resume"])
            self.assertTrue(p.exists())
            latest = Path(td) / "HANDOFF-LATEST.md"
            self.assertTrue(latest.exists())
            self.assertIn("done", latest.read_text(encoding="utf-8"))


class TestEngines(unittest.TestCase):
    def _packer(self) -> PrefixPacker:
        return PrefixPacker(
            system="SYS " + ("x" * 200),
            tools_schema='{"tools":[]}',
            rules="rule",
            soul="soul",
        )

    def test_halfcost_beats_naive_by_half(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            packer = self._packer()
            naive = NaiveEngine(packer).run(30)
            box = ForeverBoxState(td / "box", job="t")
            cache = ToolResultCache(td / "cache")
            hc = HalfCostEngine(packer, box, cache, handoff_threshold=40_000).run(30)
            reduction = 1.0 - (hc.total_tokens / naive.total_tokens)
            self.assertGreaterEqual(reduction, 0.50, f"reduction={reduction:.3f}")
            self.assertGreater(hc.tool_cache_hits, 0)

    def test_handoff_fires(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            packer = self._packer()
            box = ForeverBoxState(td / "box", job="t")
            cache = ToolResultCache(td / "cache")
            hc = HalfCostEngine(packer, box, cache, handoff_threshold=500).run(40)
            self.assertGreaterEqual(hc.handoffs, 1)
            self.assertTrue((box.root / "HANDOFF-LATEST.md").exists())

    def test_turn_logger(self):
        with tempfile.TemporaryDirectory() as td:
            log = TurnLogger(Path(td) / "t.jsonl")
            packer = self._packer()
            NaiveEngine(packer, logger=log).run(3)
            summary = log.summary()
            self.assertEqual(summary["turns"], 3)
            self.assertGreater(summary["total_tokens"], 0)


class TestMonitor(unittest.TestCase):
    def test_load_synthetic_usage(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            usage = {
                "sessionId": "test-sess",
                "updatedAt": now_iso(),
                "session": {
                    "inputTokens": 1_000_000,
                    "cachedReadTokens": 900_000,
                    "outputTokens": 10_000,
                    "reasoningTokens": 100,
                    "totalTokens": 1_010_000,
                    "modelCalls": 10,
                    "costUsdTicks": 1_000_000_000,
                    "turnCount": 2,
                    "primaryModelId": "grok-test",
                },
                "turns": [
                    {
                        "turnNumber": 1,
                        "inputTokens": 400_000,
                        "cachedReadTokens": 350_000,
                        "outputTokens": 4_000,
                        "reasoningTokens": 50,
                        "totalTokens": 404_000,
                        "modelCalls": 5,
                        "costUsdTicks": 400_000_000,
                        "endedAt": now_iso(),
                    },
                    {
                        "turnNumber": 2,
                        "inputTokens": 600_000,
                        "cachedReadTokens": 550_000,
                        "outputTokens": 6_000,
                        "reasoningTokens": 50,
                        "totalTokens": 606_000,
                        "modelCalls": 5,
                        "costUsdTicks": 600_000_000,
                        "endedAt": now_iso(),
                    },
                ],
            }
            (td / "usage.json").write_text(json.dumps(usage), encoding="utf-8")
            mon = TokenMonitor(grok_home=td)  # sessions not used; load direct
            # load_usage takes session dir
            u = mon.load_usage(td)
            self.assertEqual(u.session_id, "test-sess")
            self.assertAlmostEqual(u.reread_share, 900_000 / 1_010_000, places=5)
            proj = mon.project_halfcost(u, reread_cut=0.90)
            self.assertGreaterEqual(proj.reduction, 0.50)
            report = mon.format_report(u)
            self.assertIn("HALFCOST PROJECTION", report)
            self.assertIn("PER-TURN DETAIL", report)


class TestLiveGrokSession(unittest.TestCase):
    """Optional: read real ~/.grok session if present."""

    def test_current_session_readable(self):
        mon = TokenMonitor()
        path = mon.resolve_session(None)
        if path is None:
            self.skipTest("no live grok session")
        usage = mon.load_usage(path)
        self.assertGreater(usage.total_tokens, 0)
        self.assertTrue(0 <= usage.reread_share <= 1.0)


if __name__ == "__main__":
    unittest.main()
