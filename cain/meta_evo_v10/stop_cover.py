"""RSI-BOUND-2 — stop-action belief-state cover.

BOUND-1's exact 4-label cover maximized detection but always spent labels and missed the
no-error certification target (H6) by 0.247 labels.  The next step is an explicit stop/abstain
action: at any belief state the policy may stop instead of probing.

Reward model:
  * stop on state S yields P(empty | S): 1 if all remaining candidates are no-error (commit the
    base program, which is correct), 0 if a divergent candidate remains (abstain, safe);
  * a probe costs `cost`; if it hits the true candidate it yields 1 and ends;
  * otherwise the belief shrinks and the horizon decreases.

A calibrated stop threshold `tau` forbids stopping while P(empty | S) < tau, which prevents
premature stopping on a low-prior divergent state (the dev failure at tau=0).

The stop DP is finite-horizon and exact over the declared candidate sets and prior, like
BOUND-1's cover.  The stop policy is compared with the no-stop cover, the fixed hedges and the
family-aware oracle reference on the same tasks.
"""
from __future__ import annotations

from . import label_bound as L
from . import observability_limit as O
from . import query_or_invent as D
from . import separating_certificate as S

STATUS = "AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"


def dp_stop_fh(prior, patterns, R=4, cost=0.01, tau=0.99):
    """Finite-horizon stop DP.  Returns (V, policy), policy[r][mask]==0 means STOP."""
    n = len(prior)
    full = (1 << n) - 1
    wsum = L._weight_sums(prior)
    empty = full
    for m in patterns:
        empty &= ~m
    pats = [(m, j) for m, j in patterns.items() if m]
    V = [[0.0] * (1 << n) for _ in range(R + 1)]
    pol = [[0] * (1 << n) for _ in range(R + 1)]
    for r in range(1, R + 1):
        for mask in range(1, 1 << n):
            tot = wsum[mask]
            if tot <= 0:
                continue
            pe = wsum[mask & empty] / tot
            stop = pe if pe >= tau else -1.0
            best, bp = stop, 0
            for p, _ in pats:
                hit = p & mask
                if not hit:
                    continue
                q = wsum[hit] / tot
                val = -cost + q + (1.0 - q) * V[r - 1][mask & ~p]
                if val > best:
                    best, bp = val, p
            V[r][mask] = max(0.0, best)
            pol[r][mask] = bp
    return V, pol


def evaluate_stop(task, policy, patterns, R=4):
    """Run the stop cover on one task; stop commits base only if no divergent candidate remains."""
    base = O.identify(task)
    space = list(base["space"]); members = list(base["members"]); data = list(base["data"])
    labels = base["labels"]; ops = base["ops"]; identified = base["identified"]
    detected = False
    stopped = False
    used = 0
    if identified:
        committed = space[members[0]]
        full = (1 << (len(policy[0])).bit_length() - 1) - 1
        empty = full
        for m in patterns:
            empty &= ~m
        n_cand = (len(policy[0])).bit_length() - 1
        mask = (1 << n_cand) - 1
        dom = O.build_domain()
        for remaining in range(R, 0, -1):
            p = policy[remaining][mask]
            if p == 0:
                stopped = True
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
        if detected:
            space = list(O.UNION)
            members = D.fit(space, data)
            ops += len(space) * len(data)
            check = S.certificate_inputs(space, O.build_domain())
            n = D.n_classes(space, members, check)
            ops += len(members) * len(check)
            identified = bool(members) and n == 1
        else:
            if (mask & ~empty) == 0:
                # only no-error candidates remain: commit the base program
                identified = bool(base["identified"])
                space = list(base["space"]); members = list(base["members"])
            else:
                identified = False
    correct = bool(identified and all(D.safe(space[members[0]][1], x) == y
                                      for x, y in task["hidden"]))
    return {
        "identified": bool(identified), "correct": bool(correct),
        "false_commit": bool(identified and not correct), "abstained": bool(not identified),
        "detected": bool(detected), "stopped": bool(stopped),
        "labels": labels, "ops": ops, "probes_used": used,
        "committed": space[members[0]][0] if identified else None,
    }
