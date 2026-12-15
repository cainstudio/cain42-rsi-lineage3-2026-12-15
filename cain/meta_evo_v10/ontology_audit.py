"""RSI-AUDIT-1 — ontology-complement audit: convert undeclared-type silence into safe refusal.

BOUND-1's exact 4-label cover detects every declared nonempty divergence, but a held-out
interior band (not in the declared ontology) is missed entirely and silently committed wrong.
The declared ontology's **blind spot** is D \\ union(S_i), the inputs no declared divergence
candidate covers.  A held-out type must live in that blind spot if it is to be missed.

This module runs the BOUND-1 cover, then spends `a` audit probes drawn from the blind spot (or,
as a control, from the full domain).  A mismatch during the audit is evidence that the declared
ontology is incomplete: the controller **abstains** rather than committing the base program.
This is a safety/refusal mechanism, not a solver for the undeclared type.
"""
from __future__ import annotations

import random

from . import label_bound as L
from . import observability_limit as O
from . import query_or_invent as D
from . import separating_certificate as S

STATUS = "AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"


def blind_spot(sets):
    covered = set()
    for s in sets:
        covered |= s
    return [j for j in range(len(O.build_domain())) if j not in covered]


def audit_evaluate(task, dp_policy, patterns, a, pool, seed, R=4):
    base = O.identify(task)
    space = list(base["space"])
    members = list(base["members"])
    data = list(base["data"])
    labels = base["labels"]
    ops = base["ops"]
    identified = base["identified"]
    detected = False
    audit_detected = False
    used = 0
    audit_used = 0
    if identified:
        committed = space[members[0]]
        n_cand = (len(dp_policy[0])).bit_length() - 1
        mask = (1 << n_cand) - 1
        dom = O.build_domain()
        for remaining in range(R, 0, -1):
            p = dp_policy[remaining][mask]
            if p == 0:
                break
            x = dom[patterns[p]]
            y = task["fn"](x)
            ops += 2
            labels += 1
            used += 1
            data.append((x, y))
            if D.safe(committed[1], x) != y:
                detected = True
                break
            mask &= ~p
        if not detected and a > 0 and pool:
            rng = random.Random(f"audit|{a}|{seed}|{task['task_seed']}|{len(pool)}")
            picks, seen = [], set()
            target = min(a, len(pool))
            while len(picks) < target:
                j = pool[rng.randrange(len(pool))]
                if j not in seen:
                    seen.add(j)
                    picks.append(j)
            for j in picks:
                x = dom[j]
                y = task["fn"](x)
                ops += 2
                labels += 1
                audit_used += 1
                data.append((x, y))
                if D.safe(committed[1], x) != y:
                    audit_detected = True
                    detected = True
                    break
        if detected:
            if audit_detected:
                # the declared ontology is incomplete: refuse to commit
                identified = False
            else:
                space = list(O.UNION)
                members = D.fit(space, data)
                ops += len(space) * len(data)
                check = S.certificate_inputs(space, O.build_domain())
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
        "audit_detected": bool(audit_detected),
        "labels": labels,
        "ops": ops,
        "probes_used": used,
        "audit_used": audit_used,
        "score": None,
        "committed": space[members[0]][0] if identified else None,
    }
