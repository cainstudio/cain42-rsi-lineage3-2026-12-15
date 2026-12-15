"""RSI-HO-16e — ambiguity-aware active experiment design.

Start from the consistent set left by `nl_distinct`:
    H = {(1,2,2,11), (2,1,1,11)}
For each fresh input, choose the observable that maximally discriminates the
hypotheses (targeted) vs a random observable, and count evaluations until the
consistent set collapses to one.  The true hypothesis is (2,1,1,11).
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

OUT = pathlib.Path("/root/cain-studio-platform/CAIN42_RSI_HO16E_ACTIVE_2026-12-12")
OUT.mkdir(exist_ok=True)
TRUE = (2, 1, 1, 11)
FALSE = (1, 2, 2, 11)
H0 = [FALSE, TRUE]
SEEDS = list(range(9001, 9013))

OBS = {
    "final": lambda st_: st_[-1] if st_ else 0,
    "sum": sum,
    "even": lambda st_: sum(1 for s in st_ if s % 2 == 0),
    "transitions": lambda st_: sum(1 for i in range(1, len(st_)) if st_[i] != st_[i - 1]),
}


def pred(p, x, obs):
    return OBS[obs](nstates(x[0], *p))


def discriminating(obs, x):
    return len({pred(p, x, obs) for p in H0}) > 1


def count_to_unique(x, order):
    H = list(H0)
    for i, obs in enumerate(order):
        y = pred(TRUE, x, obs)
        H = [p for p in H if pred(p, x, obs) == y]
        if len(H) == 1:
            return i + 1, H[0]
    return None, None


def main():
    rng = random.Random("ho16e")
    targeted_counts, random_counts, targeted_ok, random_ok = [], [], 0, 0
    rows = []
    for sd in SEEDS:
        x = build_nl_tasks(sd, TRUE)[0]["test"][0][0]  # fresh input (seq, k)
        find_disc = [o for o in OBS if discriminating(o, x)]
        targeted_order = sorted(OBS, key=lambda o: (o not in find_disc, o))
        random_order = list(OBS)
        rng.shuffle(random_order)
        tc, tw = count_to_unique(x, targeted_order)
        rc, rw = count_to_unique(x, random_order)
        targeted_counts.append(tc)
        random_counts.append(rc)
        targeted_ok += int(tw == TRUE)
        random_ok += int(rw == TRUE)
        rows.append({"seed": sd, "discriminating": find_disc, "targeted_count": tc,
                     "random_count": rc, "targeted_winner": tw, "random_winner": rw})
    tc_mean = st.fmean(c for c in targeted_counts if c is not None)
    rc_mean = st.fmean(c for c in random_counts if c is not None)
    out = {"schema": "cain42.rsi_ho16e.active.v1",
           "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "seeds": SEEDS, "initial_set": [list(FALSE), list(TRUE)],
           "targeted_mean_evals": round(tc_mean, 3),
           "random_mean_evals": round(rc_mean, 3),
           "targeted_unique_rate": round(targeted_ok / len(SEEDS), 3),
           "random_unique_rate": round(random_ok / len(SEEDS), 3),
           "verdict": ("ACTIVE_DISCRIMINATION_SUPERIOR"
                       if targeted_ok == len(SEEDS) and tc_mean < rc_mean else
                       "ACTIVE_DISCRIMINATION_NOT_SUPERIOR"),
           "rows": rows}
    (OUT / "ACTIVE_RESULTS.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({k: v for k, v in out.items() if k != "rows"}, indent=1))


if __name__ == "__main__":
    main()
