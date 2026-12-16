# CAIN-42 · RSI-LINEAGE-3 — the search strategy did not become heritable

**AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED**
**Verdict: `NO_EFFECT`** (preregistered, RFC-3161 timestamped, 48 replicates, fresh protected split) ·
**External verification of this repository: open** · Organization: FIRME AI CORPORATION

RSI-LINEAGE-2 showed generations compound but inheritance was not causal (`C_COMPUTE`). LINEAGE-3
asked whether the **search strategy itself** can be inherited and improved. It cannot, here:
inherited vs human-default strategy **+0.11 pp [−0.76, +0.95]** (needed ≥ 2 pp); strategy without
genome inheritance −0.52 pp; cold-start transfer −0.34 pp; and random search with 2× / 4× compute
**beats** the inherited lineage by 0.75 / 1.37 pp. All of H1–H6 failed; regression and leakage
controls passed. Full tables: `CAIN42_RSI_LINEAGE3_2026-12-15/REPORT.md`.

## Contents
- `CAIN42_RSI_LINEAGE3_2026-12-15/` — preregistration (+ `.tsq/.tsr` RFC-3161), `run_lineage3.py`,
  `prereg_lineage3.py`, `LINEAGE3_RESULTS.json` (every replicate, genome, θ, split score),
  `TEST_D_SEEDS_SEALED.json`, `verify_lineage3_offline.py`, `REPORT.md`, `RUN_LOG.txt`, SHA256SUMS(+RFC-3161).
- `CAIN42_RSI_LINEAGE2_2026-12-15/` — the frozen LINEAGE-2 study this builds on (unchanged; also at
  github.com/cainstudio/cain42-rsi-lineage2-2026-12-15).
- `CAIN42_RSI_LINEAGE1_BENCH_2026-12-14/`, `cain/meta_evo_v10/` — frozen bench and substrate
  (`cain/__init__.py` is a minimal marker, not hash-pinned).

## Verify / reproduce (Python ≥ 3.12 stdlib only; no network; < 100 MB RAM)
```bash
sha256sum -c MANIFEST.sha256
cd CAIN42_RSI_LINEAGE3_2026-12-15
openssl ts -verify -queryfile LINEAGE3_PREREGISTRATION.tsq -in LINEAGE3_PREREGISTRATION.tsr -CAfile /etc/ssl/certs/ca-certificates.crt
sha256sum -c SHA256SUMS.txt
python3 -I verify_lineage3_offline.py     # VERIFY: PASS (0 errors), ~100 s
# full re-run on a copy:  cp -r .. /tmp/l3 && cd /tmp/l3/CAIN42_RSI_LINEAGE3_2026-12-15 && python3 -I run_lineage3.py
```

## Disclosures
Dev-only smoke run before freezing (numbers + the `NO_EFFECT` prediction are in the preregistration).
No Ed25519 signature (CAIN signing key unavailable on the executing node). Holm family H1–H4;
H5 uses its own permutation test. Seals are integrity evidence, not scientific truth.
Independent replications are counted only for unaffiliated replays — please report in Discussions.

## External verification of CAIN-42
[Amanda](https://github.com/cainstudio/cain-42-external-review-ledger) signed a paid offline review of 100 public repositories (165 checks, 8 December 2026). [Darla Brown](https://zenodo.org/records/25246277) signed a reproduction of the frozen KSR-81R engine (15 December 2026; raw output not public yet). Neither covered this repository.
