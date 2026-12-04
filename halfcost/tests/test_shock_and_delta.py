"""Shock stack unit tests: WakeGate, DeltaLedger, CliffGuard, SharedForeverboxCache."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from halfcost.wake_gate import WakeGate, WakeSignal  # noqa: E402
from halfcost.delta_pack import DeltaLedger, compression_ratio  # noqa: E402
from halfcost.cliff import CliffGuard  # noqa: E402
from halfcost.shared_cache import SharedForeverboxCache  # noqa: E402
from halfcost.pricing import GrokRates  # noqa: E402
from halfcost.metrics import MetricsRegistry  # noqa: E402


class TestWakeGateHeartbeatSuppress(unittest.TestCase):
    def test_heartbeat_alone_never_wakes(self):
        with tempfile.TemporaryDirectory() as td:
            gate = WakeGate(Path(td) / "wake.json", heavy_context_estimate=50_000)
            decision = gate.decide(
                [WakeSignal(source="cron", kind="heartbeat", payload={"i": 0})]
            )
            self.assertFalse(decision.wake_heavy)
            self.assertIn("heartbeat", decision.reason.lower())

    def test_multi_heartbeat_still_suppressed(self):
        with tempfile.TemporaryDirectory() as td:
            gate = WakeGate(Path(td) / "wake.json")
            signals = [
                WakeSignal(source="cron", kind="heartbeat", payload={"i": i})
                for i in range(5)
            ]
            decision = gate.decide(signals)
            self.assertFalse(decision.wake_heavy)
            self.assertEqual(decision.reason, "heartbeat-only (suppressed)")

    def test_queue_item_wakes(self):
        with tempfile.TemporaryDirectory() as td:
            gate = WakeGate(Path(td) / "wake.json")
            decision = gate.decide(
                [WakeSignal(source="queue", kind="queue_item", payload={"t": 1})]
            )
            self.assertTrue(decision.wake_heavy)


class TestDeltaLedgerCompression(unittest.TestCase):
    def test_growing_session_compresses(self):
        ledger = DeltaLedger()
        base = "\n".join(f"line-{i}: status ok" for i in range(80))
        first = ledger.pack(base)
        self.assertTrue(first.packed.startswith("DELTA full_replace"))

        # Grow session: keep most lines, append a few
        grown = base + "\n" + "\n".join(f"new-{i}" for i in range(5))
        second = ledger.pack(grown)
        self.assertGreater(second.unchanged_lines, 50)
        self.assertEqual(len(second.added), 5)
        full_chars = len(grown)
        packed_chars = len(second.packed)
        ratio = compression_ratio(full_chars, packed_chars)
        self.assertGreater(ratio, 0.5, f"ratio={ratio} packed={packed_chars} full={full_chars}")

    def test_noop_when_unchanged(self):
        ledger = DeltaLedger()
        text = "alpha\nbeta\ngamma"
        ledger.pack(text)
        again = ledger.pack(text)
        self.assertIn("noop", again.packed)
        self.assertEqual(again.unchanged_lines, 3)


class TestCliffGuardHandoffLine(unittest.TestCase):
    def test_handoff_at_fraction(self):
        rates = GrokRates(soft_cap=200_000)
        guard = CliffGuard(rates, handoff_at_fraction=0.45, hard_stop_fraction=0.98)
        # Under line → proceed
        under = guard.evaluate(10_000)
        self.assertEqual(under.action, "proceed")
        # At handoff line (0.45 * 200k = 90_000)
        handoff = guard.evaluate(90_000)
        self.assertEqual(handoff.action, "handoff")
        self.assertIn("handoff line", handoff.reason)
        # Hard stop
        hard = guard.evaluate(196_000)
        self.assertEqual(hard.action, "abort_over_cliff")

    def test_enforce_writes_handoff(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            rates = GrokRates(soft_cap=100_000)
            guard = CliffGuard(rates, handoff_at_fraction=0.20)
            decision = guard.enforce(25_000, td, summary="near cliff")
            self.assertEqual(decision.action, "handoff")
            latest = td / "HANDOFF-LATEST.md"
            self.assertTrue(latest.exists())
            self.assertIn("near cliff", latest.read_text(encoding="utf-8"))


class TestSharedForeverboxCacheCrossBot(unittest.TestCase):
    def test_hit_across_two_bot_ids(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            cache = SharedForeverboxCache(root, ttl_s=86_400)
            args = {"op": "inspect", "step": 3}
            digest = cache.put("inspect", args, "BLOB-RESULT-" + ("x" * 200), bot_id="bot-a")
            self.assertTrue(digest)

            hit = cache.get("inspect", args, bot_id="bot-b")
            self.assertIsNotNone(hit)
            self.assertEqual(hit["digest"], digest)
            self.assertIn("BLOB-RESULT", hit.get("result", ""))

            stats = cache.stats()
            self.assertGreaterEqual(stats["hits"], 1)
            self.assertIn("bot-a", stats["bots"])
            self.assertIn("bot-b", stats["bots"])
            self.assertGreater(stats["hit_rate"], 0.0)


class TestMetricsEmission(unittest.TestCase):
    def test_prom_file_has_required_series(self):
        with tempfile.TemporaryDirectory() as td:
            reg = MetricsRegistry(Path(td))
            reg.update(
                reread_share=0.91,
                wake_kill_total=48,
                handoff_total=2,
                tool_cache_hits=35,
                tool_cache_misses=5,
                useful_wakes=40,
                total_tokens=12_000,
            )
            path = reg.write()
            text = path.read_text(encoding="utf-8")
            for name in (
                "halfcost_reread_share",
                "halfcost_wake_kill_total",
                "halfcost_handoff_total",
                "halfcost_tool_cache_hit_rate",
                "halfcost_tokens_per_useful_wake",
            ):
                self.assertIn(name, text)


if __name__ == "__main__":
    unittest.main()
