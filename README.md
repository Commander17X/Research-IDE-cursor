# Research IDE — token reduction research

Independent research and runnable experiments on **cutting wasted tokens** in AI coding / agent workflows so people hit limits less often and complain less about quotas.

**Author:** Jaimy Koorndijk

This repository holds **two related lines of work**:

1. **Cursor Reduction Patch** — research + technical write-ups for IDE→LLM payload reduction (semantic packing, proximity, routing, dedup).
2. **HalfCost** — runnable foreverbox / agent control plane that cuts **W × C** (wake-ups × context), with A/B harness, tests, and public PDF.

No hiring pitch. No fake “miracle coolant formula.” Numbers below say what was measured vs what is a projection.

---

## Quick map

| Path | What |
|------|------|
| [CURSOR_REDUCTION_PATCH_RESEARCH.md](./CURSOR_REDUCTION_PATCH_RESEARCH.md) | Cursor patch — formal research narrative |
| [CURSOR_REDUCTION_PATCH_TECHNICAL.md](./CURSOR_REDUCTION_PATCH_TECHNICAL.md) | Cursor patch — engineering measurements & pipeline |
| [halfcost/](./halfcost/) | **Runnable** HalfCost library, tests, A/B, papers |
| [halfcost/xai-prod/HalfCost_Public_Research_Paper_Token_Reduction.pdf](./halfcost/xai-prod/HalfCost_Public_Research_Paper_Token_Reduction.pdf) | Public HalfCost paper (not classified) |
| [halfcost/README.md](./halfcost/README.md) | How to run HalfCost without fluff |

**Suggested order:** this README → `halfcost/README.md` → public PDF → Cursor technical doc → Cursor research doc.

---

## Line 1 — Cursor Reduction Patch (docs)

Production-oriented stack described for **Cursor IDE**: semantic diff → cursor proximity → model routing → compression/dedup.

Headline claims **as stated in those papers** (verify against your own usage):

- Reported ~**95.2%** cost reduction on a described 1,831-request corpus in the write-ups
- Design constraints: semantic equivalence, low IDE latency, no workflow change

This repo originally shipped **write-ups only** for that line (not a full Cursor binary patch tree). See the two Markdown papers for methodology, limitations, and how they relate.

---

## Line 2 — HalfCost (code + evidence)

### Problem

Tool-using agents often **re-send old chat + bulky tool blobs every wake**. Prompt cache (~0.25× on cached input) makes re-reads *cheaper*, not *smaller*. Users still burn windows and hit limits.

### Law

```text
TOKENS ≈ W × C
COST  ≈ Σ [ price(fresh) + price_cached(re_read) + price(output) ]
```

### Stack

Wake Gate · disk STATUS/artifacts (pointers only) · shared tool cache · delta pack · cliff/handoff · sticky prefix + `prompt_cache_key`.

### Measured in the harness (reproducible)

| Gate | Result (this codebase) |
|------|-------------------------|
| Unit tests | Pass (`python -m halfcost test`) |
| Bench 40 turns | ~**98.3%** token cut vs naive paste |
| Shock (heartbeats + work) | ~**99.8%** cut; empty heartbeats suppressed |
| ProductionRuntime demo | ~**97.3%** cut |
| A/B 10 replicas (halfcost / shock / runtime) | ~**98.34% / 99.88% / 99.86%**, statistically significant in harness |

### Observational (live agent session on research machine)

- Order of **~94–95%** of tokens as **cached re-reads** in persisted usage telemetry
- **~85%** projected cut if ~90% of re-read volume is removed — **projection**, not a fleet SLA

### How to run

```powershell
cd halfcost
$env:PYTHONPATH = "src"
python -m halfcost test
python -m halfcost ab --replicas 10 --turns 40 --variant all
.\scripts\prove_production.ps1
```

See [halfcost/README.md](./halfcost/README.md) for CLI surface and paper index.

### Honesty box

| Do claim | Do not claim |
|----------|----------------|
| Harness A/B and benches were run and recorded under `halfcost/bench/` | “Every cloud fleet will save exactly 99%” |
| Live sessions showed huge re-read share | “chars/4 estimator = official bill” |
| Public paper aims at fewer user limit complaints | Fake lab-proven coolant gel recipes |

---

## Relationship between the two lines

```text
Cursor papers     → reduce IDE request payloads (what you send up)
HalfCost harness  → reduce agent-loop W×C (how often / how fat you wake the model)
```

Same theme: **less wasted context**. Different layer.

---

## Repository policy

- Documented research + **HalfCost source** that you can run locally.
- PDFs under `halfcost/xai-prod/` are generated from the builders there; rebuild if you change text.
- Treat dollar figures as illustrative unless you re-price with your provider’s card.

---

## Citation (informal)

- Jaimy Koorndijk — HalfCost public paper & harness (`halfcost/`)
- Cursor Reduction Patch research & technical Markdown (root)

Repository: [github.com/Commander17X/Research-IDE-cursor](https://github.com/Commander17X/Research-IDE-cursor)
