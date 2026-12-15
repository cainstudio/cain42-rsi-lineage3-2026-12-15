"""Freeze the RSI-PRIM-30 preregistration exactly once.

Run this BEFORE the confirmatory run.  It refuses to overwrite an existing
frozen preregistration (prereg_guard.freeze).
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import pathlib
import subprocess
import sys

REPO = pathlib.Path("/root/cain-studio-platform")
OUT = REPO / "CAIN42_RSI_PRIM30_OPEN_INVENTION_2026-12-13"
sys.path.insert(0, str(REPO))

from cain.meta_evo_v10.prereg_guard import freeze  # noqa: E402
from cain.meta_evo_v10.prim30_core import STATUS, STUDY_ID, sha256_file  # noqa: E402
from cain.meta_evo_v10.prim30_run import (  # noqa: E402
    DEV_SEEDS, CONFIRM_SEEDS, INDEP_SEEDS, STATIONARY_SEEDS, SOURCE_FILES,
    source_hashes,
)


def git(*args):
    try:
        return subprocess.check_output(["git", *args], cwd=REPO, text=True).strip()
    except Exception:
        return None


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    payload = {
        "schema": "cain42.rsi_prim30.preregistration.v1",
        "organization": "FIRME AI CORPORATION",
        "study_id": STUDY_ID,
        "attempt": 1,
        "status_line": STATUS,
        "frozen_at": now,
        "starting_commit": "86ae358ac",
        "head_commit_at_freeze": git("rev-parse", "HEAD"),
        "question": (
            "Can CAIN-42 (A) invent algebraic primitives beyond exact divisibility with "
            "bounded/sparse residuals, (B) discover structural schema families beyond the "
            "two PRIM-29 templates, (C) adapt to genuinely non-stationary regime streams, "
            "(D) improve the second-order improvement process itself (third-order RSI), "
            "(E) discover and validate recursive operator compositions beyond depth 3, "
            "(F) select new computational primitives, (G) transfer discoveries across "
            "independent lineages, (H) do so compute-efficiently, and (I) transfer the "
            "method to a second constructed domain -- with honest operation accounting, "
            "strict hidden separation, and zero unaffiliated external replications?"
        ),
        "lineage": {
            "primary_predecessor": "RSI-PRIM-29-ALGEBRAIC-INVENTION-TRANSFER-AND-RECURSION",
            "predecessor_verdict_preserved": "ALGEBRAIC_INVENTION_TRANSFER_AND_RECURSION_SUPPORTED",
            "predecessor_hypotheses_preserved": 7,
            "predecessor_external_replications": 0,
            "no_automatic_successor_promotion": True,
        },
        "partitions": {
            "dev_seeds": DEV_SEEDS,
            "confirm_seeds": CONFIRM_SEEDS,
            "independent_family_seeds": INDEP_SEEDS,
            "stationary_seeds": STATIONARY_SEEDS,
            "rule": ("development seeds may be inspected while building; confirm seeds are "
                     "used once for the frozen confirmatory run; independent-family seeds "
                     "test the third-order controller on a regime order not used in dev."),
        },
        "task_generation": {
            "visible_examples_per_task": 24,
            "hidden_examples_per_task": 16,
            "visible_length_range": [3, 16],
            "hidden_length_range": [5, 22],
            "values": [-9, 9],
            "hidden_separation": "discovery receives train+test only; hidden_eval is read only by the evaluator",
        },
        "operation_accounting": {
            "proxy": ("every candidate evaluation, arithmetic/comparison/divisibility op, "
                      "index build/lookup, residual check, verification check and cache access "
                      "is charged +1"),
            "not_claimed": "not CPU instructions and not wall time; wall time is reported separately",
            "per_task_caps": {"gates_A_B_E_F_G_H_I": 2_000_000,
                              "regime_stream": 300_000,
                              "efficiency_gate": 4_000_000},
        },
        "hypotheses": {
            "H1_forensic": ("Independent replay of PRIM-29 reproduces 827 accepted programs, 0 "
                            "hidden-wrong accepts, all aggregates and paired tests, the two "
                            "induced schemas, and shows the depth-3 'unreachable' claim is "
                            "budget-relative (random triple search solves some tasks at 5x)."),
            "H2_gate_A": ("Bounded-residual quotient solves >=0.80 on dense-constant, "
                          "dense-linear and sparse-corruption held-out families where exact "
                          "divisibility solves <=0.10; permissive residual threshold accepts "
                          ">=0.50 false programs while BRQ accepts <=0.05; envelope violations "
                          "<=5%; unseen parameterizations solve >=0.70."),
            "H3_gate_B": ("Relation mining discovers >=2 novel schema families outside the two "
                          "PRIM-29 templates, transfers to >=0.80 of held-out tasks while the "
                          "two-template induced control solves <=0.20, with novelty verified "
                          "on a witness suite and <=5% false positives."),
            "H4_gate_C": ("An online adaptive controller beats the best frozen strategy by "
                          ">=0.10 solve at <=2x its ops, or matches solve at <=0.80x ops, with "
                          "median detection delay <=3 tasks, false-alarm rate <=0.10, recovery "
                          "<=4 tasks, and no loss on stationary controls."),
            "H5_gate_D": ("The third-order controller changes the second-order process, improves "
                          "held-out solve by >=0.05 or reliability by >=0.10 false-alarm "
                          "reduction at equal solve, survives an independent regime order, "
                          "persists for 3 generations, is removed by ablation, and improves a "
                          "second-order metric (regret/delay/false alarms)."),
            "H6_gate_E": ("Generation-recursive operator composition solves >=0.80 of depth-4 "
                          "and >=0.60 of depth-5 same-family held-out tasks, while depth-limited "
                          "and nonrecursive controls solve <=0.15; mixed additive-multiplicative "
                          "and stateful compositions solve >=0.70; 0 semantic counterexamples "
                          "on 200 fresh inputs."),
            "H7_gate_F": ("A primitive selected by the system from a declared primitive grammar "
                          "solves >=0.80 of gap tasks where catalog composition solves <=0.05, "
                          "including compositional tasks >=0.70, with novelty verified, 0 "
                          "termination errors and 0 adversarial false accepts."),
            "H8_gate_G": ("Cross-lineage transfer beats no-transfer on >=2 of 3 targets by solve "
                          "or by >=20% ops at equal solve, and negative transfer on an unrelated "
                          "target is <=5%."),
            "H9_gate_H": ("Indexed bounded-residual search uses <=0.80x the ops of a naive "
                          "all-pairs residual scan at equal solve, loses no correctness, and "
                          "misses no solution on the adversarial pruning suite."),
            "H10_gate_I": ("The same bounded-residual method, with a different feature basis, "
                           "solves >=0.50 on >=2 string-domain families."),
            "H11_soundness": ("Across proposed (non-control) arms, hidden-wrong accepts are "
                              "<=2 and the exact Clopper-Pearson 95% upper bound is <=0.01."),
            "H12_external": ("Unaffiliated external replications remain 0 until a genuinely "
                             "unaffiliated researcher completes the package."),
        },
        "gate_rules": {
            "A": ("PASS iff H2 all; PARTIAL iff >=4 of 5 core checks; else FAIL."),
            "B": ("PARTIAL iff H3 all (bounded by the declared relation grammar); else FAIL. "
                  "Never unqualified PASS because the grammar is declared by the experimenter."),
            "C": ("PASS iff H4 all; PARTIAL iff gain>0 and stationary no-loss; else FAIL."),
            "D": ("PASS iff all six sub-criteria; PARTIAL iff >=3; else FAIL. A better final "
                  "score alone is insufficient."),
            "E": ("PASS iff H6 all; PARTIAL iff >=3 of 5; else FAIL."),
            "F": ("PARTIAL iff H7 all (bounded by the declared primitive grammar); else FAIL."),
            "G": ("PASS iff H8; PARTIAL iff one of the two conditions; else FAIL."),
            "H": ("PASS iff H9; PARTIAL iff one equal-solve efficiency win; else FAIL."),
            "I": ("PARTIAL iff H10 (one additional constructed domain); else FAIL."),
            "J": "BLOCKED while external replications = 0.",
        },
        "statistics": {
            "proportions": "Wilson 95% interval",
            "paired_tests": "exact two-sided sign test on paired wins/losses",
            "multiple_comparisons": "Holm-Bonferroni within each gate's contrast family",
            "false_positive_bound": "exact one-sided Clopper-Pearson 95% upper bound",
            "minimum_meaningful_effects": {
                "solve_absolute": 0.05,
                "solve_gate_A": 0.70,
                "ops_relative": 0.20,
                "false_alarm_absolute": 0.10,
                "detection_delay_tasks": 3,
                "recovery_tasks": 4,
            },
            "power": ("12 independent confirm seeds give a two-sided sign-test p=0.000488 at "
                      "12-0; 24 paired streams give p<1e-6 at 24-0. No optional stopping."),
        },
        "stopping_rules": {
            "single_confirmatory_run": True,
            "no_retry_until_pass": True,
            "invalid_attempt_protocol": ("If a code bug invalidates the run, move the frozen "
                                         "prereg and partial evidence into ATTEMPTn_INVALID/ and "
                                         "freeze a new version with a new held-out seed set."),
            "preserve_negative_results": True,
        },
        "novelty_tests": {
            "schema": ("A relation is a NEW_SCHEMA_FAMILY only if no SELF_DIAG or FIXED_FACTOR "
                       "program matches it on 24 fresh witness inputs; multiplicative NESTED "
                       "compositions are classified NEW_TERM, not NEW_SCHEMA_FAMILY."),
            "primitive": ("A primitive is novel if it is order-dependent on a witness pair or "
                          "no single/pair catalog monomial matches it on 64 witness inputs."),
            "warning": "witness-level novelty is not a proof of non-expressibility.",
        },
        "code_hashes": source_hashes(),
        "code_hash_rule": "confirmatory runner refuses to start on any mismatch",
        "external_replications": 0,
        "model_calls": 0,
        "authorization": "AGENT PROPOSES -> CAIN DECIDES -> MCPGATE ENFORCES -> SYSTEM EXECUTES -> EVIDENCE REMEMBERS",
    }
    canon = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    payload["prereg_payload_sha256"] = hashlib.sha256(canon).hexdigest()
    p = freeze(OUT / "PRIM30_PREREGISTRATION.json", payload)
    file_hash = sha256_file(p)
    print("frozen", p)
    print("payload_sha256", payload["prereg_payload_sha256"])
    print("file_sha256", file_hash)
    return p


if __name__ == "__main__":
    main()
