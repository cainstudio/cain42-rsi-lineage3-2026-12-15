#!/usr/bin/env python3
"""Freeze RSI-LINEAGE-2: fresh TEST_C seeds (hash-committed) + preregistration with code hashes."""
import json, hashlib, secrets, time, pathlib
H=pathlib.Path(__file__).resolve().parent; P=H.parent
sha=lambda p: hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
commit=lambda s: hashlib.sha256(json.dumps(s,sort_keys=True,separators=(",",":")).encode()).hexdigest()
used=set(range(1001,1013))|set(range(2001,2013))|set(json.load(open(P/"CAIN42_RSI_LINEAGE1_BENCH_2026-12-14/TEST_SEEDS_SEALED.json"))["seeds"])
seeds=[]
while len(seeds)<12:
    s=100000+secrets.randbelow(900000)
    if s not in used and s not in seeds: seeds.append(s)
(H/"TEST_C_SEEDS_SEALED.json").write_text(json.dumps({"note":"fresh protected split for RSI-LINEAGE-2; never read before selection is complete","seeds":seeds})+"\n")
l1=json.load(open(P/"CAIN42_RSI_LINEAGE1_BENCH_2026-12-14/TEST_SEEDS_SEALED.json"))["seeds"]
code=["CAIN42_RSI_LINEAGE2_2026-12-15/params_v2.py","CAIN42_RSI_LINEAGE2_2026-12-15/run_lineage2.py",
      "CAIN42_RSI_LINEAGE1_BENCH_2026-12-14/bench_v1.py","CAIN42_RSI_LINEAGE1_BENCH_2026-12-14/bench_core.py",
      "CAIN42_RSI_LINEAGE1_BENCH_2026-12-14/BENCH_V1_MANIFEST.json"]
code+=sorted(str(p.relative_to(P)) for p in (P/"cain/meta_evo_v10").glob("*.py"))
pre={
 "schema":"cain42.rsi_lineage2.preregistration.v1","study_id":"RSI-LINEAGE-2",
 "organization":"FIRME AI CORPORATION",
 "status_line":"AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED",
 "frozen_at":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),
 "question":"When the mechanism space is large enough that one generation cannot exhaust it, and later generations may only propose one-step variants of the inherited mechanism, does inheritance across G0->G1->G2 causally improve protected-test performance beyond a compute-matched random search?",
 "prior_generation":{"study":"RSI-LINEAGE-1 (CAIN42_RSI_LINEAGE1_BENCH_2026-12-14)","outcome":"C_COMPUTE",
   "next_objective_items_implemented":["1 parametric families >=9 options/tier, >=5^5 genomes","2 inheritance causal by construction: one-step variants only; ablation removes the inherited variant","3 same protected splits, ceiling, controls, A-E rule; compute-matched RANDOM_36 at equal evaluations","4 primary endpoint as stated"],
   "reproduced_on_miami":"2026-12-15: verify_lineage1_offline.py VERIFIED (0 mismatches); sealed LINEAGE-1 Outcome-B reproduce_lineage1.py REPRO: PASS"},
 "provenance":{"source":"Miami /root/cain-repo-backup/cain-repo-20261214T030501Z.bundle (SHA-256 63751f70...c12314, matches 2026-12-14T19:43Z baseline)","commits":{"bench":"a41e81cd8e","substrate_cain":"eb74c2ea3a"}},
 "config":{"replicates":12,"search_budget":12,"ceiling_ops":280,"SESOI":0.03,
   "genome_space":907200,"options_per_tier":{"1":20,"2":9,"3":9,"4":40,"5":14},
   "lineages":{"A_success":"max success (primary)","B_cost":"max success/op (secondary)"},
   "g0_operator":"12 uniform random genomes; best on dev",
   "local_operator":"inherited + 10 shuffled one-step variants + 1 two-step variant (12 evals); one step = one parameter of one tier (ordered params +-1, categorical any other)",
   "ablation":"G2_ablate: same operator/evaluations starting from HUMAN_BEST (inherited G0 variant removed); secondary G2_knockout: tiers G2 inherited unchanged from G0 reset to HUMAN_BEST",
   "random_control":"RANDOM_36: 36 uniform genomes (= G0+G1+G2 evaluations), best on dev",
   "HUMAN_BEST":"T1|C32|589, T2|PAIR|NAT, T3|D2|NAT, T4|C8|128|N, T5|edges|G (legacy T5_GENERIC not in family; nearest member used)",
   "hypotheses":{
    "H1":"dev G1 > dev G0 in >=9/12 replicates","H2":"dev G2 > dev G1 in >=9/12",
    "H3":"G1 reaches G0's dev score within <=1/3 of G0's evaluations to reach it",
    "H4":"test G2 - test G0 >= +0.03 (paired mean)",
    "H5":"test G2 - test G2_ablate >= 0.5 * (test G2 - test G0)",
    "H6":"ops(G2) <= 1.25 * ops(G0) on test","H7":"tier-5 tasks: test G2 - test G0 >= +0.03",
    "H8":"test RANDOM_36 <= test G2 - 0.02",
    "H9":"shuffled-label success <= 0.20 and coincident false-commit >= 0.95"},
   "outcomes":{"E_NO_GAIN":"H4 false","C_COMPUTE":"H4 and not H8","D_TASK_SELECTION":"H4,H8, not H7","B_ONE_OFF":"H4,H8,H7 and (not H2 or not H5)","A_RSI":"H1-H9 all true"},
   "decision_order":["E_NO_GAIN","C_COMPUTE","D_TASK_SELECTION","B_ONE_OFF","A_RSI"],
   "primary_endpoint":"lineage A, on BOTH test_L1 and test_C: mean G2 > mean G1 >= mean G0 AND H5 AND H8",
   "two_split_rule":"outcome computed on test_L1 and test_C; if they disagree the LOWER outcome in decision order is reported",
   "statistics":"paired deltas, 10k bootstrap 95% CI; one-sided exact sign tests for H1,H2,H4,H7 with Holm correction (reported; verdict uses the rules above)",
   "budgets":{"max_wall_seconds":1800,"model_calls":0,"external_api_calls":0}},
 "splits":{"dev":{"seeds":"1001-1012","use":"selection only"},"val":{"seeds":"2001-2012","use":"reported, never selection"},
   "test_L1":{"use":"LINEAGE-1 protected split (revealed after LINEAGE-1; never used for any LINEAGE-2 selection)","commitment_sha256":commit(l1)},
   "test_C":{"use":"fresh protected split generated at freeze; seeds hash-committed here; read only after all genomes are fixed","commitment_sha256":commit(seeds)}},
 "pilot_disclosure":"Before freezing, a --smoke run on DEV ONLY (no test seeds loaded) checked runtime and feasibility: 35 s; random-genome ceiling feasibility 0.418; dev means A_success G0 0.7994, G1 0.8201, G2 0.8376, G2_ablate 0.8412. No design parameter was changed after the smoke run.",
 "predictions":{"note":"written after the dev-only smoke run, before any test access","expected_outcome":"B_ONE_OFF or C_COMPUTE","H5":"expected FAIL (dev ablation already matches G2)","H8":"uncertain","A_RSI":"unlikely"},
 "code_sha256":{c:sha(P/c) for c in code},
 "external_replications":0,
 "authorship":"Designed and run by Claude Code on the Miami node at the operator's request; no CAIN signing key available on Miami (Atlanta unreachable), so no Ed25519 signature; integrity = SHA-256 + RFC-3161."
}
(H/"LINEAGE2_PREREGISTRATION.json").write_text(json.dumps(pre,indent=1,ensure_ascii=False)+"\n")
print("prereg sha256", sha(H/"LINEAGE2_PREREGISTRATION.json"), "code files", len(code))
