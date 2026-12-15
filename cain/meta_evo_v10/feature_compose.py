"""RSI-GRAM-2 — feature-composition invention from a residual.

GRAM-1 selected among four *declared* support axes and refused undeclared axes. Its oracle
showed the same labels suffice to solve the held-out axes, so the missing piece is constructing
the predicate. The unsealed GRAM-1 pilot showed that MDL over ~500 features selects spurious
simple features, and its battery was too weak even for a primitive control.

This module declares a **small, structured feature grammar** and a **boundary-pinning contrast
battery**, and requires a **unique survivor** after validation. It does not use MDL to choose.

Grammar:
  base features: len, maxabs, minabs, sum, abs_sum, first, last, pos, neg, mx, mn, firstabs
  compositions:  range = mx - mn, posneg = pos - neg, len_max = len + maxabs,
                 sum_first = sum - first, sum_last = sum - last
Truth: `sum(x) if phi(x) <= theta else 0`.

Arms:
  COMPOSE           the full 17-feature grammar, battery, interval inference, validation
  COMPOSE_REDUCED   same, but only the first 20 battery inputs (no boundary witnesses)
  EXTENDED_LIBRARY  4 base axes + the 5 held-out axes declared as a library
  SELECTOR          only the 4 GRAM-1 base axes declared
  MDL               all features, shortest consistent name (the pilot's rule)
  ORACLE            truth feature/theta (information upper bound)
  NORMAL_BRANCH     commit sum with no feature (predecessor)
  REFUSE            abstain

Every battery label, interval check, candidate validation and oracle probe is charged.
"""
from __future__ import annotations

import itertools
import random

INF = 10 ** 18
BATTERY_REDUCED_N = 20
_rng20 = random.Random("gram2|random20")
RANDOM20 = [[_rng20.randint(-9, 9) for _ in range(_rng20.randint(1, 12))] for _ in range(20)]


def feats(x):
    n = len(x)
    s = sum(x)
    a = sum(abs(v) for v in x)
    mx = max(x) if x else 0
    mn = min(x) if x else 0
    return {
        "len": n, "maxabs": max((abs(v) for v in x), default=0),
        "minabs": min((abs(v) for v in x), default=0), "sum": s, "abs_sum": abs(s),
        "first": x[0] if x else 0, "last": x[-1] if x else 0,
        "pos": sum(1 for v in x if v > 0), "neg": sum(1 for v in x if v < 0),
        "mx": mx, "mn": mn, "firstabs": abs(x[0]) if x else 0,
        "range": mx - mn,
        "posneg": sum(1 for v in x if v > 0) - sum(1 for v in x if v < 0),
        "len_max": n + max((abs(v) for v in x), default=0),
        "sum_first": s - (x[0] if x else 0),
        "sum_last": s - (x[-1] if x else 0),
    }


FEATURE_NAMES = tuple(feats([0]).keys())
BASE_NAMES = ("len", "maxabs", "abs_sum", "firstabs")
HELD = ("range", "posneg", "len_max", "sum_first", "sum_last")
OUT_OF_GRAMMAR = "range_x_len"


def out_phi(x):
    f = feats(x)
    return f["range"] * f["len"]


def battery():
    out = []
    for v in (1, 2, 3, 4, 5, 6, 8, 10, 12, 16, 20, 24, 32, 40, 48, 56, 64):
        out.append([v] * 6)
    for L in (1, 2, 3, 4, 6, 8, 10, 12, 16, 20, 24, 32):
        out.append([1] * L)
    for v in (1, 2, 3, 4, 5, 6, 8, 10, 12, 16, 20, 24, 32):
        out.append([v, -v]); out.append([v, v]); out.append([v, 0]); out.append([0, v])
    for L in (2, 3, 4, 5, 6, 8, 10, 12, 16, 20, 24, 32):
        out.append(list(range(1, L + 1)))
        out.append(list(range(L, 0, -1)))
    for v in (1, 2, 3, 4, 5, 8, 12, 16):
        out.append([v, -1]); out.append([-1, v]); out.append([v, 1]); out.append([1, v])
    return out


BATTERY = battery()


def interval(name, obs):
    """Threshold interval for `sum if phi <= theta else 0`; None if inconsistent."""
    lo, hi = -INF, INF
    for x, y in obs:
        f = feats(x)
        v = f[name] if name in f else out_phi(x)
        s = f["sum"]
        if y == 0 and s == 0:
            continue  # both branches agree
        if y == s:
            lo = max(lo, v)
        elif y == 0:
            hi = min(hi, v - 1)
        else:
            return None
    return (lo, hi) if lo <= hi else None


def build_task(seed, feature, theta):
    rng = random.Random(f"gram2|{feature}|{theta}|{seed}")

    def phi(x):
        return feats(x)[feature] if feature in feats(x) else out_phi(x)

    def fn(x):
        return sum(x) if phi(x) <= theta else 0

    vis = []
    for _ in range(8):
        for _ in range(2000):
            x = [rng.randint(-9, 9) for _ in range(rng.randint(1, 12))]
            if sum(x) != 0:
                vis.append(x)
                break
    hid = [[rng.randint(-9, 9) for _ in range(rng.randint(1, 12))] for _ in range(12)]
    pool = [[rng.randint(-9, 9) for _ in range(rng.randint(1, 12))] for _ in range(30)]
    return {"name": feature, "feature": feature, "theta": theta, "phi": phi, "fn": fn,
            "visible": [(x, fn(x)) for x in vis], "hidden": [(x, fn(x)) for x in hid],
            "pool": pool}


def validation_inputs(seed, task):
    rng = random.Random(f"gram2valid|{seed}|{task['name']}|{task['theta']}")
    return [[rng.randint(-9, 9) for _ in range(rng.randint(1, 12))] for _ in range(12)]


def _candidates(arm):
    if arm in ("COMPOSE", "COMPOSE_REDUCED", "MDL"):
        return FEATURE_NAMES
    if arm == "EXTENDED_LIBRARY":
        return BASE_NAMES + HELD
    if arm == "SELECTOR":
        return BASE_NAMES
    return ()


def _predict(name, theta, x):
    v = feats(x)[name] if name in feats(x) else out_phi(x)
    return sum(x) if v <= theta else 0


def evaluate(task, arm, seed=0, use_battery=True):
    obs = list(task["visible"])
    bat = BATTERY if use_battery else RANDOM20
    for x in bat:
        obs.append((x, task["fn"](x)))
    ops = len(bat) * len(_candidates(arm) or (1,)) + len(bat)
    labels = len(bat)

    if arm == "REFUSE":
        return {"identified": False, "correct": False, "false_commit": False,
                "abstain": True, "committed": None, "feature": None, "theta": None,
                "candidates": 0, "survivors": 0, "labels": 0, "ops": 0, "multi": 0,
                "validation_probes": 0}
    if arm == "NORMAL_BRANCH":
        return {"identified": True, "correct": all(sum(x) == y for x, y in task["hidden"]),
                "false_commit": not all(sum(x) == y for x, y in task["hidden"]),
                "abstain": False, "committed": "sum", "feature": "sum", "theta": None,
                "candidates": 0, "survivors": 0, "labels": 0, "ops": 0, "multi": 0,
                "validation_probes": 0}
    if arm == "ORACLE":
        # information upper bound: the truth function itself (diagnostic, not deployable)
        ok = all(task["fn"](x) == y for x, y in task["hidden"])
        return {"identified": True, "correct": ok, "false_commit": not ok, "abstain": False,
                "committed": task["feature"], "feature": task["feature"],
                "theta": task.get("theta"),
                "candidates": 1, "survivors": 1, "labels": 0, "ops": 0, "multi": 0,
                "validation_probes": 0}

    cands = _candidates(arm)
    consistent = []
    for name in cands:
        iv = interval(name, obs)
        ops += len(obs)
        if iv is not None:
            consistent.append((name, iv))
    if not consistent:
        return {"identified": False, "correct": False, "false_commit": False, "abstain": True,
                "committed": None, "feature": None, "theta": None,
                "candidates": 0, "survivors": 0, "labels": labels, "ops": ops, "multi": 0,
                "validation_probes": 0}

    probes = validation_inputs(seed, task)
    survivors = []
    for name, (lo, hi) in consistent:
        thetas = {lo}
        if hi < INF:
            thetas.add(hi)
        if lo < hi < INF:
            thetas.add((lo + hi) // 2)
        for th in sorted(thetas):
            if th < -INF or th > INF:
                continue
            ok = True
            for x in probes:
                y = task["fn"](x)
                pred = _predict(name, th, x)
                ops += 1
                if pred != y:
                    ok = False
                    break
            if ok:
                survivors.append((name, th))
                break
    labels += len(probes)
    ops += len(probes)

    if arm == "MDL" and survivors:
        name, th = min(survivors, key=lambda nv: (len(nv[0]), nv[0], nv[1]))
        survivors = [(name, th)]

    if len(survivors) != 1:
        return {"identified": False, "correct": False, "false_commit": False, "abstain": True,
                "committed": None, "feature": None, "theta": None,
                "candidates": len(consistent), "survivors": len(survivors), "labels": labels,
                "ops": ops, "multi": int(len(survivors) > 1), "validation_probes": len(probes)}
    name, th = survivors[0]
    ok = all(_predict(name, th, x) == y for x, y in task["hidden"])
    return {"identified": True, "correct": ok, "false_commit": not ok, "abstain": False,
            "committed": f"{name}<={th}", "feature": name, "theta": th,
            "candidates": len(consistent), "survivors": 1, "labels": labels, "ops": ops,
            "multi": 0, "validation_probes": len(probes)}
