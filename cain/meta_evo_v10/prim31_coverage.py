"""RSI-PRIM-31: coverage-constrained third-order control.

PRIM-30's T3 selected `enable_primitive=False` because the development regime
orders contained no STATEFUL block.  On the independent S3 order it then lost
10.3 solve points.  PRIM-31 adds:

  1. A capability-coverage probe battery spanning every regime type the task
     grammar can generate (including STATEFUL).  A candidate second-order
     process may not disable a strategy that uniquely solves any probe task.
  2. Per-regime dev coverage constraints: a candidate may not sacrifice a
     development regime to improve the average.
  3. Explicit per-task operation budgets, so adaptive capability is measured
     at 1x/2x/5x the best frozen controller's cost.
  4. A sub-invention trigger: if an inherited operator library misses on a new
     factor pair, run a bounded flat operator search instead of failing.

This module imports the PRIM-30 engines; it does not modify them.
"""
from __future__ import annotations

import random

from cain.meta_evo_v10.prim30_core import BASE, Ctx, build_basis, build_task
from cain.meta_evo_v10.prim30_regime import (
    DEFAULT_PHI, PHI_GRID, PortfolioController, STRATEGIES,
    build_inherited_library, dev_objective, metrics, precompute_outcomes,
    regime_fn, simulate,
)
from cain.meta_evo_v10.prim30_compose import (
    apply_composition_library, discover_operator_sequence,
)

PROBE_REGIMES = ["EXACT", "SCHEMA", "BREAK", "ADD", "MIX", "NOISE",
                 "UNSEEN", "ADV", "STATEFUL"]


def build_probe_tasks(seed=550001, variants=5):
    out = []
    labels = []
    for i, reg in enumerate(PROBE_REGIMES):
        for j in range(variants):
            idx = i * variants + j
            out.append(build_task(regime_fn(reg, idx), seed + idx,
                                  f"PROBE|{reg}|{j}"))
            labels.append(reg)
    return out, labels


def probe_outcomes(c0, c1, c2, cap=300_000, seed=550001, variants=5):
    tasks, labels = build_probe_tasks(seed, variants=variants)
    out = []
    for reg in PROBE_REGIMES:
        idxs = [i for i, l in enumerate(labels) if l == reg]
        sub = [tasks[i] for i in idxs]
        sub_out = precompute_outcomes(sub, [reg] * len(sub), c0, cap=cap,
                                      basis_c1=c1, basis_c2=c2)
        out.extend(sub_out)
    return tasks, labels, out


def enabled(phi):
    out = []
    for s in STRATEGIES:
        if s == "RELATION" and not phi.get("enable_relation", True):
            continue
        if s == "PRIMITIVE" and not phi.get("enable_primitive", True):
            continue
        out.append(s)
    return out


def unique_probe_cover(probe_out, labels):
    """Strategies that are the only solver on at least one probe task."""
    cover = {}
    for i, row in enumerate(probe_out):
        solvers = [s for s, o in row.items() if o["solved"]]
        if len(solvers) == 1:
            cover.setdefault(solvers[0], []).append(labels[i])
    return cover


def probe_solve(phi, probe_out, labels):
    ctrl = PortfolioController(STRATEGIES, phi, seed=11)
    rows = simulate(ctrl, probe_out, labels)
    return metrics(rows, labels)


def probe_regime_solve(phi, probe_out, labels):
    ctrl = PortfolioController(STRATEGIES, phi, seed=11)
    rows = simulate(ctrl, probe_out, labels)
    return per_regime_solve(rows)


def flag_contribution(phi, probe_out, labels, flag):
    """Regimes where disabling a strategy flag loses >0.05 probe solve."""
    full = probe_regime_solve(phi, probe_out, labels)
    p2 = dict(phi)
    p2[flag] = False
    off = probe_regime_solve(p2, probe_out, labels)
    return {reg: full[reg] - off.get(reg, 0.0) for reg in full
            if full[reg] - off.get(reg, 0.0) > 0.05}


def per_regime_solve(rows):
    out = {}
    for r in rows:
        out.setdefault(r["regime"], []).append(r["solved"])
    return {k: sum(v) / len(v) for k, v in out.items()}


def best_fixed_per_regime(streams):
    """Best fixed strategy per regime on the development streams."""
    out = {}
    for st in streams:
        for reg in set(st["labels"]):
            idx = [i for i, l in enumerate(st["labels"]) if l == reg]
            for s in STRATEGIES:
                vals = [st["outcomes"][i][s]["solved"] for i in idx]
                rate = sum(vals) / max(1, len(vals))
                out[reg] = max(out.get(reg, 0.0), rate)
    return out


def coverage_report(phi, dev_streams, probe_task, probe_labels, probe_out,
                    default_phi=None, floor=0.90):
    """Return (ok, detail) for the coverage constraints."""
    default_phi = default_phi or DEFAULT_PHI
    cover = unique_probe_cover(probe_out, probe_labels)
    disabled_unique = {s: regs for s, regs in cover.items() if s not in enabled(phi)}
    base_probe = probe_solve(default_phi, probe_out, probe_labels)["solve_rate"]
    cand_probe = probe_solve(phi, probe_out, probe_labels)["solve_rate"]
    rel_need = flag_contribution({**phi, "enable_relation": True},
                                 probe_out, probe_labels, "enable_relation")
    prim_need = flag_contribution({**phi, "enable_primitive": True},
                                  probe_out, probe_labels, "enable_primitive")
    flag_violation = bool((not phi.get("enable_relation", True) and rel_need)
                          or (not phi.get("enable_primitive", True) and prim_need))
    # per-regime dev coverage
    best = best_fixed_per_regime(dev_streams)
    per = {}
    for st in dev_streams:
        rows = simulate(PortfolioController(STRATEGIES, phi, seed=11),
                        st["outcomes"], st["labels"])
        for reg, rate in per_regime_solve(rows).items():
            per.setdefault(reg, []).append(rate)
    per_mean = {k: sum(v) / len(v) for k, v in per.items()}
    regressions = {reg: (per_mean.get(reg, 0.0), best.get(reg, 0.0))
                   for reg in best
                   if per_mean.get(reg, 0.0) < floor * best[reg]}
    ok = (not disabled_unique and not flag_violation
          and cand_probe >= base_probe - 1e-9 and not regressions)
    return ok, {"disabled_unique": disabled_unique,
                "relation_needed": rel_need, "primitive_needed": prim_need,
                "flag_violation": flag_violation,
                "probe_default": base_probe, "probe_candidate": cand_probe,
                "regime_regressions": regressions, "per_regime": per_mean,
                "best_fixed_per_regime": best}


def select_phi_coverage(dev_streams, probe_task, probe_labels, probe_out,
                        strategies=None, start_phi=None, floor=0.90,
                        max_solve_drop=0.005):
    """Coverage-constrained T3: only candidates that preserve every regime."""
    strategies = strategies or STRATEGIES
    # default dev baseline
    base_solves = []
    for st in dev_streams:
        rows = simulate(PortfolioController(strategies, DEFAULT_PHI, seed=7),
                        st["outcomes"], st["labels"])
        base_solves.append(metrics(rows, st["labels"])["solve_rate"])
    base_solve = sum(base_solves) / max(1, len(base_solves))
    best = None
    trials = []
    for phi in PHI_GRID:
        p = dict(start_phi or {})
        p.update(phi)
        scores, solves = [], []
        for st in dev_streams:
            rows = simulate(PortfolioController(strategies, p, seed=7),
                            st["outcomes"], st["labels"])
            m = metrics(rows, st["labels"])
            scores.append(dev_objective(m, st["labels"]))
            solves.append(m["solve_rate"])
        sv = sum(solves) / max(1, len(solves))
        if sv < base_solve - max_solve_drop:
            trials.append({"phi": p, "eligible": False, "reason": "dev_solve",
                           "solve": sv})
            continue
        ok, detail = coverage_report(p, dev_streams, probe_task, probe_labels,
                                     probe_out, floor=floor)
        sc = sum(scores) / max(1, len(scores))
        trials.append({"phi": p, "eligible": bool(ok), "score": sc,
                       "solve": sv, "coverage": detail})
        if ok and (best is None or sc > best[0]):
            best = (sc, p, detail)
    if best is None:
        return dict(DEFAULT_PHI), 0.0, {"fallback": True, "trials": trials}
    return best[1], best[0], {"fallback": False, "coverage": best[2], "trials": trials}


def budgeted_phi(phi, ops_budget, max_tries=None):
    p = dict(phi)
    p["alloc_cap"] = int(ops_budget)
    if max_tries is not None:
        p["max_tries"] = int(max_tries)
    return p


# ---------------------------------------------------------------------------
# Sub-invention trigger
# ---------------------------------------------------------------------------

def fast_apply(lib, task, ctx: Ctx, ops=("AFF", "SQ"), max_extra_layers=1):
    """Anchor-prescreened library application: reject most programs in O(1)."""
    from cain.meta_evo_v10.prim30_core import (
        eval_program, program_matches, strip_hidden, visible_pairs,
    )
    from cain.meta_evo_v10.prim30_compose import apply_op
    vis = visible_pairs(strip_hidden(task))
    x0, y0 = vis[0]
    any_base = False
    for p in lib:
        ctx.ops.add(1)
        if eval_program(p, x0) != y0:
            continue
        any_base = True
        if program_matches(p, vis):
            return p
    if not any_base:
        return None
    frontier = list(lib)
    for _ in range(max_extra_layers):
        nxt = []
        for base in frontier:
            for op in ops:
                cand = apply_op(op, base)
                ctx.ops.add(1)
                if eval_program(cand, x0) != y0:
                    nxt.append(cand)
                    continue
                ctx.ops.add(len(vis))
                if program_matches(cand, vis):
                    return cand
                nxt.append(cand)
        frontier = nxt[:512]
    return None


def solve_with_trigger(lib, task, ctx: Ctx, level: int, ops=("AFF", "SQ"),
                       max_depth: int = 5):
    """Anchor-prescreened library first; on a miss, bounded flat sub-invention."""
    p = fast_apply(lib, task, ctx, ops=ops, max_extra_layers=1)
    if p is not None:
        return p, "LIBRARY"
    p, depth = discover_operator_sequence(task, build_basis(), ctx,
                                          max_depth=max_depth, ops=ops)
    if p is not None:
        return p, f"SUB_INVENTION:d{depth}"
    return None, "MISS"
