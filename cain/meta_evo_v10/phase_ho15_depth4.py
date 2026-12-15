"""HO-15: equal-budget test of a depth-4 compositional primitive.

A = frozen engine, budget 1000
B = frozen engine, budget 600 + depth-4 chains, 400 remaining ops

Prediction: if composition is the load-bearing mechanism, B > A at equal ops.
Preregistered primary: B - A >= 0.02, CI low > 0, ops ratio <= 1.05, 0 FP.
"""
from __future__ import annotations

import hashlib
import json
import math
import multiprocessing as mp
import pathlib
import random
import statistics as st
import time

from cain.meta_evo_v3.phase4_rsi_so2 import get_drand_beacon, tsr_stamp
from cain.meta_evo_v4.blinded_evaluator_v4 import IndependentBlindedEvaluatorV4
from cain.meta_evo_v4.domains_8_v4 import (
    UNSEEN_5_DOMAINS,
    build_task_with_hidden_split,
    list_domain_specs,
)
from cain.meta_evo_v4.empty_lib_engine_v4 import (
    M0_EL_WEAK,
    attempt_empty_library_discovery_v4,
)
from cain.meta_evo_v10.depth4_wrapper import attempt_with_depth4
from cain.meta_evo_v5.lodo_meta_evolver_v5 import EL_LEVER_CATALOG

REPO = pathlib.Path("/root/cain-studio-platform")
OUT = REPO / "CAIN42_RSI_HO7_2026-12-12"
STATUS = "AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"
N = 24


def modal_map():
    dev = json.loads((OUT / "RSI_HO7_LEVER_PRIOR_DEV.json").read_text())
    keys = list(EL_LEVER_CATALOG)
    counts = {k: 0 for k in keys}
    for rec in dev["per_seed"]:
        for lv in set(rec.get("levers", [])):
            if lv in counts:
                counts[lv] += 1
    return {k: counts[k] > len(dev["per_seed"]) / 2 for k in keys}


def run_arm(arg):
    label, seed, mech = arg
    ev = IndependentBlindedEvaluatorV4()
    bid = ev.blind_arm_id(label)
    ops = solved = total = fps = d4_solves = 0
    for dom in UNSEEN_5_DOMAINS:
        for sp in list_domain_specs(dom):
            inst = build_task_with_hidden_split(dom, sp, seed + 991000, "ho7_final_5unseen")
            if label == "A_ENGINE1000":
                r = attempt_empty_library_discovery_v4(
                    inst, mech, 1000,
                    random.Random(f"ho15|a|{seed}|{dom}|{sp['id']}"),
                    evaluator=ev, blind_id=bid)
            else:
                r = attempt_with_depth4(
                    inst, mech, 600, 400,
                    random.Random(f"ho15|b|{seed}|{dom}|{sp['id']}"),
                    evaluator=ev, blind_id=bid)
            ops += r["total_ops"]
            fps += r["false_positives"]
            if r["solved"]:
                solved += 1
                if r.get("depth4") and str(r.get("program_name", "")).startswith("d4:"):
                    d4_solves += 1
            total += 1
    return {"arm": label, "seed": seed, "solve": round(solved / max(1, total), 6),
            "ops": ops, "fp": fps, "d4_solves": d4_solves}


def main():
    mech = modal_map()
    dr = get_drand_beacon()
    b = bytes.fromhex(dr["randomness"])
    seeds, i = [], 0
    while len(seeds) < N:
        s = int.from_bytes(
            hashlib.sha256(b + b"ho15" + i.to_bytes(4, "big")).digest()[:4],
            "big") % 90000 + 4500000
        if s not in seeds:
            seeds.append(s)
        i += 1
    pre = {"schema": "cain42.rsi_ho15.depth4.v1", "status_line": STATUS,
           "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "hypothesis": "Depth-4 chains beat 400 more ops of engine search at equal budget.",
           "arms": {"A_ENGINE1000": 1000, "B_ENGINE600_D4": [600, 400]},
           "modal_map": mech, "n_seeds": N, "randomness_beacon": dr, "seeds": seeds,
           "primary": {"contrast": "B - A", "sesoi": 0.02, "max_ops_ratio": 1.05,
                       "require_zero_fp": True}}
    pp = OUT / "RSI_HO15_DEPTH4_PREREGISTRATION.json"
    pp.write_text(json.dumps(pre, indent=2) + "\n")
    ts_ok, tsa = tsr_stamp(pp)

    jobs = [(l, s, mech) for l in ("A_ENGINE1000", "B_ENGINE600_D4") for s in seeds]
    with mp.get_context("fork").Pool(8, maxtasksperchild=20) as pool:
        rows = pool.map(run_arm, jobs, chunksize=1)
    (OUT / "RSI_HO15_DEPTH4_RAW.json").write_text(json.dumps(rows, indent=2) + "\n")
    by = {}
    for r in rows:
        by.setdefault(r["arm"], {})[r["seed"]] = r
    v = lambda a, k: [by[a][s][k] for s in seeds]
    d = [x - y for x, y in zip(v("B_ENGINE600_D4", "solve"), v("A_ENGINE1000", "solve"))]
    m, sd = st.fmean(d), st.stdev(d)
    se = sd / math.sqrt(len(d))
    ops = st.fmean(v("B_ENGINE600_D4", "ops")) / st.fmean(v("A_ENGINE1000", "ops"))
    fp = sum(v("B_ENGINE600_D4", "fp")) + sum(v("A_ENGINE1000", "fp"))
    passed = bool(m >= 0.02 and m - 2.069 * se > 0 and ops <= 1.05 and fp == 0)
    res = {"schema": "cain42.rsi_ho15.depth4.results.v1", "status_line": STATUS,
           "prereg_sha256": hashlib.sha256(pp.read_bytes()).hexdigest(), "rfc3161_verified": ts_ok, "tsa": tsa,
           "n_seeds": N,
           "arms": {a: {"solve": round(st.fmean(v(a, "solve")), 6),
                        "ops": round(st.fmean(v(a, "ops")), 1),
                        "fp": sum(v(a, "fp")),
                        "d4_solves": sum(v(a, "d4_solves"))} for a in ("A_ENGINE1000", "B_ENGINE600_D4")},
           "mean_diff": round(m, 6),
           "ci95": [round(m - 2.069 * se, 6), round(m + 2.069 * se, 6)],
           "wins": sum(1 for x in d if x > 0), "losses": sum(1 for x in d if x < 0),
           "ops_ratio": round(ops, 4), "fp": fp,
           "verdict": "DEPTH4_SUPPORTED" if passed else "DEPTH4_NOT_SUPPORTED",
           "raw_rows": rows}
    (OUT / "RSI_HO15_DEPTH4_RESULTS.json").write_text(json.dumps(res, indent=2) + "\n")
    print(json.dumps({k: res[k] for k in ("arms", "mean_diff", "ci95", "wins",
                                          "losses", "ops_ratio", "fp", "verdict")}, indent=1))


if __name__ == "__main__":
    main()
