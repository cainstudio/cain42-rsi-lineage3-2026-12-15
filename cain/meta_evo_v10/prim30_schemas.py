"""RSI-PRIM-30 structural discovery beyond the two-template schema grammar.

`RelationMiner` inverts candidate algebraic relations at a single anchor and
then verifies the whole relation across a multi-task corpus.  The relation
catalog is a *declared relation grammar*, not the two PRIM-29 templates.  The
system selects/rejects/refines relations from evidence; it does not receive the
hidden generator or family names.  This is deliberately reported as
grammar-relative schema discovery, not open-ended grammar invention.
"""
from __future__ import annotations

import math

from cain.meta_evo_v10.prim30_core import (
    BASE, BASE_NAMES, Ctx, atomic_factors, canonical_name, eval_expr,
    program_matches, strip_hidden, visible_pairs,
)

RELATION_NAMES = [
    "SELF_DIAG", "FIXED_FACTOR", "AFFINE_SQ", "SQ_PLUS_U2", "NESTED",
    "SQUARE_OF_SUM", "SQ_PLUS_C", "AFFINE_SQ_LIN", "SQ_MINUS_U2",
    "PROD_PLUS_LIN",
]
KNOWN_CATALOG = {"SELF_DIAG", "FIXED_FACTOR"}
NOVEL_RELATIONS = [r for r in RELATION_NAMES if r not in KNOWN_CATALOG]

C_BOUND = 12
COEF_BOUND = 3


def _vals(basis, x, ctx: Ctx):
    out = []
    for nm, k, fn in basis:
        out.append(fn(x))
        ctx.ops.add(1)
    return out


def _by_value(basis, vals):
    d = {}
    for i, v in enumerate(vals):
        d.setdefault(v, []).append(i)
    return d


def _is_square(v):
    if v < 0:
        return None
    t = math.isqrt(v)
    return t if t * t == v else None


def _signed(v):
    """Both roots of t^2 = v^2 are legitimate for squared relations."""
    return [v] if v == 0 else [v, -v]


def anchor_candidates(relation: str, y0, basis, vals, byval, fixed=None, ctx: Ctx = None):
    """All relation instances consistent with one anchor equation.

    fixed carries parameters that must be constant across a corpus (u for
    FIXED_FACTOR, c for SQ_PLUS_C, c1/c2 for AFFINE_SQ_LIN).
    """
    fixed = fixed or {}
    out = []
    add = out.append
    if ctx is None:
        ctx = Ctx()

    if relation == "SELF_DIAG":
        t = _is_square(y0)
        if t is not None:
            for tt in _signed(t):
                for i in byval.get(tt, ()):
                    add({"schema": "SELF_DIAG", "T": basis[i][0]})
    elif relation == "FIXED_FACTOR":
        us = [fixed["u"]] if "u" in fixed else BASE_NAMES
        for u in us:
            u0 = fixed.get("_u0", {}).get(u)
            if not u0 or y0 % u0:
                continue
            q = y0 // u0
            for i in byval.get(q, ()):
                add({"schema": "FIXED_FACTOR", "u": u, "T": basis[i][0]})
    elif relation == "AFFINE_SQ":
        # t^2 + t = y0  ->  t = (-1 + sqrt(1+4y0))/2
        disc = 1 + 4 * y0
        s = _is_square(disc)
        if s is not None and (s - 1) % 2 == 0:
            t = (s - 1) // 2
            for tt in (t, -1 - t):
                for i in byval.get(tt, ()):
                    add({"schema": "AFFINE_SQ", "T": basis[i][0]})
    elif relation == "SQ_PLUS_U2":
        for v, idxs in byval.items():
            if v == 0 or v * v > y0:
                continue
            sq = _is_square(y0 - v * v)
            if sq is None:
                continue
            for i in idxs:
                for ss in _signed(sq):
                    for j in byval.get(ss, ()):
                        add({"schema": "SQ_PLUS_U2", "T": basis[i][0], "u": basis[j][0]})
    elif relation == "NESTED":
        for v, idxs in byval.items():
            if v == 0 or y0 % v:
                continue
            t2 = y0 // v
            if t2 < 0:
                continue
            sq = _is_square(t2)
            if sq is None:
                continue
            for ss in _signed(sq):
                for i in byval.get(ss, ()):
                    for j in idxs:
                        add({"schema": "NESTED", "T": basis[i][0], "u": basis[j][0]})
    elif relation == "SQUARE_OF_SUM":
        s = _is_square(y0)
        if s is not None:
            for ss in _signed(s):
                for v, idxs in byval.items():
                    for i in idxs:
                        for j in byval.get(ss - v, ()):
                            add({"schema": "SQUARE_OF_SUM",
                                 "f": basis[i][0], "g": basis[j][0]})
    elif relation == "SQ_PLUS_C":
        cs = [fixed["c"]] if "c" in fixed else range(-C_BOUND, C_BOUND + 1)
        for c in cs:
            if c == 0:
                continue
            sq = _is_square(y0 - c)
            if sq is None:
                continue
            for tt in _signed(sq):
                for i in byval.get(tt, ()):
                    add({"schema": "SQ_PLUS_C", "T": basis[i][0], "c": int(c)})
    elif relation == "AFFINE_SQ_LIN":
        c1s = [fixed["c1"]] if "c1" in fixed else range(1, COEF_BOUND + 1)
        c2s = [fixed["c2"]] if "c2" in fixed else range(-COEF_BOUND, COEF_BOUND + 1)
        for c1 in c1s:
            for c2 in c2s:
                if c2 == 0:
                    continue
                for u in BASE_NAMES:
                    u0 = fixed.get("_u0", {}).get(u)
                    if u0 is None:
                        continue
                    rem = y0 - c2 * u0
                    if rem % c1:
                        continue
                    sq = _is_square(rem // c1)
                    if sq is None:
                        continue
                    for tt in _signed(sq):
                        for i in byval.get(tt, ()):
                            add({"schema": "AFFINE_SQ_LIN", "T": basis[i][0],
                                 "u": u, "c1": int(c1), "c2": int(c2)})
    elif relation == "SQ_MINUS_U2":
        for v, idxs in byval.items():
            if v == 0:
                continue
            sq = _is_square(y0 + v * v)
            if sq is None:
                continue
            for ss in _signed(sq):
                for i in byval.get(ss, ()):
                    for j in idxs:
                        add({"schema": "SQ_MINUS_U2", "T": basis[i][0], "u": basis[j][0]})
    elif relation == "PROD_PLUS_LIN":
        for u in BASE_NAMES:
            u0 = fixed.get("_u0", {}).get(u)
            if u0 is None or u0 == 0:
                continue
            for w in BASE_NAMES:
                w0 = fixed.get("_u0", {}).get(w)
                if w0 is None or w0 == 0:
                    continue
                cs = [fixed["c"]] if "c" in fixed else range(-COEF_BOUND, COEF_BOUND + 1)
                for c in cs:
                    if c == 0:
                        continue
                    rem = y0 - c * w0
                    if rem % u0:
                        continue
                    q = rem // u0
                    for i in byval.get(q, ()):
                        add({"schema": "PROD_PLUS_LIN", "T": basis[i][0],
                             "u": u, "w": w, "c": int(c)})
    return out


def _fixed_key(prog):
    s = prog["schema"]
    if s == "FIXED_FACTOR":
        return ("FIXED_FACTOR", prog["u"])
    if s == "SQ_PLUS_C":
        return ("SQ_PLUS_C", prog["c"])
    if s == "AFFINE_SQ_LIN":
        return ("AFFINE_SQ_LIN", prog["c1"], prog["c2"])
    if s == "PROD_PLUS_LIN":
        return ("PROD_PLUS_LIN", prog["c"])
    return (s,)


def _candidates_for_task(relation, task, basis, ctx: Ctx, fixed=None):
    vis = visible_pairs(strip_hidden(task))
    # choose an anchor with y != 0, preferring one where required features are nonzero
    for p0 in range(len(vis)):
        x0, y0 = vis[p0]
        if y0 == 0:
            continue
        vals = _vals(basis, x0, ctx)
        byval = _by_value(basis, vals)
        fx = {u: BASE[u](x0) for u in BASE_NAMES}
        ctx.ops.add(len(BASE_NAMES))
        f2 = dict(fixed or {})
        f2["_u0"] = fx
        cands = anchor_candidates(relation, y0, basis, vals, byval, fixed=f2, ctx=ctx)
        out = []
        for p in cands:
            p["kind"] = "schema"
            ctx.ops.add(len(vis))
            if program_matches(p, vis):
                out.append(p)
        if out:
            return out
    return []


def mine_relation_ranked(corpus_tasks, basis, ctx: Ctx, relations=None,
                         allow_novel=True, max_ranked: int = 8):
    """Return every relation that explains the corpus, simplest first."""
    relations = relations or RELATION_NAMES
    if not allow_novel:
        relations = [r for r in relations if r in KNOWN_CATALOG]
    diagnostics = []
    successes = []
    for rel in relations:
        task0 = corpus_tasks[0]
        vis0 = visible_pairs(strip_hidden(task0))
        keys = {}
        for (x0, y0) in vis0:
            if y0 == 0:
                continue
            vals0 = _vals(basis, x0, ctx)
            byval0 = _by_value(basis, vals0)
            fx0 = {u: BASE[u](x0) for u in BASE_NAMES}
            ctx.ops.add(len(BASE_NAMES))
            seed_cands = anchor_candidates(rel, y0, basis, vals0, byval0,
                                           fixed={"_u0": fx0}, ctx=ctx)
            for p in seed_cands:
                keys.setdefault(_fixed_key(p), p)
            if keys and rel in ("SELF_DIAG", "AFFINE_SQ", "SQ_PLUS_U2", "NESTED",
                                "SQUARE_OF_SUM", "SQ_MINUS_U2"):
                break
        for fk, p0 in keys.items():
            fixed = {}
            if p0["schema"] == "FIXED_FACTOR":
                fixed["u"] = p0["u"]
            elif p0["schema"] == "SQ_PLUS_C":
                fixed["c"] = p0["c"]
            elif p0["schema"] == "AFFINE_SQ_LIN":
                fixed["c1"], fixed["c2"] = p0["c1"], p0["c2"]
            elif p0["schema"] == "PROD_PLUS_LIN":
                fixed["c"] = p0["c"]
            progs = []
            ok = True
            for t in corpus_tasks:
                cs = _candidates_for_task(rel, t, basis, ctx, fixed=fixed)
                if not cs:
                    ok = False
                    break
                progs.append(cs[0])
            if ok:
                n_fixed = len(fixed)
                score = (n_fixed, RELATION_NAMES.index(rel))
                diagnostics.append({"relation": rel, "fixed": fk, "ok": True,
                                    "n_fixed": n_fixed})
                successes.append((score, rel, fk, progs))
            else:
                diagnostics.append({"relation": rel, "fixed": fk, "ok": False})
    successes.sort(key=lambda s: s[0])
    return successes[:max_ranked], diagnostics


def mine_relation(corpus_tasks, basis, ctx: Ctx, relations=None, allow_novel=True):
    successes, diagnostics = mine_relation_ranked(corpus_tasks, basis, ctx,
                                                  relations, allow_novel)
    if not successes:
        return None, None, None, diagnostics
    _score, rel, fk, progs = successes[0]
    return rel, fk, progs, diagnostics


def mine_and_validate(train_tasks, val_task, basis, ctx: Ctx,
                      relations=None, allow_novel=True):
    """propose -> evaluate on a validation task -> accept/reject -> try next."""
    successes, diagnostics = mine_relation_ranked(train_tasks, basis, ctx,
                                                  relations, allow_novel)
    attempts = []
    for score, rel, fk, progs in successes:
        vctx = Ctx(cap=ctx.ops.cap)
        prog = apply_relation(rel, fk, val_task, basis, vctx)
        ctx.ops.add(vctx.ops.n)
        ok = bool(prog and program_matches(prog, visible_pairs(strip_hidden(val_task))))
        attempts.append({"relation": rel, "fixed": fk, "accepted": ok,
                         "val_ops": vctx.ops.n})
        if ok:
            return rel, fk, prog, {"attempts": attempts, "diagnostics": diagnostics}
    return None, None, None, {"attempts": attempts, "diagnostics": diagnostics}


def apply_relation(relation, fixed_key, task, basis, ctx: Ctx):
    """Use an induced relation on a fresh task; returns (program, ops_ok)."""
    fixed = {}
    if relation == "FIXED_FACTOR":
        fixed["u"] = fixed_key[1]
    elif relation == "SQ_PLUS_C":
        fixed["c"] = fixed_key[1]
    elif relation == "AFFINE_SQ_LIN":
        fixed["c1"], fixed["c2"] = fixed_key[1], fixed_key[2]
    elif relation == "PROD_PLUS_LIN":
        fixed["c"] = fixed_key[1]
    vis = visible_pairs(strip_hidden(task))
    for p0 in range(len(vis)):
        x0, y0 = vis[p0]
        if y0 == 0:
            continue
        vals = _vals(basis, x0, ctx)
        byval = _by_value(basis, vals)
        fx = {u: BASE[u](x0) for u in BASE_NAMES}
        ctx.ops.add(len(BASE_NAMES))
        f2 = dict(fixed)
        f2["_u0"] = fx
        cands = anchor_candidates(relation, y0, basis, vals, byval, fixed=f2, ctx=ctx)
        for p in cands:
            p["kind"] = "schema"
            ctx.ops.add(len(vis))
            if program_matches(p, vis):
                return p
    return None


# ---------------------------------------------------------------------------
# Novelty classification (instance vs schema family vs term vs primitive)
# ---------------------------------------------------------------------------

MULTIPLICATIVE_RELATIONS = {"SELF_DIAG", "FIXED_FACTOR", "NESTED"}


def _witnesses(n=24, seed=90210):
    import random
    rng = random.Random(seed)
    out = []
    for _ in range(n):
        out.append([rng.randint(-9, 9) for _ in range(rng.randint(1, 20))])
    return out


def catalog_equivalent(prog, basis, witnesses, ctx: Ctx):
    """Finite witness test against the two PRIM-29 templates.

    Not a proof of non-equivalence; a failure to find an equivalent catalog
    program on 24 independent inputs is reported as witness-level novelty.
    """
    from cain.meta_evo_v10.prim30_core import eval_program
    target = [eval_program(prog, x) for x in witnesses]
    ctx.ops.add(len(witnesses))
    # SELF_DIAG(t)
    for _nm, _k, fn in basis:
        ok = True
        for x, y in zip(witnesses, target):
            ctx.ops.add(2)
            if fn(x) * fn(x) != y:
                ok = False
                break
        if ok:
            return "SELF_DIAG"
    # FIXED_FACTOR(u, t)
    for u in BASE_NAMES:
        for _nm, _k, fn in basis:
            ok = True
            for x, y in zip(witnesses, target):
                ctx.ops.add(3)
                if BASE[u](x) * fn(x) != y:
                    ok = False
                    break
            if ok:
                return f"FIXED_FACTOR:{u}"
    return None


def classify_relation(relation, prog, basis, ctx: Ctx, witnesses=None):
    witnesses = witnesses or _witnesses()
    if relation in KNOWN_CATALOG:
        return {"class": "KNOWN_SCHEMA", "novel": False, "relation": relation}
    if relation in MULTIPLICATIVE_RELATIONS:
        return {"class": "NEW_TERM", "novel": False, "relation": relation,
                "reason": "multiplicative monomial composition of declared factors"}
    eq = catalog_equivalent(prog, basis, witnesses, ctx)
    if eq is not None:
        return {"class": "EQUIVALENT_TO_CATALOG", "novel": False,
                "relation": relation, "equivalent_to": eq}
    return {"class": "NEW_SCHEMA_FAMILY", "novel": True, "relation": relation}


def random_relation_program(relation, task, basis, seed, ctx: Ctx):
    """Random-relation control: pick a random instance, do not fit by evidence."""
    import random
    rng = random.Random(seed)
    vis = visible_pairs(strip_hidden(task))
    x0, y0 = vis[0]
    vals = _vals(basis, x0, ctx)
    byval = _by_value(basis, vals)
    fx = {u: BASE[u](x0) for u in BASE_NAMES}
    ctx.ops.add(len(BASE_NAMES))
    cands = anchor_candidates(relation, y0, basis, vals, byval,
                              fixed={"_u0": fx}, ctx=ctx)
    if not cands:
        return None
    p = rng.choice(cands)
    p["kind"] = "schema"
    return p
