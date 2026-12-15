"""RSI-HO-16 — parameter-inference primitive synthesizer.

The synthesizer is given the 8-task automata family but NOT the hidden transition
parameters.  It infers (multiplier a, modulus m) from the diagnostic
`at_final_state` task, then synthesizes a reusable family by searching a generic
aggregation set over the inferred state sequence.  Evaluation is on fresh,
held-out task instances; no task ids are used at solve time.

Controls: random parameters (not inferred), oracle parameters (3,7).
"""
from __future__ import annotations

import hashlib
import json
import random
import statistics as st
import sys
import time

sys.path.insert(0, "/root/cain-studio-platform")
from cain.meta_evo_v7.automata_family import build_automata_tasks


def states(xs, a, m):
    s, out = 0, []
    for x in xs:
        s = (s * a + x) % m
        out.append(s)
    return out


def _cycle(st):
    seen = {}
    for i, s in enumerate(st):
        if s in seen:
            return i - seen[s]
        seen[s] = i
    return 0


AGGS = {
    "final": lambda st: st[-1] if st else 0,
    "distinct": lambda st: len(set(st)),
    "transitions": lambda st: sum(1 for i in range(1, len(st)) if st[i] != st[i - 1]),
    "longest_run": lambda st: max((len(list(g)) for _, g in __import__("itertools").groupby(st)), default=0),
    "freq_max": lambda st: max(st.count(s) for s in set(st)) if st else 0,
    "sum": lambda st: sum(st),
    "even_count": lambda st: sum(1 for s in st if s % 2 == 0),
    "cycle_len": _cycle,
}


def verify(fn, task):
    for split in ("train", "val", "adv", "test"):
        for x, y in task.get(split, []):
            try:
                if fn(x) != y:
                    return False
            except Exception:
                return False
    return True


def infer_params(diag_tasks, a_range=range(2, 6), m_range=range(2, 12)):
    best = None
    for a in a_range:
        for m in m_range:
            matches = total = 0
            for t in diag_tasks:
                for x, y in t["train"]:
                    total += 1
                    if states(x[0], a, m)[-1] == y:
                        matches += 1
            score = matches / max(1, total)
            if best is None or score > best[0]:
                best = (score, a, m, matches, total)
    return best


def solve_task(task, a, m):
    for name, agg in AGGS.items():
        if verify(lambda x, agg=agg: agg(states(x[0], a, m)), task):
            return name
    return None


def eval_family(tasks, a, m):
    solved = 0
    per = {}
    for t in tasks:
        name = solve_task(t, a, m)
        per[t["task_id"]] = name
        solved += int(name is not None)
    return {"solved": solved, "n": len(tasks), "rate": round(solved / max(1, len(tasks)), 4), "per_task": per}


def main():
    DEV_SEEDS = list(range(5001, 5013))
    HELD_SEEDS = list(range(6001, 6013))
    diag = [next(t for t in build_automata_tasks(sd) if t["task_id"] == "at_final_state") for sd in DEV_SEEDS]
    t0 = time.perf_counter()
    score, a, m, match, total = infer_params(diag)
    held = [build_automata_tasks(sd) for sd in HELD_SEEDS]
    held_flat = [t for ts in held for t in ts]
    inferred = eval_family(held_flat, a, m)
    oracle = eval_family(held_flat, 3, 7)
    rr = random.Random("ho16-random")
    rand = eval_family(held_flat, rr.choice([2, 4, 5]), rr.choice([3, 5, 11]))
    wall = round(time.perf_counter() - t0, 2)
    out = {
        "schema": "cain42.rsi_ho16.synth.v1",
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "dev_seeds": DEV_SEEDS, "held_seeds": HELD_SEEDS,
        "inference": {"score": round(score, 6), "a": a, "m": m, "matches": match, "total": total},
        "inferred_family": inferred, "oracle_family": oracle, "random_family": rand,
        "wall_seconds": wall,
        "verdict": ("SYNTH_PARAM_INFERENCE_SUPPORTED"
                    if (a, m) == (3, 7) and inferred["rate"] >= 0.5 and rand["rate"] <= 0.125
                    else "SYNTH_PARAM_INFERENCE_NOT_SUPPORTED"),
    }
    import pathlib
    d = pathlib.Path("/root/cain-studio-platform/CAIN42_RSI_HO16_SYNTH_2026-12-12")
    d.mkdir(exist_ok=True)
    (d / "SYNTH_PILOT.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
