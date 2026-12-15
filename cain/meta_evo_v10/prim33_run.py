"""RSI-PRIM-33: adaptive-window third-order control with CUSUM change detection.

Development contains S1/S2 plus an S4-like reordered order.  Confirmation uses
fresh S1/S2 seeds, independent S3, and a new S5 order that was not used in
development.  The controller must retain the PRIM-32 false-alarm gain and
recover the short-regime adaptation that the global window=128 lost.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import time

from cain.meta_evo_v10.prim30_core import STATUS, sha256_file, sign_test
from cain.meta_evo_v10.prim30_regime import (
    DEFAULT_PHI, PortfolioController, Frozen, STRATEGIES, build_inherited_library,
    generate_stream, make_schedule, metrics as regime_metrics, oracle_rows,
    precompute_outcomes, simulate,
)
from cain.meta_evo_v10.prim31_run import PRIM30_PHI
from cain.meta_evo_v10.prim33_adaptive import (
    AdaptiveWindowController, per_regime, simulate_aw,
)

REPO = pathlib.Path("/root/cain-studio-platform")
OUT = REPO / "CAIN42_RSI_PRIM33_ADAPTIVE_WINDOW_2026-12-13"
STUDY_ID = "RSI-PRIM-33-ADAPTIVE-WINDOW-CHANGE-DETECTION"

DEV_SEEDS = [663001, 663002, 663003, 663004, 663005, 663006]
CONFIRM_SEEDS = [773001, 773002, 773003, 773004, 773005, 773006,
                 773007, 773008, 773009, 773010, 773011, 773012]
INDEP_SEEDS = [995001, 995002, 995003, 995004, 995005, 995006]
S5_SEEDS = [997001, 997002, 997003, 997004, 997005, 997006]

# S4-like development order (the failure PRIM-32 exposed)
DEV_ORDER_D4 = ["STATEFUL", "EXACT", "UNSEEN", "BREAK", "ADD", "MIX",
                "SCHEMA", "NOISE", "ADV", "EXACT"]
# New confirmatory order: short ADD early, STATEFUL after a short block
NEW_ORDER_S5 = ["EXACT", "ADD", "NOISE", "STATEFUL", "BREAK", "UNSEEN",
                "MIX", "SCHEMA", "ADV", "EXACT"]

# PRIM-32 selected global-window policy (frozen control)
T3DR_PHI = {"window": 128, "lambda_cost": 0.000002, "explore": 0.08,
            "epsilon": 0.0, "alloc_cap": 400000, "max_tries": 9,
            "enable_relation": True, "enable_primitive": True,
            "routing": "score", "hysteresis": 0.0}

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
    "cain/meta_evo_v10/prim33_freeze.py",
    "cain/meta_evo_v10/prim33_run.py",
]


def source_hashes():
    return {p: sha256_file(REPO / p) for p in SOURCE_FILES if (REPO / p).exists()}


def check_prereg():
    p = OUT / "PRIM33_PREREGISTRATION.json"
    if not p.exists():
        raise SystemExit("missing frozen PRIM-33 preregistration")
    pre = json.loads(p.read_text())
    hashes = source_hashes()
    for k, v in pre.get("code_hashes", {}).items():
        if hashes.get(k) != v:
            raise SystemExit(f"source hash mismatch {k}")
    return pre


def make_streams(seeds, templates=("S1", "S2"), n_blocks=9, block_len=6,
                 cap=300_000):
    from cain.meta_evo_v10.prim30_regime import SCHEDULE_TEMPLATES
    if "D4" not in SCHEDULE_TEMPLATES:
        SCHEDULE_TEMPLATES["D4"] = DEV_ORDER_D4
    if "S5" not in SCHEDULE_TEMPLATES:
        SCHEDULE_TEMPLATES["S5"] = NEW_ORDER_S5
    c0, c1, c2, _p, _ops = build_inherited_library()
    data = []
    for tmpl in templates:
        for s in seeds:
            blocks = make_schedule(tmpl, s, n_blocks=n_blocks, block_len=block_len)
            tasks, labels = generate_stream(blocks, s)
            out = precompute_outcomes(tasks, labels, c0, cap=cap,
                                      basis_c1=c1, basis_c2=c2)
            data.append({"template": tmpl, "seed": s, "outcomes": out,
                         "labels": labels})
    return data


def run_arm(name, st, ctrl, aw=False):
    rows = simulate_aw(ctrl, st["outcomes"], st["labels"]) if aw else \
        simulate(ctrl, st["outcomes"], st["labels"])
    m = regime_metrics(rows, st["labels"], oracle_rows(st["outcomes"]))
    m["per_regime"] = per_regime(rows)
    m["detections"] = list(getattr(ctrl, "detections", []))
    return m


def eval_all(streams, aw_ctrl, budgets=None):
    arms = {
        "FROZEN_EXACT_C1": Frozen("EXACT_C1"),
        "S2_DEFAULT": PortfolioController(STRATEGIES, DEFAULT_PHI, seed=11),
        "T3_PRIM30": PortfolioController(STRATEGIES, PRIM30_PHI, seed=11),
        "T3DR_GLOBAL128": PortfolioController(STRATEGIES, T3DR_PHI, seed=11),
        "AW": aw_ctrl,
        "AW_ALWAYS_SHORT": AdaptiveWindowController(
            T3DR_PHI, seed=11, w_short=8, w_long=8, drift=99, threshold=99),
    }
    out = {k: [] for k in arms}
    for st in streams:
        for name, ctrl in arms.items():
            out[name].append(run_arm(name, st, ctrl, aw=isinstance(ctrl, AdaptiveWindowController)))
    return out


def agg(res):
    out = {}
    for n, ms in res.items():
        out[n] = {
            "solve_rate": sum(m["solve_rate"] for m in ms) / len(ms),
            "ops_per_task": sum(m["ops_per_task"] for m in ms) / len(ms),
            "false_alarm_rate": sum(m["false_alarm_rate"] for m in ms) / len(ms),
            "detection_delay": sum(m["mean_detection_delay"] for m in ms) / len(ms),
            "recovery": sum(m["mean_recovery"] for m in ms) / len(ms),
            "false_positives": sum(m["false_positives"] for m in ms) / len(ms),
            "detections": sum(len(m.get("detections", [])) for m in ms) / len(ms),
            "per_regime": _mean_per(ms),
            "n": len(ms),
        }
    return out


def _mean_per(ms):
    d = {}
    for m in ms:
        for k, v in m["per_regime"].items():
            d.setdefault(k, []).append(v)
    return {k: sum(v) / len(v) for k, v in d.items()}


def select_aw(dev_streams):
    # default-relative baseline
    base = eval_all(dev_streams, AdaptiveWindowController(T3DR_PHI, seed=7))
    base_solve = agg(base)["S2_DEFAULT"]["solve_rate"]
    base_per = agg(base)["S2_DEFAULT"]["per_regime"]
    grid = []
    for ws in (4, 8, 16):
        for wl in (64, 128):
            for drift in (0.05, 0.10):
                for thr in (1.5, 2.0, 2.5, 3.0):
                    for rec in (6, 12, 18):
                        grid.append({"w_short": ws, "w_long": wl, "drift": drift,
                                     "threshold": thr, "recovery_len": rec})
    best = None
    trials = []
    for p in grid:
        ctrl = AdaptiveWindowController(T3DR_PHI, seed=7, **p)
        res = eval_all(dev_streams, ctrl)
        a = agg(res)["AW"]
        per_bad = {r: (a["per_regime"].get(r, 0), base_per.get(r, 0))
                   for r in base_per
                   if a["per_regime"].get(r, 0) < base_per.get(r, 0) - 0.05}
        ok = a["solve_rate"] >= base_solve - 0.005 and not per_bad
        score = (a["solve_rate"]
                 - 0.05 * a["ops_per_task"] / 100000.0
                 - 0.20 * a["false_alarm_rate"])
        trials.append({"params": p, "eligible": ok, "score": score,
                       "solve": a["solve_rate"], "fa": a["false_alarm_rate"],
                       "per_bad": per_bad})
        if ok and (best is None or score > best[0]):
            best = (score, p, a)
    if best is None:
        return {"w_short": 8, "w_long": 128, "drift": 0.05,
                "threshold": 2.5, "recovery_len": 12}, 0.0, {"fallback": True,
                                                             "trials": trials,
                                                             "base_solve": base_solve,
                                                             "base_per": base_per}
    return best[1], best[0], {"fallback": False, "eligible": True,
                              "base_solve": base_solve, "base_per": base_per,
                              "trials": trials}


def paired(res, a, b, metric="solve_rate"):
    w = l = t = 0
    for x, y in zip(res[a], res[b]):
        xv, yv = x[metric], y[metric]
        if metric in ("ops_per_task", "false_alarm_rate", "detection_delay"):
            w += int(xv < yv); l += int(xv > yv)
        else:
            w += int(xv > yv); l += int(xv < yv)
        t += int(xv == yv)
    return {"wins": w, "losses": l, "ties": t, "p_exact": sign_test(w, l),
            "n": len(res[a])}


def decide(hold, indep, s5, fp_rows, sel):
    A = {"hold": agg(hold), "indep": agg(indep), "s5": agg(s5)}
    h, i, s = A["hold"], A["indep"], A["s5"]

    def ok_solve(a, b, margin, fa_gain):
        return (a["solve_rate"] >= b["solve_rate"] - margin
                and (a["false_alarm_rate"] <= b["false_alarm_rate"] - fa_gain
                     or a["solve_rate"] >= b["solve_rate"] + 0.02))

    h1 = (not sel.get("fallback", True) and ok_solve(h["AW"], h["S2_DEFAULT"], 0.01, 0.05))
    h2 = ok_solve(i["AW"], i["S2_DEFAULT"], 0.02, 0.05)
    h3 = ok_solve(s["AW"], s["S2_DEFAULT"], 0.02, 0.05)
    h4 = (s["AW"]["solve_rate"] >= s["T3DR_GLOBAL128"]["solve_rate"] + 0.05
          or s["AW"]["solve_rate"] >= s["T3DR_GLOBAL128"]["solve_rate"] - 0.01
          and s["AW"]["false_alarm_rate"] <= s["T3DR_GLOBAL128"]["false_alarm_rate"] - 0.05)
    h5 = all(not r["fp"] for r in fp_rows)
    gates = {"H1_preserve_S1S2": h1, "H2_independent_S3": h2,
             "H3_new_S5": h3, "H4_recover_vs_global128": h4,
             "H5_fp_probe": h5}
    passed = sum(gates.values())
    verdict = ("ADAPTIVE_WINDOW_CHANGE_DETECTION_SUPPORTED" if all(gates.values())
               else "PARTIAL_ADAPTIVE_WINDOW" if h1 and h2 and h3 and h5
               else "ADAPTIVE_WINDOW_NOT_SUPPORTED")
    return {"gates": gates, "verdict": verdict, "aggregates": A}


def fp_probe(aw_ctrl):
    from cain.meta_evo_v10.prim32_control import failure_probe_tasks
    c0, c1, c2, _p, _ops = build_inherited_library()
    tasks, labels = failure_probe_tasks()
    out = precompute_outcomes(tasks, labels, c0, cap=300_000,
                              basis_c1=c1, basis_c2=c2)
    rows = simulate_aw(aw_ctrl, out, labels)
    return [{"task": i, "solved": r["solved"], "fp": r["fp"],
             "strategy": r["strategy"]} for i, r in enumerate(rows)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--confirm", action="store_true")
    args = ap.parse_args()
    if not (args.smoke or args.confirm):
        ap.error("choose --smoke or --confirm")
    OUT.mkdir(parents=True, exist_ok=True)
    pre = check_prereg() if args.confirm else None
    seeds = CONFIRM_SEEDS if args.confirm else CONFIRM_SEEDS[:1]
    dev = DEV_SEEDS if args.confirm else DEV_SEEDS[:2]
    indep = INDEP_SEEDS if args.confirm else INDEP_SEEDS[:1]
    s5 = S5_SEEDS if args.confirm else S5_SEEDS[:1]
    nb, bl = (4, 5) if args.smoke else (9, 6)
    t0 = time.time()

    dev_streams = make_streams(dev, ("S1", "S2", "D4"), nb, bl)
    params, score, sel = select_aw(dev_streams)
    print("AW params", params, "fallback", sel.get("fallback"))

    hold = make_streams(seeds, ("S1", "S2"), nb, bl)
    indep_s = make_streams(indep, ("S3",), nb, bl)
    s5_s = make_streams(s5, ("S5",), nb, bl)
    aw = AdaptiveWindowController(T3DR_PHI, seed=11, **params)
    res_hold = eval_all(hold, aw)
    res_indep = eval_all(indep_s, AdaptiveWindowController(T3DR_PHI, seed=11, **params))
    res_s5 = eval_all(s5_s, AdaptiveWindowController(T3DR_PHI, seed=11, **params))
    fp_rows = fp_probe(AdaptiveWindowController(T3DR_PHI, seed=11, **params))
    dec = decide(res_hold, res_indep, res_s5, fp_rows, sel)
    wall = time.time() - t0

    results = {
        "schema": "cain42.rsi_prim33.results.v1",
        "study_id": STUDY_ID,
        "status_line": STATUS,
        "prereg_sha256": pre.get("prereg_payload_sha256") if pre else None,
        "mode": "confirm" if args.confirm else "smoke",
        "seeds": {"confirm": seeds, "dev": dev, "indep": indep, "s5": s5},
        "aw_params": params, "selection": sel,
        "aggregates": dec["aggregates"],
        "paired": {
            "hold_solve_AW_vs_S2": paired(res_hold, "AW", "S2_DEFAULT"),
            "indep_solve_AW_vs_S2": paired(res_indep, "AW", "S2_DEFAULT"),
            "s5_solve_AW_vs_S2": paired(res_s5, "AW", "S2_DEFAULT"),
            "s5_solve_AW_vs_global128": paired(res_s5, "AW", "T3DR_GLOBAL128"),
            "hold_fa_AW_vs_S2": paired(res_hold, "AW", "S2_DEFAULT", "false_alarm_rate"),
        },
        "fp_probe": fp_rows,
        "decision": dec,
        "wall_seconds": wall,
        "external_replications": 0,
        "model_calls": 0,
    }
    (OUT / "PRIM33_RESULTS.json").write_text(json.dumps(results, indent=1) + "\n")
    (OUT / "PRIM33_ROWS.json").write_text(json.dumps({
        "hold": res_hold, "indep": res_indep, "s5": res_s5,
        "fp_probe": fp_rows,
        "dev_selection": sel.to_dict() if hasattr(sel, "to_dict") else sel,
    }, indent=1) + "\n")
    (OUT / "PRIM33_GATE_TABLE.json").write_text(
        json.dumps({"gates": dec["gates"], "verdict": dec["verdict"]}, indent=1) + "\n")
    print(json.dumps({"gates": dec["gates"], "verdict": dec["verdict"]}, indent=1))
    print("wall", round(wall, 1))


if __name__ == "__main__":
    main()
