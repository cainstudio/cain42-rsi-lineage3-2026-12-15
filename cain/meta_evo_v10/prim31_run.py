"""RSI-PRIM-31 orchestrator: coverage-constrained third-order control.

Usage:
  python3 -m cain.meta_evo_v10.prim31_run --smoke
  python3 -m cain.meta_evo_v10.prim31_run --confirm
"""
from __future__ import annotations

import argparse
import json
import pathlib
import time

from cain.meta_evo_v10.prim30_core import Ctx, STATUS, build_basis, build_task, sha256_file
from cain.meta_evo_v10.prim30_regime import (
    DEFAULT_PHI, PortfolioController, Frozen, NonRecAdaptive, RandomCtrl,
    STRATEGIES, build_inherited_library, generate_stream, make_schedule,
    metrics as regime_metrics, oracle_rows, precompute_outcomes, simulate,
)
from cain.meta_evo_v10.prim30_compose import (
    apply_composition_library, discover_operator_sequence, grow_composition_library,
    nested_aff_fn,
)
from cain.meta_evo_v10.prim30_experiments import _depth_train
from cain.meta_evo_v10.prim30_families import DEPTH_PAIRS
from cain.meta_evo_v10.prim31_coverage import (
    build_probe_tasks, coverage_report, probe_outcomes, select_phi_coverage,
    solve_with_trigger, budgeted_phi,
)
from cain.meta_evo_v10.prim30_core import holm, sign_test

REPO = pathlib.Path("/root/cain-studio-platform")
OUT = REPO / "CAIN42_RSI_PRIM31_COVERAGE_2026-12-13"
STUDY_ID = "RSI-PRIM-31-COVERAGE-CONSTRAINED-THIRD-ORDER"

DEV_SEEDS = [661001, 661002, 661003, 661004, 661005, 661006]
CONFIRM_SEEDS = [771001, 771002, 771003, 771004, 771005, 771006,
                 771007, 771008, 771009, 771010, 771011, 771012]
INDEP_SEEDS = [991001, 991002, 991003, 991004, 991005, 991006]
S4_SEEDS = [992001, 992002, 992003, 992004, 992005, 992006]
PROBE_SEED = 550101

REGIME_ORDER_S4 = ["STATEFUL", "EXACT", "UNSEEN", "BREAK", "ADD", "MIX",
                   "SCHEMA", "NOISE", "ADV", "EXACT"]
PRIM30_PHI = {
    "window": 16, "lambda_cost": 0.000002, "explore": 0.08, "epsilon": 0.0,
    "alloc_cap": 400000, "max_tries": 9, "enable_relation": True,
    "enable_primitive": False, "routing": "quotient_first", "hysteresis": 0.0,
}

SOURCE_FILES = [
    "cain/meta_evo_v10/prim30_core.py",
    "cain/meta_evo_v10/prim30_discovery.py",
    "cain/meta_evo_v10/prim30_schemas.py",
    "cain/meta_evo_v10/prim30_families.py",
    "cain/meta_evo_v10/prim30_compose.py",
    "cain/meta_evo_v10/prim30_regime.py",
    "cain/meta_evo_v10/prim30_experiments.py",
    "cain/meta_evo_v10/prim31_coverage.py",
    "cain/meta_evo_v10/prim31_freeze.py",
    "cain/meta_evo_v10/prim31_run.py",
]


def source_hashes():
    return {p: sha256_file(REPO / p) for p in SOURCE_FILES if (REPO / p).exists()}


def check_prereg():
    p = OUT / "PRIM31_PREREGISTRATION.json"
    if not p.exists():
        raise SystemExit("missing frozen PRIM-31 preregistration")
    pre = json.loads(p.read_text())
    hashes = source_hashes()
    for k, v in pre.get("code_hashes", {}).items():
        if hashes.get(k) != v:
            raise SystemExit(f"source hash mismatch {k}")
    return pre


def make_streams(seeds, templates=("S1", "S2"), n_blocks=9, block_len=6,
                 cap=300_000):
    from cain.meta_evo_v10.prim30_regime import SCHEDULE_TEMPLATES
    if "S4" not in SCHEDULE_TEMPLATES:
        SCHEDULE_TEMPLATES["S4"] = REGIME_ORDER_S4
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
    return data, (c0, c1, c2)


def eval_controllers(streams, phi, budgets=None):
    budgets = budgets or {}
    arms = {
        "FROZEN_EXACT_C0": Frozen("EXACT_C0"),
        "FROZEN_EXACT_C1": Frozen("EXACT_C1"),
        "FROZEN_EXACT_C2": Frozen("EXACT_C2"),
        "FROZEN_SCHEMA2": Frozen("SCHEMA2"),
        "FROZEN_BRQ": Frozen("BRQ"),
        "RANDOM": RandomCtrl(STRATEGIES, seed=11),
        "NONREC_ADAPTIVE": NonRecAdaptive(STRATEGIES),
        "S2_DEFAULT": PortfolioController(STRATEGIES, DEFAULT_PHI, seed=11),
        "T3_PRIM30": PortfolioController(STRATEGIES, PRIM30_PHI, seed=11),
        "T3C": PortfolioController(STRATEGIES, phi, seed=11),
    }
    for name, b in budgets.items():
        arms[name] = PortfolioController(STRATEGIES, budgeted_phi(phi, b), seed=11)
    out = {k: [] for k in arms}
    for st in streams:
        o, labels = st["outcomes"], st["labels"]
        orc = oracle_rows(o)
        for name, ctrl in arms.items():
            rows = simulate(ctrl, o, labels)
            m = regime_metrics(rows, labels, orc)
            m["per_regime"] = _per_regime(rows)
            out[name].append(m)
    return out


def _per_regime(rows):
    d = {}
    for r in rows:
        d.setdefault(r["regime"], []).append(r["solved"])
    return {k: sum(v) / len(v) for k, v in d.items()}


def agg(res):
    out = {}
    for n, ms in res.items():
        out[n] = {
            "solve_rate": sum(m["solve_rate"] for m in ms) / len(ms),
            "ops_per_task": sum(m["ops_per_task"] for m in ms) / len(ms),
            "detection_delay": sum(m["mean_detection_delay"] for m in ms) / len(ms),
            "recovery": sum(m["mean_recovery"] for m in ms) / len(ms),
            "false_alarm_rate": sum(m["false_alarm_rate"] for m in ms) / len(ms),
            "oracle_regret": sum(m["oracle_regret"] for m in ms) / len(ms),
            "false_positives": sum(m["false_positives"] for m in ms) / len(ms),
            "n": len(ms),
            "per_regime": _mean_per_regime(ms),
        }
    return out


def _mean_per_regime(ms):
    d = {}
    for m in ms:
        for k, v in m["per_regime"].items():
            d.setdefault(k, []).append(v)
    return {k: sum(v) / len(v) for k, v in d.items()}


def paired(res, a, b, metric="solve_rate"):
    wins = losses = ties = 0
    for x, y in zip(res[a], res[b]):
        xv, yv = x[metric], y[metric]
        if metric in ("ops_per_task", "detection_delay", "false_alarm_rate"):
            wins += int(xv < yv)
            losses += int(xv > yv)
        else:
            wins += int(xv > yv)
            losses += int(xv < yv)
        ties += int(xv == yv)
    return {"wins": wins, "losses": losses, "ties": ties,
            "p_exact": sign_test(wins, losses), "n": len(res[a])}


def subinvention(seeds, cap=2_000_000):
    rows = []
    new_pairs = [("sum", "max"), ("min", "range"), ("sum_sq", "len"), ("max", "sum_sq")]
    c0 = build_basis()
    for seed in seeds:
        by3 = _depth_train(seed, 3, DEPTH_PAIRS[:4])
        lctx = Ctx(cap=cap)
        lib, gens = grow_composition_library(by3, c0, lctx, max_level=3)
        for j, (a, b) in enumerate(new_pairs):
            task = build_task(nested_aff_fn(a, b, 4), seed + 1, f"SI|D4new|{j}")
            for arm in ("LIB_ONLY", "LIB_TRIGGER", "FLAT"):
                ctx = Ctx(cap=cap)
                if arm == "LIB_ONLY":
                    p = apply_composition_library(lib, task, ctx, max_extra_layers=1)
                    mode = "LIBRARY"
                elif arm == "LIB_TRIGGER":
                    p, mode = solve_with_trigger(lib, task, ctx, level=4)
                else:
                    p, d = discover_operator_sequence(task, c0, ctx, max_depth=5)
                    mode = f"FLAT:d{d}"
                from cain.meta_evo_v10.prim30_core import program_matches, visible_pairs, strip_hidden
                vis = visible_pairs(strip_hidden(task))
                accepted = bool(p is not None and program_matches(p, vis))
                solved = bool(accepted and program_matches(p, task["hidden_eval"]))
                rows.append({"seed": seed, "target": j, "arm": arm,
                             "mode": mode, "accepted": accepted, "solved": solved,
                             "false_positive": bool(accepted and not solved),
                             "ops": ctx.ops.n, "program": p})
    return rows, summarize_sub(rows)


def summarize_sub(rows):
    out = {}
    for arm in ("LIB_ONLY", "LIB_TRIGGER", "FLAT"):
        rs = [r for r in rows if r["arm"] == arm]
        out[arm] = {"n": len(rs), "solved": sum(r["solved"] for r in rs),
                    "solve_rate": sum(r["solved"] for r in rs) / max(1, len(rs)),
                    "mean_ops": sum(r["ops"] for r in rs) / max(1, len(rs)),
                    "false_positives": sum(r["false_positive"] for r in rs)}
    return out


def decide(hold, indep, s4, sub, cov):
    A = {k: agg(v) for k, v in (("hold", hold), ("indep", indep), ("s4", s4))}
    h = A["hold"]; i = A["indep"]; s = A["s4"]
    best_frozen = max(h[k]["solve_rate"] for k in h if k.startswith("FROZEN"))
    h1 = (h["T3C"]["solve_rate"] >= h["S2_DEFAULT"]["solve_rate"] - 0.01 and
          (h["T3C"]["false_alarm_rate"] <= h["S2_DEFAULT"]["false_alarm_rate"] - 0.10
           or h["T3C"]["solve_rate"] >= h["S2_DEFAULT"]["solve_rate"] + 0.02))
    h2 = (i["T3C"]["solve_rate"] >= i["S2_DEFAULT"]["solve_rate"] - 0.02 and
          (i["T3C"]["false_alarm_rate"] <= i["S2_DEFAULT"]["false_alarm_rate"] - 0.10
           or i["T3C"]["solve_rate"] >= i["S2_DEFAULT"]["solve_rate"] + 0.02))
    h3 = (s["T3C"]["solve_rate"] >= s["S2_DEFAULT"]["solve_rate"] - 0.02 and
          (s["T3C"]["false_alarm_rate"] <= s["S2_DEFAULT"]["false_alarm_rate"] - 0.10
           or s["T3C"]["solve_rate"] >= s["S2_DEFAULT"]["solve_rate"] + 0.02))
    # budgeted: best arm within 2x frozen ops
    frozen_ops = min(h[k]["ops_per_task"] for k in h if k.startswith("FROZEN"))
    budget_arms = {k: v for k, v in h.items() if k.startswith("BUDGET")}
    best_budget = None
    for k, v in budget_arms.items():
        if v["ops_per_task"] <= 2.0 * frozen_ops:
            if best_budget is None or v["solve_rate"] > best_budget[1]["solve_rate"]:
                best_budget = (k, v)
    h4 = bool(best_budget and best_budget[1]["solve_rate"] >= best_frozen + 0.05)
    sb = sub["LIB_TRIGGER"]; sl = sub["LIB_ONLY"]; sf = sub["FLAT"]
    h5 = (sb["solve_rate"] >= 0.80 and sl["solve_rate"] <= 0.05
          and sb["mean_ops"] <= 1.20 * sf["mean_ops"])
    h6 = all(v["false_positives"] == 0 for v in (h["T3C"], i["T3C"], s["T3C"]))
    gates = {
        "H1_preserve_S1S2": h1, "H2_independent_S3": h2, "H3_new_S4": h3,
        "H4_budget_2x": h4, "H5_sub_invention": h5, "H6_soundness": h6,
    }
    passed = sum(gates.values())
    verdict = ("COVERAGE_CONSTRAINED_THIRD_ORDER_SUPPORTED" if all(gates.values())
               else "PARTIAL_COVERAGE_THIRD_ORDER" if h2 and h3 and h5
               else "COVERAGE_THIRD_ORDER_NOT_SUPPORTED")
    return {"gates": gates, "verdict": verdict, "aggregates": A,
            "best_frozen": best_frozen, "best_budget": best_budget,
            "coverage": cov}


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
    dev_seeds = DEV_SEEDS if args.confirm else DEV_SEEDS[:2]
    indep = INDEP_SEEDS if args.confirm else INDEP_SEEDS[:1]
    s4 = S4_SEEDS if args.confirm else S4_SEEDS[:1]
    nb, bl = (4, 5) if args.smoke else (9, 6)
    t0 = time.time()

    dev, (c0, c1, c2) = make_streams(dev_seeds, ("S1", "S2"), nb, bl)
    tasks, labels, pout = probe_outcomes(c0, c1, c2, seed=PROBE_SEED)
    phi, score, sel = select_phi_coverage(dev, tasks, labels, pout)
    print("phi", phi, "score", score, "fallback", sel.get("fallback"))

    hold, _ = make_streams(seeds, ("S1", "S2"), nb, bl)
    indep_s, _ = make_streams(indep, ("S3",), nb, bl)
    s4_s, _ = make_streams(s4, ("S4",), nb, bl)
    frozen_ops = 205.0  # replaced by dev measurement below
    # measure the best frozen cost on dev
    dev_eval = eval_controllers(dev, phi)
    dev_agg = agg(dev_eval)
    frozen_ops = min(v["ops_per_task"] for k, v in dev_agg.items()
                     if k.startswith("FROZEN"))
    budgets = {"BUDGET_1X": int(frozen_ops), "BUDGET_2X": int(2 * frozen_ops),
               "BUDGET_5X": int(5 * frozen_ops)}
    res_hold = eval_controllers(hold, phi, budgets)
    res_indep = eval_controllers(indep_s, phi)
    res_s4 = eval_controllers(s4_s, phi)
    sub_rows, sub = subinvention(seeds)
    decision = decide(res_hold, res_indep, res_s4, sub, sel.get("coverage", {}))
    wall = time.time() - t0

    results = {
        "schema": "cain42.rsi_prim31.results.v1",
        "study_id": STUDY_ID,
        "status_line": STATUS,
        "prereg_sha256": pre.get("prereg_payload_sha256") if pre else None,
        "mode": "confirm" if args.confirm else "smoke",
        "seeds": {"confirm": seeds, "dev": dev_seeds, "indep": indep, "s4": s4},
        "phi": phi, "phi_score": score, "selection": sel,
        "best_frozen_ops_dev": frozen_ops, "budgets": budgets,
        "aggregates": {"hold": agg(res_hold), "indep": agg(res_indep),
                       "s4": agg(res_s4)},
        "paired": {
            "hold_solve_T3C_vs_S2": paired(res_hold, "T3C", "S2_DEFAULT"),
            "indep_solve_T3C_vs_S2": paired(res_indep, "T3C", "S2_DEFAULT"),
            "s4_solve_T3C_vs_S2": paired(res_s4, "T3C", "S2_DEFAULT"),
            "hold_fa_T3C_vs_S2": paired(res_hold, "T3C", "S2_DEFAULT", "false_alarm_rate"),
        },
        "sub_invention": sub,
        "decision": decision,
        "wall_seconds": wall,
        "external_replications": 0,
        "model_calls": 0,
    }
    (OUT / "PRIM31_RESULTS.json").write_text(json.dumps(results, indent=1) + "\n")
    (OUT / "PRIM31_ROWS.json").write_text(json.dumps({
        "sub_invention": sub_rows,
        "hold": res_hold, "indep": res_indep, "s4": res_s4,
        "dev": dev_eval,
    }, indent=1) + "\n")
    (OUT / "PRIM31_GATE_TABLE.json").write_text(
        json.dumps({"gates": decision["gates"], "verdict": decision["verdict"]},
                   indent=1) + "\n")
    print(json.dumps({"gates": decision["gates"], "verdict": decision["verdict"]},
                     indent=1))
    print("wall", round(wall, 1))


if __name__ == "__main__":
    main()
