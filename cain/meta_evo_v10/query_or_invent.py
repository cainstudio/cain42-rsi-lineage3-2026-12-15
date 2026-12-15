"""RSI-DECIDE-1 — query or invent?  A meta-decision over evidence gathering vs hypothesis revision.

ABSTAIN-1 and QUERY-1/2 gave the stack two ways to deal with an unresolved task: collect a
designed observation (query), or decline (abstain). PRIM-1/2/OOS-1 gave it a third: extend the
hypothesis space (invent). No study has asked the *meta-question*: which of these should be
done, and when?

This module tests three policies on three task types:

  AMBIGUOUS_IN_BASE   the true program is in the base space but the visible data underdetermine
                      it  ->  a designed query resolves it
  IDENTIFIED_IN_BASE  the visible data already identify it  ->  querying is unnecessary
  OUT_OF_BASE         no base program is consistent with the visible data  ->  only extending
                      the space can solve it

Policies (all share the same elimination query mechanism; they differ only in *when* to extend):
  QUERY_ONLY     never extend; if the base space is empty, fail
  INVENT_ALWAYS  start from base + invention bank (never diagnose)
  DIAGNOSE       extend only when the base space is empty

The interesting prediction is not just that DIAGNOSE is cheaper: unconditional invention
enlarges the version space on in-distribution tasks, where a consistent invention candidate can
be behaviourally different on hidden data. Invention is only free if you know you need it.
"""
from __future__ import annotations

import itertools
import random

RED = {"sum": lambda v: sum(v), "max": lambda v: max(v) if v else 0,
       "last": lambda v: v[-1] if v else 0,
       "abs_max": lambda v: max((abs(z) for z in v), default=0)}
BASE_TS, BASE_KS = (8, 10, 12), (2, -2)


def identity(red):
    return lambda x, _r=RED[red]: _r(list(x))


def len_scale(T, k, red):
    def f(x, _T=T, _k=k, _r=RED[red]):
        return _r(list(x)) if len(x) < _T else _r([_k * v for v in x])
    return f


def parity(m):
    return lambda x, _m=m: sum(x) % _m


def first(x):
    return x[0] if x else 0


def thresh_count(c):
    return lambda x, _c=c: sum(1 for v in x if v > _c)


BASE = [(f"id:{r}", identity(r)) for r in RED] + \
       [(f"ls:{T}:{k}:{r}", len_scale(T, k, r)) for T, k, r in itertools.product(BASE_TS, BASE_KS, RED)]
INV = [(f"parity:{m}", parity(m)) for m in (2, 3)] + [("first", first)] + \
      [(f"thresh:{c}", thresh_count(c)) for c in (-3, 0, 3)]


def safe(fn, x):
    try:
        return fn(list(x))
    except Exception:
        return None


def gen(rng, n, lo, hi):
    return [[rng.randint(-9, 9) for _ in range(rng.randint(lo, hi))] for _ in range(n)]


def build_task(kind, seed):
    rng = random.Random(f"decide1|{kind}|{seed}")
    if kind == "MASQUERADE":
        # true primitive is outside the base space, but the visible examples are degenerate
        # ([a,-a] pairs with |a|<=3) so a base program (sum) fits them exactly.
        fn = thresh_count(3)
        name = "thresh:3"
        vis = [[v, -v] for v in (rng.randint(1, 3) for _ in range(8))]
        hid = gen(rng, 12, 1, 14)
        pool = []
        for _ in range(20):
            L = rng.randint(1, 8)
            if rng.random() < 0.5:
                pool.append([rng.randint(-3, 3) for _ in range(L)])
            else:
                pool.append([rng.randint(-9, 9) for _ in range(L)])
        check = [[rng.randint(-9, 9) for _ in range(rng.randint(1, 8))] for _ in range(20)]
        return {"kind": kind, "name": name, "T": None, "fn": fn,
                "visible": [(x, fn(x)) for x in vis], "hidden": [(x, fn(x)) for x in hid],
                "pool": pool, "check": check}
    if kind == "OUT_OF_BASE":
        name, fn = INV[rng.randrange(len(INV))]
        T = None
        vis = gen(rng, 8, 2, 14)
        hid = gen(rng, 12, 1, 14)
        pool_lengths = list(range(1, 18))
    else:
        red = ("sum", "max", "last", "abs_max")[rng.randrange(4)]
        T = (10, 12)[rng.randrange(2)]
        k = (2, -2)[rng.randrange(2)]
        name = f"ls:{T}:{k}:{red}"
        fn = len_scale(T, k, red)
        if kind == "AMBIGUOUS_IN_BASE":
            vis = gen(rng, 8, 2, max(2, T - 2))
        else:
            vis = gen(rng, 4, 2, max(2, T - 2)) + gen(rng, 4, T, T + 5)
        hid = gen(rng, 12, T, T + 6)
        pool_lengths = list(range(1, 2 * T + 7))
    pool = [[rng.randint(-9, 9) for _ in range(L)] for L in pool_lengths for _ in range(5)]
    check = [[rng.randint(-9, 9) for _ in range(L)] for L in pool_lengths for _ in range(5)]
    return {"kind": kind, "name": name, "T": T, "fn": fn,
            "visible": [(x, fn(x)) for x in vis], "hidden": [(x, fn(x)) for x in hid],
            "pool": pool, "check": check}


def fit(space, data):
    return [i for i, (_n, f) in enumerate(space) if all(safe(f, x) == y for x, y in data)]


def n_classes(space, members, check):
    return len({tuple(str(safe(space[m][1], x)) for x in check) for m in members})


def elim_choose(space, members, check, pool, rng):
    sig = {m: tuple(str(safe(space[m][1], x)) for x in check) for m in members}
    bi, bk = 0, None
    for j in range(len(pool)):
        groups = {}
        for m in members:
            groups.setdefault(str(safe(space[m][1], pool[j])), []).append(m)
        parts = list(groups.values())
        key = (sum((len(p) / len(members)) * (1.0 if len({sig[m] for m in p}) == 1 else 0.0)
                   for p in parts), -len(parts))
        if bk is None or key > bk:
            bi, bk = j, key
    return bi


def evaluate(task, policy, budget=4, seed=0):
    rng = random.Random(f"decide1run|{policy}|{seed}|{task['kind']}|{task['name']}")
    space = list(BASE + INV) if policy == "INVENT_ALWAYS" else list(BASE)
    ops = 0
    expanded = False

    def charge_fit(sp):
        nonlocal ops
        members = fit(sp, task["visible"])
        ops += len(sp) * len(task["visible"])
        return members

    members = charge_fit(space)
    if not members and policy == "DIAGNOSE":
        space = list(BASE + INV)
        expanded = True
        members = charge_fit(space)
    labels = 0
    hist = []
    while labels < budget and n_classes(space, members, task["check"]) != 1:
        if not members:
            if policy == "DIAGNOSE" and not expanded:
                space = list(BASE + INV)
                expanded = True
                members = charge_fit(space)
                continue
            break
        j = elim_choose(space, members, task["check"], task["pool"], rng)
        tries = 0
        while str(j) in hist and tries < len(task["pool"]):
            j = (j + 1) % len(task["pool"]); tries += 1
        hist.append(str(j))
        y = task["fn"](task["pool"][j])
        ops += len(members) + 1
        members = [m for m in members if safe(space[m][1], task["pool"][j]) == y]
        labels += 1
    identified = bool(members) and n_classes(space, members, task["check"]) == 1
    correct = bool(identified and all(safe(space[members[0]][1], x) == y for x, y in task["hidden"]))
    return {"identified": identified, "correct": correct, "labels": labels, "ops": ops,
            "expanded": expanded, "remaining": len(members),
            "n_classes": n_classes(space, members, task["check"]) if members else 0}
