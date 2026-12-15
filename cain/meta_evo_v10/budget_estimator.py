"""RSI-BUDGET-2 — a calibrated expected-depth estimator for the query budget.

BUDGET-1 showed that a fixed budget collapses at scale and that `ceil(log2 C0)` is a *near*
ceiling: it covered 99.83 % of tasks, failing on unbalanced elimination trees. This module
builds three observable estimators of the number of queries actually needed and compares them
on dev before the confirmatory rule is frozen:

  e_log     = log2 C0
  e_max     = 1 + log2(max behaviour-class size)
  e_myopic  = 1 + sum_part (|part|/C0) * log2(C_part)   (expected remaining queries after the
              greedy elimination query, under a uniform posterior over programs)

C0 and the partition are computed from the consistent-program set and the unlabelled check set
only; no hidden label is used.
"""
from __future__ import annotations

import math

from cain.meta_evo_v10 import adaptive_budget as AB

SPACES = AB.SPACES
build_q = AB.build_q
safe = AB.safe
fit = AB.fit


def features(sp, task, seed=0):
    members = fit(sp, task)
    if not members:
        return {"c0": 0, "maxcls": 0, "e_log": 0.0, "e_max": 0.0, "e_myopic": 0.0,
                "needed": 0, "identified": False, "correct": False}
    sig = {i: tuple(str(safe(sp[i][1], x)) for x in task["check"]) for i in members}
    cls = {}
    for i in members:
        cls.setdefault(sig[i], []).append(i)
    c0 = len(cls)
    maxcls = max(len(v) for v in cls.values())
    # greedy elimination query (same rule as BUDGET-1) and its expected remaining depth
    best = None
    for j in range(len(task["pool"])):
        parts = {}
        for i in members:
            parts.setdefault(str(safe(sp[i][1], task["pool"][j])), []).append(i)
        ps = list(parts.values())
        sing = sum((len(p) / len(members)) * (1.0 if len({sig[m] for m in p}) == 1 else 0.0) for p in ps)
        rem = sum((len(p) / len(members)) * math.log2(max(1, len({sig[m] for m in p}))) for p in ps)
        key = (sing, -rem)
        if best is None or key > best[0]:
            best = (key, 1.0 + rem)
    e_myopic = best[1] if best else 0.0
    a = AB.active(sp, task, budget=8, seed=seed)
    scan_ops = len(members) * len(task["pool"])
    return {"c0": c0, "maxcls": maxcls, "e_log": math.log2(c0) if c0 > 1 else 0.0,
            "e_max": 1.0 + math.log2(maxcls) if maxcls > 1 else 0.0,
            "e_myopic": e_myopic, "needed": a["queries"], "identified": a["identified"],
            "correct": a["correct"], "ops": a["ops"] + scan_ops}
