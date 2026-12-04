"""Patch the local Grok CLI environment with HalfCost machinery.

Installs:
  - ~/.grok/skills/halfcost/SKILL.md  (agent instructions)
  - ~/.grok/bin/halfcost.cmd          (CLI wrapper on PATH via grok bin)
  - ~/.grok/halfcost-statusline.ps1   (statusline script)
  - updates ~/.grok/config.toml       [ui.status_line] for cost+context
  - appends HalfCost rule to ~/Agents.md when present
"""

from __future__ import annotations

import re
from pathlib import Path


SKILL_MD = """---
name: halfcost
description: >
  Cut Grok foreverbox / Space token burn by externalizing state to disk,
  using sticky prompt_cache_key, tool-result cache pointers, and chat handoff.
  Use when the user mentions halfcost, token cost, foreverbox cost, cache burn,
  W×C, or runs /halfcost.
---

# HalfCost foreverbox rules

Apply these on every multi-step foreverbox / long agent job:

1. **Disk is source of truth.** Write bulky tool output to `box_state/<job>/artifacts/`.
   Put only a one-line pointer in chat (`WROTE path :: summary` or `READ STATUS.md`).
2. **Stable prefix.** Keep system / tools / rules / SOUL unchanged across turns.
   Put volatile user task last. Prefer a sticky `prompt_cache_key` / conv id.
3. **Tool-result cache.** Before re-running identical shell/MCP work, check
   `cache/<sha256>.json`. On hit, return the digest pointer, do not re-paste the blob.
4. **Handoff.** When session context crosses ~40k–90k tokens, write
   `HANDOFF-LATEST.md` and start a fresh chat that only reads the handoff + STATUS.
5. **Prefer scripts over Computer Use** for repeatable browser/API work.
6. **Monitor.** Run `halfcost monitor` / `halfcost watch` to see re-read share.
   Target: cut product `W × C` (wake-ups × context), not only chase cache hits.

## CLI

```
halfcost status
halfcost monitor [session_id]
halfcost watch [--seconds 30]
halfcost bench 40 -v
halfcost prove
```

Harness root: `C:\\\\Users\\\\jaimy\\\\halfcost-harness`
"""


STATUSLINE_PS1 = r"""# HalfCost statusline for Grok Build
# Reads stdin JSON from Grok; prints a narrow token/cost row.
param()
$ErrorActionPreference = 'SilentlyContinue'
$raw = [Console]::In.ReadToEnd()
if (-not $raw) { exit 0 }
try { $j = $raw | ConvertFrom-Json } catch { exit 0 }

$cost = $j.cost.total_cost_usd
$ctx = $j.context_window.used_percentage
$model = $j.model.display_name
$sid = $j.session_id

$costTxt = if ($null -ne $cost) { ('$' + ('{0:N3}' -f [double]$cost)) } else { 'n/a' }
$ctxTxt = if ($null -ne $ctx) { '{0:N0}%' -f [double]$ctx } else { '?%' }
$modelTxt = if ($model) { $model } else { 'model?' }

# Prefer live HalfCost projection from latest session usage when available
$proj = ''
$usagePath = Join-Path $env:USERPROFILE ".grok\sessions"
if (Test-Path $usagePath) {
  $uFile = Get-ChildItem $usagePath -Recurse -Filter 'usage.json' -ErrorAction SilentlyContinue |
    Sort-Object LastWriteTime -Descending |
    Select-Object -First 1
  if ($uFile) {
    try {
      $uj = Get-Content $uFile.FullName -Raw | ConvertFrom-Json
      $total = [int64]$uj.session.totalTokens
      $cached = [int64]$uj.session.cachedReadTokens
      if ($total -gt 0) {
        $reread = [math]::Round(100.0 * $cached / $total)
        $proj = " reread=${reread}%"
      }
    } catch {}
  }
}

Write-Output ("HC {0} ctx={1} cost={2}{3}" -f $modelTxt, $ctxTxt, $costTxt, $proj)
"""


WRAPPER_CMD = r"""@echo off
REM HalfCost CLI wrapper — installed by halfcost patch-grok
set "HC_ROOT=C:\Users\jaimy\halfcost-harness"
set "PYTHONPATH=%HC_ROOT%\src;%PYTHONPATH%"
python -m halfcost.cli %*
"""


AGENTS_SNIPPET = """
## HalfCost foreverbox (token cost)
- Prefer disk pointers over pasting tool blobs into chat; STATUS.md is source of truth.
- Use `halfcost monitor` / `halfcost prove` when measuring Grok Space / foreverbox burn.
- Sticky prompt prefixes + tool-result cache under halfcost-harness/cache/; handoff when context grows.
"""


def _upsert_status_line(config_path: Path) -> str:
    text = config_path.read_text(encoding="utf-8") if config_path.exists() else ""
    block = (
        "\n[ui.status_line]\n"
        'type = "command"\n'
        'command = "~/.grok/halfcost-statusline.ps1"\n'
        "refresh_interval = 5\n"
    )
    if "[ui.status_line]" in text:
        # Replace existing status_line table
        text = re.sub(
            r"\n\[ui\.status_line\][^\[]*",
            block,
            text,
            count=1,
            flags=re.DOTALL,
        )
        action = "replaced"
    else:
        # Prefer appending under [ui] area; otherwise append file
        if "[ui]" in text:
            text = text.rstrip() + "\n" + block
        else:
            text = text.rstrip() + "\n" + block
        action = "added"
    config_path.write_text(text if text.endswith("\n") else text + "\n", encoding="utf-8")
    return action


def patch_grok(*, harness_root: Path) -> dict:
    grok_home = Path.home() / ".grok"
    grok_home.mkdir(exist_ok=True)
    skills = grok_home / "skills" / "halfcost"
    skills.mkdir(parents=True, exist_ok=True)
    skill_path = skills / "SKILL.md"
    skill_body = SKILL_MD.replace("C:\\\\Users\\\\jaimy\\\\halfcost-harness", str(harness_root).replace("\\", "\\\\"))
    skill_path.write_text(skill_body, encoding="utf-8")

    bin_dir = grok_home / "bin"
    bin_dir.mkdir(exist_ok=True)
    wrapper = bin_dir / "halfcost.cmd"
    wrapper_body = WRAPPER_CMD.replace(
        r"set " "HC_ROOT=C:\\Users\\jaimy\\halfcost-harness",
        f'set "HC_ROOT={harness_root}"',
    )
    # Fix the replace - WRAPPER_CMD has specific string
    wrapper_body = (
        "@echo off\n"
        "REM HalfCost CLI wrapper — installed by halfcost patch-grok\n"
        f'set "HC_ROOT={harness_root}"\n'
        'set "PYTHONPATH=%HC_ROOT%\\src;%PYTHONPATH%"\n'
        "python -m halfcost.cli %*\n"
    )
    wrapper.write_text(wrapper_body, encoding="utf-8")

    # Also a halfcost.ps1 for PowerShell convenience
    ps1 = bin_dir / "halfcost.ps1"
    ps1.write_text(
        f'$env:PYTHONPATH = "{harness_root}\\src;" + $env:PYTHONPATH\n'
        f'python -m halfcost.cli @args\n',
        encoding="utf-8",
    )

    statusline = grok_home / "halfcost-statusline.ps1"
    statusline.write_text(STATUSLINE_PS1, encoding="utf-8")

    config = grok_home / "config.toml"
    status_action = _upsert_status_line(config)

    agents = Path.home() / "Agents.md"
    agents_action = "skipped"
    if agents.exists():
        body = agents.read_text(encoding="utf-8")
        if "HalfCost foreverbox" not in body:
            agents.write_text(body.rstrip() + "\n" + AGENTS_SNIPPET, encoding="utf-8")
            agents_action = "appended"
        else:
            agents_action = "already_present"

    return {
        "ok": True,
        "skill": str(skill_path),
        "wrapper": str(wrapper),
        "wrapper_ps1": str(ps1),
        "statusline": str(statusline),
        "config_status_line": status_action,
        "agents_md": agents_action,
        "note": "Restart Grok TUI to pick up status_line. halfcost.cmd is on PATH if ~/.grok/bin is.",
    }
