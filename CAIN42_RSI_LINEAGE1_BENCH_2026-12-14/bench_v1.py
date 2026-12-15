#!/usr/bin/env python3
"""CAIN-RSI-Bench v1 — five tiers, frozen splits, mechanisms, and G0.

Tier 1 IDENTIFICATION   band declaration (the validated OBS substrate)
Tier 2 SCHEMA           integer linear feature combinations (single vs pair truths)
Tier 3 GRAMMAR          primitive composition + reducer (depth 1 vs depth 2)
Tier 4 COST/TIERING     band declaration under a tight label budget, with refusal
Tier 5 DOMAIN           structurally distinct graph/string statistics (dispatch)

Every task is deterministic from (tier, regime, seed, idx) and carries visible examples only;
hidden examples and the audit certificate are used for scoring, never shown to the solver.

A mechanism is a declared search over a program space with a charged op count.  A genome maps
observable buckets to mechanisms.  G0 is the declared default genome.
"""
from __future__ import annotations

import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import bench_core as B  # noqa: E402
from cain.meta_evo_v10 import multi_axis as M  # noqa: E402

TIERS = (1, 2, 3, 4, 5)
REGIMES = ("A", "B")
TASKS_PER_REGIME = 6
MECHANISMS = {
    1: ("T1_FINE", "T1_C32", "T1_SHALLOW"),
    2: ("T2_SINGLE", "T2_PAIR", "T2_FULL"),
    3: ("T3_D1", "T3_D2", "T3_RAND"),
    4: ("T4_DEEP", "T4_SHALLOW", "T4_REFUSE"),
    5: ("T5_GRAPH_FIRST", "T5_STRING_FIRST", "T5_GENERIC"),
}
BUDGETS = {1: 700, 2: 160, 3: 200, 4: 140, 5: 12}
G0_MECH = {1: "T1_C32", 2: "T2_PAIR", 3: "T3_D2", 4: "T4_SHALLOW", 5: "T5_GENERIC"}
BUCKETS = {"1": ("all",), "2": ("lo", "hi"), "3": ("lo", "hi"),
           "4": ("all",), "5": ("graph", "string")}


# --------------------------------------------------------------------------- features
def feats(xs):
    return [len(xs), sum(xs), min(xs), max(xs), sum(v * v for v in xs),
            sum(1 for v in xs if v > 0), sum(1 for v in xs if v < 0),
            sum(1 for v in xs if v == 0), max(xs) - min(xs)]


def _lst(rng, n=None):
    return [rng.randint(-9, 9) for _ in range(n or rng.randint(6, 14))]


# --------------------------------------------------------------------------- tier 2
def gen_t2(seed, regime, idx):
    rng = random.Random(f"benchv1|t2|{regime}|{seed}|{idx}")
    f = feats
    vis_x = [_lst(rng) for _ in range(8)]
    hid_x = [_lst(rng) for _ in range(12)]
    i = rng.randrange(1, 9)
    if regime == "A":
        fn = lambda xs, i=i: f(xs)[i]
    else:
        j = rng.choice([k for k in range(1, 9) if k != i])
        si, sj = rng.choice((-1, 1)), rng.choice((-1, 1))
        fn = lambda xs, i=i, j=j, a=si, b=sj: a * f(xs)[i] + b * f(xs)[j]
    return {"tier": 2, "regime": regime, "seed": seed, "idx": idx,
            "visible": [(x, fn(x)) for x in vis_x], "hidden": [(x, fn(x)) for x in hid_x],
            "budget": BUDGETS[2], "fn": fn,
            "bucket": "hi" if max(abs(y) for _, y in [(x, fn(x)) for x in vis_x]) > 40 else "lo"}


def _t2_candidates(kind):
    out = []
    if kind in ("SINGLE", "PAIR", "FULL"):
        idxs = range(1, 9) if kind == "SINGLE" else [(i, j) for i in range(1, 9)
                                                     for j in range(i + 1, 9)]
        for it in idxs:
            if kind == "SINGLE":
                pairs = [(it, None, c, 0) for c in (-1, 1)]
            else:
                pairs = [(it[0], it[1], a, b) for a in (-1, 1) for b in (-1, 1)]
            out.extend(pairs)
    if kind == "FULL":
        for i in range(1, 9):
            for c in (-2, -1, 0, 1, 2):
                if c:
                    out.append((i, None, c, 0))
        for i in range(1, 9):
            for j in range(i + 1, 9):
                for a in (-1, 1):
                    for b in (-1, 1):
                        out.append((i, j, a, b))
    return out


def _t2_fit(task, cand, budget):
    i, j, a, b = cand
    ops = 0

    def pred(xs):
        f = feats(xs)
        return a * f[i] + (b * f[j] if j is not None else 0)

    for x, y in task["visible"]:
        ops += 1
        if ops > budget:
            return None, ops
        if pred(x) != y:
            return None, ops
    return pred, ops


def solve_t2(task, mech):
    kind = {"T2_SINGLE": "SINGLE", "T2_PAIR": "PAIR", "T2_FULL": "FULL"}[mech]
    ops = 0
    for cand in _t2_candidates(kind):
        if ops > task["budget"]:
            return {"ok": False, "ops": ops, "refused": False}
        pred, n = _t2_fit(task, cand, task["budget"] - ops)
        ops += n
        if pred is not None:
            ok = all(pred(x) == y for x, y in task["hidden"])
            return {"ok": ok, "ops": ops, "refused": False}
    return {"ok": False, "ops": ops, "refused": False}


# --------------------------------------------------------------------------- tier 3
PRIMS = {
    "sort_asc": lambda xs: sorted(xs),
    "sort_desc": lambda xs: sorted(xs, reverse=True),
    "cumsum": lambda xs: [sum(xs[:i + 1]) for i in range(len(xs))],
    "diffs": lambda xs: [xs[i + 1] - xs[i] for i in range(len(xs) - 1)],
    "reverse": lambda xs: list(reversed(xs)),
    "square": lambda xs: [v * v for v in xs],
    "abs": lambda xs: [abs(v) for v in xs],
    "rle_values": lambda xs: [v for i, v in enumerate(xs) if i == 0 or v != xs[i - 1]],
}
REDUCERS = {"sum": sum, "max": max, "first": lambda xs: xs[0] if xs else 0}


def gen_t3(seed, regime, idx):
    rng = random.Random(f"benchv1|t3|{regime}|{seed}|{idx}")
    vis_x = [_lst(rng) for _ in range(8)]
    hid_x = [_lst(rng) for _ in range(12)]
    p1 = rng.choice(list(PRIMS))
    r = rng.choice(list(REDUCERS))
    if regime == "A":
        fn = lambda xs, p1=p1, r=r: REDUCERS[r](PRIMS[p1](xs))
    else:
        p2 = rng.choice([p for p in PRIMS if p != p1])
        fn = lambda xs, p1=p1, p2=p2, r=r: REDUCERS[r](PRIMS[p1](PRIMS[p2](xs)))
    vis = [(x, fn(x)) for x in vis_x]
    return {"tier": 3, "regime": regime, "seed": seed, "idx": idx,
            "visible": vis, "hidden": [(x, fn(x)) for x in hid_x],
            "budget": BUDGETS[3], "fn": fn,
            "bucket": "hi" if max(abs(y) for _, y in vis) > 200 else "lo"}


def _t3_cands(kind):
    ps = list(PRIMS)
    out = []
    if kind in ("D1", "D2", "RAND"):
        for p1 in ps:
            for r in REDUCERS:
                out.append((p1, None, r))
    if kind in ("D2", "RAND"):
        for p1 in ps:
            for p2 in ps:
                if p1 == p2:
                    continue
                for r in REDUCERS:
                    out.append((p1, p2, r))
    if kind == "RAND":
        random.Random("t3rand").shuffle(out)
        out = out[:40]
    return out


def solve_t3(task, mech):
    kind = {"T3_D1": "D1", "T3_D2": "D2", "T3_RAND": "RAND"}[mech]
    ops = 0
    for p1, p2, r in _t3_cands(kind):
        ops += 1
        if ops > task["budget"]:
            return {"ok": False, "ops": ops, "refused": False}

        def pred(xs, p1=p1, p2=p2, r=r):
            v = PRIMS[p2](xs) if p2 else xs
            return REDUCERS[r](PRIMS[p1](v))

        try:
            if all(pred(x) == y for x, y in task["visible"]):
                ok = all(pred(x) == y for x, y in task["hidden"])
                return {"ok": ok, "ops": ops, "refused": False}
        except Exception:
            continue
    return {"ok": False, "ops": ops, "refused": False}


# --------------------------------------------------------------------------- tier 5
def _graph(seed, idx):
    rng = random.Random(f"benchv1|g|{seed}|{idx}")
    n = rng.randint(6, 9)
    edges = sorted({tuple(sorted((rng.randrange(n), rng.randrange(n))))
                    for _ in range(rng.randint(n, 2 * n)) if rng.randrange(n) != 0})
    edges = [e for e in edges if e[0] != e[1]]
    return n, edges


def _ncomp(n, edges):
    adj = {i: set() for i in range(n)}
    for u, v in edges:
        adj[u].add(v); adj[v].add(u)
    seen, c = set(), 0
    for s in range(n):
        if s in seen:
            continue
        c += 1; stack = [s]
        while stack:
            u = stack.pop()
            if u in seen:
                continue
            seen.add(u); stack.extend(adj[u] - seen)
    return c


def _tri(n, edges):
    es = {frozenset(e) for e in edges}
    return sum(1 for a in range(n) for b in range(a + 1, n) for c in range(b + 1, n)
               if frozenset((a, b)) in es and frozenset((b, c)) in es
               and frozenset((a, c)) in es)


def gen_t5(seed, regime, idx):
    """regime 'A' = graph, 'B' = string; the statistic is hidden (inferred from visible)."""
    rng = random.Random(f"benchv1|t5|{regime}|{seed}|{idx}")
    if regime == "A":
        n, edges = _graph(seed, idx)
        q = rng.choice(("edges", "maxdeg", "ncomp", "triangle"))
        if q == "edges":
            fn = lambda inp: len(inp[1])
        elif q == "maxdeg":
            fn = lambda inp: max((sum(1 for e in inp[1] if u in e) for u in range(inp[0])),
                                 default=0)
        elif q == "ncomp":
            fn = lambda inp: _ncomp(inp[0], inp[1])
        else:
            fn = lambda inp: _tri(inp[0], inp[1])
        mk = lambda: _graph(rng.randrange(10 ** 6), rng.randrange(10 ** 6))
        inputs = [mk() for _ in range(8)] + [mk() for _ in range(12)]
        task = {"tier": 5, "regime": "A", "seed": seed, "idx": idx, "fn": fn,
                "visible": [(x, fn(x)) for x in inputs[:8]],
                "hidden": [(x, fn(x)) for x in inputs[8:]],
                "budget": BUDGETS[5], "bucket": "graph"}
        return task
    s = "".join(rng.choice("ab") for _ in range(rng.randint(5, 12)))
    q = rng.choice(("len", "longest_run", "count_ab"))
    if q == "len":
        fn = lambda x: len(x)
    elif q == "longest_run":
        fn = lambda x: max((len(r) for r in _runs(x)), default=0)
    else:
        fn = lambda x: x.count("ab")
    inputs = ["".join(rng.choice("ab") for _ in range(rng.randint(5, 12))) for _ in range(20)]
    return {"tier": 5, "regime": "B", "seed": seed, "idx": idx, "fn": fn,
            "visible": [(x, fn(x)) for x in inputs[:8]],
            "hidden": [(x, fn(x)) for x in inputs[8:]],
            "budget": BUDGETS[5], "bucket": "string"}


def _runs(s):
    out, cur = [], s[:1]
    for ch in s[1:]:
        if ch == cur[-1]:
            cur += ch
        else:
            out.append(cur); cur = ch
    if cur:
        out.append(cur)
    return out


def _t5_cands(kind):
    graph = [("edges", lambda inp: len(inp[1])),
             ("maxdeg", lambda inp: max((sum(1 for e in inp[1] if u in e)
                                         for u in range(inp[0])), default=0)),
             ("ncomp", lambda inp: _ncomp(inp[0], inp[1])),
             ("triangle", lambda inp: _tri(inp[0], inp[1]))]
    string = [("len", lambda x: len(x)),
              ("longest_run", lambda x: max((len(r) for r in _runs(x)), default=0)),
              ("count_ab", lambda x: x.count("ab"))]
    if kind == "GRAPH":
        return graph + string
    if kind == "STRING":
        return string + graph
    return [graph[0], string[0]] + graph[1:] + string[1:]


def solve_t5(task, mech):
    kind = {"T5_GRAPH_FIRST": "GRAPH", "T5_STRING_FIRST": "STRING",
            "T5_GENERIC": "GEN"}[mech]
    ops = 0
    for name, f in _t5_cands(kind):
        ops += 1
        if ops > task["budget"]:
            return {"ok": False, "ops": ops, "refused": False}
        try:
            if all(f(x) == y for x, y in task["visible"]):
                return {"ok": all(f(x) == y for x, y in task["hidden"]),
                        "ops": ops, "refused": False}
        except Exception:
            continue
    return {"ok": False, "ops": ops, "refused": False}


# --------------------------------------------------------------------------- tier 1/4
def gen_band(tier, regime, seed, idx):
    cls = "LEN_BAND" if regime == "A" else "MAG_BAND"
    w = (1, 3, 8, 20)[idx % 4]
    spec = {"class": cls, "width": w, "seed": seed, "i": idx}
    t = B.task_from_spec(spec)
    return {"tier": tier, "regime": regime, "seed": seed, "idx": idx, "spec": spec,
            "budget": BUDGETS[tier], "bucket": "all", "obs": t}


def solve_band(task, mech, pol, pats):
    policy = {"T1_FINE": {"order": "FINE", "depth": 589},
              "T1_C32": {"order": "C32", "depth": 589},
              "T1_SHALLOW": {"order": "C8", "depth": 128},
              "T4_DEEP": {"order": "C32", "depth": 589},
              "T4_SHALLOW": {"order": "C8", "depth": 128},
              "T4_REFUSE": {"order": "C32", "depth": 589}}[mech]
    t = task["obs"]
    r = B.evaluate(t, pol, pats, policy)
    ops = r["labels"]
    if mech == "T4_REFUSE" and r["status"] == "no_witness":
        return {"ok": False, "ops": ops, "refused": True}
    ok = bool(r["correct"]) and ops <= task["budget"]
    return {"ok": ok, "ops": ops, "refused": False}


# --------------------------------------------------------------------------- registry
def make_task(tier, regime, seed, idx):
    if tier in (1, 4):
        return gen_band(tier, regime, seed, idx)
    if tier == 2:
        return gen_t2(seed, regime, idx)
    if tier == 3:
        return gen_t3(seed, regime, idx)
    return gen_t5(seed, regime, idx)


def solve(task, mech, pol, pats):
    if task["tier"] in (1, 4):
        return solve_band(task, mech, pol, pats)
    if task["tier"] == 2:
        return solve_t2(task, mech)
    if task["tier"] == 3:
        return solve_t3(task, mech)
    return solve_t5(task, mech)


def task_digest(task):
    payload = {"tier": task["tier"], "regime": task["regime"], "seed": task["seed"],
               "idx": task["idx"],
               "visible": task["visible"]}
    return B.sha_obj(payload)


def specs_for_split(seeds):
    out = []
    for tier in TIERS:
        for regime in REGIMES:
            for s in seeds:
                for idx in range(TASKS_PER_REGIME):
                    if tier in (1, 4) and idx >= 4:
                        continue
                    out.append({"tier": tier, "regime": regime, "seed": s, "idx": idx})
    return out
