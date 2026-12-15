"""Freeze the RSI-PRIM-32 preregistration exactly once."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import pathlib
import subprocess
import sys

REPO = pathlib.Path("/root/cain-studio-platform")
OUT = REPO / "CAIN42_RSI_PRIM32_COVERAGE_HARD_BUDGET_2026-12-13"
sys.path.insert(0, str(REPO))

from cain.meta_evo_v10.prereg_guard import freeze  # noqa: E402
from cain.meta_evo_v10.prim30_core import STATUS, sha256_file  # noqa: E402
from cain.meta_evo_v10.prim32_run import (  # noqa: E402
    DEV_SEEDS, CONFIRM_SEEDS, INDEP_SEEDS, S4_SEEDS, PROBE_SEED, SOURCE_FILES,
    source_hashes, STUDY_ID,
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
        "schema": "cain42.rsi_prim32.preregistration.v1",
        "organization": "FIRME AI CORPORATION",
        "study_id": STUDY_ID,
        "attempt": 1,
        "status_line": STATUS,
        "frozen_at": now,
        "parent_commit": "7d4793009",
        "head_commit_at_freeze": git("rev-parse", "HEAD"),
        "question": (
            "Can default-relative capability coverage select an eligible third-order "
            "policy that preserves solve and reduces false regime alarms on S1/S2, an "
            "independent S3 order, and a new S4 order; can a hard per-task budget be "
            "enforced with an upper-bound cost model; can the two PRIM-31 false positives "
            "be rejected; and can a triggered program be inherited and reused at much "
            "lower cost?"
        ),
        "predecessor": {
            "study": "RSI-PRIM-31-COVERAGE-CONSTRAINED-THIRD-ORDER",
            "verdict": "COVERAGE_THIRD_ORDER_NOT_SUPPORTED",
            "exact_failure": ("No candidate was eligible because coverage was measured "
                              "against 90% of the best fixed strategy per regime; the "
                              "default itself cannot meet that on MIX/UNSEEN."),
            "known_false_positives": [
                {"template": "S2", "seed": 771006, "task_index": 34, "regime": "NOISE",
                 "strategy": "LINEAR", "issue": "spurious (min//range) linear term"},
                {"template": "S2", "seed": 771008, "task_index": 32, "regime": "NOISE",
                 "strategy": "LINEAR", "issue": "spurious (min//range) linear term"},
            ],
        },
        "partitions": {
            "dev_seeds": DEV_SEEDS,
            "confirm_seeds": CONFIRM_SEEDS,
            "independent_s3_seeds": INDEP_SEEDS,
            "new_s4_seeds": S4_SEEDS,
            "probe_seed": PROBE_SEED,
            "rule": ("PRIM-32 confirm seeds are disjoint from PRIM-30/31. The two known "
                     "PRIM-31 failures are permanent probes, not PRIM-32 confirm seeds."),
        },
        "new_mechanisms": {
            "default_relative_coverage": ("Candidate per-regime solve must be no more than "
                                          "0.05 below the current default on every dev and "
                                          "probe regime; no strategy that uniquely solves a "
                                          "probe task may be disabled."),
            "failure_probes": ("Two known PRIM-31 NOISE/LINEAR false positives are in the "
                               "probe battery; the selected policy must have 0 false positives "
                               "on them."),
            "hard_budget": ("Upper-bound per-strategy cost from the probe battery; a strategy "
                            "is skipped if its bound exceeds the remaining budget."),
            "inheritance": ("A triggered new-pair program is added to the lineage library and "
                            "reused on a second task with the same new pair."),
        },
        "hypotheses": {
            "H1_preserve_S1S2": ("T3DR is eligible (not fallback) and solve >= S2 - 0.01 and "
                                 "(false alarms <= S2 - 0.05 or solve >= S2 + 0.02) on 12 "
                                 "seeds x S1/S2."),
            "H2_independent_S3": ("Same condition on 6 independent S3 seeds, with solve >= "
                                  "S2 - 0.02."),
            "H3_new_S4": ("Same condition on 6 new S4 seeds, with solve >= S2 - 0.02."),
            "H4_hard_budget_2x": ("Budgeted T3DR at 2x best frozen ops has realized ops "
                                 "<=2.1x and solves >= best frozen + 0.05."),
            "H5_inheritance": ("Inherited program solves >=0.80 of second same-pair tasks and "
                               "costs <=0.50x flat search."),
            "H6_fp_probe": "0 false positives on the two known PRIM-31 failure tasks.",
        },
        "gate_rules": {
            "PASS": "all H1-H6",
            "PARTIAL": ("H1, H2, H3, H5, H6 hold but H4 fails -> "
                        "PARTIAL_COVERAGE_AND_INHERITANCE"),
            "FAIL": "otherwise -> COVERAGE_AND_INHERITANCE_NOT_SUPPORTED",
        },
        "statistics": {
            "paired_tests": "exact two-sided sign test T3DR vs S2 per stream",
            "confidence": "Wilson 95% for proportions",
            "minimum_meaningful_effect": {"solve": 0.02, "false_alarm": 0.05,
                                          "budget_solve": 0.05,
                                          "inheritance_ops_ratio": 0.50},
            "power": "24 hold streams; 6 S3; 6 S4; 48 inheritance tasks",
        },
        "stopping_rules": {
            "single_confirmatory_run": True,
            "no_retry_until_pass": True,
            "preserve_negative_results": True,
        },
        "operation_budgets": {"stream_cap": 300_000, "inheritance_cap": 2_000_000,
                              "wall_target_seconds": 900},
        "code_hashes": source_hashes(),
        "code_hash_rule": "confirmatory runner refuses to start on any mismatch",
        "external_replications": 0,
        "model_calls": 0,
        "authorization": "AGENT PROPOSES -> CAIN DECIDES -> MCPGATE ENFORCES -> SYSTEM EXECUTES -> EVIDENCE REMEMBERS",
    }
    canon = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    payload["prereg_payload_sha256"] = hashlib.sha256(canon).hexdigest()
    p = freeze(OUT / "PRIM32_PREREGISTRATION.json", payload)
    print("frozen", p)
    print("payload_sha256", payload["prereg_payload_sha256"])
    print("file_sha256", sha256_file(p))


if __name__ == "__main__":
    main()
