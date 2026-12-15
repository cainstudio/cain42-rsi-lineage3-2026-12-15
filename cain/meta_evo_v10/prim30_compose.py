"""Recursive operator composition (Objective E).

PRIM-30 found that adding factors to a monomial is NOT genuine recursive depth:
the declared basis already contains all pair products, so a 6-factor monomial is
reachable from C0 + P1 as P1 * (pair).  This module therefore tests genuine
operator nesting:

    level 0: T
    level 1: SQ(T)          = T^2
    level 2: AFF(T)         = T^2 + T
    level 3: AFF(AFF(T))    = (T^2+T)^2 + (T^2+T)
    level 4: AFF(AFF(AFF(T)))

Two mechanisms are compared:

1. `discover_operator_sequence` - adaptive-depth flat search over operator
   sequences.  It discovers the required depth by trying 1, 2, 3, ... layers.
2. `grow_composition_library` - generation-recursive compounding.  Programs
   verified at generation g become primitives for generation g+1.

The second mechanism is the PRIM-30 successor to PRIM-29's term-only
`RecursiveG2Compounder`.
"""
from __future__ import annotations

import itertools
import math

from cain.meta_evo_v10.prim30_core import (
    BASE, BASE_NAMES, Ctx, PRIMITIVES, eval_expr, program_matches,
    strip_hidden, visible_pairs,
)
from cain.meta_evo_v10.prim30_discovery import discover_exact_quotient

OPS_BASE = ("AFF", "SQ")


def _base_prog(name):
    return {"kind": "monomial", "expr": name}


def apply_op(op, inner, u=None):
    p = {"kind": "compose", "op": op, "inner": inner}
    if u is not None:
        p["u"] = u
    return p


def _prog_key(prog):
    if prog.get("kind") == "monomial":
        return ("M", prog["expr"])
    if prog.get("kind") == "primitive":
        return ("P", prog["op"], tuple(prog.get("terms", [])))
    return ("C", prog.get("op"), _prog_key(prog["inner"]), prog.get("u"))


def _prog_depth(prog):
    d = 0
    while prog.get("kind") == "compose":
        d += 1
        prog = prog["inner"]
    return d


def _verify(prog, pairs):
    try:
        return all(eval_program_safe(prog, x) == y for x, y in pairs)
    except Exception:
        return False


def eval_program_safe(prog, x):
    from cain.meta_evo_v10.prim30_core import eval_program
    return eval_program(prog, x)


def discover_operator_sequence(task, basis, ctx: Ctx, max_depth: int = 4,
                               ops=OPS_BASE, primitives=(), max_candidates=20000):
    """Adaptive-depth flat search: try 1, 2, ... operator layers.

    Returns (program, depth) or (None, None).  The required depth is discovered
    by fitting and verification, not passed as a template.
    """
    vis = visible_pairs(strip_hidden(task))
    # level 0 / monomial base
    r = discover_exact_quotient(basis, [task], ctx)
    if r and program_matches(r[0][1], vis):
        return r[0][1], 0
    x0, y0 = vis[0]
    vals = []
    for nm, _k, fn in basis:
        vals.append((nm, fn(x0)))
        ctx.ops.add(1)
    prim_vals = []
    for op in primitives:
        prim_vals.append((op, PRIMITIVES[op](x0)))
        ctx.ops.add(1)
    tried = 0
    for depth in range(1, max_depth + 1):
        for seq in itertools.product(ops, repeat=depth):
            tried += 1
            if tried > max_candidates:
                return None, None
            # compose anchor values for every base term
            for nm, v in vals:
                ctx.ops.add(depth)
                cur = v
                for op in reversed(seq):
                    if op == "AFF":
                        cur = cur * cur + cur
                    elif op == "SQ":
                        cur = cur * cur
                    else:
                        raise ValueError(op)
                if cur != y0:
                    continue
                prog = _base_prog(nm)
                for op in reversed(seq):
                    prog = apply_op(op, prog)
                if _verify(prog, vis):
                    ctx.ops.add(len(vis))
                    return prog, depth
            for op, v in prim_vals:
                ctx.ops.add(depth)
                cur = v
                for o in reversed(seq):
                    cur = cur * cur + cur if o == "AFF" else cur * cur
                if cur != y0:
                    continue
                prog = {"kind": "primitive", "op": op, "terms": []}
                for o in reversed(seq):
                    prog = apply_op(o, prog)
                if _verify(prog, vis):
                    ctx.ops.add(len(vis))
                    return prog, depth
    return None, None


def grow_composition_library(train_tasks_by_level, basis, ctx: Ctx,
                             max_level: int = 3, ops=("AFF", "SQ"),
                             seed_programs=None, max_per_level: int = 4096):
    """Generation-recursive compounding.

    train_tasks_by_level[g] are tasks requiring g operator layers.  Each
    verified program becomes a primitive for generation g+1.
    """
    lib = list(seed_programs or [_base_prog(nm) for nm, _k, _fn in basis])
    lib = lib[:max(len(lib), 1)]
    gens = []
    for level in range(1, max_level + 1):
        tasks = train_tasks_by_level.get(level, [])
        new = []
        for t in tasks:
            vis = visible_pairs(strip_hidden(t))
            found = None
            for base in lib:
                for op in ops:
                    cand = apply_op(op, base)
                    ctx.ops.add(len(vis))
                    if program_matches(cand, vis):
                        found = cand
                        break
                if found:
                    break
            if found is not None:
                new.append(found)
                ctx.ops.add(len(vis))
        # dedupe and keep the most recent level at the front
        seen = set()
        keep = []
        for p in new:
            k = _prog_key(p)
            if k not in seen:
                seen.add(k)
                keep.append(p)
        gens.append({"level": level, "discovered": len(keep)})
        lib = keep + lib
        if len(lib) > max_per_level * (level + 1):
            lib = lib[:max_per_level * (level + 1)]
    return lib, gens


def apply_composition_library(lib, task, ctx: Ctx, ops=("AFF", "SQ"),
                              max_extra_layers: int = 2):
    """Use an inherited program library on a fresh task."""
    vis = visible_pairs(strip_hidden(task))
    # exact match by an existing program
    for p in lib:
        ctx.ops.add(len(vis))
        if program_matches(p, vis):
            return p
    # one or two new operator layers over inherited programs
    frontier = list(lib)
    for _layer in range(max_extra_layers):
        nxt = []
        for base in frontier:
            for op in ops:
                cand = apply_op(op, base)
                ctx.ops.add(len(vis))
                if program_matches(cand, vis):
                    return cand
                nxt.append(cand)
        frontier = nxt
        if len(frontier) > 512:
            frontier = frontier[:512]
    return None


# ---------------------------------------------------------------------------
# Ground-truth nested families
# ---------------------------------------------------------------------------

def nested_aff_fn(a, b, level: int):
    """level 0: T; 1: T^2; 2: T^2+T; 3: AFF(AFF(T)); ..."""
    def fn(x):
        z = BASE[a](x) * BASE[b](x)
        if level == 0:
            return z
        if level == 1:
            return z * z
        z = z * z + z
        for _ in range(level - 2):
            z = z * z + z
        return z
    return fn


def mixed_nested_fn(a, b, u):
    def fn(x):
        T = BASE[a](x) * BASE[b](x)
        W = T * T + T
        return W * W + W * BASE[u](x)
    return fn


def stateful_nested_fn(op, level=2):
    def fn(x):
        z = PRIMITIVES[op](x)
        for _ in range(level):
            z = z * z + z
        return z
    return fn
