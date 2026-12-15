"""RSI-OBS-1 — observability of class error: support mass, probe design, and the f=0 limit.

Motivation
----------
RSI-VALID-1/CRITIC-1/ADEQ-1 established that a post-singleton falsification probe repairs the
coverage masquerade.  ADEQ-1 then showed a hidden-only coincident truth defeats every arm.  The
open question is quantitative, not binary:

    If the truth differs from the committed program on a fraction f of the declared observation
    space, how many labels are needed to detect it, and when does a designed probe beat random
    sampling?

This module makes f an experimental variable.  The truth is ``sum(x)`` on the head of the
declared space and ``sum(x)+1`` on a divergence set of measured support mass f:

  TAIL_LEN_L     divergence = len(x) > L          (a length tail)
  TAIL_MAG_M     divergence = max|x| > M          (a magnitude tail)
  BAND_LEN_a_b   divergence = a <= len(x) <= b    (an interior band; not extremal)
  COINCIDENT     divergence = x outside the declared space entirely (f = 0)
  HEAD_ONLY      no divergence (false-alarm control)

Predictions:
  * a uniform random gate with r labels detects with probability 1 - (1-f)^r;
  * a hypothesis-indexed extremal probe (max |sum|) detects any nonempty tail in one label;
  * the same extremal probe fails on an interior band (design alignment matters);
  * at f = 0 every observable gate fails (the coincident boundary).

The gate is not allowed to read hidden data, the divergence predicate, or the family label.  It
only receives the declared domain.  Every fit, certificate check, probe evaluation and label is
charged.

Honest scope: the truth family is constructed and the divergence axes are declared.  The result
is a measured observability law and an alignment boundary, not a natural-task benchmark.
"""
from __future__ import annotations

import random

from . import query_or_invent as D
from . import separating_certificate as S

BASE = D.BASE
UNION = S.UNION
STATUS = "AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"


# --- declared observation space -----------------------------------------------------

_DOMAIN = None
_DOMAIN_SET = None


def build_domain():
    """Finite declared space: lengths 1..256 x 5 patterns, plus magnitude ladders.

    The declaration is fixed before any task is generated.  It is deliberately wider than the
    CERT domain so that a tail or an interior band can be placed at a measured support mass.
    """
    global _DOMAIN, _DOMAIN_SET
    if _DOMAIN is not None:
        return _DOMAIN
    out, seen = [], set()

    def add(p):
        t = tuple(p)
        if t not in seen:
            seen.add(t)
            out.append(list(p))

    for n in range(1, 129):
        add([i + 1 for i in range(n)])
        add([-(i + 1) for i in range(n)])
        add([1] * n)
        add([(-1) ** i * (i + 1) for i in range(n)])
        add([((i * 7) % 19) - 9 for i in range(n)])
    for m in (1, 2, 3, 5, 9, 17, 33, 65, 129, 257, 513, 1025, 2049):
        for n in (1, 2, 4, 8, 16, 32, 64, 128):
            add([m] * n)
    _DOMAIN = out
    _DOMAIN_SET = seen
    return _DOMAIN


def domain_set():
    build_domain()
    return _DOMAIN_SET


# --- families -----------------------------------------------------------------------

class Family:
    def __init__(self, name, axis, predicate, hidden_gen, oracle_probe=None):
        self.name = name
        self.axis = axis
        self.predicate = predicate
        self.hidden_gen = hidden_gen
        self.oracle_probe = oracle_probe

    @property
    def f(self):
        d = build_domain()
        return sum(1 for x in d if self.predicate(x)) / len(d)


def _tail_len(L):
    return Family(f"TAIL_LEN_{L}", "len", lambda x, L=L: len(x) > L,
                  lambda rng, L=L: [[rng.randint(-3, 3) for _ in range(rng.randint(L + 1, min(L + 16, 128)))]
                                    for _ in range(12)],
                  oracle_probe=[1] * (L + 1))


def _tail_mag(M):
    return Family(f"TAIL_MAG_{M}", "mag",
                  lambda x, M=M: max((abs(v) for v in x), default=0) > M,
                  lambda rng, M=M: [[rng.choice((-1, 1)) * rng.randint(M + 1, min(2 * M, 2049))
                                     for _ in range(rng.randint(1, 16))] for _ in range(12)],
                  oracle_probe=[M + 1])


def _band(a, b):
    return Family(f"BAND_LEN_{a}_{b}", "band", lambda x, a=a, b=b: a <= len(x) <= b,
                  lambda rng, a=a, b=b: [[rng.randint(-3, 3) for _ in range(rng.randint(a, b))]
                                         for _ in range(12)],
                  oracle_probe=[1] * a)


def _coincident():
    dset = domain_set()
    return Family("COINCIDENT", "none",
                  lambda x, ds=dset: tuple(x) not in ds,
                  lambda rng: [[rng.randint(-9, 9) for _ in range(rng.randint(129, 192))]
                               for _ in range(12)],
                  oracle_probe=None)


def _head_only():
    return Family("HEAD_ONLY", "none", lambda x: False,
                  lambda rng: [[rng.randint(-9, 9) for _ in range(rng.randint(12, 16))]
                               for _ in range(12)],
                  oracle_probe=None)


def families():
    fams = [
        _tail_len(40), _tail_len(64), _tail_len(96), _tail_len(120), _tail_len(126),
        _tail_mag(9), _tail_mag(65), _tail_mag(513), _tail_mag(1025),
        _band(40, 56), _band(80, 96), _band(110, 124),
        _coincident(), _head_only(),
    ]
    return fams


FAMILIES = None


def get_families():
    global FAMILIES
    if FAMILIES is None:
        FAMILIES = families()
    return FAMILIES


# --- tasks --------------------------------------------------------------------------

def build_task(fam, seed):
    rng = random.Random(f"obs1|{fam.name}|{seed}")
    vis = D.gen(rng, 8, 12, 16)                     # lengths >= 12: id:sum is the base singleton
    pool = [[rng.randint(-3, 3) for _ in range(rng.randint(1, 8))] for _ in range(20)]
    check = [[rng.randint(-3, 3) for _ in range(rng.randint(1, 8))] for _ in range(20)]
    hid = fam.hidden_gen(rng)
    if fam.name == "COINCIDENT":
        obs = set(domain_set()) | {tuple(x) for x in vis + pool + check}

        def fn(x, obs=obs):
            return sum(x) + (1 if tuple(x) not in obs else 0)
    else:
        pred = fam.predicate

        def fn(x, pred=pred):
            return sum(x) + (1 if pred(x) else 0)

    return {"kind": fam.name, "axis": fam.axis, "f": fam.f, "name": "sum+1[divergent]",
            "task_seed": seed,
            "fn": fn, "visible": [(x, fn(x)) for x in vis], "hidden": [(x, fn(x)) for x in hid],
            "pool": pool, "check": check, "oracle_probe": fam.oracle_probe}


# --- controller and gates -----------------------------------------------------------

_EXTREMAL = None
_HEAD8 = None


def extremal_probe():
    """One designed probe: the declared input maximising |id:sum| (ties: longer)."""
    global _EXTREMAL
    if _EXTREMAL is None:
        best = None
        for x in build_domain():
            key = (abs(sum(x)), len(x))
            if best is None or key > best[0]:
                best = (key, list(x))
        _EXTREMAL = best[1]
    return _EXTREMAL


def head_probes():
    """Eight designed but misaligned probes: stay in the visible support."""
    global _HEAD8
    if _HEAD8 is None:
        cand = [x for x in build_domain()
                if len(x) <= 8 and max((abs(v) for v in x), default=0) <= 3]
        step = max(1, len(cand) // 8)
        _HEAD8 = [list(cand[i]) for i in range(0, min(len(cand), step * 8), step)][:8]
    return _HEAD8


def identify(task, budget=4, revision=4):
    """CERT_RETAIN identification: refit on all labels, expand only if the class is empty."""
    data = list(task["visible"])
    space = list(BASE)
    ops = 0
    labels = 0
    expanded = False

    def refit(sp):
        nonlocal ops
        m = D.fit(sp, data)
        ops += len(sp) * len(data)
        return m

    def ncls(sp, members, check):
        nonlocal ops
        cost = len(members) * len(check)
        ops += cost
        return D.n_classes(sp, members, check), cost

    members = refit(space)
    check = S.certificate_inputs(space, build_domain())
    if not members:
        space = list(UNION)
        expanded = True
        members = refit(space)
        check = S.certificate_inputs(space, build_domain())
    cur_budget = budget + (revision if expanded else 0)
    hist = []
    while labels < cur_budget:
        n, cost = ncls(space, members, check)
        if n == 1:
            break
        if not members:
            if not expanded:
                space = list(UNION)
                expanded = True
                members = refit(space)
                check = S.certificate_inputs(space, build_domain())
                cur_budget = labels + revision
                continue
            break
        j = D.elim_choose(space, members, check, task["pool"], random.Random(f"obs1|q|{labels}|{task['kind']}"))
        design = len(members) * len(task["pool"])
        ops += design
        t = 0
        while str(j) in hist and t < len(task["pool"]):
            j = (j + 1) % len(task["pool"])
            t += 1
        hist.append(str(j))
        x = task["pool"][j]
        y = task["fn"](x)
        ops += len(members) + 1
        labels += 1
        data.append((x, y))
        members = [m for m in members if D.safe(space[m][1], x) == y]
    n, cost = ncls(space, members, check)
    identified = bool(members) and n == 1
    return {"space": space, "members": members, "data": data, "labels": labels, "ops": ops,
            "identified": identified,
            "committed": space[members[0]][0] if identified else None}


def _gate_inputs(arm, task, seed):
    rng = random.Random(f"obs1|{arm}|{task['task_seed']}")
    dom = build_domain()
    if arm == "BASE":
        return []
    if arm == "EXT1":
        return [extremal_probe()]
    if arm == "EXT8":
        out = [extremal_probe()]
        seen = {tuple(out[0])}
        while len(out) < 8:
            x = dom[rng.randrange(len(dom))]
            if tuple(x) not in seen:
                seen.add(tuple(x))
                out.append(list(x))
        return out
    if arm == "HEAD8":
        return [list(x) for x in head_probes()]
    if arm == "ORACLE1":
        return [list(task["oracle_probe"])] if task["oracle_probe"] is not None else []
    if arm in ("R1", "R8"):
        r = 1 if arm == "R1" else 8
        out, seen = [], set()
        while len(out) < r:
            x = dom[rng.randrange(len(dom))]
            if tuple(x) not in seen:
                seen.add(tuple(x))
                out.append(list(x))
        return out
    raise ValueError(arm)


ARMS = ("BASE", "R1", "R8", "EXT1", "EXT8", "HEAD8", "ORACLE1")


def evaluate(task, arm, seed):
    base = identify(task)
    space = list(base["space"])
    members = list(base["members"])
    data = list(base["data"])
    labels = base["labels"]
    ops = base["ops"]
    identified = base["identified"]
    detected = False
    probe_used = None

    if identified:
        committed = space[members[0]]
        for x in _gate_inputs(arm, task, seed):
            y = task["fn"](x)
            ops += 2                     # one committed-program eval + one oracle label
            labels += 1
            data.append((x, y))
            if D.safe(committed[1], x) != y:
                detected = True
                probe_used = x
                break
        if detected:
            # reject the class, refit on every observation; commit only a singleton
            space = list(UNION)
            members = D.fit(space, data)
            ops += len(space) * len(data)
            check = S.certificate_inputs(space, build_domain())
            n = D.n_classes(space, members, check)
            ops += len(members) * len(check)
            identified = bool(members) and n == 1
    correct = bool(identified and all(
        D.safe(space[members[0]][1], x) == y for x, y in task["hidden"]))
    return {
        "identified": bool(identified),
        "correct": bool(correct),
        "false_commit": bool(identified and not correct),
        "abstained": bool(not identified),
        "detected": bool(detected),
        "probe_used": probe_used,
        "labels": labels,
        "ops": ops,
        "n_members": len(members),
        "committed": space[members[0]][0] if identified else None,
    }
