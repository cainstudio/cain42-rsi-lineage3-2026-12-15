"""Freeze the RSI-PRIM-33 preregistration exactly once."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import pathlib
import subprocess
import sys

REPO = pathlib.Path("/root/cain-studio-platform")
OUT = REPO / "CAIN42_RSI_PRIM33_ADAPTIVE_WINDOW_2026-12-13"
sys.path.insert(0, str(REPO))

from cain.meta_evo_v10.prereg_guard import freeze  # noqa: E402
from cain.meta_evo_v10.prim30_core import STATUS, sha256_file  # noqa: E402
from cain.meta_evo_v10.prim33_run import (  # noqa: E402
    DEV_SEEDS, CONFIRM_SEEDS, INDEP_SEEDS, S5_SEEDS, SOURCE_FILES,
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
        "schema": "cain42.rsi_prim33.preregistration.v1",
        "organization": "FIRME AI CORPORATION",
        "study_id": STUDY_ID,
        "attempt": 1,
        "status_line": STATUS,
        "frozen_at": now,
        "parent_commit": "a64284c6d",
        "head_commit_at_freeze": git("rev-parse", "HEAD"),
        "question": (
            "Can a two-timescale adaptive window with a CUSUM change detector retain "
            "the PRIM-32 S1/S2/S3 false-alarm gain, recover short-regime adaptation "
            "on a new S5 order, and preserve capability coverage including STATEFUL?"
        ),
        "predecessor": {
            "study": "RSI-PRIM-32-DEFAULT-RELATIVE-COVERAGE-AND-HARD-BUDGET",
            "verdict": "COVERAGE_AND_INHERITANCE_NOT_SUPPORTED",
            "exact_failure": ("Global window=128 preserved reliability but lost the ADD "
                              "regime on S4 (0.43 vs 0.92) and S4 solve 0.782 vs 0.853."),
        },
        "partitions": {
            "dev_seeds": DEV_SEEDS,
            "confirm_seeds": CONFIRM_SEEDS,
            "independent_s3_seeds": INDEP_SEEDS,
            "new_s5_seeds": S5_SEEDS,
            "dev_orders": ["S1", "S2", "D4 (S4-like reordered order)"],
            "confirm_orders": ["S1", "S2", "S3", "S5 (not used in development)"],
            "rule": ("PRIM-33 confirm seeds are disjoint from PRIM-30/31/32. S5 is a new "
                     "order; D4 is only a development probe."),
        },
        "new_mechanisms": {
            "cusum": ("CUSUM on the per-task success stream; baseline is the long-window "
                      "mean, drift=0.05..0.10, threshold=1.5..3.0."),
            "two_timescale_score": ("During recovery, score = 0.7*short-window estimate + "
                                    "0.3*long-window estimate, so a short window adapts "
                                    "without forgetting a capability like PRIMITIVE/STATEFUL."),
            "full_portfolio": "max_tries is raised to 10 so a capability is not dropped.",
            "selection": ("Grid over short {4,8,16}, long {64,128}, drift {0.05,0.10}, "
                          "threshold {1.5,2.0,2.5,3.0}, recovery {6,12,18}; default-relative "
                          "per-regime constraint, no regime may fall >0.05 below default."),
        },
        "hypotheses": {
            "H1_preserve_S1S2": ("AW solve >= S2 - 0.01 and (FA <= S2 - 0.05 or solve >= "
                                 "S2 + 0.02) on 12 seeds x S1/S2."),
            "H2_independent_S3": "Same with solve >= S2 - 0.02 on 6 S3 seeds.",
            "H3_new_S5": "Same with solve >= S2 - 0.02 on 6 new S5 seeds.",
            "H4_recover_vs_global128": ("On S5, AW solve >= global128 + 0.05 or (within "
                                        "0.01 and FA <= global128 - 0.05)."),
            "H5_fp_probe": "0 false positives on the two known PRIM-31/32 failure tasks.",
        },
        "gate_rules": {
            "PASS": "all H1-H5 -> ADAPTIVE_WINDOW_CHANGE_DETECTION_SUPPORTED",
            "PARTIAL": "H1-H3,H5 and not H4 -> PARTIAL_ADAPTIVE_WINDOW",
            "FAIL": "otherwise -> ADAPTIVE_WINDOW_NOT_SUPPORTED",
        },
        "statistics": {
            "paired_tests": "exact two-sided sign test AW vs S2 per stream",
            "confidence": "Wilson 95% for proportions",
            "minimum_meaningful_effect": {"solve": 0.02, "false_alarm": 0.05,
                                          "recovery_vs_global": 0.05},
            "power": "24 hold streams; 6 S3; 6 S5",
        },
        "stopping_rules": {"single_confirmatory_run": True,
                           "no_retry_until_pass": True,
                           "preserve_negative_results": True},
        "operation_budgets": {"stream_cap": 300_000, "wall_target_seconds": 900},
        "code_hashes": source_hashes(),
        "code_hash_rule": "confirmatory runner refuses to start on any mismatch",
        "external_replications": 0,
        "model_calls": 0,
        "authorization": "AGENT PROPOSES -> CAIN DECIDES -> MCPGATE ENFORCES -> SYSTEM EXECUTES -> EVIDENCE REMEMBERS",
    }
    canon = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    payload["prereg_payload_sha256"] = hashlib.sha256(canon).hexdigest()
    p = freeze(OUT / "PRIM33_PREREGISTRATION.json", payload)
    print("frozen", p)
    print("payload_sha256", payload["prereg_payload_sha256"])
    print("file_sha256", sha256_file(p))


if __name__ == "__main__":
    main()
