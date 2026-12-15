"""RSI-AUDIT-2 — witness-driven band synthesis: turning safe refusal into a solve.

AUDIT-1 detects an undeclared divergence with blind-spot probes and then abstains. The truth in
the OBS/BOUND framework is `sum(x) + 1` on a divergence set S (a tail or an interior band). This
module asks whether the audit witness can be used to *construct* the divergent program, not
merely refuse.

Mechanism:
  1. identify the base program (`id:sum`) from the visible data;
  2. run a declared length-ladder audit until a probe returns `sum+1` (a witness length L*);
  3. binary-search the lower and upper boundaries of the contiguous divergence band using
     membership probes `[1]*L` (membership is monotone on each side of L*);
  4. commit `sum + 1 if lo <= len(x) <= hi else sum`, after checking it against every label seen.

Controls: `REFUSE` (stop at the witness), `INFER2` (the proposed <=2-label repair: assume a
width-3 band around L*), `ORACLE` (true band), `EXT16` (16 extra random probes, no inference),
`NORMAL` (commit the base). Boundaries: `COINCIDENT` (f=0) and `HEAD_ONLY`.

Honest scope: exact boundary identification costs O(log range) labels; the "<=2 labels after the
witness" target is tested explicitly and is expected to fail for exact hidden correctness.
Every probe, program evaluation and base-controller operation is charged.
"""
from __future__ import annotations

import random

from . import observability_limit as O

AUDIT_LADDER = (8, 16, 24, 32, 48, 64, 80, 96, 112, 128)
MAXLEN = 160


def _probe(L):
    return [1] * L


def member(task, L):
    x = _probe(L)
    return task["fn"](x) - sum(x) == 1


def _audit(task):
    """Return (witness_len or None, probes, labels_seen)."""
    probes = 0
    for L in AUDIT_LADDER:
        probes += 1
        if member(task, L):
            return L, probes
    return None, probes


def infer_band(task, L0, maxlen=MAXLEN):
    """Binary-search the contiguous band [a,b] containing L0. Returns (a,b,probes)."""
    probes = 0

    lo, hi = 1, L0
    while lo < hi:
        mid = (lo + hi) // 2
        probes += 1
        if member(task, mid):
            hi = mid
        else:
            lo = mid + 1
    a = lo

    lo, hi = L0, maxlen
    while lo < hi:
        mid = (lo + hi + 1) // 2
        probes += 1
        if member(task, mid):
            lo = mid
        else:
            hi = mid - 1
    b = lo
    return a, b, probes


def _band_program(a, b):
    return lambda x, _a=a, _b=b: sum(x) + (1 if _a <= len(x) <= _b else 0)


def _correct(task, fn):
    return all(fn(x) == y for x, y in task["hidden"])


def evaluate(task, arm="INFER", true_band=None, seed=0):
    base = O.identify(task)
    ops = base["ops"]
    labels = base["labels"]
    if not base["identified"]:
        return _res(False, False, 0, labels, ops, "base_failed", base_ops=base["ops"])
    if arm == "NORMAL":
        fn = lambda x: sum(x)
        ok = _correct(task, fn)
        return _res(True, ok, 0, labels, ops, "commit_base", fn, base_ops=base["ops"])
    if arm == "ORACLE":
        a, b = true_band
        fn = _band_program(a, b)
        ok = _correct(task, fn)
        return _res(True, ok, 0, labels, ops, "commit_oracle", fn, a, b, base_ops=base["ops"])

    L0, audit_probes = _audit(task)
    ops += 2 * audit_probes
    labels += audit_probes
    if L0 is None:
        # no divergence observed: the base is the only declared answer
        fn = lambda x: sum(x)
        ok = _correct(task, fn)
        return _res(True, ok, audit_probes, labels, ops, "no_witness", fn, base_ops=base["ops"])
    if arm == "REFUSE":
        return _res(False, False, audit_probes, labels, ops, "refuse", base_ops=base["ops"])
    if arm == "EXT16":
        rng = random.Random(f"audit2|ext16|{seed}|{task['task_seed']}")
        dom = O.build_domain()
        for _ in range(16):
            x = dom[rng.randrange(len(dom))]
            task["fn"](x)
            ops += 2
            labels += 1
        return _res(False, False, audit_probes + 16, labels, ops, "refuse_after_extra", base_ops=base["ops"])
    if arm == "INFER2":
        probes = 0
        for m in (max(1, L0 - 1), L0 + 1):
            member(task, m)
            probes += 1
        a, b = L0 - 1, L0 + 1
    else:  # INFER
        a, b, probes = infer_band(task, L0)
    ops += 2 * probes
    labels += probes
    fn = _band_program(a, b)
    ok = _correct(task, fn)
    return _res(True, ok, audit_probes + probes, labels, ops, "commit_inferred", fn, a, b, base_ops=base["ops"])


def _res(identified, correct, probes, labels, ops, status, fn=None, a=None, b=None,
         base_ops=None):
    return {"identified": bool(identified), "correct": bool(correct),
            "false_commit": bool(identified and not correct),
            "abstained": bool(not identified), "probes": probes, "labels": labels,
            "ops": ops, "band_ops": ops - (base_ops or 0),
            "status": status, "lo": a, "hi": b}
