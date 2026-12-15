"""RSI-ABSTAIN-1 — version-space disagreement for calibrated abstention.

The program's synthesis stack commits to a single induced program whenever the visible
examples are consistent with it. When the visible data underdetermine the target (e.g. all
training lists are shorter than a length gate that fires at deployment), several structurally
different programs fit the visible data perfectly but diverge on inputs the system has not
seen. Committing to the simplest of them is a *silent* error: the system reports a solution
that fails hidden evaluation.

This module tests whether the system can detect that its induced program is underdetermined
and abstain instead of guessing, using only unlabeled probes (no extra labels).

Hypothesis space (104 programs):
  IDENTITY(red)            : red(x)                                   x 4 reducers
  LEN_SCALE(T,k,red)       : red(x) if len(x) < T else red([k*v])     x 5 T x 5 k x 4 reducers
This is the INV-1 primitive plus its ungated special case, so ambiguity is natural rather
than injected: every LEN_SCALE with T above the longest visible list is behaviourally
identical to IDENTITY on the visible data.

Task construction (per task):
  true program = LEN_SCALE(T*, k*, red*)
  AMBIGUOUS     visible lengths all < T*      -> the gate is never exercised
  IDENTIFIABLE  visible lengths span T*       -> the gate is exercised
  hidden_eval   lengths >= T*                 -> gate active on every example
  probes        unlabeled inputs over a wide length range (never labelled to the decider)

Arms:
  COMMIT_OCCAM   commit the simplest consistent program (IDENTITY preferred)
  COMMIT_VAL     commit the candidate best matching a labelled val split drawn from the SAME
                 short visible distribution (shows that more data of the same kind cannot
                 resolve the ambiguity)
  ABSTAIN        abstain iff the consistent set has >1 behaviour on the unlabeled probes
  ABSTAIN_SYN    abstain iff >1 syntactically distinct consistent candidate
  QUERY_1        diagnostic: for abstained tasks, reveal one label at the most-disagreeing
                 probe and recompute; measures the value of one longer labelled example
  ORACLE         the true program (upper bound)

The system never reads hidden_eval for fitting, committing or abstaining.
"""
from __future__ import annotations

import itertools
import random

REDUCERS = {
    "sum": lambda v: sum(v),
    "max": lambda v: max(v) if v else 0,
    "last": lambda v: v[-1] if v else 0,
    "abs_max": lambda v: max((abs(z) for z in v), default=0),
}
TS = (6, 8, 10, 12, 16)
KS = (-3, -2, -1, 2, 3)


def identity(red):
    return lambda x, _r=REDUCERS[red]: _r(list(x))


def len_scale(T, k, red):
    def f(x, _T=T, _k=k, _r=REDUCERS[red]):
        if len(x) < _T:
            return _r(list(x))
        return _r([_k * v for v in x])
    return f


# hypothesis space: (name, fn, description_length)
def build_space():
    space = []
    for red in REDUCERS:
        space.append((f"id:{red}", identity(red), 1))
    for T, k, red in itertools.product(TS, KS, REDUCERS):
        space.append((f"ls:{T}:{k}:{red}", len_scale(T, k, red), 3))
    return space


SPACE = build_space()


def true_program(T, k, red):
    return len_scale(T, k, red)


def safe(fn, x):
    try:
        return fn(list(x))
    except Exception:
        return None


def gen_inputs(rng, n, lo, hi):
    return [[rng.randint(-9, 9) for _ in range(rng.randint(lo, hi))] for _ in range(n)]


def build_task(T, k, red, seed, ambiguous):
    rng = random.Random(f"abstain|{T}|{k}|{red}|{seed}|{int(ambiguous)}")
    fn = true_program(T, k, red)
    if ambiguous:
        vis = gen_inputs(rng, 9, 2, max(2, T - 2))
        adv = gen_inputs(rng, 3, 2, max(2, T - 2))
    else:
        vis = gen_inputs(rng, 5, 2, max(2, T - 2)) + gen_inputs(rng, 4, T, T + 5)
        adv = gen_inputs(rng, 3, T - 1, T + 3)
    val = gen_inputs(rng, 3, 2, max(2, T - 2))          # same short distribution
    hid = gen_inputs(rng, 8, T, T + 6)
    probes = [[rng.randint(-9, 9) for _ in range(L)] for L in range(1, 2 * T + 7)]
    labelled = [(x, fn(x)) for x in vis]
    return {"T": T, "k": k, "red": red, "ambiguous": bool(ambiguous),
            "visible": labelled, "adv": [(x, fn(x)) for x in adv],
            "val": [(x, fn(x)) for x in val],
            "hidden": [(x, fn(x)) for x in hid], "probes": probes, "true": fn}


def build_task_q(T, k, red, seed, ambiguous):
    """Task variant for the active-query study: a larger query pool and a disjoint check set."""
    rng = random.Random(f"abstainq|{T}|{k}|{red}|{seed}|{int(ambiguous)}")
    fn = true_program(T, k, red)
    if ambiguous:
        vis = gen_inputs(rng, 9, 2, max(2, T - 2))
        adv = gen_inputs(rng, 3, 2, max(2, T - 2))
    else:
        vis = gen_inputs(rng, 5, 2, max(2, T - 2)) + gen_inputs(rng, 4, T, T + 5)
        adv = gen_inputs(rng, 3, T - 1, T + 3)
    val = gen_inputs(rng, 3, 2, max(2, T - 2))
    hid = gen_inputs(rng, 8, T, T + 6)
    lengths = list(range(1, 2 * T + 7))
    pool = [[rng.randint(-9, 9) for _ in range(L)] for L in lengths for _ in range(3)]
    check = [[rng.randint(-9, 9) for _ in range(L)] for L in lengths for _ in range(4)]
    return {"T": T, "k": k, "red": red, "ambiguous": bool(ambiguous),
            "visible": [(x, fn(x)) for x in vis], "adv": [(x, fn(x)) for x in adv],
            "val": [(x, fn(x)) for x in val], "hidden": [(x, fn(x)) for x in hid],
            "probes": pool, "check": check, "true": fn}


def fit_version_space(task):
    """Programs consistent with every visible example. Charges primitive applications."""
    data = task["visible"] + task["adv"]
    consistent = []
    ops = 0
    for name, fn, dl in SPACE:
        ok = True
        for x, y in data:
            ops += 1
            if safe(fn, x) != y:
                ok = False
                break
        if ok:
            consistent.append((name, fn, dl))
    return consistent, ops


def behaviours(progs, probes):
    """Tuple of behaviour signatures over the unlabeled probes; charges evaluations."""
    sigs = {}
    ops = 0
    for name, fn, dl in progs:
        sig = []
        for x in probes:
            ops += 1
            sig.append(safe(fn, x))
        sigs.setdefault(tuple(map(str, sig)), []).append(name)
    return sigs, ops


def commit_occam(progs):
    return min(progs, key=lambda p: (p[2], p[0])) if progs else None


def commit_val(task, progs):
    """Best match on a labelled val split from the same short distribution; Occam tie-break."""
    if not progs:
        return None
    def score(p):
        acc = sum(1 for x, y in task["val"] if safe(p[1], x) == y) / max(1, len(task["val"]))
        return (acc, -p[2], p[0])
    return max(progs, key=score)


def commit_majority(progs, probes):
    """Modal behaviour across consistent programs (a disagreement-driven *selection* rule)."""
    if not progs:
        return None
    counts = {}
    rep = {}
    for p in progs:
        sig = tuple(str(safe(p[1], x)) for x in probes)
        counts[sig] = counts.get(sig, 0) + 1
        rep.setdefault(sig, p)
    best = max(counts, key=lambda s: (counts[s], -rep[s][2], rep[s][0]))
    return rep[best]


# ----------------------------------------------------------------- active disambiguation
def pick_query(progs, pool, strategy, rng):
    """Choose one input from `pool` according to an information strategy."""
    if strategy == "random":
        return rng.randrange(len(pool))
    best_i, best_key = 0, None
    for i, x in enumerate(pool):
        vals = {}
        for p in progs:
            vals.setdefault(str(safe(p[1], x)), []).append(p)
        if strategy == "max_distinct":
            key = (len(vals), -max(len(v) for v in vals.values()))
        elif strategy == "split_entropy":
            key = (-max(len(v) for v in vals.values()), len(vals))
        elif strategy == "pairwise":
            sizes = [len(v) for v in vals.values()]
            seps = sum(sizes[a] * sizes[b] for a in range(len(sizes)) for b in range(a + 1, len(sizes)))
            key = (seps, len(vals))
        else:
            key = (len(vals),)
        if best_key is None or key > best_key:
            best_i, best_key = i, key
    return best_i


def active_identify(task, strategy, budget=5, seed=0):
    """Query labels at self-chosen inputs until the version space is behaviourally identified
    on a held-out probe set, or the budget runs out. No hidden_eval is read."""
    rng = random.Random(f"active|{strategy}|{seed}|{task['T']}|{task['k']}|{task['red']}")
    consistent, fit_ops = fit_version_space(task)
    check = task["check"]
    ops = fit_ops
    nq = 0
    history = []

    def n_classes(progs):
        return len({tuple(str(safe(p[1], x)) for x in check) for p in progs})

    while nq < budget and n_classes(consistent) > 1:
        i = pick_query(consistent, task["probes"], strategy, rng)
        x = task["probes"][i]
        # tie-break by least-queried input
        tries = 0
        while str(i) in history and tries < len(task["probes"]):
            i = (i + 1) % len(task["probes"])
            x = task["probes"][i]
            tries += 1
        history.append(str(i))
        y = task["true"](x)
        ops += len(consistent) + 1
        consistent = [p for p in consistent if safe(p[1], x) == y]
        nq += 1
        if not consistent:
            break
    identified = bool(consistent) and n_classes(consistent) == 1
    correct = bool(consistent and all(safe(consistent[0][1], x) == y for x, y in task["hidden"]))
    return {"identified": identified, "queries": nq, "correct": correct, "ops": ops,
            "n_classes": n_classes(consistent) if consistent else 0,
            "remaining": len(consistent)}


def evaluate_task(task):
    true = task["true"]
    consistent, fit_ops = fit_version_space(task)
    sigs, probe_ops = behaviours(consistent, task["probes"])
    occam = commit_occam(consistent)
    valpick = commit_val(task, consistent)
    out = {"T": task["T"], "k": task["k"], "red": task["red"],
           "ambiguous": task["ambiguous"], "n_consistent": len(consistent),
           "n_behaviours": len(sigs),
           "fit_ops": fit_ops, "probe_ops": probe_ops}
    arms = {}
    if occam:
        arms["COMMIT_OCCAM"] = (True, all(safe(occam[1], x) == y for x, y in task["hidden"]))
    else:
        arms["COMMIT_OCCAM"] = (False, False)
    if valpick:
        arms["COMMIT_VAL"] = (True, all(safe(valpick[1], x) == y for x, y in task["hidden"]))
    else:
        arms["COMMIT_VAL"] = (False, False)
    # abstain: commit only if one behaviour
    if len(sigs) == 1 and consistent:
        rep = consistent[0]
        arms["ABSTAIN"] = (True, all(safe(rep[1], x) == y for x, y in task["hidden"]))
    else:
        arms["ABSTAIN"] = (False, False)
    if len(consistent) == 1:
        rep = consistent[0]
        arms["ABSTAIN_SYN"] = (True, all(safe(rep[1], x) == y for x, y in task["hidden"]))
    else:
        arms["ABSTAIN_SYN"] = (False, False)
    maj = commit_majority(consistent, task["probes"])
    if maj:
        arms["MAJORITY"] = (True, all(safe(maj[1], x) == y for x, y in task["hidden"]))
    else:
        arms["MAJORITY"] = (False, False)
    # QUERY_1: if abstaining, reveal one label at the most-disagreeing probe
    query_resolved = False
    query_ops = 0
    if len(sigs) > 1 and consistent:
        # pick the probe maximising the number of distinct behaviours
        best, bestn = None, -1
        for i, x in enumerate(task["probes"]):
            vals = {safe(p[1], x) for p in consistent}
            if len(vals) > bestn:
                best, bestn = i, len(vals)
        x = task["probes"][best]
        y = true(x)
        nxt = [p for p in consistent if safe(p[1], x) == y]
        query_ops = len(consistent)
        query_resolved = len(nxt) == 1
        if nxt:
            rep = nxt[0]
            arms["QUERY_1"] = (True, all(safe(rep[1], z) == y for z, y in task["hidden"]))
        else:
            arms["QUERY_1"] = (False, False)
    else:
        arms["QUERY_1"] = arms["ABSTAIN"]
    arms["ORACLE"] = (True, all(true(z) == y for z, y in task["hidden"]))
    out["arms"] = arms
    out["query_resolved"] = query_resolved
    out["query_ops"] = query_ops
    return out
