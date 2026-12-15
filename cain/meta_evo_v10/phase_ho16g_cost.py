"""RSI-HO-16g — cost-aware active experiment selection.

Same 7-hypothesis set as HO-16f, but observations now have different costs.
Policies: targeted (expected posterior reduction per unit cost), random, fixed
(always 'final'), and cheapest (always the lowest-cost observable).  Budget 20.
"""
from __future__ import annotations

import json
import pathlib
import random
import statistics as st
import sys
import time

sys.path.insert(0, "/root/cain-studio-platform")
from cain.meta_evo_v10.phase_ho16f_entropy import build_h0, expected_posterior, pred

OUT = pathlib.Path("/root/cain-studio-platform/CAIN42_RSI_HO16G_COST_2026-12-12")
OUT.mkdir(exist_ok=True)
TRUE = (2, 1, 1, 11)
COST = {"final": 1, "sum": 2, "distinct": 3, "transitions": 4, "even": 5}
HELD = list(range(9201, 9213))
BUDGET = 20


def choose(H, x, strategy, rng):
    if strategy == "targeted":
        return min(COST, key=lambda o: (expected_posterior(H, x, o) / COST[o], o))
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
    rng = random.Random("ho16g")
    out = {"schema": "cain42.rsi_ho16g.cost.v1",
           "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "H0_size": len(H0), "costs": COST, "budget": BUDGET, "results": {}}
    for strat in ("targeted", "random", "fixed", "cheapest"):
        costs, correct = [], 0
        for sd in HELD:
            x = __import__("cain.meta_evo_v10.nonlinear_family", fromlist=["build_nl_tasks"]).build_nl_tasks(sd, TRUE)[0]["test"][0][0]
            c, w = simulate(H0, x, strat, rng)
            costs.append(c)
            correct += int(w == TRUE)
        cens = [c if c is not None else BUDGET for c in costs]
        out["results"][strat] = {"success_rate": round(correct / len(HELD), 3),
                                 "mean_cost_censored": round(st.fmean(cens), 3),
                                 "resolved_at_budget": sum(1 for c in costs if c is not None)}
    t = out["results"]["targeted"]
    others = [out["results"][s] for s in ("random", "fixed", "cheapest")]
    out["verdict"] = ("COST_AWARE_SELECTION_SUPERIOR"
                      if t["success_rate"] == 1.0
                      and t["mean_cost_censored"] <= min(o["mean_cost_censored"] for o in others)
                      else "COST_AWARE_SELECTION_NOT_SUPERIOR")
    (OUT / "COST_RESULTS.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
