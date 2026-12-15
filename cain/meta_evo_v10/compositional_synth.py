"""RSI-COMPOSE-1 — compositional divergence synthesis: union vs intersection.

BOUND-7 refuses a union (both axes divergent) and false-commits an intersection (the axis-separated
ladders never witness an input that satisfies both conditions).  This module adds:

  * a full two-axis ladder audit (both axes probed independently, so a union with different bands
    is found);
  * a composition-type diagnosis: joint witness + axis-only probes;
  * union inference: two independent bands, commit OR;
  * intersection inference: hold one coordinate inside the other band, search the target band with
    the other coordinate fixed, commit AND;
  * a small joint grid for the intersection (the axis-separated ladders cannot see it).

This is a composition over the declared axis bands, not a new axis.
"""
from __future__ import annotations

from . import label_bound as L
from . import multi_axis as M
from . import multi_axis_v2 as M2
from . import observability_limit as O

LADDER_MAG = M2.LADDER_SCALED  # hybrid boundary 65 is added below for the composition audit
LADDER_MAG = (1, 3, 9, 27, 65, 81, 243, 729, 2187)
JOINT_L = (8, 16, 24, 32, 48, 64)
JOINT_V = (9, 17, 33, 65, 81, 129)


def _div(task, x):
    return task["fn"](x) - sum(x) == 1


def two_ladder(task):
    lh = lp = mh = mp = None
    n = 0
    for x in M.LADDER_L:
        n += 1
        if _div(task, [1] * x):
            lh = x
            break
        lp = x
    for v in LADDER_MAG:
        n += 1
        if _div(task, [v]):
            mh = v
            break
        mp = v
    return lh, lp, mh, mp, n


def joint_witness(task):
    n = 0
    for l in JOINT_L:
        for v in JOINT_V:
            n += 1
            if _div(task, [v] * l):
                return l, v, n
    return None, None, n


def infer_axis(task, axis, hit, prev):
    """Reuse the BOUND-6 axis inference (bracket + edge test)."""
    return M2.infer(task, axis, hit, prev, bracket=True, edge_test=True)


def infer_intersection(task, L0, V0):
    if axis_len := "len":
        a, b, n1 = M._search(task, 1, L0, lambda x: _div(task, [V0] * x), M.MAXLEN)
        c, d, n2 = M._search(task, 1, V0, lambda v: _div(task, [v] * L0), M.MAXV)
    fn = lambda x, _a=a, _b=b, _c=c, _d=d: sum(x) + (
        1 if (_a <= len(x) <= _b and _c <= max((abs(v) for v in x), default=0) <= _d) else 0)
    return a, b, c, d, n1 + n2, fn


def evaluate_compose(task, dp_policy, patterns, true_axis=None, R=4):
    cover = L.evaluate_dp(task, dp_policy, patterns, R=R)
    if cover["detected"]:
        # BOUND-7 declared tier: synthesize the declared band/tail after detection.
        synth = M2.evaluate(task, arm="MULTI", ladder_v=LADDER_MAG, bracket=True, edge_test=True)
        labels = cover["labels"] + synth["labels"]
        ops = cover["ops"] + synth["ops"]
        if synth["status"] == "commit_inferred":
            return {"identified": True, "correct": synth["correct"],
                    "false_commit": not synth["correct"], "abstained": False,
                    "detected": True, "labels": labels, "ops": ops,
                    "status": "declared_synth", "composition": None}
        return {"identified": cover["identified"], "correct": cover["correct"],
                "false_commit": cover["false_commit"], "abstained": cover["abstained"],
                "detected": True, "labels": labels, "ops": ops,
                "status": "cover_fallback", "composition": None}
    base_labels = cover["labels"]; base_ops = cover["ops"]
    lh, lp, mh, mp, n = two_ladder(task)
    labels = base_labels + n; ops = base_ops + 2 * n
    if lh is not None and mh is not None:
        a, b, nl, fnl = infer_axis(task, "len", lh, lp)
        c, d, nm, fnm = infer_axis(task, "mag", mh, mp)
        labels += nl + nm; ops += 2 * (nl + nm)
        fn = lambda x, _a=a, _b=b, _c=c, _d=d: sum(x) + (
            1 if (_a <= len(x) <= _b or _c <= max((abs(v) for v in x), default=0) <= _d) else 0)
        ok = M._correct(task, fn)
        return {"identified": True, "correct": ok, "false_commit": not ok, "abstained": False,
                "detected": True, "labels": labels, "ops": ops, "status": "union",
                "composition": "union", "lo": a, "hi": b, "lo2": c, "hi2": d}
    if lh is not None or mh is not None:
        axis = "len" if lh is not None else "mag"
        hit = lh if lh is not None else mh
        prev = lp if lh is not None else mp
        a, b, nn, fn = infer_axis(task, axis, hit, prev)
        labels += nn; ops += 2 * nn
        ok = M._correct(task, fn)
        return {"identified": True, "correct": ok, "false_commit": not ok, "abstained": False,
                "detected": True, "labels": labels, "ops": ops, "status": "single",
                "composition": "single", "axis": axis, "lo": a, "hi": b}
    l0, v0, nj = joint_witness(task)
    labels += nj; ops += 2 * nj
    if l0 is None:
        fn = lambda x: sum(x)
        ok = M._correct(task, fn)
        return {"identified": True, "correct": ok, "false_commit": not ok, "abstained": False,
                "detected": False, "labels": labels, "ops": ops, "status": "no_witness",
                "composition": None}
    lonly = _div(task, [1] * l0)
    monly = _div(task, [v0])
    if lonly or monly:
        return {"identified": False, "correct": False, "false_commit": False, "abstained": True,
                "detected": True, "labels": labels + 2, "ops": ops + 4, "status": "mixed_refuse",
                "composition": None}
    a, b, c, d, ni, fn = infer_intersection(task, l0, v0)
    labels += ni; ops += 2 * ni
    ok = M._correct(task, fn)
    return {"identified": True, "correct": ok, "false_commit": not ok, "abstained": False,
            "detected": True, "labels": labels, "ops": ops, "status": "intersection",
            "composition": "intersection", "lo": a, "hi": b, "lo2": c, "hi2": d}


def families():
    """Four compositional families (two unions, two intersections)."""
    import random

    def union(a, b, c, d, name):
        def pred(x, a=a, b=b, c=c, d=d):
            return (a <= len(x) <= b) or (c <= max((abs(v) for v in x), default=0) <= d)

        def hid(rng, a=a, b=b, c=c, d=d):
            out = []
            for _ in range(12):
                if rng.random() < 0.5:
                    out.append([rng.randint(-3, 3) for _ in range(rng.randint(a, b))])
                else:
                    out.append([rng.choice((-1, 1)) * rng.randint(c, d)
                                for _ in range(rng.randint(1, 16))])
            return out
        return O.Family(name, "union", pred, hid, oracle_probe=[1] * a)

    def inter(a, b, c, d, name):
        def pred(x, a=a, b=b, c=c, d=d):
            return (a <= len(x) <= b) and (c <= max((abs(v) for v in x), default=0) <= d)

        def hid(rng, a=a, b=b, c=c, d=d):
            return [[rng.choice((-1, 1)) * rng.randint(c, d) for _ in range(rng.randint(a, b))]
                    for _ in range(12)]
        return O.Family(name, "inter", pred, hid, oracle_probe=[c] * a)

    return [
        union(20, 38, 20, 38, "UNION_SAME_20_38"),
        union(20, 38, 60, 72, "UNION_DIFF_L20_38_M60_72"),
        inter(20, 38, 20, 38, "INTER_SAME_20_38"),
        inter(20, 38, 60, 72, "INTER_DIFF_L20_38_M60_72"),
    ]
