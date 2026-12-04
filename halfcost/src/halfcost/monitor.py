"""Narrow token-usage monitor for Grok sessions + HalfCost runs.

Reads real `usage.json` / `updates.jsonl` from ~/.grok/sessions and
HalfCost JSONL turn logs. Designed for live watching and proof reports.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from .pricing import GrokRates, estimate_cost_usd


# Grok persists cost as integer ticks. Empirically ~1e9 ticks ≈ $1 on
# grok-4.5-build in this environment; we also recompute from token rates.
TICKS_PER_USD = 1_000_000_000


@dataclass
class TurnUsage:
    turn: int
    input_tokens: int = 0
    cached_read_tokens: int = 0
    output_tokens: int = 0
    reasoning_tokens: int = 0
    total_tokens: int = 0
    model_calls: int = 0
    cost_usd_ticks: int = 0
    ended_at: str = ""

    @property
    def fresh_input(self) -> int:
        return max(0, self.input_tokens - self.cached_read_tokens)

    @property
    def cache_hit_rate(self) -> float:
        if self.input_tokens <= 0:
            return 0.0
        return self.cached_read_tokens / self.input_tokens

    @property
    def cost_usd_from_ticks(self) -> float:
        return self.cost_usd_ticks / TICKS_PER_USD

    def estimated_usd(self, rates: GrokRates | None = None) -> float:
        return estimate_cost_usd(
            fresh_input=self.fresh_input,
            cached_input=self.cached_read_tokens,
            output=self.output_tokens,
            rates=rates,
            total_context=self.input_tokens,
        )


@dataclass
class SessionUsage:
    session_id: str
    path: str
    input_tokens: int = 0
    cached_read_tokens: int = 0
    output_tokens: int = 0
    reasoning_tokens: int = 0
    total_tokens: int = 0
    model_calls: int = 0
    cost_usd_ticks: int = 0
    turn_count: int = 0
    primary_model: str = ""
    updated_at: str = ""
    turns: list[TurnUsage] = field(default_factory=list)

    @property
    def fresh_input(self) -> int:
        return max(0, self.input_tokens - self.cached_read_tokens)

    @property
    def cache_hit_rate(self) -> float:
        if self.input_tokens <= 0:
            return 0.0
        return self.cached_read_tokens / self.input_tokens

    @property
    def reread_share(self) -> float:
        """Fraction of total tokens that are cached re-reads (the foreverbox tax)."""
        if self.total_tokens <= 0:
            return 0.0
        return self.cached_read_tokens / self.total_tokens

    @property
    def cost_usd_from_ticks(self) -> float:
        return self.cost_usd_ticks / TICKS_PER_USD

    def estimated_usd(self, rates: GrokRates | None = None) -> float:
        return estimate_cost_usd(
            fresh_input=self.fresh_input,
            cached_input=self.cached_read_tokens,
            output=self.output_tokens,
            rates=rates,
            total_context=self.input_tokens,
        )

    def to_dict(self) -> dict:
        d = asdict(self)
        d["fresh_input"] = self.fresh_input
        d["cache_hit_rate"] = self.cache_hit_rate
        d["reread_share"] = self.reread_share
        d["cost_usd_from_ticks"] = self.cost_usd_from_ticks
        d["estimated_usd"] = self.estimated_usd()
        return d


@dataclass
class HalfCostProjection:
    """Project savings if HalfCost cut W×C by `reduction` on this session."""

    baseline_tokens: int
    baseline_usd: float
    projected_tokens: int
    projected_usd: float
    reduction: float
    reread_tokens_removed: int

    def to_dict(self) -> dict:
        return asdict(self)


class TokenMonitor:
    """Watch Grok session dirs and HalfCost JSONL logs."""

    def __init__(self, grok_home: Path | None = None) -> None:
        self.grok_home = Path(grok_home or Path.home() / ".grok")
        self.sessions_root = self.grok_home / "sessions"

    def find_session_dirs(self) -> list[Path]:
        """Find dirs that contain usage.json (Grok nests under workspace-encoded folders)."""
        if not self.sessions_root.exists():
            return []
        found: list[Path] = []
        for usage in self.sessions_root.rglob("usage.json"):
            # Skip locks / nested agent copies without real session id if needed
            parent = usage.parent
            if parent.name.endswith(".lock"):
                continue
            found.append(parent)
        return sorted(
            found,
            key=lambda p: (p / "usage.json").stat().st_mtime,
            reverse=True,
        )

    def resolve_session(self, session_id: str | None = None) -> Path | None:
        dirs = self.find_session_dirs()
        if session_id:
            for p in dirs:
                if session_id in p.name or p.name.endswith(session_id):
                    return p
                # usage.json may embed the id
                try:
                    raw = json.loads((p / "usage.json").read_text(encoding="utf-8"))
                    if raw.get("sessionId") == session_id:
                        return p
                except (OSError, json.JSONDecodeError):
                    pass
            return None
        return dirs[0] if dirs else None

    def load_usage(self, session_dir: Path) -> SessionUsage:
        path = Path(session_dir) / "usage.json"
        raw = json.loads(path.read_text(encoding="utf-8"))
        sess = raw.get("session") or {}
        turns: list[TurnUsage] = []
        for t in raw.get("turns") or []:
            turns.append(
                TurnUsage(
                    turn=int(t.get("turnNumber") or 0),
                    input_tokens=int(t.get("inputTokens") or 0),
                    cached_read_tokens=int(t.get("cachedReadTokens") or 0),
                    output_tokens=int(t.get("outputTokens") or 0),
                    reasoning_tokens=int(t.get("reasoningTokens") or 0),
                    total_tokens=int(t.get("totalTokens") or 0),
                    model_calls=int(t.get("modelCalls") or 0),
                    cost_usd_ticks=int(t.get("costUsdTicks") or 0),
                    ended_at=str(t.get("endedAt") or ""),
                )
            )
        return SessionUsage(
            session_id=str(raw.get("sessionId") or session_dir.name),
            path=str(path),
            input_tokens=int(sess.get("inputTokens") or 0),
            cached_read_tokens=int(sess.get("cachedReadTokens") or 0),
            output_tokens=int(sess.get("outputTokens") or 0),
            reasoning_tokens=int(sess.get("reasoningTokens") or 0),
            total_tokens=int(sess.get("totalTokens") or 0),
            model_calls=int(sess.get("modelCalls") or 0),
            cost_usd_ticks=int(sess.get("costUsdTicks") or 0),
            turn_count=int(sess.get("turnCount") or len(turns)),
            primary_model=str(sess.get("primaryModelId") or ""),
            updated_at=str(raw.get("updatedAt") or ""),
            turns=turns,
        )

    def project_halfcost(
        self,
        usage: SessionUsage,
        *,
        # Conservative: cut re-read volume by 90% (disk pointers), keep fresh+output
        reread_cut: float = 0.90,
    ) -> HalfCostProjection:
        kept_reread = int(usage.cached_read_tokens * (1.0 - reread_cut))
        projected_tokens = usage.fresh_input + kept_reread + usage.output_tokens
        baseline_usd = usage.estimated_usd()
        projected_usd = estimate_cost_usd(
            fresh_input=usage.fresh_input,
            cached_input=kept_reread,
            output=usage.output_tokens,
            rates=GrokRates(),
            total_context=usage.fresh_input + kept_reread,
        )
        reduction = 1.0 - (projected_tokens / usage.total_tokens) if usage.total_tokens else 0.0
        return HalfCostProjection(
            baseline_tokens=usage.total_tokens,
            baseline_usd=baseline_usd,
            projected_tokens=projected_tokens,
            projected_usd=projected_usd,
            reduction=reduction,
            reread_tokens_removed=usage.cached_read_tokens - kept_reread,
        )

    def format_report(self, usage: SessionUsage, *, project: bool = True) -> str:
        lines = [
            "=" * 68,
            "  HalfCost Token Monitor  (live Grok session)",
            "=" * 68,
            f"  session:          {usage.session_id}",
            f"  model:            {usage.primary_model or '-'}",
            f"  updated:          {usage.updated_at}",
            f"  turns:            {usage.turn_count}  (recorded detail: {len(usage.turns)})",
            f"  model calls:      {usage.model_calls}",
            "",
            "  TOKENS (narrow)",
            f"    total:          {_fmt(usage.total_tokens)}",
            f"    input:          {_fmt(usage.input_tokens)}",
            f"    fresh input:    {_fmt(usage.fresh_input)}",
            f"    cached re-read: {_fmt(usage.cached_read_tokens)}  ({usage.reread_share:.1%} of total)",
            f"    output:         {_fmt(usage.output_tokens)}",
            f"    reasoning:      {_fmt(usage.reasoning_tokens)}",
            f"    cache hit rate: {usage.cache_hit_rate:.1%} of input",
            "",
            "  COST",
            f"    ticks→USD:      ${usage.cost_usd_from_ticks:.4f}",
            f"    rate-model USD: ${usage.estimated_usd():.4f}",
            "",
        ]
        if usage.turns:
            lines.append("  PER-TURN DETAIL")
            lines.append(
                f"  {'#':>3}  {'total':>10}  {'fresh':>10}  {'cached':>10}  "
                f"{'out':>8}  {'hit%':>6}  {'$est':>8}"
            )
            for t in usage.turns:
                lines.append(
                    f"  {t.turn:3d}  {_fmt(t.total_tokens):>10}  {_fmt(t.fresh_input):>10}  "
                    f"{_fmt(t.cached_read_tokens):>10}  {_fmt(t.output_tokens):>8}  "
                    f"{t.cache_hit_rate:5.0%}  ${t.estimated_usd():7.4f}"
                )
            lines.append("")
        if project:
            proj = self.project_halfcost(usage)
            lines.extend(
                [
                    "  HALFCOST PROJECTION (cut 90% of re-reads via disk pointers)",
                    f"    baseline tokens:   {_fmt(proj.baseline_tokens)}",
                    f"    projected tokens:  {_fmt(proj.projected_tokens)}",
                    f"    token cut:         {proj.reduction:.1%}",
                    f"    baseline USD:      ${proj.baseline_usd:.4f}",
                    f"    projected USD:     ${proj.projected_usd:.4f}",
                    f"    re-reads removed:  {_fmt(proj.reread_tokens_removed)}",
                    "",
                ]
            )
        lines.append("=" * 68)
        return "\n".join(lines)

    def watch(
        self,
        session_id: str | None = None,
        *,
        interval_s: float = 2.0,
        max_seconds: float | None = None,
    ) -> Iterator[SessionUsage]:
        """Yield usage snapshots when totals change."""
        started = time.time()
        last_total = -1
        while True:
            path = self.resolve_session(session_id)
            if path is None:
                time.sleep(interval_s)
                if max_seconds is not None and time.time() - started >= max_seconds:
                    return
                continue
            usage = self.load_usage(path)
            if usage.total_tokens != last_total:
                last_total = usage.total_tokens
                yield usage
            if max_seconds is not None and time.time() - started >= max_seconds:
                return
            time.sleep(interval_s)


@dataclass
class TurnLogEntry:
    """One HalfCost/Naive engine turn written to JSONL for narrow monitoring."""

    ts: str
    engine: str
    turn: int
    fresh_input: int
    cached_input: int
    output: int
    session_tokens: int
    usd: float
    handoff: bool = False
    tool_cache_hit: bool = False
    note: str = ""

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False)


class TurnLogger:
    """Append-only JSONL turn logger for bench/proof/production runs.

    Pass ``reset=True`` (default) to truncate on open — used by benches.
    Pass ``reset=False`` to continue an existing production log.
    """

    def __init__(self, path: Path, *, reset: bool = True) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if reset:
            self.path.write_text("", encoding="utf-8")

    def log(self, entry: TurnLogEntry) -> None:
        with self.path.open("a", encoding="utf-8") as f:
            f.write(entry.to_json() + "\n")

    def read_all(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        out = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line:
                out.append(json.loads(line))
        return out

    def summary(self) -> dict[str, Any]:
        rows = self.read_all()
        if not rows:
            return {"turns": 0}
        fresh = sum(r["fresh_input"] for r in rows)
        cached = sum(r["cached_input"] for r in rows)
        output = sum(r["output"] for r in rows)
        usd = sum(r["usd"] for r in rows)
        return {
            "turns": len(rows),
            "fresh_input": fresh,
            "cached_input": cached,
            "output": output,
            "total_tokens": fresh + cached + output,
            "usd": usd,
            "handoffs": sum(1 for r in rows if r.get("handoff")),
            "tool_cache_hits": sum(1 for r in rows if r.get("tool_cache_hit")),
            "peak_session": max(r["session_tokens"] for r in rows),
            "path": str(self.path),
        }


def _fmt(n: int) -> str:
    if n >= 1_000_000:
        return f"{n / 1_000_000:.2f}M"
    if n >= 1_000:
        return f"{n / 1_000:.1f}k"
    return str(n)


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
