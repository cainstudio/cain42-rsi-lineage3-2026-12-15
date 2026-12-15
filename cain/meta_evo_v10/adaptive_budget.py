"""RSI-BUDGET-1 — an adaptive query budget derived from version-space complexity.

QUERY-3 showed that the number of designed queries needed to identify an underdetermined
program grows with the hypothesis space, so a fixed budget is wrong. This module tests a
preregistered rule:

    B(C) = ceil(log2 C) + c          (C = number of behaviour classes before any query, c = 1)

against fixed budgets on three nested spaces. C is observable from the consistent-program set
and the unlabelled check set; no hidden label is used.

Spaces (all share the four reducers):
  S1   4 + 3*2*4   =  28 programs   (T in {8,10,12}, k in {2,-2})
  S2   4 + 11*10*4 = 444 programs   (T in {6..16}, k in {-5..-1,1..5})
  S3   4 + 22*16*4 = 1412 programs  (T in {4..25}, k in {-8..-1,1..8})
"""
from __future__ import annotations

import itertools
import math
import random

RED = {"sum": lambda v: sum(v), "max": lambda v: max(v) if v else 0,
       "last": lambda v: v[-1] if v else 0,
       "abs_max": lambda v: max((abs(z) for z in v), default=0)}
SPACE_DEFS = {
    "S1": (tuple(range(8, 13, 2)), (2, -2)),
    "S2": (tuple(range(6, 17)), tuple(k for k in range(-5, 6) if k)),
    "S3": (tuple(range(4, 26)), tuple(k for k in range(-8, 9) if k)),
}


def identity(red):
    return lambda x, _r=RED[red]: _r(list(x))


def len_scale(T, k, red):
    def f(x, _T=T, _k=k, _r=RED[red]):
        return _r(list(x)) if len(x) < _T else _r([_k * v for v in x])
    return f


def space(ts, ks):
    return [(f"id:{r}", identity(r)) for r in RED] + \
           [(f"ls:{T}:{k}:{r}", len_scale(T, k, r)) for T, k, r in itertools.product(ts, ks, RED)]


SPACES = {name: space(ts, ks) for name, (ts, ks) in SPACE_DEFS.items()}


def safe(fn, x):
    try:
        return fn(list(x))
    except Exception:
        return None


def build_q(T, k, red, seed, ambiguous=True):
    rng = random.Random(f"abstainq|{T}|{k}|{red}|{seed}|{int(ambiguous)}")
    fn = len_scale(T, k, red)

    def gen(n, lo, hi):
        return [[rng.randint(-9, 9) for _ in range(rng.randint(lo, hi))] for _ in range(n)]

    if ambiguous:
        vis = gen(9, 2, max(2, T - 2)); adv = gen(3, 2, max(2, T - 2))
    else:
        vis = gen(5, 2, max(2, T - 2)) + gen(4, T, T + 5); adv = gen(3, T - 1, T + 3)
    val = gen(3, 2, max(2, T - 2)); hid = gen(8, T, T + 6)
    lengths = list(range(1, 2 * T + 7))
    pool = [[rng.randint(-9, 9) for _ in range(L)] for L in lengths for _ in range(3)]
    check = [[rng.randint(-9, 9) for _ in range(L)] for L in lengths for _ in range(4)]
    return {"T": T, "k": k, "red": red, "ambiguous": bool(ambiguous), "true": fn,
            "visible": [(x, fn(x)) for x in vis] + [(x, fn(x)) for x in adv],
            "val": [(x, fn(x)) for x in val], "hidden": [(x, fn(x)) for x in hid],
            "pool": pool, "check": check}


def fit(sp, task):
    return [i for i, (_n, f) in enumerate(sp)
            if all(safe(f, x) == y for x, y in task["visible"])]


def n_classes(sig, members):
    return len({sig[m] for m in members})


def choose_elim(sig, members, pred, pool_n):
    best_i, best_key = 0, None
    n = len(members)
    for j in range(pool_n):
        groups = {}
        for m in members:
            groups.setdefault(str(pred[m][j]), []).append(m)
        parts = list(groups.values())
        key = (sum((len(p) / n) * (1.0 if len({sig[m] for m in p}) == 1 else 0.0) for p in parts),
               -len(parts))
        if best_key is None or key > best_key:
            best_i, best_key = j, key
    return best_i


def active(sp, task, budget, seed=0, adaptive_c=None):
    """Run elim. If adaptive_c is not None, stop at B=ceil(log2 C0)+adaptive_c."""
    rng = random.Random(f"active|{seed}|{task['T']}|{task['k']}|{task['red']}")
    members = fit(sp, task)
    pred = {i: [safe(sp[i][1], x) for x in task["pool"]] for i in members}
    sig = {i: tuple(str(safe(sp[i][1], x)) for x in task["check"]) for i in members}
    ops = 0
    for i in members:
        for x, y in task["visible"]:
            ops += 1
            if safe(sp[i][1], x) != y:
                break
    c0 = n_classes(sig, members)
    planned = min(budget, math.ceil(math.log2(c0)) + adaptive_c) if adaptive_c is not None and c0 > 1 else budget
    hist, nq = [], 0
    while nq < planned and members and n_classes(sig, members) > 1:
        j = choose_elim(sig, members, pred, len(task["pool"]))
        t = 0
        while str(j) in hist and t < len(task["pool"]):
            j = (j + 1) % len(task["pool"]); t += 1
        hist.append(str(j))
        y = task["true"](task["pool"][j])
        ops += len(members) + 1
        members = [m for m in members if pred[m][j] == y]
        nq += 1
    ident = bool(members) and n_classes(sig, members) == 1
    correct = bool(ident and all(safe(sp[members[0]][1], x) == y for x, y in task["hidden"]))
    return {"identified": ident, "correct": correct, "queries": nq, "c0": c0,
            "planned": planned, "ops": ops, "n_consistent": len(members)}
