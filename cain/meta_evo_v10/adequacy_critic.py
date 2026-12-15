"""RSI-CRITIC-1 — adequacy-conditioned commitment: a broader-class critic for the residual
silent false commit that a separating certificate cannot see.

The predecessor (RSI-CERT-1/2) identified a residual it could not repair: after the in-class
version space is a singleton on the declared domain, the controller commits even when the truth
is outside the declared class and merely *coincides* with the committed program on every
declared-domain input.  The failure is not coverage and not label budget; it is **class
adequacy**.  In the frozen CERT-2 data every residual MASQUERADE false commit was a *base-space*
commit, while every correctly solved MASQUERADE task had already expanded the class.

This module tests a different question at the commit boundary:

    Before committing, is there a program in the system's *declared alternative class* (the
    invention bank) that is consistent with all observations so far but behaviourally different
    from the committed program on a declared audit sample?

If yes, the in-class singleton is not sufficient evidence for commitment.  The controller may
(a) abstain, or (b) spend a query at the point where the committed program and the rival
disagree most.  The rival is a *critic*, not a fallback: the invention bank is consulted before
emptiness, not only after it.

Three quantities are kept strictly separate and honestly charged:

  identification  in-class singleton on the separating certificate  (predecessor)
  adequacy        risk = mass of broader-class consistent programs that disagree on audit
  repair          critic-directed labels, capped, charged like any other label

Zero-label means zero *oracle labels*, not zero computation: every audit evaluation is charged in
`audit_ops` and included in `ops`.

Scope: the audit is relative to the declared alternative class.  A truth outside both the base
class and the alternative class cannot be repaired (only abstained) — measured by a separate
family.  A truth that coincides with the committed program on the entire declared audit sample
but differs on the hidden evaluation distribution is still undetectable by this or any in-sample
signal.
"""
from __future__ import annotations

import random

from . import query_or_invent as D
from . import separating_certificate as S

BASE = D.BASE
INV = D.INV
UNION = D.BASE + D.INV
DECLARED = S.declared_domain()

TAU = 0.10            # preregistered adequacy-risk threshold
CAP = 2               # max critic labels per task
AUDIT_N_POOL = 16     # audit sample: 16 pool-like inputs
AUDIT_N_DOM = 8       # + 8 declared-domain inputs

POLICIES = ("CERT", "CERT_FIXED", "PRIOR", "RISK_ABSTAIN", "RISK_QUERY", "POST_RANDOM",
            "INCLASS_RISK")


def fit(space, obs):
    return [i for i, (_n, f) in enumerate(space) if all(D.safe(f, x) == y for x, y in obs)]


def audit_sample(task, n_pool=AUDIT_N_POOL, n_dom=AUDIT_N_DOM):
    rng = random.Random(f"audit|{task['kind']}|{task['name']}|{task.get('seed', 0)}")
    pool = list(task["pool"])
    rng.shuffle(pool)
    out = pool[:n_pool]
    out += [DECLARED[rng.randrange(len(DECLARED))] for _ in range(n_dom)]
    return out


def signature(fn, xs):
    return tuple(str(D.safe(fn, x)) for x in xs)


def risk_audit(space, committed_idx, obs, audit, broad=None):
    """Risk audit with exact accounting.

    Returns (risk, rivals, n_broad, cost):
      consistent = programs of `broad` consistent with all observations
      rivals     = those whose audit signature differs from the committed program
      risk       = |rivals| / |consistent|   (0 if none)
      cost       = |broad|*|obs| + (|consistent|+1)*|audit|
    """
    if broad is None:
        broad = UNION
    consistent = fit(broad, obs)
    cost = len(broad) * len(obs)
    if not consistent:
        return 0.0, [], 0, cost
    sig_c = signature(space[committed_idx][1], audit)
    rivals = []
    for q in consistent:
        cost += len(audit)
        if signature(broad[q][1], audit) != sig_c:
            rivals.append(q)
    cost += len(audit)  # committed program's audit signature
    return len(rivals) / len(consistent), rivals, len(consistent), cost


def evaluate(task, policy="CERT", tau=TAU, cap=CAP, budget=4, revision=4, k=0,
             seed=0, audit=None, max_labels=12):
    """Run one controller on one task.

    policy:
      CERT          exact frozen predecessor (RFC-3161 CERT-1/2 implementation)
      CERT_FIXED    same policy, but an expansion retains all queried labels (evidence-retention
                    ablation; isolates the critic from a predecessor defect)
      PRIOR         DECIDE-1's narrow check set (delegated to the frozen CERT implementation)
      RISK_ABSTAIN  commit only if adequacy risk <= tau, otherwise abstain
      RISK_QUERY    if risk > tau, spend <= cap critic labels, then commit/abstain
      POST_RANDOM   CERT, then k uniform random validation labels (label-matched control)
      INCLASS_RISK  negative control: the same risk computed over the BASE class only
    """
    if policy == "PRIOR":
        r = S.evaluate(task, probe="PRIOR", budget=budget, revision=revision, seed=seed)
        return {"identified": r["identified"], "correct": r["correct"],
                "false_commit": r["false_commit"], "labels": r["labels"], "extra": 0,
                "ops": r["ops"], "probe_ops": r["probe_ops"], "search_ops": r["search_ops"],
                "audit_ops": 0, "critic_ops": 0, "risk": None, "n_broad": 0,
                "n_rivals": 0, "base_commit": False, "expanded": r["expanded"],
                "committed": r.get("committed")}
    if policy == "CERT":
        # exact frozen predecessor, so the comparison is against the real generation
        r = S.evaluate(task, probe="CERT", budget=budget, revision=revision, seed=seed)
        return {"identified": r["identified"], "correct": r["correct"],
                "false_commit": r["false_commit"], "labels": r["labels"], "extra": 0,
                "ops": r["ops"], "probe_ops": r["probe_ops"], "search_ops": r["search_ops"],
                "audit_ops": 0, "critic_ops": 0, "risk": None, "n_broad": 0,
                "n_rivals": 0, "base_commit": False, "expanded": r["expanded"],
                "committed": r.get("committed")}

    # same elimination-query stream as the frozen CERT arm, so the policy is the only change
    rng = random.Random(f"cert1|CERT|0|{seed}|{task['kind']}|{task['name']}")
    post_rng = random.Random(f"critic1|{policy}|{k}|{seed}|{task['kind']}|{task['name']}")
    space = list(BASE)
    obs = list(task["visible"])
    ops = probe_ops = search_ops = audit_ops = critic_ops = 0
    expanded = False
    labels = extra = 0
    cur = budget
    hist = []
    risk = None
    n_broad = n_rivals = 0
    base_commit = False
    abstain = False
    post_done = False

    def nc(sp, members, check):
        nonlocal ops, probe_ops
        cost = len(members) * len(check)
        ops += cost
        probe_ops += cost
        return D.n_classes(sp, members, check)

    def refit(sp):
        nonlocal ops
        m = fit(sp, obs)
        ops += len(sp) * len(obs)
        return m

    def label(j):
        """Query pool input j; returns the observed label. Cost is charged here."""
        nonlocal ops, labels
        x = task["pool"][j]
        y = task["fn"](x)
        obs.append((x, y))
        hist.append(str(j))
        ops += len(members) + 1
        labels += 1
        return y

    def take_label(j, why):
        nonlocal extra
        y = label(j)
        if why == "critic":
            extra += 1
        return y

    members = refit(space)
    check = S.certificate_inputs(space)
    if not members:
        space = list(UNION)
        expanded = True
        members = refit(space)
        check = S.certificate_inputs(space)
        cur = budget + revision

    while True:
        # ---- identification phase (predecessor) ----
        while labels < min(cur, max_labels) and (not members or nc(space, members, check) != 1):
            if not members:
                if not expanded:
                    space = list(UNION)
                    expanded = True
                    members = refit(space)
                    check = S.certificate_inputs(space)
                    cur = labels + revision
                    continue
                break
            j = D.elim_choose(space, members, check, task["pool"], rng)
            tries = 0
            while str(j) in hist and tries < len(task["pool"]):
                j = (j + 1) % len(task["pool"])
                tries += 1
            y = take_label(j, "ident")
            members = [m for m in members if D.safe(space[m][1], task["pool"][j]) == y]
        if not members or nc(space, members, check) != 1:
            break  # unresolved -> abstain (identification failure, not a false commit)

        # ---- post-hoc random validation control ----
        if policy == "POST_RANDOM" and not post_done:
            post_done = True
            for _ in range(k):
                if labels >= max_labels:
                    break
                cand = [j for j in range(len(task["pool"])) if str(j) not in hist]
                if not cand:
                    break
                j = cand[post_rng.randrange(len(cand))]
                y = take_label(j, "ident")
                members = fit(space, obs)
                ops += len(space) * len(obs)
            if not members:
                continue  # identification phase will expand if needed
            if nc(space, members, check) != 1:
                cur = labels + revision  # revision budget on falsification
            continue

        # ---- adequacy phase (new) ----
        if policy in ("CERT", "CERT_FIXED", "POST_RANDOM") or len(space) == len(UNION):
            break
        if audit is None:
            audit = audit_sample(task)
        base_commit = True
        broad = BASE if policy == "INCLASS_RISK" else UNION
        risk, rivals, n_broad, cost = risk_audit(space, members[0], obs, audit, broad=broad)
        ops += cost
        audit_ops += cost
        n_rivals = len(rivals)
        if risk <= tau:
            break
        if policy in ("RISK_ABSTAIN", "INCLASS_RISK"):
            abstain = True
            break
        if extra >= cap or labels >= max_labels:
            abstain = True
            break
        cand = [j for j in range(len(task["pool"])) if str(j) not in hist]
        if not cand:
            abstain = True
            break
        # critic selection: pool point with maximum disagreement committed-vs-rivals
        ops += len(cand) * (1 + len(rivals))
        critic_ops += len(cand) * (1 + len(rivals))
        committed_fn = space[members[0]][1]
        best_j, best = None, 0
        for j in cand:
            x = task["pool"][j]
            yc = D.safe(committed_fn, x)
            d = sum(1 for q in rivals if D.safe(UNION[q][1], x) != yc)
            if d > best:
                best_j, best = j, d
        if best_j is None:
            abstain = True
            break
        n_before = len(members)
        y = take_label(best_j, "critic")
        members = [m for m in members if D.safe(space[m][1], task["pool"][best_j]) == y]
        ops += n_before  # charge the filter pass
        if not members:
            space = list(UNION)
            expanded = True
            members = refit(space)
            check = S.certificate_inputs(space)
            cur = labels + revision
        elif nc(space, members, check) != 1:
            cur = labels + revision

    identified = bool(members) and not abstain and nc(space, members, check) == 1
    correct = bool(identified and all(D.safe(space[members[0]][1], x) == y
                                      for x, y in task["hidden"]))
    return {"identified": identified, "correct": correct,
            "false_commit": bool(identified and not correct), "labels": labels,
            "extra": extra, "ops": ops, "probe_ops": probe_ops, "search_ops": search_ops,
            "audit_ops": audit_ops, "critic_ops": critic_ops, "risk": risk,
            "n_broad": n_broad, "n_rivals": n_rivals, "base_commit": base_commit,
            "expanded": expanded, "committed": space[members[0]][0] if identified else None}

# --- task families -----------------------------------------------------------------
# The three MASQUERADE variants share degenerate visible data but differ in where the truth
# lives relative to the controller's classes.  They are eCRITICally *different* questions and
# are reported separately.

def build_task(kind, seed):
    """Main kinds are DECIDE-1/CERT's frozen generators; secondary families are explicit."""
    if kind in ("MASQUERADE_PARITY", "MASQUERADE_OUTSIDE"):
        rng = random.Random(f"critic1|{kind}|{seed}")
        if kind == "MASQUERADE_PARITY":
            fn, name = D.parity(2), "parity:2"
        else:
            fn, name = D.thresh_count(5), "thresh:5"
        vis = [[v, -v] for v in (rng.randint(1, 3) for _ in range(8))]
        hid = D.gen(rng, 12, 1, 14)
        pool = []
        for _ in range(20):
            L = rng.randint(1, 8)
            pool.append([rng.randint(-3, 3) for _ in range(L)] if rng.random() < 0.5
                        else [rng.randint(-9, 9) for _ in range(L)])
        check = [[rng.randint(-9, 9) for _ in range(rng.randint(1, 8))] for _ in range(20)]
        return {"kind": kind, "name": name, "T": None, "fn": fn,
                "visible": [(x, fn(x)) for x in vis], "hidden": [(x, fn(x)) for x in hid],
                "pool": pool, "check": check}
    return D.build_task(kind, seed)
