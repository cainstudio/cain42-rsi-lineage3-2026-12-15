"""RSI-CERT-1 — separating certificates for sound version-space identification.

Motivation
----------
DECIDE-1 (`query_or_invent.py`) identifies a hypothesis when the *surviving* programs agree on
a small random probe set (`task["check"]`).  This study's diagnostic showed the residual
masquerade failures there are **not** label-budget exhaustion: adding labels leaves them
unchanged.  They are *unsound identification* — a random partial probe set fails to separate
two in-class programs, so the version space is certified as a singleton while the committed
program is behaviourally wrong.

The mechanism here replaces the random probe sample with a **separating certificate**: a
deliberately constructed, minimal set of unlabeled probe inputs such that any two
behaviourally-distinct programs in the declared class differ on at least one certificate
input.  Identification on a separating certificate is therefore sound *within the declared
class and declared domain*: agreement on the certificate implies behavioural agreement on the
whole domain, for this finite class.

Honest scope: a certificate certifies in-class equivalence.  It cannot detect *class
inadequacy* — a truth outside the class that happens to coincide with one class-consistent
program on every declared-domain input.  That residual is measured separately and reported.

Computation accounting: every primitive program application is charged, including the
unlabeled evaluations used by the ambiguity test.  DECIDE-1 did not charge those, so this
module's `ops` is a stricter count than DECIDE-1's.
"""
from __future__ import annotations

import random

from . import query_or_invent as D

BASE = D.BASE
INV = D.INV
UNION = D.BASE + D.INV

# Declared operating domain: lengths 1..LMAX, several deterministic value patterns that cover
# the negative / zero / small-positive / large-positive / alternating regimes.  This is a
# *declaration* available before any data are seen, not an inference from hidden evaluation.
LMAX = 32


def _patterns(n: int):
    return [
        [i + 1 for i in range(n)],
        [-(i + 1) for i in range(n)],
        [1] * n,
        [(-1) ** i * (i + 1) for i in range(n)],
        [2 * (i + 1) for i in range(n)],
        [0] * (n - 1) + [5],
        [(i % 9) - 4 for i in range(n)],
    ]


def declared_domain(lmax: int = LMAX):
    return [p for n in range(1, lmax + 1) for p in _patterns(n)]


# --- certificates ----------------------------------------------------------------

_CERT_CACHE: dict[tuple, list[int]] = {}


def _space_key(space):
    return tuple(name for name, _ in space)


def _class_reps(space, domain):
    seen, reps = set(), []
    for i, (_n, f) in enumerate(space):
        sig = tuple(str(D.safe(f, x)) for x in domain)
        if sig not in seen:
            seen.add(sig)
            reps.append(i)
    return reps


def separating_certificate(space, domain=None):
    """Deterministic greedy minimal separating set, returned as indices into `domain`.

    A probe is preferred if it separates the most still-unseparated class pairs; ties go to
    the lowest index, so the certificate is a pure function of (space, domain).
    """
    if domain is None:
        domain = declared_domain()
    key = (_space_key(space), len(domain), id(domain) if domain is not None else 0)
    # cache on the content of the domain, not its identity
    key = (_space_key(space), tuple(tuple(x) for x in domain))
    if key in _CERT_CACHE:
        return _CERT_CACHE[key]
    reps = _class_reps(space, domain)
    need = {(a, b) for ai, a in enumerate(reps) for b in reps[ai + 1:]}
    chosen: list[int] = []
    while need:
        best_cov, best_j = set(), None
        for j, x in enumerate(domain):
            cov = {(a, b) for (a, b) in need
                   if D.safe(space[a][1], x) != D.safe(space[b][1], x)}
            if len(cov) > len(best_cov):
                best_cov, best_j = cov, j
        if best_j is None or not best_cov:
            break
        chosen.append(best_j)
        need -= best_cov
    _CERT_CACHE[key] = chosen
    return chosen


def certificate_inputs(space, domain=None):
    if domain is None:
        domain = declared_domain()
    return [domain[j] for j in separating_certificate(space, domain)]


def behaviour_classes(space, members, check_inputs):
    return len({tuple(str(D.safe(space[m][1], x)) for x in check_inputs) for m in members})


# --- controller ------------------------------------------------------------------

def evaluate(task, probe="CERT", k=0, budget=4, revision=4, seed=0,
             charge_checks=True, charge_search=True, domain=None):
    """Run the query-or-invent controller with a selectable uncertainty probe.

    probe:
      CERT   separating certificate of the current hypothesis space
      RANDOM k random inputs sampled (deterministically) from the declared domain
      PRIOR  DECIDE-1 behaviour: task['check'], fixed budget, no revision
    """
    if domain is None:
        domain = declared_domain()
    rng = random.Random(f"cert1|{probe}|{k}|{seed}|{task['kind']}|{task['name']}")
    space = list(BASE)
    ops = 0
    probe_ops = 0
    search_ops = 0
    expanded = False
    use_revision = probe != "PRIOR"
    cur_budget = budget

    def check_for(sp):
        if probe == "PRIOR":
            return task["check"]
        if probe == "CERT":
            return certificate_inputs(sp, domain)
        rr = random.Random(
            f"rand|{k}|{seed}|{task['kind']}|{task['name']}|{len(sp)}|{'_'.join(n for n, _ in sp)[:40]}")
        return [domain[rr.randrange(len(domain))] for _ in range(k)]

    def ncls(sp, members, check):
        nonlocal ops, probe_ops
        cost = len(members) * len(check)
        if charge_checks:
            ops += cost
            probe_ops += cost
        return behaviour_classes(sp, members, check)

    def refit(sp):
        nonlocal ops
        m = D.fit(sp, task["visible"])
        ops += len(sp) * len(task["visible"])
        return m

    members = refit(space)
    check = check_for(space)
    if not members:
        space = list(UNION)
        expanded = True
        members = refit(space)
        check = check_for(space)
        if use_revision:
            cur_budget = budget + revision
    labels, hist = 0, []
    while labels < cur_budget and ncls(space, members, check) != 1:
        if not members:
            if not expanded:
                space = list(UNION)
                expanded = True
                members = refit(space)
                check = check_for(space)
                if use_revision:
                    cur_budget = labels + revision
                continue
            break
        j = D.elim_choose(space, members, check, task["pool"], rng)
        design = len(members) * len(task["pool"])
        if charge_search:
            ops += design
            search_ops += design
        t = 0
        while str(j) in hist and t < len(task["pool"]):
            j = (j + 1) % len(task["pool"])
            t += 1
        hist.append(str(j))
        y = task["fn"](task["pool"][j])
        ops += len(members) + 1
        members = [m for m in members if D.safe(space[m][1], task["pool"][j]) == y]
        labels += 1
    identified = bool(members) and ncls(space, members, check) == 1
    correct = bool(identified and all(
        D.safe(space[members[0]][1], x) == y for x, y in task["hidden"]))
    return {
        "identified": identified,
        "correct": correct,
        "false_commit": bool(identified and not correct),
        "labels": labels,
        "ops": ops,
        "probe_ops": probe_ops,
        "search_ops": search_ops,
        "expanded": expanded,
        "n_members": len(members),
        "committed": space[members[0]][0] if identified else None,
    }
