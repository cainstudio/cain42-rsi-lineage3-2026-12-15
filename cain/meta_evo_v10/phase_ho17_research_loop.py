"""RSI-HO-17 — MI/cost experiment selection over REAL engine runs.

Failure under study: the constraint/scheduling family floors without a
dedicated schema.  Two competing mechanism hypotheses:

  H_BUDGET : the failure is budget-limited  -> E2 (600 ops) solves, E3 solves.
  H_REPR   : the failure is representation-limited -> only E3 (schema) solves.

Experiments (actual engine runs, different costs):
  E1: prior without constraint schema, 300 ops/task (cheap)
  E2: prior without constraint schema, 600 ops/task (medium)
  E3: prior + CONSTRAINT_SCHEMA, 300 ops/task (cheap, oracle representation)

Prediction matrix (solve = >=4/8 tasks):
  H_BUDGET: E1 fail, E2 solve, E3 solve
  H_REPR  : E1 fail, E2 fail,  E3 solve

Policy: choose the experiment maximizing expected entropy reduction per unit
cost over the current hypothesis set; observe the real outcome; filter; repeat.
Compare to random and fixed experiment order.
"""
from __future__ import annotations

import copy
import json
import math
import pathlib
import random
import statistics as st
import sys
import time

sys.path.insert(0, "/root/cain-studio-platform")
from cain.meta_evo_v4.blinded_evaluator_v4 import IndependentBlindedEvaluatorV4
from cain.meta_evo_v4.empty_lib_engine_v4 import M0_EL_WEAK
from cain.meta_evo_v5.phase_rsi_ho6_confirmatory import eval_mech_v5_crn
from cain.meta_evo_v7 import expanded_engine
from cain.meta_evo_v7.constraint_family import build_constraint_tasks

OUT = pathlib.Path("/root/cain-studio-platform/CAIN42_RSI_HO17_RESEARCH_LOOP_2026-12-12")
OUT.mkdir(exist_ok=True)
PRIOR = ["el_stage1_beam_abstraction", "el_two_stage_compositional_synth",
         "el_three_stage_pipeline_synth", "el_graph_bfs",
         "el_dynamic_schema", "el_automata_schema"]
COSTS = {"E1": 2400, "E2": 4800, "E3": 2400}
HYP = ("H_BUDGET", "H_REPR")
PRED = {
    "H_BUDGET": {"E1": False, "E2": True, "E3": True},
    "H_REPR": {"E1": False, "E2": False, "E3": True},
}
TRUE_H = "H_REPR"
SEEDS = list(range(9401, 9407))


def run_experiment(cfg, seed):
    ev = IndependentBlindedEvaluatorV4()
    bid = ev.blind_arm_id(f"HO17_{cfg}")
    mech = copy.deepcopy(M0_EL_WEAK)
    for lv in PRIOR:
        mech[lv] = True
    if cfg == "E3":
        mech["el_constraint_schema"] = True
    budget = 600 if cfg == "E2" else 300
    er = eval_mech_v5_crn(mech, build_constraint_tasks(seed), budget, seed, f"ho17_{cfg}", ev, bid)
    return er["solved"] / max(1, er["n"]) >= 0.5


def entropy(ps):
    return -sum(p * math.log2(p) for p in ps if p > 0)


def mi(H, cfg):
    groups = {}
    for h in H:
        groups.setdefault(PRED[h][cfg], []).append(h)
    n = len(H)
    return entropy([len(g) / n for g in groups.values()])


def choose(H, rng, strategy):
    if strategy == "targeted":
        return max(COSTS, key=lambda c: (mi(H, c) / COSTS[c], c))
    if strategy == "random":
        return rng.choice(list(COSTS))
    return "E1"


def simulate(seed, strategy, rng, observed):
    H = list(HYP)
    order = []
    while len(H) > 1:
        cfg = choose(H, rng, strategy)
        if cfg in observed:
            # avoid re-running; fall back to an unobserved one
            rest = [c for c in COSTS if c not in observed]
            if not rest:
                break
            cfg = rest[0]
        outcome = run_experiment(cfg, seed)
        observed.add(cfg)
        order.append(cfg)
        H = [h for h in H if PRED[h][cfg] == outcome]
        if len(order) >= 3:
            break
    return order, (H[0] if len(H) == 1 else None)


def main():
    expanded_engine.install()
    rng = random.Random("ho17")
    out = {"schema": "cain42.rsi_ho17.research_loop.v1",
           "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "hypotheses": list(HYP), "predictions": PRED, "costs": COSTS,
           "true_hypothesis": TRUE_H, "seeds": SEEDS, "results": {}}
    for strat in ("targeted", "random", "fixed"):
        counts, correct, orders = [], 0, []
        for sd in SEEDS:
            order, winner = simulate(sd, strat, rng, set())
            counts.append(len(order))
            correct += int(winner == TRUE_H)
            orders.append(order)
        out["results"][strat] = {"mean_experiments": round(st.fmean(counts), 3),
                                 "identified_rate": round(correct / len(SEEDS), 3),
                                 "orders": orders}
    out["verdict"] = ("REAL_LOOP_MI_SELECTION_SUPERIOR"
                      if out["results"]["targeted"]["identified_rate"] == 1.0
                      and out["results"]["targeted"]["mean_experiments"] <= min(
                          out["results"][s]["mean_experiments"] for s in ("random", "fixed"))
                      else "REAL_LOOP_MI_SELECTION_NOT_SUPERIOR")
    (OUT / "RESEARCH_LOOP_RESULTS.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
