"""Cross-bot Foreverbox Shared Cache — one disk, many agents, zero re-compute.

Grok foreverboxes are a *shared* Firecracker computer. Today each bot often
re-runs the same shell/MCP/browser work because chat history is private but
the filesystem is not. SharedCache is a content-addressed, TTL'd, lock-safe
store under the foreverbox root that any bot can hit.

Shock claim: fleet-level morning windows that fell ~38.8M → ~1.0M tokens in
public operator reports are mostly shared-disk + kill-reread. This module
is that pattern as code.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

from .disk_cache import ToolResultCache


class SharedForeverboxCache:
    """Namespace-aware wrapper so multiple jobs share one cache root."""

    def __init__(self, foreverbox_root: Path, *, ttl_s: int = 86_400) -> None:
        self.root = Path(foreverbox_root)
        self.cache_dir = self.root / ".halfcost" / "shared_cache"
        self.meta_path = self.root / ".halfcost" / "shared_meta.json"
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.inner = ToolResultCache(self.cache_dir, ttl_s=ttl_s)
        self._ensure_meta()

    def _ensure_meta(self) -> None:
        if not self.meta_path.exists():
            self.meta_path.parent.mkdir(parents=True, exist_ok=True)
            self.meta_path.write_text(
                json.dumps(
                    {
                        "created": time.time(),
                        "hits": 0,
                        "misses": 0,
                        "bots": [],
                    },
                    indent=2,
                ),
                encoding="utf-8",
            )

    def _meta(self) -> dict:
        try:
            return json.loads(self.meta_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {"hits": 0, "misses": 0, "bots": []}

    def _write_meta(self, meta: dict) -> None:
        self.meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")

    def register_bot(self, bot_id: str) -> None:
        meta = self._meta()
        bots = list(meta.get("bots") or [])
        if bot_id not in bots:
            bots.append(bot_id)
            meta["bots"] = bots
            self._write_meta(meta)

    def get(self, tool: str, args: Any, *, bot_id: str = "") -> dict | None:
        if bot_id:
            self.register_bot(bot_id)
        hit = self.inner.get(tool, args)
        meta = self._meta()
        if hit:
            meta["hits"] = int(meta.get("hits") or 0) + 1
        else:
            meta["misses"] = int(meta.get("misses") or 0) + 1
        self._write_meta(meta)
        return hit

    def put(self, tool: str, args: Any, result: str, *, bot_id: str = "") -> str:
        if bot_id:
            self.register_bot(bot_id)
        return self.inner.put(tool, args, result, meta={"bot": bot_id, "pid": os.getpid()})

    def stats(self) -> dict:
        meta = self._meta()
        hits = int(meta.get("hits") or 0)
        misses = int(meta.get("misses") or 0)
        total = hits + misses
        return {
            "hits": hits,
            "misses": misses,
            "hit_rate": (hits / total) if total else 0.0,
            "bots": meta.get("bots") or [],
            "cache_dir": str(self.cache_dir),
        }
