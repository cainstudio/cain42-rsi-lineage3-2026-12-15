"""RSI-PRIM-32: default-relative coverage, hard budgets, failure probes,
and sub-invention inheritance.

Fixes the three PRIM-31 implementation errors:
  1. Coverage is measured against the *current default* per regime, not against
     an infeasible best-fixed frontier.
  2. Budgeted portfolio uses an upper-bound per-strategy cost model and skips a
     strategy whose bound exceeds the remaining budget, so realized ops stay
     inside the budget.
  3. The two PRIM-31 fresh-seed false positives are permanent adversarial probe
     tasks; a selected policy must not lose them.
"""
from __future__ import annotations

import random

from cain.meta_evo_v10.prim30_core import Ctx, build_basis, build_task
from cain.meta_evo_v10.prim30_regime import (
    DEFAULT_PHI, PHI_GRID, PortfolioController, STRATEGIES,
    build_inherited_library, dev_objective, generate_stream, make_schedule,
    metrics, oracle_rows, precompute_outcomes, regime_fn, simulate,
)
from cain.meta_evo_v10.prim30_compose import (
    apply_composition_library, discover_operator_sequence, grow_composition_library,
    nested_aff_fn,
)
from cain.meta_evo_v10.prim30_experiments import _depth_train
from cain.meta_evo_v10.prim30_families import DEPTH_PAIRS
from cain.meta_evo_v10.prim31_coverage import (
    build_probe_tasks, enabled, flag_contribution, per_regime_solve,
    probe_regime_solve, solve_with_trigger, unique_probe_cover,
)

# The two PRIM-31 fresh-seed false positives: (template, seed, task_index, regime)
KNOWN_FP = [("S2", 771006, 34, "NOISE"), ("S2", 771008, 32, "NOISE")]


def failure_probe_tasks():
    """Regenerate the exact PRIM-31 false-positive tasks as probes."""
    out = []
    labels = []
    for tmpl, seed, idx, reg in KNOWN_FP:
        tasks, labels_all = generate_stream(make_schedule(tmpl, seed, 9, 6), seed)
        out.append(tasks[idx])
        labels.append("FP_NOISE")
    return out, labels


def probe2(c0, c1, c2, cap=300_000, seed=550101, variants=5):
    tasks, labels = build_probe_tasks(seed, variants=variants)
    fp_tasks, fp_labels = failure_probe_tasks()
    tasks = tasks + fp_tasks
    labels = labels + fp_labels
    grouped = {}
    for reg in sorted(set(labels)):
        idxs = [i for i, l in enumerate(labels) if l == reg]
        grouped[reg] = precompute_outcomes([tasks[i] for i in idxs],
                                           [reg] * len(idxs), c0, cap=cap,
                                           basis_c1=c1, basis_c2=c2)
    cursor = {k: 0 for k in grouped}
    out = []
    for reg in labels:
        out.append(grouped[reg][cursor[reg]])
        cursor[reg] += 1
    return tasks, labels, out


def _mean_per(rows):
    d = {}
    for r in rows:
        d.setdefault(r["regime"], []).append(r["solved"])
    return {k: sum(v) / len(v) for k, v in d.items()}


def _default_metrics(dev_streams):
    per = {}
    for st in dev_streams:
        rows = simulate(PortfolioController(STRATEGIES, DEFAULT_PHI, seed=7),
                        st["outcomes"], st["labels"])
        for reg, rate in _mean_per(rows).items():
            per.setdefault(reg, []).append(rate)
    return {k: sum(v) / len(v) for k, v in per.items()}


def select_phi_dr(dev_streams, probe_out, probe_labels, floor=0.05,
                  max_solve_drop=0.005):
    """Default-relative coverage selector."""
    base_per = _default_metrics(dev_streams)
    base_solve = sum(
        metrics(simulate(PortfolioController(STRATEGIES, DEFAULT_PHI, seed=7),
                         st["outcomes"], st["labels"]), st["labels"])["solve_rate"]
        for st in dev_streams) / len(dev_streams)
    base_probe_per = probe_regime_solve(DEFAULT_PHI, probe_out, probe_labels)
    cover = unique_probe_cover(probe_out, probe_labels)
    rel_need = flag_contribution({**DEFAULT_PHI, "enable_relation": True},
                                 probe_out, probe_labels, "enable_relation")
    prim_need = flag_contribution({**DEFAULT_PHI, "enable_primitive": True},
                                  probe_out, probe_labels, "enable_primitive")
    grid = list(PHI_GRID)
    for w in (64, 128):
        for lam in (0.0, 0.000002):
            grid.append({"window": w, "lambda_cost": lam, "explore": 0.08,
                         "epsilon": 0.0, "alloc_cap": 400000, "max_tries": 9,
                         "enable_relation": True, "enable_primitive": True,
                         "routing": "score", "hysteresis": 0.0})
    best = None
    trials = []
    for phi in grid:
        p = dict(phi)
        scores, solves, fas = [], [], []
        for st in dev_streams:
            rows = simulate(PortfolioController(STRATEGIES, p, seed=7),
                            st["outcomes"], st["labels"])
            m = metrics(rows, st["labels"])
            scores.append(dev_objective(m, st["labels"]) - 0.15 * m["false_alarm_rate"])
            solves.append(m["solve_rate"])
            fas.append(m["false_alarm_rate"])
        sv = sum(solves) / len(solves)
        fa = sum(fas) / len(fas)
        if sv < base_solve - max_solve_drop:
            trials.append({"phi": p, "eligible": False, "reason": "dev_solve",
                           "solve": sv})
            continue
        dev_per = {}
        for st in dev_streams:
            rows = simulate(PortfolioController(STRATEGIES, p, seed=7),
                            st["outcomes"], st["labels"])
            for reg, rate in _mean_per(rows).items():
                dev_per.setdefault(reg, []).append(rate)
        dev_per = {k: sum(v) / len(v) for k, v in dev_per.items()}
        dev_bad = {r: (dev_per.get(r, 0.0), base_per[r]) for r in base_per
                   if dev_per.get(r, 0.0) < base_per[r] - floor}
        probe_per = probe_regime_solve(p, probe_out, probe_labels)
        probe_bad = {r: (probe_per.get(r, 0.0), base_probe_per[r])
                     for r in base_probe_per
                     if probe_per.get(r, 0.0) < base_probe_per[r] - floor}
        disabled = {s: v for s, v in cover.items() if s not in enabled(p)}
        flag_bad = ((not p.get("enable_relation", True) and rel_need)
                    or (not p.get("enable_primitive", True) and prim_need))
        ok = not (dev_bad or probe_bad or disabled or flag_bad)
        sc = sum(scores) / len(scores)
        trials.append({"phi": p, "eligible": bool(ok), "score": sc, "solve": sv,
                       "fa": fa, "dev_bad": dev_bad, "probe_bad": probe_bad,
                       "disabled": disabled, "flag_bad": bool(flag_bad)})
        if ok and (best is None or sc > best[0]):
            best = (sc, p)
    if best is None:
        return dict(DEFAULT_PHI), 0.0, {"fallback": True, "trials": trials,
                                        "base_per": base_per}
    return best[1], best[0], {"fallback": False, "base_per": base_per,
                              "trials": trials}


# ---------------------------------------------------------------------------
# Hard-budget portfolio
# ---------------------------------------------------------------------------

def estimate_costs(probe_out):
    costs = {}
    for row in probe_out:
        for s, o in row.items():
            costs[s] = max(costs.get(s, 0), int(o["ops"]))
    return costs


def simulate_hard_budget(phi, outcomes, labels, costs, budget):
    ctrl = PortfolioController(STRATEGIES, phi, seed=11)
    ctrl.reset()
    rows = []
    rng = random.Random(12345)
    for i, (row, lab) in enumerate(zip(outcomes, labels)):
        order = ctrl.choose(i, row, rng)
        spent = 0
        solved = accepted_any = fp = False
        chosen = "ABSTAIN"
        tried = []
        for s in order:
            if costs.get(s, 10 ** 9) > budget - spent:
                continue
            o = row[s]
            spent += o["ops"]
            tried.append(s)
            if o["accepted"]:
                accepted_any = True
                chosen = s
                solved = bool(o["solved"])
                fp = bool(not solved)
                break
            if spent >= budget:
                break
        trace = [(s, row[s]["accepted"], row[s]["solved"], row[s]["ops"])
                 for s in tried]
        ctrl.update(i, trace)
        rows.append({"regime": lab, "strategy": chosen, "solved": solved,
                     "accepted": accepted_any, "fp": fp, "ops": spent,
                     "tried": tried})
    return rows


# ---------------------------------------------------------------------------
# Sub-invention inheritance
# ---------------------------------------------------------------------------

NEW_PAIRS = [("sum", "max"), ("min", "range"), ("sum_sq", "len"), ("max", "sum_sq")]


def inheritance(seeds, cap=2_000_000):
    rows = []
    c0 = build_basis()
    for seed in seeds:
        by3 = _depth_train(seed, 3, DEPTH_PAIRS[:4])
        lctx = Ctx(cap=cap)
        lib, _ = grow_composition_library(by3, c0, lctx, max_level=3)
        for j, (a, b) in enumerate(NEW_PAIRS):
            task_a = build_task(nested_aff_fn(a, b, 4), seed + 1, f"INH_A|{j}")
            task_b = build_task(nested_aff_fn(a, b, 4), seed + 1001, f"INH_B|{j}")
            # first occurrence: trigger
            ca = Ctx(cap=cap)
            pa, mode_a = solve_with_trigger(lib, task_a, ca, level=4)
            # inherit the discovered program
            lib2 = ([pa] + lib) if pa is not None else lib
            cb = Ctx(cap=cap)
            pb = apply_composition_library(lib2, task_b, cb, max_extra_layers=0)
            inherit_ok = pb is not None
            if pb is None:
                pb, _ = solve_with_trigger(lib2, task_b, cb, level=4)
            # flat baseline on task B
            cc = Ctx(cap=cap)
            pf, _ = discover_operator_sequence(task_b, c0, cc, max_depth=5)
            from cain.meta_evo_v10.prim30_core import program_matches, visible_pairs, strip_hidden
            def solved(p, t):
                if p is None:
                    return False
                return (program_matches(p, visible_pairs(strip_hidden(t)))
                        and program_matches(p, t["hidden_eval"]))
            rows.append({"seed": seed, "target": j,
                         "trigger_solve": solved(pa, task_a),
                         "trigger_ops": ca.ops.n, "trigger_mode": mode_a,
                         "inherit_solve": solved(pb, task_b),
                         "inherit_ops": cb.ops.n, "inherit_direct": inherit_ok,
                         "flat_solve": solved(pf, task_b),
                         "flat_ops": cc.ops.n,
                         "program_a": pa, "program_b": pb})
    return rows, summarize_inheritance(rows)


def summarize_inheritance(rows):
    out = {}
    for key in ("trigger", "inherit", "flat"):
        out[key] = {
            "n": len(rows),
            "solved": sum(1 for r in rows if r[f"{key}_solve"]),
            "solve_rate": sum(1 for r in rows if r[f"{key}_solve"]) / max(1, len(rows)),
            "mean_ops": sum(r[f"{key}_ops"] for r in rows) / max(1, len(rows)),
            "direct_library_hits": (sum(1 for r in rows if r["inherit_direct"])
                                    if key == "inherit" else None),
        }
    return out
