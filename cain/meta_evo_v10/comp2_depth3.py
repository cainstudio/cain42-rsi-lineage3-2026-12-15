"""RSI-COMP-2 — composition-exposing discovery: does forward selection recover depth-3?

Starting boundary: COMP-1 (5bc66075f) and the V8 Gate-K/forensic commit (94ce6b3c2).
COMP-1's diagnosis: the four LODO dev domains assign exactly zero value to
`el_three_stage_pipeline_synth`, so no selector can know to include it; static ALL10
remains strongest (0.9479 vs 0.8594).

COMP-2 builds a family that DOES expose the depth-3 complement and then tests forward
selection on a frozen held-out salt.

Depth-3 recipes (verified unreachable by the depth-2 path):
  d3_absmax_d2      = abs_max(diff1(diff1(x)))
  d3_signchg_nz_d1  = sign_changes(nz_filter(diff1(x)))
  d3_tv_absx0       = sum(abs_diff1(x)) + abs(x[0])
Controls (not solved by the three-stage lever; solved by the non-three-stage bundle):
  d2_max_diff1, d2_sum_prefix, d1_max, rand (labels random; unsolvable).

Arms: ALL10, FWD (LODO + greedy forward on dev), FWD_EMPTY (greedy from empty), LODO,
LODO+3, ONLY3, NO3, RAND (same size as FWD), CM (nonrecursive compute control).

Primary endpoint: solve on the depth-3 subset of a fresh held-out salt.
Preregistered:
  H2  FWD's final bundle = all 10 levers, every lever strictly recovered on held-out
      (removal drops depth-3 solve >=0.02, or raises ops >=10% at equal solve), cost
      <= 6 selection units, and depth-3 solve >= 0.90.
  H2b (exploratory) FWD reaches the ALL10 depth-3 ceiling with fewer levers.
Decision:
  H2 supported iff all clauses hold. Otherwise the mission's outcome B is recorded:
  static all-lever execution is the strongest demonstrated architecture in this family.
No tuning after the held-out salt is exposed. Dev is non-sealed and disclosed.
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
from cain.meta_evo_v4.blinded_evaluator_v4 import IndependentBlindedEvaluatorV4  # noqa: E402
from cain.meta_evo_v5.universal_nonrec_control_v5 import run_universal_nonrecursive_search  # noqa: E402

OUT = REPO / "CAIN42_RSI_COMP2_DEPTH3_2026-12-13"
STATUS = "AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"
KEYS = sorted(E.EL_LEVER_CATALOG)
ALL = set(KEYS)
COMP1_LODO = {"el_dual_register_grammar", "el_fail_fast", "el_fixpoint_graph_grammar",
              "el_stage1_beam_abstraction", "el_two_stage_compositional_synth"}
BUDGET = 1000
DEV_SEEDS = (9201, 9202, 9203)
N_HELD = 12
PRIMARY_GROUP = "d3"
THRESH = 0.90
COST_LIMIT = 6
FP_TOL = 0

R = {
    "d3_absmax_d2": (lambda x: E._r_abs_max(E._t_diff1(E._t_diff1(x))), "d3"),
    "d3_signchg_nz_d1": (lambda x: E._r_sign_changes(E._t_nz_filter(E._t_diff1(x))), "d3"),
    "d3_tv_absx0": (lambda x: (abs(x[0]) + sum(E._t_abs_diff1(x))) if x else 0, "d3"),
    "d2_max_diff1": (lambda x: max(E._t_diff1(x)) if len(x) > 1 else 0, "d2"),
    "d2_sum_prefix": (lambda x: sum(E._t_prefix_sum(x)), "d2"),
    "d1_max": (lambda x: max(x) if x else 0, "d1"),
    "rand": (None, "rand"),
}


def build_task(name, seed):
    fn, group = R[name]
    rng = random.Random(f"comp2|{name}|{seed}")
    def gen(n, lo, hi):
        return [[rng.randint(-12, 12) for _ in range(rng.randint(lo, hi))] for _ in range(n)]
    tr, te, hi = gen(6, 6, 12), gen(6, 6, 12), gen(8, 8, 16)
    adv = [[0] * 5, [3, 0, 3, 0, 3, 0, 3], [-3, 0, -3, 0, -3, 0, -3],
           [3, 0, -3, 0, 3, 0, -3], [1, 1, 2, 2, 3, 3], [-5, -2, 0, 2, 5, -1],
           [12, -12, 0, 25, -25, 4]]
    if fn is None:
        rr = random.Random(f"comp2rand|{name}|{seed}")
        lab = lambda x: rr.randint(-50, 50)
    else:
        lab = fn
    return {"task_id": name, "domain": "sequential", "tier": 4, "out_type": "int",
            "train": [(x, lab(x)) for x in tr], "adv": [(x, lab(x)) for x in adv],
            "test": [(x, lab(x)) for x in te], "hidden_eval": [(x, lab(x)) for x in hi]}


def eval_bundle(active, seeds):
    """Solve rate on d3/d2/d1/rand groups and mean ops, fixed per-task RNG."""
    out = {g: [0, 0] for g in ("d3", "d2", "d1", "rand")}
    ops = 0
    n = 0
    for name in R:
        group = R[name][1]
        for seed in seeds:
            t = build_task(name, seed)
            ev = IndependentBlindedEvaluatorV4()
            r = E.attempt_empty_library_discovery_v4(
                t, {k: (k in active) for k in KEYS}, BUDGET,
                random.Random(f"comp2|{name}|{seed}"), evaluator=ev, blind_id=ev.blind_arm_id("c2"))
            out[group][1] += 1
            out[group][0] += 1 if r["solved"] else 0
            ops += r["total_ops"]
            n += 1
    return {g: (out[g][0] / out[g][1] if out[g][1] else 0.0) for g in out}, ops / max(1, n)


def dev_stage():
    full, _ = eval_bundle(ALL, DEV_SEEDS)
    deltas = {}
    for k in KEYS:
        s, _ = eval_bundle(ALL - {k}, DEV_SEEDS)
        deltas[k] = {"d3": round(s["d3"] - full["d3"], 4),
                     "d2": round(s["d2"] - full["d2"], 4),
                     "all": round((s["d3"] + s["d2"] + s["d1"] + s["rand"]) / 4
                                  - (full["d3"] + full["d2"] + full["d1"] + full["rand"]) / 4, 4)}
    lodo = {k for k in KEYS if deltas[k]["all"] < -0.02}
    log = {"full": full, "loo": deltas, "lodo": sorted(lodo)}

    def forward(start):
        active, units, steps = set(start), 0, []
        dropped = [k for k in KEYS if k not in active]
        while dropped:
            cur = eval_bundle(active, DEV_SEEDS)[0]
            cand = []
            for k in dropped:
                units += 1
                s = eval_bundle(active | {k}, DEV_SEEDS)[0]
                gain = (s["d3"] + s["d2"] + s["d1"] + s["rand"]) / 4 - \
                       (cur["d3"] + cur["d2"] + cur["d1"] + cur["rand"]) / 4
                cand.append((gain, k, s))
            cand.sort(key=lambda z: (-z[0], z[1]))
            gain, k, s = cand[0]
            if gain > 0.02:
                active.add(k)
                dropped.remove(k)
                steps.append({"lever": k, "gain": round(gain, 4), "units": units})
            else:
                break
        return {"bundle": sorted(active), "units": units, "steps": steps}

    fwd = forward(lodo)
    fwd_empty = forward(set())
    out = {"schema": "cain42.rsi_comp2.dev.v1", "dev_seeds": list(DEV_SEEDS),
           "full": full, "loo": deltas, "lodo": sorted(lodo),
           "fwd_from_lodo": fwd, "fwd_from_empty": fwd_empty,
           "comp1_lodo_eval": eval_bundle(COMP1_LODO, DEV_SEEDS)[0],
           "only3_eval": eval_bundle({"el_three_stage_pipeline_synth"}, DEV_SEEDS)[0],
           "no3_eval": eval_bundle(ALL - {"el_three_stage_pipeline_synth"}, DEV_SEEDS)[0]}
    OUT.mkdir(exist_ok=True)
    (OUT / "COMP2_DEV.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1, default=str))
    return out


def main():
    OUT.mkdir(exist_ok=True)
    beacon = get_drand_beacon()
    bb = bytes.fromhex(beacon["randomness"])
    devd = json.loads((OUT / "COMP2_DEV.json").read_text())
    fwd = set(devd["fwd_from_lodo"]["bundle"])
    fwd_empty = set(devd["fwd_from_empty"]["bundle"])
    lodo = set(devd["lodo"])

    seeds, i = [], 0
    while len(seeds) < N_HELD:
        s = int.from_bytes(hashlib.sha256(bb + b"|comp2|" + i.to_bytes(4, "big")).digest()[:4],
                           "big") % 90000 + 8200000
        if s not in seeds:
            seeds.append(s)
        i += 1
    rng = random.Random("comp2|rand|" + hashlib.sha256(
        (OUT / "COMP2_DEV.json").read_bytes()).hexdigest())
    rand_bundle = set(rng.sample(KEYS, len(fwd)))
    arms = {"ALL10": ALL, "FWD": fwd, "FWD_EMPTY": fwd_empty, "LODO": lodo,
            "LODO_PLUS3": lodo | {"el_three_stage_pipeline_synth"},
            "ONLY3": {"el_three_stage_pipeline_synth"},
            "NO3": ALL - {"el_three_stage_pipeline_synth"},
            "RAND": rand_bundle,
            "DEPTH2_ONLY": {"el_stage1_beam_abstraction",
                            "el_two_stage_compositional_synth"}}
    pre = {
        "schema": "cain42.rsi_comp2.preregistration.v1", "status_line": STATUS,
        "organization": "FIRME AI CORPORATION", "study_id": "RSI-COMP-2-DEPTH3",
        "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "starting_boundary": {"COMP-1": "5bc66075f", "V8 forensic/gate-K": "94ce6b3c2"},
        "question": "Does forward selection recover the depth-3 complement when the dev "
                    "family exposes it, or does static all-lever remain strongest?",
        "family": {"recipes": {k: v[1] for k, v in R.items()}, "dev_seeds": list(DEV_SEEDS),
                   "held_seeds": seeds, "budget": BUDGET, "primary_group": PRIMARY_GROUP},
        "dev": {"full": devd["full"], "lodo": devd["lodo"],
                "fwd_from_lodo": devd["fwd_from_lodo"],
                "fwd_from_empty": devd["fwd_from_empty"]},
        "arms": {k: sorted(v) for k, v in arms.items()},
        "cost_unit": "one candidate-bundle evaluation on the frozen dev family; cost is the "
                     "number of such evaluations (forward steps reported separately)",
        "recovery_rule": "a lever in the final bundle is strictly recovered iff removing it "
                         "drops held-out d3 solve >=0.02 or raises mean ops >=10% at equal solve",
        "hypotheses": {
            "H2": "FWD contains all 10 levers, every lever strictly recovered, cost <=6 "
                  "selection units, d3 solve >=0.90",
            "H2b": "FWD reaches the ALL10 d3 ceiling with fewer levers (exploratory)"},
        "decision": "If H2 holds, recursive selection demonstrates value. Otherwise record "
                    "Outcome B: static all-lever execution is the strongest demonstrated "
                    "architecture in this family; recursive selection has no demonstrated "
                    "value under the tested conditions.",
        "randomness_beacon": beacon,
        "code_hashes": {f: hashlib.sha256((REPO / f).read_bytes()).hexdigest() for f in (
            "cain/meta_evo_v10/comp2_depth3.py",
            "cain/meta_evo_v4/empty_lib_engine_v4.py")},
    }
    pp = OUT / "COMP2_PREREGISTRATION.json"
    pp.write_text(json.dumps(pre, indent=1) + "\n")
    ts_ok, tsa = tsr_stamp(pp)
    pre_sha = hashlib.sha256(pp.read_bytes()).hexdigest()
    print("prereg", pre_sha[:16], "rfc3161", ts_ok, "held seeds", seeds, flush=True)

    rows = []
    for label, bundle in arms.items():
        for seed in seeds:
            s, ops = eval_bundle(bundle, (seed,))
            rows.append({"arm": label, "seed": seed, "d3": s["d3"], "d2": s["d2"],
                         "d1": s["d1"], "rand": s["rand"], "ops": ops,
                         "size": len(bundle)})
    # compute-matched nonrecursive control on the same held seeds
    cm = []
    for seed in seeds:
        solved = ops = n = 0
        for name in R:
            t = build_task(name, seed)
            ev = IndependentBlindedEvaluatorV4()
            r = run_universal_nonrecursive_search(
                t, budget_ops=760, rng=random.Random(f"comp2|cm|{name}|{seed}"),
                evaluator=ev, blind_id=ev.blind_arm_id("c2cm"))
            group = R[name][1]
            if group == "d3":
                solved += 1 if r["solved"] else 0
                n += 1
            ops += r["total_ops"]
        cm.append({"arm": "CM", "seed": seed, "d3": solved / n, "ops": ops, "size": 0})
    rows += cm

    def block(label):
        rs = [r for r in rows if r["arm"] == label]
        return {"arm": label, "n": len(rs),
                "d3": st.fmean(r["d3"] for r in rs),
                "d2": (st.fmean(r["d2"] for r in rs) if "d2" in rs[0] else None),
                "ops": st.fmean(r["ops"] for r in rs),
                "size": rs[0]["size"]}
    stats = {label: block(label) for label in list(arms) + ["CM"]}
    # strict recovery of FWD levers on held-out
    base = eval_bundle(fwd, seeds)
    rec = {}
    for k in sorted(fwd):
        s, ops = eval_bundle(fwd - {k}, seeds)
        rec[k] = {"delta_d3": round(s["d3"] - base[0]["d3"], 4),
                  "ops_ratio": round(ops / base[1], 4) if base[1] else 1.0,
                  "recovered": (s["d3"] - base[0]["d3"] <= -0.02
                                or (ops / base[1] >= 1.10 and s["d3"] >= base[0]["d3"] - 1e-9))}
    units = devd["fwd_from_lodo"]["units"]
    F = {
        "GATE": True,
        "H2_all10": set(fwd) == ALL,
        "H2_recovered": all(rec[k]["recovered"] for k in fwd),
        "H2_cost": units <= COST_LIMIT,
        "H2_solve": base[0]["d3"] >= THRESH,
        "H2b": (set(fwd) != ALL and base[0]["d3"] >= stats["ALL10"]["d3"] - 0.03),
    }
    F["H2"] = all(F[f] for f in ("H2_all10", "H2_recovered", "H2_cost", "H2_solve"))
    res = {"schema": "cain42.rsi_comp2.results.v1", "status_line": STATUS,
           "study_id": pre["study_id"], "prereg_sha256": pre_sha,
           "rfc3161_verified": ts_ok, "rfc3161_tsa": tsa,
           "held_seeds": seeds, "stats": stats, "flags": F,
           "recovery": rec, "fwd_bundle": sorted(fwd),
           "fwd_empty_bundle": sorted(fwd_empty),
           "verdict": "RECURSIVE_SELECTION_SUPPORTED" if F["H2"] else "STATIC_ALL_LEVER_STRONGEST",
           "external_replications": 0, "raw_rows": rows}
    (OUT / "COMP2_RESULTS.json").write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps({k: stats[k] for k in stats}, indent=1, default=str))
    print("recovery", rec)
    print("flags", F, "VERDICT", res["verdict"])


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "dev":
        dev_stage()
    elif len(sys.argv) > 1 and sys.argv[1] == "run":
        main()
