"""RSI-HO-16f — scaled active experiment design (7 hypotheses, entropy).

H0 = 7 parameters consistent with `nl_transitions` on two dev inputs.
For each fresh input, choose the observable with the lowest expected posterior
set size (entropy proxy), observe the true outcome, filter, repeat. Compare to
random and fixed observables at the same budget.
"""
from __future__ import annotations

import json
import pathlib
import random
import statistics as st
import sys
import time

sys.path.insert(0, "/root/cain-studio-platform")
from cain.meta_evo_v10.nonlinear_family import build_nl_tasks, nstates

OUT = pathlib.Path("/root/cain-studio-platform/CAIN42_RSI_HO16F_ENTROPY_2026-12-12")
OUT.mkdir(exist_ok=True)
TRUE = (2, 1, 1, 11)
GRID = [(a, b, c, m) for a in (1, 2, 3) for b in (1, 2, 3) for c in (0, 1, 2) for m in (5, 7, 11, 13)]
OBS = {
    "final": lambda s: s[-1] if s else 0,
    "sum": sum,
    "distinct": lambda s: len(set(s)),
    "even": lambda s: sum(1 for v in s if v % 2 == 0),
    "transitions": lambda s: sum(1 for i in range(1, len(s)) if s[i] != s[i - 1]),
}
HELD = list(range(9101, 9113))
MAX_STEPS = 6


def pred(p, x, o):
    return OBS[o](nstates(x[0], *p))


def build_h0():
    dev = [t for sd in (8001, 8002) for t in build_nl_tasks(sd, TRUE) if t["task_id"] == "nl_transitions"]
    pairs = [(t["train"][i]) for t in dev for i in range(min(2, len(t["train"])))]
    return [p for p in GRID if all(pred(p, x, "transitions") == y for x, y in pairs)]


def expected_posterior(H, x, o):
    groups = {}
    for p in H:
        groups.setdefault(pred(p, x, o), []).append(p)
    n = len(H)
    return sum((len(g) / n) ** 2 for g in groups.values())


def simulate(H0, x, strategy, rng):
    H = list(H0)
    for step in range(1, MAX_STEPS + 1):
        if strategy == "targeted":
            o = min(OBS, key=lambda o: (expected_posterior(H, x, o), o))
        elif strategy == "random":
            o = rng.choice(list(OBS))
        else:  # fixed
            o = "final"
        y = pred(TRUE, x, o)
        H = [p for p in H if pred(p, x, o) == y]
        if len(H) == 1:
            return step, H[0]
    return None, None


def main():
    H0 = build_h0()
    rng = random.Random("ho16f")
    res = {}
    for strat in ("targeted", "random", "fixed"):
        counts, correct = [], 0
        for sd in HELD:
            x = build_nl_tasks(sd, TRUE)[0]["test"][0][0]
            c, w = simulate(H0, x, strat, rng)
            counts.append(c)
            correct += int(w == TRUE)
        ok = [c for c in counts if c is not None]
        censored = [c if c is not None else MAX_STEPS for c in counts]
        res[strat] = {"mean_evals": round(st.fmean(ok), 3) if ok else None,
                      "mean_evals_censored": round(st.fmean(censored), 3),
                      "success_at_1": round(sum(1 for c in counts if c == 1) / len(HELD), 3),
                      "unique_rate": round(correct / len(HELD), 3),
                      "max_evals": max(ok) if ok else None}
    out = {"schema": "cain42.rsi_ho16f.entropy.v1",
           "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "H0_size": len(H0), "H0": [list(p) for p in H0], "true": list(TRUE),
           "held_seeds": HELD, "results": res,
           "verdict": ("SCALED_ACTIVE_DESIGN_SUPERIOR"
                       if res["targeted"]["success_at_1"] == 1.0
                       and res["targeted"]["unique_rate"] == 1.0
                       and res["targeted"]["mean_evals_censored"] < res["random"]["mean_evals_censored"]
                       and res["targeted"]["mean_evals_censored"] < res["fixed"]["mean_evals_censored"]
                       else "SCALED_ACTIVE_DESIGN_NOT_SUPERIOR")}
    (OUT / "ENTROPY_RESULTS.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
