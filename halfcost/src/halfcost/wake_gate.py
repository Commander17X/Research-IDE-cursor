"""Wake Gate — cut W (wake-ups) before the Heavy model ever runs.

Industry default: every heartbeat / cron / bot ping wakes a full agent with
full context. Wake Gate keeps a *local* cheap classifier (rules or tiny local
LLM) that only promotes work when a foreverbox actually has new signal.

Shock claim: most foreverbox fleets pay for wake-ups that discover "nothing
to do". Cutting empty wakes is multiplicative with context cuts (W×C).
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any, Callable


@dataclass
class WakeSignal:
    source: str
    kind: str  # "file_change" | "queue_item" | "user" | "cron" | "heartbeat"
    path: str = ""
    payload: dict[str, Any] = field(default_factory=dict)
    ts: float = field(default_factory=time.time)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class WakeDecision:
    wake_heavy: bool
    reason: str
    signals: list[WakeSignal] = field(default_factory=list)
    estimated_tokens_if_woken: int = 0

    def to_dict(self) -> dict:
        d = asdict(self)
        d["signals"] = [s.to_dict() for s in self.signals]
        return d


class WakeGate:
    """Local gate in front of Heavy (Grok cloud / big local model).

    Rules (default, no API):
      - heartbeats alone NEVER wake Heavy
      - user / queue_item always wake
      - file_change wakes only if path is under watched roots and mtime is new
    """

    def __init__(
        self,
        state_path: Path,
        *,
        watched_roots: list[Path] | None = None,
        heavy_context_estimate: int = 80_000,
    ) -> None:
        self.state_path = Path(state_path)
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        self.watched_roots = [Path(p) for p in (watched_roots or [])]
        self.heavy_context_estimate = heavy_context_estimate
        self._last_mtimes: dict[str, float] = {}
        self._load()

    def _load(self) -> None:
        if self.state_path.exists():
            try:
                data = json.loads(self.state_path.read_text(encoding="utf-8"))
                self._last_mtimes = {k: float(v) for k, v in data.get("mtimes", {}).items()}
            except (OSError, json.JSONDecodeError, ValueError):
                self._last_mtimes = {}

    def _save(self) -> None:
        self.state_path.write_text(
            json.dumps({"mtimes": self._last_mtimes, "ts": time.time()}, indent=2),
            encoding="utf-8",
        )

    def scan_filesystem(self) -> list[WakeSignal]:
        signals: list[WakeSignal] = []
        for root in self.watched_roots:
            if not root.exists():
                continue
            for path in root.rglob("*"):
                if not path.is_file():
                    continue
                key = str(path)
                mtime = path.stat().st_mtime
                prev = self._last_mtimes.get(key)
                if prev is None:
                    self._last_mtimes[key] = mtime
                    continue
                if mtime > prev:
                    signals.append(
                        WakeSignal(
                            source="fs",
                            kind="file_change",
                            path=key,
                            payload={"mtime": mtime, "prev": prev},
                        )
                    )
                    self._last_mtimes[key] = mtime
        if signals:
            self._save()
        return signals

    def decide(self, signals: list[WakeSignal]) -> WakeDecision:
        if not signals:
            return WakeDecision(
                wake_heavy=False,
                reason="no signals",
                estimated_tokens_if_woken=self.heavy_context_estimate,
            )
        kinds = {s.kind for s in signals}
        if kinds <= {"heartbeat"}:
            return WakeDecision(
                wake_heavy=False,
                reason="heartbeat-only (suppressed)",
                signals=signals,
                estimated_tokens_if_woken=self.heavy_context_estimate,
            )
        if "user" in kinds or "queue_item" in kinds or "file_change" in kinds:
            return WakeDecision(
                wake_heavy=True,
                reason=f"actionable kinds={sorted(kinds)}",
                signals=signals,
                estimated_tokens_if_woken=self.heavy_context_estimate,
            )
        return WakeDecision(
            wake_heavy=False,
            reason=f"unhandled kinds={sorted(kinds)}",
            signals=signals,
            estimated_tokens_if_woken=self.heavy_context_estimate,
        )

    def poll(self, extra: list[WakeSignal] | None = None) -> WakeDecision:
        signals = self.scan_filesystem()
        if extra:
            signals.extend(extra)
        return self.decide(signals)


def simulate_fleet_savings(
    *,
    wakeups_per_day: int,
    empty_wake_fraction: float,
    tokens_per_wake: int,
) -> dict:
    """Show industry shock math: empty wakes dominate fleet burn."""
    empty = int(wakeups_per_day * empty_wake_fraction)
    useful = wakeups_per_day - empty
    tokens_before = wakeups_per_day * tokens_per_wake
    tokens_after = useful * tokens_per_wake  # gate kills empty
    return {
        "wakeups_per_day": wakeups_per_day,
        "empty_wake_fraction": empty_wake_fraction,
        "empty_wakes_killed": empty,
        "tokens_before": tokens_before,
        "tokens_after_gate": tokens_after,
        "w_reduction": 1.0 - (tokens_after / tokens_before) if tokens_before else 0.0,
    }
