"""RSI-PRIM-30 orchestrator.

Usage:
  python3 -m cain.meta_evo_v10.prim30_run --smoke
  python3 -m cain.meta_evo_v10.prim30_run --confirm

The confirmatory run refuses to start unless PRIM30_PREREGISTRATION.json exists
and every source hash matches the frozen preregistration.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import statistics as st
import time

from cain.meta_evo_v10.prim30_core import STATUS, STUDY_ID, cp_upper, holm, sign_test, wilson
from cain.meta_evo_v10.prim30_experiments import (
    exp_A, exp_B, exp_E, exp_F, exp_G, exp_H, exp_I, gate_A_stats, gate_B_stats,
)
from cain.meta_evo_v10.prim30_families import (
    RESIDUAL_FAMILIES, SCHEMA_FAMILIES, STR_FAMILIES,
)
from cain.meta_evo_v10.prim30_regime import (
    DEFAULT_PHI, HigherOrderDisabled,
    PHI_GRID, PortfolioController, Frozen, RandomCtrl, NonRecAdaptive, STRATEGIES,
    build_inherited_library, generate_stream, make_schedule, make_stationary,
    metrics as regime_metrics, oracle_rows, precompute_outcomes, select_phi,
    simulate,
)
from cain.meta_evo_v10.prim30_core import sha256_file

REPO = pathlib.Path("/root/cain-studio-platform")
OUT = REPO / "CAIN42_RSI_PRIM30_OPEN_INVENTION_2026-12-13"

DEV_SEEDS = [660001, 660002, 660003, 660004, 660005, 660006]
CONFIRM_SEEDS = [770001, 770002, 770003, 770004, 770005, 770006,
                 770007, 770008, 770009, 770010, 770011, 770012]
INDEP_SEEDS = [990001, 990002, 990003, 990004, 990005, 990006]
STATIONARY_SEEDS = [880001, 880002, 880003, 880004]

SOURCE_FILES = [
    "cain/meta_evo_v10/prim30_core.py",
    "cain/meta_evo_v10/prim30_discovery.py",
    "cain/meta_evo_v10/prim30_schemas.py",
    "cain/meta_evo_v10/prim30_families.py",
    "cain/meta_evo_v10/prim30_compose.py",
    "cain/meta_evo_v10/prim30_regime.py",
    "cain/meta_evo_v10/prim30_experiments.py",
    "cain/meta_evo_v10/prim30_forensic.py",
    "cain/meta_evo_v10/prim30_freeze.py",
    "cain/meta_evo_v10/prim30_run.py",
]


def source_hashes():
    return {p: sha256_file(REPO / p) for p in SOURCE_FILES if (REPO / p).exists()}


def check_prereg():
    p = OUT / "PRIM30_PREREGISTRATION.json"
    if not p.exists():
        raise SystemExit("missing frozen preregistration; refusing confirmatory run")
    pre = json.loads(p.read_text())
    hashes = source_hashes()
    for k, v in pre.get("code_hashes", {}).items():
        if hashes.get(k) != v:
            raise SystemExit(f"source hash mismatch for {k}: {hashes.get(k)} != {v}")
    return pre


# ---------------------------------------------------------------------------
# Gate C/D: regime stream
# ---------------------------------------------------------------------------

def _dev_streams(seeds, templates=("S1", "S2"), n_blocks=9, block_len=6, cap=300_000):
    c0, c1, c2, _p, inh_ops = build_inherited_library()
    data = []
    for tmpl in templates:
        for s in seeds:
            blocks = make_schedule(tmpl, s, n_blocks=n_blocks, block_len=block_len)
            tasks, labels = generate_stream(blocks, s)
            out = precompute_outcomes(tasks, labels, c0, cap=cap, basis_c1=c1, basis_c2=c2)
            data.append({"template": tmpl, "seed": s, "outcomes": out,
                         "labels": labels, "n": len(tasks)})
    return data, inh_ops, c0, c1, c2


def _eval_controllers(streams, phi, phi_gens=None):
    c0, c1, c2 = None, None, None
    names = ["FROZEN_EXACT_C0", "FROZEN_EXACT_C1", "FROZEN_EXACT_C2",
             "FROZEN_SCHEMA2", "FROZEN_BRQ", "FROZEN_LINEAR", "RANDOM",
             "NONREC_ADAPTIVE", "S2_DEFAULT", "T3", "HIGHER_ORDER_DISABLED"]
    out = {n: [] for n in names}
    # static best by dev aggregate (computed below by caller if needed)
    for stm in streams:
        o, labels = stm["outcomes"], stm["labels"]
        orc = oracle_rows(o)
        for name, ctrl in (
                ("FROZEN_EXACT_C0", Frozen("EXACT_C0")),
                ("FROZEN_EXACT_C1", Frozen("EXACT_C1")),
                ("FROZEN_EXACT_C2", Frozen("EXACT_C2")),
                ("FROZEN_SCHEMA2", Frozen("SCHEMA2")),
                ("FROZEN_BRQ", Frozen("BRQ")),
                ("FROZEN_LINEAR", Frozen("LINEAR")),
                ("RANDOM", RandomCtrl(STRATEGIES, seed=11)),
                ("NONREC_ADAPTIVE", NonRecAdaptive(STRATEGIES)),
                ("S2_DEFAULT", PortfolioController(STRATEGIES, DEFAULT_PHI, seed=11)),
                ("T3", PortfolioController(STRATEGIES, phi, seed=11)),
                ("HIGHER_ORDER_DISABLED", HigherOrderDisabled(STRATEGIES, phi, seed=11)),
        ):
            rows = simulate(ctrl, o, labels)
            out[name].append(regime_metrics(rows, labels, orc))
    return out


def run_regime(confirm_seeds, indep_seeds, dev_seeds, smoke=False, cap=300_000):
    d_blocks, d_len = (4, 5) if smoke else (9, 6)
    dev_streams, inh_ops, c0, c1, c2 = _dev_streams(
        dev_seeds[:2] if smoke else dev_seeds, ("S1", "S2"), d_blocks, d_len, cap)
    # T3 generation 1
    phi1, score1, trials1 = select_phi(
        [(d["outcomes"], d["labels"]) for d in dev_streams], STRATEGIES)
    # held-out confirmatory streams
    hold, _, _, _, _ = _dev_streams(confirm_seeds, ("S1", "S2"), d_blocks, d_len, cap)
    # independent family S3
    indep, _, _, _, _ = _dev_streams(indep_seeds, ("S3",), d_blocks, d_len, cap)
    # stationary controls
    stat = []
    for reg in ("EXACT", "SCHEMA"):
        for s in (STATIONARY_SEEDS[:2] if smoke else STATIONARY_SEEDS):
            blocks = make_stationary(reg, s, 40 if smoke else 60)
            tasks, labels = generate_stream(blocks, s)
            out = precompute_outcomes(tasks, labels, c0, cap=cap, basis_c1=c1, basis_c2=c2)
            stat.append({"template": f"STAT_{reg}", "seed": s,
                         "outcomes": out, "labels": labels, "n": len(tasks)})

    res_hold = _eval_controllers(hold, phi1)
    res_indep = _eval_controllers(indep, phi1)
    res_stat = _eval_controllers(stat, phi1)

    # generations: re-select on later dev splits, initialised from the previous
    gens = []
    if not smoke and len(dev_seeds) >= 6:
        splits = [(dev_seeds[0:2], phi1, score1)]
        phi_prev, score_prev = phi1, score1
        for a, b in ((2, 4), (4, 6)):
            ds, _, _, _, _ = _dev_streams(dev_seeds[a:b], ("S1", "S2"),
                                          d_blocks, d_len, cap)
            ph, sc, tr = select_phi([(d["outcomes"], d["labels"]) for d in ds],
                                    STRATEGIES, start_phi=phi_prev)
            splits.append((dev_seeds[a:b], ph, sc))
            phi_prev, score_prev = ph, sc
        for i, (ss, ph, sc) in enumerate(splits):
            r = _eval_controllers(hold, ph)
            gens.append({"generation": i + 1, "dev_seeds": ss, "phi": ph,
                         "dev_score": sc,
                         "holdout": _agg_ctrl(r)})
    return {
        "inherited_ops": inh_ops,
        "phi": phi1, "phi_score": score1,
        "phi_trials": trials1,
        "holdout": res_hold, "indep": res_indep, "stationary": res_stat,
        "generations": gens,
        "n_phi_trials": len(PHI_GRID),
        "raw_holdout": hold, "raw_indep": indep, "raw_stat": stat,
        "raw_dev": dev_streams,
    }


def _agg_ctrl(res):
    names = res.keys()
    out = {}
    for n in names:
        ms = res[n]
        out[n] = {
            "solve_rate": sum(m["solve_rate"] for m in ms) / len(ms),
            "ops": sum(m["ops"] for m in ms) / len(ms),
            "ops_per_task": sum(m["ops_per_task"] for m in ms) / len(ms),
            "detection_delay": sum(m["mean_detection_delay"] for m in ms) / len(ms),
            "recovery": sum(m["mean_recovery"] for m in ms) / len(ms),
            "false_alarm_rate": sum(m["false_alarm_rate"] for m in ms) / len(ms),
            "oracle_regret": sum(m["oracle_regret"] for m in ms) / len(ms),
            "false_positives": sum(m["false_positives"] for m in ms) / len(ms),
            "schema_wrong_accepts": sum(m["schema_wrong_accepts"] for m in ms) / len(ms),
            "schema_rejection_accuracy": sum(m["schema_rejection_accuracy"] for m in ms) / len(ms),
            "n_streams": len(ms),
        }
    return out


def regime_paired(res, a, b, metric="solve_rate"):
    A, B = res[a], res[b]
    wins = losses = ties = 0
    for x, y in zip(A, B):
        xv, yv = x[metric], y[metric]
        if metric in ("ops", "ops_per_task", "detection_delay", "false_alarm_rate"):
            if xv < yv:
                wins += 1
            elif xv > yv:
                losses += 1
            else:
                ties += 1
        else:
            if xv > yv:
                wins += 1
            elif xv < yv:
                losses += 1
            else:
                ties += 1
    return {"wins": wins, "losses": losses, "ties": ties,
            "p_exact": sign_test(wins, losses), "n": len(A)}


# ---------------------------------------------------------------------------
# Gate decisions
# ---------------------------------------------------------------------------

def decide_gates(rows, sums, regime, forensic):
    f = {}
    checks = {}
    # Gate A
    A = sums["A"]
    dense = ["DENSE_CONST", "DENSE_LINEAR", "SPARSE_CORRUPT"]
    a_solve = all(A[f]["BRQ"]["solve_rate"] >= 0.80 for f in dense)
    a_exact = all(A[f]["EXACT_Q"]["solve_rate"] <= 0.10 for f in dense)
    a_fp = (A["DENSE_UNMODELLED"]["BRQ"]["false_positives"]
            <= 0.05 * A["DENSE_UNMODELLED"]["BRQ"]["n"]
            and A["DENSE_UNMODELLED"]["PERMISSIVE"]["false_positives"]
            >= 0.50 * A["DENSE_UNMODELLED"]["PERMISSIVE"]["n"])
    a_env = all(A[f]["BRQ"].get("envelope_violations", 0) <= 2 for f in dense)
    a_stats = gate_A_stats(rows["A_in"], rows["A_out"])
    a_paired = all(v["wins"] > v["losses"] for v in a_stats.values())
    A_out = sums["A_out"]
    a_heldout = all(A_out[f]["BRQ"]["solve_rate"] >= 0.70 for f in dense)
    checks["A"] = {"brq_dense_solve": a_solve, "exact_fails": a_exact,
                   "permissive_fp": a_fp, "envelope": a_env,
                   "heldout_params": a_heldout,
                   "paired": a_paired, "stats": a_stats}
    f["A"] = ("PASS" if all((a_solve, a_exact, a_fp, a_env, a_heldout, a_paired))
              else "PARTIAL" if sum((a_solve, a_exact, a_fp, a_env, a_heldout)) >= 4 else "FAIL")

    # Gate B
    B = sums["B"]
    novel = [x for x in SCHEMA_FAMILIES if not SCHEMA_FAMILIES[x]["known"]
             and SCHEMA_FAMILIES[x]["relation"] != "NESTED"]
    b_rel = all(B[x]["RELATION_MINER"]["solve_rate"] >= 0.80 for x in novel)
    b_two = all(B[x]["SCHEMA_TWO"]["solve_rate"] <= 0.20 for x in novel)
    b_fp = all(B[x]["RELATION_MINER"]["false_positives"] <= 2 for x in novel)
    b_stats = gate_B_stats(rows["B"])
    b_paired = all(v["wins"] > v["losses"] for v in b_stats.values())
    nov_classes = {}
    for r in rows["B"]:
        if r["arm"] == "RELATION_MINER" and r.get("novelty"):
            nov_classes[r["family"]] = r["novelty"]
    b_novelty = sum(1 for v in nov_classes.values() if v.get("novel")) >= 2
    checks["B"] = {"relation_solve": b_rel, "two_template_fails": b_two,
                   "fp": b_fp, "paired": b_paired, "novelty": b_novelty,
                   "novelty_classes": {k: v.get("class") for k, v in nov_classes.items()},
                   "stats": b_stats}
    # The relation grammar is declared, so this is bounded schema discovery,
    # not open-ended grammar invention.  Never report an unqualified PASS.
    f["B"] = ("PARTIAL" if all((b_rel, b_two, b_fp, b_paired, b_novelty))
              else "FAIL")

    # Gate C
    H = regime["holdout"]
    base = _agg_ctrl(H)
    best_frozen = max((base[k]["solve_rate"] for k in base if k.startswith("FROZEN")), default=0)
    best_adaptive = max(base["T3"]["solve_rate"], base["S2_DEFAULT"]["solve_rate"])
    c_gain = best_adaptive - best_frozen
    min_frozen_ops = min(base[k]["ops_per_task"] for k in base if k.startswith("FROZEN"))
    c_ops_adv = base["T3"]["ops_per_task"] <= 0.80 * min_frozen_ops
    c_cost_ok = base["T3"]["ops_per_task"] <= 2.0 * min_frozen_ops
    c_delay = base["T3"]["detection_delay"] <= 3.0
    c_fa = base["T3"]["false_alarm_rate"] <= 0.10
    c_rec = base["T3"]["recovery"] <= 4.0
    c_stat = _agg_ctrl(regime["stationary"])
    c_stat_ok = all(c_stat["T3"]["solve_rate"] >= c_stat[k]["solve_rate"] - 0.05
                    for k in c_stat if k.startswith("FROZEN"))
    c_capability = (c_gain >= 0.10 and c_cost_ok) or c_ops_adv
    checks["C"] = {"gain_vs_best_frozen": c_gain, "ops_advantage": c_ops_adv,
                   "cost_within_2x": c_cost_ok,
                   "delay": c_delay, "false_alarms": c_fa, "recovery": c_rec,
                   "stationary_no_loss": c_stat_ok, "base": base}
    f["C"] = ("PASS" if c_capability and c_delay and c_fa and c_rec and c_stat_ok
              else "PARTIAL" if c_gain > 0 and c_stat_ok else "FAIL")

    # Gate D
    D = regime["holdout"]
    d1 = regime["phi"] != DEFAULT_PHI
    d2_solve = (base["T3"]["solve_rate"] - base["S2_DEFAULT"]["solve_rate"])
    d2_ops = (base["T3"]["ops_per_task"] <= 0.80 * base["S2_DEFAULT"]["ops_per_task"])
    d2_fa = (base["T3"]["false_alarm_rate"] <= base["S2_DEFAULT"]["false_alarm_rate"] - 0.10)
    d2 = d2_solve >= 0.05 or (abs(d2_solve) <= 0.02 and (d2_ops or d2_fa))
    d_pair = regime_paired(H, "T3", "S2_DEFAULT", "solve_rate")
    d3_indep = _agg_ctrl(regime["indep"])
    d3_delta = d3_indep["T3"]["solve_rate"] - d3_indep["S2_DEFAULT"]["solve_rate"]
    d3 = (d3_delta >= 0.02
          or (abs(d3_delta) <= 0.02
              and d3_indep["T3"]["false_alarm_rate"]
              <= d3_indep["S2_DEFAULT"]["false_alarm_rate"] - 0.10))
    gens = regime.get("generations", [])
    d5 = bool(gens) and all(g["holdout"]["T3"]["solve_rate"]
                            >= gens[0]["holdout"]["T3"]["solve_rate"] - 0.02 for g in gens)
    d6 = (base["T3"]["solve_rate"] - base["HIGHER_ORDER_DISABLED"]["solve_rate"] >= 0.02
          or base["T3"]["false_alarm_rate"] <= base["HIGHER_ORDER_DISABLED"]["false_alarm_rate"] - 0.10)
    d7 = (base["T3"]["false_alarm_rate"] < base["S2_DEFAULT"]["false_alarm_rate"]
          or base["T3"]["oracle_regret"] < base["S2_DEFAULT"]["oracle_regret"]
          or base["T3"]["detection_delay"] < base["S2_DEFAULT"]["detection_delay"])
    checks["D"] = {"phi_changed": d1, "primary_effect": d2,
                   "solve_delta": d2_solve, "ops_advantage": d2_ops,
                   "fa_advantage": d2_fa, "paired": d_pair,
                   "independent_family": d3, "generations": d5,
                   "ablation": d6, "second_order_metric": d7,
                   "generation_detail": gens}
    passed = sum((d1, d2, d3, d5, d6, d7))
    f["D"] = ("PASS" if all((d1, d2, d3, d5, d6, d7))
              else "PARTIAL" if passed >= 3 else "FAIL")

    # Gate E
    E = sums["E"]
    e_d4 = all(E[t]["RECURSIVE_LIB"]["solve_rate"] >= 0.80
               for t in E if t.startswith("D4_same"))
    e_d5 = all(E[t]["RECURSIVE_LIB"]["solve_rate"] >= 0.60
               for t in E if t.startswith("D5_same"))
    e_nonrec = all(E[t]["NONREC_C0"]["solve_rate"] <= 0.15 and
                   E[t]["DEPTH_LIMITED_2"]["solve_rate"] <= 0.15
                   for t in E if t.startswith(("D4_same", "D5_same")))
    e_mixed = all(E[t]["RECURSIVE_LIB"]["solve_rate"] >= 0.70
                  for t in E if t.startswith(("MIXED", "STATEFUL")))
    e_sem = all(v["semantic_errors"] == 0 for t in E for v in E[t].values())
    checks["E"] = {"depth4": e_d4, "depth5": e_d5, "nonrecursive_fails": e_nonrec,
                   "mixed_stateful": e_mixed, "semantic": e_sem}
    f["E"] = ("PASS" if all((e_d4, e_d5, e_nonrec, e_mixed, e_sem))
              else "PARTIAL" if sum((e_d4, e_d5, e_nonrec, e_mixed, e_sem)) >= 3 else "FAIL")

    # Gate F
    F = sums["F"]
    gap = [t for t in F if not t.startswith(("NOVELTY", "TERM"))]
    f_prim = all(F[t]["PRIMITIVE_INVENT"]["solve_rate"] >= 0.80 for t in gap)
    f_cat = all(F[t]["CATALOG_EXACT"]["solve_rate"] <= 0.05
                and F[t]["CATALOG_BRUTE"]["solve_rate"] <= 0.05 for t in gap)
    comp = [t for t in gap if "_x_" in t]
    f_comp = all(F[t]["PRIMITIVE_INVENT"]["solve_rate"] >= 0.70 for t in comp) if comp else True
    nov_rows = [r for r in rows["F"] if r["task"].startswith("NOVELTY")]
    f_novel = sum(1 for r in nov_rows if r["novelty"].get("novel")) >= 3
    term_rows = [r for r in rows["F"] if r["task"].startswith("TERM")]
    f_term = all(r.get("termination_errors", 1) == 0 for r in term_rows)
    checks["F"] = {"primitive_solve": f_prim, "catalog_fails": f_cat,
                   "compositional": f_comp, "novelty": f_novel, "termination": f_term}
    # primitives are selected inside a human-declared primitive grammar:
    # bounded primitive invention, not open-ended primitive invention.
    f["F"] = ("PARTIAL" if all((f_prim, f_cat, f_comp, f_novel, f_term))
              else "FAIL")

    # Gate G
    G = sums["G"]
    g_targets = []
    neg = []
    for tgt in G:
        if tgt == "T_UNRELATED":
            for lin in G[tgt]:
                tr, nt = G[tgt][lin]["TRANSFER"], G[tgt][lin]["NO_TRANSFER"]
                neg.append(tr["mean_ops"] / max(1, nt["mean_ops"]) - 1.0)
            continue
        wins = 0
        for lin in G[tgt]:
            tr = G[tgt][lin]["TRANSFER"]
            nt = G[tgt][lin]["NO_TRANSFER"]
            rd = G[tgt][lin]["REDISCOVER"]
            if tr["solve_rate"] >= 0.80 and nt["solve_rate"] <= 0.10:
                wins += 1
            elif abs(tr["solve_rate"] - nt["solve_rate"]) <= 0.02 and tr["mean_ops"] <= 0.80 * rd["mean_ops"]:
                wins += 1
        g_targets.append((tgt, wins))
    g_transfer = sum(1 for _t, w in g_targets if w >= 1) >= 2
    g_neg = (max(neg) <= 0.05) if neg else True
    checks["G"] = {"targets": g_targets, "transfer": g_transfer,
                   "negative_transfer_max": max(neg) if neg else None,
                   "negative_ok": g_neg}
    f["G"] = ("PASS" if all((g_transfer, g_neg))
              else "PARTIAL" if g_transfer or g_neg else "FAIL")

    # Gate H
    Hh = sums["H"]
    h_eq = []
    for fam in ("EXACT", "DENSE_CONST"):
        brq = Hh[fam]["BRQ"]
        naive = Hh[fam]["NAIVE_RESIDUAL"]
        h_eq.append(brq["solve_rate"] == naive["solve_rate"]
                    and brq["mean_ops"] <= 0.80 * naive["mean_ops"])
    h_corr = all(Hh[f]["BRQ"]["solve_rate"] >= Hh[f]["PRECOMP_BRUTE"]["solve_rate"]
                 for f in ("EXACT", "DENSE_CONST"))
    h_adv = Hh.get("ADVERSARIAL_PAIR", {}).get("MISSED_CHECK", {}).get("solve_rate", 1.0) >= 0.999
    checks["H"] = {"efficiency_equal_solve": h_eq, "correctness": h_corr,
                   "adversarial_pruning": h_adv}
    f["H"] = ("PASS" if all((all(h_eq), h_corr, h_adv))
              else "PARTIAL" if (sum(h_eq) >= 1 and h_corr) else "FAIL")

    # Gate I
    I = sums["I"]
    i_ok = sum(1 for fam in I if I[fam]["EXACT_THEN_BRQ"]["solve_rate"] >= 0.50)
    checks["I"] = {"families_over_0.5": i_ok,
                   "families": {k: v["EXACT_THEN_BRQ"]["solve_rate"] for k, v in I.items()}}
    # one additional constructed domain is method transfer, not general
    # out-of-family generalization; cap the gate at PARTIAL.
    f["I"] = "PARTIAL" if i_ok >= 2 else "FAIL"

    # soundness
    total_acc = 0
    total_fp = 0
    proposed = {"BRQ", "BRQ_PRUNED", "BRQ_EXACT", "RELATION_MINER",
                "PRIMITIVE_INVENT", "RECURSIVE_LIB", "TRANSFER", "HUMAN",
                "EXACT_THEN_BRQ", "BRQ_ONLY", "SCHEMA2"}
    for gate in rows:
        for r in rows[gate]:
            if r.get("arm") not in proposed:
                continue
            if r.get("accepted") and r.get("solved") is not None:
                total_acc += 1
                total_fp += int(r.get("false_positive", False))
    checks["soundness"] = {"accepted": total_acc, "false_positives": total_fp,
                           "cp95": cp_upper(total_fp, total_acc)}
    f["soundness"] = "PASS" if total_fp <= 2 and cp_upper(total_fp, total_acc) <= 0.01 else "FAIL"

    f["J"] = "BLOCKED"
    checks["J"] = {"external_replications": 0,
                   "reason": "no unaffiliated researcher has executed the package"}
    f["forensic"] = "PASS" if forensic.get("verdict", "").startswith("PRIM29_REPRODUCED") else "FAIL"
    return f, checks


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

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

    t0 = time.time()
    rows = {}
    sums = {}
    print("[A] bounded residual ...", flush=True)
    rows["A_in"], sums["A_in"] = exp_A(seeds)
    rows["A_out"], sums["A_out"] = exp_A(seeds, params=__import__(
        "cain.meta_evo_v10.prim30_families", fromlist=["RESIDUAL_PARAMS_HELDOUT"]
    ).RESIDUAL_PARAMS_HELDOUT, tag="heldout")
    sums["A"] = sums["A_in"]
    print("[B] schema beyond two templates ...", flush=True)
    rows["B"], sums["B"] = exp_B(seeds)
    print("[E] recursive composition ...", flush=True)
    rows["E"], sums["E"] = exp_E(seeds)
    print("[F] primitive invention ...", flush=True)
    rows["F"], sums["F"] = exp_F(seeds)
    print("[G] cross-lineage transfer ...", flush=True)
    rows["G"], sums["G"] = exp_G(seeds)
    print("[H] compute efficiency ...", flush=True)
    rows["H"], sums["H"] = exp_H(seeds)
    print("[I] string-domain transfer ...", flush=True)
    rows["I"], sums["I"] = exp_I(seeds)
    print("[C/D] regime stream ...", flush=True)
    regime = run_regime(seeds, indep, dev, smoke=args.smoke)
    forensic = json.loads((OUT / "FORENSIC_PRIM29_AUDIT.json").read_text()) \
        if (OUT / "FORENSIC_PRIM29_AUDIT.json").exists() else {"verdict": "MISSING"}

    raw_regime = {k: regime.pop(k) for k in
                  ("raw_holdout", "raw_indep", "raw_stat", "raw_dev") if k in regime}
    (OUT / "PRIM30_REGIME_OUTCOMES.json").write_text(
        json.dumps(raw_regime, indent=0) + "\n")
    gates, checks = decide_gates(rows, sums, regime, forensic)
    wall = time.time() - t0

    results = {
        "schema": "cain42.rsi_prim30.results.v1",
        "study_id": STUDY_ID,
        "status_line": STATUS,
        "prereg_sha256": (pre.get("prereg_payload_sha256") or pre.get("prereg_sha256")) if pre else None,
        "mode": "confirm" if args.confirm else "smoke",
        "seeds": seeds,
        "dev_seeds": dev,
        "indep_seeds": indep,
        "summaries": {k: v for k, v in sums.items() if k not in ("A_in", "A_out")},
        "summaries_A_in": sums["A_in"],
        "summaries_A_out": sums["A_out"],
        "regime": regime,
        "gates": gates,
        "checks": checks,
        "wall_seconds": wall,
        "external_replications": 0,
        "model_calls": 0,
    }
    (OUT / "PRIM30_RESULTS.json").write_text(json.dumps(results, indent=1) + "\n")
    raw = {}
    for k, v in rows.items():
        raw[k] = v
    (OUT / "PRIM30_ROWS.json").write_text(json.dumps(raw, indent=0) + "\n")
    (OUT / "PRIM30_GATE_TABLE.json").write_text(json.dumps(
        {"gates": gates, "checks": checks}, indent=1) + "\n")
    print(json.dumps(gates, indent=1))
    print("wall", round(wall, 1))


if __name__ == "__main__":
    main()
