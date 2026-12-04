"""Production library tests: adapter dry-run, runtime pointers, cliff, wake, shared cache."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from halfcost import (  # noqa: E402
    CliffGuard,
    ForeverBoxState,
    PrefixPacker,
    ProductionRuntime,
    SharedForeverboxCache,
    WakeGate,
    WakeSignal,
    XAIAdapter,
    __version__,
    parse_usage,
)
from halfcost.monitor import TurnLogger  # noqa: E402


class TestVersion(unittest.TestCase):
    def test_version_bumped(self):
        self.assertEqual(__version__, "0.3.0")


class TestXAIAdapterDryRun(unittest.TestCase):
    def test_dry_run_without_api_key(self):
        # Ensure no key leaks into this test
        old = os.environ.pop("XAI_API_KEY", None)
        try:
            with tempfile.TemporaryDirectory() as td:
                log = TurnLogger(Path(td) / "xai.jsonl", reset=True)
                packer = PrefixPacker(system="SYS " + ("x" * 100), cache_key="prod-test")
                adapter = XAIAdapter(
                    api_key="",
                    packer=packer,
                    session_id="sess-a",
                    logger=log,
                )
                self.assertTrue(adapter.dry_run)
                key = adapter.prompt_cache_key
                self.assertEqual(len(key), 32)
                self.assertEqual(key, adapter.prompt_cache_key)

                msgs = [
                    {"role": "system", "content": packer.frozen_prefix},
                    {"role": "user", "content": "hello foreverbox"},
                ]
                raw1, usage1 = adapter.chat(msgs)
                self.assertTrue(raw1.get("dry_run"))
                self.assertEqual(usage1.turn, 0)
                self.assertEqual(usage1.cached_read_tokens, 0)

                raw2, usage2 = adapter.chat(msgs)
                self.assertGreater(usage2.cached_read_tokens, 0)
                self.assertEqual(usage2.turn, 1)

                summary = log.summary()
                self.assertEqual(summary["turns"], 2)
                self.assertGreater(summary["total_tokens"], 0)
        finally:
            if old is not None:
                os.environ["XAI_API_KEY"] = old

    def test_parse_usage_responses_and_chat(self):
        responses = {
            "usage": {
                "input_tokens": 125,
                "output_tokens": 48,
                "total_tokens": 173,
                "input_tokens_details": {"cached_tokens": 98},
            }
        }
        p = parse_usage(responses)
        self.assertEqual(p.cached_tokens, 98)
        self.assertEqual(p.input_tokens, 125)

        chat = {
            "usage": {
                "prompt_tokens": 125,
                "completion_tokens": 48,
                "total_tokens": 173,
                "prompt_tokens_details": {"cached_tokens": 80},
            }
        }
        c = parse_usage(chat)
        self.assertEqual(c.cached_tokens, 80)
        self.assertEqual(c.input_tokens, 125)

    def test_responses_dry_run(self):
        old = os.environ.pop("XAI_API_KEY", None)
        try:
            adapter = XAIAdapter(api_key="")
            raw, usage = adapter.responses("ping")
            self.assertIn("input_tokens_details", raw["usage"])
            self.assertEqual(
                raw["usage"]["input_tokens_details"]["cached_tokens"],
                usage.cached_read_tokens,
            )
        finally:
            if old is not None:
                os.environ["XAI_API_KEY"] = old


class TestProductionRuntime(unittest.TestCase):
    def test_prepare_turn_pointer_only(self):
        with tempfile.TemporaryDirectory() as td:
            rt = ProductionRuntime(Path(td), job="ptr", session_id="s1")
            bulky = ("LOG LINE " + ("x" * 200) + "\n") * 100
            self.assertGreater(len(bulky), 800)
            ptr = rt.commit_tool_result("inspect", {"step": 1}, bulky)
            self.assertLess(len(ptr), 400)
            self.assertTrue(
                ptr.startswith("WROTE") or ptr.startswith("CACHE_HIT"),
                msg=ptr,
            )

            prepared = rt.prepare_turn(
                "continue job",
                [ptr],
                force_wake=True,
            )
            self.assertFalse(prepared.skip_heavy)
            self.assertEqual(prepared.cache_key, rt.cache_key)
            blob = "\n".join(m["content"] for m in prepared.messages)
            self.assertNotIn("x" * 50, blob)
            self.assertIn("SESSION_POINTER", blob)
            for p in prepared.pointers:
                self.assertLess(len(p), 500)
            # Messages must not embed the raw bulky log
            self.assertLess(len(blob), len(bulky))

    def test_cliff_guard(self):
        guard = CliffGuard(handoff_at_fraction=0.45, hard_stop_fraction=0.98)
        proceed = guard.evaluate(1_000)
        self.assertEqual(proceed.action, "proceed")
        handoff = guard.evaluate(int(guard.soft_cap * 0.50))
        self.assertEqual(handoff.action, "handoff")
        abort = guard.evaluate(int(guard.soft_cap * 0.99))
        self.assertEqual(abort.action, "abort_over_cliff")
        self.assertTrue(abort.would_double or abort.context_tokens >= guard.soft_cap * 0.98)

    def test_wake_gate_empty_heartbeat(self):
        with tempfile.TemporaryDirectory() as td:
            gate = WakeGate(Path(td) / "wake.json", heavy_context_estimate=50_000)
            d = gate.decide([WakeSignal(source="cron", kind="heartbeat")])
            self.assertFalse(d.wake_heavy)
            self.assertIn("heartbeat", d.reason.lower())

            empty = gate.decide([])
            self.assertFalse(empty.wake_heavy)

            user = gate.decide([WakeSignal(source="ui", kind="user")])
            self.assertTrue(user.wake_heavy)

    def test_runtime_skips_heartbeat(self):
        with tempfile.TemporaryDirectory() as td:
            rt = ProductionRuntime(Path(td), job="wake")
            prep = rt.prepare_turn(
                "cron tick",
                signals=[WakeSignal(source="cron", kind="heartbeat")],
            )
            self.assertTrue(prep.skip_heavy)
            self.assertEqual(rt.stats.skipped_wakes, 1)
            self.assertEqual(rt.stats.turns, 0)

    def test_shared_cache_cross_bot_hit(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            # Bot A writes
            a = SharedForeverboxCache(root)
            digest = a.put("inspect", {"step": 7}, "BIG" * 5000, bot_id="bot-a")
            self.assertTrue(digest)

            # Bot B hits same foreverbox root
            b = SharedForeverboxCache(root)
            hit = b.get("inspect", {"step": 7}, bot_id="bot-b")
            self.assertIsNotNone(hit)
            self.assertEqual(hit["digest"], digest)

            stats = b.stats()
            self.assertGreaterEqual(stats["hits"], 1)
            self.assertIn("bot-a", stats["bots"])
            self.assertIn("bot-b", stats["bots"])

            # ProductionRuntime on same root should also hit
            rt = ProductionRuntime(root, job="shared", bot_id="bot-c")
            # SharedForeverboxCache uses root/box_state/.halfcost — align by
            # putting through runtime against same cache namespace via box_state
            # Direct: second put path uses rt.shared under root/box_state
            rt2_root = root / "rt2"
            rt2 = ProductionRuntime(rt2_root, job="j", bot_id="bot-d")
            raw = "PAYLOAD" * 2000
            p1 = rt2.commit_tool_result("shell", {"cmd": "ls"}, raw)
            p2 = rt2.commit_tool_result("shell", {"cmd": "ls"}, raw)
            self.assertTrue(p2.startswith("CACHE_HIT") or "CACHE_HIT" in p2 or p2 == p1)
            # Second commit must be a cache hit path
            self.assertGreaterEqual(rt2.stats.tool_hits, 1)


class TestForeverBoxCompat(unittest.TestCase):
    def test_status_still_short(self):
        with tempfile.TemporaryDirectory() as td:
            box = ForeverBoxState(Path(td), job="c")
            box.write_status("ok", note="n")
            self.assertLess(len(box.status_pointer()), 200)


if __name__ == "__main__":
    unittest.main()
