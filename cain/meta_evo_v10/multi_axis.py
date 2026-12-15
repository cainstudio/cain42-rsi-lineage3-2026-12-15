"""RSI-AUDIT-3 — multi-axis divergence synthesis: length vs magnitude.

AUDIT-2 constructs a length band from an audit witness. The two-region audit (AUDIT-2-TWO-REGIONS)
shows a magnitude band is a distinct hidden region (`20 <= max|x| <= 38`) that length audits
miss. This module asks whether the witness can be used to *synthesize* the divergent program on
the correct axis, not merely detect/refuse it.

Mechanism:
  1. identify the base `id:sum`;
  2. run an interleaved length/magnitude audit ladder until a probe returns `sum+1`;
  3. **axis diagnosis**: for a length hit L*, the cross-probe `[L*]` (magnitude L*, length 1)
     tests whether the divergence is also magnitude-based; for a magnitude hit V*, the cross-probe
     `[1]*V*` tests length. Both divergent => an out-of-class union: refuse.
  4. binary-search the band boundaries on the diagnosed axis;
  5. commit `sum + 1` on the band.

Controls: `AXIS_ORACLE` (true axis), `LENGTH_ONLY`, `MAG_ONLY`, `REFUSE`, `NORMAL`; families
`LEN`, `MAG`, `UNION` (out-of-class), `COINCIDENT`, `HEAD_ONLY`.
Every probe and program evaluation is charged.
"""
from __future__ import annotations

import random

from . import observability_limit as O

LADDER_L = (8, 16, 24, 32, 48, 64, 80, 96, 112, 128)
LADDER_V = (1, 2, 3, 5, 9, 17, 33, 65, 129)  # declared-domain magnitudes
MAXLEN = 200
MAXV = 4096


def _div(task, x):
    return task["fn"](x) - sum(x) == 1


def audit(task):
    """Interleaved length/magnitude ladder. Returns (axis, witness, probes)."""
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


def infer(task, axis, witness):
    if axis == "len":
        a, b, n = _search(task, 1, witness, lambda L: _div(task, [1] * L), MAXLEN)
        prog = lambda x, _a=a, _b=b: sum(x) + (1 if _a <= len(x) <= _b else 0)
    else:
        a, b, n = _search(task, 1, witness, lambda V: _div(task, [V]), MAXV)
        prog = (lambda x, _a=a, _b=b:
                sum(x) + (1 if _a <= max((abs(v) for v in x), default=0) <= _b else 0))
    return a, b, n, prog


def _correct(task, fn):
    return all(fn(x) == y for x, y in task["hidden"])


def evaluate(task, arm="MULTI", true_axis=None):
    base = O.identify(task)
    if not base["identified"]:
        return _res(False, False, 0, base["labels"], base["ops"], "base_failed")
    if arm == "NORMAL":
        fn = lambda x: sum(x)
        ok = _correct(task, fn)
        return _res(True, ok, 0, base["labels"], base["ops"], "commit_base", fn)
    axis, witness, na = audit(task)
    ops = base["ops"] + 2 * na
    labels = base["labels"] + na
    if axis is None:
        fn = lambda x: sum(x)
        ok = _correct(task, fn)
        return _res(True, ok, na, labels, ops, "no_witness", fn)
    if arm == "REFUSE":
        return _res(False, False, na, labels, ops, "refuse")

    # axis diagnosis: probe the other axis at the corresponding value
    if arm == "AXIS_ORACLE":
        chosen = true_axis
        diag = 0
    elif arm == "LENGTH_ONLY":
        chosen, diag = "len", 0
    elif arm == "MAG_ONLY":
        chosen, diag = "mag", 0
    else:  # MULTI
        if axis == "len":
            cross = [witness]
            other_hit = _div(task, cross)
        else:
            cross = [1] * witness
            other_hit = _div(task, cross)
        diag = 1
        ops += 2
        labels += 1
        if other_hit:
            return _res(False, False, na + diag, labels, ops, "axis_ambiguous")
        chosen = axis
    if chosen is None:
        return _res(False, False, na + diag, labels, ops, "no_axis")
    a, b, n, fn = infer(task, chosen, witness)
    ops += 2 * n
    labels += n
    ok = _correct(task, fn)
    return _res(True, ok, na + diag + n, labels, ops, "commit_inferred", fn, chosen, a, b)


def _res(identified, correct, probes, labels, ops, status, fn=None, axis=None, a=None, b=None):
    return {"identified": bool(identified), "correct": bool(correct),
            "false_commit": bool(identified and not correct),
            "abstained": bool(not identified), "axis": axis, "lo": a, "hi": b,
            "probes": probes, "labels": labels, "ops": ops, "status": status}


# --- task families ---------------------------------------------------------------

def len_band(a, b):
    return O.Family(f"BAND_LEN_{a}_{b}", "band", lambda x, a=a, b=b: a <= len(x) <= b,
                    lambda rng, a=a, b=b: [[rng.randint(-3, 3) for _ in range(rng.randint(a, b))]
                                           for _ in range(12)], oracle_probe=[1] * a)


def mag_band(a, b):
    return O.Family(f"BAND_MAG_{a}_{b}", "mag",
                    lambda x, a=a, b=b: a <= max((abs(v) for v in x), default=0) <= b,
                    lambda rng, a=a, b=b: [
                        [rng.choice((-1, 1)) * rng.randint(a, b)
                         for _ in range(rng.randint(1, 16))] for _ in range(12)],
                    oracle_probe=[a])


def union_band(a, b):
    return O.Family(f"UNION_LEN_MAG_{a}_{b}", "union",
                    lambda x, a=a, b=b: (a <= len(x) <= b) or
                    (a <= max((abs(v) for v in x), default=0) <= b),
                    lambda rng, a=a, b=b: [
                        ([rng.randint(-3, 3) for _ in range(rng.randint(a, b))]
                         if rng.random() < 0.5 else
                         [rng.choice((-1, 1)) * rng.randint(a, b)
                          for _ in range(rng.randint(1, 16))]) for _ in range(12)],
                    oracle_probe=[1] * a)


def head_only():
    return next(f for f in O.families() if f.name == "HEAD_ONLY")


def coincident():
    return next(f for f in O.families() if f.name == "COINCIDENT")
