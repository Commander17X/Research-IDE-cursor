"""HalfCost metrics — Prometheus text exposition + JSON snapshot.

Writes `logs/metrics.prom` (and `.json` twin). Required series:
  reread_share, wake_kill_total, handoff_total,
  tool_cache_hit_rate, tokens_per_useful_wake
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


DEFAULT_PROM_NAME = "metrics.prom"


class MetricsWriter:
    """Minimal path-targeted Prometheus emitter (used by ProductionRuntime)."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.json_path = self.path.with_suffix(".json")

    def emit(self, values: dict[str, Any]) -> Path:
        ts = time.time()
        lines = [
            "# HELP halfcost_reread_share Fraction of tokens that are cached re-reads / cut by stack.",
            "# TYPE halfcost_reread_share gauge",
            f"halfcost_reread_share {float(values.get('reread_share', 0.0))}",
            "# HELP halfcost_wake_kill_total Heartbeats suppressed by Wake Gate.",
            "# TYPE halfcost_wake_kill_total counter",
            f"halfcost_wake_kill_total {int(values.get('wake_kill_total', 0))}",
            "# HELP halfcost_handoff_total Context handoffs performed.",
            "# TYPE halfcost_handoff_total counter",
            f"halfcost_handoff_total {int(values.get('handoff_total', 0))}",
            "# HELP halfcost_tool_cache_hit_rate Shared tool-cache hit rate.",
            "# TYPE halfcost_tool_cache_hit_rate gauge",
            f"halfcost_tool_cache_hit_rate {float(values.get('tool_cache_hit_rate', 0.0))}",
            "# HELP halfcost_tokens_per_useful_wake Tokens billed per useful Heavy wake.",
            "# TYPE halfcost_tokens_per_useful_wake gauge",
            f"halfcost_tokens_per_useful_wake {float(values.get('tokens_per_useful_wake', 0.0))}",
            f"# timestamp {ts}",
            "",
        ]
        self.path.write_text("\n".join(lines), encoding="utf-8")
        payload = {"ts": ts, **values}
        self.json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        return self.path


@dataclass
class MetricsSnapshot:
    reread_share: float = 0.0
    wake_kill_total: int = 0
    handoff_total: int = 0
    tool_cache_hit_rate: float = 0.0
    tokens_per_useful_wake: float = 0.0
    useful_wakes: int = 0
    total_tokens: int = 0
    tool_cache_hits: int = 0
    tool_cache_misses: int = 0
    extra: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        d = {
            "reread_share": self.reread_share,
            "wake_kill_total": self.wake_kill_total,
            "handoff_total": self.handoff_total,
            "tool_cache_hit_rate": self.tool_cache_hit_rate,
            "tokens_per_useful_wake": self.tokens_per_useful_wake,
            "useful_wakes": self.useful_wakes,
            "total_tokens": self.total_tokens,
            "tool_cache_hits": self.tool_cache_hits,
            "tool_cache_misses": self.tool_cache_misses,
        }
        d.update(self.extra)
        return d


class MetricsRegistry:
    """Accumulate gauges/counters under a logs dir; write metrics.prom."""

    def __init__(self, logs_dir: Path) -> None:
        self.logs_dir = Path(logs_dir)
        self.logs_dir.mkdir(parents=True, exist_ok=True)
        self.prom_path = self.logs_dir / DEFAULT_PROM_NAME
        self._writer = MetricsWriter(self.prom_path)
        self._snap = MetricsSnapshot()

    @property
    def snapshot(self) -> MetricsSnapshot:
        return self._snap

    def update(
        self,
        *,
        reread_share: float | None = None,
        wake_kill_total: int | None = None,
        handoff_total: int | None = None,
        tool_cache_hits: int | None = None,
        tool_cache_misses: int | None = None,
        useful_wakes: int | None = None,
        total_tokens: int | None = None,
        **extra: Any,
    ) -> MetricsSnapshot:
        s = self._snap
        if reread_share is not None:
            s.reread_share = float(reread_share)
        if wake_kill_total is not None:
            s.wake_kill_total = int(wake_kill_total)
        if handoff_total is not None:
            s.handoff_total = int(handoff_total)
        if tool_cache_hits is not None:
            s.tool_cache_hits = int(tool_cache_hits)
        if tool_cache_misses is not None:
            s.tool_cache_misses = int(tool_cache_misses)
        if useful_wakes is not None:
            s.useful_wakes = int(useful_wakes)
        if total_tokens is not None:
            s.total_tokens = int(total_tokens)
        hits = s.tool_cache_hits
        misses = s.tool_cache_misses
        total_lookups = hits + misses
        s.tool_cache_hit_rate = (hits / total_lookups) if total_lookups else 0.0
        s.tokens_per_useful_wake = (
            (s.total_tokens / s.useful_wakes) if s.useful_wakes else 0.0
        )
        if extra:
            s.extra.update(extra)
        return s

    def from_shock_report(self, report: Any) -> MetricsSnapshot:
        hits = int(getattr(report, "tool_cache_hits", 0) or 0)
        useful = int(getattr(report, "useful_wakes", 0) or 0)
        shock_tokens = int(getattr(report, "shock_tokens", 0) or 0)
        naive_tokens = int(getattr(report, "naive_tokens", 0) or 0)
        reread = 0.0
        if naive_tokens > 0:
            reread = max(0.0, min(1.0, 1.0 - (shock_tokens / naive_tokens)))
        misses = max(0, useful - hits) if useful else 0
        stats = getattr(report, "stats", None)
        if stats is not None:
            misses = int(getattr(stats, "tool_cache_misses", misses) or misses)
        return self.update(
            reread_share=reread,
            wake_kill_total=int(getattr(report, "empty_wakes_killed", 0) or 0),
            handoff_total=int(getattr(report, "handoffs", 0) or 0),
            tool_cache_hits=hits,
            tool_cache_misses=misses,
            useful_wakes=useful,
            total_tokens=shock_tokens,
            token_reduction=float(getattr(report, "token_reduction", 0.0) or 0.0),
            source="shock",
        )

    def from_bench(
        self,
        *,
        halfcost_tokens: int,
        naive_tokens: int,
        handoffs: int,
        tool_cache_hits: int,
        tool_cache_misses: int,
        turns: int,
    ) -> MetricsSnapshot:
        reread = 0.0
        if naive_tokens > 0:
            reread = max(0.0, min(1.0, 1.0 - (halfcost_tokens / naive_tokens)))
        return self.update(
            reread_share=reread,
            wake_kill_total=0,
            handoff_total=handoffs,
            tool_cache_hits=tool_cache_hits,
            tool_cache_misses=tool_cache_misses,
            useful_wakes=turns,
            total_tokens=halfcost_tokens,
            source="bench",
        )

    def write(self, snap: MetricsSnapshot | None = None) -> Path:
        s = snap or self._snap
        return self._writer.emit(s.to_dict())


def emit_metrics(logs_dir: Path, **kwargs: Any) -> Path:
    reg = MetricsRegistry(logs_dir)
    reg.update(**kwargs)
    return reg.write()
