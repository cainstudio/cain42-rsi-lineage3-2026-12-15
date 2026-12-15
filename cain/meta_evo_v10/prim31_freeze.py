"""Freeze the RSI-PRIM-31 preregistration exactly once."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import pathlib
import subprocess
import sys

REPO = pathlib.Path("/root/cain-studio-platform")
OUT = REPO / "CAIN42_RSI_PRIM31_COVERAGE_2026-12-13"
sys.path.insert(0, str(REPO))

from cain.meta_evo_v10.prereg_guard import freeze  # noqa: E402
from cain.meta_evo_v10.prim30_core import STATUS, sha256_file  # noqa: E402
from cain.meta_evo_v10.prim31_run import (  # noqa: E402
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
        "schema": "cain42.rsi_prim31.preregistration.v1",
        "organization": "FIRME AI CORPORATION",
        "study_id": STUDY_ID,
        "attempt": 1,
        "status_line": STATUS,
        "frozen_at": now,
        "parent_commit": "e93fbcbb1",
        "head_commit_at_freeze": git("rev-parse", "HEAD"),
        "question": (
            "Can a third-order controller that is explicitly constrained to preserve "
            "capability coverage across every regime type the task grammar can generate "
            "avoid PRIM-30's independent-family failure, generalize to a new regime order, "
            "and retain a reliability gain without sacrificing solve rate -- and can a "
            "sub-invention trigger recover from an inherited-library miss on new factor "
            "pairs?"
        ),
        "predecessor": {
            "study": "RSI-PRIM-30-OPEN-INVENTION-AND-THIRD-ORDER-SELF-EVOLUTION",
            "verdict": "BOUNDED_RESIDUAL_AND_RECURSIVE_COMPOSITION_SUPPORTED · THIRD-ORDER_RSI_NOT_GENERALIZED",
            "exact_failure": ("PRIM-30 T3 disabled enable_primitive because no STATEFUL block "
                              "appeared in development; on independent S3 it lost 10.3 solve points."),
            "frozen_control_policy": {
                "window": 16, "lambda_cost": 0.000002, "explore": 0.08,
                "epsilon": 0.0, "alloc_cap": 400000, "max_tries": 9,
                "enable_relation": True, "enable_primitive": False,
                "routing": "quotient_first", "hysteresis": 0.0,
            },
        },
        "partitions": {
            "dev_seeds": DEV_SEEDS,
            "confirm_seeds": CONFIRM_SEEDS,
            "independent_s3_seeds": INDEP_SEEDS,
            "new_s4_seeds": S4_SEEDS,
            "probe_seed": PROBE_SEED,
            "rule": ("Development selects the coverage-constrained policy. Confirm seeds are "
                     "used once. S3 and S4 are independent regime orders not used in selection. "
                     "The PRIM-31 confirm seeds are disjoint from PRIM-30."),
        },
        "new_mechanisms": {
            "coverage_probe": ("5 tasks per regime x 9 regimes, generated one regime at a time "
                               "so the online relation tracker sees a pure corpus. A candidate "
                               "may not disable RELATION or PRIMITIVE if doing so loses >0.05 "
                               "probe solve on any regime."),
            "per_regime_constraint": ("A candidate must stay within 10% of the best fixed "
                                      "strategy on every development regime and within 0.005 "
                                      "overall dev solve."),
            "budgeted_portfolio": "T3C at 1x/2x/5x the best frozen controller's ops/task.",
            "sub_invention_trigger": ("Anchor-prescreened library lookup; on a miss, bounded "
                                      "flat operator search. No change to PRIM-30 engines."),
        },
        "hypotheses": {
            "H1_preserve_S1S2": ("T3C solve >= S2_DEFAULT - 0.01 and (false alarms <= S2 - 0.10 "
                                 "or solve >= S2 + 0.02) on 12 seeds x S1/S2."),
            "H2_independent_S3": ("T3C solve >= S2_DEFAULT - 0.02 and (false alarms <= S2 - 0.10 "
                                  "or solve >= S2 + 0.02) on 6 independent S3 seeds."),
            "H3_new_S4": ("T3C solve >= S2_DEFAULT - 0.02 and (false alarms <= S2 - 0.10 or "
                          "solve >= S2 + 0.02) on 6 new S4 seeds (a regime order not used in "
                          "development or PRIM-30)."),
            "H4_budget_2x": ("A budgeted T3C at <=2x the best frozen controller's ops/task "
                             "solves >= best frozen + 0.05."),
            "H5_sub_invention": ("Library + trigger solves >=0.80 of D4 new-factor-pair tasks; "
                                 "library-only <=0.05; trigger ops <=1.20x flat search."),
            "H6_soundness": "0 false positives for T3C across all streams.",
        },
        "gate_rules": {
            "PASS": "all H1-H6",
            "PARTIAL": ("H1, H2, H3 and H5 hold but H4 fails -> "
                        "PARTIAL_COVERAGE_THIRD_ORDER"),
            "FAIL": "otherwise -> COVERAGE_THIRD_ORDER_NOT_SUPPORTED",
        },
        "statistics": {
            "paired_tests": "exact two-sided sign test on T3C vs S2 per stream",
            "multiple_comparisons": "Holm-Bonferroni across hold/S3/S4 solve contrasts",
            "confidence": "Wilson 95% for proportions",
            "minimum_meaningful_effect": {"solve": 0.02, "false_alarm": 0.10,
                                          "budget_solve": 0.05, "sub_invention_solve": 0.80},
            "power": "24 hold streams; 6 S3; 6 S4",
        },
        "stopping_rules": {
            "single_confirmatory_run": True,
            "no_retry_until_pass": True,
            "preserve_negative_results": True,
        },
        "operation_budgets": {
            "stream_strategy_cap": 300_000,
            "sub_invention_cap": 2_000_000,
            "total_wall_target_seconds": 900,
        },
        "code_hashes": source_hashes(),
        "code_hash_rule": "confirmatory runner refuses to start on any mismatch",
        "external_replications": 0,
        "model_calls": 0,
        "authorization": "AGENT PROPOSES -> CAIN DECIDES -> MCPGATE ENFORCES -> SYSTEM EXECUTES -> EVIDENCE REMEMBERS",
    }
    canon = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    payload["prereg_payload_sha256"] = hashlib.sha256(canon).hexdigest()
    p = freeze(OUT / "PRIM31_PREREGISTRATION.json", payload)
    print("frozen", p)
    print("payload_sha256", payload["prereg_payload_sha256"])
    print("file_sha256", sha256_file(p))


if __name__ == "__main__":
    main()
