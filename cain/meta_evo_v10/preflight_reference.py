"""Clean reference experiment for RSI-PREFLIGHT-1.

This is a deliberately small, self-contained experiment with the bug-prone patterns seen in
recent cycles: a per-task RNG, a belief-state width, divergent-vs-full metric denominators, an
arm dictionary, a hidden-data correctness check, charged operations, seed sets and determinism.

The preflight auditor is tested by mutating this file.  It is not a scientific experiment and
its task results are not evidence; it is the substrate for the mutation benchmark.
"""
from __future__ import annotations

import random

STATUS = "AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"
VARIANT = 0
DEV_SEEDS = (1, 2)
TEST_SEEDS = (101, 102, 103)
BASE_OPS = 10
N_CAND = 3
POLICY = [[0] * 8 for _ in range(5)]

DOMAIN = []
for _n in range(1, 13):
    DOMAIN.append([i + 1 for i in range(_n)])
    DOMAIN.append([-(i + 1) for i in range(_n)])
    DOMAIN.append([1] * _n)
    DOMAIN.append([10] * _n)

FAMILIES = {
    "TAIL": lambda x: len(x) > 8,
    "MAG": lambda x: max((abs(v) for v in x), default=0) > 9,
    "BAND": lambda x: 4 <= len(x) <= 6,
    "HEAD": lambda x: False,
}


def build_task(kind, task_seed):
    rng = random.Random(f"task|{kind}|{task_seed}")
    vis = [[rng.randint(-3, 3) for _ in range(rng.randint(10, 12))] for _ in range(4)]
    pred = FAMILIES[kind]
    if kind == "TAIL":
        hid = [[rng.randint(-3, 3) for _ in range(rng.randint(9, 12))] for _ in range(8)]
    elif kind == "MAG":
        hid = [[rng.choice((-1, 1)) * rng.randint(10, 12)
                for _ in range(rng.randint(1, 12))] for _ in range(8)]
    elif kind == "BAND":
        hid = [[rng.randint(-3, 3) for _ in range(rng.randint(4, 6))] for _ in range(8)]
    else:
        hid = [[rng.randint(-3, 3) for _ in range(rng.randint(10, 12))] for _ in range(8)]

    def fn(x, pred=pred):
        return sum(x) + (1 if pred(x) else 0)

    return {"kind": kind, "task_seed": task_seed, "fn": fn,
            "visible": [(x, fn(x)) for x in vis], "hidden": [(x, fn(x)) for x in hid]}


def evaluate(task, arm, seed):
    ops = BASE_OPS
    labels = 0
    probes = []
    if arm == "EXT1":
        probes = [DOMAIN.index([10] * 12)]
    elif arm == "RANDOM4":
        rng = random.Random(f"ref|{task['task_seed']}")
        picks, seen = [], set()
        while len(picks) < 4:
            j = rng.randrange(len(DOMAIN))
            if j not in seen:
                seen.add(j)
                picks.append(j)
        probes = picks
    detected = False
    for j in probes:
        x = DOMAIN[j]
        y = task["fn"](x)
        ops += 2
        labels += 1
        if sum(x) != y:
            detected = True
            break
    correct = (not detected) and all(sum(x) == y for x, y in task["hidden"])
    return {"detected": detected, "correct": correct, "false_commit": False,
            "labels": labels, "ops": ops, "probes": probes}


def summarise(rows):
    r_div = [r for r in rows if r["kind"] != "HEAD"]
    out = {}
    for arm in ("BASE", "EXT1", "RANDOM4"):
        det_div = sum(1 for r in r_div if r["arms"][arm]["detected"])
        det_all = sum(1 for r in rows if r["arms"][arm]["detected"])
        cor = sum(1 for r in rows if r["arms"][arm]["correct"])
        out[arm] = {
            "detection_divergent": round(det_div / max(len(r_div), 1), 6),
            "detection_all": round(det_all / max(len(rows), 1), 6),
            "correct": cor,
        }
    return out


def self_check():
    n_cand = (len(POLICY[0])).bit_length() - 1
    return {"n_cand": n_cand, "state_table_len": 1 << n_cand, "n_cand_expected": N_CAND,
            "horizon_len": len(POLICY), "base_ops": BASE_OPS}
