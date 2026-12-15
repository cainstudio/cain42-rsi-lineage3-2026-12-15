"""RSI-HO-16d — nonlinear-transition inference and ambiguity test."""
from __future__ import annotations

import itertools
import json
import pathlib
import random
import statistics as st
import sys
import time

sys.path.insert(0, "/root/cain-studio-platform")
from cain.meta_evo_v10.nonlinear_family import build_nl_tasks, nstates

OUT = pathlib.Path("/root/cain-studio-platform/CAIN42_RSI_HO16D_NONLINEAR_2026-12-12")
OUT.mkdir(exist_ok=True)
TRUE = (2, 1, 1, 11)
DEV = list(range(8001, 8009))
HELD = list(range(8101, 8113))
GRID = [(a, b, c, m) for a in (1, 2, 3) for b in (1, 2, 3) for c in (0, 1, 2) for m in (5, 7, 11, 13)]


def aggs(st):
    return {
        "final": st[-1] if st else 0,
        "sum": sum(st),
        "distinct": len(set(st)),
        "transitions": sum(1 for i in range(1, len(st)) if st[i] != st[i - 1]),
        "even": sum(1 for s in st if s % 2 == 0),
        "longest_run": max((len(list(g)) for _, g in itertools.groupby(st)), default=0),
        "freq_max": max(st.count(s) for s in set(st)) if st else 0,
    }


def solve_task(task, p):
    for f in aggs(nstates(task["train"][0][0][0], *p)).keys():
        ok = True
        for split in ("train", "val", "adv", "test"):
            for x, y in task.get(split, []):
                if aggs(nstates(x[0], *p))[f] != y:
                    ok = False
                    break
            if not ok:
                break
        if ok:
            return f
    return None


def eval_family(tasks, p):
    s = sum(1 for t in tasks if solve_task(t, p) is not None)
    return {"solved": s, "n": len(tasks), "rate": round(s / max(1, len(tasks)), 4)}


def main():
    t0 = time.perf_counter()
    dev = [t for sd in DEV for t in build_nl_tasks(sd, TRUE) if t["task_id"] == "nl_final"]
    consistent = []
    for p in GRID:
        if all(all(nstates(x[0], *p)[-1] == y for x, y in t["train"]) for t in dev):
            consistent.append(p)
    held = [t for sd in HELD for t in build_nl_tasks(sd, TRUE)]
    rates = {str(p): eval_family(held, p)["rate"] for p in consistent}
    out = {
        "schema": "cain42.rsi_ho16d.nonlinear.v1",
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "dev_seeds": DEV, "held_seeds": HELD, "true_params": list(TRUE),
        "consistent_set": [list(p) for p in consistent],
        "size": len(consistent),
        "true_in_set": TRUE in consistent,
        "true_rate": rates.get(str(TRUE)),
        "rate_min": min(rates.values()) if rates else None,
        "rate_median": round(st.median(rates.values()), 4) if rates else None,
        "rate_max": max(rates.values()) if rates else None,
        "wall_seconds": round(time.perf_counter() - t0, 2),
    }
    if len(consistent) > 1 and TRUE in consistent:
        out["verdict"] = "AMBIGUITY_DEMONSTRATED"
    elif consistent == [TRUE] and rates.get(str(TRUE), 0) >= 0.9:
        out["verdict"] = "NONLINEAR_INFERENCE_SUPPORTED"
    else:
        out["verdict"] = "NONLINEAR_INFERENCE_NOT_SUPPORTED"
    (OUT / "NONLINEAR_RESULTS.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
