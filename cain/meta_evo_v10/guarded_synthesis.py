"""RSI-EXT-1 — falsification seeding or minimality?  A controlled test of guarded synthesis.

The unsealed RSI-VALID-1 pilot reported 85/85 solve *conditional on the gate producing a
falsifying example*, and attributed the gain to falsification-seeded synthesis.  Its grammar is
`base(x) if max|x| <= theta else const`, selected by minimal `theta`, then base index, then
const index.  On the pilot's own family the minimal-theta prior alone may pick the truth, and
the pilot's conditional denominator excludes the tasks where the gate never fired.

This module isolates the mechanism:

  FSS              pilot behaviour: gate; on falsification synthesize from visible + falsifier;
                   if the gate does not fire, commit the base program
  FSS_UNCOND       same, but synthesize from visible when the gate does not fire (fair
                   unconditional estimand)
  BLIND_MIN        no gate: synthesize from visible with the minimal-theta prior
  WITHHELD         gate fires; the falsifier is withheld from synthesis (visible only)
  RANDOM_CONSISTENT  visible only, but candidates in a random order (random prior ablation)
  RANDOM_MIN       visible + 3 random pool labels, minimal-theta prior
  BASE             frozen CERT predecessor, no synthesis

Every candidate is checked against every constraint; `ops` charges one primitive application per
(candidate, example) pair, plus the base controller and the gate label.  The extremal probe bank
is a one-time declared object, reported separately and excluded from marginal ops (VALID-1
convention), but its construction cost is recorded.

Task families:
  GAP M in {3,5}       the pilot's family (max|x| <= M -> sum, else 0)
  GAP M in {6,8}       held-out thresholds
  LEN_GAP              sum if len(x) <= M else 0; outside the pilot grammar (boundary)
  COINCIDENT           truth == sum on every observable input, +1 on hidden (hard boundary)
"""
from __future__ import annotations

import random

from . import query_or_invent as D
from . import separating_certificate as S

DOMAIN = S.declared_domain()
SP = dict(D.BASE + D.INV)
UNION = D.BASE + D.INV

BASES = ("id:sum", "id:max", "id:last", "id:abs_max")
THETA = tuple(range(0, 65))
CONSTS = (0, 1, -1)


def max_abs(x):
    return max((abs(v) for v in x), default=0)


def guarded(base_name, theta, const):
    base = SP[base_name]

    def f(x):
        return base(x) if (not x or max_abs(x) <= theta) else const
    return f


def candidates():
    return [(b, t, c) for t in THETA for b in BASES for c in CONSTS]


def synthesize(data, rng=None):
    """First candidate in the declared order consistent with `data`.

    Order: theta ascending, base declaration order, const declaration order.  If `rng` is given,
    the candidate list is shuffled first (random-prior ablation).  Returns
    (program name, fn, candidate_evaluations, consistent_found).
    """
    cand = candidates()
    if rng is not None:
        rng.shuffle(cand)
    evals = 0
    for b, t, c in cand:
        f = guarded(b, t, c)
        evals += len(data)
        if all(D.safe(f, x) == y for x, y in data):
            return f"guard({b},max<={t},{c})", f, evals, True
    return None, None, evals, False


def ext_bank():
    """Extremal probe per declared program: max |f(x)| over the declared domain (VALID-1)."""
    bank = {}
    for name, f in UNION:
        best, bx = None, None
        for x in DOMAIN:
            v = D.safe(f, x)
            if v is None:
                continue
            key = (abs(v), len(x))
            if best is None or key > best:
                best, bx = key, list(x)
        bank[name] = bx
    return bank


BANK = ext_bank()
BANK_COST = len(UNION) * len(DOMAIN)


# --- task families -----------------------------------------------------------------

def build_gap(seed, M):
    """Exact pilot family: sum if max|x| <= M else 0."""
    rng = random.Random(f"valid1|gap|{M}|{seed}")

    def fn(x):
        return sum(x) if (not x or max_abs(x) <= M) else 0

    vis = [[rng.randint(-M, M) for _ in range(rng.randint(2, 14))] for _ in range(8)]
    hid = [[rng.randint(-9, 9) for _ in range(rng.randint(1, 14))] for _ in range(12)]
    pool = [[rng.randint(-9, 9) for _ in range(L)] for L in range(1, 18) for _ in range(5)]
    return {"kind": f"GAP{M}", "name": f"gap{M}", "M": M, "fn": fn,
            "visible": [(x, fn(x)) for x in vis], "hidden": [(x, fn(x)) for x in hid],
            "pool": pool, "check": pool[:20]}


def build_len_gap(seed, M):
    """sum if len(x) <= M else 0: expressible in the *features* but not the pilot grammar."""
    rng = random.Random(f"ext1|len|{M}|{seed}")

    def fn(x):
        return sum(x) if len(x) <= M else 0

    vis = [[rng.randint(-9, 9) for _ in range(rng.randint(1, M))] for _ in range(8)]
    hid = [[rng.randint(-9, 9) for _ in range(rng.randint(1, 14))] for _ in range(12)]
    pool = [[rng.randint(-9, 9) for _ in range(L)] for L in range(1, 18) for _ in range(5)]
    return {"kind": f"LEN{M}", "name": f"len{M}", "M": M, "fn": fn,
            "visible": [(x, fn(x)) for x in vis], "hidden": [(x, fn(x)) for x in hid],
            "pool": pool, "check": pool[:20]}


def build_coincident(seed):
    """Truth equals sum on every observable input and sum+1 on hidden (ADEQ-1 boundary)."""
    rng = random.Random(f"ext1|coincident|{seed}")
    vis = [[rng.randint(-9, 9) for _ in range(rng.randint(1, 12))] for _ in range(8)]
    hid = [[rng.randint(-9, 9) for _ in range(rng.randint(1, 12))] for _ in range(12)]
    pool = [[rng.randint(-9, 9) for _ in range(L)] for L in range(1, 18) for _ in range(5)]
    observable = {tuple(x) for x in [v for v, _ in [(x, None) for x in vis]]}
    observable |= {tuple(x) for x in pool}
    observable |= {tuple(x) for x in DOMAIN}

    def fn(x):
        return sum(x) if tuple(x) in observable else sum(x) + 1

    return {"kind": "COINCIDENT", "name": "coincident", "M": None, "fn": fn,
            "visible": [(x, fn(x)) for x in vis], "hidden": [(x, fn(x)) for x in hid],
            "pool": pool, "check": pool[:20], "observable": observable}


ARMS = ("BASE", "FSS", "FSS_UNCOND", "BLIND_MIN", "WITHHELD", "RANDOM_CONSISTENT",
        "RANDOM_MIN")


def evaluate(task, arm, seed=0, bank=None):
    if bank is None:
        bank = BANK
    b = S.evaluate(task, probe="CERT", budget=4, revision=4, seed=seed)
    ops = b["ops"]
    labels = b["labels"]
    probe_ops = b["probe_ops"]
    search_ops = b["search_ops"]
    expanded = b["expanded"]
    committed = b["committed"]
    identified = b["identified"]
    correct = b["correct"]
    false_commit = b["false_commit"]
    synth_ops = 0
    cand_evals = 0
    falsified = False
    gate_x = None
    mode = arm

    if arm == "BASE":
        return {"identified": identified, "correct": correct, "false_commit": false_commit,
                "labels": labels, "ops": ops, "probe_ops": probe_ops, "search_ops": search_ops,
                "synth_ops": 0, "candidate_evals": 0, "falsified": False,
                "gate_x": None, "expanded": expanded, "committed": committed,
                "arm": arm}

    # fixed gate: VALID-1 extremal probe for the committed program
    if identified:
        gate_x = bank.get(committed)
        if gate_x is not None:
            y = task["fn"](gate_x)
            ops += 2          # one program evaluation + one oracle label
            labels += 1
            falsified = D.safe(SP[committed], gate_x) != y

    data = list(task["visible"])
    do_synth = False
    if arm == "FSS":
        if identified and falsified:
            data.append((gate_x, task["fn"](gate_x)))
            do_synth = True
        elif not identified:
            mode = "ABSTAIN"
    elif arm == "FSS_UNCOND":
        if identified and falsified:
            data.append((gate_x, task["fn"](gate_x)))
        do_synth = True
    elif arm == "WITHHELD":
        do_synth = bool(identified and falsified)   # falsifier deliberately not appended
        if not identified:
            mode = "ABSTAIN"
    elif arm == "BLIND_MIN":
        do_synth = True
    elif arm == "RANDOM_CONSISTENT":
        do_synth = True
    elif arm == "RANDOM_MIN":
        rng = random.Random(f"randmin|{seed}|{task['kind']}|{task['name']}")
        for _ in range(3):
            x = task["pool"][rng.randrange(len(task["pool"]))]
            data.append((x, task["fn"](x)))
        ops += 3
        labels += 3
        do_synth = True

    if mode != "ABSTAIN" and do_synth:
        rng = None
        if arm == "RANDOM_CONSISTENT":
            rng = random.Random(f"rc|{seed}|{task['kind']}|{task['name']}")
        name, fn, cand_evals, found = synthesize(data, rng=rng)
        synth_ops += cand_evals
        ops += cand_evals
        if not found:
            identified = False
            correct = False
            false_commit = False
            committed = None
        else:
            committed = name
            identified = True
            correct = all(D.safe(fn, x) == y for x, y in task["hidden"])
            false_commit = not correct
    elif mode == "ABSTAIN":
        identified = False
        correct = False
        false_commit = False
        committed = None

    return {"identified": identified, "correct": correct, "false_commit": false_commit,
            "labels": labels, "ops": ops, "probe_ops": probe_ops, "search_ops": search_ops,
            "synth_ops": synth_ops, "candidate_evals": cand_evals, "falsified": falsified,
            "gate_x": gate_x, "expanded": expanded, "committed": committed, "arm": arm}
