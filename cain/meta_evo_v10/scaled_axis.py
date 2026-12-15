"""RSI-AUDIT-4 — witness-scaled magnitude search: the search range is a cost driver.

AUDIT-3 measured magnitude band synthesis at 32–35 labels vs length at 19–25. The boundary
search used a fixed upper bound `MAXV = 4096` regardless of the witness. This module tests the
causal claim that the *declared search range*, not the axis diagnosis, drives that cost:
after a magnitude witness `V*`, search `[1, 2·V*+2]` instead of `[1, 4096]`.

Arms: `FIXED` (4096), `SCALED` (2·V*+2), `ORACLE` (true band), `REFUSE`, `NORMAL`.
Families: magnitude bands 20–38, 60–72, 200–260 (all intersect the declared magnitude lattice at
33, 65, 257), plus length 20–38 as a no-regression control, COINCIDENT and HEAD_ONLY.

Every probe is charged. The length search is unchanged at MAXLEN=200 in both arms.
"""
from __future__ import annotations

import random

from . import observability_limit as O

LADDER_L = (8, 16, 24, 32, 48, 64, 80, 96, 112, 128)
LADDER_V = (1, 2, 3, 5, 9, 17, 33, 65, 129, 257, 513)
MAXLEN = 200
FIXED_MAXV = 4096


def _div(task, x):
    return task["fn"](x) - sum(x) == 1


def audit(task):
    n = 0
    for i in range(max(len(LADDER_L), len(LADDER_V))):
        if i < len(LADDER_L):
            L = LADDER_L[i]
            n += 1
            if _div(task, [1] * L):
                return "len", L, n
        if i < len(LADDER_V):
            V = LADDER_V[i]
            n += 1
            if _div(task, [V]):
                return "mag", V, n
    return None, None, n


def _search(task, lo, hi, member, maxv):
    n = 0
    a_lo, a_hi = lo, hi
    while a_lo < a_hi:
        mid = (a_lo + a_hi) // 2
        n += 1
        if member(mid):
            a_hi = mid
        else:
            a_lo = mid + 1
    a = a_lo
    b_lo, b_hi = hi, maxv
    while b_lo < b_hi:
        mid = (b_lo + b_hi + 1) // 2
        n += 1
        if member(mid):
            b_lo = mid
        else:
            b_hi = mid - 1
    return a, b_lo, n


def infer(task, axis, witness, maxv):
    if axis == "len":
        a, b, n = _search(task, 1, witness, lambda L: _div(task, [1] * L), MAXLEN)
        return a, b, n, (lambda x, _a=a, _b=b: sum(x) + (1 if _a <= len(x) <= _b else 0))
    a, b, n = _search(task, 1, witness, lambda V: _div(task, [V]), maxv)
    return a, b, n, (lambda x, _a=a, _b=b:
                     sum(x) + (1 if _a <= max((abs(v) for v in x), default=0) <= _b else 0))


def _correct(task, fn):
    return all(fn(x) == y for x, y in task["hidden"])


def evaluate(task, arm="SCALED", truth=None):
    """truth = (axis, a, b) for ORACLE; otherwise inferred."""
    base = O.identify(task)
    if not base["identified"]:
        return _res(False, False, 0, base["labels"], "base_failed", base_ops=base["ops"])
    if arm == "NORMAL":
        ok = _correct(task, lambda x: sum(x))
        return _res(True, ok, 0, base["labels"], "commit_base", base_ops=base["ops"])
    if arm == "ORACLE":
        axis, a, b = truth
        if axis == "len":
            fn = lambda x, _a=a, _b=b: sum(x) + (1 if _a <= len(x) <= _b else 0)
        else:
            fn = (lambda x, _a=a, _b=b:
                  sum(x) + (1 if _a <= max((abs(v) for v in x), default=0) <= _b else 0))
        ok = _correct(task, fn)
        return _res(True, ok, 0, base["labels"], "commit_oracle", axis, a, b, base_ops=base["ops"])
    axis, w, na = audit(task)
    labels = base["labels"] + na
    if axis is None:
        ok = _correct(task, lambda x: sum(x))
        return _res(True, ok, na, labels, "no_witness", base_ops=base["ops"])
    if arm == "REFUSE":
        return _res(False, False, na, labels, "refuse", base_ops=base["ops"])
    # cross-probe axis diagnosis (same as AUDIT-3)
    cross = [w] if axis == "len" else [1] * w
    if _div(task, cross):
        return _res(False, False, na + 1, labels + 1, "axis_ambiguous", base_ops=base["ops"])
    if arm == "FIXED" or axis == "len":
        maxv = FIXED_MAXV
    else:
        maxv = min(FIXED_MAXV, 2 * w + 2)
    a, b, n, fn = infer(task, axis, w, maxv)
    ok = _correct(task, fn)
    return _res(True, ok, na + 1 + n, labels + 1 + n, "commit_inferred", axis, a, b, base_ops=base["ops"])


def _res(identified, correct, probes, labels, status, axis=None, a=None, b=None,
         base_ops=0):
    return {"identified": bool(identified), "correct": bool(correct),
            "false_commit": bool(identified and not correct),
            "abstained": bool(not identified), "axis": axis, "lo": a, "hi": b,
            "probes": probes, "labels": labels, "ops": base_ops + 2 * probes,
            "status": status}
