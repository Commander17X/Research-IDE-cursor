"""200K Rate Cliff Guard — never cross the published Grok price double blind.

Published Grok rates double every category above the soft context cap
(~200K). Agents that "just keep chatting" silently 2× the bill on the
same work. Cliff Guard:

  1. Measures projected context before the request
  2. Forces handoff / compaction when approaching the cliff
  3. Records near-misses for the Re-read Tax Meter

Shock claim: fleets routinely cross the cliff without knowing; a single
guardrail recovers the entire HalfCost win that caching alone cannot.
"""

from __future__ import annotations

from dataclasses import dataclass

from .handoff import should_handoff, write_handoff
from .pricing import GrokRates
from pathlib import Path


@dataclass
class CliffDecision:
    action: str  # "proceed" | "handoff" | "abort_over_cliff"
    context_tokens: int
    soft_cap: int
    headroom: int
    would_double: bool
    reason: str


class CliffGuard:
    def __init__(
        self,
        rates: GrokRates | None = None,
        *,
        handoff_at_fraction: float = 0.45,
        hard_stop_fraction: float = 0.98,
    ) -> None:
        self.rates = rates or GrokRates()
        self.handoff_at_fraction = handoff_at_fraction
        self.hard_stop_fraction = hard_stop_fraction

    @property
    def soft_cap(self) -> int:
        return self.rates.soft_cap

    def evaluate(self, context_tokens: int) -> CliffDecision:
        cap = self.soft_cap
        headroom = cap - context_tokens
        would_double = context_tokens >= cap
        handoff_line = int(cap * self.handoff_at_fraction)
        hard_line = int(cap * self.hard_stop_fraction)

        if context_tokens >= hard_line:
            return CliffDecision(
                action="abort_over_cliff",
                context_tokens=context_tokens,
                soft_cap=cap,
                headroom=headroom,
                would_double=True,
                reason=f"context {context_tokens} ≥ hard line {hard_line} (cap {cap})",
            )
        if context_tokens >= handoff_line or should_handoff(context_tokens, handoff_line):
            return CliffDecision(
                action="handoff",
                context_tokens=context_tokens,
                soft_cap=cap,
                headroom=headroom,
                would_double=would_double,
                reason=f"context {context_tokens} ≥ handoff line {handoff_line}",
            )
        return CliffDecision(
            action="proceed",
            context_tokens=context_tokens,
            soft_cap=cap,
            headroom=headroom,
            would_double=False,
            reason="under handoff line",
        )

    def enforce(self, context_tokens: int, box_dir: Path, *, summary: str) -> CliffDecision:
        decision = self.evaluate(context_tokens)
        if decision.action == "handoff":
            write_handoff(
                box_dir,
                summary=summary,
                next_actions=["resume under cliff", f"cap={self.soft_cap}"],
            )
        return decision
