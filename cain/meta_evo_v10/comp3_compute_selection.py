"""RSI-COMP-3 — compute-aware and composition-aware selection on the COMP-2 family.

COMP-2/2R established:
  * the depth-3 family is valid (removing `three_stage` drops d3 solve 1.000 -> 0.028);
  * solve-margin forward selection (FWD_SOLVE, 5 levers) matches static ALL10 on d3/d2
    but costs more ops (908.2 vs 767.2 on the COMP-2R held salt);
  * only `three_stage` is strictly recovered; efficiency levers are invisible to a
    solve-margin selector.

A dev probe found a second trap: single-lever forward selection with a compute objective
still gets stuck at d3-only, because `stage1_beam_abstraction` and
`two_stage_compositional_synth` are only useful **together** (neither alone improves
solve or ops). COMP-3 therefore tests both a single-lever compute-aware rule and a
pairwise-fallback (composition-aware) rule.

Family: COMP-2R's 7 recipes, budget 1000, dev seeds 9201-9203. Held: 16 fresh drand seeds.
Rules frozen on dev before held:
  FWD_SOLVE  : COMP-2R's solve-margin bundle (previous generation).
  FWD_SINGLE : forward from empty; add a lever if it raises d3+d2 >0.02, or at equal solve
               reduces ops >=5%; no multi-lever moves.
  FWD_PAIR   : same, but when no single lever is eligible, evaluate all pairs and add the
               best pair if eligible (crosses the beam/two_stage complementarity trap).
  LODO_COST  : backward from ALL10; remove a lever if d3/d2 stay within 0.02 of ALL10 and
               the removal does not raise ops by >5%; greedily remove the fastest.

Held arms: ALL10, FWD_SOLVE, FWD_SINGLE, FWD_PAIR, LODO_COST, ONLY3, NO_BEAM, RAND, CM.

Preregistered (primary FWD_PAIR):
  H1 FWD_PAIR d3 >= ALL10 d3 - 0.02 and d2 >= ALL10 d2 - 0.02
  H2 FWD_PAIR ops <= 0.95 * FWD_SOLVE ops
  H3 FWD_PAIR ops <= 1.02 * ALL10 ops
  H4 len(FWD_PAIR) < 10
  H5 FWD_PAIR d2 > FWD_SINGLE d2 (the pair rule crosses the trap)
Decision:
  COMPOSITION_AWARE_COMPUTE_SELECTION_SUPPORTED iff H1-H5
  PARTIAL iff H1 and H2
  NOT_SUPPORTED otherwise.
All candidate evaluations and ops are charged. 0 model calls; external replications 0.
"""
from __future__ import annotations

import hashlib
import json
import multiprocessing as mp
import pathlib
import random
import statistics as st
import sys
import time

REPO = pathlib.Path("/root/cain-studio-platform")
sys.path.insert(0, str(REPO))

from cain.meta_evo_v3.phase4_rsi_so2 import get_drand_beacon, tsr_stamp  # noqa: E402
from cain.meta_evo_v4.blinded_evaluator_v4 import IndependentBlindedEvaluatorV4  # noqa: E402
from cain.meta_evo_v5.universal_nonrec_control_v5 import run_universal_nonrecursive_search  # noqa: E402
from cain.meta_evo_v10 import comp2_depth3 as C  # noqa: E402

OUT = REPO / "CAIN42_RSI_COMP3_COMPUTE_SELECTION_2026-12-13"
STATUS = "AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"
KEYS = list(C.KEYS)
ALL = set(KEYS)
DEV = tuple(C.DEV_SEEDS)
N_HELD = 16
SOLVE_TOL = 0.02
OPS_GAIN = 0.05
ARMS = ("ALL10", "FWD_SOLVE", "FWD_SINGLE", "FWD_PAIR", "LODO_COST", "ONLY3", "NO_BEAM",
        "RAND", "CM")


def ev(active, seeds):
    return C.eval_bundle(set(active), list(seeds))


def cap(solve):
    return solve.get("d3", 0.0) + solve.get("d2", 0.0)


def _eligible(ds, do):
    return ds > SOLVE_TOL or (abs(ds) <= SOLVE_TOL and do >= OPS_GAIN)


def forward(dev_seeds, pair_fallback):
    cur, steps = set(), []
    while len(cur) < len(KEYS):
        base_s, base_o = ev(cur, dev_seeds)
        cands = []
        for k in KEYS:
            if k in cur:
                continue
            s, o = ev(cur | {k}, dev_seeds)
            ds = cap(s) - cap(base_s)
            do = ((base_o - o) / base_o) if base_o else 0.0
            if _eligible(ds, do):
                cands.append(((round(ds, 6), round(do, 6)), [k], s, o, ds, do))
        if not cands and pair_fallback:
            rem = [k for k in KEYS if k not in cur]
            for i in range(len(rem)):
                for j in range(i + 1, len(rem)):
                    pair = sorted([rem[i], rem[j]])
                    s, o = ev(cur | set(pair), dev_seeds)
                    ds = cap(s) - cap(base_s)
                    do = ((base_o - o) / base_o) if base_o else 0.0
                    if _eligible(ds, do):
                        cands.append(((round(ds, 6), round(do, 6)), pair, s, o, ds, do))
        if not cands:
            break
        best = max(cands, key=lambda z: (z[0][0], z[0][1], tuple(z[1])))
        cur.update(best[1])
        steps.append({"added": best[1], "delta_cap": round(best[4], 4),
                      "ops_gain": round(best[5], 4), "solve": best[2],
                      "ops": round(best[3], 2)})
    return cur, steps


def select(dev_seeds):
    full_s, full_o = ev(ALL, dev_seeds)
    pre2r = json.loads((REPO / "CAIN42_RSI_COMP2R_DEPTH3_2026-12-13"
                        / "COMP2_PREREGISTRATION.json").read_text())
    fwd_solve = set(pre2r["arms"]["FWD"])
    fwd_single, single_steps = forward(dev_seeds, False)
    fwd_pair, pair_steps = forward(dev_seeds, True)

    cur, lodo_steps = set(ALL), []
    while True:
        cands = []
        for k in cur:
            s, o = ev(cur - {k}, dev_seeds)
            if (s["d3"] >= full_s["d3"] - SOLVE_TOL and s["d2"] >= full_s["d2"] - SOLVE_TOL
                    and o <= full_o * (1 + OPS_GAIN)):
                cands.append((o, k, s))
        if not cands:
            break
        o, k, s = min(cands, key=lambda z: (z[0], z[1]))
        cur.remove(k)
        lodo_steps.append({"removed": k, "solve": s, "ops": round(o, 2)})
    return {"full_solve": full_s, "full_ops": round(full_o, 2),
            "fwd_solve": sorted(fwd_solve), "fwd_single": sorted(fwd_single),
            "fwd_pair": sorted(fwd_pair), "lodo_cost": sorted(cur),
            "single_steps": single_steps, "pair_steps": pair_steps,
            "lodo_steps": lodo_steps}


def _job(args):
    arm, name, seed, active = args
    t = C.build_task(name, seed)
    evl = IndependentBlindedEvaluatorV4()
    r = C.E.attempt_empty_library_discovery_v4(
        t, {k: (k in active) for k in KEYS}, C.BUDGET,
        random.Random(f"comp3|{arm}|{name}|{seed}"),
        evaluator=evl, blind_id=evl.blind_arm_id(f"COMP3_{arm}"))
    return {"arm": arm, "task": name, "seed": seed,
            "d3": 1.0 if (name.startswith("d3") and r["solved"]) else 0.0,
            "d2": 1.0 if (name.startswith("d2") and r["solved"]) else 0.0,
            "d1": 1.0 if (name == "d1_max" and r["solved"]) else 0.0,
            "rand": 1.0 if (name == "rand" and r["solved"]) else 0.0,
            "ops": r["total_ops"], "size": len(active)}


def _cm_job(task):
    evl = IndependentBlindedEvaluatorV4()
    r = run_universal_nonrecursive_search(
        task, budget_ops=760, rng=random.Random(f"comp3|cm|{task['task_id']}"),
        evaluator=evl, blind_id=evl.blind_arm_id("COMP3_CM"))
    return {"arm": "CM", "task": task["task_id"], "seed": None,
            "d3": 1.0 if r["solved"] else 0.0, "d2": None, "d1": None, "rand": None,
            "ops": r["total_ops"], "size": 0}


def confirm():
    dev = select(DEV)
    beacon = get_drand_beacon()
    bb = bytes.fromhex(beacon["randomness"])
    seeds, i = [], 0
    while len(seeds) < N_HELD:
        s = int.from_bytes(hashlib.sha256(bb + b"|comp3|" + i.to_bytes(4, "big")).digest()[:4],
                           "big") % 90000 + 9400
        if s not in seeds:
            seeds.append(s)
        i += 1
    arms = {"ALL10": set(KEYS), "FWD_SOLVE": set(dev["fwd_solve"]),
            "FWD_SINGLE": set(dev["fwd_single"]), "FWD_PAIR": set(dev["fwd_pair"]),
            "LODO_COST": set(dev["lodo_cost"]),
            "ONLY3": {"el_three_stage_pipeline_synth"},
            "NO_BEAM": set(KEYS) - {"el_stage1_beam_abstraction"}}
    rng = random.Random("comp3|rand|" + hashlib.sha256(
        json.dumps(dev, sort_keys=True).encode()).hexdigest())
    arms["RAND"] = set(rng.sample(KEYS, max(1, len(arms["FWD_PAIR"]))))
    pre = {
        "schema": "cain42.rsi_comp3.preregistration.v1",
        "organization": "FIRME AI CORPORATION", "status_line": STATUS,
        "study_id": "RSI-COMP-3-COMPUTE-SELECTION",
        "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "question": "Can compute-aware selection, with a pairwise fallback for complementary "
                    "levers, match static ALL10 solve at lower or equal ops with fewer levers?",
        "family": {"source": "COMP-2R depth-3 family, reused unchanged",
                   "recipes": [k for k in C.R], "dev_seeds": list(DEV),
                   "held_seeds": seeds, "budget": C.BUDGET},
        "dev_selection": dev,
        "arms": {a: sorted(s) for a, s in arms.items()},
        "hypotheses": {
            "H1": "FWD_PAIR d3 >= ALL10 d3 - 0.02 and d2 >= ALL10 d2 - 0.02",
            "H2": "FWD_PAIR ops <= 0.95 * FWD_SOLVE ops",
            "H3": "FWD_PAIR ops <= 1.02 * ALL10 ops",
            "H4": "len(FWD_PAIR) < 10",
            "H5": "FWD_PAIR d2 > FWD_SINGLE d2 (pair fallback crosses the trap)",
        },
        "decision": "COMPOSITION_AWARE_COMPUTE_SELECTION_SUPPORTED iff H1-H5; PARTIAL iff "
                    "H1 and H2; NOT_SUPPORTED otherwise.",
        "prediction": "FWD_SINGLE gets stuck at d3-only (beam and two_stage are complementary). "
                      "FWD_PAIR adds the pair, recovers d2, then adds efficiency levers that "
                      "lower ops; H1-H5 pass if the pair rule matches ALL10 solve at <=1.02x "
                      "ops with <10 levers. If not, static all-lever remains strongest.",
        "compute_limit": "dev: full + singles + pairs + backward, 3 seeds; held: 9 arms x 7 "
                         "recipes x 16 seeds; all ops charged.",
        "randomness_beacon": beacon,
        "code_hashes": {f: hashlib.sha256((REPO / f).read_bytes()).hexdigest() for f in (
            "cain/meta_evo_v10/comp3_compute_selection.py",
            "cain/meta_evo_v10/comp2_depth3.py",
            "cain/meta_evo_v4/empty_lib_engine_v4.py")},
    }
    pp = OUT / "COMP3_PREREGISTRATION.json"
    pp.write_text(json.dumps(pre, indent=1) + "\n")
    ts_ok, tsa = tsr_stamp(pp)
    pre_sha = hashlib.sha256(pp.read_bytes()).hexdigest()
    print("prereg", pre_sha[:16], "seeds", seeds[:3], "rfc3161", ts_ok, flush=True)

    jobs = []
    for arm in ("ALL10", "FWD_SOLVE", "FWD_SINGLE", "FWD_PAIR", "LODO_COST", "ONLY3",
                "NO_BEAM", "RAND"):
        for name in C.R:
            for seed in seeds:
                jobs.append((arm, name, seed, arms[arm]))
    with mp.get_context("fork").Pool(8, maxtasksperchild=50) as p:
        rows = p.map(_job, jobs, chunksize=1)
        rows += p.map(_cm_job, [C.build_task(n, seeds[0]) for n in C.R], chunksize=1)

    by = {}
    for r in rows:
        by.setdefault(r["arm"], []).append(r)

    def mean(a, f):
        if f in ("d3", "d2"):
            vals = [r[f] for r in by[a] if r["task"].startswith(f)]
        else:
            vals = [r[f] for r in by[a] if r.get(f) is not None]
        return st.fmean(vals) if vals else None

    stats = {a: {"d3": mean(a, "d3"), "d2": mean(a, "d2"),
                 "ops": st.fmean(r["ops"] for r in by[a]) if by[a] else None,
                 "size": max((r["size"] for r in by[a]), default=0)} for a in arms}
    F = {
        "H1": (stats["FWD_PAIR"]["d3"] >= stats["ALL10"]["d3"] - SOLVE_TOL
               and stats["FWD_PAIR"]["d2"] >= stats["ALL10"]["d2"] - SOLVE_TOL),
        "H2": stats["FWD_PAIR"]["ops"] <= 0.95 * stats["FWD_SOLVE"]["ops"],
        "H3": stats["FWD_PAIR"]["ops"] <= 1.02 * stats["ALL10"]["ops"],
        "H4": len(arms["FWD_PAIR"]) < 10,
        "H5": stats["FWD_PAIR"]["d2"] > stats["FWD_SINGLE"]["d2"],
    }
    verdict = ("COMPOSITION_AWARE_COMPUTE_SELECTION_SUPPORTED" if all(F.values()) else
               "PARTIAL" if (F["H1"] and F["H2"]) else "NOT_SUPPORTED")
    out = {"schema": "cain42.rsi_comp3.results.v1",
           "organization": "FIRME AI CORPORATION", "status_line": STATUS,
           "study_id": pre["study_id"], "prereg_sha256": pre_sha,
           "rfc3161_verified": ts_ok, "rfc3161_tsa": tsa,
           "held_seeds": seeds, "dev_selection": dev,
           "arms": {a: sorted(s) for a, s in arms.items()},
           "stats": stats, "flags": F, "verdict": verdict,
           "external_replications": 0, "raw_rows": rows}
    (OUT / "COMP3_RESULTS.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({"stats": stats, "flags": F, "verdict": verdict}, indent=1))


if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "run":
    confirm()
