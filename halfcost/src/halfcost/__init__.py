"""HalfCost foreverbox library — cut W×C agent token burn for Grok / xAI."""

from .pricing import GrokRates, estimate_cost_usd, tokens_from_text
from .prefix import PrefixPacker
from .disk_cache import ToolResultCache
from .foreverbox import ForeverBoxState
from .handoff import should_handoff, write_handoff
from .engine import NaiveEngine, HalfCostEngine, RunStats
from .monitor import TokenMonitor, TurnLogger, TurnUsage
from .shared_cache import SharedForeverboxCache
from .wake_gate import WakeGate, WakeSignal, WakeDecision
from .delta_pack import DeltaLedger, DeltaPack
from .cliff import CliffGuard, CliffDecision
from .runtime import ProductionRuntime, PreparedTurn, RuntimeStats
from .xai_adapter import XAIAdapter, parse_usage, sticky_prompt_cache_key

__all__ = [
    "GrokRates",
    "estimate_cost_usd",
    "tokens_from_text",
    "PrefixPacker",
    "ToolResultCache",
    "ForeverBoxState",
    "should_handoff",
    "write_handoff",
    "NaiveEngine",
    "HalfCostEngine",
    "RunStats",
    "TokenMonitor",
    "TurnLogger",
    "TurnUsage",
    "SharedForeverboxCache",
    "WakeGate",
    "WakeSignal",
    "WakeDecision",
    "DeltaLedger",
    "DeltaPack",
    "CliffGuard",
    "CliffDecision",
    "ProductionRuntime",
    "PreparedTurn",
    "RuntimeStats",
    "XAIAdapter",
    "parse_usage",
    "sticky_prompt_cache_key",
]

__version__ = "0.3.0"
