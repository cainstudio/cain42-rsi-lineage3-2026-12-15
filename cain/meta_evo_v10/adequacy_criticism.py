"""RSI-ADEQ-1 — singleton criticism: coverage-failure vs domain-coincident masquerade.

Motivation and a correction of the prior diagnosis
--------------------------------------------------
RSI-CERT-1/2 called the remaining DECIDE-1 residual "class-adequacy" and asserted it was
"irreducible by in-class probing".  Direct inspection of the three failing tasks contradicts
the strong form of that claim: the committed singleton (e.g. ``ls:8:2:sum``) does **not**
agree with the truth (``thresh:3``) on the whole declared domain.  It only agrees on the
3-probe separating certificate and on the visible examples.  A declared-domain input such as
``[1..10]`` separates them (110 vs 7).  So those failures are **coverage failures at the
singleton stage**, not irreducible class-adequacy failures.

This study separates the two:

  COVERAGE masquerade      truth outside the class, a base singleton survives the certificate,
                           but the truth *does* differ from it somewhere on the declared
                           observable space.  Detectable by more domain probes or by a richer
                           declared class.
  COINCIDENT masquerade    truth agrees with the committed program on the entire declared
                           observable space (domain + visible + query pool + check set) and
                           differs only on hidden data.  No observable probe can detect it.
                           This is the genuinely irreducible residual.

Mechanisms compared
-------------------
  CERT           previous generation: separating certificate, empty-only expansion, stop at a
                 singleton.
  EXTRA_LABELS   CERT, then at a singleton spend up to `revision` extra declared-domain labels;
                 if the singleton is contradicted, expand to the declared richer class and
                 refit.  This is the strongest "more in-domain data" control.
  ADEQ_ABSTAIN   CERT, then criticise a base singleton: fit the declared richer class R to the
                 same observations.  If R admits >= 2 behaviours on R's certificate, the
                 singleton is not class-adequate -> abstain.
  ADEQ_ONE       as ADEQ_ABSTAIN, but after the criticism allow exactly one designed query over
                 R, then commit only if R is a singleton.
  ADEQ_QUERY     as ADEQ_ONE, but up to `revision` designed queries over R.
  EXT_ALWAYS     fit R from the start; no criticism trigger (ablation of the trigger).

The causal question is not "does more computation help?" but "which signal is necessary and
sufficient to repair a singleton masquerade, and at what cost?"  The label/compute controls are
explicit: EXTRA_LABELS uses at least as many labels as ADEQ_ONE on the coverage family, and
EXT_ALWAYS uses the same richer class without the trigger.

Honest scope: the richer class is a declared, a-priori bank (BASE + INV from DECIDE-1); the
coincident construction defines the boundary of *any* method restricted to the declared
observable space.  A truth outside both classes that coincides only on the certificate remains
undetectable; the coincident control measures exactly that.
"""
from __future__ import annotations

import random

from . import query_or_invent as D
from . import separating_certificate as S

BASE = D.BASE
UNION = S.UNION
RICH = list(UNION)
STATUS = "AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"

NEW_KINDS = ("MASQUERADE_ZERO", "MASQUERADE_DEEP", "MASQUERADE_UNSOLVABLE",
             "MASQUERADE_COINCIDENT")
BASE_KINDS = ("MASQUERADE", "IDENTIFIED_IN_BASE", "AMBIGUOUS_IN_BASE", "OUT_OF_BASE")
ALL_KINDS = BASE_KINDS + NEW_KINDS

ARMS = ("CERT", "CERT_RETAIN", "EXTRA_LABELS", "ADEQ_ABSTAIN", "ADEQ_ONE",
        "ADEQ_QUERY", "EXT_ALWAYS")


def _sumsq_mod11(x):
    return (sum(x) ** 2) % 11


def _coincident_factory(observable):
    """Truth equals sum on every observable input, sum+1 elsewhere (hidden-like inputs)."""
    obs = {tuple(x) for x in observable}

    def fn(x):
        return sum(x) if tuple(x) in obs else sum(x) + 1
    return fn


def build_task(kind, seed):
    """Deterministic task generator.  Existing kinds delegate to DECIDE-1 unchanged."""
    if kind in BASE_KINDS:
        return D.build_task(kind, seed)
    rng = random.Random(f"adeq1|{kind}|{seed}")
    if kind == "MASQUERADE_ZERO":
        # Degenerate support shift: every visible input is zero; base sum-family fits with 0.
        fn = D.thresh_count(3)
        name = "thresh:3"
        vis = [[0, 0] for _ in range(8)]
        hid = D.gen(rng, 12, 1, 14)
    elif kind == "MASQUERADE_DEEP":
        # Truth is the threshold family at 4, outside the declared RICH bank (which has 3).
        fn = D.thresh_count(4)
        name = "thresh:4"
        vis = [[v, -v] for v in (rng.randint(1, 3) for _ in range(8))]
        hid = D.gen(rng, 12, 1, 14)
    elif kind == "MASQUERADE_UNSOLVABLE":
        # Truth outside BASE and RICH; predicts 0 on the degenerate visible examples.
        fn = _sumsq_mod11
        name = "sumsq_mod11"
        vis = [[v, -v] for v in (rng.randint(1, 3) for _ in range(8))]
        hid = D.gen(rng, 12, 1, 14)
    elif kind == "MASQUERADE_COINCIDENT":
        # Truth equals sum on every observable input and differs only on hidden data.  Visible
        # lengths are >= 12 so the len_scale base variants are eliminated and id:sum is the
        # unique base singleton; no observable probe can distinguish truth from id:sum.
        name = "coincident_sum"
        vis = D.gen(rng, 8, 12, 16)
        hid = D.gen(rng, 12, 1, 14)
    else:
        raise ValueError(kind)
    pool = []
    for _ in range(20):
        L = rng.randint(1, 8)
        if rng.random() < 0.5:
            pool.append([rng.randint(-3, 3) for _ in range(L)])
        else:
            pool.append([rng.randint(-9, 9) for _ in range(L)])
    check = [[rng.randint(-9, 9) for _ in range(rng.randint(1, 8))] for _ in range(20)]
    if kind == "MASQUERADE_COINCIDENT":
        observable = S.declared_domain() + [list(x) for x in vis] + pool + check
        fn = _coincident_factory(observable)
    return {"kind": kind, "name": name, "T": None, "fn": fn,
            "visible": [(x, fn(x)) for x in vis], "hidden": [(x, fn(x)) for x in hid],
            "pool": pool, "check": check}


def _extract(res):
    return {
        "identified": bool(res["identified"]),
        "correct": bool(res["correct"]),
        "false_commit": bool(res["false_commit"]),
        "abstained": bool(res.get("abstained", False)),
        "labels": int(res["labels"]),
        "ops": int(res["ops"]),
        "probe_ops": int(res.get("probe_ops", 0)),
        "search_ops": int(res.get("search_ops", 0)),
        "critic_ops": int(res.get("critic_ops", 0)),
        "expanded": bool(res.get("expanded", False)),
        "critic_fired": bool(res.get("critic_fired", False)),
        "n_members": int(res.get("n_members", 0)),
        "rich_nclasses": res.get("rich_nclasses"),
        "committed": res.get("committed"),
    }


def evaluate(task, arm, budget=4, revision=4, seed=0, domain=None):
    """Run one controller arm on one task.  See module docstring for arm semantics."""
    if arm == "CERT":
        return _extract(S.evaluate(task, probe="CERT", budget=budget, revision=revision,
                                   seed=seed, domain=domain))
    if arm not in ARMS:
        raise ValueError(arm)
    if domain is None:
        domain = S.declared_domain()

    rng = random.Random(f"adeq1|{arm}|{seed}|{task['kind']}|{task['name']}")
    data = list(task["visible"])
    ops = probe_ops = search_ops = critic_ops = labels = 0
    hist = []
    tier = 0
    space = list(BASE) if arm != "EXT_ALWAYS" else list(RICH)
    if arm == "EXT_ALWAYS":
        tier = 1
    expanded = (tier == 1)
    critic_fired = False
    rich_n = None

    def refit(sp):
        nonlocal ops
        m = D.fit(sp, data)
        ops += len(sp) * len(data)
        return m

    def ncls(sp, members, check):
        nonlocal ops, probe_ops
        cost = len(members) * len(check)
        ops += cost
        probe_ops += cost
        return D.n_classes(sp, members, check)

    def query(sp, members, check):
        nonlocal ops, search_ops, labels
        j = D.elim_choose(sp, members, check, task["pool"], rng)
        design = len(members) * len(task["pool"])
        ops += design
        search_ops += design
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
        return [m for m in members if D.safe(sp[m][1], x) == y]

    def criticise(base_members):
        """RICH = BASE + INV, so reuse the current BASE fit and fit only INV."""
        nonlocal ops, probe_ops, critic_ops
        inv = D.fit(D.INV, data)
        fit_cost = len(D.INV) * len(data)
        ops += fit_cost
        critic_ops += fit_cost
        rm = list(base_members) + [len(BASE) + i for i in inv]
        rc = S.certificate_inputs(RICH, domain)
        rn = ncls(RICH, rm, rc)
        critic_ops += len(rm) * len(rc)
        return rm, rc, rn

    members = refit(space)
    check = S.certificate_inputs(space, domain)
    if not members and tier == 0:
        space = list(RICH)
        tier = 1
        expanded = True
        members = refit(space)
        check = S.certificate_inputs(space, domain)
    cur_budget = budget + (revision if expanded else 0)

    while labels < cur_budget and ncls(space, members, check) != 1:
        if not members:
            if tier == 0:
                space = list(RICH)
                tier = 1
                expanded = True
                members = refit(space)
                check = S.certificate_inputs(space, domain)
                cur_budget = labels + revision
                continue
            break
        members = query(space, members, check)

    identified = bool(members) and ncls(space, members, check) == 1

    # --- control: extra declared-domain labels at a singleton -------------------------
    if arm == "EXTRA_LABELS" and identified:
        extra = 0
        while extra < revision and identified:
            x = domain[extra]
            extra += 1
            y = task["fn"](x)
            ops += len(members) + 1
            labels += 1
            data.append((x, y))
            new_members = [m for m in members if D.safe(space[m][1], x) == y]
            if len(new_members) == len(members):
                continue                      # uninformative on the declared domain
            members = new_members
            if not members and tier == 0:
                space = list(RICH)
                tier = 1
                expanded = True
                members = refit(space)
                check = S.certificate_inputs(space, domain)
            identified = bool(members) and ncls(space, members, check) == 1

    # --- class-adequacy criticism at a base singleton --------------------------------
    if arm in ("ADEQ_ABSTAIN", "ADEQ_ONE", "ADEQ_QUERY") and identified and tier == 0:
        rm, rc, rn = criticise(members)
        rich_n = rn
        # rn == 0: no richer program explains the data -> richer class refuted; commit.
        # rn == 1: richer class agrees; commit.  rn >= 2: underdetermined -> criticise.
        if rn >= 2:
            critic_fired = True
            if arm == "ADEQ_ABSTAIN":
                identified = False
            else:
                space = list(RICH)
                tier = 1
                expanded = True
                members = rm
                check = rc
                if arm == "ADEQ_ONE":
                    if members and ncls(space, members, check) != 1:
                        members = query(space, members, check)
                else:
                    target = labels + revision
                    while labels < target and members and ncls(space, members, check) != 1:
                        members = query(space, members, check)
                identified = bool(members) and ncls(space, members, check) == 1

    if tier == 1 and not members:
        identified = False

    correct = bool(identified and all(
        D.safe(space[members[0]][1], x) == y for x, y in task["hidden"]))
    abstained = bool(not identified)
    return _extract({
        "identified": identified,
        "correct": correct,
        "false_commit": bool(identified and not correct),
        "abstained": abstained,
        "labels": labels,
        "ops": ops,
        "probe_ops": probe_ops,
        "search_ops": search_ops,
        "critic_ops": critic_ops,
        "expanded": expanded,
        "critic_fired": critic_fired,
        "n_members": len(members),
        "rich_nclasses": rich_n,
        "committed": space[members[0]][0] if identified else None,
    })
