"""RSI-AUDIT-2 — two hidden-region types: ontology gaps vs cover gaps.

AUDIT-1 audited the candidate-complement B = D \\ union(S_i).  That catches types outside every
declared candidate (e.g. an interior length band), but it is blind to a divergence that sits
**inside** a declared candidate yet outside the cover's actual probes.  Example: a magnitude
band 20..38 is inside the declared tail `max|x| > 9`, so it is not in B; the 4-probe cover's
extremal probe (max 2049) is not in the band and misses it.

This module runs the BOUND-1 cover, then audits one or more pools:
  CAND   = D \\ union(S_i)                 (ontology-complement; AUDIT-1)
  COVER  = D \\ cover_probe_indices        (cover-complement; new)
  PORT   = split budget between CAND and COVER

A mismatch is evidence the declared representation is incomplete: abstain.  This is a safety
mechanism, not a solver.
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


def cover_probes(policy, patterns, R=4):
    """The no-detection probe sequence of the DP cover (domain indices)."""
    n_cand = (len(policy[0])).bit_length() - 1
    mask = (1 << n_cand) - 1
    out = []
    for remaining in range(R, 0, -1):
        p = policy[remaining][mask]
        if p == 0:
            break
        out.append(patterns[p])
        mask &= ~p
    return out


def cover_complement(policy, patterns, R=4):
    used = set(cover_probes(policy, patterns, R))
    return [j for j in range(len(O.build_domain())) if j not in used]


def audit_evaluate_pools(task, dp_policy, patterns, budget, pools, seed, R=4):
    """Run the cover; if no detection, split `budget` across `pools` and audit."""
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
        if not detected and budget > 0 and pools:
            k = len(pools)
            alloc = [budget // k + (1 if i < budget % k else 0) for i in range(k)]
            for pi, (pool, a) in enumerate(zip(pools, alloc)):
                if a <= 0 or not pool:
                    continue
                rng = random.Random(f"auditp|{budget}|{seed}|{task['task_seed']}|{pi}|{len(pool)}")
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
                    break
        if detected:
            if audit_detected:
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


def held_families():
    """Five held-out divergence geometries, none in the declared candidate sets."""
    lenb = O._band(20, 38)
    mag = O.Family(
        "HELD_MAG_20_38", "held",
        lambda x: 20 <= max((abs(v) for v in x), default=0) <= 38,
        lambda rng: [[rng.choice((-1, 1)) * rng.randint(20, 38)
                      for _ in range(rng.randint(1, 16))] for _ in range(12)],
        oracle_probe=[20])
    head = O.Family(
        "HELD_HEAD_1_10", "held", lambda x: len(x) <= 10,
        lambda rng: [[rng.randint(-3, 3) for _ in range(rng.randint(1, 10))] for _ in range(12)],
        oracle_probe=[1])
    sparse = O.Family(
        "HELD_SPARSE_MOD7_3", "held", lambda x: len(x) % 7 == 3,
        lambda rng: [[rng.randint(-3, 3) for _ in range(rng.choice((3, 10, 17, 24, 31, 38, 45, 52, 59, 66)))]
                     for _ in range(12)],
        oracle_probe=[1, 1, 1])
    two = O.Family(
        "HELD_TWO_20_25_60_65", "held",
        lambda x: (20 <= len(x) <= 25) or (60 <= len(x) <= 65),
        lambda rng: [[rng.randint(-3, 3)
                      for _ in range(rng.choice((rng.randint(20, 25), rng.randint(60, 65))))]
                     for _ in range(12)],
        oracle_probe=[1] * 20)
    return [lenb, mag, head, sparse, two]
