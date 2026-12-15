"""Nonlinear transition family for RSI-HO-16d.

s <- (a*s^2 + b*x + c) mod m.  Used to test nonlinear parameter recovery and
whether the diagnostic underdetermines the parameters (ambiguity).
"""
from __future__ import annotations

import random

from cain.ksr81r import domains as D


def nstates(xs, a, b, c, m):
    s, out = 0, []
    for x in xs:
        s = (a * s * s + b * x + c) % m
        out.append(s)
    return out


def _final(xs, p):
    return nstates(xs, *p)[-1]


def _sum(xs, p):
    return sum(nstates(xs, *p))


def _distinct(xs, p):
    return len(set(nstates(xs, *p)))


def _transitions(xs, p):
    st = nstates(xs, *p)
    return sum(1 for i in range(1, len(st)) if st[i] != st[i - 1])


def _even(xs, p):
    return sum(1 for s in nstates(xs, *p) if s % 2 == 0)


TASKS = [
    {"id": "nl_final", "fn": _final},
    {"id": "nl_sum", "fn": _sum},
    {"id": "nl_distinct", "fn": _distinct},
    {"id": "nl_transitions", "fn": _transitions},
    {"id": "nl_even", "fn": _even},
]


def build_nl_tasks(seed: int, p) -> list[dict]:
    tasks = []
    for sp in TASKS:
        r_tr = random.Random(f"nl|tr|{sp['id']}|{seed}")
        r_va = random.Random(f"nl|va|{sp['id']}|{seed}")
        r_te = random.Random(f"nl|te|{sp['id']}|{seed}")
        tr_in = [D.gen_input("sequential", r_tr, "train") for _ in range(6)]
        va_in = [D.gen_input("sequential", r_va, "val") for _ in range(5)]
        te_in = [D.gen_input("sequential", r_te, "test") for _ in range(6)]
        adv_in = D.gen_adversarial_inputs("sequential")
        fn = lambda inp, sp=sp: sp["fn"](inp[0], p)
        tasks.append({
            "task_id": sp["id"], "domain": "sequential", "tier": 3, "out_type": "int",
            "train": [(x, fn(x)) for x in tr_in],
            "val": [(x, fn(x)) for x in va_in],
            "adv": [(x, fn(x)) for x in adv_in],
            "test": [(x, fn(x)) for x in te_in],
        })
    return tasks
