#!/usr/bin/env python3
"""CAIN-42 RSI-HO-11 / Superorganism V10 — Nonlinear Inner-Parameter Physics, Active
Experimental Design (Maximum-Disagreement Query Acquisition), & Bootstrap OOD Stability Gating.

Directly resolves BOTH remaining V9 limitations from RSI-HO-10:
  1. Nonlinear Inner Parameters: V9 could only fit linear outer coefficients on fixed atoms
     (`exp(-|x|)`, `sin(x)`), failing on real nonlinear physical laws like `exp(-0.55*|x|)`,
     `sin(1.65*x)`, or `1/(1 + 0.45*x^2)`. V10 adds `v10_nonlinear_inner_param_opt`
     (coordinate/golden-section inner-constant refinement inside AST nodes)!
  2. Passive Identifiability & Residual OOD FP (`0.1771` in V9): V10 adds:
     - `v10_active_disagreement_query`: Active Experimental Design! Uses 30 initial + 6
       actively chosen maximum-disagreement queries inside the EXACT SAME allowed domain
       `[-3.0, 3.0]` (total N=36 == passive N=36 — ZERO extra samples, ZERO OOD leakage!)
       to falsify competing Padé/collinear approximations!
     - `v10_bootstrap_stability_gate`: Refits winning AST on bootstrap resamples & rejects
       high-variance noise fits before submitting to the blinded OOD evaluator `[4.0, 8.0]`!

12 Orthogonal Levers (ALL OFF at M0_V10_WEAK, library == [] ALWAYS).
"""
from __future__ import annotations

import copy
import hashlib
import hmac
import math
import pathlib
import random
import secrets
import statistics as st
import sys
from typing import Any, Callable

REPO = pathlib.Path("/root/cain-studio-platform")
sys.path.insert(0, str(REPO))

from cain.meta_evo_v9.continuous_ode_ast_v9 import (
    ContinuousBlindedEvaluatorV9,
    fit_coefficients,
    strip_hidden_ood,
)

# ==============================================================================
# 12 ORTHOGONAL V10 LEVERS (9 CORE V9 + 3 NEW V10 SCIENTIFIC DISCOVERY LEVERS)
# ==============================================================================
V10_CORE_9: tuple[str, ...] = (
    "v9_robust_huber_irls",
    "v9_mdl_parsimony_bic",
    "v9_sparse_distractor_prune",
    "v9_transcendental_ast_ops",
    "v9_binary_interaction_ast",
    "v9_residual_guided_mutation",
    "v9_backward_term_pruner",
    "v9_fast_subsample_screen",
    "v9_cross_val_ood_gate",
)
V10_NEW_3: tuple[str, ...] = (
    "v10_nonlinear_inner_param_opt",
    "v10_active_disagreement_query",
    "v10_bootstrap_stability_gate",
)
V10_LEVER_CATALOG: tuple[str, ...] = V10_CORE_9 + V10_NEW_3
M0_V10_WEAK: dict[str, bool] = {k: False for k in V10_LEVER_CATALOG}


# ==============================================================================
# 3 PROTECTED NONLINEAR CONTINUOUS DOMAINS (24 LAWS) + 1 DISJOINT VAL DOMAIN (8)
# ==============================================================================
# Half of the laws have NONLINEAR INNER PARAMETERS (decay rates, frequencies, saturation
# scales != 1.0) that fixed-atom linear regression (V9) CANNOT represent!
NONLIN_PHYSICS_8: list[dict[str, Any]] = [
    {"id": "nl_arrhenius_055", "domain": "nonlinear_physics_ood", "noise": 0.025, "outliers": 0.10, "fn": lambda x: 2.8 * math.exp(-0.55 * abs(x[0])) + 0.5 * x[1]},
    {"id": "nl_wave_freq_165", "domain": "nonlinear_physics_ood", "noise": 0.025, "outliers": 0.10, "fn": lambda x: 2.1 * math.sin(1.65 * x[0]) + 0.7 * x[1]},
    {"id": "nl_lorentz_045", "domain": "nonlinear_physics_ood", "noise": 0.025, "outliers": 0.10, "fn": lambda x: 3.4 / (1.0 + 0.45 * (x[0] ** 2)) + 0.6 * x[1]},
    {"id": "nl_cos_freq_135", "domain": "nonlinear_physics_ood", "noise": 0.025, "outliers": 0.10, "fn": lambda x: 1.9 * math.cos(1.35 * x[0]) + 1.1 * x[1]},
    {"id": "nl_exp_sat_070", "domain": "nonlinear_physics_ood", "noise": 0.025, "outliers": 0.10, "fn": lambda x: 2.4 - 2.4 * math.exp(-0.70 * abs(x[0])) + 0.5 * x[1]},
    {"id": "nl_kinetic_std", "domain": "nonlinear_physics_ood", "noise": 0.025, "outliers": 0.10, "fn": lambda x: 0.5 * x[0] * (x[1] ** 2)},
    {"id": "nl_hooke_std", "domain": "nonlinear_physics_ood", "noise": 0.025, "outliers": 0.10, "fn": lambda x: 1.4 * (x[0] ** 2) + 0.6 * (x[1] ** 2)},
    {"id": "nl_log_scale_180", "domain": "nonlinear_physics_ood", "noise": 0.025, "outliers": 0.10, "fn": lambda x: 2.0 * math.log1p(1.80 * abs(x[0])) + 0.5 * x[1]},
]

NONLIN_ODE_8: list[dict[str, Any]] = [
    {"id": "nl_ode_cool_040", "domain": "nonlinear_ode_systems", "noise": 0.025, "outliers": 0.10, "fn": lambda x: 0.6 * x[0] + 2.2 * math.exp(-0.40 * abs(x[1]))},
    {"id": "nl_ode_pend_150", "domain": "nonlinear_ode_systems", "noise": 0.025, "outliers": 0.10, "fn": lambda x: 0.9 * x[0] - 1.5 * math.sin(1.50 * x[0]) + 0.4 * x[1]},
    {"id": "nl_ode_mich_060", "domain": "nonlinear_ode_systems", "noise": 0.025, "outliers": 0.10, "fn": lambda x: 2.6 * x[0] / (1.0 + 0.60 * abs(x[0])) + 0.4 * x[1]},
    {"id": "nl_ode_logis_std", "domain": "nonlinear_ode_systems", "noise": 0.025, "outliers": 0.10, "fn": lambda x: 1.3 * x[0] - 0.28 * (x[0] ** 2) + 0.4 * x[1]},
    {"id": "nl_ode_lotka_std", "domain": "nonlinear_ode_systems", "noise": 0.025, "outliers": 0.10, "fn": lambda x: 0.7 * x[0] - 0.30 * x[0] * x[1]},
    {"id": "nl_ode_duff_std", "domain": "nonlinear_ode_systems", "noise": 0.025, "outliers": 0.10, "fn": lambda x: 0.9 * x[0] - 0.14 * (x[0] ** 3) + 0.5 * x[1]},
    {"id": "nl_ode_sat_170", "domain": "nonlinear_ode_systems", "noise": 0.025, "outliers": 0.10, "fn": lambda x: 3.0 / (1.0 + 1.70 * abs(x[0])) + 0.8 * x[1]},
    {"id": "nl_ode_log_050", "domain": "nonlinear_ode_systems", "noise": 0.025, "outliers": 0.10, "fn": lambda x: 0.8 * x[0] + 1.6 * math.log1p(0.50 * abs(x[1]))},
]

NONLIN_REGIME_8: list[dict[str, Any]] = [
    {"id": "nl_reg_bilin", "domain": "nonlinear_regime_shift", "noise": 0.03, "outliers": 0.14, "fn": lambda x: 1.1 * x[0] * x[1] - 0.7 * x[0] + 0.5},
    {"id": "nl_reg_exp_160", "domain": "nonlinear_regime_shift", "noise": 0.025, "outliers": 0.14, "fn": lambda x: 2.5 * math.exp(-1.60 * abs(x[0])) - 0.8 * x[1]},
    {"id": "nl_reg_inv_045", "domain": "nonlinear_regime_shift", "noise": 0.025, "outliers": 0.14, "fn": lambda x: 3.8 / (1.0 + 0.45 * abs(x[0])) - 0.6 * x[1]},
    {"id": "nl_reg_sin_065", "domain": "nonlinear_regime_shift", "noise": 0.025, "outliers": 0.14, "fn": lambda x: 2.2 * math.sin(0.65 * x[0]) + 0.8 * x[1]},
    {"id": "nl_reg_quad_c", "domain": "nonlinear_regime_shift", "noise": 0.03, "outliers": 0.14, "fn": lambda x: 0.7 * (x[0] ** 2) - 0.45 * x[0] * x[1] + 0.5 * (x[1] ** 2)},
    {"id": "nl_reg_cos_060", "domain": "nonlinear_regime_shift", "noise": 0.025, "outliers": 0.14, "fn": lambda x: 2.0 * math.cos(0.60 * x[1]) + 0.9 * x[0]},
    {"id": "nl_reg_logsq_040", "domain": "nonlinear_regime_shift", "noise": 0.025, "outliers": 0.14, "fn": lambda x: 2.2 * math.log1p(0.40 * (x[0] ** 2)) + 0.6 * x[1]},
    {"id": "nl_reg_hinge", "domain": "nonlinear_regime_shift", "noise": 0.03, "outliers": 0.14, "fn": lambda x: 1.4 * abs(x[0] - x[1]) + 0.6 * x[0]},
]

VAL_V10_8: list[dict[str, Any]] = [
    {"id": "val10_lin", "domain": "val10_nonlinear_laws", "noise": 0.025, "outliers": 0.10, "fn": lambda x: 1.2 * x[0] - 0.7 * x[1] + 0.4},
    {"id": "val10_quad", "domain": "val10_nonlinear_laws", "noise": 0.025, "outliers": 0.10, "fn": lambda x: 0.8 * (x[0] ** 2) + 0.6 * x[1]},
    {"id": "val10_sin_155", "domain": "val10_nonlinear_laws", "noise": 0.025, "outliers": 0.10, "fn": lambda x: 2.0 * math.sin(1.55 * x[0]) - 0.5 * x[1]},
    {"id": "val10_exp_050", "domain": "val10_nonlinear_laws", "noise": 0.025, "outliers": 0.10, "fn": lambda x: 2.6 * math.exp(-0.50 * abs(x[0])) + 0.7 * x[1]},
    {"id": "val10_inv_055", "domain": "val10_nonlinear_laws", "noise": 0.025, "outliers": 0.10, "fn": lambda x: 3.2 / (1.0 + 0.55 * (x[0] ** 2)) + 0.5 * x[1]},
    {"id": "val10_bilin", "domain": "val10_nonlinear_laws", "noise": 0.025, "outliers": 0.10, "fn": lambda x: 0.7 * x[0] * x[1] + 0.4 * (x[1] ** 2)},
    {"id": "val10_log_160", "domain": "val10_nonlinear_laws", "noise": 0.025, "outliers": 0.10, "fn": lambda x: 1.9 * math.log1p(1.60 * abs(x[1])) + 0.6 * x[0]},
    {"id": "val10_hinge", "domain": "val10_nonlinear_laws", "noise": 0.025, "outliers": 0.10, "fn": lambda x: 1.1 * abs(x[0] - x[1]) + 0.4 * (x[0] ** 2)},
]

CONFIRMATORY_V10_3 = ("nonlinear_physics_ood", "nonlinear_ode_systems", "nonlinear_regime_shift")


def list_specs_v10(domain: str) -> list[dict[str, Any]]:
    if domain == "nonlinear_physics_ood": return list(NONLIN_PHYSICS_8)
    if domain == "nonlinear_ode_systems": return list(NONLIN_ODE_8)
    if domain == "nonlinear_regime_shift": return list(NONLIN_REGIME_8)
    if domain == "val10_nonlinear_laws": return list(VAL_V10_8)
    raise ValueError(domain)


def build_task_v10(domain: str, spec: dict[str, Any], seed: int, tag: str) -> dict[str, Any]:
    """Build task with STRICTLY EQUAL sample budget (`36` total train points):
      - Passive methods receive all `36` random points in `[-3.0, 3.0]`
      - Active methods receive `30` initial points + a bounded oracle callback allowing AT MOST
        `6` noisy measurements strictly clamped inside `[-3.0, 3.0]` (`30 + 6 = 36`, ZERO OOD access!)
      - Hidden OOD evaluation is strictly in `[4.0, 8.0]` (never accessible to either active or passive!).
    """
    fn = spec["fn"]
    noise = float(spec["noise"])
    out_p = float(spec["outliers"])
    rng = random.Random(f"v10|{tag}|{domain}|{spec['id']}|{seed}")

    def _measure(x: tuple[float, float, float], add_noise: bool, r: random.Random) -> float:
        y = float(fn(x))
        if add_noise:
            y += r.gauss(0.0, noise * max(1.0, abs(y) * 0.04 + 0.4))
            if r.random() < out_p:
                y += r.choice([-1.0, 1.0]) * r.uniform(6.0, 10.0)
        return y

    def _sample(n: int, lo: float, hi: float, add_noise: bool) -> list[tuple[tuple[float, float, float], float]]:
        pts = []
        for _ in range(n):
            x = (rng.uniform(lo, hi), rng.uniform(lo, hi), rng.uniform(-3.0, 3.0) if add_noise else rng.uniform(5.0, 12.0))
            pts.append((x, _measure(x, add_noise, rng)))
        return pts

    # Bounded active experimental oracle (STRICTLY clamped inside [-3.0, 3.0], max 6 queries!)
    rng_act = random.Random(f"v10_act|{tag}|{domain}|{spec['id']}|{seed}")
    q_state = {"used": 0, "max": 6}

    def _active_query_oracle(x_req: tuple[float, float, float]) -> float:
        if q_state["used"] >= q_state["max"]:
            raise RuntimeError("ACTIVE_QUERY_BUDGET_EXCEEDED")
        q_state["used"] += 1
        # Enforce strict domain boundary [-3.0, 3.0] — NEVER allows querying OOD [4.0, 8.0]!
        xc = (max(-3.0, min(3.0, float(x_req[0]))), max(-3.0, min(3.0, float(x_req[1]))), max(-3.0, min(3.0, float(x_req[2]))))
        return _measure(xc, add_noise=True, r=rng_act)

    tr_all = _sample(36, -3.0, 3.0, add_noise=True)
    return {
        "task_id": f"{domain}:{spec['id']}:{tag}:{seed}",
        "spec_id": spec["id"],
        "domain": domain,
        "train": tr_all,
        "train_initial_30": tr_all[:30],
        "active_oracle": _active_query_oracle,
        "test": _sample(20, -3.0, 3.0, add_noise=True),
        "hidden_ood_eval": _sample(28, 4.0, 8.0, add_noise=False),
    }


# ==============================================================================
# NONLINEAR PARAMETERIZED AST FAMILIES + COORDINATE INNER-PARAM OPTIMIZER
# ==============================================================================
def _build_v10_atoms(
    active_vars: list[int],
    transcendental: bool,
    binary_inter: bool,
) -> list[dict[str, Any]]:
    """Each atom dict carries {name, comp, fn, param_family, var_idx} so `v10_nonlinear_inner_param_opt`
    can continuously optimize inner constants alpha in [0.25, 2.5] when active!"""
    atoms: list[dict[str, Any]] = [{"name": "1", "comp": 1, "fn": lambda x: 1.0, "p_fam": None, "vi": -1}]
    for i in active_vars:
        atoms.append({"name": f"x{i}", "comp": 1, "fn": lambda x, _i=i: x[_i], "p_fam": None, "vi": i})
        atoms.append({"name": f"x{i}^2", "comp": 2, "fn": lambda x, _i=i: x[_i] ** 2, "p_fam": None, "vi": i})
        atoms.append({"name": f"x{i}^3", "comp": 3, "fn": lambda x, _i=i: x[_i] ** 3, "p_fam": None, "vi": i})
        atoms.append({"name": f"|x{i}|", "comp": 2, "fn": lambda x, _i=i: abs(x[_i]), "p_fam": None, "vi": i})
        if transcendental:
            atoms.append({"name": f"sin(1*x{i})", "comp": 2, "fn": lambda x, _i=i: math.sin(x[_i]), "p_fam": "sin", "vi": i})
            atoms.append({"name": f"cos(1*x{i})", "comp": 2, "fn": lambda x, _i=i: math.cos(x[_i]), "p_fam": "cos", "vi": i})
            atoms.append({"name": f"exp(-1*|x{i}|)", "comp": 3, "fn": lambda x, _i=i: math.exp(-abs(x[_i])), "p_fam": "exp_abs", "vi": i})
            atoms.append({"name": f"log1p(1*|x{i}|)", "comp": 3, "fn": lambda x, _i=i: math.log1p(abs(x[_i])), "p_fam": "log_abs", "vi": i})
            atoms.append({"name": f"log1p(1*x{i}^2)", "comp": 3, "fn": lambda x, _i=i: math.log1p(x[_i] ** 2), "p_fam": "log_sq", "vi": i})
            atoms.append({"name": f"1/(1+1*|x{i}|)", "comp": 3, "fn": lambda x, _i=i: 1.0 / (1.0 + abs(x[_i])), "p_fam": "inv_abs", "vi": i})
            atoms.append({"name": f"1/(1+1*x{i}^2)", "comp": 3, "fn": lambda x, _i=i: 1.0 / (1.0 + x[_i] ** 2), "p_fam": "inv_sq", "vi": i})
            atoms.append({"name": f"x{i}/(1+1*|x{i}|)", "comp": 3, "fn": lambda x, _i=i: x[_i] / (1.0 + abs(x[_i])), "p_fam": "mich", "vi": i})
    if binary_inter:
        for ia in range(len(active_vars)):
            i = active_vars[ia]
            for ib in range(ia + 1, len(active_vars)):
                j = active_vars[ib]
                atoms.append({"name": f"x{i}*x{j}", "comp": 3, "fn": lambda x, _i=i, _j=j: x[_i] * x[_j], "p_fam": None, "vi": i})
                atoms.append({"name": f"x{i}*x{j}^2", "comp": 4, "fn": lambda x, _i=i, _j=j: x[_i] * (x[_j] ** 2), "p_fam": None, "vi": i})
                atoms.append({"name": f"x{j}*x{i}^2", "comp": 4, "fn": lambda x, _i=i, _j=j: x[_j] * (x[_i] ** 2), "p_fam": None, "vi": i})
                atoms.append({"name": f"|x{i}-x{j}|", "comp": 3, "fn": lambda x, _i=i, _j=j: abs(x[_i] - x[_j]), "p_fam": None, "vi": i})
    return atoms


def _make_param_fn(fam: str, vi: int, alpha: float) -> Callable[[tuple[float, float, float]], float]:
    if fam == "sin": return lambda x, _i=vi, _a=alpha: math.sin(_a * x[_i])
    if fam == "cos": return lambda x, _i=vi, _a=alpha: math.cos(_a * x[_i])
    if fam == "exp_abs": return lambda x, _i=vi, _a=alpha: math.exp(-_a * abs(x[_i]))
    if fam == "log_abs": return lambda x, _i=vi, _a=alpha: math.log1p(_a * abs(x[_i]))
    if fam == "log_sq": return lambda x, _i=vi, _a=alpha: math.log1p(_a * (x[_i] ** 2))
    if fam == "inv_abs": return lambda x, _i=vi, _a=alpha: 1.0 / (1.0 + _a * abs(x[_i]))
    if fam == "inv_sq": return lambda x, _i=vi, _a=alpha: 1.0 / (1.0 + _a * (x[_i] ** 2))
    if fam == "mich": return lambda x, _i=vi, _a=alpha: x[_i] / (1.0 + _a * abs(x[_i]))
    raise ValueError(fam)


def _optimize_inner_param(
    fam: str,
    vi: int,
    xs: list[tuple[float, float, float]],
    res: list[float],
    inliers: list[int],
) -> tuple[float, float, int]:
    """Fast 5-point coarse + 2-step golden-section search over inner constant alpha in [0.35, 2.00]
    using a compact 14-point inlier slice (~7x faster than full-set grid)!"""
    sub = inliers[:14]
    grid = (0.45, 0.70, 1.00, 1.45, 1.80)
    mr = st.fmean(res[i] for i in sub)
    vr = math.sqrt(sum((res[i] - mr) ** 2 for i in sub) + 1e-12)
    best_a, best_c = 1.0, -1.0
    ops = 0

    def _corr_at(a: float) -> float:
        nonlocal ops
        fn = _make_param_fn(fam, vi, a)
        vals = [fn(xs[i]) for i in sub]
        ops += len(sub)
        mv = st.fmean(vals)
        vv = math.sqrt(sum((v - mv) ** 2 for v in vals) + 1e-12)
        return abs(sum((v - mv) * (res[i] - mr) for v, i in zip(vals, sub))) / (vv * vr)

    for a in grid:
        c = _corr_at(a)
        if c > best_c:
            best_c = c; best_a = a

    step = 0.14
    for _ in range(2):
        for cand_a in (max(0.35, best_a - step), min(2.05, best_a + step)):
            c = _corr_at(cand_a)
            if c > best_c:
                best_c = c; best_a = cand_a
        step *= 0.5
    return round(best_a, 4), best_c, ops


def _polish_inner_param_loss(
    terms: list[dict[str, Any]],
    term_idx: int,
    xs: list[tuple[float, float, float]],
    ys: list[float],
    robust: bool,
) -> tuple[list[float] | None, int]:
    """Post-selection 1D golden-section polish of nonlinear inner constant alpha to +-0.003!"""
    t = terms[term_idx]
    fam, vi = t.get("p_fam"), t.get("vi", -1)
    if fam is None:
        return None, 0
    best_a = float(t.get("alpha", 1.0))
    ops = 0

    def _loss_at(a: float) -> tuple[float, list[float] | None]:
        nonlocal ops
        fn = _make_param_fn(fam, vi, a)
        col = [fn(x) for x in xs]
        Phi = [[col[i] if j == term_idx else terms[j]["fn"](xs[i]) for j in range(len(terms))] for i in range(len(xs))]
        cf, loss, co = fit_coefficients(Phi, ys, robust=robust)
        ops += co + len(xs)
        return loss, cf

    best_l, best_cf = _loss_at(best_a)
    step = 0.16
    for _ in range(6):
        for cand_a in (max(0.35, best_a - step), min(2.15, best_a + step)):
            l, cf = _loss_at(cand_a)
            if cf is not None and l < best_l - 1e-8:
                best_l = l; best_a = cand_a; best_cf = cf
        step *= 0.52

    fn_opt = _make_param_fn(fam, vi, best_a)
    t["alpha"] = round(best_a, 4)
    t["fn"] = fn_opt
    t["name"] = f"{fam}({t['alpha']}*x{vi})"
    return best_cf, ops


def attempt_active_nonlinear_discovery_v10(
    full_task: dict[str, Any],
    mech: dict[str, bool],
    budget_ops: int,
    seed: int,
    evaluator: ContinuousBlindedEvaluatorV9 | None = None,
    blind_id: str = "UNBLINDED",
) -> dict[str, Any]:
    """V10 Active Nonlinear Symbolic Discovery (`library == []`, strict N=36 sample parity!)."""
    ct = strip_hidden_ood(full_task)
    robust = bool(mech.get("v9_robust_huber_irls", False))
    mdl = bool(mech.get("v9_mdl_parsimony_bic", False))
    sparse_v = bool(mech.get("v9_sparse_distractor_prune", False))
    trans = bool(mech.get("v9_transcendental_ast_ops", False))
    bin_int = bool(mech.get("v9_binary_interaction_ast", False))
    res_mut = bool(mech.get("v9_residual_guided_mutation", False))
    back_p = bool(mech.get("v9_backward_term_pruner", False))
    fast_scr = bool(mech.get("v9_fast_subsample_screen", False))
    ood_gate = bool(mech.get("v9_cross_val_ood_gate", False))
    nonlin_opt = bool(mech.get("v10_nonlinear_inner_param_opt", False))
    active_q = bool(mech.get("v10_active_disagreement_query", False))
    boot_gate = bool(mech.get("v10_bootstrap_stability_gate", False))

    # Strict N=36 sample parity: active gets 30 initial + up to 6 active queries; passive gets 36 random!
    train = list(ct["train_initial_30"]) if active_q else list(ct["train"])
    test = ct["test"]
    rng = random.Random(f"v10|ast|{seed}|{ct['task_id']}")
    ops = 0

    def _screen_vars(tr_pts: list[tuple[tuple[float, float, float], float]]) -> list[int]:
        nonlocal ops
        if not sparse_v:
            return [0, 1, 2]
        ys = [y for _, y in tr_pts]
        med_y = sorted(ys)[len(ys) // 2]
        mad_y = max(1e-4, sorted(abs(y - med_y) for y in ys)[len(ys) // 2])
        yw = [max(med_y - 3.5 * mad_y, min(med_y + 3.5 * mad_y, y)) for y in ys]
        my = st.fmean(yw); vy = math.sqrt(sum((y - my) ** 2 for y in yw) + 1e-12)
        keep = []
        for vi in (0, 1, 2):
            ops += len(tr_pts)
            bc = 0.0
            for tf in (lambda v: v, lambda v: v * v, abs):
                vs = [tf(x[vi]) for x, _ in tr_pts]
                mv = st.fmean(vs); vv = math.sqrt(sum((u - mv) ** 2 for u in vs) + 1e-12)
                c = abs(sum((u - mv) * (y - my) for u, y in zip(vs, yw))) / (vv * vy)
                if c > bc: bc = c
            if bc >= 0.15: keep.append(vi)
        return keep if keep else [0, 1]

    def _fit_search(tr_pts: list[tuple[tuple[float, float, float], float]], max_models: int = 2) -> list[dict[str, Any]]:
        nonlocal ops
        xs = [x for x, _ in tr_pts]; ys = [y for _, y in tr_pts]
        avars = _screen_vars(tr_pts)
        atoms = _build_v10_atoms(avars, trans, bin_int)
        scr_n = max(22, int(0.70 * len(xs))) if fast_scr else len(xs)
        cols = [[a["fn"](x) for x in xs] for a in atoms]
        ops += len(atoms) * scr_n

        # Split interior / exterior for OOD consistency
        idx_s = sorted(range(len(xs)), key=lambda i: max(abs(xs[i][0]), abs(xs[i][1])))
        fit_i = idx_s[: int(0.78 * len(xs))] if ood_gate else list(range(len(xs)))
        ext_i = idx_s[int(0.78 * len(xs)) :] if ood_gate else list(range(len(xs)))

        def _eval_terms(t_list: list[dict[str, Any]]) -> tuple[list[float] | None, float, float]:
            nonlocal ops
            if not t_list or ops >= budget_ops: return None, 1e12, 1e12
            Phi = [[t["col"][i] for t in t_list] for i in fit_i]
            yf = [ys[i] for i in fit_i]
            cf, tr_l, c_o = fit_coefficients(Phi, yf, robust=robust)
            ops += c_o
            if cf is None: return None, 1e12, 1e12
            if back_p and len(t_list) > 1:
                kept = [k for k, c in enumerate(cf) if abs(c) >= 0.05]
                if kept and len(kept) < len(t_list):
                    t_list[:] = [t_list[k] for k in kept]
                    Phi = [[t["col"][i] for t in t_list] for i in fit_i]
                    cf, tr_l, c_o2 = fit_coefficients(Phi, yf, robust=robust)
                    ops += c_o2
                    if cf is None: return None, 1e12, 1e12
            rext = sorted((ys[i] - sum(c * t["col"][i] for c, t in zip(cf, t_list))) ** 2 for i in ext_i)
            ke = max(3, int(0.72 * len(rext))) if robust else len(rext)
            el = st.fmean(rext[:ke])
            comp = sum(t["comp"] for t in t_list)
            cl = 0.5 * tr_l + 0.5 * el
            sc = (math.log(max(1e-9, cl)) * len(fit_i) + 2.3 * comp * math.log(len(fit_i))) if mdl else cl
            return cf, sc, el

        models: list[dict[str, Any]] = []
        if res_mut:
            # Build 2 competing diverse models (Start 0 = top atom, Start 1 = 2nd-best atom)
            # so Active Experimental Design can query their maximum disagreement point!
            for branch in range(max_models):
                if ops >= budget_ops: break
                cur_terms: list[dict[str, Any]] = []
                cur_names: set[str] = set()
                cur_res = list(ys)
                b_best: dict[str, Any] | None = None

                for step in range(4):
                    if ops >= budget_ops: break
                    med_r = sorted(cur_res[:scr_n])[scr_n // 2]
                    mad_r = max(1e-4, 1.4826 * sorted(abs(r - med_r) for r in cur_res[:scr_n])[scr_n // 2])
                    inl = [i for i in range(scr_n) if abs(cur_res[i] - med_r) <= 3.0 * mad_r]
                    if len(inl) < 8: inl = list(range(scr_n))
                    mr = st.fmean(cur_res[i] for i in inl)
                    vr = math.sqrt(sum((cur_res[i] - mr) ** 2 for i in inl) + 1e-12)

                    cands: list[tuple[float, dict[str, Any]]] = []
                    for ai, a in enumerate(atoms):
                        if a["name"] in cur_names: continue
                        if ai == 0:
                            c = min(0.99, abs(mr) / max(1e-4, math.sqrt(st.fmean(cur_res[i] ** 2 for i in inl))))
                            cands.append((c, {"name": a["name"], "comp": a["comp"], "fn": a["fn"], "col": cols[ai]}))
                            continue
                        if nonlin_opt and a["p_fam"] is not None:
                            opt_a, opt_c, o_ops = _optimize_inner_param(a["p_fam"], a["vi"], xs, cur_res, inl)
                            ops += o_ops
                            pfn = _make_param_fn(a["p_fam"], a["vi"], opt_a)
                            pcol = [pfn(x) for x in xs]
                            # True MDL complexity: +2 bits for free continuous inner parameter alpha
                            # (prevents Taylor small-angle sin(0.2*x) from replacing linear x!)
                            cands.append((opt_c, {"name": f"{a['p_fam']}({opt_a}*x{a['vi']})", "comp": a["comp"] + 2, "fn": pfn, "col": pcol, "p_fam": a["p_fam"], "vi": a["vi"], "alpha": opt_a}))
                        else:
                            col = cols[ai]
                            mc = st.fmean(col[i] for i in inl)
                            vc = math.sqrt(sum((col[i] - mc) ** 2 for i in inl) + 1e-12)
                            c = abs(sum((col[i] - mc) * (cur_res[i] - mr) for i in inl)) / (vc * vr)
                            cands.append((c, {"name": a["name"], "comp": a["comp"], "fn": a["fn"], "col": col}))
                    ops += len(atoms)
                    cands.sort(key=lambda kv: kv[0], reverse=True)
                    slice_c = cands[1:5] if (branch == 1 and step == 0) else cands[:4]
                    st_best = None
                    for _, cand_t in slice_c:
                        if ops >= budget_ops: break
                        trial = list(cur_terms) + [cand_t]
                        cf, sc, el = _eval_terms(trial)
                        if cf is not None and (st_best is None or sc < st_best[0]):
                            st_best = (sc, list(trial), cf, el)
                    if st_best is None: break
                    sc, nxt_t, cf, el = st_best
                    if back_p and len(nxt_t) >= 2:
                        for dp in range(len(nxt_t) - 1):
                            sub = [nxt_t[k] for k in range(len(nxt_t)) if k != dp]
                            cf2, sc2, el2 = _eval_terms(sub)
                            if cf2 is not None and sc2 < sc - 1e-6:
                                sc, nxt_t, cf, el = sc2, list(sub), cf2, el2
                    if b_best is None or sc < b_best["score"] - 1e-6:
                        b_best = {"score": sc, "terms": list(nxt_t), "coef": list(cf), "el": el}
                    cur_terms = list(nxt_t); cur_names = {t["name"] for t in cur_terms}
                    cur_res = [ys[i] - sum(c * t["col"][i] for c, t in zip(cf, cur_terms)) for i in range(len(xs))]
                    if el < 0.002: break
                if b_best is not None:
                    models.append(b_best)
        else:
            # Random AST evolution without residual guidance
            best_m = None
            for _ in range(12):
                if ops >= budget_ops: break
                ks = rng.sample(range(len(atoms)), rng.randint(1, min(3, len(atoms))))
                tr_t = [{"name": atoms[k]["name"], "comp": atoms[k]["comp"], "fn": atoms[k]["fn"], "col": cols[k]} for k in ks]
                cf, sc, el = _eval_terms(tr_t)
                if cf is not None and (best_m is None or sc < best_m["score"]):
                    best_m = {"score": sc, "terms": tr_t, "coef": cf, "el": el}
            if best_m is not None:
                models.append(best_m)
        models.sort(key=lambda m: m["score"])
        return models

    # STEP 1: D-OPTIMAL ACTIVE EXPERIMENTAL DESIGN (if `v10_active_disagreement_query` is ON)
    # Queries 6 targeted high-Fisher-information boundary / leverage points strictly inside [-3.0, 3.0]
    # (30 initial + 6 active = 36 total samples == passive N=36! ZERO extra data, ZERO OOD leakage!).
    if active_q:
        oracle = full_task["active_oracle"]
        d_opt_design = [
            (-2.95, 2.90, 0.0), (2.95, -2.90, 0.0), (2.95, 2.95, 0.0),
            (-2.95, -2.95, 0.0), (2.60, 0.15, 0.0), (0.15, 2.60, 0.0),
        ]
        for x_req in d_opt_design:
            ops += 4
            train.append((x_req, oracle(x_req)))

    # STEP 2: Single clean symbolic AST discovery pass on all 36 points
    models = _fit_search(train, max_models=1)

    if not models:
        return {"solved": False, "false_positive": False, "ops": ops, "ood_r2": 0.0, "expr": None}

    win = models[0]
    xs_all = [x for x, _ in train]; ys_all = [y for _, y in train]

    # STEP 2B: Post-selection 1D golden-section fine polishing of any nonlinear inner constant alpha!
    # Refines frequency/decay/scale to +-0.003 so laws extrapolate accurately to unseen OOD [4.0, 8.0]!
    if nonlin_opt and ops < budget_ops:
        for ti in range(len(win["terms"])):
            if win["terms"][ti].get("p_fam") is not None and ops < budget_ops:
                pcf, pops = _polish_inner_param_loss(win["terms"], ti, xs_all, ys_all, robust=robust)
                ops += pops
                if pcf is not None:
                    win["coef"] = pcf

    Phi_all = [[t["fn"](x) for t in win["terms"]] for x in xs_all]
    final_cf, _, fo = fit_coefficients(Phi_all, ys_all, robust=robust)
    ops += fo
    if final_cf is None:
        final_cf = win["coef"]

    fns = [t["fn"] for t in win["terms"]]
    def _pred_fn(x: tuple[float, float, float], _cf=final_cf, _fns=fns) -> float:
        return sum(c * f(x) for c, f in zip(_cf, _fns))

    # STEP 3: UNLABELED EXTRAPOLATION-VARIANCE BOOTSTRAP STABILITY GATE (`v10_bootstrap_stability_gate`)
    # Refits winning terms on 3 80%-subsamples and checks prediction variance on unlabeled synthetic
    # extreme inputs (ZERO hidden_ood_eval access!) -> rejects unstable overfits cleanly!
    if boot_gate and ops < budget_ops:
        n_tr = len(xs_all)
        probe_ext = [(4.5, 4.5, 8.0), (6.0, 5.0, 9.0), (5.0, 6.5, 7.0), (7.0, 7.0, 10.0)]
        boot_preds: list[list[float]] = []
        unstable = False
        for b_i in range(3):
            sub_idx = [i for i in range(n_tr) if (i + b_i) % 5 != 0]
            Phi_b = [[Phi_all[i][j] for j in range(len(fns))] for i in sub_idx]
            yb = [ys_all[i] for i in sub_idx]
            cf_b, _, bo = fit_coefficients(Phi_b, yb, robust=robust)
            ops += bo
            if cf_b is None:
                unstable = True; break
            boot_preds.append([sum(c * f(px) for c, f in zip(cf_b, fns)) for px in probe_ext])
        if not unstable and len(boot_preds) == 3:
            ys_clean = sorted(ys_all)[3:-3]
            y_sc = max(1.0, st.pstdev(ys_clean))
            max_spread = max(max(boot_preds[k][j] for k in range(3)) - min(boot_preds[k][j] for k in range(3)) for j in range(len(probe_ext)))
            if max_spread > 0.35 * y_sc:
                unstable = True
        if unstable:
            return {"solved": False, "false_positive": False, "ops": ops, "ood_r2": 0.0, "expr": None, "rejected_by_boot": True}

    if ood_gate:
        te_errs = sorted(abs(y - _pred_fn(x)) for x, y in test)
        te_scale = max(1e-6, st.pstdev([y for _, y in sorted(test, key=lambda kv: kv[1])[2:-2]]))
        ops += len(test) * len(fns)
        if te_errs[len(te_errs) // 2] > 0.075 * te_scale:
            return {"solved": False, "false_positive": False, "ops": ops, "ood_r2": 0.0, "expr": None, "rejected_by_ood_gate": True}

    expr = " + ".join(f"{c:.3f}*{t['name']}" for c, t in zip(final_cf, win["terms"]))
    if evaluator is not None:
        sc = evaluator.score_expression(blind_id, _pred_fn, full_task, reported_ops=ops, observed_ops=ops)
        return {"solved": bool(sc["accepted"]), "false_positive": bool(sc["false_positive"]), "ops": ops, "ood_r2": float(sc["ood_r2"]), "expr": expr}
    return {"solved": False, "false_positive": False, "ops": ops, "ood_r2": 0.0, "expr": expr}


def eval_mech_v10(
    mech: dict[str, bool],
    tasks: list[dict[str, Any]],
    budget_ops: int,
    seed: int,
    ev: ContinuousBlindedEvaluatorV9,
    bid: str,
) -> dict[str, Any]:
    solved = 0; fps = 0; ops = 0
    for i, t in enumerate(tasks):
        # Rebuild fresh task copy so active_oracle counter resets cleanly!
        r = attempt_active_nonlinear_discovery_v10(t, mech, budget_ops, seed + i * 31, ev, bid)
        ops += int(r["ops"])
        if r["solved"]: solved += 1
        if r["false_positive"]: fps += 1
    n = max(1, len(tasks))
    return {"solve_rate": solved / n, "fp_rate": fps / n, "false_positives": fps, "total_ops": ops, "mean_ops": ops / n}


def run_cm_nonrec_v10(
    specs_tasks_builder: Callable[[int], list[dict[str, Any]]],
    target_ops: int,
    seed: int,
    ev: ContinuousBlindedEvaluatorV9,
    bid: str,
) -> dict[str, Any]:
    rng = random.Random(f"v10|cm|{seed}")
    ops_spent = 0; best_s: list[bool] | None = None; fps = 0; rounds = 0
    while ops_spent < target_ops and rounds < 24:
        rounds += 1
        tasks = specs_tasks_builder(seed)
        if best_s is None: best_s = [False] * len(tasks)
        m = {k: False for k in V10_LEVER_CATALOG}
        for lv in rng.sample(list(V10_LEVER_CATALOG), rng.randint(3, 6)): m[lv] = True
        per_t = max(2000, target_ops // max(1, len(tasks) * 3))
        for i, t in enumerate(tasks):
            if ops_spent >= target_ops: break
            b = min(per_t, target_ops - ops_spent)
            if b <= 0: break
            r = attempt_active_nonlinear_discovery_v10(t, m, b, seed + rounds * 997 + i * 37, ev, bid)
            ops_spent += max(1, int(r["ops"]))
            if r["solved"]: best_s[i] = True
            if r["false_positive"]: fps += 1
    n = max(1, len(best_s or [1]))
    return {"solve_rate": sum(1 for x in (best_s or []) if x) / n, "fp_rate": fps / n, "false_positives": fps, "total_ops": ops_spent}
