#!/usr/bin/env python3
"""Freeze RSI-LINEAGE-3: fresh 24-seed TEST_D (hash-committed) + preregistration with code hashes."""
import json, hashlib, secrets, time, pathlib
H = pathlib.Path(__file__).resolve().parent; P = H.parent
sha = lambda p: hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
commit = lambda s: hashlib.sha256(json.dumps(s, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
l1 = json.load(open(P / "CAIN42_RSI_LINEAGE1_BENCH_2026-12-14/TEST_SEEDS_SEALED.json"))["seeds"]
tc = json.load(open(P / "CAIN42_RSI_LINEAGE2_2026-12-15/TEST_C_SEEDS_SEALED.json"))["seeds"]
used = set(range(1001, 1025)) | set(range(2001, 2013)) | set(l1) | set(tc)
seeds = []
while len(seeds) < 24:
    s = 100000 + secrets.randbelow(900000)
    if s not in used and s not in seeds: seeds.append(s)
(H / "TEST_D_SEEDS_SEALED.json").write_text(json.dumps({"note": "fresh primary protected split for RSI-LINEAGE-3; read only after all genomes are fixed", "seeds": seeds}) + "\n")
code = ["CAIN42_RSI_LINEAGE3_2026-12-15/run_lineage3.py", "CAIN42_RSI_LINEAGE2_2026-12-15/params_v2.py",
        "CAIN42_RSI_LINEAGE1_BENCH_2026-12-14/bench_v1.py", "CAIN42_RSI_LINEAGE1_BENCH_2026-12-14/bench_core.py",
        "CAIN42_RSI_LINEAGE1_BENCH_2026-12-14/BENCH_V1_MANIFEST.json"]
code += sorted(str(p.relative_to(P)) for p in (P / "cain/meta_evo_v10").glob("*.py"))
pre = {
 "schema": "cain42.rsi_lineage3.preregistration.v1", "study_id": "RSI-LINEAGE-3",
 "organization": "FIRME AI CORPORATION",
 "status_line": "AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED",
 "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
 "question": "Can the search strategy itself be inherited and improved across generations, so that later generations search better because of what earlier generations learned about how to search?",
 "distinguishes": {"A": "larger space (held fixed: identical 907,200-genome space as LINEAGE-2)", "B": "more compute (RANDOM_96 2x, RANDOM_192 4x)", "C": "inherited search strategy (H1-H3)", "D": "second-order improvement of discovery (H5 cold start + H_reg + leakage)"},
 "prior_generation": {"study": "RSI-LINEAGE-2", "outcome": "C_COMPUTE", "public": "https://github.com/cainstudio/cain42-rsi-lineage2-2026-12-15 (commit 58d103d)"},
 "config": {
  "replicates": 48, "search_budget": 12, "generations": "G0 random-12, then G1-G3 (48 evaluations)",
  "ceiling_ops": 280, "SESOI": 0.02, "alpha": 0.01, "permutations": 20000,
  "power_basis": "LINEAGE-2 raw paired SD 0.021-0.025 -> n>=21 for 0.02 at one-sided alpha 0.01, power 0.90; 48 chosen",
  "strategy": "theta = weight per move type (11 = tier x parameter); proposals sampled without replacement proportional to theta; theta_H uniform = LINEAGE-2 operator in distribution",
  "strategy_update": "after each generation: move type with any improving variant w*=1.5 else (if evaluated) w*=0.75; floor 0.05; mean-normalised; tier-5 move types never updated",
  "arms": {"S_INHERIT": "genome + updated theta inherited", "S_HUMAN": "genome inherited, theta_H", "S_SHUFFLED": "genome inherited, own updated theta randomly permuted across move types before each use (strategy ablation)", "S_ONLY": "each generation restarts from HUMAN_BEST; theta inherited/updated", "NO_INHERIT": "each generation restarts from HUMAN_BEST with theta_H (inheritance ablation)", "RANDOM_48/96/192": "best of 48/96/192 uniform genomes (1x/2x/4x compute)", "COLD_LEARNED / COLD_HUMAN": "new lineage on untouched dev2 1013-1024 with theta frozen at S_INHERIT final vs theta_H"},
  "hypotheses": {
   "H1": "test_D mean(S_INHERIT_G3 - S_HUMAN_G3) >= 0.02 and Holm-adjusted one-sided paired sign-flip permutation p < 0.01",
   "H2": "mean(S_ONLY_G3 - NO_INHERIT_G3) >= 0.02 and Holm p < 0.01",
   "H3": "mean(S_INHERIT_G3 - S_SHUFFLED_G3) > 0, >= 0.5 x H1 effect, Holm p < 0.01",
   "H4": "S_INHERIT_G3 - RANDOM_96 >= 0.02 (Holm p < 0.01 on d-0.02) and mean(S_INHERIT_G3 - RANDOM_192) >= 0",
   "H5": "cold start: mean(COLD_LEARNED_G3 - COLD_HUMAN_G3) >= 0.02 and one-sided permutation p < 0.01",
   "H6": "tier-5 transfer: mean tier-5 success S_INHERIT_G3 - S_HUMAN_G3 >= 0.02 (reported, not in outcome)",
   "H_reg": "S_INHERIT val success drops >0.01 between consecutive generations in <= 25% of replicates",
   "leakage": "shuffled-label success <= 0.20 and coincident false-commit >= 0.95"},
  "holm_family": ["H1", "H2", "H3", "H4"],
  "outcomes": {"NO_EFFECT": "H1 false", "COMPUTE": "H1, not H4", "GENOME_ONLY": "H1, H4, not (H2 and H3)", "STRATEGY_INHERITANCE": "H1-H4", "SECOND_ORDER": "H1-H5, H_reg, leakage"},
  "decision_order": ["NO_EFFECT", "COMPUTE", "GENOME_ONLY", "STRATEGY_INHERITANCE", "SECOND_ORDER"],
  "primary_split": "test_D (verdict); test_L1 and test_C secondary, reported",
  "stopping": "single run; no interim looks; abort only on crash or 3,600 s wall cap",
  "budgets": {"max_wall_seconds": 3600, "model_calls": 0, "external_api_calls": 0}},
 "splits": {"dev": "1001-1012 selection", "dev2": "1013-1024 cold-start selection only (unused by LINEAGE-1/2)", "val": "2001-2012 regression/reporting",
  "test_D": {"commitment_sha256": commit(seeds), "use": "primary; fresh"},
  "test_L1": {"commitment_sha256": commit(l1), "use": "secondary; revealed by LINEAGE-1"},
  "test_C": {"commitment_sha256": commit(tc), "use": "secondary; revealed by LINEAGE-2"}},
 "pilot_disclosure": "A --smoke run on dev/dev2/val only (no test seeds read) preceded the freeze: 53 s; dev means G0 0.8019, S_INHERIT_G3 0.8453, S_HUMAN_G3 0.8434, S_SHUFFLED_G3 0.8384, S_ONLY_G3 0.8421, NO_INHERIT_G3 0.8480, RANDOM_48 0.8267, RANDOM_96 0.8498, RANDOM_192 0.8563; dev2 COLD_LEARNED_G3 0.8116 vs COLD_HUMAN_G3 0.8148. No design parameter changed afterwards.",
 "predictions": {"written": "after the dev-only smoke, before any test access", "expected_outcome": "NO_EFFECT", "H1": "expected FAIL (dev difference +0.002)", "H4": "expected FAIL (random 2x/4x ahead on dev)", "H5": "expected FAIL"},
 "code_sha256": {c: sha(P / c) for c in code},
 "external_replications": 0,
 "authorship": "Designed and run by Claude Code on the operator's research node; no CAIN Ed25519 signing key available; integrity = SHA-256 + RFC-3161."
}
(H / "LINEAGE3_PREREGISTRATION.json").write_text(json.dumps(pre, indent=1, ensure_ascii=False) + "\n")
print("prereg sha256", sha(H / "LINEAGE3_PREREGISTRATION.json"), "code files", len(code))
