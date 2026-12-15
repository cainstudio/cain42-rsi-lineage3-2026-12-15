"""RSI-REL-2 — non-monotone / disjunctive relational synthesis.

REL-1's grammar is monotone: shifted lines, additive bands/rays, product rays and ratio bands.
A ring ``r1^2 <= len^2 + max^2 <= r2^2`` and an XOR ``(len < a) XOR (max < b)`` are not in that
grammar.  REL-1 therefore false-commits a ring as an additive band and abstains on XOR.

This module extends the declared grammar with:

  * RING  — squared annular bands;
  * XOR   — exclusive disjunction of two half-plane tests.

The controller is the same active version space: joint probes, eliminate inconsistent candidates,
choose a splitting probe, commit only when every survivor agrees on the full probe certificate.
The prior COMPOSE/BOUND-7 tier is still retained when it is already consistent, so declared,
axis, union/intersection, head and f=0 behaviour is unchanged.
"""
from __future__ import annotations

import math

import numpy as np

from . import compositional_synth as C
from . import label_bound as L
from . import multi_axis as M
from . import multi_axis_v2 as M2
from . import observability_limit as O
from . import relational_synth as R1

MAX_LABELS = 50
LADDER_MAG = R1.LADDER_MAG

RING2 = (100, 196, 400, 784, 1600, 2304, 3136, 4096, 6400, 9216, 16384, 25600)
XTH = (12, 16, 20, 24, 32, 40, 48, 64, 80, 96, 128)


def _pred(c, l, v):
    kind, params = c["kind"], c["params"]
    if kind == "ring":
        return params[0] <= l * l + v * v <= params[1]
    if kind == "xor_half":
        return (l < params[0]) != (v < params[1])
    return R1._pred(kind, params, l, v)


def _candidate(kind, params):
    return {"kind": kind, "params": params}


def candidates():
    out = list(R1.CANDS)
    for i, lo in enumerate(RING2):
        for hi in RING2[i + 1:]:
            out.append(_candidate("ring", (lo, hi)))
    for a in XTH:
        for b in XTH:
            out.append(_candidate("xor_half", (a, b)))
    return out


CANDS = candidates()


def _extra_points():
    pts = set(R1.POOL)
    for t in RING2:
        for l in range(1, 201):
            q = t - l * l
            if q >= 1:
                v = math.isqrt(q)
                for e in (-1, 0, 1):
                    if v + e >= 1:
                        pts.add((l, v + e))
    for a in XTH:
        for b in XTH:
            for l in (max(1, a - 1), a, a + 1):
                for v in (max(1, b - 1), b, b + 1):
                    pts.add((l, v))
                # keep a high/low witness so the other half-plane is exercised
                for v in (16, 64):
                    pts.add((l, v))
            for v in (max(1, b - 1), b, b + 1):
                for l in (16, 64):
                    pts.add((l, v))
    return tuple(sorted(pts))


POOL = _extra_points()
PINDEX = {p: i for i, p in enumerate(POOL)}
INITIAL = R1.INITIAL + ((40, 40), (48, 48), (32, 64))


def _sig(c):
    kind, params = c["kind"], c["params"]
    return np.fromiter((1 if _pred(c, l, v) else 0 for l, v in POOL),
                       dtype=np.uint8, count=len(POOL))


SIG = np.stack([_sig(c) for c in CANDS])
_KEYS = {}
SIG_ID = np.array([_KEYS.setdefault(SIG[i].tobytes(), len(_KEYS))
                   for i in range(len(CANDS))], dtype=np.int64)


# --- families -----------------------------------------------------------------------

def _family(name, kind, pred, hidden, oracle=None):
    return O.Family(name, kind, pred, hidden, oracle_probe=oracle)


def _ring(lo, hi, name):
    def pred(x, lo=lo, hi=hi):
        l = len(x)
        v = max((abs(z) for z in x), default=0)
        return lo <= l * l + v * v <= hi

    def hid(rng, lo=lo, hi=hi):
        out = []
        for _ in range(12):
            while True:
                l = rng.randint(8, 80)
                v = rng.randint(8, 80)
                if lo <= l * l + v * v <= hi:
                    break
            out.append([rng.choice((-1, 1)) * v for _ in range(l)])
        return out
    return _family(name, "ring", pred, hid, [1] * 24)


def _xor(a, b, name):
    def pred(x, a=a, b=b):
        l = len(x)
        v = max((abs(z) for z in x), default=0)
        return (l < a) != (v < b)

    def hid(rng, a=a, b=b):
        out = []
        for _ in range(12):
            if rng.random() < 0.5:
                l = rng.randint(8, max(8, a - 1))
                v = rng.randint(b, b + 40)
            else:
                l = rng.randint(a, a + 80)
                v = rng.randint(1, max(1, b - 1))
            out.append([rng.choice((-1, 1)) * v for _ in range(l)])
        return out
    return _family(name, "xor", pred, hid, [1] * 24)


def families():
    return [
        _ring(400, 1600, "RING_20_40"),
        _ring(784, 3136, "RING_28_56"),
        _ring(1600, 6400, "RING_40_80"),
        _ring(2304, 9216, "RING_48_96"),
        _ring(4096, 16384, "RING_64_128"),
        _xor(20, 20, "XOR_20_20"),
        _xor(20, 32, "XOR_20_32"),
        _xor(32, 20, "XOR_32_20"),
    ]


def off_checker():
    """Out-of-grammar non-monotone control: a checkerboard of half-plane parity."""
    def pred(x):
        l = len(x)
        v = max((abs(z) for z in x), default=0)
        return ((l // 24) + (v // 24)) % 2 == 1

    def hid(rng):
        out = []
        for _ in range(12):
            while True:
                l = rng.randint(48, 96)
                v = rng.randint(48, 96)
                if ((l // 24) + (v // 24)) % 2 == 1:
                    break
            out.append([rng.choice((-1, 1)) * v for _ in range(l)])
        return out
    return _family("OFF_CHECKER", "off", pred, hid, None)


def coincident_wide():
    def pred(x):
        return len(x) > 200 or max((abs(z) for z in x), default=0) > 4096

    def hid(rng):
        return [[rng.choice((-1, 1)) * rng.randint(1, 9)
                 for _ in range(rng.randint(201, 240))] for _ in range(12)]
    return _family("COINCIDENT_WIDE", "none", pred, hid, None)


# --- controller ---------------------------------------------------------------------

def _obs(task, probes):
    return [(l, v, 1 if M._div(task, [v] * l) else 0) for l, v in probes]


def relational2(task, budget=MAX_LABELS):
    base = O.identify(task)
    labels, ops = base["labels"], base["ops"]
    if not base["identified"]:
        return False, False, labels, ops, "base_failed", None, None
    obs_idx, obs_y = [], []
    for l, v in INITIAL:
        obs_idx.append(PINDEX[(l, v)])
        obs_y.append(1 if M._div(task, [v] * l) else 0)
        labels += 1
        ops += 2
    alive = np.all(SIG[:, obs_idx] == np.array(obs_y, dtype=np.uint8), axis=1)
    asked = set(obs_idx)
    while labels < budget:
        idx = np.flatnonzero(alive)
        if len(idx) == 0:
            return False, False, labels, ops, "no_consistent_relation", None, None
        if len(set(SIG_ID[idx].tolist())) == 1:
            break
        ones = SIG[idx].sum(axis=0)
        tot = len(idx)
        score = np.minimum(ones, tot - ones)
        if asked:
            score[np.fromiter(asked, dtype=np.int64, count=len(asked))] = 0
        best = int(np.argmax(score))
        if score[best] == 0:
            break
        j = best
        l, v = POOL[j]
        y = 1 if M._div(task, [v] * l) else 0
        asked.add(j)
        obs_idx.append(j)
        obs_y.append(y)
        labels += 1
        ops += 2
        alive &= (SIG[:, j] == y)
    idx = np.flatnonzero(alive)
    if len(idx) == 0:
        return False, False, labels, ops, "no_consistent_relation", None, None
    if len(set(SIG_ID[idx].tolist())) != 1:
        return False, False, labels, ops, "ambiguous_relation", None, None
    c = CANDS[int(idx[0])]
    pred = lambda x, _c=c: _pred(_c, len(x), max((abs(z) for z in x), default=0))
    correct = all(pred(x) == (y - sum(x) == 1) for x, y in task["hidden"])
    return True, bool(correct), labels, ops, "relation_commit", c["kind"], c["params"]


def evaluate_rel2(task, dp_policy, patterns, true_axis=None, R=4, active=True):
    comp = C.evaluate_compose(task, dp_policy, patterns, true_axis=true_axis, R=R)
    cfn, extra_labels, extra_ops = R1._compose_program(task, comp)
    base_labels = comp["labels"] + extra_labels
    base_ops = comp["ops"] + extra_ops
    observed = _obs(task, INITIAL)
    if comp["identified"] and cfn is not None and all(
            cfn([v] * l) - sum([v] * l) == y for l, v, y in observed):
        out = dict(comp)
        out["labels"] = base_labels
        out["ops"] = base_ops + 2 * len(observed)
        out["status"] = "compose_consistent"
        out["relation"] = None
        out["relation_params"] = None
        return out
    if not any(y for _l, _v, y in observed):
        out = dict(comp)
        out["labels"] = base_labels
        out["ops"] = base_ops + 2 * len(observed)
        out["status"] = "compose_no_positive"
        out["relation"] = None
        out["relation_params"] = None
        return out
    rel = relational2(task, budget=MAX_LABELS if active else 0)
    identified, correct, rel_labels, rel_ops, status, kind, params = rel
    if identified:
        return {"identified": True, "correct": bool(correct), "false_commit": not correct,
                "abstained": False, "detected": True,
                "labels": base_labels + rel_labels, "ops": base_ops + rel_ops,
                "status": "relation_commit" if active else "relation_commit_fixed",
                "relation": kind, "relation_params": [str(z) for z in params],
                "composition": None}
    return {"identified": False, "correct": False, "false_commit": False, "abstained": True,
            "detected": False, "labels": base_labels + rel_labels,
            "ops": base_ops + rel_ops + 2 * len(observed),
            "status": status, "relation": None, "relation_params": None,
            "composition": None}
