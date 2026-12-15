"""RSI-REL-1 — relational divergence synthesis.

COMPOSE-1 represents a divergence as an axis-aligned rectangle (union/intersection of a length
band and a magnitude band).  A relational divergence is not axis-aligned: ``max|x| = len(x)+8``,
``a <= len+max <= b``, ``len*max > t``, or ``max/len`` in a ratio band.  The axis-separated ladders
cannot express these, so they are refused or silently false-committed.

This module adds a *declared relational grammar* and an active version-space controller:

  1. joint probes x = [v]*l, so both coordinates are observed;
  2. candidate relations are parameterized over the declared grammar;
  3. each probe removes every candidate inconsistent with the label;
  4. a probe is chosen to split the surviving candidates;
  5. commit only when every surviving candidate agrees on the full declared probe domain.

The controller never inspects the family label, the hidden set, or the predicate.  Every probe and
program evaluation is charged.
"""
from __future__ import annotations

from fractions import Fraction

import numpy as np

from . import compositional_synth as C
from . import label_bound as L
from . import multi_axis as M
from . import multi_axis_v2 as M2
from . import observability_limit as O

LADDER_MAG = (1, 3, 9, 27, 65, 81, 243, 729, 2187)
MAX_LABELS = 44

# --- declared relational grammar ----------------------------------------------------

DIFF_K = (-64, -32, -16, -8, -4, -2, 0, 2, 4, 8, 16, 32, 64)
DIFF_D = (1, 2, 4, 8, 16)
SUM_A = (1, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128)
SUM_B = (8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 200)
SUM_T = (8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192)
PROD_T = (32, 64, 128, 256, 384, 512, 768, 1024, 1536, 2048, 4096, 8192)
RATIOS = (Fraction(1, 4), Fraction(1, 3), Fraction(1, 2), Fraction(2, 3), Fraction(1),
          Fraction(3, 2), Fraction(2), Fraction(3), Fraction(4), Fraction(8))

# Declared probe lattice: a compact cover plus every candidate boundary point (+/-1), so a
# parameter off by one on the hidden support cannot survive the certificate.
_BASE_L = (1, 2, 4, 8, 12, 16, 20, 24, 32, 40, 48, 56, 64, 72, 80, 96, 112, 128,
           160, 200)
_BASE_V = (1, 2, 4, 8, 12, 16, 20, 24, 32, 40, 48, 56, 64, 72, 80, 96, 112, 128,
           160, 192, 224, 256, 320, 384, 512, 768, 1024, 1536, 2048)


def _pool_points():
    pts = {(l, v) for l in _BASE_L for v in _BASE_V}
    for l in _BASE_L:
        for k in DIFF_K:
            for d in DIFF_D:
                for e in (-d - 1, -d, d, d + 1):
                    v = l + k + e
                    if 1 <= v <= 4096:
                        pts.add((l, v))
        for a in SUM_A:
            for b in SUM_B:
                if a <= b:
                    for e in (-1, 0, 1):
                        for t in (a, b):
                            v = t - l + e
                            if 1 <= v <= 4096:
                                pts.add((l, v))
        for t in SUM_T:
            for e in (-1, 0, 1):
                v = t - l + e
                if 1 <= v <= 4096:
                    pts.add((l, v))
        for t in PROD_T:
            q = t // l
            for e in (0, 1, 2):
                v = q + e
                if 1 <= v <= 4096:
                    pts.add((l, v))
            if q >= 1:
                pts.add((l, q - 1))
        for r in RATIOS:
            for e in (-1, 0, 1):
                v = int(r * l) + e
                if 1 <= v <= 4096:
                    pts.add((l, v))
    return tuple(sorted(pts))


POOL = _pool_points()
PINDEX = {p: i for i, p in enumerate(POOL)}

INITIAL = (
    (1, 1), (8, 8), (16, 16), (32, 32), (64, 64), (128, 128),
    (16, 24), (32, 40), (64, 72),
    (16, 64), (64, 16), (8, 64), (64, 8), (32, 128), (128, 32),
    (8, 32), (32, 8), (96, 32), (32, 96), (64, 256), (200, 64),
)



def _pred(kind, params, l, v):
    if kind == "diff_line":
        return v == l + params[0]
    if kind == "diff_band":
        return abs(v - l - params[0]) <= params[1]
    if kind == "sum_band":
        return params[0] <= l + v <= params[1]
    if kind == "sum_gt":
        return l + v > params[0]
    if kind == "prod_gt":
        return l * v > params[0]
    if kind == "ratio_band":
        lo, hi = params
        return (v * lo.denominator >= lo.numerator * l
                and v * hi.denominator <= hi.numerator * l)
    if kind == "ratio_gt":
        return v * params[0].denominator > params[0].numerator * l
    raise ValueError(kind)


def _candidate(kind, params):
    return {"kind": kind, "params": params}


def candidates():
    out = []
    for k in DIFF_K:
        out.append(_candidate("diff_line", (k,)))
        for d in DIFF_D:
            out.append(_candidate("diff_band", (k, d)))
    for a in SUM_A:
        for b in SUM_B:
            if a <= b:
                out.append(_candidate("sum_band", (a, b)))
    for t in SUM_T:
        out.append(_candidate("sum_gt", (t,)))
    for t in PROD_T:
        out.append(_candidate("prod_gt", (t,)))
    for i, lo in enumerate(RATIOS):
        for hi in RATIOS[i:]:
            out.append(_candidate("ratio_band", (lo, hi)))
    for r in RATIOS:
        out.append(_candidate("ratio_gt", (r,)))
    return out


CANDS = candidates()


def _sig(c):
    kind, params = c["kind"], c["params"]
    return np.fromiter((1 if _pred(kind, params, l, v) else 0 for l, v in POOL),
                       dtype=np.uint8, count=len(POOL))


SIG = np.stack([_sig(c) for c in CANDS])
_SIG_KEYS = {}
SIG_ID = np.array([_SIG_KEYS.setdefault(SIG[i].tobytes(), len(_SIG_KEYS))
                   for i in range(len(CANDS))], dtype=np.int64)


# --- relational families ------------------------------------------------------------

def _family(name, kind, pred, hidden, oracle):
    return O.Family(name, kind, pred, hidden, oracle_probe=oracle)


def _diff_line(k, name):
    def pred(x, k=k):
        return len(x) + k == max((abs(v) for v in x), default=0)

    def hid(rng, k=k):
        return [[rng.choice((-1, 1)) * (l + k) for _ in range(l)]
                for l in (rng.randint(16, 56) for _ in range(12))]
    return _family(name, "relational", pred, hid, [1 + k] * 1 if 1 + k > 0 else [1])


def _diff_band(k, d, name):
    def pred(x, k=k, d=d):
        return abs(max((abs(v) for v in x), default=0) - len(x) - k) <= d

    def hid(rng, k=k, d=d):
        return [[rng.choice((-1, 1)) * (l + k + rng.randint(-d, d)) for _ in range(l)]
                for l in (rng.randint(16, 56) for _ in range(12))]
    return _family(name, "relational", pred, hid, [max(1, 16 + k)] * 16)


def _sum_band(a, b, name):
    def pred(x, a=a, b=b):
        return a <= len(x) + max((abs(v) for v in x), default=0) <= b

    def hid(rng, a=a, b=b):
        out = []
        for _ in range(12):
            l = rng.randint(max(1, a - 64), max(1, b - 1))
            lo = max(1, a - l)
            hi = max(lo, b - l)
            v = rng.randint(lo, hi)
            out.append([rng.choice((-1, 1)) * v for _ in range(l)])
        return out
    return _family(name, "relational", pred, hid, [1] * max(1, a // 8))


def _sum_gt(t, name):
    def pred(x, t=t):
        return len(x) + max((abs(v) for v in x), default=0) > t

    def hid(rng, t=t):
        out = []
        for _ in range(12):
            l = rng.randint(1, 24)
            v = rng.randint(max(1, t + 1 - l), t + 48)
            out.append([rng.choice((-1, 1)) * v for _ in range(l)])
        return out
    return _family(name, "relational", pred, hid, [1] * (t + 1))


def _prod_gt(t, name):
    def pred(x, t=t):
        return len(x) * max((abs(v) for v in x), default=0) > t

    def hid(rng, t=t):
        out = []
        for _ in range(12):
            l = rng.randint(8, 64)
            v = t // l + rng.randint(1, max(2, t // l + 2))
            out.append([rng.choice((-1, 1)) * v for _ in range(l)])
        return out
    return _family(name, "relational", pred, hid, [1] * (t // 8 + 1))


def _ratio_band(lo, hi, name):
    def pred(x, lo=lo, hi=hi):
        l = len(x)
        v = max((abs(v) for v in x), default=0)
        return lo * l <= v <= hi * l

    def hid(rng, lo=lo, hi=hi):
        out = []
        for _ in range(12):
            l = rng.randint(8, 32)
            v = rng.randint(max(1, int(lo * l)), max(1, int(hi * l)))
            out.append([rng.choice((-1, 1)) * v for _ in range(l)])
        return out
    return _family(name, "relational", pred, hid, [int(lo * 16)] * 16)


def _ratio_gt(r, name):
    def pred(x, r=r):
        return max((abs(v) for v in x), default=0) * r.denominator > r.numerator * len(x)

    def hid(rng, r=r):
        out = []
        for _ in range(12):
            l = rng.randint(4, 24)
            v = rng.randint(max(1, int(r * l) + 1), max(2, int(r * l) + 2 * l))
            out.append([rng.choice((-1, 1)) * v for _ in range(l)])
        return out
    return _family(name, "relational", pred, hid, [1] * 8)


def _coincident_wide():
    """f=0 control on the wide declared lattice: divergence only outside it."""
    def pred(x):
        return len(x) > 200 or max((abs(v) for v in x), default=0) > 4096

    def hid(rng):
        return [[rng.choice((-1, 1)) * rng.randint(1, 9) for _ in range(rng.randint(201, 240))]
                for _ in range(12)]
    return _family("COINCIDENT_WIDE", "none", pred, hid, None)


def _off_circle():
    """Out-of-grammar negative control: not an additive/product/ratio/line relation."""
    def pred(x):
        l = len(x)
        v = max((abs(v) for v in x), default=0)
        return l * l + v * v > 4000

    def hid(rng):
        out = []
        for _ in range(12):
            l = rng.randint(32, 64)
            v = rng.randint(32, 64)
            out.append([rng.choice((-1, 1)) * v for _ in range(l)])
        return out
    return _family("OFF_CIRCLE", "off", pred, hid, None)


def families():
    return [
        _diff_line(8, "DIFF_LINE_8"),
        _diff_band(8, 2, "DIFF_BAND_8_2"),
        _sum_band(40, 80, "SUM_BAND_40_80"),
        _sum_band(96, 160, "SUM_BAND_96_160"),
        _sum_gt(48, "SUM_GT_48"),
        _prod_gt(512, "PROD_GT_512"),
        _ratio_band(Fraction(2), Fraction(4), "RATIO_BAND_2_4"),
        _ratio_gt(Fraction(3), "RATIO_GT_3"),
        _coincident_wide(),
        _off_circle(),
    ]


# --- controller --------------------------------------------------------------------

def _cons(task, probes):
    return np.array([1 if M._div(task, [v] * l) else 0 for l, v in probes], dtype=np.uint8)


def relational(task, budget=MAX_LABELS):
    """Active version-space inference over the declared relational grammar.

    Returns (identified, correct, labels, ops, status, kind, params).
    """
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
        # if the surviving candidates are behaviourally identical on the declared pool, stop
        if len(set(SIG_ID[idx].tolist())) == 1:
            break
        # choose an unasked probe splitting the surviving candidates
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
    pred = lambda x, _c=c: _pred(_c["kind"], _c["params"],
                                 len(x), max((abs(v) for v in x), default=0))
    correct = all(pred(x) == (y - sum(x) == 1) for x, y in task["hidden"])
    return True, bool(correct), labels, ops, "relation_commit", c["kind"], c["params"]


def _compose_program(task, comp):
    """Reconstruct COMPOSE's committed predicate, charging any replay needed for declared synthesis.

    Returns (fn, extra_labels, extra_ops).  fn is a total predicate on the joint probe lattice.
    """
    status = comp.get("status")
    if status in ("union", "intersection"):
        a, b, c, d = comp["lo"], comp["hi"], comp["lo2"], comp["hi2"]
        if status == "union":
            return (lambda x: sum(x) + (1 if ((a <= len(x) <= b) or
                                               (c <= max((abs(v) for v in x), default=0) <= d)) else 0),
                    0, 0)
        return (lambda x: sum(x) + (1 if ((a <= len(x) <= b) and
                                           (c <= max((abs(v) for v in x), default=0) <= d)) else 0),
                0, 0)
    if status == "single":
        axis, a, b = comp["axis"], comp["lo"], comp["hi"]
        if axis == "len":
            return lambda x: sum(x) + (1 if a <= len(x) <= b else 0), 0, 0
        return (lambda x: sum(x) + (1 if a <= max((abs(v) for v in x), default=0) <= b else 0),
                0, 0)
    if status in ("no_witness", "cover_fallback"):
        return (lambda x: sum(x)), 0, 0
    if status == "declared_synth":
        synth = M2.evaluate(task, arm="MULTI", ladder_v=LADDER_MAG, bracket=True, edge_test=True)
        if synth["status"] == "commit_inferred":
            axis, a, b = synth["axis"], synth["lo"], synth["hi"]
            if axis == "len":
                fn = lambda x: sum(x) + (1 if a <= len(x) <= b else 0)
            else:
                fn = (lambda x: sum(x) + (1 if a <= max((abs(v) for v in x), default=0) <= b else 0))
            return fn, synth["labels"], synth["ops"]
        return None, synth["labels"], synth["ops"]
    return None, 0, 0


def _obs(task, probes):
    return [(l, v, 1 if M._div(task, [v] * l) else 0) for l, v in probes]


def evaluate_rel(task, dp_policy, patterns, true_axis=None, R=4, active=True):
    """Relational arm with a prior-tier consistency guard.

    The BOUND-7/COMPOSE tier is run first.  If its committed program is consistent with the
    independent joint probes, it is retained (so declared, union, intersection, head and f=0
    behaviour is unchanged).  Otherwise the relational version space is the only tier that can
    commit; if it is not unique, the arm abstains rather than trusting a wrong axis predicate.
    """
    comp = C.evaluate_compose(task, dp_policy, patterns, true_axis=true_axis, R=R)
    cfn, extra_labels, extra_ops = _compose_program(task, comp)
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
        # no positive evidence on the declared lattice: do not invent a relation for an f=0 or
        # head-only task; retain the prior tier's base behaviour (the COINCIDENT boundary).
        out = dict(comp)
        out["labels"] = base_labels
        out["ops"] = base_ops + 2 * len(observed)
        out["status"] = "compose_no_positive"
        out["relation"] = None
        out["relation_params"] = None
        return out
    rel = relational(task, budget=MAX_LABELS if active else 0)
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
