"""ProductionRuntime — compose HalfCost pieces for xAI / Grok Bot adoption.

prepare_turn returns messages + sticky cache_key + disk pointers (never bulky
blobs). commit_tool_result stores on disk / shared cache and returns a pointer.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .cliff import CliffDecision, CliffGuard
from .delta_pack import DeltaLedger, DeltaPack
from .foreverbox import ForeverBoxState
from .monitor import TurnLogEntry, TurnLogger, now_iso
from .prefix import PrefixPacker
from .pricing import GrokRates, estimate_cost_usd, tokens_from_text
from .shared_cache import SharedForeverboxCache
from .wake_gate import WakeDecision, WakeGate, WakeSignal


@dataclass
class PreparedTurn:
    """Everything a caller needs to hit api.x.ai without pasting blobs."""

    messages: list[dict[str, str]]
    cache_key: str
    pointers: list[str]
    session_pointer: str
    delta: DeltaPack | None
    cliff: CliffDecision
    wake: WakeDecision | None
    estimated_tokens: int
    skip_heavy: bool = False
    skip_reason: str = ""

    @property
    def cliff_action(self) -> str:
        if self.skip_heavy:
            return "skip"
        return self.cliff.action if self.cliff else "proceed"

    def to_dict(self) -> dict[str, Any]:
        return {
            "messages": self.messages,
            "cache_key": self.cache_key,
            "pointers": list(self.pointers),
            "session_pointer": self.session_pointer,
            "delta_packed": self.delta.packed if self.delta else "",
            "cliff_action": self.cliff_action,
            "estimated_tokens": self.estimated_tokens,
            "skip_heavy": self.skip_heavy,
            "skip_reason": self.skip_reason,
        }


@dataclass
class RuntimeStats:
    turns: int = 0
    skipped_wakes: int = 0
    handoffs: int = 0
    tool_puts: int = 0
    tool_hits: int = 0
    fresh_input: int = 0
    cached_input: int = 0
    output: int = 0
    usd: float = 0.0
    pointers: list[str] = field(default_factory=list)

    @property
    def total_tokens(self) -> int:
        return self.fresh_input + self.cached_input + self.output


class ProductionRuntime:
    """Compose ForeverBox + SharedCache + WakeGate + Delta + Cliff + Prefix + Logger."""

    def __init__(
        self,
        root: Path,
        *,
        job: str = "prod",
        bot_id: str = "bot-0",
        session_id: str = "prod-session",
        packer: PrefixPacker | None = None,
        rates: GrokRates | None = None,
        logger: TurnLogger | None = None,
        handoff_at_fraction: float = 0.45,
        prefix_cache_hit: float = 0.95,
        heavy_context_estimate: int = 8_000,
    ) -> None:
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.bot_id = bot_id
        self.session_id = session_id
        self.rates = rates or GrokRates()
        self.prefix_cache_hit = prefix_cache_hit

        self.box = ForeverBoxState(self.root / "box_state", job=job)
        self.shared = SharedForeverboxCache(self.root / "box_state")
        self.shared.register_bot(bot_id)
        self.gate = WakeGate(
            self.root / "logs" / "wake_gate_state.json",
            watched_roots=[self.box.root],
            heavy_context_estimate=heavy_context_estimate,
        )
        self.delta = DeltaLedger()
        self.cliff = CliffGuard(self.rates, handoff_at_fraction=handoff_at_fraction)
        self.packer = packer or PrefixPacker(
            system=(
                "You are GrokBot on a foreverbox. Prefer disk pointers over "
                "pasting tool blobs. Read STATUS.md before acting."
            ),
            tools_schema='[{"name":"inspect"},{"name":"shell"}]',
            rules="Chat holds READ pointers only. Sticky prompt_cache_key.",
            soul="SOUL: durable shared computer; state lives on the filesystem.",
            cache_key="halfcost-prod-v1",
        )
        if logger is None:
            log_path = self.root / "logs" / "prod_turns.jsonl"
            self.logger = TurnLogger(log_path, reset=True)
        else:
            self.logger = logger

        self.stats = RuntimeStats()
        self._session_bits: list[str] = []
        self._turn = 0

    @property
    def cache_key(self) -> str:
        return self.packer.prompt_cache_key(self.session_id)

    def commit_tool_result(self, tool: str, args: Any, raw: str) -> str:
        """Store bulky tool output on disk + shared cache; return a short pointer."""
        hit = self.shared.get(tool, args, bot_id=self.bot_id)
        if hit:
            self.stats.tool_hits += 1
            ptr = self.shared.inner.pointer(hit["digest"], hit.get("result", ""))
            self.stats.pointers.append(ptr)
            return ptr

        digest = self.shared.put(tool, args, raw, bot_id=self.bot_id)
        art = self.box.save_artifact(f"tool-{digest[:12]}.log", raw)
        ptr = self.box.one_line_report(art, f"{tool} ok")
        self.stats.tool_puts += 1
        self.stats.pointers.append(ptr)
        self.box.write_status(
            f"tool-{tool}",
            note=ptr,
            extra={"digest": digest[:16], "bot": self.bot_id},
        )
        return ptr

    def prepare_turn(
        self,
        user_text: str,
        tool_results: list[str] | None = None,
        *,
        signals: list[WakeSignal] | None = None,
        force_wake: bool = False,
    ) -> PreparedTurn:
        """Build messages + cache_key + pointers. Never embeds bulky blobs."""
        tool_results = tool_results or []

        wake: WakeDecision | None = None
        if not force_wake:
            wake = self.gate.decide(signals or [])
            if not wake.wake_heavy:
                self.stats.skipped_wakes += 1
                empty = PreparedTurn(
                    messages=[],
                    cache_key=self.cache_key,
                    pointers=[],
                    session_pointer=self.box.status_pointer(),
                    delta=None,
                    cliff=CliffDecision(
                        action="proceed",
                        context_tokens=0,
                        soft_cap=self.cliff.soft_cap,
                        headroom=self.cliff.soft_cap,
                        would_double=False,
                        reason="wake suppressed",
                    ),
                    wake=wake,
                    estimated_tokens=0,
                    skip_heavy=True,
                    skip_reason=wake.reason,
                )
                return empty

        # Ensure tool_results are pointers-only (reject accidental bulky paste)
        pointers: list[str] = []
        for item in tool_results:
            if self._looks_bulky(item):
                # Spill to disk rather than send
                spill = self.commit_tool_result(
                    "spill",
                    {"turn": self._turn, "n": len(pointers)},
                    item,
                )
                pointers.append(spill)
            else:
                pointers.append(item)

        self.box.write_status(
            f"turn-{self._turn}",
            note=user_text[:120],
            extra={"pointers": len(pointers)},
        )
        session_pointer = self.box.status_pointer()

        tool_block = "\n".join(pointers) if pointers else "(no tool pointers)"
        self._session_bits.append(f"U:{user_text}")
        self._session_bits.append(f"T:{tool_block}")
        session_full = "\n".join(self._session_bits)

        delta = self.delta.pack(session_full)
        frozen, _volatile = self.packer.pack(
            session_pointer=session_pointer,
            user_turn=user_text,
        )
        # Volatile tail is pointer + delta only — never full history / blobs
        volatile = (
            f"SESSION_POINTER:\n{session_pointer}\n\n"
            f"POINTERS:\n{tool_block}\n\n"
            f"{delta.packed}\n\n"
            f"USER:\n{user_text}"
        )

        messages = [
            {"role": "system", "content": frozen},
            {"role": "user", "content": volatile},
        ]
        est = tokens_from_text(frozen) + tokens_from_text(volatile)
        cliff = self.cliff.enforce(
            est,
            self.box.root,
            summary=f"prod turn {self._turn}: {user_text[:80]}",
        )
        if cliff.action == "handoff":
            self._session_bits = [
                f"HANDOFF: READ {self.box.root.as_posix()}/HANDOFF-LATEST.md"
            ]
            self.stats.handoffs += 1
            # Rebuild volatile after handoff reset
            delta = self.delta.pack("\n".join(self._session_bits))
            volatile = (
                f"SESSION_POINTER:\n{session_pointer}\n\n"
                f"HANDOFF active\n{delta.packed}\n\n"
                f"USER:\n{user_text}"
            )
            messages[1]["content"] = volatile
            est = tokens_from_text(frozen) + tokens_from_text(volatile)

        # Bill as if sticky prefix mostly hits
        p_tok = tokens_from_text(frozen)
        cached = int(p_tok * self.prefix_cache_hit) if self._turn > 0 else 0
        fresh = (p_tok - cached) + tokens_from_text(volatile)
        out_tok = max(16, tokens_from_text(user_text) // 8)
        usd = estimate_cost_usd(
            fresh_input=fresh,
            cached_input=cached,
            output=out_tok,
            rates=self.rates,
            total_context=est,
        )
        self.stats.turns += 1
        self.stats.fresh_input += fresh
        self.stats.cached_input += cached
        self.stats.output += out_tok
        self.stats.usd += usd
        self.logger.log(
            TurnLogEntry(
                ts=now_iso(),
                engine="runtime",
                turn=self._turn,
                fresh_input=fresh,
                cached_input=cached,
                output=out_tok,
                session_tokens=est,
                usd=usd,
                handoff=cliff.action == "handoff",
                tool_cache_hit=False,
                note=f"ptrs={len(pointers)} cliff={cliff.action}",
            )
        )
        self._turn += 1

        return PreparedTurn(
            messages=messages,
            cache_key=self.cache_key,
            pointers=pointers,
            session_pointer=session_pointer,
            delta=delta,
            cliff=cliff,
            wake=wake,
            estimated_tokens=est,
            skip_heavy=False,
        )

    @staticmethod
    def _looks_bulky(text: str) -> bool:
        """Heuristic: long or high-entropy paste that should live on disk."""
        if len(text) > 800:
            return True
        if text.count("\n") > 40:
            return True
        return False

    def emit_metrics(self, *, naive_tokens: int = 0) -> Path:
        """Write Prometheus metrics for this runtime into root/logs."""
        from .metrics import MetricsWriter

        hits = self.stats.tool_hits
        puts = self.stats.tool_puts
        total_lookups = hits + puts
        hit_rate = (hits / total_lookups) if total_lookups else 0.0
        useful = max(self.stats.turns, 1)
        reread = 0.0
        if naive_tokens > 0:
            reread = max(0.0, min(1.0, 1.0 - (self.stats.total_tokens / naive_tokens)))
        path = self.root / "logs" / "metrics.prom"
        MetricsWriter(path).emit(
            {
                "reread_share": reread,
                "wake_kill_total": self.stats.skipped_wakes,
                "handoff_total": self.stats.handoffs,
                "tool_cache_hit_rate": hit_rate,
                "tokens_per_useful_wake": self.stats.total_tokens / useful,
            }
        )
        return path


def compare_naive_vs_runtime(root: Path, *, turns: int = 20) -> dict[str, Any]:
    """Naive growing-blob chat vs ProductionRuntime pointer stack."""
    from .engine import _fake_tool_work
    from .pricing import estimate_cost_usd, tokens_from_text

    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)

    # --- Naive: paste bulky tool blobs into growing history every turn
    naive_history: list[str] = []
    naive_tokens = 0
    naive_usd = 0.0
    rates = GrokRates()
    for t in range(turns):
        blob = _fake_tool_work(t % 5, bulky=True)
        naive_history.append(f"U:Do step {t}")
        naive_history.append(f"T:{blob}")
        naive_history.append("A:ok")
        session = "\n".join(naive_history)
        s_tok = tokens_from_text(session)
        o_tok = 8
        fresh = s_tok
        usd = estimate_cost_usd(
            fresh_input=fresh, cached_input=0, output=o_tok, rates=rates, total_context=s_tok
        )
        naive_tokens += fresh + o_tok
        naive_usd += usd

    # --- Runtime: disk pointers + shared cache + delta + cliff
    rt = ProductionRuntime(root, job="runtime-demo", bot_id="demo-bot")
    for t in range(turns):
        raw = _fake_tool_work(t % 5, bulky=True)
        ptr = rt.commit_tool_result("inspect", {"step": t % 5, "op": "inspect"}, raw)
        rt.prepare_turn(
            f"Do step {t}",
            tool_results=[ptr],
            signals=[WakeSignal(source="queue", kind="queue_item", payload={"t": t})],
            force_wake=True,
        )

    runtime_tokens = rt.stats.total_tokens
    reduction = 1.0 - (runtime_tokens / naive_tokens) if naive_tokens else 0.0
    metrics_file = str(rt.emit_metrics(naive_tokens=naive_tokens))
    # Also mirror into harness logs/ if root is a subdir
    harness_logs = root
    while harness_logs.name in {"runtime-demo", "box_state"} or (
        harness_logs.parent / "src" / "halfcost"
    ).exists() is False:
        if harness_logs.parent == harness_logs:
            break
        parent = harness_logs.parent
        if (parent / "src" / "halfcost").exists():
            from .metrics import MetricsWriter

            MetricsWriter(parent / "logs" / "metrics.prom").emit(
                {
                    "reread_share": reduction,
                    "wake_kill_total": rt.stats.skipped_wakes,
                    "handoff_total": rt.stats.handoffs,
                    "tool_cache_hit_rate": (
                        rt.stats.tool_hits / max(rt.stats.tool_hits + rt.stats.tool_puts, 1)
                    ),
                    "tokens_per_useful_wake": runtime_tokens / max(rt.stats.turns, 1),
                }
            )
            break
        harness_logs = parent

    return {
        "turns": turns,
        "naive_tokens": naive_tokens,
        "naive_usd": naive_usd,
        "runtime_tokens": runtime_tokens,
        "runtime_usd": rt.stats.usd,
        "token_reduction": reduction,
        "tool_cache_hits": rt.stats.tool_hits,
        "handoffs": rt.stats.handoffs,
        "metrics_file": metrics_file,
    }


def compare_naive_vs_runtime(root: Path, turns: int = 20) -> dict:
    """Proof: ProductionRuntime pointer path vs naive full-blob chat."""
    from .engine import NaiveEngine, _fake_tool_work
    from .metrics import MetricsRegistry

    packer = PrefixPacker(
        system="SYS " + ("x" * 400),
        tools_schema='{"tools":["inspect"]}',
        rules="disk pointers",
        soul="halfcost",
        cache_key="demo",
    )
    naive = NaiveEngine(packer).run(turns)
    rt = ProductionRuntime(root, packer=packer, session_id="demo", job="demo")
    for t in range(turns):
        raw = _fake_tool_work(t % 5, bulky=True)
        ptr = rt.commit_tool_result("inspect", {"step": t % 5}, raw)
        rt.prepare_turn(
            f"step {t}",
            tool_results=[ptr],
            force_wake=True,
            signals=[WakeSignal(source="q", kind="queue_item")],
        )
    n = naive.total_tokens
    s = rt.stats.total_tokens
    logs = Path(root) / "logs"
    reg = MetricsRegistry(logs)
    reg.from_bench(
        halfcost_tokens=s,
        naive_tokens=n,
        handoffs=rt.stats.handoffs,
        tool_cache_hits=rt.stats.tool_hits,
        tool_cache_misses=rt.stats.tool_puts,
        turns=turns,
    )
    prom = reg.write()
    return {
        "turns": turns,
        "naive_tokens": n,
        "runtime_tokens": s,
        "token_reduction": 1.0 - (s / n) if n else 0.0,
        "naive_usd": naive.usd,
        "runtime_usd": rt.stats.usd,
        "tool_cache_hits": rt.stats.tool_hits,
        "handoffs": rt.stats.handoffs,
        "metrics_file": str(prom),
    }
