"""RSI-BUDGET-3 — the version space must be measured in the query space, not a probe sample.

BUDGET-2 measured identification with behaviour signatures on a full *check* set of 88
unlabelled inputs, and derived the budget from the number of check-signature classes `C0`.
Its report flagged one untested link: a deployment has few probes, so `C0` would be estimated
from a small sample. The dev probe for this study found a stronger problem than the one flagged:

  * at m = 8 probes the check criterion declares identification while the remaining candidates
    are still distinguishable by an available *query* on 92 % of S2 tasks;
  * yet BUDGET-2's reported post-identification error stayed at ~0 because the confirmation
    hidden set has only 8 examples, so the test had almost no power to see it.

The criterion and the budget are therefore computed in the wrong space. Two candidates can be
*probe-equivalent* (agree on the sampled inputs) while remaining *query-distinguishable* (some
available query separates them). Identifying on probe equivalence is unsound: the agent stops
while it could still learn.

This module implements the alternative and tests it.

Mechanisms
----------
class ids
    `cid[m] = tuple(pred[m])`   pool-relative behaviour class (row of the prediction matrix)
    `kid[m] = tuple(sig[m])`    check-signature class (BUDGET-2)
pool closure
    stop when all consistent candidates share one `cid` — no available query separates them.
    This is the strongest epistemic state reachable through the declared query interface, and it
    uses no probe set at all: the prediction matrix is already computed for elimination.
budgets
    hybrid   : ceil(log2 C0)+1 if C0<=16 else ceil(e_myopic)+1        (BUDGET-2 rule)
    log      : ceil(log2 C0)+1                                        (halving bound, guaranteed)
    unbounded: len(pool)                                              (criterion-only control)

Arms (all on the same tasks, paired)
    CHECK_FULL_HYB   BUDGET-2 exactly (baseline)
    CHECK_M8_HYB     8 probes instead of 88            (deployment-realistic starvation)
    CHECK_M32_HYB    32 probes                         (dose response)
    CHECK_FULL_UNB   check criterion, no budget        (criterion isolated from budget)
    CHECK_M8_UNB     check criterion on 8 probes, no budget
    POOL_HYB         pool closure, hybrid budget
    POOL_LOG         pool closure, halving bound
    POOL_UNB         pool closure, no budget
    BOTH_FULL_HYB    stop only if pool-closed AND check-closed  (conservative control)

Every primitive application is charged: fit, prediction matrix, check/probe signatures, each
query label, and each hidden verification input.
"""
from __future__ import annotations

import math
import random

from cain.meta_evo_v10 import adaptive_budget as AB

SPACES = AB.SPACES
build_q = AB.build_q
safe = AB.safe
fit = AB.fit

SMALL_C0 = 16


def extended_hidden(task, n, seed):
    """Same distribution as `abstainq` hidden draws, independent stream, n >= 8 samples.

    Returns (input, label) pairs, matching the `hidden` field of a task.
    """
    if n <= len(task["hidden"]):
        return list(task["hidden"][:n])
    T = task["T"]
    rng = random.Random(f"probe3h|{T}|{task['k']}|{task['red']}|{seed}")
    extra = [[rng.randint(-9, 9) for _ in range(rng.randint(T, T + 6))]
             for _ in range(n - len(task["hidden"]))]
    return list(task["hidden"]) + [(x, task["true"](x)) for x in extra]


def log_margin(c0):
    return (math.ceil(math.log2(c0)) if c0 > 1 else 0) + 1


def hybrid_budget(c0, e_myopic):
    if c0 <= 1:
        return 0
    if c0 <= SMALL_C0:
        return log_margin(c0)
    return math.ceil(max(0.0, e_myopic)) + 1


def prepare(sp, task):
    """Consistent candidates + full prediction matrix.  Charges fit and the matrix scan."""
    members = fit(sp, task)
    ops = len(sp) * len(task["visible"])
    pred = {i: [safe(sp[i][1], x) for x in task["pool"]] for i in members}
    ops += len(members) * len(task["pool"])
    return members, pred, ops


def cid_of(pred, members, idx=None):
    if idx is None:
        return {m: tuple(pred[m]) for m in members}
    return {m: tuple(pred[m][j] for j in idx) for m in members}


def kid_of(sp, members, probes):
    """Check-signature classes on `probes`.  Charges len(members)*len(probes)."""
    sig = {m: tuple(str(safe(sp[m][1], x)) for x in probes) for m in members}
    return sig, {m: sig[m] for m in members}, len(members) * len(probes)


def n_classes(ids, members):
    return len({ids[m] for m in members})


def greedy_choose(members, pred, ids, asked, pool_idx):
    """Query that maximises guaranteed-eliminated class mass; ties broken by more parts."""
    best_j, best_key = None, None
    n = len(members)
    for j in pool_idx:
        if str(j) in asked:
            continue
        groups = {}
        for m in members:
            groups.setdefault(pred[m][j], []).append(m)
        parts = list(groups.values())
        if len(parts) < 2:
            continue
        sing = sum((len(p) / n) * (1.0 if n_classes(ids, p) == 1 else 0.0) for p in parts)
        key = (sing, -len(parts))
        if best_key is None or key > best_key:
            best_j, best_key = j, key
    return best_j


def e_myopic(members, pred, ids, pool_idx):
    """Expected remaining queries after the greedy elimination query (same rule as BUDGET-2)."""
    best = None
    n = len(members)
    for j in pool_idx:
        parts = {}
        for m in members:
            parts.setdefault(pred[m][j], []).append(m)
        ps = list(parts.values())
        if len(ps) < 2:
            continue
        sing = sum((len(p) / n) * (1.0 if n_classes(ids, p) == 1 else 0.0) for p in ps)
        rem = sum((len(p) / n) * math.log2(max(1, n_classes(ids, p))) for p in ps)
        key = (sing, -rem)
        if best is None or key > best[0]:
            best = (key, 1.0 + rem)
    return best[1] if best else 0.0


def closed(kind, members, cid, kid):
    if not members:
        return False
    if kind == "pool":
        return n_classes(cid, members) == 1
    if kind == "check":
        return n_classes(kid, members) == 1
    if kind == "both":
        return n_classes(cid, members) == 1 and n_classes(kid, members) == 1
    raise ValueError(kind)


def run_arm(sp, task, members, pred, cid, kid, kind, planned, n_hidden, pool_idx,
            verify=True):
    """Elimination with the given stopping criterion and query budget.  Fully charged."""
    ops = 0
    mm, asked, nq = list(members), set(), 0
    while nq < planned and mm and not closed(kind, mm, cid, kid):
        j = greedy_choose(mm, pred, cid, asked, pool_idx)
        if j is None:
            break
        asked.add(str(j))
        y = task["true"](task["pool"][j])
        ops += len(mm) + 1
        mm = [x for x in mm if pred[x][j] == y]
        nq += 1
    ident = bool(mm) and closed(kind, mm, cid, kid)
    pool_closed = bool(mm) and n_classes(cid, mm) == 1
    correct = False
    if ident and verify:
        w = mm[0]
        hits = sum(1 for x, y in n_hidden if safe(sp[w][1], x) == y)
        ops += len(n_hidden)
        correct = hits == len(n_hidden)
    return {"ident": ident, "correct": correct, "premature": bool(ident and not pool_closed),
            "queries": nq, "planned": planned, "n_consistent": len(mm), "ops": ops,
            "member": mm[0] if ident else None}


def needed_queries(sp, task, members, pred, cid, kid, kind, pool_idx):
    """Queries the greedy criterion needs with an unbounded budget (also charged)."""
    r = run_arm(sp, task, members, pred, cid, kid, kind, planned=len(pool_idx) + 1,
                n_hidden=task["hidden"], pool_idx=pool_idx, verify=False)
    return r["queries"], r["ident"]


def budget_for(rule, members, pred, ids, pool_idx):
    c0 = n_classes(ids, members)
    e = e_myopic(members, pred, ids, pool_idx)
    if rule == "hybrid":
        return hybrid_budget(c0, e), c0, e
    if rule == "log":
        return log_margin(c0), c0, e
    if rule == "unb":
        return len(pool_idx) + 1, c0, e
    raise ValueError(rule)


def refute(sp, w, task, n_extra, seed):
    """Falsification audit: is hypothesis `w` actually the true function on the domain?

    Searches the agent's own accessible inputs first (check set, then the query pool), then
    `n_extra` fresh inputs on the same length grid.  Returns (refuted, witness, ops).
    """
    cand = sp[w][1]
    for x in task["check"]:
        if safe(cand, x) != task["true"](x):
            return True, list(x), 1
    seen = {tuple(x) for x in task["check"]}
    for x in task["pool"]:
        if tuple(x) in seen:
            continue
        if safe(cand, x) != task["true"](x):
            return True, list(x), 1
    rng = random.Random(f"refute|{seed}|{task['T']}|{task['k']}|{task['red']}|{w}")
    lengths = list(range(1, 2 * task["T"] + 7))
    ops = len(task["check"]) + len(task["pool"])
    for _ in range(n_extra):
        x = [rng.randint(-9, 9) for _ in range(rng.choice(lengths))]
        ops += 1
        if safe(cand, x) != task["true"](x):
            return True, list(x), ops
    return False, None, ops
