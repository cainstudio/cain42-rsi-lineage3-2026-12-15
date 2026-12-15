"""HO-18: is the meta-discovery machinery dominated by a static all-lever engine?

The ceiling study found that enabling ALL levers and running the frozen engine at
budget 1000 solves 0.8452 at ~9.8k ops, while meta-discovered maps reach only
0.57-0.79 at ~25k ops. This is a direct, paired test on fresh seeds:

  ALL : all 10 levers, no meta phase, engine budget 1000
  M2  : meta budget 5200, eval task budget 600 (the current best recursive arm)
  CM  : universal compute-matched nonrecursive control

Primary:
  P1: ALL - M2 >= 0.03 with ops(ALL)/ops(M2) <= 0.60
  P2: ALL - CM >= 0.15 with ops(ALL)/ops(CM) <= 1.10 and 0 FP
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
from cain.meta_evo_v4.empty_lib_engine_v4 import attempt_empty_library_discovery_v4
from cain.meta_evo_v5.ho7_budgeted_runner import run_budgeted
from cain.meta_evo_v5.lodo_meta_evolver_v5 import EL_LEVER_CATALOG, V5_BASE_ARCHITECTURES
from cain.meta_evo_v5.phase_rsi_ho6_confirmatory import run_ho6_arm_seed

REPO = pathlib.Path("/root/cain-studio-platform")
OUT = REPO / "CAIN42_RSI_HO7_2026-12-12"
STATUS = "AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"
N = 32
ALL = {k: True for k in EL_LEVER_CATALOG}
M2 = V5_BASE_ARCHITECTURES["L4_M2_CURRICULUM_RACING"]
Q = V5_BASE_ARCHITECTURES["L4_V4_SPECIALIST_QSTAR"]


def job(arg):
    label, seed = arg
    try:
        if label == "ALL":
            ev = IndependentBlindedEvaluatorV4()
            bid = ev.blind_arm_id("all")
            ops = solved = total = fp = 0
            for dom in UNSEEN_5_DOMAINS:
                for sp in list_domain_specs(dom):
                    inst = build_task_with_hidden_split(dom, sp, seed + 991000, "ho7_final_5unseen")
                    r = attempt_empty_library_discovery_v4(
                        inst, ALL, 1000,
                        random.Random(f"ho18|all|{seed}|{dom}|{sp['id']}"),
                        evaluator=ev, blind_id=bid)
                    ops += r["total_ops"]
                    fp += r["false_positives"]
                    solved += 1 if r["solved"] else 0
                    total += 1
            return {"arm": label, "seed": seed, "solve": round(solved / total, 6),
                    "full_ops": ops, "false_positives": fp, "meta_ops": 0}
        if label == "M2":
            return run_budgeted(("M2", seed, M2, 5200, 600))
        r = run_ho6_arm_seed(("COMPUTE_MATCHED_UNIVERSAL_NONREC", seed, Q, Q))
        r["arm"] = "CM"
        return r
    except Exception as exc:
        return {"arm": label, "seed": seed, "error": f"{type(exc).__name__}: {exc}"}


def regime(jobs):
    with mp.get_context("fork").Pool(8, maxtasksperchild=20) as pool:
        return pool.map(job, jobs, chunksize=1)


def main(tag="ho18", base=4800000, stem=""):
    dr = get_drand_beacon()
    b = bytes.fromhex(dr["randomness"])
    seeds, i = [], 0
    while len(seeds) < N:
        s = int.from_bytes(hashlib.sha256(b + tag.encode() + i.to_bytes(4, "big")).digest()[:4], "big") % 90000 + base
        if s not in seeds:
            seeds.append(s)
        i += 1
    pre = {"schema": "cain42.rsi_ho18.alllevers.v1", "status_line": STATUS,
           "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "hypothesis": "A static all-lever engine dominates the meta-discovered M2 arm at much lower ops.",
           "arms": {"ALL": "all 10 levers, engine budget 1000, no meta",
                    "M2": "meta 5200, task budget 600", "CM": "universal nonrecursive"},
           "n_seeds": N, "randomness_beacon": dr, "seeds": seeds,
           "primary": {"P1": "ALL - M2 >= 0.03 and ops ratio <= 0.60",
                       "P2": "ALL - CM >= 0.15 and ops ratio <= 1.10 and FP=0"}}
    pp = OUT / f"RSI_HO18_ALLLEVER{stem}_PREREGISTRATION.json"
    pp.write_text(json.dumps(pre, indent=2) + "\n")
    ts_ok, tsa = tsr_stamp(pp)

    rows = regime([(l, s) for l in ("ALL", "M2", "CM") for s in seeds])
    by = {}
    for r in rows:
        if r and "error" not in r:
            by.setdefault(r["arm"], {})[r["seed"]] = r
    SOLVE_KEY = {"ALL": "solve", "M2": "unseen_5dom_solve", "CM": "unseen_5dom_solve"}

    def v(a, k):
        if k == "solve":
            k = SOLVE_KEY[a]
        return [by[a][s][k] for s in seeds]

    def paired(a, c):
        d = [x - y for x, y in zip(v(a, "solve"), v(c, "solve"))]
        m, sd = st.fmean(d), st.stdev(d)
        se = sd / math.sqrt(len(d))
        return {"mean": round(m, 6), "ci95": [round(m - 2.042 * se, 6), round(m + 2.042 * se, 6)],
                "wins": sum(1 for x in d if x > 0), "losses": sum(1 for x in d if x < 0)}

    p1 = paired("ALL", "M2")
    p2 = paired("ALL", "CM")
    ops_all = st.fmean(v("ALL", "full_ops"))
    ops_m2 = st.fmean(v("M2", "full_ops"))
    ops_cm = st.fmean(v("CM", "full_ops"))
    fp = sum(v("ALL", "false_positives"))
    passed = bool(p1["mean"] >= 0.03 and ops_all / ops_m2 <= 0.60 and
                  p2["mean"] >= 0.15 and ops_all / ops_cm <= 1.10 and fp == 0)
    res = {"schema": "cain42.rsi_ho18.alllevers.results.v1", "status_line": STATUS,
           "prereg_sha256": hashlib.sha256(pp.read_bytes()).hexdigest(),
           "rfc3161_verified": ts_ok, "tsa": tsa, "n_seeds": N,
           "arms": {a: {"solve": round(st.fmean(v(a, "solve")), 6),
                        "ops": round(st.fmean(v(a, "full_ops")), 1),
                        "fp": sum(v(a, "false_positives"))}
                    for a in ("ALL", "M2", "CM")},
           "P1_all_vs_m2": p1, "P2_all_vs_cm": p2,
           "ops_ratio_all_m2": round(ops_all / ops_m2, 4),
           "ops_ratio_all_cm": round(ops_all / ops_cm, 4),
           "fp": fp,
           "verdict": "STATIC_ALL_LEVERS_DOMINATES" if passed else "STATIC_ALL_LEVERS_NOT_SUPPORTED",
           "raw_rows": rows}
    (OUT / f"RSI_HO18_ALLLEVER{stem}_RESULTS.json").write_text(json.dumps(res, indent=2) + "\n")
    print(json.dumps({k: res[k] for k in ("arms", "P1_all_vs_m2", "P2_all_vs_cm",
                                          "ops_ratio_all_m2", "ops_ratio_all_cm", "fp", "verdict")}, indent=1))


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "rep":
        main("ho18_rep", 4900000, "_REPLICATION")
    else:
        main()
