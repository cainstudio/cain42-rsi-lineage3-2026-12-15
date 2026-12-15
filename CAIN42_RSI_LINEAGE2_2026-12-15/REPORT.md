# RSI-LINEAGE-2 — compounding now appears, but it is still compute, not inheritance

**AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED**
**Verdict: `C_COMPUTE`** on both protected splits (test_L1 and fresh test_C) · primary endpoint **FAILED**
**External replications: 0 · Model calls: 0 · Wall time 66 s (cap 1800)**

Preregistration `LINEAGE2_PREREGISTRATION.json` SHA-256 `ee8e3873…0fc187`, frozen in commit `5883ea6`,
RFC-3161 timestamp (Sectigo) **2026-12-15T00:14:05Z**, verification OK — before any test access.
A dev-only smoke run preceded the freeze and is disclosed in the preregistration; no design change followed it.

## Design (implements LINEAGE-1 C_COMPUTE "exact next objective")
Parametric families on frozen CAIN-RSI-Bench v1: 20/9/9/40/14 options per tier, **907,200 genomes**
(was 243). Mapped legacy mechanisms reproduce the frozen solvers exactly on all 624 dev tasks.
G0 = 12 random genomes; G1/G2 = inherited + 10 one-step variants + 1 two-step (12 evals, no restart).
Ablation = same operator from HUMAN_BEST (inherited variant removed). RANDOM_36 = equal evaluations.
12 replicates × 2 lineages. Test tables built only after every genome was fixed.

## Results — lineage A (primary), success on protected tasks
| split | G0 | G1 | G2 | G2 − G0 (95% CI) | G2 − G1 (95% CI) | ablation | RANDOM_36 |
|---|---:|---:|---:|---|---|---:|---:|
| test_L1 | 0.7664 | 0.7866 | **0.8033** | +0.0369 [0.0175, 0.0569] | +0.0167 [0.0061, 0.0280] | **0.8133** | 0.7879 |
| test_C  | 0.7993 | 0.8188 | **0.8371** | +0.0378 [0.0211, 0.0565] | +0.0183 [0.0088, 0.0279] | **0.8361** | 0.8176 |

| | H1 G1>G0 | H2 G2>G1 | H3 | H4 gain | H5 inheritance | H6 cost | H7 tier-5 | H8 beats random | H9 leakage |
|---|---|---|---|---|---|---|---|---|---|
| test_L1 | ✅ 10/12 | ✅ 10/12 | ✅ | ✅ | ❌ −0.010 | ✅ 1.11× | ❌ +0.0006 | ❌ gap 0.015 | ✅ |
| test_C  | ✅ 10/12 | ✅ 10/12 | ✅ | ✅ | ❌ +0.001 | ✅ 1.11× | ❌ 0.000 | ❌ gap 0.0195 | ✅ |

Holm-adjusted one-sided sign tests (test_L1): H1 0.077, H2 0.077, H4 0.077, H7 1.0; (test_C) H4 0.013.
Lineage B (cost objective, secondary): G2−G0 +0.019/+0.021, G2>G1 only 5/12 — no compounding.

## What changed versus LINEAGE-1
- **New: successive generations now improve each other.** G2 > G1 in 10/12 dev replicates (was 2/12)
  and the G2 − G1 test gain is positive with a CI excluding 0 on both splits. The larger space removed
  the "one generation exhausts it" ceiling.
- **Unchanged: the improvement is not caused by inheritance.** Starting the same two local generations
  from the human default genome (no inherited variant) does as well or better (0.8133 vs 0.8033;
  0.8361 vs 0.8371). Knocking the inherited tiers back to the default also does not hurt.
- **Still within reach of compute-matched random search:** RANDOM_36 trails G2 by 1.5 pp (L1) and
  1.95 pp (C) — under the preregistered 2 pp margin, so H8 fails (narrowly on test_C).
- No transfer to the structurally distinct tier 5 (H7).

## Interpretation (bounded)
Local search compounds across generations on this benchmark, but what compounds is *search*, not an
inherited mechanism: any reasonable starting point plus the same local steps gets there. This is
not second-order RSI. Constructed task families; one benchmark; 12 replicates; internal run only.

## Exact next objective
RSI-LINEAGE-3 should make the *operator*, not only the genome, heritable (e.g. inherited step-size /
parameter-priority learned from G0's search trace), keep this exact space, splits, ablation and
RANDOM_36, and add a stronger random control (random-72) so a pass cannot come from extra evaluations.
Do not widen the space further before inheritance shows a causal effect.

## Verify
`python3 verify_lineage2_offline.py` → `VERIFY: PASS (0 errors)` (rebuilds all tables, re-scores every
genome, recomputes all statistics/outcomes, checks operator reachability and seed commitments).
Integrity: SHA-256 + RFC-3161; **no Ed25519 signature** (CAIN signing key is on Atlanta, unreachable).
