"""RSI-GRAM-1 — grammar selection with refusal.

Motivation
----------
EXT-1 showed that, for a *single* declared support axis (max|x|), the minimal-threshold prior is
the capability: blind minimality solves the family, while the falsifier's content is unused.
SCHEMA-1 showed that a declared parameterised schema can be instantiated, but the class boundary
moves up to the schema library when the wrong schema is declared. Neither answers the selection
question: given several declared support axes, can the system pick the right one, and can it
refuse when the truth lies on an axis that is not declared?

Mechanism
---------
A declared **ladder battery** of contrast inputs varies the primitive support features
independently (length, magnitude, sum, first element, range, sign imbalance). From the labels,
each declared axis yields a threshold interval by constraint propagation; the minimal consistent
threshold is the candidate. A shared set of validation probes eliminates candidates whose
predicted behaviour disagrees with the oracle; the narrowest surviving interval is committed.
If no declared axis survives, the controller abstains. The battery is the experiment design; the
library is the declared structure; refusal is the safety property.

Declared axes: `maxabs`, `len`, `sumabs`, `firstabs`.
Held-out axes (not in the library): `range`, `posneg`.
Hard boundary: `COINCIDENT` (truth equals the normal branch on every observable input).

Materially different from EXT-1 (one axis, falsification seeding), SCHEMA-1 (parameter inference
for a given schema), and OBS-1 (observability law). Every oracle label, battery evaluation,
interval check and validation check is charged.
"""
from __future__ import annotations

import random

AXES = {
    "maxabs": lambda x: max((abs(v) for v in x), default=0),
    "len": len,
    "sumabs": lambda x: abs(sum(x)),
    "firstabs": lambda x: abs(x[0]) if x else 0,
}
HELDOUT = {
    "range": lambda x: (max(x) - min(x)) if x else 0,
    "posneg": lambda x: sum(1 for v in x if v > 0) - sum(1 for v in x if v < 0),
}
AXIS_ORDER = ("maxabs", "len", "sumabs", "firstabs")


def battery():
    out = []
    for v in (1, 2, 3, 4, 5, 6, 8, 10, 12, 16, 20, 32, 64):
        out.append([v] * 6)
    for L in (2, 4, 6, 8, 12, 16, 24, 32):
        out.append([1] * L)
    for v in (1, 4, 16):
        out.append([v, -v] * 3)
    for L in (4, 8, 16):
        out.append(list(range(1, L + 1)))
    return out


BATTERY = battery()
VALID_N = 6


def interval(axis, obs):
    """Threshold interval for `sum(x) if phi(x) <= theta else 0`."""
    phi = AXES[axis] if axis in AXES else HELDOUT[axis]
    lo, hi = -10 ** 18, 10 ** 18
    for x, y in obs:
        v = phi(x)
        s = sum(x)
        if y == 0 and s == 0:
            continue  # the two branches agree: no constraint
        if y == s:
            lo = max(lo, v)
        elif y == 0:
            hi = min(hi, v - 1)
        else:
            return None
    return (lo, hi) if lo <= hi else None


def _boundary_normal(axis, theta):
    if axis == "maxabs":
        return [theta] * 3
    if axis == "len":
        return [1] * max(1, theta)
    if axis == "sumabs":
        return [theta // 2] * 2 if theta % 2 == 0 else [theta]
    if axis == "firstabs":
        return [theta, 0, 0]
    if axis == "range":
        return [theta, 0]
    if axis == "posneg":
        return [1] * (theta + 1) + [-1]
    return None


def build_task(seed, axis, theta, family):
    rng = random.Random(f"gram1|{family}|{theta}|{seed}")
    phi = AXES.get(axis) or HELDOUT[axis]

    def normal(x):
        return phi(x) <= theta

    def fn(x):
        return sum(x) if normal(x) else 0

    def sample_normal():
        for _ in range(6000):
            x = [rng.randint(-5, 5) for _ in range(rng.randint(2, 6))]
            if normal(x):
                return x
        return [1, 1]

    vis = [sample_normal() for _ in range(7)]
    b = _boundary_normal(axis, theta)
    if b is not None and normal(b):
        vis.append(b)
    hid = [[rng.randint(-20, 20) for _ in range(rng.randint(1, 14))] for _ in range(12)]
    pool = [[rng.randint(-20, 20) for _ in range(rng.randint(1, 14))] for _ in range(20)]
    return {"kind": family, "axis": axis, "theta": theta, "name": f"{axis}:{theta}",
            "fn": fn, "visible": [(x, fn(x)) for x in vis],
            "hidden": [(x, fn(x)) for x in hid], "pool": pool}


def build_coincident(seed):
    rng = random.Random(f"gram1|coincident|{seed}")
    vis = [[rng.randint(-5, 5) for _ in range(rng.randint(2, 6))] for _ in range(8)]
    hid = [[rng.randint(-20, 20) for _ in range(rng.randint(1, 14))] for _ in range(12)]
    hidset = {tuple(x) for x in hid}

    def fn(x):
        return sum(x) + (1 if tuple(x) in hidset else 0)

    pool = [[rng.randint(-20, 20) for _ in range(rng.randint(1, 14))] for _ in range(20)]
    return {"kind": "COINCIDENT", "axis": "none", "theta": 0, "name": "sum_except_hidden",
            "fn": fn, "visible": [(x, fn(x)) for x in vis],
            "hidden": [(x, fn(x)) for x in hid], "pool": pool}


def _validation_inputs(seed, task):
    rng = random.Random(f"gram1val|{seed}|{task['name']}")
    return [[rng.randint(-20, 20) for _ in range(rng.randint(1, 14))] for _ in range(VALID_N)]


def _candidate(task, axis, theta):
    phi = AXES.get(axis) or HELDOUT[axis]
    return lambda x, _p=phi, _t=theta: sum(x) if _p(x) <= _t else 0


def evaluate(task, arm="SELECTOR", seed=0, valid_n=VALID_N):
    """Arms: SELECTOR, FIXED_<axis>, ORACLE_AXIS, RANDOM_AXIS, ABSTAIN, NORMAL_BRANCH."""
    obs = list(task["visible"])
    ops = len(task["visible"])
    for x in BATTERY:
        y = task["fn"](x)
        obs.append((x, y))
        ops += 2
    cands = []
    for axis in AXIS_ORDER:
        iv = interval(axis, obs)
        ops += len(obs)
        if iv is not None:
            cands.append({"axis": axis, "theta": int(iv[0]), "width": iv[1] - iv[0]})
    if arm.startswith("FIXED_"):
        want = arm.split("_", 1)[1].lower()
        cands = [c for c in cands if c["axis"] == want]
    elif arm == "ORACLE_AXIS":
        cands = [c for c in cands if c["axis"] == task["axis"]]
        if not cands and task["axis"] in HELDOUT:
            iv = interval(task["axis"], obs)
            ops += len(obs)
            if iv is not None:
                cands = [{"axis": task["axis"], "theta": int(iv[0]),
                          "width": iv[1] - iv[0]}]
    elif arm == "NORMAL_BRANCH":
        ok = all(sum(x) == y for x, y in task["hidden"])
        return {"identified": True, "correct": bool(ok), "abstained": False,
                "false_commit": bool(not ok), "axis": "sum", "theta": None,
                "labels": 0, "ops": ops, "status": "normal_branch"}

    if arm == "ABSTAIN" or not cands:
        correct = False
        return {"identified": False, "correct": False, "abstained": True,
                "false_commit": False, "axis": None, "theta": None, "labels": len(BATTERY),
                "ops": ops, "status": "abstain" if arm == "ABSTAIN" else "no_candidate"}

    probes = _validation_inputs(seed, task)
    labels = [task["fn"](x) for x in probes]
    ops += 2 * len(probes)
    survivors = []
    for c in cands:
        fn = _candidate(task, c["axis"], c["theta"])
        ops += len(probes)
        if all(fn(x) == y for x, y in zip(probes, labels)):
            survivors.append(c)
    if not survivors:
        return {"identified": False, "correct": False, "abstained": True,
                "false_commit": False, "axis": None, "theta": None, "labels": len(BATTERY),
                "ops": ops, "status": "rejected"}
    if arm == "RANDOM_AXIS":
        c = random.Random(f"gram1rand|{seed}|{task['name']}").choice(survivors)
    else:
        c = min(survivors, key=lambda q: (
            q["width"], AXIS_ORDER.index(q["axis"]) if q["axis"] in AXIS_ORDER
            else len(AXIS_ORDER)))
    fn = _candidate(task, c["axis"], c["theta"])
    ok = all(fn(x) == y for x, y in task["hidden"])
    return {"identified": True, "correct": bool(ok), "abstained": False,
            "false_commit": bool(not ok), "axis": c["axis"], "theta": c["theta"],
            "labels": len(BATTERY) + len(probes), "ops": ops, "status": "commit"}
