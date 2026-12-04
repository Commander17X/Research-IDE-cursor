"""Foreverbox filesystem state — source of truth outside the chat."""

from __future__ import annotations

import json
from pathlib import Path
from datetime import datetime, timezone


class ForeverBoxState:
    """Simulates the persistent shared computer Grok Bot bots all share.

    On a real foreverbox this is `/workspace/...`. Locally it is `box_state/`.
    Chat only holds a pointer to STATUS.md; large outputs live on disk.
    """

    def __init__(self, root: Path, job: str = "default") -> None:
        self.root = Path(root) / job
        self.root.mkdir(parents=True, exist_ok=True)
        self.status_path = self.root / "STATUS.md"
        self.artifacts = self.root / "artifacts"
        self.artifacts.mkdir(exist_ok=True)
        if not self.status_path.exists():
            self.write_status("idle", note="fresh foreverbox job")

    def write_status(self, phase: str, *, note: str = "", extra: dict | None = None) -> str:
        ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        lines = [
            f"# STATUS",
            f"",
            f"- updated: {ts}",
            f"- phase: {phase}",
            f"- note: {note}",
        ]
        if extra:
            lines.append(f"- extra: `{json.dumps(extra, sort_keys=True)}`")
        body = "\n".join(lines) + "\n"
        self.status_path.write_text(body, encoding="utf-8")
        return body

    def status_pointer(self) -> str:
        """Short pointer the model sees every turn instead of full history."""
        text = self.status_path.read_text(encoding="utf-8") if self.status_path.exists() else ""
        # Keep pointer tiny: path + first phase line
        phase = "unknown"
        for line in text.splitlines():
            if line.startswith("- phase:"):
                phase = line.split(":", 1)[1].strip()
                break
        return f"READ {self.status_path.as_posix()} (phase={phase})"

    def save_artifact(self, name: str, content: str) -> Path:
        path = self.artifacts / name
        path.write_text(content, encoding="utf-8")
        return path

    def one_line_report(self, artifact: Path, summary: str) -> str:
        return f"WROTE {artifact.as_posix()} :: {summary[:160]}"
