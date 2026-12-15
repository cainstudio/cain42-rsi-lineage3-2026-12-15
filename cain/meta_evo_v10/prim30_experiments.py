"""RSI-PRIM-30 confirmatory experiments (Gates A-I).

Every function returns (raw_rows, summary).  Raw rows are JSON-serializable and
contain enough information for the offline verifier to replay accepted programs.
"""
from __future__ import annotations

import itertools
import json
import math
import random
import time

from cain.meta_evo_v10.prim30_core import (
    BASE, Ctx, atomic_factors, build_basis, canonical_name, combine_factors,
    cp_upper, eval_expr, eval_program, holm, program_matches, sign_test,
    strip_hidden, visible_pairs, wilson,
)
from cain.meta_evo_v10.prim30_discovery import (
    discover_brq, discover_exact_quotient, discover_linear2,
    discover_precomp_brute, discover_residual_brute, discover_with_primitive,
    induce_schema_two,
)
from cain.meta_evo_v10.prim30_families import (
    DEPTH_PAIRS, LINEAGES, PRIMITIVE_GAPS, RESIDUAL_FAMILIES,
    RESIDUAL_PARAMS, RESIDUAL_PARAMS_HELDOUT, SCHEMA_FAMILIES, STR_BASE,
    STR_BASE_NAMES, STR_FAMILIES, TRANSFER_TARGETS, build_str_basis,
    build_str_task, depth_tasks, lineage_fn, lineage_tasks, mixed_depth_tasks,
    primitive_gap_tasks, residual_tasks, schema_fn, schema_tasks,
    string_tasks, transfer_tasks,
)
from cain.meta_evo_v10.prim30_schemas import (
    classify_relation, mine_and_validate, random_relation_program,
)
from cain.meta_evo_v10.prim30_compose import (
    apply_composition_library, discover_operator_sequence,
    grow_composition_library, nested_aff_fn,
)


def _w(k, n):
    return {"k": k, "n": n, "rate": k / max(1, n), "wilson": wilson(k, n)}


def prog_pair(prog):
    if prog is None:
        return None
    if prog.get("kind") == "monomial":
        return tuple(atomic_factors(prog["expr"]))
    if prog.get("kind") == "residual":
        return tuple(sorted(atomic_factors(prog["f"]) + atomic_factors(prog["g"])))
    return None


def truth_pair(a, b):
    return tuple(sorted(atomic_factors(a) + atomic_factors(b)))


def _accept_and_grade(prog, task, truth, tol=0, max_support=2):
    vis = visible_pairs(strip_hidden(task))
    accepted = False
    permissive = False
    if prog is not None:
        model = (prog.get("residual") or {}).get("model")
        if model == "permissive":
            accepted = True
            permissive = True
        elif model == "sparse":
            bad = 0
            accepted = True
            for x, y in vis:
                try:
                    if eval_program(prog, x) != y:
                        bad += 1
                except Exception:
                    accepted = False
                    break
                if bad > max_support:
                    accepted = False
                    break
        else:
            accepted = program_matches(prog, vis)
    if not accepted:
        return {"accepted": False, "solved": False, "structural": False,
                "max_hidden_error": None, "false_positive": False}
    errs = []
    ok = True
    for x, y in task["hidden_eval"]:
        try:
            e = abs(eval_program(prog, x) - y)
        except Exception:
            ok = False
            break
        errs.append(e)
    max_err = max(errs) if errs else 0
    structural = prog_pair(prog) == truth
    solved = bool(ok and not permissive and max_err <= tol and structural)
    return {"accepted": True, "solved": solved, "structural": structural,
            "max_hidden_error": max_err if ok else None,
            "false_positive": bool(not solved),
            "envelope_violation": bool(ok and max_err > tol)}


# ---------------------------------------------------------------------------
# Gate A: bounded-residual invention
# ---------------------------------------------------------------------------

def exp_A(seeds, params=None, tag="heldin", n_train=12, n_test=12, n_hidden=16,
          cap=2_000_000):
    params = params or RESIDUAL_PARAMS
    rows = []
    for seed in seeds:
        for fam, spec in RESIDUAL_FAMILIES.items():
            B = spec["B"]
            models = spec["models"]
            for pi, p in enumerate(params):
                task = residual_tasks(fam, seed, params=[p], n_train=n_train,
                                      n_test=n_test, n_hidden=n_hidden)[0]
                truth = truth_pair(p["a"], p["b"])
                tol = 0 if fam in ("EXACT", "SPARSE_CORRUPT", "DENSE_UNMODELLED") else B
                arms = {
                    "EXACT_Q": lambda ctx: discover_exact_quotient(build_basis(), [task], ctx),
                    "BRQ": lambda ctx: discover_brq(build_basis(), [task], ctx, B=B,
                                                    models=models, max_support=2),
                    "BRQ_EXACT": lambda ctx: discover_brq(build_basis(), [task], ctx, B=B,
                                                          models=("exact",)),
                    "RESIDUAL_BRUTE": lambda ctx: discover_residual_brute(
                        build_basis(), [task], ctx, B=B, models=models, max_support=2),
                    "PERMISSIVE": lambda ctx: discover_brq(build_basis(), [task], ctx,
                                                           B=10 ** 9, models=("exact",),
                                                           permissive=True),
                    "BRUTE_EXACT": lambda ctx: discover_precomp_brute(build_basis(), [task], ctx),
                }
                for arm, fn in arms.items():
                    ctx = Ctx(cap=cap)
                    t0 = time.time()
                    r = fn(ctx)
                    prog = r[0][1] if r else None
                    g = _accept_and_grade(prog, task, truth, tol=tol)
                    rows.append({
                        "gate": "A", "seed": seed, "family": fam, "param": pi,
                        "split": tag, "arm": arm, "B": B,
                        "ops": ctx.ops.n, "wall": time.time() - t0,
                        "program": prog, **g,
                    })
    return rows, _summarize_A(rows)


def _summarize_A(rows):
    out = {}
    for fam in RESIDUAL_FAMILIES:
        out[fam] = {}
        for arm in ("EXACT_Q", "BRQ", "BRQ_EXACT", "RESIDUAL_BRUTE", "PERMISSIVE", "BRUTE_EXACT"):
            rs = [r for r in rows if r["family"] == fam and r["arm"] == arm]
            if not rs:
                continue
            n = len(rs)
            out[fam][arm] = {
                "n": n,
                "solved": sum(r["solved"] for r in rs),
                "solve_rate": sum(r["solved"] for r in rs) / n,
                "false_positives": sum(r["false_positive"] for r in rs),
                "fp_rate": sum(r["false_positive"] for r in rs) / n,
                "structural": sum(r["structural"] for r in rs),
                "envelope_violations": sum(r.get("envelope_violation", False) for r in rs),
                "mean_ops": sum(r["ops"] for r in rs) / n,
            }
    return out


def gate_A_stats(rows_in, rows_out):
    """Paired BRQ-vs-exact solve tests per residual family, Holm corrected."""
    contrasts = {}
    for fam in ("DENSE_CONST", "DENSE_LINEAR", "SPARSE_CORRUPT"):
        for split, rows in (("in", rows_in), ("out", rows_out)):
            key = f"{fam}_{split}"
            A = {(r["seed"], r["param"]): r for r in rows
                 if r["family"] == fam and r["arm"] == "BRQ"}
            B = {(r["seed"], r["param"]): r for r in rows
                 if r["family"] == fam and r["arm"] == "EXACT_Q"}
            wins = losses = ties = 0
            for k in A:
                if k not in B:
                    continue
                a, b = A[k]["solved"], B[k]["solved"]
                wins += int(a and not b)
                losses += int(b and not a)
                ties += int(a == b)
            contrasts[key] = {"wins": wins, "losses": losses, "ties": ties,
                              "p_exact": sign_test(wins, losses)}
    ph = holm({k: v["p_exact"] for k, v in contrasts.items()})
    for k in contrasts:
        contrasts[k]["p_holm"] = ph[k]
    return contrasts


# ---------------------------------------------------------------------------
# Gate B: schema discovery beyond the two-template grammar
# ---------------------------------------------------------------------------

def exp_B(seeds, families=None, cap=2_000_000):
    families = families or list(SCHEMA_FAMILIES)
    rows = []
    for seed in seeds:
        for fam in families:
            spec = SCHEMA_FAMILIES[fam]
            train = schema_tasks(fam, "train", seed)
            held = schema_tasks(fam, "heldout", seed + 1)
            corpus, val = train[:3], train[3]
            for arm in ("SCHEMA_TWO", "QUOTIENT_COLD", "PRECOMP_BRUTE",
                        "RELATION_MINER", "RANDOM_RELATION", "ORACLE"):
                ctx = Ctx(cap=cap)
                nov = None
                if arm == "SCHEMA_TWO":
                    rel, fk, _p, info = mine_and_validate(corpus, val, build_basis(), ctx,
                                                          allow_novel=False)
                elif arm == "RELATION_MINER":
                    rel, fk, _p, info = mine_and_validate(corpus, val, build_basis(), ctx,
                                                          allow_novel=True)
                    if rel is not None:
                        probe = _p if _p is not None else info.get("prog")
                        if probe:
                            nov = classify_relation(rel, probe, build_basis(), ctx)
                elif arm == "ORACLE":
                    rel = spec["relation"]
                    fk = _oracle_fixed_key(fam)
                    info = {"attempts": []}
                else:
                    rel, fk, info = None, None, {"attempts": []}
                for hi, t in enumerate(held):
                    hctx = Ctx(cap=cap)
                    if arm in ("SCHEMA_TWO", "RELATION_MINER"):
                        if arm == "SCHEMA_TWO":
                            p = _apply_with_catalog(rel, fk, t, build_basis(), hctx)
                        else:
                            from cain.meta_evo_v10.prim30_schemas import apply_relation
                            p = apply_relation(rel, fk, t, build_basis(), hctx) if rel else None
                    elif arm == "ORACLE":
                        from cain.meta_evo_v10.prim30_schemas import apply_relation
                        p = apply_relation(rel, fk, t, build_basis(), hctx)
                    elif arm == "RANDOM_RELATION":
                        p = random_relation_program(
                            random.Random(f"rr|{seed}|{fam}|{hi}").choice(
                                ["SELF_DIAG", "FIXED_FACTOR", "AFFINE_SQ", "SQ_PLUS_U2",
                                 "NESTED", "SQUARE_OF_SUM", "SQ_PLUS_C", "AFFINE_SQ_LIN",
                                 "SQ_MINUS_U2", "PROD_PLUS_LIN"]),
                            t, build_basis(), seed + hi, hctx)
                    elif arm == "QUOTIENT_COLD":
                        r = discover_exact_quotient(build_basis(), [t], hctx)
                        p = r[0][1] if r else None
                    else:
                        r = discover_precomp_brute(build_basis(), [t], hctx)
                        p = r[0][1] if r else None
                    vis = visible_pairs(strip_hidden(t))
                    accepted = bool(p is not None and program_matches(p, vis))
                    solved = bool(accepted and program_matches(p, t["hidden_eval"]))
                    rows.append({
                        "gate": "B", "seed": seed, "family": fam, "arm": arm,
                        "heldout_index": hi, "relation": rel,
                        "novelty": nov, "accepted": accepted, "solved": solved,
                        "false_positive": bool(accepted and not solved),
                        "ops": hctx.ops.n, "program": p,
                    })
                ctx.ops.add(0)
    return rows, _summarize_B(rows)


def _oracle_fixed_key(fam):
    rel = SCHEMA_FAMILIES[fam]["relation"]
    p = SCHEMA_FAMILIES[fam]["train"][0]
    if rel == "FIXED_FACTOR":
        return ("FIXED_FACTOR", p["u"])
    if rel == "SQ_PLUS_C":
        return ("SQ_PLUS_C", p["c"])
    if rel == "AFFINE_SQ_LIN":
        return ("AFFINE_SQ_LIN", p["c1"], p["c2"])
    if rel == "PROD_PLUS_LIN":
        return ("PROD_PLUS_LIN", p["c"])
    return (rel,)


def _apply_with_catalog(rel, fk, task, basis, ctx):
    from cain.meta_evo_v10.prim30_schemas import apply_relation
    if rel is not None:
        return apply_relation(rel, fk, task, basis, ctx)
    r = discover_exact_quotient(basis, [task], ctx)
    return r[0][1] if r else None


def _summarize_B(rows):
    out = {}
    for fam in SCHEMA_FAMILIES:
        out[fam] = {}
        for arm in ("SCHEMA_TWO", "QUOTIENT_COLD", "PRECOMP_BRUTE",
                    "RELATION_MINER", "RANDOM_RELATION", "ORACLE"):
            rs = [r for r in rows if r["family"] == fam and r["arm"] == arm]
            if not rs:
                continue
            out[fam][arm] = {
                "n": len(rs),
                "solved": sum(r["solved"] for r in rs),
                "solve_rate": sum(r["solved"] for r in rs) / len(rs),
                "false_positives": sum(r["false_positive"] for r in rs),
                "mean_ops": sum(r["ops"] for r in rs) / len(rs),
            }
    return out


def gate_B_stats(rows):
    novel = [f for f in SCHEMA_FAMILIES if not SCHEMA_FAMILIES[f]["known"]
             and SCHEMA_FAMILIES[f]["relation"] != "NESTED"]
    contrasts = {}
    for fam in novel:
        A = [r for r in rows if r["family"] == fam and r["arm"] == "RELATION_MINER"]
        B = [r for r in rows if r["family"] == fam and r["arm"] == "SCHEMA_TWO"]
        n = min(len(A), len(B))
        wins = losses = ties = 0
        for a, b in zip(A, B):
            wins += int(a["solved"] and not b["solved"])
            losses += int(b["solved"] and not a["solved"])
            ties += int(a["solved"] == b["solved"])
        contrasts[fam] = {"wins": wins, "losses": losses, "ties": ties,
                          "p_exact": sign_test(wins, losses)}
    ph = holm({k: v["p_exact"] for k, v in contrasts.items()})
    for k in contrasts:
        contrasts[k]["p_holm"] = ph[k]
    return contrasts


# ---------------------------------------------------------------------------
# Gate E: recursive operator composition
# ---------------------------------------------------------------------------

def _depth_train(seed, max_level=4, pairs=None):
    from cain.meta_evo_v10.prim30_core import build_task
    from cain.meta_evo_v10.prim30_compose import nested_aff_fn
    pairs = pairs or DEPTH_PAIRS[:4]
    by = {}
    for level in range(1, max_level + 1):
        by[level] = [build_task(nested_aff_fn(a, b, level), seed,
                                f"TR|L{level}|{a}|{b}")
                     for a, b in pairs]
    return by


def exp_E(seeds, cap=2_000_000):
    from cain.meta_evo_v10.prim30_core import build_task
    from cain.meta_evo_v10.prim30_compose import nested_aff_fn
    from cain.meta_evo_v10.prim30_core import PRIMITIVES
    rows = []
    for seed in seeds:
        pairs = DEPTH_PAIRS[:4]
        by3 = _depth_train(seed, 3, pairs)
        by4 = _depth_train(seed, 4, pairs)
        c0 = build_basis()
        from cain.meta_evo_v10.prim30_core import build_basis as bb
        # inherited P1 from PRIM-29-style term discovery
        from cain.meta_evo_v10.prim30_discovery import discover_exact_quotient
        c1_ctx = Ctx(cap=cap)
        p1 = []
        for t in by3[1]:
            r = discover_exact_quotient(c0, [t], c1_ctx)
            if r:
                p1.append(r[0])
        extra = [(p["expr"], lambda x, _e=p["expr"]: eval_expr(_e, x)) for _k, p in p1]
        c1 = bb(extra)

        # targets
        targets = []
        for j, (a, b) in enumerate([("len", "range"), ("sum", "len"), ("sum_sq", "range"),
                                    ("max", "min")]):
            targets.append((f"D4_same_{j}", 4, build_task(nested_aff_fn(a, b, 4), seed + 1,
                                                          f"HO|D4s|{j}"), bb(),
                            nested_aff_fn(a, b, 4)))
            targets.append((f"D5_same_{j}", 5, build_task(nested_aff_fn(a, b, 5), seed + 1,
                                                          f"HO|D5s|{j}"), bb(),
                            nested_aff_fn(a, b, 5)))
        for j, (a, b) in enumerate([("sum", "max"), ("min", "range"), ("sum_sq", "len"),
                                    ("max", "sum_sq")]):
            targets.append((f"D4_new_{j}", 4, build_task(nested_aff_fn(a, b, 4), seed + 1,
                                                          f"HO|D4n|{j}"), bb(),
                            nested_aff_fn(a, b, 4)))
        # mixed AFF(SQ(T))
        mixed_by = {}
        mixed_by[1] = [build_task((lambda x, a=a, b=b: (BASE[a](x) * BASE[b](x)) ** 2),
                                  seed, f"MIXTR1|{j}") for j, (a, b) in enumerate(pairs)]
        mixed_by[2] = [build_task((lambda x, a=a, b=b:
                                   ((BASE[a](x) * BASE[b](x)) ** 2) ** 2
                                   + (BASE[a](x) * BASE[b](x)) ** 2),
                                  seed, f"MIXTR2|{j}") for j, (a, b) in enumerate(pairs)]
        for j, (a, b) in enumerate(pairs[:2]):
            fn = (lambda x, a=a, b=b: ((BASE[a](x) * BASE[b](x)) ** 2) ** 2
                  + (BASE[a](x) * BASE[b](x)) ** 2)
            targets.append((f"MIXED_{j}", 2, build_task(fn, seed + 1, f"HO|MIX|{j}"), bb(),
                            fn))
        # stateful AFF(prefix_max_sum)
        state_by = {1: [build_task((lambda x: PRIMITIVES["prefix_max_sum"](x) ** 2
                                    + PRIMITIVES["prefix_max_sum"](x)), seed,
                                   "STATETR")]}
        for j in range(2):
            fn = (lambda x: PRIMITIVES["prefix_max_sum"](x) ** 2
                  + PRIMITIVES["prefix_max_sum"](x))
            targets.append((f"STATEFUL_{j}", 1, build_task(fn, seed + 1, f"HO|ST|{j}"), bb(),
                            fn))

        libs = {}
        for name, by, ml, seeds_, ops in (
                ("lib3", by3, 3, None, ("AFF", "SQ")),
                ("lib4", by4, 4, None, ("AFF", "SQ")),
                ("lib2", by3, 2, None, ("AFF", "SQ")),
                ("lib1", by3, 1, None, ("AFF", "SQ")),
                ("mixlib", mixed_by, 2, None, ("AFF", "SQ")),
                ("statelib", state_by, 1,
                 [{"kind": "primitive", "op": "prefix_max_sum", "terms": []}], ("AFF",))):
            lctx = Ctx(cap=cap)
            lib, gens = grow_composition_library(by, c0, lctx, max_level=ml,
                                                 ops=ops, seed_programs=seeds_)
            libs[name] = (lib, lctx.ops.n, gens)

        for name, level, task, _b, truth_fn in targets:
            for arm in ("RECURSIVE_LIB", "FLAT_SEARCH", "DEPTH_LIMITED_2",
                        "DEPTH_LIMITED_1", "NONREC_C0", "FROZEN_PRIM29",
                        "RANDOM_COMPOSE"):
                ctx = Ctx(cap=cap)
                if arm == "RECURSIVE_LIB":
                    if name.startswith("MIXED"):
                        lib = libs["mixlib"][0]
                        extra = 0
                    elif name.startswith("STATEFUL"):
                        lib = libs["statelib"][0]
                        extra = 0
                    elif level >= 5:
                        lib = libs["lib4"][0]
                        extra = 1
                    else:
                        lib = libs["lib3"][0]
                        extra = 1
                    p = apply_composition_library(lib, task, ctx, max_extra_layers=extra)
                elif arm == "FLAT_SEARCH":
                    prims = ("prefix_max_sum",) if name.startswith("STATEFUL") else ()
                    p, _d = discover_operator_sequence(task, c0, ctx, max_depth=5,
                                                       primitives=prims)
                elif arm == "DEPTH_LIMITED_2":
                    p = apply_composition_library(libs["lib2"][0], task, ctx,
                                                  max_extra_layers=0)
                elif arm == "DEPTH_LIMITED_1":
                    p = apply_composition_library(libs["lib1"][0], task, ctx,
                                                  max_extra_layers=0)
                elif arm == "NONREC_C0":
                    r = discover_exact_quotient(c0, [task], ctx)
                    p = r[0][1] if r else None
                elif arm == "FROZEN_PRIM29":
                    r = discover_exact_quotient(c1, [task], ctx)
                    p = r[0][1] if r else None
                else:
                    # random operator composition
                    p = None
                    rng = random.Random(f"rc|{seed}|{name}")
                    for _ in range(64):
                        depth = rng.randint(1, 4)
                        seq = [rng.choice(["AFF", "SQ"]) for _ in range(depth)]
                        base = rng.choice([nm for nm, _k, _fn in c0])
                        cand = {"kind": "monomial", "expr": base}
                        for op in reversed(seq):
                            cand = {"kind": "compose", "op": op, "inner": cand}
                        ctx.ops.add(len(visible_pairs(strip_hidden(task))))
                        if program_matches(cand, visible_pairs(strip_hidden(task))):
                            p = cand
                            break
                vis = visible_pairs(strip_hidden(task))
                accepted = bool(p is not None and program_matches(p, vis))
                solved = bool(accepted and program_matches(p, task["hidden_eval"]))
                # semantic check on 200 fresh random lists
                sem_bad = 0
                sem_first = None
                if accepted:
                    rng = random.Random(f"sem|{seed}|{name}")
                    for _ in range(200):
                        xx = [rng.randint(-9, 9) for _ in range(rng.randint(1, 20))]
                        try:
                            pv = eval_program(p, xx)
                            tv = truth_fn(xx)
                            if pv != tv:
                                sem_bad += 1
                                if sem_first is None:
                                    sem_first = [xx, pv, tv]
                            ctx.ops.add(1)
                        except Exception as e:
                            sem_bad += 1
                            if sem_first is None:
                                sem_first = [xx, "EXC", repr(e)]
                rows.append({
                    "gate": "E", "seed": seed, "target": name, "level": level,
                    "arm": arm, "accepted": accepted, "solved": solved,
                    "false_positive": bool(accepted and not solved),
                    "semantic_errors": sem_bad, "sem_first": sem_first,
                    "ops": ctx.ops.n, "program": p,
                })
    return rows, _summarize_E(rows)


def _summarize_E(rows):
    out = {}
    for tgt in sorted(set(r["target"] for r in rows)):
        out[tgt] = {}
        for arm in ("RECURSIVE_LIB", "FLAT_SEARCH", "DEPTH_LIMITED_2",
                    "DEPTH_LIMITED_1", "NONREC_C0", "FROZEN_PRIM29", "RANDOM_COMPOSE"):
            rs = [r for r in rows if r["target"] == tgt and r["arm"] == arm]
            if not rs:
                continue
            out[tgt][arm] = {
                "n": len(rs),
                "solved": sum(r["solved"] for r in rs),
                "solve_rate": sum(r["solved"] for r in rs) / len(rs),
                "false_positives": sum(r["false_positive"] for r in rs),
                "semantic_errors": sum(r["semantic_errors"] for r in rs),
                "mean_ops": sum(r["ops"] for r in rs) / len(rs),
            }
    return out


# ---------------------------------------------------------------------------
# Gate F: new computational primitives
# ---------------------------------------------------------------------------

GAP_TRUE_OP = {
    "prefix_max_sum": "prefix_max_sum",
    "positive_sum": "positive_sum",
    "max_run_positive": "max_run_positive",
    "lis_length": "lis_length",
    "prefix_max_sum_x_len": "prefix_max_sum",
    "positive_sum_x_range": "positive_sum",
    "max_run_x_len": "max_run_positive",
}


def _random_composition_search(task, basis, ctx, budget):
    from cain.meta_evo_v10.prim30_core import PRIMITIVES
    vis = visible_pairs(strip_hidden(task))
    x0, y0 = vis[0]
    vals = [fn(x0) for _nm, _k, fn in basis]
    ctx.ops.add(len(vals))
    n = len(vals)
    rng = random.Random(f"rcs|{task['tag']}|{task['seed']}")
    tried = set()
    while ctx.ops.n < budget:
        tri = tuple(sorted((rng.randrange(n), rng.randrange(n), rng.randrange(n))))
        if tri in tried:
            continue
        tried.add(tri)
        ctx.ops.add(2)
        i, j, k = tri
        if vals[i] * vals[j] * vals[k] != y0:
            continue
        ok = True
        for x, y in vis[1:]:
            ctx.ops.add(5)
            if basis[i][2](x) * basis[j][2](x) * basis[k][2](x) != y:
                ok = False
                break
        if ok:
            return {"kind": "monomial",
                    "expr": canonical_name(tuple(sorted(atomic_factors(basis[i][0])
                                                       + atomic_factors(basis[j][0])
                                                       + atomic_factors(basis[k][0]))))}
    return None


def _primitive_novelty(op, basis, ctx, n_witness=64):
    """Witness-level novelty: order-dependence or no catalog monomial match."""
    from cain.meta_evo_v10.prim30_core import PRIMITIVES
    fn = PRIMITIVES[op]
    rng = random.Random(f"primnov|{op}")
    witnesses = [[rng.randint(-9, 9) for _ in range(rng.randint(1, 20))]
                 for _ in range(n_witness)]
    # order-dependence witness
    for x in witnesses:
        y = list(x)
        rng.shuffle(y)
        ctx.ops.add(2)
        if fn(x) != fn(y):
            return {"novel": True, "reason": "order_dependent_witness",
                    "witness": [x, y], "fn_values": [fn(x), fn(y)]}
    # catalog monomial/linear witness test
    target = [fn(x) for x in witnesses]
    ctx.ops.add(len(witnesses))
    names = [nm for nm, _k, _fn in basis]
    for nm, _k, f in basis:
        ok = True
        for x, y in zip(witnesses, target):
            ctx.ops.add(2)
            if f(x) != y:
                ok = False
                break
        if ok:
            return {"novel": False, "reason": "single_term_match", "term": nm}
    for i in range(len(basis)):
        for j in range(i, len(basis)):
            ok = True
            for x, y in zip(witnesses, target):
                ctx.ops.add(3)
                if basis[i][2](x) * basis[j][2](x) != y:
                    ok = False
                    break
            if ok:
                return {"novel": False, "reason": "pair_match",
                        "terms": [basis[i][0], basis[j][0]]}
    return {"novel": True, "reason": "no_catalog_match_on_witnesses"}


def exp_F(seeds, cap=2_000_000):
    from cain.meta_evo_v10.prim30_core import PRIMITIVES
    rows = []
    c0 = build_basis()
    for seed in seeds:
        tasks = primitive_gap_tasks(seed)
        for t in tasks:
            name = t["tag"].split("|", 1)[1]
            true_op = GAP_TRUE_OP[name]
            for arm in ("CATALOG_EXACT", "CATALOG_BRUTE", "CATALOG_3X",
                        "PRIMITIVE_INVENT", "RANDOM_PRIMITIVE", "ORACLE"):
                ctx = Ctx(cap=cap)
                selected = None
                if arm == "CATALOG_EXACT":
                    r = discover_exact_quotient(c0, [t], ctx)
                    p = r[0][1] if r else None
                elif arm == "CATALOG_BRUTE":
                    r = discover_precomp_brute(c0, [t], ctx)
                    p = r[0][1] if r else None
                elif arm == "CATALOG_3X":
                    p = _random_composition_search(t, c0, ctx, 1800)
                elif arm == "ORACLE":
                    selected = true_op
                    r = discover_with_primitive(true_op, c0, [t], ctx)
                    p = r[0][1] if r else None
                elif arm == "RANDOM_PRIMITIVE":
                    selected = random.Random(f"rp|{seed}|{name}").choice(list(PRIMITIVES))
                    r = discover_with_primitive(selected, c0, [t], ctx)
                    p = r[0][1] if r else None
                else:
                    # the system selects the primitive with the best fit
                    best = None
                    for op in PRIMITIVES:
                        c2 = Ctx(cap=cap)
                        r = discover_with_primitive(op, c0, [t], c2)
                        ctx.ops.add(c2.ops.n)
                        if r and program_matches(r[0][1], visible_pairs(strip_hidden(t))):
                            if best is None or c2.ops.n < best[0]:
                                best = (c2.ops.n, op, r[0][1])
                    if best is not None:
                        selected = best[1]
                        p = best[2]
                    else:
                        p = None
                vis = visible_pairs(strip_hidden(t))
                accepted = bool(p is not None and program_matches(p, vis))
                solved = bool(accepted and program_matches(p, t["hidden_eval"]))
                rows.append({"gate": "F", "seed": seed, "task": name,
                             "arm": arm, "selected": selected,
                             "true_op": true_op, "accepted": accepted,
                             "solved": solved,
                             "false_positive": bool(accepted and not solved),
                             "ops": ctx.ops.n, "program": p})
        # novelty + termination probes (once per seed)
        for op in PRIMITIVES:
            nctx = Ctx(cap=cap)
            nov = _primitive_novelty(op, c0, nctx)
            rows.append({"gate": "F", "seed": seed, "task": f"NOVELTY:{op}",
                         "arm": "NOVELTY", "selected": op, "true_op": op,
                         "accepted": True, "solved": bool(nov.get("novel")),
                         "false_positive": False, "ops": nctx.ops.n,
                         "novelty": nov, "program": None})
            # termination / edge cases
            bad = 0
            for L in list(range(0, 40)) + [100, 200]:
                x = [(-1) ** i * (i % 11) for i in range(L)]
                try:
                    PRIMITIVES[op](x)
                except Exception:
                    bad += 1
            rows.append({"gate": "F", "seed": seed, "task": f"TERM:{op}",
                         "arm": "TERMINATION", "selected": op, "true_op": op,
                         "accepted": True, "solved": bad == 0,
                         "false_positive": False, "ops": 0,
                         "termination_errors": bad, "program": None})
    return rows, _summarize_F(rows)


def _summarize_F(rows):
    out = {}
    for task in sorted(set(r["task"] for r in rows if not r["task"].startswith(("NOVELTY", "TERM")))):
        out[task] = {}
        for arm in ("CATALOG_EXACT", "CATALOG_BRUTE", "CATALOG_3X",
                    "PRIMITIVE_INVENT", "RANDOM_PRIMITIVE", "ORACLE"):
            rs = [r for r in rows if r["task"] == task and r["arm"] == arm]
            if not rs:
                continue
            out[task][arm] = {
                "n": len(rs),
                "solved": sum(r["solved"] for r in rs),
                "solve_rate": sum(r["solved"] for r in rs) / len(rs),
                "false_positives": sum(r["false_positive"] for r in rs),
                "mean_ops": sum(r["ops"] for r in rs) / len(rs),
            }
    return out


# ---------------------------------------------------------------------------
# Gate G: cross-lineage transfer
# ---------------------------------------------------------------------------

def exp_G(seeds, cap=2_000_000):
    rows = []
    c0 = build_basis()
    from cain.meta_evo_v10.prim30_discovery import discover_exact_quotient
    for seed in seeds:
        libs = {}
        for lin in LINEAGES:
            ctx = Ctx(cap=cap)
            progs = []
            for t in lineage_tasks(lin, seed):
                r = discover_exact_quotient(c0, [t], ctx)
                if r:
                    progs.append(r[0])
            extra = [(p["expr"], lambda x, _e=p["expr"]: eval_expr(_e, x))
                     for _k, p in progs]
            libs[lin] = (build_basis(extra), ctx.ops.n, progs)
        for target in TRANSFER_TARGETS:
            task = transfer_tasks(target, seed + 1)
            for lin in LINEAGES:
                c1 = libs[lin][0]
                for arm in ("TRANSFER", "NO_TRANSFER", "REDISCOVER",
                            "RANDOM_INIT", "HUMAN", "FROZEN"):
                    ctx = Ctx(cap=cap)
                    if arm in ("TRANSFER", "HUMAN"):
                        use = c1 if arm == "TRANSFER" else _human_basis(target, c0)
                        r = discover_exact_quotient(use, [task], ctx)
                        p = r[0][1] if r else None
                    elif arm == "NO_TRANSFER":
                        r = discover_exact_quotient(c0, [task], ctx)
                        p = r[0][1] if r else None
                    elif arm == "FROZEN":
                        r = discover_exact_quotient(c0, [task], ctx)
                        p = r[0][1] if r else None
                    elif arm == "REDISCOVER":
                        # same-family warm-up tasks, then a fresh library
                        needs = TRANSFER_TARGETS[target]["needs"]
                        warm = lineage_tasks(needs, seed + 2) if needs else []
                        rctx = Ctx(cap=cap)
                        progs = []
                        for wt in warm:
                            rr = discover_exact_quotient(c0, [wt], rctx)
                            if rr:
                                progs.append(rr[0])
                        extra = [(pp["expr"], lambda x, _e=pp["expr"]: eval_expr(_e, x))
                                 for _k, pp in progs]
                        use = build_basis(extra)
                        ctx.ops.add(rctx.ops.n)
                        r = discover_exact_quotient(use, [task], ctx)
                        p = r[0][1] if r else None
                    else:
                        rng = random.Random(f"ri|{seed}|{target}|{lin}")
                        extra = []
                        for _ in range(3):
                            nm = rng.choice([x for x, _k, _fn in c0])
                            extra.append((nm, lambda x, _e=nm: eval_expr(_e, x)))
                        use = build_basis(extra)
                        r = discover_exact_quotient(use, [task], ctx)
                        p = r[0][1] if r else None
                    vis = visible_pairs(strip_hidden(task))
                    accepted = bool(p is not None and program_matches(p, vis))
                    solved = bool(accepted and program_matches(p, task["hidden_eval"]))
                    rows.append({"gate": "G", "seed": seed, "lineage": lin,
                                 "target": target, "arm": arm,
                                 "accepted": accepted, "solved": solved,
                                 "false_positive": bool(accepted and not solved),
                                 "ops": ctx.ops.n, "program": p,
                                 "transfer_ops": libs[lin][1]})
    return rows, _summarize_G(rows)


def _human_basis(target, c0):
    needs = TRANSFER_TARGETS[target]["needs"]
    if not needs:
        return c0
    from cain.meta_evo_v10.prim30_core import build_task
    spec = LINEAGES[needs]
    progs = []
    for i, p in enumerate(spec["train_pairs"]):
        t = build_task(lineage_fn(spec["kind"], p), 770001, f"HUM|{needs}|{i}")
        r = discover_exact_quotient(c0, [t], Ctx())
        if r:
            progs.append(r[0])
    extra = [(p["expr"], lambda x, _e=p["expr"]: eval_expr(_e, x)) for _k, p in progs]
    return build_basis(extra)


def _summarize_G(rows):
    out = {}
    for target in TRANSFER_TARGETS:
        out[target] = {}
        for lin in LINEAGES:
            out[target][lin] = {}
            for arm in ("TRANSFER", "NO_TRANSFER", "REDISCOVER",
                        "RANDOM_INIT", "HUMAN", "FROZEN"):
                rs = [r for r in rows if r["target"] == target
                      and r["lineage"] == lin and r["arm"] == arm]
                if not rs:
                    continue
                out[target][lin][arm] = {
                    "n": len(rs),
                    "solved": sum(r["solved"] for r in rs),
                    "solve_rate": sum(r["solved"] for r in rs) / len(rs),
                    "mean_ops": sum(r["ops"] for r in rs) / len(rs),
                    "false_positives": sum(r["false_positive"] for r in rs),
                }
    return out


# ---------------------------------------------------------------------------
# Gate H: compute efficiency
# ---------------------------------------------------------------------------

def _naive_residual(basis, task, B, models, ctx):
    """Naive all-pairs residual scan with no anchor index."""
    vis = visible_pairs(strip_hidden(task))
    n = len(basis)
    for i in range(n):
        for j in range(i, n):
            xs, r = [], []
            ok = True
            for x, y in vis:
                va = basis[i][2](x)
                vb = basis[j][2](x)
                ctx.ops.add(4)
                rr = y - va * vb
                if abs(rr) > B:
                    ok = False
                    break
                xs.append(x)
                r.append(rr)
            if not ok:
                continue
            if not r:
                continue
            if all(v == 0 for v in r):
                return {"kind": "monomial",
                        "expr": canonical_name(tuple(sorted(atomic_factors(basis[i][0])
                                                           + atomic_factors(basis[j][0]))))}
            if all(v == r[0] for v in r):
                return {"kind": "residual", "f": basis[i][0], "g": basis[j][0],
                        "residual": {"model": "const", "c": int(r[0])}}
    return None


def exp_H(seeds, cap=4_000_000):
    from cain.meta_evo_v10.prim30_families import residual_tasks
    rows = []
    c0 = build_basis()
    for seed in seeds:
        for fam in ("EXACT", "DENSE_CONST", "DENSE_LINEAR"):
            spec = RESIDUAL_FAMILIES[fam]
            B = spec["B"]
            models = spec["models"]
            for pi, p in enumerate(RESIDUAL_PARAMS):
                task = residual_tasks(fam, seed, params=[p])[0]
                truth = truth_pair(p["a"], p["b"])
                tol = 0 if fam == "EXACT" else B
                for arm in ("NAIVE_RESIDUAL", "BRQ", "BRQ_UNSORTED",
                            "BRQ_PRUNED", "PRECOMP_BRUTE"):
                    ctx = Ctx(cap=cap)
                    if arm == "NAIVE_RESIDUAL":
                        prog = _naive_residual(c0, task, B, models, ctx)
                    elif arm == "PRECOMP_BRUTE":
                        r = discover_precomp_brute(c0, [task], ctx)
                        prog = r[0][1] if r else None
                    else:
                        kw = {}
                        if arm == "BRQ_UNSORTED":
                            kw["sort_desc"] = False
                        if arm == "BRQ_PRUNED":
                            kw["prune"] = True
                        r = discover_brq(c0, [task], ctx, B=B, models=models,
                                         max_support=2, **kw)
                        prog = r[0][1] if r else None
                    vis = visible_pairs(strip_hidden(task))
                    accepted = bool(prog is not None and program_matches(prog, vis))
                    solved = bool(accepted and program_matches(prog, task["hidden_eval"], tol=tol)
                                  and prog_pair(prog) == truth)
                    rows.append({"gate": "H", "seed": seed, "family": fam,
                                 "param": pi, "arm": arm, "accepted": accepted,
                                 "solved": solved,
                                 "false_positive": bool(accepted and not solved),
                                 "ops": ctx.ops.n, "program": prog})
        # adversarial pruning suite
        for k in range(40):
            rng = random.Random(f"adv|{seed}|{k}")
            a, b = rng.choice(DEPTH_PAIRS)
            c = rng.choice([1, 2, 3, 5])
            B = 12
            fn = (lambda x, a=a, b=b, c=c: BASE[a](x) * BASE[b](x)
                  + (c if k % 2 == 0 else 0))
            from cain.meta_evo_v10.prim30_core import build_task
            task = build_task(fn, seed + k, f"ADVH|{k}")
            truth = truth_pair(a, b)
            outs = {}
            for arm, prune in (("BRQ", False), ("BRQ_PRUNED", True)):
                ctx = Ctx(cap=cap)
                r = discover_brq(build_basis(), [task], ctx, B=B,
                                 models=("exact", "const"), prune=prune)
                prog = r[0][1] if r else None
                vis = visible_pairs(strip_hidden(task))
                accepted = bool(prog is not None and program_matches(prog, vis))
                solved = bool(accepted and program_matches(prog, task["hidden_eval"])
                              and prog_pair(prog) == truth)
                outs[arm] = solved
                rows.append({"gate": "H", "seed": seed, "family": "ADVERSARIAL",
                             "param": k, "arm": arm, "accepted": accepted,
                             "solved": solved,
                             "false_positive": bool(accepted and not solved),
                             "ops": ctx.ops.n, "program": prog})
            rows.append({"gate": "H", "seed": seed, "family": "ADVERSARIAL_PAIR",
                         "param": k, "arm": "MISSED_CHECK",
                         "accepted": True, "solved": outs["BRQ"] == outs["BRQ_PRUNED"],
                         "false_positive": False, "ops": 0, "program": None})
    return rows, _summarize_H(rows)


def _summarize_H(rows):
    out = {}
    for fam in ("EXACT", "DENSE_CONST", "DENSE_LINEAR", "ADVERSARIAL", "ADVERSARIAL_PAIR"):
        out[fam] = {}
        for arm in ("NAIVE_RESIDUAL", "BRQ", "BRQ_UNSORTED", "BRQ_PRUNED",
                    "PRECOMP_BRUTE", "MISSED_CHECK"):
            rs = [r for r in rows if r["family"] == fam and r["arm"] == arm]
            if not rs:
                continue
            out[fam][arm] = {
                "n": len(rs),
                "solved": sum(r["solved"] for r in rs),
                "solve_rate": sum(r["solved"] for r in rs) / len(rs),
                "mean_ops": sum(r["ops"] for r in rs) / len(rs),
                "false_positives": sum(r["false_positive"] for r in rs),
            }
    return out


# ---------------------------------------------------------------------------
# Gate I: method transfer to a string domain
# ---------------------------------------------------------------------------

def exp_I(seeds, cap=4_000_000):
    rows = []
    sb = build_str_basis()
    for seed in seeds:
        tasks = string_tasks(seed)
        for name, t in tasks.items():
            for arm in ("EXACT_THEN_BRQ", "EXACT_ONLY", "BRQ_ONLY", "BRUTE", "RANDOM"):
                ctx = Ctx(cap=cap)
                p = None
                if arm in ("EXACT_THEN_BRQ", "EXACT_ONLY"):
                    r = discover_exact_quotient(sb, [t], ctx)
                    p = r[0][1] if r else None
                    if p is None and arm == "EXACT_THEN_BRQ":
                        r = discover_brq(sb, [t], ctx, B=256, base=STR_BASE,
                                         base_names=STR_BASE_NAMES)
                        p = r[0][1] if r else None
                elif arm == "BRQ_ONLY":
                    r = discover_brq(sb, [t], ctx, B=256, base=STR_BASE,
                                     base_names=STR_BASE_NAMES)
                    p = r[0][1] if r else None
                elif arm == "BRUTE":
                    r = discover_precomp_brute(sb, [t], ctx)
                    p = r[0][1] if r else None
                else:
                    rng = random.Random(f"strrand|{seed}|{name}")
                    nm = rng.choice([x for x, _k, _fn in sb])
                    p = {"kind": "monomial", "expr": nm}
                vis = visible_pairs(strip_hidden(t))
                accepted = bool(p is not None and program_matches(p, vis, base=STR_BASE))
                solved = bool(accepted and program_matches(p, t["hidden_eval"], base=STR_BASE))
                rows.append({"gate": "I", "seed": seed, "family": name, "arm": arm,
                             "accepted": accepted, "solved": solved,
                             "false_positive": bool(accepted and not solved),
                             "ops": ctx.ops.n, "program": p})
    return rows, _summarize_I(rows)


def _summarize_I(rows):
    out = {}
    for fam in STR_FAMILIES:
        out[fam] = {}
        for arm in ("EXACT_THEN_BRQ", "EXACT_ONLY", "BRQ_ONLY", "BRUTE", "RANDOM"):
            rs = [r for r in rows if r["family"] == fam and r["arm"] == arm]
            if not rs:
                continue
            out[fam][arm] = {
                "n": len(rs),
                "solved": sum(r["solved"] for r in rs),
                "solve_rate": sum(r["solved"] for r in rs) / len(rs),
                "mean_ops": sum(r["ops"] for r in rs) / len(rs),
                "false_positives": sum(r["false_positive"] for r in rs),
            }
    return out
