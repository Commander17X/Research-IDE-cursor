"""Content-addressed tool-result cache for foreverbox disk."""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Any


class ToolResultCache:
    """Cache expensive tool outputs by (tool_name, args) digest.

    Compatible with a foreverbox: store under a durable path the guest
    can read across wake-ups. Hits return the digest string only — the
    model sees a short pointer unless it explicitly opens the blob.
    """

    def __init__(self, root: Path, ttl_s: int = 86_400) -> None:
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.ttl_s = ttl_s
        self.hits = 0
        self.misses = 0

    @staticmethod
    def key(tool: str, args: Any) -> str:
        payload = json.dumps({"tool": tool, "args": args}, sort_keys=True, default=str)
        return hashlib.sha256(payload.encode()).hexdigest()

    def _path(self, digest: str) -> Path:
        return self.root / f"{digest}.json"

    def get(self, tool: str, args: Any) -> dict | None:
        digest = self.key(tool, args)
        path = self._path(digest)
        if not path.exists():
            self.misses += 1
            return None
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            self.misses += 1
            return None
        if time.time() - data.get("ts", 0) > self.ttl_s:
            self.misses += 1
            return None
        self.hits += 1
        return data

    def put(self, tool: str, args: Any, result: str, *, meta: dict | None = None) -> str:
        digest = self.key(tool, args)
        blob = {
            "ts": time.time(),
            "tool": tool,
            "args": args,
            "result": result,
            "meta": meta or {},
            "digest": digest,
        }
        self._path(digest).write_text(json.dumps(blob, ensure_ascii=False), encoding="utf-8")
        return digest

    def pointer(self, digest: str, preview: str = "") -> str:
        """What the model should see on a cache hit — not the full blob."""
        preview = (preview or "")[:120].replace("\n", " ")
        return f"CACHE_HIT digest={digest[:16]}... preview={preview!r} (open cache/{digest}.json if needed)"

    @property
    def hit_rate(self) -> float:
        total = self.hits + self.misses
        return (self.hits / total) if total else 0.0
