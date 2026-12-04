"""Context handoff — reset chat growth before the quadratic burn wins."""

from __future__ import annotations

from pathlib import Path
from datetime import datetime, timezone


def should_handoff(session_tokens: int, threshold: int = 40_000) -> bool:
    """Return True when carrying the full session is more expensive than reset.

    Published break-even under ~80% cache hits is roughly 1.4–2.6 wake-ups
    after a handoff at ~90k. We default lower (40k) for the local bench so
    the effect is visible in short runs; tune for production.
    """
    return session_tokens >= threshold


def write_handoff(box_dir: Path, *, summary: str, next_actions: list[str]) -> Path:
    """Persist a compact handoff the next chat loads instead of full history."""
    box_dir = Path(box_dir)
    box_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = box_dir / f"HANDOFF-{ts}.md"
    actions = "\n".join(f"- {a}" for a in next_actions) or "- (none)"
    body = (
        f"# Handoff {ts}\n\n"
        f"## Summary\n{summary.strip()}\n\n"
        f"## Next actions\n{actions}\n"
    )
    path.write_text(body, encoding="utf-8")
    # Also refresh a stable pointer
    latest = box_dir / "HANDOFF-LATEST.md"
    latest.write_text(body, encoding="utf-8")
    return path
