"""Grok-class pricing math and token estimators."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class GrokRates:
    """Approximate public Grok 4.6-class rates (USD per million tokens).

    Cached input is the foreverbox re-read discount. Above soft_cap the
    published card doubles every category — treat as a hard cliff.
    """

    input_per_m: float = 2.0
    cached_input_per_m: float = 0.50  # 0.25× of 2.0
    output_per_m: float = 6.0
    soft_cap: int = 200_000

    @property
    def cache_ratio(self) -> float:
        return self.cached_input_per_m / self.input_per_m


def tokens_from_text(text: str) -> int:
    """Fast local estimator (~chars/4). Good enough for harness benches."""
    if not text:
        return 0
    return max(1, (len(text) + 3) // 4)


def estimate_cost_usd(
    *,
    fresh_input: int,
    cached_input: int,
    output: int,
    rates: GrokRates | None = None,
    total_context: int | None = None,
) -> float:
    """Bill one request. If total_context crosses soft_cap, apply 2× multiplier."""
    rates = rates or GrokRates()
    mult = 2.0 if (total_context or 0) >= rates.soft_cap else 1.0
    return (
        (fresh_input / 1_000_000) * rates.input_per_m
        + (cached_input / 1_000_000) * rates.cached_input_per_m
        + (output / 1_000_000) * rates.output_per_m
    ) * mult


def quadratic_session_tokens(turns: int, start: int, growth: int) -> int:
    """Sum of arithmetic series: start + (start+g) + ... for `turns` terms."""
    # S = n/2 * (2a + (n-1)d)
    return turns * (2 * start + (turns - 1) * growth) // 2
