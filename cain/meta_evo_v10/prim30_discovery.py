"""RSI-PRIM-30 discovery engines.

All engines share one honest operation counter (prim30_core.Ctx).
The new mechanism is `discover_brq` (Bounded-Residual Quotient): a single-anchor
value index with a tolerance window, lazy verification, and explicit residual
model selection (exact / constant / linear-in-a-base-feature / sparse-support).

Nothing here reads `hidden_eval`.
"""
from __future__ import annotations

import bisect
import itertools
import math
import random

from cain.meta_evo_v10.prim30_core import (
    BASE, BASE_NAMES, Ctx, atomic_factors, canonical_name, combine_factors,
    eval_expr, program_matches, visible_pairs, strip_hidden,
)

RESIDUAL_MODELS = ("exact", "const", "linear", "sparse")


def _vis(tasks):
    return [visible_pairs(strip_hidden(t)) for t in tasks]


def _anchor(vis, ctx: Ctx):
    for i, (_x, y) in enumerate(vis[0]):
        ctx.ops.add(1)
        if y != 0:
            return i
    return -1


def _check_pair(fa, fb, vis_list, ctx: Ctx, skip=(-1, -1)):
    for ti, vis in enumerate(vis_list):
        for ei, (x, y) in enumerate(vis):
            if (ti, ei) == skip:
                continue
            va = fa(x)
            vb = fb(x)
            ctx.ops.add(3)  # two evaluations + multiply/compare
            if va * vb != y:
                return False
    return True


def _mk_monomial(factors):
    return {"kind": "monomial", "expr": canonical_name(factors)}


def discover_exact_quotient(basis, tasks, ctx: Ctx, max_results: int = 1,
                            cost_cap: int | None = None):
    """PRIM-29-style exact 1-probe quotient factorization."""
    vis = _vis(tasks)
    p0 = _anchor(vis, ctx)
    if p0 < 0:
        return []
    x0, y0 = vis[0][p0]
    vals = []
    for _nm, _k, fn in basis:
        vals.append(fn(x0))
        ctx.ops.add(1)
    idx = {}
    for i, v in enumerate(vals):
        ctx.ops.add(1)
        if v != 0:
            idx.setdefault(v, []).append(i)
    found = []
    seen = set()
    n = len(basis)
    for i in range(n):
        v = vals[i]
        ctx.ops.add(1)
        if v == 0 or y0 % v != 0:
            continue
        q = y0 // v
        ctx.ops.add(1)
        for j in idx.get(q, ()):
            if j < i:
                continue
            key = combine_factors(basis[i][0], basis[j][0])
            if key in seen:
                continue
            if _check_pair(basis[i][2], basis[j][2], vis, ctx, skip=(0, p0)):
                seen.add(key)
                found.append((key, _mk_monomial(key)))
                if len(found) >= max_results:
                    return found
            if cost_cap is not None and ctx.ops.n > cost_cap:
                return found
    return found


def discover_precomp_brute(basis, tasks, ctx: Ctx, max_results: int = 1,
                           cost_cap: int | None = None):
    """Strongest fair O(|C|^2) exact pair scan on the same anchor."""
    vis = _vis(tasks)
    p0 = _anchor(vis, ctx)
    if p0 < 0:
        return []
    x0, y0 = vis[0][p0]
    vals = []
    for _nm, _k, fn in basis:
        vals.append(fn(x0))
        ctx.ops.add(1)
    found = []
    seen = set()
    n = len(basis)
    for i in range(n):
        vi = vals[i]
        for j in range(i, n):
            ctx.ops.add(1)
            if vi * vals[j] != y0:
                continue
            key = combine_factors(basis[i][0], basis[j][0])
            if key in seen:
                continue
            if _check_pair(basis[i][2], basis[j][2], vis, ctx, skip=(0, p0)):
                seen.add(key)
                found.append((key, _mk_monomial(key)))
                if len(found) >= max_results:
                    return found
            if cost_cap is not None and ctx.ops.n > cost_cap:
                return found
    return found


# ---------------------------------------------------------------------------
# Bounded-residual quotient (BRQ)
# ---------------------------------------------------------------------------

def _fit_residual(xs, r, B, models, max_support, ctx: Ctx, base=None, base_names=None):
    base = base or BASE
    base_names = base_names or BASE_NAMES
    """Return (model_dict, cost_rank) or None.  All comparisons are charged."""
    # exact
    if "exact" in models:
        ok = True
        for v in r:
            ctx.ops.add(1)
            if v != 0:
                ok = False
                break
        if ok:
            return {"model": "exact"}, 0
    # constant
    if "const" in models and r:
        c = r[0]
        if abs(c) <= B:
            ok = True
            for v in r:
                ctx.ops.add(1)
                if v != c:
                    ok = False
                    break
            if ok:
                return {"model": "const", "c": int(c)}, 1
    # linear in one declared base feature
    if "linear" in models and r:
        for u in base_names:
            # estimate the coefficient at the first example where u != 0
            k0 = None
            for k in range(len(r)):
                ctx.ops.add(1)
                if base[u](xs[k]) != 0:
                    k0 = k
                    break
            if k0 is None:
                continue
            u0 = base[u](xs[k0])
            if r[k0] % u0 != 0:
                continue
            c = r[k0] // u0
            ctx.ops.add(1)
            if abs(c) > B:
                continue
            ok = True
            for k, v in enumerate(r):
                ctx.ops.add(2)
                if abs(c * base[u](xs[k])) > B or v != c * base[u](xs[k]):
                    ok = False
                    break
            if ok:
                return {"model": "linear", "u": u, "c": int(c)}, 2
    # sparse support
    if "sparse" in models:
        nz = 0
        ok = True
        for v in r:
            ctx.ops.add(1)
            if v != 0:
                nz += 1
                if abs(v) > B or nz > max_support:
                    ok = False
                    break
        if ok:
            return {"model": "sparse", "support": int(nz)}, 3
    return None


def discover_brq(basis, tasks, ctx: Ctx, B: int = 0,
                 models=RESIDUAL_MODELS, max_support: int = 2,
                 max_results: int = 1, cost_cap: int | None = None,
                 permissive: bool = False, sort_desc: bool = False,
                 prune: bool = False, base=None, base_names=None):
    """Bounded-Residual Quotient.

    For each f in the basis, the anchor equation y0 = f0*g0 + r0 with |r0|<=B
    restricts g0 to a value window.  A sorted anchor index turns that window
    into a small candidate set.  Candidates are lazily verified on all visible
    examples and the residual is fitted to one of the declared residual models.

    B=0 with models=("exact",) is exactly the PRIM-29 quotient method, so the
    residual extension is a strict generalisation of the exact predecessor.
    """
    vis = _vis(tasks)
    p0 = _anchor(vis, ctx)
    if p0 < 0:
        return []
    x0, y0 = vis[0][p0]
    items = []
    for i, (nm, k, fn) in enumerate(basis):
        v = fn(x0)
        ctx.ops.add(1)
        items.append((v, i))
    # sorted index: building it is charged
    order = sorted(range(len(items)), key=lambda i: items[i][0])
    sorted_vals = [items[i][0] for i in order]
    ctx.ops.add(len(items))
    found = []
    seen = set()

    # Bigger |f0| gives a narrower quotient window, so try those first.
    scan = list(range(len(basis)))
    if sort_desc:
        scan.sort(key=lambda i: abs(items[i][0]), reverse=True)

    for i in scan:
        f0 = items[i][0]
        ctx.ops.add(1)
        if f0 == 0:
            continue
        # correctness-preserving pruning: if |f0| > |y0|+B then only g0=0 can
        # satisfy the bound, and that requires |y0|<=B.  Otherwise skip.
        if prune:
            ctx.ops.add(1)
            if abs(y0) > B and abs(f0) > abs(y0) + B:
                continue
        a = (y0 - B) / f0
        b = (y0 + B) / f0
        lo, hi = (a, b) if a <= b else (b, a)
        # integer values v with lo <= v <= hi
        left = bisect.bisect_left(sorted_vals, math.ceil(lo - 1e-12))
        right = bisect.bisect_right(sorted_vals, math.floor(hi + 1e-12))
        ctx.ops.add(2)
        if right - left > 4096:
            # pathological tolerance; refuse to turn into an unbounded scan
            right = left + 4096
        for oi in range(left, right):
            ctx.ops.add(1)
            j = order[oi]
            if j < i:
                continue
            g0 = items[j][0]
            r0 = y0 - f0 * g0
            ctx.ops.add(1)
            if abs(r0) > B:
                continue
            key = combine_factors(basis[i][0], basis[j][0])
            if key in seen:
                continue
            # lazy verification on the remaining visible examples
            xs = [x0]
            r = [r0]
            ok = True
            rest = [p for k2, p in enumerate(vis[0]) if k2 != p0]
            for (x, y) in rest:
                va = basis[i][2](x)
                vb = basis[j][2](x)
                ctx.ops.add(3)
                rr = y - va * vb
                if abs(rr) > B:
                    ok = False
                    break
                xs.append(x)
                r.append(rr)
            if not ok:
                continue
            if permissive:
                fit = ({"model": "permissive"}, 0)
            else:
                fit = _fit_residual(xs, r, B, models, max_support, ctx,
                                    base=base, base_names=base_names)
            if fit is None:
                continue
            model, rank = fit
            # verify the fitted residual model on every visible example
            if not _verify_residual(basis[i][2], basis[j][2], model, vis, ctx,
                                    max_support=max_support, base=base,
                                    base_names=base_names):
                continue
            seen.add(key)
            if permissive:
                model = {"model": "permissive"}
            prog = {"kind": "residual", "f": basis[i][0], "g": basis[j][0],
                    "residual": model}
            found.append((key, prog))
            if len(found) >= max_results:
                return found
        if cost_cap is not None and ctx.ops.n > cost_cap:
            return found
    return found


def _verify_residual(fa, fb, model, vis_list, ctx: Ctx, max_support: int = 2,
                     base=None, base_names=None):
    base = base or BASE
    base_names = base_names or BASE_NAMES
    if model.get("model") == "permissive":
        return True
    sparse_left = max_support if model.get("model") == "sparse" else -1
    for vis in vis_list:
        for x, y in vis:
            va = fa(x)
            vb = fb(x)
            ctx.ops.add(3)
            bv = va * vb
            m = model["model"]
            if m == "exact":
                pred = bv
            elif m == "const":
                pred = bv + model["c"]
            elif m == "linear":
                pred = bv + model["c"] * base[model["u"]](x)
                ctx.ops.add(2)
            elif m == "sparse":
                pred = bv
            else:
                return False
            if pred != y:
                if m == "sparse" and sparse_left > 0:
                    sparse_left -= 1
                    continue
                return False
    return True


def discover_residual_brute(basis, tasks, ctx: Ctx, B: int = 0,
                            models=RESIDUAL_MODELS, max_support: int = 2,
                            max_results: int = 1, cost_cap: int | None = None,
                            base=None, base_names=None):
    """Compute-heavy residual baseline: every pair, no anchor window."""
    vis = _vis(tasks)
    p0 = _anchor(vis, ctx)
    if p0 < 0:
        return []
    x0, y0 = vis[0][p0]
    vals = []
    for _nm, _k, fn in basis:
        vals.append(fn(x0))
        ctx.ops.add(1)
    found = []
    seen = set()
    n = len(basis)
    for i in range(n):
        for j in range(i, n):
            ctx.ops.add(1)
            key = combine_factors(basis[i][0], basis[j][0])
            if key in seen:
                continue
            xs, r = [], []
            for (x, y) in vis[0]:
                va = basis[i][2](x)
                vb = basis[j][2](x)
                ctx.ops.add(3)
                rr = y - va * vb
                if abs(rr) > B:
                    break
                xs.append(x)
                r.append(rr)
            if len(r) != len(vis[0]):
                continue
            fit = _fit_residual(xs, r, B, models, max_support, ctx,
                                base=base, base_names=base_names)
            if fit is None:
                continue
            model, _rank = fit
            if not _verify_residual(basis[i][2], basis[j][2], model, vis, ctx,
                                    base=base, base_names=base_names):
                continue
            seen.add(key)
            found.append((key, {"kind": "residual", "f": basis[i][0],
                                "g": basis[j][0], "residual": model}))
            if len(found) >= max_results:
                return found
            if cost_cap is not None and ctx.ops.n > cost_cap:
                return found
    return found


# ---------------------------------------------------------------------------
# 2-term exact linear composition
# ---------------------------------------------------------------------------

def discover_linear2(basis, tasks, ctx: Ctx, coef_range=range(-5, 6),
                     max_candidates: int = 64_000):
    """Exact integer 2-term solver y = c1*f + c2*g over the basis.

    Anchors on the first two examples, solves the 2x2 Cramer system for every
    candidate pair, then verifies.  Arbitrary-precision Python integers.
    """
    vis = _vis(tasks)
    if len(vis[0]) < 2:
        return []
    x0, y0 = vis[0][0]
    x1, y1 = vis[0][1]
    vals0 = []
    vals1 = []
    for _nm, _k, fn in basis:
        vals0.append(fn(x0))
        vals1.append(fn(x1))
        ctx.ops.add(2)
    n = len(basis)
    lo_c, hi_c = min(coef_range), max(coef_range)
    seen = set()
    tried = 0
    for i in range(n):
        for j in range(i, n):
            tried += 1
            ctx.ops.add(1)
            if tried > max_candidates:
                return []
            det = vals0[i] * vals1[j] - vals0[j] * vals1[i]
            ctx.ops.add(3)
            if det == 0:
                continue
            a_num = y0 * vals1[j] - y1 * vals0[j]
            b_num = vals0[i] * y1 - vals1[i] * y0
            ctx.ops.add(4)
            if a_num % det or b_num % det:
                continue
            a, b = a_num // det, b_num // det
            if not (lo_c <= a <= hi_c and lo_c <= b <= hi_c):
                continue
            if a == 0 and b == 0:
                continue
            terms = []
            if a:
                terms.append([basis[i][0], int(a)])
            if b:
                terms.append([basis[j][0], int(b)])
            prog = {"kind": "linear", "terms": terms}
            if program_matches(prog, vis[0]):
                ctx.ops.add(len(vis[0]))
                key = tuple(sorted((t[0], t[1]) for t in terms))
                if key in seen:
                    continue
                seen.add(key)
                return [(key, prog)]
    return []


# ---------------------------------------------------------------------------
# Two-template schema induction (PRIM-29 catalog, frozen control)
# ---------------------------------------------------------------------------

def induce_schema_two(terms):
    """Induce one of the two PRIM-29 templates from discovered canonical terms."""
    counts_self = 0
    fixed_counts = {}
    for key, _prog in terms:
        mult = {}
        for f in key:
            mult[f] = mult.get(f, 0) + 1
        if mult and all(v % 2 == 0 for v in mult.values()):
            counts_self += 1
        for f, c in mult.items():
            if c >= 1:
                rest = list(key)
                rest.remove(f)
                if rest:
                    fixed_counts[f] = fixed_counts.get(f, 0) + 1
    cands = [("SELF_DIAG", counts_self)]
    for u, c in fixed_counts.items():
        cands.append((f"FIXED_FACTOR:{u}", c))
    cands.sort(key=lambda kv: (-kv[1], kv[0]))
    schema, support = cands[0]
    return {"schema": schema, "support": support / max(1, len(terms)),
            "counts": dict(cands), "n_terms": len(terms)}


def _schema_program(schema: str, basis, x0, y0, ctx: Ctx):
    """Find a schema instance at the anchor. Returns program or None."""
    idx = {}
    for i, (nm, k, fn) in enumerate(basis):
        v = fn(x0)
        ctx.ops.add(1)
        idx.setdefault(v, []).append(i)
    if schema == "SELF_DIAG":
        t = math.isqrt(y0) if y0 >= 0 else -1
        ctx.ops.add(1)
        if t >= 0 and t * t == y0:
            for i in idx.get(t, ()):
                return {"kind": "schema", "schema": "SELF_DIAG", "T": basis[i][0]}
    elif schema.startswith("FIXED_FACTOR:"):
        u = schema.split(":", 1)[1]
        u0 = BASE[u](x0)
        ctx.ops.add(1)
        if u0 and y0 % u0 == 0:
            q = y0 // u0
            for i in idx.get(q, ()):
                return {"kind": "schema", "schema": "FIXED_FACTOR",
                        "u": u, "T": basis[i][0]}
    return None


def discover_schema_two(schema_info, basis, tasks, ctx: Ctx, fallback=True):
    schema = schema_info["schema"]
    vis = _vis(tasks)
    p0 = _anchor(vis, ctx)
    if p0 < 0:
        return []
    x0, y0 = vis[0][p0]
    prog = _schema_program(schema, basis, x0, y0, ctx)
    if prog is not None and program_matches(prog, vis[0]):
        ctx.ops.add(len(vis[0]))
        return [(("schema", schema), prog)]
    if fallback:
        return discover_exact_quotient(basis, tasks, ctx)
    return []


# ---------------------------------------------------------------------------
# New primitive application
# ---------------------------------------------------------------------------

def primitive_program(op: str, terms=None):
    return {"kind": "primitive", "op": op, "terms": terms or []}


def discover_with_primitive(op, basis, tasks, ctx: Ctx, max_terms: int = 2):
    """Solve y = op(x) * g(x) or y = op(x) for a declared primitive op."""
    from cain.meta_evo_v10.prim30_core import PRIMITIVES
    fn = PRIMITIVES[op]
    vis = _vis(tasks)
    for p0 in range(len(vis[0])):
        x0, y0 = vis[0][p0]
        v0 = fn(x0)
        ctx.ops.add(1)
        if v0 == y0:
            prog = primitive_program(op)
            if program_matches(prog, vis[0]):
                ctx.ops.add(len(vis[0]))
                return [(("prim", op), prog)]
        if v0 == 0 or y0 % v0 != 0:
            continue
        q = y0 // v0
        ctx.ops.add(1)
        for nm, k, g in basis:
            ctx.ops.add(1)
            if g(x0) != q:
                continue
            prog = {"kind": "primitive", "op": op, "terms": [nm]}
            ok = True
            for x, y in vis[0]:
                ctx.ops.add(3)
                if fn(x) * g(x) != y:
                    ok = False
                    break
            if ok:
                return [(("prim", op, nm), prog)]
    return []
