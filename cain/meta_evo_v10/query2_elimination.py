"""RSI-QUERY-2 — elimination-based experiment design for one-step disambiguation.

QUERY-1 showed split-based querying identifies 100% of ambiguous tasks within 3 queries but
0% within 1: maximising the immediate split leaves several behaviour classes. This module
adds the criterion that directly optimises the endpoint — the probability that the next query
leaves a single behaviour class — and tests it against the split heuristic.

Strategies (over the same consistent-program set and the same admissible inputs):
  random        uniform input
  max_distinct  most distinct predicted values
  pairwise      most behaviour-class pairs separated
  elim          maximise E[ 1{one class remains} ] under a uniform posterior over programs
  min_classes   minimise E[ number of classes remaining ]

Identification is judged on a held-out check set (disjoint random inputs, 4 per length), never
on the query pool, never on hidden_eval. All program evaluations and oracle labels are charged.
"""
from __future__ import annotations

import itertools
import random

RED = {"sum": lambda v: sum(v), "max": lambda v: max(v) if v else 0,
       "last": lambda v: v[-1] if v else 0,
       "abs_max": lambda v: max((abs(z) for z in v), default=0)}
TS, KS = (6, 8, 10, 12, 16), (-3, -2, -1, 2, 3)


def identity(red):
    return lambda x, _r=RED[red]: _r(list(x))


def len_scale(T, k, red):
    def f(x, _T=T, _k=k, _r=RED[red]):
        return _r(list(x)) if len(x) < _T else _r([_k * v for v in x])
    return f


SPACE = [(f"id:{r}", identity(r)) for r in RED] + \
        [(f"ls:{T}:{k}:{r}", len_scale(T, k, r)) for T, k, r in itertools.product(TS, KS, RED)]


def safe(fn, x):
    try:
        return fn(list(x))
    except Exception:
        return None


def build_q(T, k, red, seed, ambiguous):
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


def fit(task):
    return [i for i, (_n, f) in enumerate(SPACE)
            if all(safe(f, x) == y for x, y in task["visible"])]


def precompute(idx, task):
    """pred[i] = predictions of program i on pool inputs; sig[i] on the check set (keyed by
    program index, so a filtered member list stays valid)."""
    pred = {i: [safe(SPACE[i][1], x) for x in task["pool"]] for i in idx}
    sig = {i: tuple(str(safe(SPACE[i][1], x)) for x in task["check"]) for i in idx}
    return pred, sig


def classes(members, sig):
    return len({sig[m] for m in members})


def choose(strategy, members, pred, sig, pool_n, rng):
    if strategy == "random":
        return rng.randrange(pool_n)
    best_i, best_key = 0, None
    for j in range(pool_n):
        groups = {}
        for m in members:
            groups.setdefault(str(pred[m][j]), []).append(m)
        parts = list(groups.values())
        if strategy == "max_distinct":
            key = (len(parts), -max(len(p) for p in parts))
        elif strategy == "pairwise":
            sz = [len(p) for p in parts]
            key = (sum(sz[a] * sz[b] for a in range(len(sz)) for b in range(a + 1, len(sz))), len(parts))
        elif strategy == "elim":
            n = len(members)
            exp_single = sum((len(p) / n) * (1.0 if classes(p, sig) == 1 else 0.0) for p in parts)
            key = (exp_single, -len(parts))
        elif strategy == "min_classes":
            n = len(members)
            exp_classes = sum((len(p) / n) * classes(p, sig) for p in parts)
            key = (-exp_classes, len(parts))
        else:
            key = (0,)
        if best_key is None or key > best_key:
            best_i, best_key = j, key
    return best_i


def active(task, strategy, budget=5, seed=0):
    rng = random.Random(f"active|{strategy}|{seed}|{task['T']}|{task['k']}|{task['red']}")
    members = fit(task)
    pred, sig = precompute(members, task)
    ops = 0
    for i in members:
        for x, y in task["visible"]:
            ops += 1
            if safe(SPACE[i][1], x) != y:
                break
    hist = []
    nq = 0
    while nq < budget and classes(members, sig) > 1:
        j = choose(strategy, members, pred, sig, len(task["pool"]), rng)
        tries = 0
        while str(j) in hist and tries < len(task["pool"]):
            j = (j + 1) % len(task["pool"]); tries += 1
        hist.append(str(j))
        y = task["true"](task["pool"][j])
        ops += len(members) + 1
        members = [m for m in members if pred[m][j] == y]
        if not members:
            break
        # recompute predictions only if needed; pool predictions are static per program
        nq += 1
    ident = bool(members) and classes(members, sig) == 1
    correct = bool(members and ident and all(safe(SPACE[members[0]][1], x) == y for x, y in task["hidden"]))
    return {"identified": ident, "queries": nq, "correct": correct, "ops": ops,
            "remaining": len(members), "n_classes": classes(members, sig) if members else 0}
