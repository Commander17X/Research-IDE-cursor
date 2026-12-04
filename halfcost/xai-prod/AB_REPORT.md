========================================================================
  HalfCost A/B REPORT  (A=naive control · B=treatment)
========================================================================

  VARIANT: halfcost   replicas=10  turns≈40
    A mean tokens:     7.29M  ±σ=463.9k
    B mean tokens:     121.0k  (±7.9k)
    mean token cut:    98.34%  CI95[98.34%, 98.34%]
    mean USD cut:      98.99%
    Welch t=48.85  df≈9.0  p≈0
    significant@0.05:  YES
    pass≥50%:          PASS
    pass≥90% (shock/runtime): PASS

  VARIANT: shock   replicas=10  turns≈40
    A mean tokens:     7.38M  ±σ=1.21M
    B mean tokens:     8.8k  (±689)
    mean token cut:    99.88%  CI95[99.87%, 99.89%]
    mean USD cut:      99.90%
    Welch t=19.22  df≈9.0  p≈0.003373
    significant@0.05:  YES
    pass≥50%:          PASS
    pass≥90% (shock/runtime): PASS

  VARIANT: runtime   replicas=10  turns≈40
    A mean tokens:     6.83M  ±σ=983.8k
    B mean tokens:     9.4k  (±651)
    mean token cut:    99.86%  CI95[99.85%, 99.87%]
    mean USD cut:      99.92%
    Welch t=21.93  df≈9.0  p≈0
    significant@0.05:  YES
    pass≥50%:          PASS
    pass≥90% (shock/runtime): PASS

  OVERALL A/B: PASS
========================================================================

```json
{
  "halfcost": {
    "mean_token_reduction": 0.98339767672934,
    "ci95": [
      0.9833756965490393,
      0.9834196569096406
    ],
    "p": 0.0,
    "significant": true
  },
  "shock": {
    "mean_token_reduction": 0.9987881880754097,
    "ci95": [
      0.9987092894355624,
      0.998867086715257
    ],
    "p": 0.003372847244253463,
    "significant": true
  },
  "runtime": {
    "mean_token_reduction": 0.998618258759987,
    "ci95": [
      0.9985490831607788,
      0.9986874343591952
    ],
    "p": 0.0,
    "significant": true
  }
}
```
