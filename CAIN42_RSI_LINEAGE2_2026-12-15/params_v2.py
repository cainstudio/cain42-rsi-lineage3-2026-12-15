#!/usr/bin/env python3
"""RSI-LINEAGE-2 — parametric mechanism families over frozen CAIN-RSI-Bench v1.

Implements item 1 of the LINEAGE-1 (C_COMPUTE) "exact next objective": every tier's mechanism
becomes a parametric family with >= 9 options, so the genome space is >= 5^5 and one
generation of 12 evaluations cannot exhaust the neighbourhood.

Nothing here changes a task, a hidden label, a budget or a scoring rule: tasks come from the
frozen bench_v1.make_task, and every option is the frozen solver with a declared search order
or depth.  Options per tier:
  T1  order {FINE,C4,C8,C16,C32} x depth {64,128,256,589}                  = 20
  T2  kind {SINGLE,PAIR,FULL} x feature order {NAT,REV,MID}                =  9
  T3  kind {D1,D2,RAND} x primitive order {NAT,REV,ROT}                    =  9
  T4  order x depth (as T1) x refuse {N,Y}                                 = 40
  T5  first statistic (7) x tail block order {G,S}                         = 14
Genome space: 20*9*9*40*14 = 907,200.

Neighbourhood (item 2, inheritance causal by construction): a variant changes exactly ONE
parameter of ONE tier by one declared step (ordered params: +-1; categorical params: any other
value).  Later generations may only propose such variants of the inherited genome.
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
BENCH = HERE.parent / "CAIN42_RSI_LINEAGE1_BENCH_2026-12-14"
sys.path.insert(0, str(BENCH))
sys.path.insert(0, str(HERE.parent))
import bench_core as B  # noqa: E402  (frozen)
import bench_v1 as V    # noqa: E402  (frozen)

TIERS = V.TIERS
ORDERS = ("FINE", "C4", "C8", "C16", "C32")
DEPTHS = (64, 128, 256, 589)
KINDS2 = ("SINGLE", "PAIR", "FULL")
KINDS3 = ("D1", "D2", "RAND")
PERMS = ("NAT", "REV", "MID")          # tier-2 feature order
PPERMS = ("NAT", "REV", "ROT")         # tier-3 primitive order
T5_NAMES = ("edges", "maxdeg", "ncomp", "triangle", "len", "longest_run", "count_ab")
T5_TAIL = ("G", "S")

# parameter schema per tier: list of (name, values, ordered?)
SCHEMA = {
    1: [("order", ORDERS, True), ("depth", DEPTHS, True)],
    2: [("kind", KINDS2, True), ("perm", PERMS, False)],
    3: [("kind", KINDS3, True), ("perm", PPERMS, False)],
    4: [("order", ORDERS, True), ("depth", DEPTHS, True), ("refuse", ("N", "Y"), False)],
    5: [("first", T5_NAMES, False), ("tail", T5_TAIL, False)],
}


def options(tier):
    out = [()]
    for _, vals, _ in SCHEMA[tier]:
        out = [o + (v,) for o in out for v in vals]
    return [opt_name(tier, o) for o in out]


def opt_name(tier, vals):
    return f"T{tier}|" + "|".join(str(v) for v in vals)


def parse(name):
    parts = name.split("|")
    tier = int(parts[0][1:])
    vals = []
    for (_, values, _), raw in zip(SCHEMA[tier], parts[1:]):
        vals.append(next(v for v in values if str(v) == raw))
    return tier, tuple(vals)


OPTIONS = {t: options(t) for t in TIERS}


def neighbours(name):
    """All one-parameter, one-step variants of an option (the only moves a lineage may make)."""
    tier, vals = parse(name)
    out = []
    for i, (_, values, ordered) in enumerate(SCHEMA[tier]):
        k = values.index(vals[i])
        if ordered:
            steps = [k + d for d in (-1, 1) if 0 <= k + d < len(values)]
        else:
            steps = [j for j in range(len(values)) if j != k]
        for j in steps:
            v = list(vals); v[i] = values[j]
            out.append(opt_name(tier, tuple(v)))
    return out


# --- mapping of the frozen LINEAGE-1 mechanisms into the parametric space (for HUMAN_BEST etc.)
LEGACY = {
    "T1_FINE": "T1|FINE|589", "T1_C32": "T1|C32|589", "T1_SHALLOW": "T1|C8|128",
    "T2_SINGLE": "T2|SINGLE|NAT", "T2_PAIR": "T2|PAIR|NAT", "T2_FULL": "T2|FULL|NAT",
    "T3_D1": "T3|D1|NAT", "T3_D2": "T3|D2|NAT", "T3_RAND": "T3|RAND|NAT",
    "T4_DEEP": "T4|C32|589|N", "T4_SHALLOW": "T4|C8|128|N", "T4_REFUSE": "T4|C32|589|Y",
    "T5_GRAPH_FIRST": "T5|edges|G", "T5_STRING_FIRST": "T5|len|S",
    # T5_GENERIC (edges, len, maxdeg, ...) is not in the family; HUMAN_BEST uses its nearest
    # member T5|edges|G and the difference is measured and reported (legacy_equivalence_check).
}


# --------------------------------------------------------------------------- solvers
def _rank(seq):
    return {v: i for i, v in enumerate(seq)}


_FEAT_ORDER = {"NAT": list(range(1, 9)), "REV": list(range(8, 0, -1)),
               "MID": [4, 5, 3, 6, 2, 7, 1, 8]}
_PRIM_ORDER = {"NAT": list(V.PRIMS), "REV": list(reversed(list(V.PRIMS))),
               "ROT": list(V.PRIMS)[4:] + list(V.PRIMS)[:4]}


def _t2_cands(kind, perm):
    rk = _rank(_FEAT_ORDER[perm])
    base = V._t2_candidates(kind)          # frozen candidate set
    if perm == "NAT":
        return base                        # NAT = the frozen order, unchanged
    return sorted(base, key=lambda c: (rk[c[0]], rk[c[1]] if c[1] is not None else -1))


def _t3_cands(kind, perm):
    rk = _rank(_PRIM_ORDER[perm])
    base = V._t3_cands(kind)               # frozen candidate set (RAND = frozen 40-subset)
    if perm == "NAT":
        return base                        # NAT = the frozen order, unchanged
    return sorted(base, key=lambda c: (c[1] is not None, rk[c[0]],
                                       rk[c[1]] if c[1] else -1))


def _t5_cands(first, tail):
    allc = {n: f for n, f in V._t5_cands("GEN")}   # frozen statistic implementations
    graph = [n for n in ("edges", "maxdeg", "ncomp", "triangle") if n != first]
    string = [n for n in ("len", "longest_run", "count_ab") if n != first]
    order = [first] + (graph + string if tail == "G" else string + graph)
    return [(n, allc[n]) for n in order]


def solve(task, name, pol, pats):
    tier, vals = parse(name)
    if tier in (1, 4):
        order, depth = vals[0], vals[1]
        refuse = tier == 4 and vals[2] == "Y"
        r = B.evaluate(task["obs"], pol, pats, {"order": order, "depth": depth})
        ops = r["labels"]
        if refuse and r["status"] == "no_witness":
            return {"ok": False, "ops": ops, "refused": True}
        return {"ok": bool(r["correct"]) and ops <= task["budget"], "ops": ops, "refused": False}
    if tier == 2:
        ops = 0
        for cand in _t2_cands(*vals):
            if ops > task["budget"]:
                return {"ok": False, "ops": ops, "refused": False}
            pred, n = V._t2_fit(task, cand, task["budget"] - ops)
            ops += n
            if pred is not None:
                return {"ok": all(pred(x) == y for x, y in task["hidden"]), "ops": ops,
                        "refused": False}
        return {"ok": False, "ops": ops, "refused": False}
    if tier == 3:
        ops = 0
        for p1, p2, r in _t3_cands(*vals):
            ops += 1
            if ops > task["budget"]:
                return {"ok": False, "ops": ops, "refused": False}

            def pred(xs, p1=p1, p2=p2, r=r):
                v = V.PRIMS[p2](xs) if p2 else xs
                return V.REDUCERS[r](V.PRIMS[p1](v))
            try:
                if all(pred(x) == y for x, y in task["visible"]):
                    return {"ok": all(pred(x) == y for x, y in task["hidden"]), "ops": ops,
                            "refused": False}
            except Exception:
                continue
        return {"ok": False, "ops": ops, "refused": False}
    ops = 0
    for _, f in _t5_cands(*vals):
        ops += 1
        if ops > task["budget"]:
            return {"ok": False, "ops": ops, "refused": False}
        try:
            if all(f(x) == y for x, y in task["visible"]):
                return {"ok": all(f(x) == y for x, y in task["hidden"]), "ops": ops,
                        "refused": False}
        except Exception:
            continue
    return {"ok": False, "ops": ops, "refused": False}


def legacy_equivalence_check(specs, pol, pats):
    """Each mapped legacy option must reproduce the frozen solver exactly (ok, ops, refused)."""
    bad = []
    for sp in specs:
        t = V.make_task(sp["tier"], sp["regime"], sp["seed"], sp["idx"])
        for legacy in V.MECHANISMS[sp["tier"]]:
            if legacy not in LEGACY:
                continue
            a = V.solve(t, legacy, pol, pats)
            b = solve(t, LEGACY[legacy], pol, pats)
            if (bool(a["ok"]), a["ops"], a["refused"]) != (bool(b["ok"]), b["ops"], b["refused"]):
                bad.append((sp, legacy, a, b))
    return bad
