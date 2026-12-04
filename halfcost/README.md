# HalfCost — agent token-waste reduction (runnable)

**Author:** Jaimy Koorndijk (independent research)  
**Version:** 0.3.0  
**Goal:** Fewer token-limit hits and less re-read waste in tool-using agents — not a job pitch.

## What this is

A **reproducible harness + library** that cuts the product **W × C** (wake-ups × context):

| Layer | Effect |
|-------|--------|
| Wake Gate | Heartbeats do not wake the heavy model |
| Disk STATUS / artifacts | Chat holds short `READ` / `WROTE` pointers |
| Shared tool cache | Identical tool calls hit content-addressed digests |
| Delta pack | Send diffs vs last digest |
| Cliff guard | Handoff before soft context / rate cliffs |
| Sticky prefix + cache key | Maximize prompt-cache reuse on what remains |

## What the numbers mean (no BS)

| Claim | Meaning |
|-------|---------|
| Bench / shock / runtime / A/B cuts (~97–99.9%) | Measured in **this harness**: naive “paste every tool blob into growing chat” vs HalfCost arms |
| Live ~94–95% re-read share | From real Grok Build `usage.json` telemetry on the research machine |
| ~85% live projection | Model: cut ~90% of re-read volume; **not** a fleet guarantee |
| Token estimator | Harness uses chars/4 + published-class rate cards for USD — not an official invoice |

**Honest limit:** sims ≠ every production agent loop. The mechanism (re-read tax) is the point.

## Quick start (Windows PowerShell)

```powershell
cd halfcost
$env:PYTHONPATH = "src"
python -m halfcost test
python -m halfcost prove
python -m halfcost ab --replicas 10 --turns 40 --variant all
python -m halfcost monitor   # if ~/.grok/sessions exists
.\scripts\prove_production.ps1
```

CLI entry: `python -m halfcost <cmd>` (`bench`, `shock`, `runtime-demo`, `ab`, `monitor`, `watch`, `status`, `patch-grok`, `prove`, `test`).

## Layout

```
src/halfcost/     library + CLI
tests/            unittest suite
scripts/          prove_production.ps1
bench/            last measured JSON + AB_REPORT.md
logs/             metrics.prom sample
xai-prod/         papers (PDF/MD), protocol, deck, builders
```

## Papers (in `xai-prod/`)

| File | Audience |
|------|----------|
| `HalfCost_Public_Research_Paper_Token_Reduction.pdf` | **Public** — user token pain / W×C |
| `HALFCOST_PROTOCOL_v1.md` | Normative foreverbox contract |
| `XAI_DOMINANCE_BRIEF.md` | Short product brief |
| `AB_REPORT.md` / `../bench/ab_report.json` | A/B numbers |
| `HalfCost_External_Competitive_and_Thermal_Prospectus.pdf` | Competitive notes + JK-CTF cooling **merit** (not a fake proven gel recipe) |
| `HalfCost_CLASSIFIED_Research_Report.pdf` | Longer evidence pack (optional; same facts, formal handling banner) |

Rebuild PDFs: `python xai-prod/build_public_research_paper.py` (etc.).

## License / use

Research code and docs for studying agent efficiency. Verify on your own workloads before trusting dollar figures.
