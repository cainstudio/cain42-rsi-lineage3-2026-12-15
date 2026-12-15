"""RSI-SCHEMA-1 — schema-conditioned adequacy criticism and parameter invention.

Motivation
----------
CRITIC-1 measures the boundary: when the truth is outside the declared alternative class
`UNION`, the controller silently commits a wrong union program on ~78 % of
`MASQUERADE_OUTSIDE` tasks. RSI-VALID-1's single extremal probe is not sufficient either: for
`count(v>100)` the base controller can commit `parity:3`, which agrees with the truth on that
one probe. A finite bank, however large, cannot cover an unbounded parameter.

Mechanism
---------
Declare a **parameterised schema** (here `count_gt(c)` and `guard_sum(M)`). From all
observations, infer the consistent parameter interval by constraint propagation. Then run the
certificate idea *inside the invented class*: query unit inputs to bisect the interval until the
remaining parameters are behaviourally identical on the declared support, commit a
representative, and abstain if the interval cannot be resolved. Parameters need not be
identifiable, only behaviourally sufficient on the declared support.

Why unit inputs certify behaviour
---------------------------------
For `count_gt`, two thresholds c1 < c2 differ on some input iff that input contains a value in
(c1, c2]. For `guard_sum`, two thresholds M1 < M2 differ iff an input has max|x| in (M1, M2].
The declared support `[-80, 80]` contains every integer in that range, so agreement on the unit
inputs `[v]` for all v in the support is *equivalent* to agreement on every input whose values
lie in the support. This is a finite proof, not a heuristic audit.

Materially different from CRITIC-1 / ADEQ-1 / VALID-1 (fixed class or single probe, no parameter
inference), DECIDE-1 (alternative class only after base emptiness), and PRIM-29/30 (algebraic
quotient grammar). Honest scope: the guarantee is relative to the declared schema and support.
A truth outside both remains undetectable (the coincident boundary).

Every base-controller operation, schema consistency check, unit-input evaluation and oracle
label is charged.
"""
from __future__ import annotations

from . import query_or_invent as D
from . import validity_gate as V

INF = 10 ** 9
SUPPORT = [[v] for v in range(-64, 65)]
SUP_LO, SUP_HI = -64, 64


# --- schema inference ---------------------------------------------------------------

def count_interval(obs):
    """Integer interval of c consistent with y = #{v in x : v > c} on every example."""
    lo, hi = -INF, INF
    for x, y in obs:
        z = sorted(x, reverse=True)
        n = len(z)
        if y < 0 or y > n:
            return None
        if n == 0:
            if y != 0:
                return None
            continue
        if y == 0:
            l, h = z[0], INF
        elif y == n:
            l, h = -INF, z[-1] - 1
        else:
            l, h = z[y], z[y - 1] - 1
        lo, hi = max(lo, l), min(hi, h)
        if lo > hi:
            return None
    return (lo, hi)


def guard_interval(obs):
    """Integer interval of M consistent with y = sum(x) if max|x| <= M else 0."""
    lo, hi = -INF, INF
    for x, y in obs:
        s = sum(x)
        m = max((abs(v) for v in x), default=0)
        if y == s:
            lo = max(lo, m)
        elif y == 0:
            hi = min(hi, m - 1)
        else:
            return None
    return (lo, hi) if lo <= hi else None


def _count_fn(c):
    return lambda x, _c=c: sum(1 for v in x if v > _c)


def _guard_fn(M):
    return lambda x, _M=M: sum(x) if (not x or max(abs(v) for v in x) <= _M) else 0


def _same_behaviour(f, g):
    """Complete for the declared schemas: agreement on every unit input in the support."""
    return all(f(x) == g(x) for x in SUPPORT)


def _ambiguous(iv):
    lo, hi = iv
    a, b = max(lo, SUP_LO), min(hi, SUP_HI)
    return list(range(a, b + 1)) if a <= b else []


# --- controller ---------------------------------------------------------------------

def _probe_value(schema, iv):
    a, b = max(iv[0], SUP_LO), min(iv[1], SUP_HI)
    if a > b:
        return None
    if schema == "guard":
        return min(b, a + 1)
    if b - a <= 4:
        return b
    m = (a + b) // 2
    return max(a + 1, min(b, m))


VALIDATION = [-40, -5, 5, 40, 80]


def evaluate(task, policy="SCHEMA", seed=0, max_probes=10, valid_probes=2):
    """Run the base certificate controller, then schema-conditioned criticism.

    policy: BASE | SCHEMA | SCHEMA_COUNT | SCHEMA_GUARD | ENUM_GRID | ABSTAIN
    """
    base = V.evaluate(task, policy="BASE", seed=seed)
    if policy == "BASE":
        return {"identified": base["identified"], "correct": base["correct"],
                "abstained": base["abstained"], "false_commit": base["false_commit"],
                "committed": base["committed"], "status": "base", "probes": 0,
                "labels": base["labels"], "ops": base["ops"], "schema_ops": 0,
                "base_ops": base["ops"], "base_committed": base["committed"],
                "param": None, "schema": None}
    ops = base["ops"]
    obs = list(task["visible"])
    committed_name = base["committed"] if base["identified"] else None
    committed = dict(D.BASE + D.INV).get(committed_name) if committed_name else None
    falsified = False
    probes = 0
    schema_ops = 0

    def charge(n, is_schema=True):
        nonlocal ops, schema_ops
        ops += n
        if is_schema:
            schema_ops += n

    schemes = {"SCHEMA": ("count", "guard"), "SCHEMA_COUNT": ("count",),
               "SCHEMA_GUARD": ("guard",), "ENUM_GRID": ("count", "guard"),
               "ABSTAIN": ("count", "guard")}[policy]

    # first falsification probe: extremal input for the committed program, or a declared
    # extremal input when the base class was empty.
    if committed is not None:
        x0 = list(V.ext_bank(V.declared_domain())[committed_name])
    else:
        x0 = [2 * i for i in range(1, 33)]
    y0 = task["fn"](x0)
    obs.append((x0, y0))
    probes += 1
    charge(2, False)
    if committed is not None and D.safe(committed, x0) != y0:
        falsified = True

    chosen = None
    for schema in schemes:
        iv_fn = count_interval if schema == "count" else guard_interval
        mk = _count_fn if schema == "count" else _guard_fn
        while probes < max_probes:
            charge(max(len(obs), 1))
            iv = iv_fn(obs)
            if iv is None:
                break
            if policy == "ENUM_GRID":
                charge(13)
                cands = [p for p in range(0, 13)
                         if all(D.safe(mk(p), x) == y for x, y in obs)]
                if not cands:
                    break
                charge(13 * len(SUPPORT))
                if all(_same_behaviour(mk(cands[0]), mk(p)) for p in cands):
                    chosen = (schema, cands[0], mk(cands[0]))
                    break
            else:
                amb = _ambiguous(iv)
                if len(amb) <= 1 or (not amb and iv[0] > SUP_HI):
                    chosen = (schema, amb[0] if amb else iv[0], mk(amb[0] if amb else iv[0]))
                    break
            m = _probe_value(schema, iv)
            if m is None or m == 0:
                break
            xu = [m]
            yu = task["fn"](xu)
            charge(2, False)
            obs.append((xu, yu))
            probes += 1
            if committed is not None and not falsified and D.safe(committed, xu) != yu:
                falsified = True
        if chosen is not None:
            break

    if chosen is not None:
        name, pv, fn = chosen
        if policy == "ABSTAIN":
            return _res(base, None, None, task, ops, schema_ops, probes, "abstain")
        # validation budget: an invented program must survive fresh, diverse support probes
        ok, v = True, 0
        for xv in VALIDATION:
            if v >= valid_probes or probes >= max_probes:
                break
            xu = [xv]
            if any(xu == x for x, _ in obs):
                continue
            yu = task["fn"](xu)
            charge(2, False)
            obs.append((xu, yu))
            probes += 1
            v += 1
            if D.safe(fn, xu) != yu:
                ok = False
                break
            if committed is not None and not falsified and D.safe(committed, xu) != yu:
                falsified = True
        if not ok:
            chosen = None
    if chosen is not None:
        name, pv, fn = chosen
        if committed is not None and not falsified:
            charge(len(SUPPORT), False)
            if _same_behaviour(committed, fn):
                return _res(base, committed_name, None, task, ops, schema_ops, probes,
                            "commit_base")
        return _res(base, f"{name}:{pv}", fn, task, ops, schema_ops, probes,
                    "commit_schema", param=pv, schema=name)
    if committed is not None and not falsified:
        return _res(base, committed_name, None, task, ops, schema_ops, probes, "commit_base")
    return _res(base, None, None, task, ops, schema_ops, probes, "abstain")


def _res(base, name, fn, task, ops, schema_ops, probes, status, param=None, schema=None):
    if fn is None:
        identified = bool(status == "commit_base" and base["identified"])
        correct = bool(identified and base["correct"])
        committed = base["committed"] if identified else None
    else:
        identified = True
        correct = all(D.safe(fn, x) == y for x, y in task["hidden"])
        committed = name
    return {"identified": identified, "correct": bool(correct),
            "abstained": not identified, "false_commit": bool(identified and not correct),
            "committed": committed, "status": status, "probes": probes,
            "labels": base["labels"] + probes, "ops": ops, "schema_ops": schema_ops,
            "base_ops": base["ops"], "base_committed": base["committed"],
            "param": param, "schema": schema}
