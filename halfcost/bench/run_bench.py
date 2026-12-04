"""Compare NaiveEngine vs HalfCostEngine on a foreverbox-style workload.

No API key required. Run from harness root:

    cd C:\\Users\\jaimy\\halfcost-harness
    $env:PYTHONPATH = "src"
    python -m bench.run_bench
"""

from __future__ import annotations

import json
import shutil
import sys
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
)


SYSTEM = (
    "You are GrokBot on a foreverbox. Prefer disk pointers over pasting "
    "tool blobs. Read STATUS.md before acting. Cache keys stay sticky."
)
TOOLS = json.dumps(
    [
        {"name": "inspect", "args": {"step": "int", "op": "str"}},
        {"name": "shell", "args": {"cmd": "str"}},
        {"name": "read_file", "args": {"path": "str"}},
    ],
    indent=2,
)
RULES = (
    "1. Write bulky outputs to box_state/artifacts.\n"
    "2. Chat holds READ pointers only.\n"
    "3. Handoff when session tokens cross threshold.\n"
    "4. Reuse tool-result cache digests across wake-ups.\n"
)
SOUL = "SOUL: durable shared computer; state lives on the filesystem."


def _fmt_tokens(n: int) -> str:
    if n >= 1_000_000:
        return f"{n / 1_000_000:.2f}M"
    if n >= 1_000:
        return f"{n / 1_000:.1f}k"
    return str(n)


def _clean(path: Path) -> None:
    if path.exists():
        shutil.rmtree(path)
    path.mkdir(parents=True, exist_ok=True)


def run_scenario(turns: int = 40, *, handoff_threshold: int = 40_000) -> dict:
    box_root = ROOT / "box_state"
    cache_root = ROOT / "cache"
    _clean(box_root)
    _clean(cache_root)

    packer = PrefixPacker(
        system=SYSTEM,
        tools_schema=TOOLS,
        rules=RULES,
        soul=SOUL,
        cache_key="halfcost-bench-v1",
    )
    rates = GrokRates()

    naive = NaiveEngine(packer, rates=rates)
    naive_stats = naive.run(turns)

    box = ForeverBoxState(box_root, job="bench-job")
    cache = ToolResultCache(cache_root)
    hc = HalfCostEngine(
        packer,
        box,
        cache,
        rates=rates,
        handoff_threshold=handoff_threshold,
        prefix_cache_hit=0.95,
    )
    hc_stats = hc.run(turns)

    naive_tok = naive_stats.total_tokens
    hc_tok = hc_stats.total_tokens
    reduction = 1.0 - (hc_tok / naive_tok) if naive_tok else 0.0
    usd_reduction = 1.0 - (hc_stats.usd / naive_stats.usd) if naive_stats.usd else 0.0

    return {
        "turns": turns,
        "naive": {
            "tokens": naive_tok,
            "fresh": naive_stats.fresh_input,
            "cached": naive_stats.cached_input,
            "output": naive_stats.output,
            "usd": naive_stats.usd,
            "handoffs": naive_stats.handoffs,
            "peak_session": max((b.session_tokens for b in naive_stats.bills), default=0),
        },
        "halfcost": {
            "tokens": hc_tok,
            "fresh": hc_stats.fresh_input,
            "cached": hc_stats.cached_input,
            "output": hc_stats.output,
            "usd": hc_stats.usd,
            "handoffs": hc_stats.handoffs,
            "tool_cache_hits": hc_stats.tool_cache_hits,
            "tool_cache_misses": hc_stats.tool_cache_misses,
            "tool_hit_rate": cache.hit_rate,
            "peak_session": max((b.session_tokens for b in hc_stats.bills), default=0),
        },
        "token_reduction": reduction,
        "usd_reduction": usd_reduction,
        "pass_50pct": reduction >= 0.50,
        "box_status": str(box.status_path),
        "cache_files": len(list(cache_root.glob("*.json"))),
    }


def print_report(result: dict) -> None:
    n = result["naive"]
    h = result["halfcost"]
    print("=" * 64)
    print("  HalfCost Foreverbox Bench  (local PC, no API)")
    print("=" * 64)
    print(f"  Turns:              {result['turns']}")
    print()
    print("  NAIVE (paste every tool blob into growing chat)")
    print(f"    total tokens:     {_fmt_tokens(n['tokens'])}")
    print(f"    fresh / cached:   {_fmt_tokens(n['fresh'])} / {_fmt_tokens(n['cached'])}")
    print(f"    peak session:     {_fmt_tokens(n['peak_session'])}")
    print(f"    est. USD:         ${n['usd']:.4f}")
    print()
    print("  HALFCOST (disk state + tool cache + handoff + stable prefix)")
    print(f"    total tokens:     {_fmt_tokens(h['tokens'])}")
    print(f"    fresh / cached:   {_fmt_tokens(h['fresh'])} / {_fmt_tokens(h['cached'])}")
    print(f"    peak session:     {_fmt_tokens(h['peak_session'])}")
    print(f"    handoffs:         {h['handoffs']}")
    print(f"    tool cache hits:  {h['tool_cache_hits']}  misses: {h['tool_cache_misses']}")
    print(f"    tool hit rate:    {h['tool_hit_rate']:.0%}")
    print(f"    cache files:      {result['cache_files']}")
    print(f"    est. USD:         ${h['usd']:.4f}")
    print()
    print(f"  TOKEN CUT:          {result['token_reduction']:.1%}")
    print(f"  USD CUT:            {result['usd_reduction']:.1%}")
    print(f"  ≥50% target:        {'PASS' if result['pass_50pct'] else 'FAIL'}")
    print(f"  foreverbox STATUS:  {result['box_status']}")
    print("=" * 64)


def main() -> int:
    turns = 40
    if len(sys.argv) > 1:
        turns = int(sys.argv[1])

    # Primary: production-like threshold (handoffs rare because session stays small)
    result = run_scenario(turns=turns, handoff_threshold=40_000)
    print_report(result)

    # Stress: low threshold forces handoff machinery to fire
    print()
    stress = run_scenario(turns=max(turns, 40), handoff_threshold=2_000)
    print("--- HANDOFF STRESS (threshold=2k tokens) ---")
    print(f"  handoffs fired:     {stress['halfcost']['handoffs']}")
    print(f"  peak session:       {_fmt_tokens(stress['halfcost']['peak_session'])}")
    print(f"  token cut still:    {stress['token_reduction']:.1%}")
    handoff_files = list((ROOT / "box_state" / "bench-job").glob("HANDOFF-*.md"))
    print(f"  handoff files:      {len(handoff_files)}")
    result["handoff_stress"] = {
        "handoffs": stress["halfcost"]["handoffs"],
        "token_reduction": stress["token_reduction"],
        "handoff_files": len(handoff_files),
    }

    out = ROOT / "bench" / "last_result.json"
    out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(f"Wrote {out}")
    ok = result["pass_50pct"] and stress["halfcost"]["handoffs"] >= 1
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
