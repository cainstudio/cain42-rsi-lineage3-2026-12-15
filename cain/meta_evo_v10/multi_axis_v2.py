"""RSI-BOUND-6 — parameterized multi-axis synthesis with a witness bracket.

The BOUND-5/AUDIT-3 magnitude ladder stops at 129 while the declared domain reaches 2049, so
TAIL_MAG_513 and TAIL_MAG_1025 never produce a witness.  This module adds:

  * a full ladder to 2049 and a cheaper scaled ladder;
  * a witness bracket: the lower-bound binary search starts at the previous same-axis ladder
    point, not at 1, so the search does not pay log2(previous point) labels.

The rest of the mechanism (interleaved axis audit, cross-probe diagnosis, band commit) is the
frozen AUDIT-3 logic, re-parameterized.
"""
from __future__ import annotations

from . import multi_axis as M
from . import observability_limit as O

LADDER_L = M.LADDER_L
LADDER_FULL = (1, 2, 3, 5, 9, 17, 33, 65, 129, 257, 513, 1025, 2049)
LADDER_SCALED = (1, 3, 9, 27, 81, 243, 729, 2187)


def audit(task, ladder_v):
    n = 0
    prev = {"len": 1, "mag": 1}
    for i in range(max(len(LADDER_L), len(ladder_v))):
        if i < len(LADDER_L):
            L = LADDER_L[i]
            n += 1
            if M._div(task, [1] * L):
                return "len", L, prev["len"], n
            prev["len"] = L
        if i < len(ladder_v):
            V = ladder_v[i]
            n += 1
            if M._div(task, [V]):
                return "mag", V, prev["mag"], n
            prev["mag"] = V
    return None, None, None, n


def _lower(task, lo, hi, member):
    n = 0
    while lo < hi:
        mid = (lo + hi) // 2
        n += 1
        if member(mid):
            hi = mid
        else:
            lo = mid + 1
    return lo, n


def infer(task, axis, witness, prev, bracket=True, edge_test=True):
    lo = prev if bracket else 1
    if axis == "len":
        member = lambda L: M._div(task, [1] * L)
        maxv, edge = M.MAXLEN, [1] * M.MAXLEN

        def make(a, b):
            return lambda x, _a=a, _b=b: sum(x) + (1 if _a <= len(x) <= _b else 0)
    else:
        member = lambda V: M._div(task, [V])
        maxv, edge = M.MAXV, [M.MAXV]

        def make(a, b):
            return (lambda x, _a=a, _b=b:
                    sum(x) + (1 if _a <= max((abs(v) for v in x), default=0) <= _b else 0))
    n_edge = 0
    if edge_test:
        n_edge = 1
        if M._div(task, edge):
            a, n_low = _lower(task, lo, witness, member)
            return a, maxv, n_low + n_edge, make(a, maxv)
    a, b, n = M._search(task, lo, witness, member, maxv)
    return a, b, n + n_edge, make(a, b)


def evaluate(task, arm="MULTI", true_axis=None, ladder_v=LADDER_FULL, bracket=True,
             edge_test=True):
    base = O.identify(task)
    if not base["identified"]:
        return M._res(False, False, 0, base["labels"], base["ops"], "base_failed")
    if arm == "NORMAL":
        fn = lambda x: sum(x)
        ok = M._correct(task, fn)
        return M._res(True, ok, 0, base["labels"], base["ops"], "commit_base", fn)
    axis, witness, prev, na = audit(task, ladder_v)
    ops = base["ops"] + 2 * na
    labels = base["labels"] + na
    if axis is None:
        fn = lambda x: sum(x)
        ok = M._correct(task, fn)
        return M._res(True, ok, na, labels, ops, "no_witness", fn)
    if arm == "REFUSE":
        return M._res(False, False, na, labels, ops, "refuse")
    if axis == "len":
        other_hit = M._div(task, [witness])
    else:
        other_hit = M._div(task, [1] * witness)
    ops += 2
    labels += 1
    if other_hit:
        return M._res(False, False, na + 1, labels, ops, "axis_ambiguous")
    a, b, n, fn = infer(task, axis, witness, prev, bracket, edge_test)
    ops += 2 * n
    labels += n
    ok = M._correct(task, fn)
    return M._res(True, ok, na + 1 + n, labels, ops, "commit_inferred", fn, axis, a, b)
