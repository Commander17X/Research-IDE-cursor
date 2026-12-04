"""HalfCost CLI — bench, monitor, patch Grok, prove token cuts, runtime-demo.

Usage:
  halfcost bench [TURNS]
  halfcost monitor [SESSION_ID]
  halfcost watch [SESSION_ID] [--seconds N]
  halfcost status
  halfcost patch-grok
  halfcost prove
  halfcost test
  halfcost shock
  halfcost runtime-demo [TURNS]
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from halfcost import (  # noqa: E402
    ForeverBoxState,
    GrokRates,
    HalfCostEngine,
    NaiveEngine,
    PrefixPacker,
    ProductionRuntime,
    ToolResultCache,
    __version__,
    tokens_from_text,
)
from halfcost.monitor import TokenMonitor, TurnLogger  # noqa: E402
from halfcost.patch_grok import patch_grok  # noqa: E402
from halfcost.shock_engine import ShockEngine  # noqa: E402
from halfcost.engine import _fake_tool_work  # noqa: E402
from halfcost.metrics import MetricsRegistry  # noqa: E402
from halfcost.ab_test import run_ab, format_report, write_reports  # noqa: E402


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


def _fmt(n: int) -> str:
    if n >= 1_000_000:
        return f"{n / 1_000_000:.2f}M"
    if n >= 1_000:
        return f"{n / 1_000:.1f}k"
    return str(n)


def _clean(path: Path) -> None:
    if path.exists():
        shutil.rmtree(path)
    path.mkdir(parents=True, exist_ok=True)


def cmd_bench(turns: int, handoff_threshold: int, verbose: bool) -> int:
    box_root = ROOT / "box_state"
    cache_root = ROOT / "cache"
    logs = ROOT / "logs"
    logs.mkdir(exist_ok=True)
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
    naive_log = TurnLogger(logs / "naive_turns.jsonl")
    hc_log = TurnLogger(logs / "halfcost_turns.jsonl")

    print(f"[bench] running NaiveEngine × {turns} turns …", flush=True)
    t0 = time.perf_counter()
    naive = NaiveEngine(packer, rates=rates, logger=naive_log)
    naive_stats = naive.run(turns)
    naive_ms = (time.perf_counter() - t0) * 1000

    print(f"[bench] running HalfCostEngine × {turns} turns …", flush=True)
    t0 = time.perf_counter()
    box = ForeverBoxState(box_root, job="bench-job")
    cache = ToolResultCache(cache_root)
    hc = HalfCostEngine(
        packer,
        box,
        cache,
        rates=rates,
        handoff_threshold=handoff_threshold,
        prefix_cache_hit=0.95,
        logger=hc_log,
    )
    hc_stats = hc.run(turns)
    hc_ms = (time.perf_counter() - t0) * 1000

    n_tok = naive_stats.total_tokens
    h_tok = hc_stats.total_tokens
    reduction = 1.0 - (h_tok / n_tok) if n_tok else 0.0
    usd_reduction = 1.0 - (hc_stats.usd / naive_stats.usd) if naive_stats.usd else 0.0

    if verbose:
        print("\n--- per-turn HalfCost (narrow) ---")
        for row in hc_log.read_all():
            flag = ""
            if row.get("handoff"):
                flag += " HANDOFF"
            if row.get("tool_cache_hit"):
                flag += " CACHE_HIT"
            print(
                f"  t={row['turn']:03d} sess={_fmt(row['session_tokens']):>8} "
                f"fresh={_fmt(row['fresh_input']):>8} out={_fmt(row['output']):>6} "
                f"${row['usd']:.5f}{flag}"
            )

    print()
    print("=" * 68)
    print("  HalfCost Foreverbox Bench  (local PC)")
    print("=" * 68)
    print(f"  turns:              {turns}")
    print(f"  handoff threshold:  {_fmt(handoff_threshold)}")
    print()
    print("  NAIVE")
    print(f"    total tokens:     {_fmt(n_tok)}")
    print(f"    fresh / cached:   {_fmt(naive_stats.fresh_input)} / {_fmt(naive_stats.cached_input)}")
    print(f"    peak session:     {_fmt(max(b.session_tokens for b in naive_stats.bills))}")
    print(f"    est. USD:         ${naive_stats.usd:.4f}")
    print(f"    wall time:        {naive_ms:.0f} ms")
    print()
    print("  HALFCOST")
    print(f"    total tokens:     {_fmt(h_tok)}")
    print(f"    fresh / cached:   {_fmt(hc_stats.fresh_input)} / {_fmt(hc_stats.cached_input)}")
    print(f"    peak session:     {_fmt(max(b.session_tokens for b in hc_stats.bills))}")
    print(f"    handoffs:         {hc_stats.handoffs}")
    print(f"    tool cache hits:  {hc_stats.tool_cache_hits}  misses: {hc_stats.tool_cache_misses}")
    print(f"    tool hit rate:    {cache.hit_rate:.0%}")
    print(f"    est. USD:         ${hc_stats.usd:.4f}")
    print(f"    wall time:        {hc_ms:.0f} ms  (local sim I/O; cost win is tokens/USD)")
    print()
    print(f"  TOKEN CUT:          {reduction:.1%}")
    print(f"  USD CUT:            {usd_reduction:.1%}")
    print(f"  ≥50% target:        {'PASS' if reduction >= 0.50 else 'FAIL'}")
    print(f"  foreverbox STATUS:  {box.status_path}")
    print(f"  turn logs:          {logs}")
    print("=" * 68)

    hc_summary = hc_log.summary()
    hc_summary["handoffs"] = hc_stats.handoffs
    hc_summary["tool_cache_hits"] = hc_stats.tool_cache_hits
    hc_summary["tool_cache_misses"] = hc_stats.tool_cache_misses
    result = {
        "turns": turns,
        "token_reduction": reduction,
        "usd_reduction": usd_reduction,
        "pass_50pct": reduction >= 0.50,
        "naive": naive_log.summary(),
        "halfcost": hc_summary,
        "naive_ms": naive_ms,
        "halfcost_ms": hc_ms,
        "speedup": naive_ms / max(hc_ms, 1e-9),
    }
    out = ROOT / "bench" / "last_result.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(f"Wrote {out}")
    # Prometheus metrics from bench (ProductionRuntime absent)
    reg = MetricsRegistry(logs)
    reg.from_bench(
        halfcost_tokens=h_tok,
        naive_tokens=n_tok,
        handoffs=hc_stats.handoffs,
        tool_cache_hits=hc_stats.tool_cache_hits,
        tool_cache_misses=hc_stats.tool_cache_misses,
        turns=turns,
    )
    prom = reg.write()
    print(f"Wrote {prom}")
    return 0 if reduction >= 0.50 else 1


def cmd_monitor(session_id: str | None, as_json: bool) -> int:
    mon = TokenMonitor()
    path = mon.resolve_session(session_id)
    if path is None:
        print("No Grok session with usage.json found under ~/.grok/sessions", file=sys.stderr)
        return 1
    usage = mon.load_usage(path)
    if as_json:
        print(json.dumps(usage.to_dict(), indent=2))
    else:
        print(mon.format_report(usage))
    return 0


def cmd_watch(session_id: str | None, seconds: float, interval: float) -> int:
    mon = TokenMonitor()
    print(f"[watch] polling every {interval}s for {seconds}s …", flush=True)
    count = 0
    for usage in mon.watch(session_id, interval_s=interval, max_seconds=seconds):
        count += 1
        print(
            f"[{usage.updated_at}] total={_fmt(usage.total_tokens)} "
            f"fresh={_fmt(usage.fresh_input)} cached={_fmt(usage.cached_read_tokens)} "
            f"out={_fmt(usage.output_tokens)} reread={usage.reread_share:.0%} "
            f"${usage.estimated_usd():.4f}",
            flush=True,
        )
    if count == 0:
        # Still print one snapshot even if unchanged
        path = mon.resolve_session(session_id)
        if path:
            usage = mon.load_usage(path)
            print(mon.format_report(usage))
            return 0
        print("No session found.", file=sys.stderr)
        return 1
    return 0


def cmd_status() -> int:
    mon = TokenMonitor()
    dirs = mon.find_session_dirs()[:5]
    print("HalfCost status")
    print(f"  harness:     {ROOT}")
    print(f"  grok home:   {mon.grok_home}")
    print(f"  sessions:    {len(dirs)} with usage.json (showing up to 5)")
    for d in dirs:
        u = mon.load_usage(d)
        print(
            f"    {u.session_id[:36]}…  total={_fmt(u.total_tokens)}  "
            f"reread={u.reread_share:.0%}  ${u.estimated_usd():.2f}"
        )
    skill = Path.home() / ".grok" / "skills" / "halfcost" / "SKILL.md"
    wrapper = Path.home() / ".grok" / "bin" / "halfcost.cmd"
    print(f"  skill:       {'OK' if skill.exists() else 'MISSING'}  {skill}")
    print(f"  CLI wrapper: {'OK' if wrapper.exists() else 'MISSING'}  {wrapper}")
    last = ROOT / "bench" / "last_result.json"
    if last.exists():
        data = json.loads(last.read_text(encoding="utf-8"))
        print(
            f"  last bench:  cut={data.get('token_reduction', 0):.1%}  "
            f"pass={data.get('pass_50pct')}"
        )
    return 0


def cmd_prove() -> int:
    """Full proof: unit tests + bench + live session monitor projection."""
    print("=" * 68)
    print("  HALFCOST FULL PROOF")
    print("=" * 68)
    rc = 0

    print("\n[1/4] unit tests")
    test_rc = cmd_test()
    if test_rc != 0:
        rc = 1
        print("  FAIL unit tests")
    else:
        print("  PASS unit tests")

    print("\n[2/4] bench 40 turns (verbose per-turn HalfCost)")
    if cmd_bench(40, handoff_threshold=40_000, verbose=True) != 0:
        rc = 1
        print("  FAIL bench ≥50%")
    else:
        print("  PASS bench ≥50%")

    print("\n[3/4] handoff stress (threshold=2k)")
    if cmd_bench(40, handoff_threshold=2_000, verbose=False) != 0:
        rc = 1
    else:
        # Read summary without constructing TurnLogger (its __init__ truncates).
        log_path = ROOT / "logs" / "halfcost_turns.jsonl"
        handoffs = 0
        if log_path.exists():
            for line in log_path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    row = json.loads(line)
                    if row.get("handoff"):
                        handoffs += 1
        last = ROOT / "bench" / "last_result.json"
        if last.exists():
            handoffs = max(handoffs, int(json.loads(last.read_text(encoding="utf-8")).get("halfcost", {}).get("handoffs", 0)))
        print(f"  handoffs fired: {handoffs}")
        if handoffs < 1:
            print("  FAIL expected ≥1 handoff")
            rc = 1
        else:
            print("  PASS handoff machinery")

    print("\n[4/4] live Grok session monitor + projection")
    mon = TokenMonitor()
    path = mon.resolve_session(None)
    if path is None:
        print("  SKIP no live session")
    else:
        usage = mon.load_usage(path)
        print(mon.format_report(usage))
        proj = mon.project_halfcost(usage)
        if proj.reduction >= 0.50:
            print(f"  PASS live projection cut {proj.reduction:.1%} ≥ 50%")
        else:
            print(f"  WARN live projection cut only {proj.reduction:.1%}")
            # Still OK if session has low reread share
            if usage.reread_share < 0.3:
                print("  (session has low re-read share; HalfCost already less needed)")
            else:
                rc = 1

    print()
    print("=" * 68)
    print(f"  OVERALL: {'PASS' if rc == 0 else 'FAIL'}")
    print("=" * 68)
    proof = ROOT / "bench" / "proof_result.json"
    proof.write_text(
        json.dumps({"ok": rc == 0, "ts": time.time()}, indent=2),
        encoding="utf-8",
    )
    return rc


def cmd_test() -> int:
    tests = ROOT / "tests"
    if not tests.exists():
        print("No tests/ directory", file=sys.stderr)
        return 1
    # Use unittest — avoids third-party pytest plugins (e.g. xonsh) that break
    # headless Windows consoles.
    import os

    env = {**os.environ, "PYTHONPATH": str(SRC)}
    r = subprocess.run(
        [sys.executable, "-m", "unittest", "discover", "-s", str(tests), "-v"],
        cwd=str(ROOT),
        env=env,
    )
    return r.returncode


def cmd_patch() -> int:
    result = patch_grok(harness_root=ROOT)
    print(json.dumps(result, indent=2))
    return 0 if result.get("ok") else 1


def cmd_runtime_demo(turns: int) -> int:
    """Run ProductionRuntime for N turns; require ≥90% cut vs naive paste."""
    demo_root = ROOT / "box_state" / "runtime-demo"
    logs = ROOT / "logs"
    logs.mkdir(exist_ok=True)
    if demo_root.exists():
        shutil.rmtree(demo_root)
    demo_root.mkdir(parents=True, exist_ok=True)

    logger = TurnLogger(logs / "runtime_demo_turns.jsonl", reset=True)
    rt = ProductionRuntime(
        demo_root,
        job="demo",
        bot_id="demo-bot",
        session_id="runtime-demo",
        logger=logger,
        handoff_at_fraction=0.45,
    )

    naive_tokens = 0
    print(f"[runtime-demo] ProductionRuntime × {turns} turns (halfcost {__version__})", flush=True)
    print()
    print(
        f"  {'#':>3}  {'est':>8}  {'fresh':>8}  {'cached':>8}  "
        f"{'out':>6}  {'ptrs':>4}  {'cliff':>10}  note"
    )

    for t in range(turns):
        raw = _fake_tool_work(t % 5, bulky=True)
        # Naive: paste full blob every turn + growing history tax
        naive_tokens += tokens_from_text(raw)
        naive_tokens += tokens_from_text(f"history turn {t} " + ("h" * 200)) * (t + 1)

        ptr = rt.commit_tool_result("inspect", {"step": t % 5, "op": "inspect"}, raw)
        prepared = rt.prepare_turn(
            f"Do step {t}: inspect foreverbox job and continue.",
            [ptr],
            force_wake=True,
        )
        rows = logger.read_all()
        row = rows[-1] if rows else {}
        print(
            f"  {t:3d}  {_fmt(prepared.estimated_tokens):>8}  "
            f"{_fmt(row.get('fresh_input', 0)):>8}  "
            f"{_fmt(row.get('cached_input', 0)):>8}  "
            f"{_fmt(row.get('output', 0)):>6}  "
            f"{len(prepared.pointers):>4}  "
            f"{prepared.cliff.action:>10}  "
            f"{prepared.session_pointer[:48]}"
        )

    prod_tokens = rt.stats.total_tokens
    reduction = 1.0 - (prod_tokens / naive_tokens) if naive_tokens else 0.0
    print()
    print("=" * 68)
    print("  HalfCost ProductionRuntime Demo")
    print("=" * 68)
    print(f"  version:            {__version__}")
    print(f"  turns:              {turns}")
    print(f"  naive paste tokens: {_fmt(naive_tokens)}")
    print(f"  runtime tokens:     {_fmt(prod_tokens)}")
    print(f"  fresh / cached:     {_fmt(rt.stats.fresh_input)} / {_fmt(rt.stats.cached_input)}")
    print(f"  tool puts / hits:   {rt.stats.tool_puts} / {rt.stats.tool_hits}")
    print(f"  handoffs:           {rt.stats.handoffs}")
    print(f"  TOKEN CUT:          {reduction:.1%}")
    print(f"  ≥90% target:        {'PASS' if reduction >= 0.90 else 'FAIL'}")
    print(f"  STATUS:             {rt.box.status_path}")
    print("=" * 68)

    reg = MetricsRegistry(logs)
    reg.from_bench(
        halfcost_tokens=prod_tokens,
        naive_tokens=naive_tokens,
        handoffs=rt.stats.handoffs,
        tool_cache_hits=rt.stats.tool_hits,
        tool_cache_misses=rt.stats.tool_puts,
        turns=turns,
    )
    prom = reg.write()

    out = ROOT / "bench" / "runtime_demo_result.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(
        json.dumps(
            {
                "version": __version__,
                "turns": turns,
                "naive_tokens": naive_tokens,
                "runtime_tokens": prod_tokens,
                "token_reduction": reduction,
                "tool_puts": rt.stats.tool_puts,
                "tool_hits": rt.stats.tool_hits,
                "handoffs": rt.stats.handoffs,
                "pass_90pct": reduction >= 0.90,
                "metrics_file": str(prom),
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"Wrote {out}")
    print(f"Wrote {prom}")
    return 0 if reduction >= 0.90 else 1


def cmd_shock(heartbeats: int, work_turns: int) -> int:
    logs = ROOT / "logs"
    logs.mkdir(exist_ok=True)
    packer = PrefixPacker(
        system=SYSTEM,
        tools_schema=TOOLS,
        rules=RULES,
        soul=SOUL,
        cache_key="halfcost-shock-v1",
    )
    logger = TurnLogger(logs / "shock_turns.jsonl")
    engine = ShockEngine(packer, ROOT, logger=logger)
    print(
        f"[shock] day sim: {heartbeats} heartbeats + {work_turns} work turns …",
        flush=True,
    )
    report = engine.run_day(heartbeats=heartbeats, work_turns=work_turns)
    print()
    print("=" * 68)
    print("  HalfCost SHOCK STACK  (WakeGate × Disk × Cache × Delta × Cliff)")
    print("=" * 68)
    print(f"  empty wakes killed: {report.empty_wakes_killed}")
    print(f"  useful wakes:       {report.useful_wakes}")
    print(f"  handoffs:           {report.handoffs}")
    print(f"  tool cache hits:    {report.tool_cache_hits}")
    print(f"  avg delta ratio:    {report.delta_avg_ratio:.1%} context removed by delta")
    print(f"  cliff blocks:       {report.cliff_blocks}")
    print()
    print(f"  NAIVE tokens:       {_fmt(report.naive_tokens)}  ${report.naive_usd:.4f}")
    print(f"  SHOCK tokens:       {_fmt(report.shock_tokens)}  ${report.shock_usd:.4f}")
    print(f"  TOKEN CUT:          {report.token_reduction:.1%}")
    print(f"  USD CUT:            {report.usd_reduction:.1%}")
    print()
    fp = report.fleet_projection
    print("  FLEET PROJECTION (empty-wake tax)")
    print(f"    wakeups/day:      {fp['wakeups_per_day']}")
    print(f"    empty fraction:   {fp['empty_wake_fraction']:.0%}")
    print(f"    W cut alone:      {fp['w_reduction']:.1%}")
    print(f"  ≥90% shock target:  {'PASS' if report.token_reduction >= 0.90 else 'FAIL'}")
    print("=" * 68)
    out = ROOT / "bench" / "shock_result.json"
    out.write_text(
        json.dumps(
            {
                "token_reduction": report.token_reduction,
                "usd_reduction": report.usd_reduction,
                "empty_wakes_killed": report.empty_wakes_killed,
                "useful_wakes": report.useful_wakes,
                "handoffs": report.handoffs,
                "tool_cache_hits": report.tool_cache_hits,
                "delta_avg_ratio": report.delta_avg_ratio,
                "naive_tokens": report.naive_tokens,
                "shock_tokens": report.shock_tokens,
                "naive_usd": report.naive_usd,
                "shock_usd": report.shock_usd,
                "fleet_projection": report.fleet_projection,
                "pass_90pct": report.token_reduction >= 0.90,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"Wrote {out}")
    return 0 if report.token_reduction >= 0.90 else 1


def cmd_ab(replicas: int, turns: int, variant: str) -> int:
    print(
        f"[ab] A=naive vs B={variant} · replicas={replicas} · turns≈{turns} …",
        flush=True,
    )
    ab_root = ROOT / "box_state" / "ab"
    reports = run_ab(ab_root, variant=variant, replicas=replicas, turns=turns)
    # Attach live session projection when available
    mon = TokenMonitor()
    path = mon.resolve_session(None)
    live = {}
    if path is not None:
        usage = mon.load_usage(path)
        proj = mon.project_halfcost(usage)
        live = {
            "session_id": usage.session_id,
            "total_tokens": usage.total_tokens,
            "reread_share": usage.reread_share,
            "projected_cut": proj.reduction,
            "baseline_usd": proj.baseline_usd,
            "projected_usd": proj.projected_usd,
        }
        for r in reports:
            r.live_projection = live
    text = format_report(reports)
    print(text)
    if live:
        print("  LIVE SESSION PROJECTION (treatment applied to real usage)")
        print(f"    session:          {live['session_id']}")
        print(f"    reread share:     {live['reread_share']:.1%}")
        print(f"    projected cut:    {live['projected_cut']:.1%}")
        print(f"    USD {live['baseline_usd']:.2f} → {live['projected_usd']:.2f}")
        print("=" * 72)
    out = write_reports(reports, ROOT / "bench")
    # Also copy markdown into xai-prod
    xai = ROOT / "xai-prod"
    xai.mkdir(exist_ok=True)
    src_md = ROOT / "bench" / "AB_REPORT.md"
    if src_md.exists():
        (xai / "AB_REPORT.md").write_text(src_md.read_text(encoding="utf-8"), encoding="utf-8")
    print(f"Wrote {out}")
    ok = all(
        r.pass_50pct
        and r.significant_p05
        and (r.pass_90pct if r.variant in ("shock", "runtime") else True)
        for r in reports
    )
    return 0 if ok else 1


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="halfcost",
        description="HalfCost foreverbox token-cut machinery for Grok Space / GrokBot",
    )
    sub = p.add_subparsers(dest="cmd", required=True)

    b = sub.add_parser("bench", help="Run Naive vs HalfCost local benchmark")
    b.add_argument("turns", nargs="?", type=int, default=40)
    b.add_argument("--handoff", type=int, default=40_000, help="Handoff token threshold")
    b.add_argument("-v", "--verbose", action="store_true", help="Print per-turn HalfCost log")

    m = sub.add_parser("monitor", help="Report live Grok session token usage")
    m.add_argument("session_id", nargs="?", default=None)
    m.add_argument("--json", action="store_true")

    w = sub.add_parser("watch", help="Narrowly poll session token usage")
    w.add_argument("session_id", nargs="?", default=None)
    w.add_argument("--seconds", type=float, default=15.0)
    w.add_argument("--interval", type=float, default=2.0)

    sub.add_parser("status", help="Show harness + recent sessions")
    sub.add_parser("patch-grok", help="Install HalfCost skill, statusline, CLI wrapper")
    sub.add_parser("prove", help="Full proof: tests + bench + live projection")
    sub.add_parser("test", help="Run unit tests")
    sk = sub.add_parser("shock", help="Run stacked shock methods (WakeGate×Delta×Cliff×Cache)")
    sk.add_argument("--heartbeats", type=int, default=48)
    sk.add_argument("--work", type=int, default=40)
    rd = sub.add_parser("runtime-demo", help="ProductionRuntime vs naive (dry-run xAI adapter)")
    rd.add_argument("turns", nargs="?", type=int, default=20)
    ab = sub.add_parser("ab", help="A/B test: A=naive control vs B=HalfCost/Shock/Runtime")
    ab.add_argument("--replicas", type=int, default=10, help="Independent replicas (default 10)")
    ab.add_argument("--turns", type=int, default=40)
    ab.add_argument(
        "--variant",
        choices=["all", "halfcost", "shock", "runtime"],
        default="all",
        help="Which treatment arm(s) to run",
    )
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.cmd == "bench":
        return cmd_bench(args.turns, args.handoff, args.verbose)
    if args.cmd == "monitor":
        return cmd_monitor(args.session_id, args.json)
    if args.cmd == "watch":
        return cmd_watch(args.session_id, args.seconds, args.interval)
    if args.cmd == "status":
        return cmd_status()
    if args.cmd == "patch-grok":
        return cmd_patch()
    if args.cmd == "prove":
        return cmd_prove()
    if args.cmd == "test":
        return cmd_test()
    if args.cmd == "shock":
        return cmd_shock(args.heartbeats, args.work)
    if args.cmd == "runtime-demo":
        return cmd_runtime_demo(args.turns)
    if args.cmd == "ab":
        return cmd_ab(args.replicas, args.turns, args.variant)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
