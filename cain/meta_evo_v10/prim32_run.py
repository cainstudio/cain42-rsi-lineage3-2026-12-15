"""RSI-PRIM-32 orchestrator: default-relative coverage, hard budgets,
failure probes, and sub-invention inheritance."""
from __future__ import annotations

import argparse
import json
import pathlib
import time

from cain.meta_evo_v10.prim30_core import STATUS, build_basis, sha256_file, sign_test
from cain.meta_evo_v10.prim30_regime import (
    DEFAULT_PHI, PortfolioController, Frozen, RandomCtrl, NonRecAdaptive,
    STRATEGIES, build_inherited_library, generate_stream, make_schedule,
    metrics as regime_metrics, oracle_rows, precompute_outcomes, simulate,
)
from cain.meta_evo_v10.prim31_run import PRIM30_PHI, REGIME_ORDER_S4
from cain.meta_evo_v10.prim32_control import (
    estimate_costs, inheritance, probe2, select_phi_dr, simulate_hard_budget,
)

REPO = pathlib.Path("/root/cain-studio-platform")
OUT = REPO / "CAIN42_RSI_PRIM32_COVERAGE_HARD_BUDGET_2026-12-13"
STUDY_ID = "RSI-PRIM-32-DEFAULT-RELATIVE-COVERAGE-AND-HARD-BUDGET"

DEV_SEEDS = [662001, 662002, 662003, 662004, 662005, 662006]
CONFIRM_SEEDS = [772001, 772002, 772003, 772004, 772005, 772006,
                 772007, 772008, 772009, 772010, 772011, 772012]
INDEP_SEEDS = [993001, 993002, 993003, 993004, 993005, 993006]
S4_SEEDS = [994001, 994002, 994003, 994004, 994005, 994006]
PROBE_SEED = 550201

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
    "cain/meta_evo_v10/prim32_freeze.py",
    "cain/meta_evo_v10/prim32_run.py",
]


def source_hashes():
    return {p: sha256_file(REPO / p) for p in SOURCE_FILES if (REPO / p).exists()}


def check_prereg():
    p = OUT / "PRIM32_PREREGISTRATION.json"
    if not p.exists():
        raise SystemExit("missing frozen PRIM-32 preregistration")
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
        "T3DR": PortfolioController(STRATEGIES, phi, seed=11),
    }
    out = {k: [] for k in arms}
    for bname in budgets:
        out[bname] = []
    for st in streams:
        o, labels = st["outcomes"], st["labels"]
        orc = oracle_rows(o)
        for name, ctrl in arms.items():
            rows = simulate(ctrl, o, labels)
            m = regime_metrics(rows, labels, orc)
            m["per_regime"] = _per_regime(rows)
            out[name].append(m)
        for bname, spec in budgets.items():
            rows = simulate_hard_budget(phi, o, labels, spec["costs"], spec["budget"])
            m = regime_metrics(rows, labels, orc)
            m["per_regime"] = _per_regime(rows)
            m["ops_per_task"] = m["ops"] / max(1, len(rows))
            out[bname].append(m)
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
    w = l = t = 0
    for x, y in zip(res[a], res[b]):
        xv, yv = x[metric], y[metric]
        if metric in ("ops_per_task", "detection_delay", "false_alarm_rate"):
            w += int(xv < yv); l += int(xv > yv)
        else:
            w += int(xv > yv); l += int(xv < yv)
        t += int(xv == yv)
    return {"wins": w, "losses": l, "ties": t,
            "p_exact": sign_test(w, l), "n": len(res[a])}


def fp_probe(phi):
    """Evaluate the selected policy on the two known PRIM-31 false positives."""
    from cain.meta_evo_v10.prim32_control import failure_probe_tasks
    c0, c1, c2, _p, _ops = build_inherited_library()
    tasks, labels = failure_probe_tasks()
    out = precompute_outcomes(tasks, labels, c0, cap=300_000,
                              basis_c1=c1, basis_c2=c2)
    rows = simulate(PortfolioController(STRATEGIES, phi, seed=11), out, labels)
    return [{"task": i, "solved": r["solved"], "fp": r["fp"],
             "strategy": r["strategy"], "mode": r["mode"]}
            for i, r in enumerate(rows)]


def decide(hold, indep, s4, sub, fp_rows, sel):
    A = {"hold": agg(hold), "indep": agg(indep), "s4": agg(s4)}
    h, i, s = A["hold"], A["indep"], A["s4"]
    h1 = (not sel.get("fallback", True)
          and h["T3DR"]["solve_rate"] >= h["S2_DEFAULT"]["solve_rate"] - 0.01
          and (h["T3DR"]["false_alarm_rate"] <= h["S2_DEFAULT"]["false_alarm_rate"] - 0.05
               or h["T3DR"]["solve_rate"] >= h["S2_DEFAULT"]["solve_rate"] + 0.02))
    h2 = (i["T3DR"]["solve_rate"] >= i["S2_DEFAULT"]["solve_rate"] - 0.02
          and (i["T3DR"]["false_alarm_rate"] <= i["S2_DEFAULT"]["false_alarm_rate"] - 0.05
               or i["T3DR"]["solve_rate"] >= i["S2_DEFAULT"]["solve_rate"] + 0.02))
    h3 = (s["T3DR"]["solve_rate"] >= s["S2_DEFAULT"]["solve_rate"] - 0.02
          and (s["T3DR"]["false_alarm_rate"] <= s["S2_DEFAULT"]["false_alarm_rate"] - 0.05
               or s["T3DR"]["solve_rate"] >= s["S2_DEFAULT"]["solve_rate"] + 0.02))
    frozen_ops = min(v["ops_per_task"] for k, v in h.items() if k.startswith("FROZEN"))
    b2 = next((v for k, v in h.items() if k == "BUDGET_2X"), None)
    h4 = bool(b2 and b2["ops_per_task"] <= 2.1 * frozen_ops
              and b2["solve_rate"] >= max(v["solve_rate"] for k, v in h.items()
                                          if k.startswith("FROZEN")) + 0.05)
    h5 = (sub["inherit"]["solve_rate"] >= 0.80
          and sub["inherit"]["mean_ops"] <= 0.50 * sub["flat"]["mean_ops"])
    h6 = all(not r["fp"] for r in fp_rows)
    gates = {"H1_preserve_S1S2": h1, "H2_independent_S3": h2, "H3_new_S4": h3,
             "H4_hard_budget_2x": h4, "H5_inheritance": h5, "H6_fp_probe": h6}
    passed = sum(gates.values())
    verdict = ("DEFAULT_RELATIVE_COVERAGE_AND_INHERITANCE_SUPPORTED"
               if all(gates.values())
               else "PARTIAL_COVERAGE_AND_INHERITANCE" if h1 and h2 and h3 and h5 and h6
               else "COVERAGE_AND_INHERITANCE_NOT_SUPPORTED")
    return {"gates": gates, "verdict": verdict, "aggregates": A,
            "frozen_ops": frozen_ops, "best_budget_2x": b2}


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
    s4 = S4_SEEDS if args.confirm else S4_SEEDS[:1]
    nb, bl = (4, 5) if args.smoke else (9, 6)
    t0 = time.time()

    dev_streams, (c0, c1, c2) = make_streams(dev, ("S1", "S2"), nb, bl)
    tasks, labels, pout = probe2(c0, c1, c2, seed=PROBE_SEED)
    phi, score, sel = select_phi_dr(dev_streams, pout, labels)
    print("phi", phi, "fallback", sel.get("fallback"))

    hold, _ = make_streams(seeds, ("S1", "S2"), nb, bl)
    indep_s, _ = make_streams(indep, ("S3",), nb, bl)
    s4_s, _ = make_streams(s4, ("S4",), nb, bl)
    dev_eval = eval_controllers(dev_streams, phi)
    frozen_ops = min(v["ops_per_task"] for k, v in agg(dev_eval).items()
                     if k.startswith("FROZEN"))
    costs = estimate_costs(pout)
    budgets = {
        "BUDGET_1X": {"costs": costs, "budget": int(frozen_ops)},
        "BUDGET_2X": {"costs": costs, "budget": int(2 * frozen_ops)},
        "BUDGET_5X": {"costs": costs, "budget": int(5 * frozen_ops)},
    }
    res_hold = eval_controllers(hold, phi, budgets)
    res_indep = eval_controllers(indep_s, phi)
    res_s4 = eval_controllers(s4_s, phi)
    sub_rows, sub = inheritance(seeds)
    fp_rows = fp_probe(phi)
    dec = decide(res_hold, res_indep, res_s4, sub, fp_rows, sel)
    wall = time.time() - t0

    results = {
        "schema": "cain42.rsi_prim32.results.v1",
        "study_id": STUDY_ID,
        "status_line": STATUS,
        "prereg_sha256": pre.get("prereg_payload_sha256") if pre else None,
        "mode": "confirm" if args.confirm else "smoke",
        "seeds": {"confirm": seeds, "dev": dev, "indep": indep, "s4": s4},
        "phi": phi, "phi_score": score, "selection": sel,
        "best_frozen_ops_dev": frozen_ops, "budgets": {k: v["budget"] for k, v in budgets.items()},
        "aggregates": dec["aggregates"],
        "paired": {
            "hold_solve_T3DR_vs_S2": paired(res_hold, "T3DR", "S2_DEFAULT"),
            "indep_solve_T3DR_vs_S2": paired(res_indep, "T3DR", "S2_DEFAULT"),
            "s4_solve_T3DR_vs_S2": paired(res_s4, "T3DR", "S2_DEFAULT"),
            "hold_fa_T3DR_vs_S2": paired(res_hold, "T3DR", "S2_DEFAULT", "false_alarm_rate"),
        },
        "inheritance": sub,
        "fp_probe": fp_rows,
        "decision": dec,
        "wall_seconds": wall,
        "external_replications": 0,
        "model_calls": 0,
    }
    (OUT / "PRIM32_RESULTS.json").write_text(json.dumps(results, indent=1) + "\n")
    (OUT / "PRIM32_ROWS.json").write_text(json.dumps({
        "inheritance": sub_rows, "fp_probe": fp_rows,
        "hold": res_hold, "indep": res_indep, "s4": res_s4,
        "dev": dev_eval,
    }, indent=1) + "\n")
    (OUT / "PRIM32_GATE_TABLE.json").write_text(
        json.dumps({"gates": dec["gates"], "verdict": dec["verdict"]}, indent=1) + "\n")
    print(json.dumps({"gates": dec["gates"], "verdict": dec["verdict"]}, indent=1))
    print("wall", round(wall, 1))


if __name__ == "__main__":
    main()
