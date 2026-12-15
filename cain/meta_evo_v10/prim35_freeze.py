"""Freeze the RSI-PRIM-35 preregistration exactly once."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import pathlib
import subprocess
import sys

REPO = pathlib.Path("/root/cain-studio-platform")
OUT = REPO / "CAIN42_RSI_PRIM35_ACTIVE_PROBES_2026-12-13"
sys.path.insert(0, str(REPO))

from cain.meta_evo_v10.prereg_guard import freeze  # noqa: E402
from cain.meta_evo_v10.prim30_core import STATUS, sha256_file  # noqa: E402
from cain.meta_evo_v10.prim35_run import (  # noqa: E402
    CONFIRM_SEEDS, S5_SEEDS, PARAMS, SOURCE_FILES, source_hashes, STUDY_ID,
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
        "schema": "cain42.rsi_prim35.preregistration.v1",
        "organization": "FIRME AI CORPORATION",
        "study_id": STUDY_ID,
        "attempt": 1,
        "status_line": STATUS,
        "frozen_at": now,
        "parent_commit": "b16a189d5",
        "head_commit_at_freeze": git("rev-parse", "HEAD"),
        "question": (
            "Can a single active witness query resolve the hidden-wrong accepts that "
            "PRIM-33's adaptive controller produced, without losing solve or regime "
            "reliability, and does it beat a random-label query at the same budget?"
        ),
        "predecessor": {
            "pilot": "RSI-PRIM-34-POST-DETECTION-VALIDATION-GUARD",
            "pilot_result": ("blanket consensus reduced solve 0.864->0.740; targeted "
                             "override did not reduce false accepts without raising false "
                             "alarms. Both refused registration."),
            "diagnosis": ("The 9 PRIM-33 false accepts are identifiability failures: two "
                          "visible-consistent programs cannot be separated by selection."),
            "pilot_active_result": ("On the 9 known false accepts, a single witness query "
                                    "resolved 9/9; random labels separated only 5/9 within 4."),
        },
        "partitions": {
            "confirm_seeds": CONFIRM_SEEDS,
            "new_s5_seeds": S5_SEEDS,
            "development": "PRIM-33 confirm seeds (773001-773012) used only in the pilot",
            "rule": "PRIM-35 confirm seeds are disjoint from PRIM-30/31/32/33.",
        },
        "mechanism": {
            "policy": "PRIM-33 adaptive window, unchanged routing and false-alarm behavior.",
            "guard": ("Post-hoc: if two visible-consistent programs are accepted, search for "
                      "an input where they disagree, query the environment once, and keep "
                      "the program that matches. If no witness exists, keep the original."),
            "passive_control": "same one-query budget, random input instead of a witness.",
            "accounting": "1 query + 2 operations per witness; all queries counted.",
        },
        "hypotheses": {
            "H1_fp_reduction": ("ACTIVE hidden-wrong accepts <= 0.20 x AW on 12 seeds x S1/S2 "
                                "(at least 80% reduction)."),
            "H2_solve_fa_preserved": ("ACTIVE solve >= AW - 0.01 and false alarms <= AW + 0.02."),
            "H3_resolution_rate": ("At least 80% of witnessed ambiguous accepts are resolved "
                                   "(resolved >= 0.80 x witnessed, witnessed > 0)."),
            "H4_beats_random_probe": ("ACTIVE false accepts < PASSIVE false accepts, or both are "
                                      "zero with ACTIVE resolving at least as many."),
            "H5_s5_preserved": ("On 6 new S5 seeds, ACTIVE solve >= AW - 0.01 and false alarms "
                                "<= AW + 0.02."),
        },
        "gate_rules": {
            "PASS": "all H1-H5 -> ACTIVE_IDENTIFIABILITY_PROBES_SUPPORTED",
            "PARTIAL": "H1-H3 and not H4/H5 -> PARTIAL_ACTIVE_PROBES",
            "FAIL": "otherwise -> ACTIVE_PROBES_NOT_SUPPORTED",
        },
        "statistics": {
            "paired_tests": "exact two-sided sign test ACTIVE vs AW per stream",
            "confidence": "Wilson 95% for proportions",
            "minimum_meaningful_effect": {"fp_reduction": 0.80, "solve": 0.01,
                                          "false_alarm": 0.02, "resolution": 0.80},
            "power": "24 hold streams; 6 S5; 1 query per witness",
        },
        "stopping_rules": {"single_confirmatory_run": True,
                           "no_retry_until_pass": True,
                           "preserve_negative_results": True},
        "operation_budgets": {"stream_cap": 300_000, "query_budget": 1,
                              "wall_target_seconds": 900},
        "code_hashes": source_hashes(),
        "code_hash_rule": "confirmatory runner refuses to start on any mismatch",
        "external_replications": 0,
        "model_calls": 0,
        "authorization": "AGENT PROPOSES -> CAIN DECIDES -> MCPGATE ENFORCES -> SYSTEM EXECUTES -> EVIDENCE REMEMBERS",
    }
    canon = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    payload["prereg_payload_sha256"] = hashlib.sha256(canon).hexdigest()
    p = freeze(OUT / "PRIM35_PREREGISTRATION.json", payload)
    print("frozen", p)
    print("payload_sha256", payload["prereg_payload_sha256"])
    print("file_sha256", sha256_file(p))


if __name__ == "__main__":
    main()
