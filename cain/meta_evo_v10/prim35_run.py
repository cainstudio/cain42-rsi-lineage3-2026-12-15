"""RSI-PRIM-35 orchestrator: active identifiability probes."""
from __future__ import annotations

import argparse
import json
import pathlib
import time

from cain.meta_evo_v10.prim30_core import STATUS, sha256_file, sign_test
from cain.meta_evo_v10.prim30_regime import (
    build_inherited_library, make_schedule, precompute_outcomes,
)
from cain.meta_evo_v10.prim33_run import (
    NEW_ORDER_S5, T3DR_PHI, CONFIRM_SEEDS as P33_SEEDS,
)
from cain.meta_evo_v10.prim33_adaptive import AdaptiveWindowController, simulate_aw
from cain.meta_evo_v10.prim34_guard import summarize
from cain.meta_evo_v10.prim35_active import gen_with_fns, simulate_posthoc

REPO = pathlib.Path("/root/cain-studio-platform")
OUT = REPO / "CAIN42_RSI_PRIM35_ACTIVE_PROBES_2026-12-13"
STUDY_ID = "RSI-PRIM-35-ACTIVE-IDENTIFIABILITY-PROBES"

CONFIRM_SEEDS = [774001, 774002, 774003, 774004, 774005, 774006,
                 774007, 774008, 774009, 774010, 774011, 774012]
S5_SEEDS = [999001, 999002, 999003, 999004, 999005, 999006]
PARAMS = {"w_short": 4, "w_long": 64, "drift": 0.05, "threshold": 3.0,
          "recovery_len": 12}

SOURCE_FILES = [
    "cain/meta_evo_v10/prim30_core.py",
    "cain/meta_evo_v10/prim30_discovery.py",
    "cain/meta_evo_v10/prim30_schemas.py",
    "cain/meta_evo_v10/prim30_families.py",
    "cain/meta_evo_v10/prim30_compose.py",
    "cain/meta_evo_v10/prim30_regime.py",
    "cain/meta_evo_v10/prim30_experiments.py",
    "cain/meta_evo_v10/prim31_coverage.py",
    "cain/meta_evo_v10/prim31_run.py",
    "cain/meta_evo_v10/prim32_control.py",
    "cain/meta_evo_v10/prim32_run.py",
    "cain/meta_evo_v10/prim33_adaptive.py",
    "cain/meta_evo_v10/prim33_run.py",
    "cain/meta_evo_v10/prim34_guard.py",
    "cain/meta_evo_v10/prim35_active.py",
    "cain/meta_evo_v10/prim35_freeze.py",
    "cain/meta_evo_v10/prim35_run.py",
]


def source_hashes():
    return {p: sha256_file(REPO / p) for p in SOURCE_FILES if (REPO / p).exists()}


def check_prereg():
    p = OUT / "PRIM35_PREREGISTRATION.json"
    if not p.exists():
        raise SystemExit("missing frozen PRIM-35 preregistration")
    pre = json.loads(p.read_text())
    hashes = source_hashes()
    for k, v in pre.get("code_hashes", {}).items():
        if hashes.get(k) != v:
            raise SystemExit(f"source hash mismatch {k}")
    return pre


def make_streams(seeds, templates=("S1", "S2"), n_blocks=9, block_len=6,
                 cap=300_000):
    from cain.meta_evo_v10.prim30_regime import SCHEDULE_TEMPLATES
    if "S5" not in SCHEDULE_TEMPLATES:
        SCHEDULE_TEMPLATES["S5"] = NEW_ORDER_S5
    c0, c1, c2, _p, _ops = build_inherited_library()
    data = []
    for tmpl in templates:
        for s in seeds:
            blocks = make_schedule(tmpl, s, n_blocks=n_blocks, block_len=block_len)
            tasks, labels, fns = gen_with_fns(blocks, s)
            out = precompute_outcomes(tasks, labels, c0, cap=cap,
                                      basis_c1=c1, basis_c2=c2)
            data.append({"template": tmpl, "seed": s, "outcomes": out,
                         "labels": labels, "fns": fns})
    return data


def run_arms(streams):
    arms = {"AW": [], "ACTIVE": [], "PASSIVE": []}
    for st in streams:
        rows = simulate_aw(AdaptiveWindowController(T3DR_PHI, seed=11, **PARAMS),
                           st["outcomes"], st["labels"])
        arms["AW"].append(summarize(rows, st["labels"]))
        for mode in ("active", "passive"):
            rows, m = simulate_posthoc({**T3DR_PHI, **PARAMS}, st["outcomes"],
                                       st["labels"], st["fns"], mode=mode,
                                       max_queries=1)
            arms[mode.upper()].append(m)
    return arms


def agg(arms):
    out = {}
    for name, ms in arms.items():
        n = sum(m["n"] for m in ms)
        out[name] = {
            "n": n,
            "solve_rate": sum(m["solve_rate"] * m["n"] for m in ms) / n,
            "false_positives": sum(m["false_positives"] for m in ms),
            "false_alarm_rate": sum(m["false_alarm_rate"] for m in ms) / len(ms),
            "ops_per_task": sum(m["ops_per_task"] for m in ms) / len(ms),
            "queries": sum(m.get("queries", 0) for m in ms),
            "ambiguous": sum(m.get("ambiguous", 0) for m in ms),
            "witnessed": sum(m.get("witnessed", 0) for m in ms),
            "resolved": sum(m.get("resolved", 0) for m in ms),
            "streams": len(ms),
        }
    return out


def paired(arms, a, b, metric):
    w = l = t = 0
    for x, y in zip(arms[a], arms[b]):
        xv, yv = x[metric], y[metric]
        if metric in ("false_alarm_rate", "ops_per_task", "false_positives"):
            w += int(xv < yv); l += int(xv > yv)
        else:
            w += int(xv > yv); l += int(xv < yv)
        t += int(xv == yv)
    return {"wins": w, "losses": l, "ties": t, "n": len(arms[a]),
            "p_exact": sign_test(w, l)}


def decide(hold, s5):
    h, s = agg(hold), agg(s5)
    h1 = h["ACTIVE"]["false_positives"] <= 0.20 * max(1, h["AW"]["false_positives"])
    h2 = (h["ACTIVE"]["solve_rate"] >= h["AW"]["solve_rate"] - 0.01
          and h["ACTIVE"]["false_alarm_rate"] <= h["AW"]["false_alarm_rate"] + 0.02)
    h3 = (h["ACTIVE"]["witnessed"] > 0
          and h["ACTIVE"]["resolved"] >= 0.80 * h["ACTIVE"]["witnessed"])
    h4 = h["ACTIVE"]["false_positives"] < max(1, h["PASSIVE"]["false_positives"]) or \
        (h["ACTIVE"]["false_positives"] == 0 and h["PASSIVE"]["false_positives"] == 0
         and h["ACTIVE"]["resolved"] > h["PASSIVE"]["resolved"])
    h5 = (s["ACTIVE"]["solve_rate"] >= s["AW"]["solve_rate"] - 0.01
          and s["ACTIVE"]["false_alarm_rate"] <= s["AW"]["false_alarm_rate"] + 0.02)
    gates = {"H1_fp_reduction": h1, "H2_solve_fa_preserved": h2,
             "H3_resolution_rate": h3, "H4_beats_random_probe": h4,
             "H5_s5_preserved": h5}
    passed = sum(gates.values())
    verdict = ("ACTIVE_IDENTIFIABILITY_PROBES_SUPPORTED" if all(gates.values())
               else "PARTIAL_ACTIVE_PROBES" if h1 and h2 and h3
               else "ACTIVE_PROBES_NOT_SUPPORTED")
    return {"gates": gates, "verdict": verdict, "hold": h, "s5": s}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--confirm", action="store_true")
    args = ap.parse_args()
    if not (args.smoke or args.confirm):
        ap.error("choose --smoke or --confirm")
    OUT.mkdir(parents=True, exist_ok=True)
    pre = check_prereg() if args.confirm else None
    seeds = CONFIRM_SEEDS if args.confirm else CONFIRM_SEEDS[:2]
    s5 = S5_SEEDS if args.confirm else S5_SEEDS[:1]
    nb, bl = (4, 5) if args.smoke else (9, 6)
    t0 = time.time()

    hold = make_streams(seeds, ("S1", "S2"), nb, bl)
    s5s = make_streams(s5, ("S5",), nb, bl)
    arms_hold = run_arms(hold)
    arms_s5 = run_arms(s5s)
    dec = decide(arms_hold, arms_s5)
    wall = time.time() - t0

    results = {
        "schema": "cain42.rsi_prim35.results.v1",
        "study_id": STUDY_ID,
        "status_line": STATUS,
        "prereg_sha256": pre.get("prereg_payload_sha256") if pre else None,
        "mode": "confirm" if args.confirm else "smoke",
        "seeds": {"confirm": seeds, "s5": s5},
        "params": PARAMS,
        "aggregates": {"hold": dec["hold"], "s5": dec["s5"]},
        "paired": {
            "hold_solve_ACTIVE_vs_AW": paired(arms_hold, "ACTIVE", "AW", "solve_rate"),
            "hold_fp_ACTIVE_vs_AW": paired(arms_hold, "ACTIVE", "AW", "false_positives"),
            "hold_fa_ACTIVE_vs_AW": paired(arms_hold, "ACTIVE", "AW", "false_alarm_rate"),
            "s5_solve_ACTIVE_vs_AW": paired(arms_s5, "ACTIVE", "AW", "solve_rate"),
        },
        "decision": {"gates": dec["gates"], "verdict": dec["verdict"]},
        "wall_seconds": wall,
        "external_replications": 0,
        "model_calls": 0,
    }
    (OUT / "PRIM35_RESULTS.json").write_text(json.dumps(results, indent=1) + "\n")
    (OUT / "PRIM35_ROWS.json").write_text(json.dumps({
        "hold": arms_hold, "s5": arms_s5,
    }, indent=1) + "\n")
    (OUT / "PRIM35_GATE_TABLE.json").write_text(
        json.dumps({"gates": dec["gates"], "verdict": dec["verdict"]}, indent=1) + "\n")
    print(json.dumps({"gates": dec["gates"], "verdict": dec["verdict"]}, indent=1))
    print("wall", round(wall, 1))


if __name__ == "__main__":
    main()
