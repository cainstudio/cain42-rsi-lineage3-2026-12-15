"""RSI-XFER-1 — transfer of the axis-selection mechanism from integer lists to strings.

GRAM-1 selected a support axis from a declared library, solved all declared integer-list axes
(3,072/3,072, 0 false), and refused undeclared axes. Every recent capability claim is on
constructed integer lists. This module asks whether the *mechanism* — not the family — transfers:
the same interval inference, minimal-threshold prior, shared validation and refusal, with string
features and a string contrast battery.

Declared axes: `len`, `distinct`, `max_ord`, `digit`.
Held-out axes: `n_a`, `vowel` (not in the declared library).
Base branch: `len(x)` (declared, positive for nonempty strings, so the normal/abnormal branches
do not coincide).
Hard boundary: `COINCIDENT` (truth equals the normal branch on every observable input).

Honest scope: the axis set and battery are domain-specific declarations. What transfers is the
selection/refusal algorithm and its quantitative pattern, not a universal feature space.
"""
from __future__ import annotations

import random

ALPHABET = "abcdefghijklmnopqrstuvwxyz0123456789"


def feats(x):
    n = len(x)
    return {"len": n,
            "distinct": len(set(x)),
            "max_ord": max((ord(c) for c in x), default=0),
            "digit": sum(1 for c in x if c.isdigit()),
            "vowel": sum(1 for c in x if c in "aeiou"),
            "n_a": x.count("a")}


AXES = {"len": lambda f: f["len"],
        "distinct": lambda f: f["distinct"],
        "max_ord": lambda f: f["max_ord"],
        "digit": lambda f: f["digit"]}
HELDOUT = {"vowel": lambda f: f["vowel"],
           "n_a": lambda f: f["n_a"]}
AXIS_ORDER = ("len", "distinct", "max_ord", "digit")


def battery():
    out = []
    for L in (2, 4, 8, 16):
        out += ["a" * L, "d" * L, "n" * L, "z" * L, "0" * L, "9" * L,
                "ab" * (L // 2), "abc"[:1] * L,
                ("abc" * (L // 3 + 1))[:L],
                "".join(chr(97 + (i % 26)) for i in range(L)),
                ("a0" * (L // 2 + 1))[:L],
                ("aeiou" * (L // 5 + 1))[:L]]
    return out


BATTERY = battery()
VALID_N = 6


def interval(axis, obs):
    phi = AXES[axis] if axis in AXES else HELDOUT[axis]
    lo, hi = -10 ** 9, 10 ** 9
    for x, y in obs:
        v = phi(feats(x))
        b = len(x)
        if y == 0 and b == 0:
            continue
        if y == b:
            lo = max(lo, v)
        elif y == 0:
            hi = min(hi, v - 1)
        else:
            return None
    return (lo, hi) if lo <= hi else None


def _boundary(axis, theta):
    if axis == "len":
        return "a" * max(1, theta)
    if axis == "distinct":
        return ("abcdefghijklmnopqrstuvwxyz" * 3)[:max(1, theta)]
    if axis == "max_ord":
        return chr(theta) * 3 if 0 < theta < 128 else "a" * 3
    if axis == "digit":
        return "0" * max(1, theta)
    if axis == "vowel":
        return "a" * max(1, theta) + "z"
    if axis == "n_a":
        return "a" * max(1, theta) + "z"
    return None


def build_task(seed, axis, theta, family):
    rng = random.Random(f"xfer1|{family}|{theta}|{seed}")
    phi = AXES.get(axis) or HELDOUT[axis]
    normal = lambda x: phi(feats(x)) <= theta

    def fn(x):
        return len(x) if normal(x) else 0

    def sample_normal():
        for _ in range(8000):
            x = "".join(rng.choice(ALPHABET) for _ in range(rng.randint(2, 8)))
            if normal(x):
                return x
        return "aa"

    vis = [sample_normal() for _ in range(8)]
    b = _boundary(axis, theta)
    if b and normal(b):
        vis.append(b)
    hid = ["".join(rng.choice(ALPHABET) for _ in range(rng.randint(1, 16)))
           for _ in range(12)]
    return {"kind": family, "axis": axis, "theta": theta, "name": f"{axis}:{theta}",
            "fn": fn, "visible": [(x, fn(x)) for x in vis],
            "hidden": [(x, fn(x)) for x in hid]}


def build_coincident(seed):
    rng = random.Random(f"xfer1|coincident|{seed}")
    vis = ["".join(rng.choice(ALPHABET) for _ in range(rng.randint(2, 8))) for _ in range(8)]
    hid = ["".join(rng.choice(ALPHABET) for _ in range(rng.randint(1, 12))) for _ in range(12)]
    hs = set(hid)

    def fn(x):
        return len(x) + (1 if x in hs else 0)

    return {"kind": "COINCIDENT", "axis": "none", "theta": 0, "name": "len_except_hidden",
            "fn": fn, "visible": [(x, fn(x)) for x in vis],
            "hidden": [(x, fn(x)) for x in hid]}


def _validation(seed, task):
    rng = random.Random(f"xfer1val|{seed}|{task['name']}")
    return ["".join(rng.choice(ALPHABET) for _ in range(rng.randint(1, 16)))
            for _ in range(VALID_N)]


def _cand(axis, theta):
    phi = AXES.get(axis) or HELDOUT[axis]
    return lambda x, _p=phi, _t=theta: len(x) if _p(feats(x)) <= _t else 0


def evaluate(task, arm="SELECTOR", seed=0, valid_n=VALID_N):
    obs = list(task["visible"])
    ops = len(task["visible"])
    for x in BATTERY:
        obs.append((x, task["fn"](x)))
        ops += 2
    cands = []
    for axis in AXIS_ORDER:
        iv = interval(axis, obs)
        ops += len(obs)
        if iv is not None:
            cands.append({"axis": axis, "theta": int(iv[0]), "width": iv[1] - iv[0]})
    FIXED_MAP = {"FIXED_LEN": "len", "FIXED_DISTINCT": "distinct",
                 "FIXED_MAXORD": "max_ord", "FIXED_DIGIT": "digit"}
    if arm in FIXED_MAP:
        cands = [c for c in cands if c["axis"] == FIXED_MAP[arm]]
    elif arm == "ORACLE_AXIS":
        cands = [c for c in cands if c["axis"] == task["axis"]]
        if not cands and task["axis"] in HELDOUT:
            iv = interval(task["axis"], obs)
            ops += len(obs)
            if iv is not None:
                cands = [{"axis": task["axis"], "theta": int(iv[0]),
                          "width": iv[1] - iv[0]}]
    elif arm == "NORMAL_BRANCH":
        ok = all(len(x) == y for x, y in task["hidden"])
        return {"identified": True, "correct": bool(ok), "abstained": False,
                "false_commit": bool(not ok), "axis": "len", "theta": None,
                "labels": 0, "ops": ops, "status": "normal_branch"}
    if arm in ("ABSTAIN", "REFUSE") or not cands:
        return {"identified": False, "correct": False, "abstained": True,
                "false_commit": False, "axis": None, "theta": None,
                "labels": len(BATTERY), "ops": ops,
                "status": "abstain" if arm in ("ABSTAIN", "REFUSE") else "no_candidate"}
    probes = _validation(seed, task)
    labels = [task["fn"](x) for x in probes]
    ops += 2 * len(probes)
    survivors = []
    for c in cands:
        fn = _cand(c["axis"], c["theta"])
        ops += len(probes)
        if all(fn(x) == y for x, y in zip(probes, labels)):
            survivors.append(c)
    if not survivors:
        return {"identified": False, "correct": False, "abstained": True,
                "false_commit": False, "axis": None, "theta": None,
                "labels": len(BATTERY), "ops": ops, "status": "rejected"}
    c = min(survivors, key=lambda q: (
        q["width"], AXIS_ORDER.index(q["axis"]) if q["axis"] in AXIS_ORDER
        else len(AXIS_ORDER)))
    fn = _cand(c["axis"], c["theta"])
    ok = all(fn(x) == y for x, y in task["hidden"])
    return {"identified": True, "correct": bool(ok), "abstained": False,
            "false_commit": bool(not ok), "axis": c["axis"], "theta": c["theta"],
            "labels": len(BATTERY) + len(probes), "ops": ops, "status": "commit"}
