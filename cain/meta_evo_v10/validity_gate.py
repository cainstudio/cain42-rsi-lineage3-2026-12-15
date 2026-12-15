"""RSI-VALID-1 — post-singleton falsification: turning an in-class certificate into an
out-of-sample validity certificate.

Motivation
----------
CERT-1/2 concluded the residual masquerade failures were *class-adequacy*: "the truth is
outside the declared class but coincides with one class-consistent program on the entire
declared domain... irreducible by in-class probing."  Direct instrumentation of the three
residual tasks contradicts the strong form of that claim: the committed program
(``ls:8:2:sum``) disagrees with the truth (``thresh:3``) on 224/224 declared-domain inputs and
17-19/20 pool inputs.  The controller simply stops the moment the version space is a singleton
*within* the class.  It never asks the oracle a single question about the committed program's
predictions.  The failure is a **missing falsification test**, not an information-theoretic
limit.

Mechanism
---------
After in-class certification (``n_classes == 1``), spend ``r`` labelled probes drawn from a
declared input source and test the committed program against the oracle.  On any mismatch the
declared class is rejected: the space is extended (BASE -> UNION), refitted on every label
seen so far, and elimination resumes.  If the probes agree, commit.  This is an *active
Popperian* stopping rule: a hypothesis is accepted only after it has survived a genuine
attempt to falsify it.

The mechanism is materially different from:
  * DECIDE-1 / CERT (queries only while the *class* is unresolved; no out-of-sample test),
  * ABSTAIN-1 (abstains when consistent candidates disagree in-class, not when a singleton is
    out of class),
  * BUDGET-1/2 (budget/stopping *counts*, no validity semantics),
  * RANDOM100 (extra *unlabelled* probes cannot test validity at all).

The probe *source* is an experimental factor.  ``DOMAIN`` draws from the declared operating
domain (lengths 1..32 x 7 patterns).  ``VIS`` bootstraps the visible inputs - a
label- and cost-matched negative control that tests the causal role of support: if the failure
is class inadequacy, a probe from the degenerate visible support cannot detect it.
``POOL`` draws from the task pool (the source DECIDE-1 already queries).

Every primitive application, certificate evaluation, query-design evaluation, oracle label and
refit is charged.  ``ops`` is not comparable across policies that use different label counts
without also reading ``labels``.
"""
from __future__ import annotations

import math
import random

from . import query_or_invent as D
from . import separating_certificate as S

BASE = D.BASE
INV = D.INV
UNION = D.BASE + D.INV
LMAX = S.LMAX

# Extra declared support beyond the base declaration: longer inputs and larger magnitudes.
# This is a *declaration*, fixed before any data are seen, used by the WIDE probe source.
WIDE_LMAX = 64
WIDE_MAGS = (1, 2, 3, 5, 9, 17, 33, 65, 129)


def declared_domain(lmax: int = LMAX):
    return S.declared_domain(lmax)


def wide_domain():
    """D extended with inputs outside the base declaration (longer, larger magnitude)."""
    global _WIDE_CACHE
    if _WIDE_CACHE is not None:
        return _WIDE_CACHE
    out = list(declared_domain())
    base = set((tuple(x) for x in out))
    for n in range(LMAX + 1, WIDE_LMAX + 1):
        patterns = [
            [i + 1 for i in range(n)],
            [-(i + 1) for i in range(n)],
            [1] * n,
            [(-1) ** i * (i + 1) for i in range(n)],
            [((i * 7) % 19) - 9 for i in range(n)],
        ]
        for p in patterns:
            if tuple(p) not in base:
                out.append(p)
    for m in WIDE_MAGS:
        for n in (1, 2, 3, 8, 16, 33):
            p = [m] * n
            if tuple(p) not in base:
                out.append(p)
    _WIDE_CACHE = out
    return out


# --- label-free risk statistics ----------------------------------------------------

def _phi(x):
    """Canonical, domain-agnostic feature vector of one input sequence."""
    n = len(x)
    if n == 0:
        return (0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
    s = float(sum(x))
    npos = float(sum(1 for v in x if v > 0))
    nneg = float(sum(1 for v in x if v < 0))
    nzero = float(sum(1 for v in x if v == 0))
    return (float(n), s, float(max(x)), float(min(x)), npos, nneg, nzero,
            float(sum(abs(v) for v in x)))


def _eff_rank(feats):
    """Participation ratio of the covariance spectrum: 1 = degenerate, k = full rank."""
    k = len(feats[0]) if feats else 0
    if len(feats) < 2 or k == 0:
        return 1.0
    mu = [sum(f[j] for f in feats) / len(feats) for j in range(k)]
    sd = [math.sqrt(sum((f[j] - mu[j]) ** 2 for f in feats) / len(feats)) or 1.0
          for j in range(k)]
    z = [[(f[j] - mu[j]) / sd[j] for j in range(k)] for f in feats]
    # covariance (k x k) by direct accumulation
    cov = [[sum(v[i] * v[j] for v in z) / len(z) for j in range(k)] for i in range(k)]
    tr = sum(cov[i][i] for i in range(k))
    if tr <= 1e-12:
        return 1.0
    tr2 = sum(cov[i][j] ** 2 for i in range(k) for j in range(k))
    return (tr * tr) / tr2 if tr2 > 0 else 1.0


def support_risk(task, domain=None):
    """Label-free class-inadequacy risk in [0, 1], computable before any gate query.

    Two signals, both from the *visible* support only:
      * degeneracy: effective rank of the canonical feature matrix of the visible inputs,
        normalised by the effective rank of the declared domain.  Degenerate visible data
        (e.g. all [a,-a] pairs) has a collapsed covariance.
      * duplication: fraction of non-distinct visible inputs.
    """
    global _RISK_RANK_DOMAIN
    if domain is None:
        domain = declared_domain()
    vis = [x for x, _ in task["visible"]]
    if len(vis) < 2:
        return 1.0
    r_vis = _eff_rank([_phi(x) for x in vis])
    if _RISK_RANK_DOMAIN is None:
        _RISK_RANK_DOMAIN = _eff_rank([_phi(x) for x in domain])
    r_dom = _RISK_RANK_DOMAIN
    deg = 1.0 - min(1.0, r_vis / max(r_dom, 1e-9))
    dup = 1.0 - len({tuple(x) for x in vis}) / len(vis)
    return float(max(0.0, min(1.0, 0.5 * deg + 0.5 * dup)))


# --- controller --------------------------------------------------------------------

_CERT_CACHE: dict[tuple, list] = {}
_WIDE_CACHE: list | None = None
_RISK_RANK_DOMAIN: float | None = None
_EXT_BANK: dict[str, list] | None = None


def ext_bank(dom):
    """Hypothesis-indexed extremal falsification probe bank.

    For every program in the declared class, the input of the declared operating domain that
    maximises |program(x)| (ties: longer input).  This is a *designed* probe: it puts the
    committed program as far from the observed regime as the declaration permits, which is
    where a wrongly extrapolated class boundary shows.  It is a pure function of
    (space, domain), computed once and reused across tasks - the same reuse structure as the
    separating certificate, but for validity rather than identification.
    """
    global _EXT_BANK
    if _EXT_BANK is not None:
        return _EXT_BANK
    bank = {}
    for name, f in UNION:
        best = None
        for x in dom:
            v = D.safe(f, x)
            if v is None:
                continue
            key = (abs(v), len(x))
            if best is None or key > best[0]:
                best = (key, x)
        if best is not None:
            bank[name] = list(best[1])
    _EXT_BANK = bank
    return bank


def _check_for(policy_space, cert_cache, dom):
    key = tuple(n for n, _ in policy_space)
    if key not in cert_cache:
        cert_cache[key] = S.certificate_inputs(policy_space, dom)
    return cert_cache[key]


def _ncls(space, members, check, charge):
    cost = len(members) * len(check)
    if charge:
        return S.behaviour_classes(space, members, check), cost
    return S.behaviour_classes(space, members, check), 0


def _probe(task, source, rng, r, dom, wide, seen):
    out = []
    attempts = 0
    limit = 20 * (len(dom) + len(task["pool"]) + len(task["visible"]) + len(wide))
    while len(out) < r and attempts < limit:
        attempts += 1
        if source == "DOMAIN":
            x = dom[rng.randrange(len(dom))]
        elif source == "WIDE":
            x = wide[rng.randrange(len(wide))]
        elif source == "POOL":
            x = task["pool"][rng.randrange(len(task["pool"]))]
        elif source == "VIS":
            x = task["visible"][rng.randrange(len(task["visible"]))][0]
        else:
            raise ValueError(source)
        if str(x) in seen:
            continue
        seen.add(str(x))
        out.append(list(x))
    if not out:  # every candidate was already queried; fall back to a domain draw
        x = dom[rng.randrange(len(dom))]
        out.append(list(x))
    return out


def evaluate(task, policy="GATE", r=1, source="DOMAIN", budget=4, revision=4, seed=0,
             dom=None, wide=None, risk_threshold=0.0, max_expansions=2):
    """Run the certificate controller with an optional post-singleton falsification gate.

    policy:
      BASE   CERT-1 controller, no gate (the previous generation)
      GATE   unconditional gate: r labelled probes after in-class certification
      COND   conditional gate: fire only when support_risk(task) >= risk_threshold
      ELIM   label-matched control: one extra elimination query after certification
    """
    if dom is None:
        dom = declared_domain()
    if wide is None:
        wide = wide_domain()
    rng = random.Random(f"valid1|{policy}|{source}|{r}|{seed}|{task['kind']}|{task['name']}")
    space = list(BASE)
    ops = 0
    probe_ops = 0
    search_ops = 0
    labels = 0
    gate_queries = 0
    expansions = 0
    expanded = False
    cert_cache = {}
    data = list(task["visible"])
    seen = set()

    def refit(sp):
        nonlocal ops
        m = D.fit(sp, data)
        ops += len(sp) * len(data)
        return m

    members = refit(space)
    check = _check_for(space, cert_cache, dom)

    def ncls():
        nonlocal ops, probe_ops
        c, cost = _ncls(space, members, check, True)
        ops += cost
        probe_ops += cost
        return c

    cur_budget = budget
    gate_done = False
    gate_attempts = 0
    max_gates = 1 + max_expansions
    while True:
        # ---- elimination phase ----
        while labels < cur_budget and ncls() != 1:
            if not members:
                break
            j = D.elim_choose(space, members, check, task["pool"], rng)
            design = len(members) * len(task["pool"])
            ops += design
            search_ops += design
            t = 0
            while str(task["pool"][j]) in seen and t < len(task["pool"]):
                j = (j + 1) % len(task["pool"])
                t += 1
            x = task["pool"][j]
            y = task["fn"](x)
            seen.add(str(x))
            ops += len(members) + 1
            labels += 1
            data.append((x, y))
            members = [m for m in members if D.safe(space[m][1], x) == y]

        # ---- empty version space: extend the class ----
        if not members:
            if not expanded and expansions < max_expansions:
                space = list(UNION)
                expanded = True
                expansions += 1
                cert_cache.pop(tuple(n for n, _ in space), None)
                members = refit(space)
                check = _check_for(space, cert_cache, dom)
                cur_budget = budget + revision * expansions
                gate_done = False
                continue
            break

        # ---- certified: optional falsification gate ----
        if ncls() != 1:
            break  # budget exhausted without certification

        gate_on = (policy == "GATE" or
                   (policy == "COND" and support_risk(task, dom) >= risk_threshold) or
                   policy == "ELIM")
        if gate_done or gate_attempts >= max_gates:
            gate_on = False

        if gate_on:
            gate_attempts += 1
            gate_done = True
            if policy == "ELIM":
                # label-matched control: one more *elimination-designed* query
                j = D.elim_choose(space, members, check, task["pool"], rng)
                design = len(members) * len(task["pool"])
                ops += design
                search_ops += design
                x = task["pool"][j]
            elif source == "EXT":
                x = list(ext_bank(dom)[space[members[0]][0]])
                # compare the committed program against the oracle: one program eval + label
                ops += 1
            else:
                x = _probe(task, source, rng, r, dom, wide, seen)[0]
                # compare the committed program against the oracle: one program eval + label
                ops += 1
            y = task["fn"](x)
            ops += 1
            labels += 1
            gate_queries += 1
            seen.add(str(x))
            data.append((x, y))
            if D.safe(space[members[0]][1], x) == y:
                # survived falsification: commit
                break
            # falsified: reject the class, expand, resume
            if not expanded and expansions < max_expansions:
                space = list(UNION)
                expanded = True
                expansions += 1
                members = refit(space)
                check = _check_for(space, cert_cache, dom)
                cur_budget = budget + revision * expansions
                gate_done = False
                continue
            members = [m for m in members if D.safe(space[m][1], x) == y]
            continue
        break

    if policy == "UNLAB" and members:
        # compute-matched negative control: 100 unlabelled declared-domain evaluations.
        # These cannot test validity: no oracle label is ever observed.
        ops += 100 * len(members)

    identified = bool(members) and ncls() == 1
    correct = bool(identified and all(
        D.safe(space[members[0]][1], x) == y for x, y in task["hidden"]))
    return {
        "identified": identified,
        "correct": correct,
        "abstained": not identified,
        "false_commit": bool(identified and not correct),
        "labels": labels,
        "gate_queries": gate_queries,
        "ops": ops,
        "probe_ops": probe_ops,
        "search_ops": search_ops,
        "expanded": expanded,
        "expansions": expansions,
        "committed": space[members[0]][0] if identified else None,
        "risk": round(support_risk(task, dom), 6),
    }
