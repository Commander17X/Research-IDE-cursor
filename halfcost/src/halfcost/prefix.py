"""Stable prompt prefix packing for maximum Grok prompt-cache hits."""

from __future__ import annotations

from dataclasses import dataclass, field
import hashlib


@dataclass
class PrefixPacker:
    """Put immutable content first; volatile last.

    Grok caches from the *start* of the messages array. Anything that
    changes near the top busts the cache for the whole prefix.
    """

    system: str
    tools_schema: str = ""
    rules: str = ""
    soul: str = ""
    cache_key: str = "halfcost-default"

    _frozen: str = field(init=False, repr=False)

    def __post_init__(self) -> None:
        parts = [p for p in (self.system, self.soul, self.rules, self.tools_schema) if p]
        self._frozen = "\n\n".join(parts)

    @property
    def frozen_prefix(self) -> str:
        return self._frozen

    def prompt_cache_key(self, session_id: str) -> str:
        """Route sticky sessions to the same cache shard (xAI guidance)."""
        raw = f"{self.cache_key}:{session_id}"
        return hashlib.sha256(raw.encode()).hexdigest()[:32]

    def pack(self, *, session_pointer: str, user_turn: str) -> tuple[str, str]:
        """Return (stable_prefix, volatile_tail).

        Only `volatile_tail` should change every turn. `session_pointer`
        should be a short file path / STATUS digest, not the full state.
        """
        volatile = f"SESSION_POINTER:\n{session_pointer}\n\nUSER:\n{user_turn}"
        return self._frozen, volatile
