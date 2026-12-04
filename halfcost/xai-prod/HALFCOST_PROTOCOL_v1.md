# HALFCOST_PROTOCOL_v1 — Foreverbox Cost Control Plane

**Status:** Production-tested on Grok Build + local PC  
**Normative KPI:** minimize `W × C`, then maximize cache hits on the remainder  

## 1. Cost model

```
COST_t = price_fresh(F_t) + price_cached(R_t) + price_out(O_t)
TOKENS ≈ W × C
```

- Cached input ≈ **0.25×** fresh (Grok prompt cache).
- Soft cap ≈ **200K** context → published **2×** rate cliff.
- Measured live: **reread_share ≈ 0.95** of total tokens on long Grok Build sessions.

## 2. Foreverbox filesystem contract (MUST)

```
box_state/<job>/
  STATUS.md              # canonical phase pointer
  artifacts/*            # bulky tool outputs
  HANDOFF-*.md
  HANDOFF-LATEST.md
  .halfcost/shared_cache/# content-addressed digests
  .halfcost/shared_meta.json
```

Chat MAY only contain: `READ …/STATUS.md`, `WROTE path :: summary`, `CACHE_HIT digest=…`.

## 3. Sticky prefix (MUST)

Message order: system → soul → rules → tools → **volatile last**.  
Set `prompt_cache_key` (or `x-grok-conv-id`) stable per job.  
Never put clocks/randomness at the top of the system prompt.

## 4. Control-plane stages (MUST)

1. **Wake Gate** — heartbeat-only → do not wake Heavy.  
2. **commit_tool_result** — spill blobs to disk/shared cache; return pointer.  
3. **Delta pack** — bill `STATUS + DELTA`, not full history.  
4. **Cliff Guard** — handoff before ~0.25–0.45 × soft_cap; abort near cliff.  
5. **Heavy call** — Grok-4.7 (or selected model) with sticky cache key.

## 5. Metrics (MUST emit)

- `halfcost_reread_share`
- `halfcost_wake_kill_total`
- `halfcost_handoff_total`
- `halfcost_tool_cache_hit_rate`
- `halfcost_tokens_per_useful_wake`

## 6. Acceptance (this repo)

| Gate | Bar | Measured |
|------|-----|----------|
| Unit tests | all green | 35 PASS |
| Bench | ≥50% | 98.3% |
| Shock | ≥90% | 99.8% |
| Runtime | ≥90% | 97.3% |

See `bench/production_gate.json`.

## 7. Migration

1. Instrument `reread_share` on Grok Bot fleets.  
2. Enforce STATUS pointer discipline in the agent loop.  
3. Enable shared cache on foreverbox root.  
4. A/B Wake Gate on heartbeat crons.  
5. Auto-handoff before 200K.
