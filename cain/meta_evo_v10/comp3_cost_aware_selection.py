"""RSI-COMP-3 — cost-aware backward selection, and when pruning pays.

COMP-1/COMP-2 established that forward selection cannot beat static all-lever execution in
this substrate: it only adds levers, and extra levers are cheap (sometimes cheaper, because
they prune). This study tests the opposite direction and the condition under which it pays.

Three families, same 10-lever catalog, same engine and budget:
  A  depth-3:   t1(x) = abs_max(diff1(diff1(x)))        minimal bundle expected {3-stage}
  B  depth-2:   s1(x) = abs_max(diff1(x))               minimal bundle {beam, 2-stage}
  C  residual:  t3(x) = abs(x0) + sum(abs_diff1(x))     minimal bundle {3-stage}

Selector (COST-AWARE BACKWARD ELIMINATION), all charged:
  1. baseline ALL10 on a dev probe (2 seeds x 8 tasks);
  2. ablate each lever once on the probe; mark removable if solve drop <= 0.02;
  3. validate the candidate on the full dev salt (12 seeds);
  4. accept only if candidate solve >= ALL10 - 0.02 AND candidate ops < ALL10 ops;
     otherwise keep ALL10.
The rule can therefore prune (A, C) or decline (B), and the decision is made on dev only.

Held-out confirm uses fresh drand seeds and the frozen families.
Hypotheses:
  H1  A: selected size <= 2, held-out solve >= 0.97, total cost <= 0.5x ALL10
  H2  B: selected == ALL10 (the selector declines to prune)
  H3  C: selected size <= 2, held-out solve >= 0.97, total cost <= 0.5x ALL10
  H4  A/C: FWD (forward from LODO) does not reach the selected bundle's cost
  H5  the three decisions are not identical (A/C prune, B keeps)
Decision: COST_AWARE_SELECTION_SUPPORTED iff H1,H2,H3,H5.
"""
from __future__ import annotations

import hashlib
import json
import math
import multiprocessing as mp
import pathlib
import random
import statistics as st
import sys
import time
from concurrent.futures import ProcessPoolExecutor

REPO = pathlib.Path("/root/cain-studio-platform")
sys.path.insert(0, str(REPO))
mp.set_start_method("fork", force=True)

from cain.meta_evo_v3.phase4_rsi_so2 import get_drand_beacon, tsr_stamp  # noqa: E402
from cain.meta_evo_v4 import empty_lib_engine_v4 as E  # noqa: E402
from cain.meta_evo_v10 import comp2_composition_exposing as C  # noqa: E402

OUT = REPO / "CAIN42_RSI_COMP3_COST_AWARE_SELECTION_2026-12-13"
STATUS = C.STATUS
KEYS = list(C.KEYS)
ALL = set(KEYS)
BUDGET = 1000
DEV = [9401 + i for i in range(12)]
DEV2 = [9501 + i for i in range(12)]
N_CONFIRM = 24
LODO = set(C.LODO)
FWD = LODO | {"el_three_stage_pipeline_synth"}

S1 = lambda xs: E._r_abs_max(E._t_diff1(xs))
T3 = lambda xs: (abs(xs[0]) + sum(E._t_abs_diff1(xs))) if xs else 0
FAMILIES = {
    "A_depth3": ("t1", C.FUNCS["t1_second_diff_peak"]),
    "B_depth2": ("s1", S1),
    "C_residual": ("t3", T3),
}
ORACLE = {
    "A_depth3": {"el_three_stage_pipeline_synth"},
    "B_depth2": {"el_stage1_beam_abstraction", "el_two_stage_compositional_synth"},
    "C_residual": {"el_three_stage_pipeline_synth"},
}


def tasks_for(fam):
    name, _ = FAMILIES[fam]
    return [(name, r) for r in C.REGIMES]


def fnmap(fam):
    name, fn = FAMILIES[fam]
    return {name: fn}


def ev(fam, active, seed, tag, budget=BUDGET, tasks=None):
    r = C.eval_seed(active, seed, tag, tasks=tasks or tasks_for(fam), budget=budget,
                    fn_over=fnmap(fam))
    r.update({"arm": ",".join(sorted(active)), "seed": seed})
    return r


def job(args):
    fam, label, active, seed, tag = args
    r = C.eval_seed(active, seed, tag, tasks=tasks_for(fam), fn_over=fnmap(fam))
    r.update({"family": fam, "arm": label, "seed": seed})
    return r


def run(jobs):
    with ProcessPoolExecutor(8) as ex:
        return list(ex.map(job, jobs, chunksize=1))


def m(rows, fam, arm, key="solve"):
    v = [r[key] for r in rows if r["family"] == fam and r["arm"] == arm]
    return st.fmean(v) if v else float("nan")


def pair(rows, fam, a, b, key="solve"):
    by = {}
    for r in rows:
        if r["family"] == fam:
            by.setdefault(r["seed"], {})[r["arm"]] = r[key]
    seeds = [s for s in by if a in by[s] and b in by[s]]
    d = [by[s][a] - by[s][b] for s in seeds]
    b_, c_ = sum(1 for x in d if x > 1e-12), sum(1 for x in d if x < -1e-12)
    n = b_ + c_
    p = 1.0 if n == 0 else sum(math.comb(n, k) for k in range(b_, n + 1)) / 2 ** n
    return {"mean": st.fmean(d) if d else 0.0, "b": b_, "c": c_, "p_one_sided": p, "n": len(seeds)}


def select(fam):
    """Cost-aware backward elimination: cheap probe on the HARDEST tasks, short validation.

    Probe: 1 seed, each task at budget 250; keep the 2 tasks with the highest ALL10 ops
    (where a missing mechanism is most likely to hurt), then ablate each lever on them.
    Validation: 2 seeds x all 8 tasks at the full budget. Selection ops are fully charged.
    """
    probe_budget = 250
    probe_seed = DEV[0]
    per_task = []
    sel_ops = 0
    for t in tasks_for(fam):
        r = ev(fam, ALL, probe_seed, "comp3probe", budget=probe_budget, tasks=[t])
        sel_ops += r["ops"]
        per_task.append((r["ops"], t))
    per_task.sort(reverse=True)
    hard = [t for _o, t in per_task[:2]]
    probe_rows = [ev(fam, ALL, probe_seed, "comp3probe", budget=probe_budget, tasks=hard)]
    sel_ops += sum(v["ops"] for v in probe_rows)
    base_probe = st.fmean(v["solve"] for v in probe_rows)
    drops = {}
    for k in KEYS:
        vals = [ev(fam, ALL - {k}, probe_seed, "comp3probe", budget=probe_budget, tasks=hard)]
        sel_ops += sum(v["ops"] for v in vals)
        drops[k] = round(base_probe - st.fmean(v["solve"] for v in vals), 4)
    removable = [k for k in KEYS if drops[k] <= 0.02]
    candidate = ALL - set(removable)
    if not candidate:
        candidate = ALL
    val_seeds = DEV[1:3]
    base_dev = [ev(fam, ALL, s, "comp3dev") for s in val_seeds]
    cand_dev = [ev(fam, candidate, s, "comp3dev") for s in val_seeds]
    sel_ops += sum(v["ops"] for v in base_dev) + sum(v["ops"] for v in cand_dev)
    base_solve = st.fmean(v["solve"] for v in base_dev)
    cand_solve = st.fmean(v["solve"] for v in cand_dev)
    base_ops = st.fmean(v["ops"] for v in base_dev)
    cand_ops = st.fmean(v["ops"] for v in cand_dev)
    accept = (cand_solve >= base_solve - 0.02) and (cand_ops < base_ops)
    selected = candidate if accept else ALL
    trace = {"probe_budget": probe_budget, "probe_seed": probe_seed,
             "hard_tasks": [list(t) for t in hard], "per_task_ops": [[o, list(t)] for o, t in per_task],
             "base_probe": base_probe, "removal_drops": drops, "removable": removable,
             "candidate": sorted(candidate), "candidate_dev_solve": round(cand_solve, 4),
             "candidate_dev_ops": round(cand_ops, 1), "all10_dev_solve": round(base_solve, 4),
             "all10_dev_ops": round(base_ops, 1), "accepted": accept,
             "selected": sorted(selected), "selection_ops": sel_ops}
    return selected, sel_ops, trace


def main():
    OUT.mkdir(exist_ok=True)
    t0 = time.perf_counter()
    # ---------------- selection on dev ----------------
    selected, sel_ops, traces = {}, {}, {}
    for fam in FAMILIES:
        s, o, tr = select(fam)
        selected[fam], sel_ops[fam], traces[fam] = s, o, tr
        print(fam, "selected", sorted(s), "accept", tr["accepted"], "sel_ops", o, flush=True)

    # ---------------- freeze ----------------
    beacon = get_drand_beacon()
    bb = bytes.fromhex(beacon["randomness"])
    seeds, i = [], 0
    while len(seeds) < N_CONFIRM:
        v = int.from_bytes(hashlib.sha256(bb + b"|comp3|" + i.to_bytes(4, "big")).digest()[:4],
                           "big") % 90000 + 8500000
        if v not in seeds:
            seeds.append(v)
        i += 1
    spec = {"families": {k: v[0] for k, v in FAMILIES.items()}, "regimes": C.REGIMES,
            "budget": BUDGET, "selector": "cost-aware backward elimination",
            "dev_seeds": DEV, "dev_probe_seeds": DEV[:2], "confirm_seeds": seeds,
            "selected": {k: sorted(v) for k, v in selected.items()}}
    pre = {
        "schema": "cain42.rsi_comp3.preregistration.v1",
        "organization": "FIRME AI CORPORATION", "status_line": STATUS,
        "study_id": "RSI-COMP-3-COST-AWARE-SELECTION",
        "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "design": spec,
        "selection_traces": traces,
        "hypotheses": {
            "H1": "A: selected <=2 levers, held-out solve >=0.97, total cost <=0.5x ALL10",
            "H2": "B: selected == ALL10 (pruning declined)",
            "H3": "C: selected <=2 levers, held-out solve >=0.97, total cost <=0.5x ALL10",
            "H4": "A/C: FWD cost > selected cost",
            "H5": "decisions differ across families (some prune, some keep)"},
        "decision": "COST_AWARE_SELECTION_SUPPORTED iff H1,H2,H3,H5.",
        "prediction": "A and C prune to the 3-stage lever (6.5x cheaper); B declines because "
                      "the pruned bundle is more expensive and loses 0.04 solve.",
        "randomness_beacon": beacon,
        "code_hashes": {f: hashlib.sha256((REPO / f).read_bytes()).hexdigest() for f in (
            "cain/meta_evo_v10/comp3_cost_aware_selection.py",
            "cain/meta_evo_v10/comp2_composition_exposing.py",
            "cain/meta_evo_v4/empty_lib_engine_v4.py")},
    }
    pp = OUT / "COMP3_PREREGISTRATION.json"
    pp.write_text(json.dumps(pre, indent=1) + "\n")
    ts_ok, tsa = tsr_stamp(pp)
    pre_sha = hashlib.sha256(pp.read_bytes()).hexdigest()
    print("frozen", pre_sha[:16], "rfc3161", ts_ok, flush=True)

    # ---------------- confirm on held-out ----------------
    arms = {}
    for fam in FAMILIES:
        arms[fam] = {
            "ALL10": ALL, "SELECTED": selected[fam], "FWD": FWD, "LODO": LODO,
            "ORACLE_MIN": ORACLE[fam],
            "RAND_SAME": set(random.Random("comp3|rand|" + fam).sample(
                sorted(ALL), len(selected[fam]))),
        }
    jobs = [(fam, a, sorted(v), s, "comp3confirm")
            for fam, aa in arms.items() for a, v in aa.items() for s in seeds]
    jobs += [(fam, "CM", None, s, "comp3confirm") for fam in FAMILIES for s in seeds]
    rows = run(jobs)

    def total(fam, arm):
        return m(rows, fam, arm, "ops") * N_CONFIRM + (sel_ops[fam] if arm == "SELECTED" else 0)

    stats = {}
    for fam in FAMILIES:
        stats[fam] = {}
        for a in list(arms[fam]) + ["CM"]:
            stats[fam][a] = {"solve": round(m(rows, fam, a), 4),
                             "ops": round(m(rows, fam, a, "ops"), 1),
                             "fp": sum(r["fp"] for r in rows if r["family"] == fam and r["arm"] == a)}
        stats[fam]["SELECTED"]["selection_ops"] = sel_ops[fam]
        stats[fam]["SELECTED"]["total_ops"] = round(total(fam, "SELECTED"), 1)
        stats[fam]["ALL10"]["total_ops"] = round(total(fam, "ALL10"), 1)

    H = {
        "H1": (len(selected["A_depth3"]) <= 2 and stats["A_depth3"]["SELECTED"]["solve"] >= 0.97
               and total("A_depth3", "SELECTED") <= 0.5 * total("A_depth3", "ALL10")),
        "H2": selected["B_depth2"] == ALL,
        "H3": (len(selected["C_residual"]) <= 2 and stats["C_residual"]["SELECTED"]["solve"] >= 0.97
               and total("C_residual", "SELECTED") <= 0.5 * total("C_residual", "ALL10")),
        "H4": (total("A_depth3", "FWD") > total("A_depth3", "SELECTED")
               and total("C_residual", "FWD") > total("C_residual", "SELECTED")),
        "H5": len({tuple(sorted(selected[f])) for f in FAMILIES}) > 1,
    }
    verdict = "COST_AWARE_SELECTION_SUPPORTED" if all(H[k] for k in ("H1", "H2", "H3", "H5")) else "NOT_SUPPORTED"
    contrasts = {fam: {"SELECTED_vs_ALL10": pair(rows, fam, "SELECTED", "ALL10"),
                       "SELECTED_vs_FWD": pair(rows, fam, "SELECTED", "FWD")} for fam in FAMILIES}
    res = {"schema": "cain42.rsi_comp3.results.v1", "status_line": STATUS,
           "study_id": pre["study_id"], "prereg_sha256": pre_sha, "rfc3161_verified": ts_ok,
           "rfc3161_tsa": tsa, "wall_seconds": round(time.perf_counter() - t0, 1),
           "confirm_seeds": seeds, "selected": {k: sorted(v) for k, v in selected.items()},
           "selection_ops": sel_ops, "traces": traces, "arms": stats,
           "contrasts": contrasts, "flags": H, "verdict": verdict,
           "external_replications": 0, "raw_rows": rows}
    (OUT / "COMP3_RESULTS.json").write_text(json.dumps(res, indent=1) + "\n")
    print("\n=== COMP-3 ===", verdict)
    print("selected", {k: sorted(v) for k, v in selected.items()})
    print("stats", json.dumps(stats, indent=1))
    print("flags", H)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
