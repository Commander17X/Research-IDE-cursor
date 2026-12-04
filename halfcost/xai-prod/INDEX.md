# HalfCost → xAI review pack

| Path | What |
|------|------|
| `XAI_DOMINANCE_BRIEF.md` | One-read brief for Elon / xAI team |
| `AB_REPORT.md` | A/B results (A=naive · B=treatment) |
| `HALFCOST_PROTOCOL_v1.md` | Spec-grade foreverbox protocol |
| `deck.html` | Slide deck |
| `HalfCost_CLASSIFIED_Research_Report.pdf` | Full classified research PDF (Author: Jaimy Koorndijk) |
| `HalfCost_External_Competitive_and_Thermal_Prospectus.pdf` | External paper: vs big players + JK-CTF cooling merit + contact channels |
| `HalfCost_Public_Research_Paper_Token_Reduction.pdf` | **PUBLIC** research paper — less token waste / fewer user limit complaints |
| `../bench/ab_report.json` | Machine-readable A/B |
| `../README.md` | Harness + CLI |
| `../src/halfcost/` | Production library v0.3.0 |
| `../src/halfcost/runtime.py` | `ProductionRuntime` control plane |
| `../src/halfcost/xai_adapter.py` | Sticky cache key + usage parse (dry-run OK) |
| `../src/halfcost/shock_engine.py` | Wake×Disk×Cache×Delta×Cliff stack |
| `../scripts/prove_production.ps1` | Hard production gate |
| `../bench/shock_result.json` | 99.8% shock cut |
| `../bench/runtime_demo_result.json` | 97.3% runtime cut |
| `../bench/production_gate.json` | Gate PASS blob |
| `../logs/metrics.prom` | Prometheus metrics |
| `~/.grok/skills/halfcost/` | Agent skill |
| `~/.grok/bin/halfcost.cmd` | CLI on PATH |
| `~/.jarvis-agentic/halfcost.json` | Agentic hook |

## Reproduce

```powershell
cd C:\Users\jaimy\halfcost-harness
$env:PYTHONPATH = "src"
.\scripts\prove_production.ps1
halfcost monitor
```
