"""OpenAI-compatible xAI (api.x.ai) client helpers for HalfCost production.

Sticky ``prompt_cache_key``, cached-token parsing for Responses + Chat APIs,
TurnLogger recording, and dry-run when ``XAI_API_KEY`` is absent.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any

from .monitor import TurnLogEntry, TurnLogger, TurnUsage, now_iso
from .pricing import tokens_from_text
from .prefix import PrefixPacker

DEFAULT_BASE_URL = "https://api.x.ai/v1"
DEFAULT_MODEL = "grok-4"


@dataclass
class ParsedUsage:
    """Normalized usage from Responses or Chat Completions."""

    input_tokens: int = 0
    cached_tokens: int = 0
    output_tokens: int = 0
    reasoning_tokens: int = 0
    total_tokens: int = 0
    raw: dict[str, Any] = field(default_factory=dict)

    def to_turn_usage(self, turn: int) -> TurnUsage:
        return TurnUsage(
            turn=turn,
            input_tokens=self.input_tokens,
            cached_read_tokens=self.cached_tokens,
            output_tokens=self.output_tokens,
            reasoning_tokens=self.reasoning_tokens,
            total_tokens=self.total_tokens or (
                self.input_tokens + self.output_tokens + self.reasoning_tokens
            ),
            model_calls=1,
            ended_at=now_iso(),
        )


def parse_usage(payload: dict[str, Any] | None) -> ParsedUsage:
    """Parse ``usage`` from Responses or Chat Completions JSON.

    Responses: ``usage.input_tokens_details.cached_tokens``
    Chat:      ``usage.prompt_tokens_details.cached_tokens``
    """
    if not payload:
        return ParsedUsage()
    usage = payload.get("usage") if "usage" in payload else payload
    if not isinstance(usage, dict):
        return ParsedUsage()

    input_tokens = int(
        usage.get("input_tokens")
        or usage.get("prompt_tokens")
        or 0
    )
    output_tokens = int(
        usage.get("output_tokens")
        or usage.get("completion_tokens")
        or 0
    )
    total_tokens = int(usage.get("total_tokens") or 0)

    cached = 0
    details = usage.get("input_tokens_details")
    if isinstance(details, dict) and details.get("cached_tokens") is not None:
        cached = int(details["cached_tokens"])
    else:
        pdetails = usage.get("prompt_tokens_details")
        if isinstance(pdetails, dict) and pdetails.get("cached_tokens") is not None:
            cached = int(pdetails["cached_tokens"])

    reasoning = 0
    out_details = usage.get("output_tokens_details") or usage.get(
        "completion_tokens_details"
    )
    if isinstance(out_details, dict) and out_details.get("reasoning_tokens") is not None:
        reasoning = int(out_details["reasoning_tokens"])

    if not total_tokens:
        total_tokens = input_tokens + output_tokens + reasoning

    return ParsedUsage(
        input_tokens=input_tokens,
        cached_tokens=cached,
        output_tokens=output_tokens,
        reasoning_tokens=reasoning,
        total_tokens=total_tokens,
        raw=dict(usage),
    )


def sticky_prompt_cache_key(packer: PrefixPacker, session_id: str) -> str:
    """Stable cache shard key for the session (xAI ``prompt_cache_key``)."""
    return packer.prompt_cache_key(session_id)


def record_turn_usage(
    logger: TurnLogger,
    usage: TurnUsage,
    *,
    engine: str = "xai",
    usd: float = 0.0,
    handoff: bool = False,
    tool_cache_hit: bool = False,
    note: str = "",
) -> None:
    """Map ``TurnUsage`` into a ``TurnLogEntry`` and append to the logger."""
    logger.log(
        TurnLogEntry(
            ts=usage.ended_at or now_iso(),
            engine=engine,
            turn=usage.turn,
            fresh_input=usage.fresh_input,
            cached_input=usage.cached_read_tokens,
            output=usage.output_tokens,
            session_tokens=usage.input_tokens,
            usd=usd,
            handoff=handoff,
            tool_cache_hit=tool_cache_hit,
            note=note or f"reasoning={usage.reasoning_tokens}",
        )
    )


class XAIAdapter:
    """Thin OpenAI-compatible client for api.x.ai with HalfCost wiring.

    When ``XAI_API_KEY`` (or constructor ``api_key``) is missing, runs in
    dry-run mode and simulates usage via ``tokens_from_text``.
    """

    def __init__(
        self,
        *,
        api_key: str | None = None,
        base_url: str = DEFAULT_BASE_URL,
        model: str = DEFAULT_MODEL,
        packer: PrefixPacker | None = None,
        session_id: str = "default",
        logger: TurnLogger | None = None,
        timeout_s: float = 120.0,
    ) -> None:
        env_key = (api_key if api_key is not None else os.environ.get("XAI_API_KEY", "")).strip()
        self.api_key = env_key
        self.dry_run = not bool(self.api_key)
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.packer = packer or PrefixPacker(system="You are Grok on a foreverbox.")
        self.session_id = session_id
        self.logger = logger
        self.timeout_s = timeout_s
        self._turn = 0

    @property
    def prompt_cache_key(self) -> str:
        return sticky_prompt_cache_key(self.packer, self.session_id)

    def _headers(self) -> dict[str, str]:
        return {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
            "x-grok-conv-id": self.prompt_cache_key,
        }

    def _post_json(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        url = f"{self.base_url}{path}"
        data = json.dumps(body).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=data,
            headers=self._headers(),
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"xAI HTTP {e.code}: {detail[:500]}") from e

    def _simulate(
        self,
        messages: list[dict[str, Any]],
        *,
        prefix_hit_rate: float = 0.90,
    ) -> dict[str, Any]:
        """Dry-run response shaped like Chat Completions usage."""
        blob = json.dumps(messages, ensure_ascii=False)
        input_tokens = tokens_from_text(blob)
        # Sticky prefix → most of input treated as cached after turn 0
        if self._turn == 0:
            cached = 0
        else:
            cached = int(input_tokens * prefix_hit_rate)
        output_text = f"[dry-run] ack turn={self._turn} cache_key={self.prompt_cache_key[:12]}"
        output_tokens = tokens_from_text(output_text)
        return {
            "id": f"dryrun-{self._turn}",
            "model": self.model,
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": output_text},
                    "finish_reason": "stop",
                }
            ],
            "output_text": output_text,
            "usage": {
                "prompt_tokens": input_tokens,
                "completion_tokens": output_tokens,
                "total_tokens": input_tokens + output_tokens,
                "prompt_tokens_details": {"cached_tokens": cached},
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "input_tokens_details": {"cached_tokens": cached},
            },
            "dry_run": True,
        }

    def _record(self, parsed: ParsedUsage, *, note: str = "") -> TurnUsage:
        usage = parsed.to_turn_usage(self._turn)
        if self.logger is not None:
            record_turn_usage(self.logger, usage, engine="xai-dry" if self.dry_run else "xai", note=note)
        self._turn += 1
        return usage

    def chat(
        self,
        messages: list[dict[str, Any]],
        *,
        extra_body: dict[str, Any] | None = None,
    ) -> tuple[dict[str, Any], TurnUsage]:
        """Chat Completions with sticky ``prompt_cache_key``."""
        body: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "prompt_cache_key": self.prompt_cache_key,
        }
        if extra_body:
            body.update(extra_body)

        if self.dry_run:
            raw = self._simulate(messages)
        else:
            # xAI accepts prompt_cache_key on body; also mirror via header
            raw = self._post_json("/chat/completions", body)

        parsed = parse_usage(raw)
        usage = self._record(parsed, note="chat")
        return raw, usage

    def responses(
        self,
        input_items: list[dict[str, Any]] | str,
        *,
        extra_body: dict[str, Any] | None = None,
    ) -> tuple[dict[str, Any], TurnUsage]:
        """Responses API with sticky ``prompt_cache_key``."""
        body: dict[str, Any] = {
            "model": self.model,
            "input": input_items,
            "prompt_cache_key": self.prompt_cache_key,
        }
        if extra_body:
            body.update(extra_body)

        if self.dry_run:
            if isinstance(input_items, str):
                msgs = [{"role": "user", "content": input_items}]
            else:
                msgs = input_items
            raw = self._simulate(msgs)
            # Shape like Responses usage field names for callers
            u = raw["usage"]
            raw["usage"] = {
                "input_tokens": u["input_tokens"],
                "output_tokens": u["output_tokens"],
                "total_tokens": u["total_tokens"],
                "input_tokens_details": {"cached_tokens": u["input_tokens_details"]["cached_tokens"]},
            }
        else:
            raw = self._post_json("/responses", body)

        parsed = parse_usage(raw)
        usage = self._record(parsed, note="responses")
        return raw, usage
