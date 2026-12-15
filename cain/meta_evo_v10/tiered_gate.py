"""RSI-TIER-2 — audit order and the no-error/synthesis frontier in the cost-aware tier.

The scaled tier pays 25 labels on head/coincident because the synthesis audit runs the full
ladder before concluding "no witness". POL-1 proved label-free gating is impossible (all
families share the same observable data), so the only lever is the **order** of the audit probes
and an early stop after k probes.

This module compares:
  FULL        the current scaled tier (full ladder on cover silence)
  REORDER_k   a declared early-coverage order, stop after k probes if silent
  LEN_FIRST_k / MAG_FIRST_k  axis-priority controls
  ORACLE_k    the true cell's witness first, then REORDER (diagnostic upper bound)

Order cells: LEN20_38 (24), MAG20_38 (33), LEN60_72 (64), MAG60_72 (65). The reordered ladder
puts these four first, so k=4 can hit every cell; k=2 can hit at most two. Head/coincident pay
cover(4)+k when no witness appears.

Every cover operation, audit probe, diagnosis and boundary probe is charged.
"""
from __future__ import annotations

from . import label_bound as L
from . import scaled_axis as S

# (axis, value) probes; length uses [1]*v, magnitude uses [v]
DECLARED = []
_L = (8, 16, 24, 32, 48, 64, 80, 96, 112, 128)
_V = (1, 2, 3, 5, 9, 17, 33, 65, 129, 257, 513)
for i in range(max(len(_L), len(_V))):
    if i < len(_L):
        DECLARED.append(("len", _L[i]))
    if i < len(_V):
        DECLARED.append(("mag", _V[i]))

REORDER = [("mag", 33), ("len", 24), ("mag", 65), ("len", 64),
           ("mag", 257), ("len", 128), ("mag", 17), ("len", 32),
           ("mag", 129), ("len", 96), ("mag", 9), ("len", 16),
           ("mag", 5), ("len", 48), ("mag", 513), ("len", 80),
           ("mag", 3), ("len", 112), ("mag", 2), ("len", 8), ("mag", 1)]
LEN_FIRST = [("len", v) for v in _L] + [("mag", v) for v in _V]
MAG_FIRST = [("mag", v) for v in _V] + [("len", v) for v in _L]


def _probe(task, axis, v):
    x = [1] * v if axis == "len" else [v]
    return task["fn"](x) - sum(x) == 1


def evaluate_tier(task, dp_policy, patterns, order=REORDER, k=4, R=4):
    cover = L.evaluate_dp(task, dp_policy, patterns, R=R)
    if cover["detected"]:
        return {"identified": cover["identified"], "correct": cover["correct"],
                "false_commit": cover["false_commit"], "abstained": cover["abstained"],
                "detected": True, "labels": cover["labels"], "ops": cover["ops"],
                "status": "cover", "axis": None, "labels_extra": 0}
    labels = cover["labels"]
    axis = w = None
    for j in range(min(k, len(order))):
        a, v = order[j]
        labels += 1
        if _probe(task, a, v):
            axis, w = a, v
            break
    if axis is None:
        ok = all(sum(x) == y for x, y in task["hidden"])
        return {"identified": True, "correct": ok, "false_commit": not ok,
                "abstained": False, "detected": False, "labels": labels,
                "ops": cover["ops"] + 2 * (labels - cover["labels"]),
                "status": "no_witness_within_k", "axis": None,
                "labels_extra": labels - cover["labels"]}
    # cross-probe axis diagnosis
    cross = [w] if axis == "len" else [1] * w
    labels += 1
    if task["fn"](cross) - sum(cross) == 1:
        return {"identified": False, "correct": False, "false_commit": False,
                "abstained": True, "detected": False, "labels": labels,
                "ops": cover["ops"] + 2 * (labels - cover["labels"]),
                "status": "axis_ambiguous", "axis": None,
                "labels_extra": labels - cover["labels"]}
    maxv = S.FIXED_MAXV if axis == "len" else min(S.FIXED_MAXV, 2 * w + 2)
    a, b, n, fn = S.infer(task, axis, w, maxv)
    labels += n
    ok = all(fn(x) == y for x, y in task["hidden"])
    return {"identified": True, "correct": ok, "false_commit": not ok,
            "abstained": False, "detected": True, "labels": labels,
            "ops": cover["ops"] + 2 * (labels - cover["labels"]),
            "status": "synthesized", "axis": axis, "lo": a, "hi": b,
            "labels_extra": labels - cover["labels"]}
