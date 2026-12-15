# RSI-LINEAGE-3 — the search strategy did not become heritable (NO_EFFECT)

**AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED**
**Verdict: `NO_EFFECT`** on the primary fresh split test_D and on both secondary splits ·
**External replications: 0** · Model calls: 0 · 48 replicates · wall 110 s

Preregistration SHA-256 `0fa0773d78a051695523e38751e1d504332c8768241c9939cedf093d67d034ec`,
RFC-3161 (Sectigo) **2026-12-15T01:04:34Z**, before any test access. The dev-only smoke run that
preceded the freeze, and the resulting prediction (`NO_EFFECT`), are recorded in the preregistration.

## Question and design
Can CAIN-42 inherit and improve *how it searches*? A strategy θ (weights over 11 move types) is
updated from each generation's own dev trace and passed on. Same 907,200-genome space, same moves,
same 12 evaluations per generation as LINEAGE-2 (G0 → G3). Arms: S_INHERIT, S_HUMAN (θ uniform =
LINEAGE-2 operator), S_SHUFFLED (strategy ablation), S_ONLY (strategy without genome inheritance),
NO_INHERIT (inheritance ablation), RANDOM_48/96/192 (1×/2×/4× compute), cold start on untouched dev2.

## Results — test_D (24 fresh seeds), mean protected success
| G0 | S_INHERIT G3 | S_HUMAN G3 | S_SHUFFLED G3 | S_ONLY G3 | NO_INHERIT G3 | RANDOM_48 | RANDOM_96 | RANDOM_192 |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0.7974 | 0.8383 | 0.8372 | 0.8322 | 0.8356 | 0.8407 | 0.8221 | **0.8458** | **0.8520** |

| hypothesis | effect | 95% CI | Holm p | result |
|---|---:|---|---:|---|
| H1 inherited vs human strategy (≥ 0.02) | +0.0011 | [−0.0076, 0.0095] | 1.0 | ❌ |
| H2 strategy without genome (≥ 0.02) | −0.0052 | [−0.0110, 0.0007] | 1.0 | ❌ |
| H3 vs shuffled strategy | +0.0060 | [−0.0022, 0.0147] | 0.33 | ❌ |
| H4 beats 2× random by 0.02 / ≥ 4× random | −0.0075 / −0.0137 | — | 1.0 | ❌ |
| H5 cold-start transfer (≥ 0.02) | −0.0034 | [−0.0112, 0.0038] | (0.80 raw) | ❌ |
| H6 tier-5 transfer (≥ 0.02) | 0.0000 | — | — | ❌ |
| H_reg regressions ≤ 25% of replicates | 9/48 | — | — | ✅ |
| leakage controls | shuffled 0.00, coincident false 1.00 | — | — | ✅ |

Secondary splits agree: test_L1 and test_C both `NO_EFFECT` (H1 −0.0001 / +0.0014).

## What this establishes
- The learned search strategy carries **no measurable benefit** (H1 CI centred on zero, upper bound
  < 1 pp). Shuffling it barely matters; transferring it to a cold start does not help.
- **Plain random search with 2×–4× the evaluations beats every generational arm.** On this benchmark
  and space, local generational search is not the efficient way to spend compute.
- Together with LINEAGE-1 (`C_COMPUTE`) and LINEAGE-2 (`C_COMPUTE`), this closes the parameter-
  search line on CAIN-RSI-Bench v1: neither inherited mechanisms nor inherited search strategies
  produce causal, compute-beating improvement. **No second-order RSI.**

## Limitations
One constructed benchmark; one strategy representation (move-type weights) and one update rule;
3 generations; 0 external replications; no Ed25519 signature (integrity = SHA-256 + RFC-3161).
A different heritable object (e.g. invented primitives or proposal programs) could behave differently.

## Next objective (from this evidence)
Stop optimising parameter search on bench v1. Per the roadmap: (1) external replication of
LINEAGE-2/3; (2) counterexample-driven task generation; (3) compositional primitive invention where
the heritable object adds new capability rather than re-weighting a fixed space — each with ≥2×
compute-matched random controls from the start.

## Verify
`python3 -I verify_lineage3_offline.py` → `VERIFY: PASS (0 errors)` (~100 s).
