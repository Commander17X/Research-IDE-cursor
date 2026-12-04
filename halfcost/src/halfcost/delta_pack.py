"""Differential Context Packing — send only what changed since last turn.

Industry default: re-serialize the entire chat + tool blobs every request.
Even with prefix caching, the *fresh* tail and any mutated prefix segments
are recomputed. Delta packing keeps a local turn ledger and emits:

  PREV_DIGEST=<sha>
  +ADDED lines / -REMOVED lines / =UNCHANGED count

The Heavy model reconstructs by reading foreverbox STATUS + applying the
delta, or trusting PREV_DIGEST when the ledger matches.

Shock claim: for long agent loops, delta size is O(change) while naive
context is O(history). Combined with disk pointers this is the second
derivative of the HalfCost curve.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:24]


@dataclass
class DeltaPack:
    prev_digest: str
    new_digest: str
    added: list[str]
    removed: list[str]
    unchanged_lines: int
    packed: str

    @property
    def packed_chars(self) -> int:
        return len(self.packed)

    @property
    def full_chars(self) -> int:
        return sum(len(x) + 1 for x in self.added) + sum(len(x) + 1 for x in self.removed)
        # note: informational only; real full is tracked by caller


class DeltaLedger:
    """Track last-sent session text and emit a compact delta."""

    def __init__(self) -> None:
        self._last: str = ""
        self._last_digest: str = _digest("")

    @property
    def last_digest(self) -> str:
        return self._last_digest

    def pack(self, session_text: str) -> DeltaPack:
        prev_digest = self._last_digest
        new_digest = _digest(session_text)
        old_lines = self._last.splitlines()
        new_lines = session_text.splitlines()

        # Simple LCS-free line diff: set-based for speed in harness
        old_set = set(old_lines)
        new_set = set(new_lines)
        added = [ln for ln in new_lines if ln not in old_set]
        removed = [ln for ln in old_lines if ln not in new_set]
        unchanged = len(old_set & new_set)

        if not self._last:
            packed = (
                f"DELTA full_replace digest={new_digest}\n"
                + "\n".join(new_lines[:40])
                + (f"\n... ({len(new_lines)} lines total)" if len(new_lines) > 40 else "")
            )
        elif not added and not removed:
            packed = f"DELTA noop prev={prev_digest} digest={new_digest} unchanged={unchanged}"
        else:
            parts = [
                f"DELTA prev={prev_digest} -> {new_digest}",
                f"unchanged_lines={unchanged} +{len(added)} -{len(removed)}",
            ]
            for ln in removed[:20]:
                parts.append(f"- {ln[:200]}")
            for ln in added[:40]:
                parts.append(f"+ {ln[:200]}")
            if len(added) > 40 or len(removed) > 20:
                parts.append("... truncated; READ foreverbox STATUS for full state")
            packed = "\n".join(parts)

        self._last = session_text
        self._last_digest = new_digest
        return DeltaPack(
            prev_digest=prev_digest,
            new_digest=new_digest,
            added=added,
            removed=removed,
            unchanged_lines=unchanged,
            packed=packed,
        )


def compression_ratio(full_chars: int, packed_chars: int) -> float:
    if full_chars <= 0:
        return 0.0
    return 1.0 - (packed_chars / full_chars)
