"""ShockEngine — stacked HalfCost methods that compound on W×C.

Stack (multiplicative when independent):
  1. Wake Gate          → cut empty W
  2. Disk pointers      → cut tool blob C
  3. Tool / shared cache→ cut repeat C
  4. Delta packing      → cut session growth C
  5. Cliff handoff      → avoid 2× rate cliff
  6. Stable prefix      → maximize 0.25× cache hits on what remains

Naive cost ~ Θ(W · T²) in session growth.
Shock stack ~ Θ(W_useful · T) with tiny constants.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .pricing import GrokRates, estimate_cost_usd, tokens_from_text
from .prefix import PrefixPacker
from .foreverbox import ForeverBoxState
from .disk_cache import ToolResultCache
from .wake_gate import WakeGate, WakeSignal, simulate_fleet_savings
from .delta_pack import DeltaLedger
from .cliff import CliffGuard
from .shared_cache import SharedForeverboxCache
from .monitor import TurnLogger, TurnLogEntry, now_iso
from .engine import RunStats, TurnBill, _fake_tool_work
from .metrics import MetricsRegistry


@dataclass
class ShockReport:
    naive_tokens: int
    shock_tokens: int
    token_reduction: float
    usd_reduction: float
    naive_usd: float
    shock_usd: float
    empty_wakes_killed: int
    useful_wakes: int
    handoffs: int
    tool_cache_hits: int
    delta_avg_ratio: float
    cliff_blocks: int
    fleet_projection: dict
    stats: RunStats = field(repr=False)


class ShockEngine:
    """Full stack vs naive for a mixed heartbeat+work foreverbox day."""

    def __init__(
        self,
        packer: PrefixPacker,
        root: Path,
        *,
        rates: GrokRates | None = None,
        logger: TurnLogger | None = None,
        heavy_context_estimate: int = 80_000,
    ) -> None:
        self.packer = packer
        self.root = Path(root)
        self.rates = rates or GrokRates()
        self.logger = logger
        self.box = ForeverBoxState(self.root / "box_state", job="shock")
        self.cache = ToolResultCache(self.root / "cache")
        self.shared = SharedForeverboxCache(self.root / "box_state")
        self.gate = WakeGate(
            self.root / "logs" / "wake_gate_state.json",
            watched_roots=[self.box.root],
            heavy_context_estimate=heavy_context_estimate,
        )
        self.delta = DeltaLedger()
        self.cliff = CliffGuard(self.rates, handoff_at_fraction=0.20)
        self.session_bits: list[str] = []

    def run_day(
        self,
        *,
        heartbeats: int = 48,
        work_turns: int = 40,
        empty_wake_fraction: float = 0.70,
    ) -> ShockReport:
        """Simulate a day: many heartbeats + real work. Naive wakes on all."""
        # --- Naive: every heartbeat + work turn re-sends growing bulky history
        naive_history: list[str] = []
        naive = RunStats()
        prefix = self.packer.frozen_prefix
        p_tok = tokens_from_text(prefix)
        total_naive_wakes = heartbeats + work_turns

        for i in range(total_naive_wakes):
            is_work = i >= heartbeats
            user = f"heartbeat {i}" if not is_work else f"Do step {i - heartbeats}"
            blob = _fake_tool_work(i % 5, bulky=True) if is_work else "pong"
            naive_history.append(f"U:{user}")
            naive_history.append(f"T:{blob}")
            asst = "ok"
            naive_history.append(f"A:{asst}")
            session = "\n".join(naive_history)
            s_tok = tokens_from_text(session)
            o_tok = tokens_from_text(asst)
            cached = int(p_tok * 0.85)
            fresh = (p_tok - cached) + s_tok
            usd = estimate_cost_usd(
                fresh_input=fresh,
                cached_input=cached,
                output=o_tok,
                rates=self.rates,
                total_context=p_tok + s_tok,
            )
            naive.bills.append(TurnBill(fresh, cached, o_tok, s_tok, usd))
            naive.turns += 1
            naive.fresh_input += fresh
            naive.cached_input += cached
            naive.output += o_tok
            naive.usd += usd

        # --- Shock stack
        shock = RunStats()
        empty_killed = 0
        useful = 0
        delta_ratios: list[float] = []
        cliff_blocks = 0

        # Heartbeats go through wake gate only
        for i in range(heartbeats):
            decision = self.gate.decide(
                [WakeSignal(source="cron", kind="heartbeat", payload={"i": i})]
            )
            if not decision.wake_heavy:
                empty_killed += 1
                continue
            useful += 1  # shouldn't happen for pure heartbeat

        # Work turns: full stack
        for t in range(work_turns):
            useful += 1
            decision = self.gate.decide(
                [WakeSignal(source="queue", kind="queue_item", payload={"t": t})]
            )
            assert decision.wake_heavy

            args = {"step": t % 5, "op": "inspect"}
            hit = self.shared.get("inspect", args, bot_id="shock-bot")
            tool_hit = bool(hit)
            if hit:
                tool_view = self.cache.pointer(hit["digest"], hit.get("result", ""))
                shock.tool_cache_hits += 1
            else:
                raw = _fake_tool_work(t % 5, bulky=True)
                digest = self.shared.put("inspect", args, raw, bot_id="shock-bot")
                art = self.box.save_artifact(f"tool-{digest[:12]}.log", raw)
                tool_view = self.box.one_line_report(art, f"inspect step={t % 5}")
                shock.tool_cache_misses += 1

            self.box.write_status(f"step-{t}", note=tool_view, extra={"t": t})
            pointer = self.box.status_pointer()
            user = f"Do step {t}"
            assistant = f"STATUS; {tool_view}"
            self.session_bits.append(f"U:{user}")
            self.session_bits.append(f"T:{tool_view}")
            self.session_bits.append(f"A:{assistant}")
            session_full = "\n".join(self.session_bits)

            # Delta pack instead of full session in the billed volatile region
            delta = self.delta.pack(session_full)
            full_chars = max(len(session_full), 1)
            ratio = 1.0 - (len(delta.packed) / full_chars)
            delta_ratios.append(ratio)
            billed_session = f"{pointer}\n{delta.packed}"
            s_tok = tokens_from_text(billed_session)
            o_tok = tokens_from_text(assistant)

            cliff = self.cliff.enforce(
                p_tok + s_tok,
                self.box.root,
                summary=f"shock step {t}",
            )
            if cliff.action == "handoff":
                self.session_bits = [f"HANDOFF READ {self.box.root}/HANDOFF-LATEST.md"]
                shock.handoffs += 1
                s_tok = tokens_from_text("\n".join(self.session_bits))
            elif cliff.action == "abort_over_cliff":
                cliff_blocks += 1
                continue

            cached = int(p_tok * 0.95)
            fresh = (p_tok - cached) + s_tok
            usd = estimate_cost_usd(
                fresh_input=fresh,
                cached_input=cached,
                output=o_tok,
                rates=self.rates,
                total_context=p_tok + s_tok,
            )
            shock.bills.append(TurnBill(fresh, cached, o_tok, s_tok, usd))
            shock.turns += 1
            shock.fresh_input += fresh
            shock.cached_input += cached
            shock.output += o_tok
            shock.usd += usd
            if self.logger:
                self.logger.log(
                    TurnLogEntry(
                        ts=now_iso(),
                        engine="shock",
                        turn=t,
                        fresh_input=fresh,
                        cached_input=cached,
                        output=o_tok,
                        session_tokens=s_tok,
                        usd=usd,
                        handoff=cliff.action == "handoff",
                        tool_cache_hit=tool_hit,
                        note=f"delta_ratio={ratio:.2f} cliff={cliff.action}",
                    )
                )

        n_tok = naive.total_tokens
        s_tok_total = shock.total_tokens
        reduction = 1.0 - (s_tok_total / n_tok) if n_tok else 0.0
        usd_red = 1.0 - (shock.usd / naive.usd) if naive.usd else 0.0
        fleet = simulate_fleet_savings(
            wakeups_per_day=total_naive_wakes,
            empty_wake_fraction=empty_wake_fraction,
            tokens_per_wake=80_000,
        )
        report = ShockReport(
            naive_tokens=n_tok,
            shock_tokens=s_tok_total,
            token_reduction=reduction,
            usd_reduction=usd_red,
            naive_usd=naive.usd,
            shock_usd=shock.usd,
            empty_wakes_killed=empty_killed,
            useful_wakes=useful,
            handoffs=shock.handoffs,
            tool_cache_hits=shock.tool_cache_hits,
            delta_avg_ratio=(sum(delta_ratios) / len(delta_ratios)) if delta_ratios else 0.0,
            cliff_blocks=cliff_blocks,
            fleet_projection=fleet,
            stats=shock,
        )
        # Emit Prometheus metrics (no ProductionRuntime — shock path owns emission)
        reg = MetricsRegistry(self.root / "logs")
        reg.from_shock_report(report)
        reg.write()
        return report
