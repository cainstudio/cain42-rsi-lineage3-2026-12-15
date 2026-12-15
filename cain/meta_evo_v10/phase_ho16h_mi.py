"""RSI-HO-16h — exact mutual-information-per-cost active selection.

Replaces the HO-16g posterior-size/cost proxy with exact entropy reduction:
    MI(H; o | x) = log2|H| - sum_g (|g|/|H|) log2|g|,
where g are the outcome groups of o on input x.  Policy: maximize MI / cost.
72 fresh inputs; budget 20.
"""
from __future__ import annotations

import json
import math
import pathlib
import random
import statistics as st
import sys
import time

sys.path.insert(0, "/root/cain-studio-platform")
from cain.meta_evo_v10.nonlinear_family import build_nl_tasks
from cain.meta_evo_v10.phase_ho16f_entropy import build_h0, pred

OUT = pathlib.Path("/root/cain-studio-platform/CAIN42_RSI_HO16H_MI_2026-12-12")
OUT.mkdir(exist_ok=True)
TRUE = (2, 1, 1, 11)
COST = {"final": 1, "sum": 2, "distinct": 3, "transitions": 4, "even": 5}
SEEDS = list(range(9301, 9313))
BUDGET = 20


def mi(H, x, o):
    if len(H) < 2:
        return 0.0
    groups = {}
    for p in H:
        groups.setdefault(pred(p, x, o), []).append(p)
    n = len(H)
    h_before = math.log2(n)
    h_after = sum((len(g) / n) * math.log2(len(g)) for g in groups.values())
    return max(0.0, h_before - h_after)


def choose(H, x, strategy, rng):
    if strategy == "targeted":
        return max(COST, key=lambda o: (mi(H, x, o) / COST[o], o))
    if strategy == "random":
        return rng.choice(list(COST))
    if strategy == "cheapest":
        return min(COST, key=COST.get)
    return "final"


def simulate(H0, x, strategy, rng):
    H = list(H0)
    spent = 0
    while spent < BUDGET and len(H) > 1:
        o = choose(H, x, strategy, rng)
        spent += COST[o]
        y = pred(TRUE, x, o)
        H = [p for p in H if pred(p, x, o) == y]
    return (spent, H[0]) if len(H) == 1 else (None, None)


def main():
    H0 = build_h0()
    rng = random.Random("ho16h")
    inputs = [build_nl_tasks(sd, TRUE)[0]["test"][i][0] for sd in SEEDS for i in range(6)]
    out = {"schema": "cain42.rsi_ho16h.mi.v1",
           "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "H0_size": len(H0), "n_inputs": len(inputs), "costs": COST,
           "budget": BUDGET, "results": {}}
    for strat in ("targeted", "random", "fixed", "cheapest"):
        costs, correct = [], 0
        for x in inputs:
            c, w = simulate(H0, x, strat, rng)
            costs.append(c)
            correct += int(w == TRUE)
        cens = [c if c is not None else BUDGET for c in costs]
        out["results"][strat] = {"success_rate": round(correct / len(inputs), 3),
                                 "mean_cost_censored": round(st.fmean(cens), 3)}
    t = out["results"]["targeted"]
    others = [out["results"][s] for s in ("random", "fixed", "cheapest")]
    out["verdict"] = ("MI_COST_SELECTION_SUPERIOR"
                      if t["success_rate"] >= max(o["success_rate"] for o in others)
                      and t["mean_cost_censored"] <= min(o["mean_cost_censored"] for o in others)
                      else "MI_COST_SELECTION_NOT_SUPERIOR")
    (OUT / "MI_RESULTS.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
