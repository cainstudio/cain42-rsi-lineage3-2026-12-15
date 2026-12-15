"""RSI-QUERY-3 — does elimination-designed experiment selection survive a larger hypothesis space?

QUERY-2 identified 61.5% of ambiguous tasks with ONE elimination-designed query in a
104-program space. This module asks whether that is a property of the criterion or of the
small space. The same tasks are solved against two nested spaces:

  SMALL  104 programs: IDENTITY(red) + LEN_SCALE(T,k,red), T in {8,10,12}, k in {2,-2}
  LARGE  400 programs: the same plus T in {6,7,9,11,13,14,15,16}, k in {-5,-4,-3,-1,3,4,5}

The LARGE space contains every SMALL program, so any difference is due to the added
candidates, not to a different task distribution. Identification is judged on a held-out
check set; hidden_eval is never read.
"""
from __future__ import annotations

import itertools
import random

RED = {"sum": lambda v: sum(v), "max": lambda v: max(v) if v else 0,
       "last": lambda v: v[-1] if v else 0,
       "abs_max": lambda v: max((abs(z) for z in v), default=0)}
SMALL_TS, SMALL_KS = (8, 10, 12), (2, -2)
LARGE_TS = tuple(range(6, 17))
LARGE_KS = (-5, -4, -3, -2, -1, 2, 3, 4, 5)


def identity(red):
    return lambda x, _r=RED[red]: _r(list(x))


def len_scale(T, k, red):
    def f(x, _T=T, _k=k, _r=RED[red]):
        return _r(list(x)) if len(x) < _T else _r([_k * v for v in x])
    return f


def space(ts, ks):
    return [(f"id:{r}", identity(r)) for r in RED] + \
           [(f"ls:{T}:{k}:{r}", len_scale(T, k, r)) for T, k, r in itertools.product(ts, ks, RED)]


SMALL = space(SMALL_TS, SMALL_KS)
LARGE = space(LARGE_TS, LARGE_KS)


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


def n_classes(sp, members, check):
    return len({tuple(str(safe(sp[m][1], x)) for x in check) for m in members})


def choose(strategy, sp, members, pred, sig, pool_n, rng):
    if strategy == "random":
        return rng.randrange(pool_n)
    bi, bk = 0, None
    for j in range(pool_n):
        groups = {}
        for m in members:
            groups.setdefault(str(pred[m][j]), []).append(m)
        parts = list(groups.values())
        if strategy == "pairwise":
            sz = [len(p) for p in parts]
            key = (sum(sz[a] * sz[b] for a in range(len(sz)) for b in range(a + 1, len(sz))), len(parts))
        elif strategy == "elim":
            key = (sum((len(p) / len(members)) * (1.0 if len({sig[m] for m in p}) == 1 else 0.0)
                       for p in parts), -len(parts))
        else:
            key = (0,)
        if bk is None or key > bk:
            bi, bk = j, key
    return bi


def active(sp, task, strategy, budget=3, seed=0):
    rng = random.Random(f"active|{strategy}|{seed}|{task['T']}|{task['k']}|{task['red']}")
    members = fit(sp, task)
    pred = {i: [safe(sp[i][1], x) for x in task["pool"]] for i in members}
    sig = {i: tuple(str(safe(sp[i][1], x)) for x in task["check"]) for i in members}
    ops = 0
    for i in members:
        for x, y in task["visible"]:
            ops += 1
            if safe(sp[i][1], x) != y:
                break
    hist, nq = [], 0
    while nq < budget and members and n_classes(sp, members, task["check"]) > 1:
        j = choose(strategy, sp, members, pred, sig, len(task["pool"]), rng)
        tries = 0
        while str(j) in hist and tries < len(task["pool"]):
            j = (j + 1) % len(task["pool"]); tries += 1
        hist.append(str(j))
        y = task["true"](task["pool"][j])
        ops += len(members) + 1
        members = [m for m in members if pred[m][j] == y]
        nq += 1
    ident = bool(members) and n_classes(sp, members, task["check"]) == 1
    correct = bool(ident and all(safe(sp[members[0]][1], x) == y for x, y in task["hidden"]))
    return {"identified": ident, "correct": correct, "queries": nq, "ops": ops,
            "n_consistent": len(members)}
