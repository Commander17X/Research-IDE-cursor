"""Naive vs HalfCost agent engines for foreverbox workloads."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .pricing import GrokRates, estimate_cost_usd, tokens_from_text
from .prefix import PrefixPacker
from .disk_cache import ToolResultCache
from .foreverbox import ForeverBoxState
from .handoff import should_handoff, write_handoff
from .monitor import TurnLogger, TurnLogEntry, now_iso


@dataclass
class TurnBill:
    fresh_input: int
    cached_input: int
    output: int
    session_tokens: int
    usd: float


@dataclass
class RunStats:
    turns: int = 0
    fresh_input: int = 0
    cached_input: int = 0
    output: int = 0
    usd: float = 0.0
    handoffs: int = 0
    tool_cache_hits: int = 0
    tool_cache_misses: int = 0
    bills: list[TurnBill] = field(default_factory=list)

    @property
    def total_tokens(self) -> int:
        return self.fresh_input + self.cached_input + self.output


def _fake_tool_work(task_id: int, bulky: bool) -> str:
    """Simulate a tool that returns a bulky log (the foreverbox anti-pattern)."""
    if bulky:
        # ~8k tokens of junk a naive agent would paste into chat every turn
        line = f"log[{task_id}] " + ("x" * 200) + "\n"
        return line * 160
    return f"ok task={task_id} checksum=abc{task_id:04d}"


class NaiveEngine:
    """Every turn re-sends full growing chat + full tool blobs."""

    def __init__(
        self,
        packer: PrefixPacker,
        rates: GrokRates | None = None,
        logger: TurnLogger | None = None,
    ) -> None:
        self.packer = packer
        self.rates = rates or GrokRates()
        self.logger = logger
        self.history: list[str] = []

    def run(self, turns: int, *, cache_hit_on_prefix: float = 0.85) -> RunStats:
        stats = RunStats()
        prefix = self.packer.frozen_prefix
        p_tok = tokens_from_text(prefix)

        for t in range(turns):
            user = f"Do step {t}: inspect foreverbox job and continue."
            tool_blob = _fake_tool_work(t, bulky=True)
            # Naive: append everything into history forever
            self.history.append(f"USER:{user}")
            self.history.append(f"TOOL:{tool_blob}")
            assistant = f"Noted step {t}; continuing with prior context."
            self.history.append(f"ASSISTANT:{assistant}")

            session = "\n".join(self.history)
            s_tok = tokens_from_text(session)
            o_tok = tokens_from_text(assistant)

            cached = int(p_tok * cache_hit_on_prefix)
            fresh = (p_tok - cached) + s_tok
            usd = estimate_cost_usd(
                fresh_input=fresh,
                cached_input=cached,
                output=o_tok,
                rates=self.rates,
                total_context=p_tok + s_tok,
            )
            bill = TurnBill(fresh, cached, o_tok, s_tok, usd)
            stats.bills.append(bill)
            stats.turns += 1
            stats.fresh_input += fresh
            stats.cached_input += cached
            stats.output += o_tok
            stats.usd += usd
            if self.logger:
                self.logger.log(
                    TurnLogEntry(
                        ts=now_iso(),
                        engine="naive",
                        turn=t,
                        fresh_input=fresh,
                        cached_input=cached,
                        output=o_tok,
                        session_tokens=s_tok,
                        usd=usd,
                        note="full tool blob in chat",
                    )
                )
        return stats


class HalfCostEngine:
    """File-backed foreverbox state + tool cache + handoff + stable prefix."""

    def __init__(
        self,
        packer: PrefixPacker,
        box: ForeverBoxState,
        cache: ToolResultCache,
        *,
        rates: GrokRates | None = None,
        handoff_threshold: int = 40_000,
        prefix_cache_hit: float = 0.95,
        logger: TurnLogger | None = None,
    ) -> None:
        self.packer = packer
        self.box = box
        self.cache = cache
        self.rates = rates or GrokRates()
        self.handoff_threshold = handoff_threshold
        self.prefix_cache_hit = prefix_cache_hit
        self.logger = logger
        self.session_bits: list[str] = []

    def run(self, turns: int) -> RunStats:
        stats = RunStats()
        prefix = self.packer.frozen_prefix
        p_tok = tokens_from_text(prefix)

        for t in range(turns):
            user = f"Do step {t}: inspect foreverbox job and continue."
            args = {"step": t % 5, "op": "inspect"}  # repeatable → cacheable
            hit = self.cache.get("inspect", args)
            tool_cache_hit = bool(hit)
            if hit:
                tool_view = self.cache.pointer(hit["digest"], hit.get("result", ""))
                stats.tool_cache_hits += 1
            else:
                raw = _fake_tool_work(t % 5, bulky=True)
                digest = self.cache.put("inspect", args, raw)
                art = self.box.save_artifact(f"tool-{digest[:12]}.log", raw)
                tool_view = self.box.one_line_report(art, f"inspect step={t % 5}")
                stats.tool_cache_misses += 1

            self.box.write_status(f"step-{t}", note=tool_view, extra={"t": t})
            pointer = self.box.status_pointer()
            self.packer.pack(session_pointer=pointer, user_turn=user)

            assistant = f"STATUS updated; {tool_view}"
            self.session_bits.append(f"U:{user}")
            self.session_bits.append(f"T:{tool_view}")
            self.session_bits.append(f"A:{assistant}")

            session = "\n".join(self.session_bits)
            s_tok = tokens_from_text(session)
            o_tok = tokens_from_text(assistant)

            did_handoff = False
            if should_handoff(s_tok, self.handoff_threshold):
                write_handoff(
                    self.box.root,
                    summary=f"Completed steps 0..{t}. Latest: {tool_view}",
                    next_actions=[f"resume from step {t + 1}", f"READ {pointer}"],
                )
                self.session_bits = [f"HANDOFF: READ {self.box.root.as_posix()}/HANDOFF-LATEST.md"]
                stats.handoffs += 1
                did_handoff = True
                s_tok = tokens_from_text("\n".join(self.session_bits))

            cached = int(p_tok * self.prefix_cache_hit)
            fresh = (p_tok - cached) + s_tok

            usd = estimate_cost_usd(
                fresh_input=fresh,
                cached_input=cached,
                output=o_tok,
                rates=self.rates,
                total_context=p_tok + s_tok,
            )
            bill = TurnBill(fresh, cached, o_tok, s_tok, usd)
            stats.bills.append(bill)
            stats.turns += 1
            stats.fresh_input += fresh
            stats.cached_input += cached
            stats.output += o_tok
            stats.usd += usd
            if self.logger:
                self.logger.log(
                    TurnLogEntry(
                        ts=now_iso(),
                        engine="halfcost",
                        turn=t,
                        fresh_input=fresh,
                        cached_input=cached,
                        output=o_tok,
                        session_tokens=s_tok,
                        usd=usd,
                        handoff=did_handoff,
                        tool_cache_hit=tool_cache_hit,
                        note=tool_view[:120],
                    )
                )

        return stats
