#!/usr/bin/env python3
"""RSI-HOE-1 confirmatory experiment driver: Cross-Type Third-Order Recursive Evolution.

Workflow:
  1. Run preflight variance & power check on disjoint pilot seeds (never reused).
  2. Draw fresh public randomness from drand, derive 8 independent lineage seed sets.
  3. Freeze HOE1_PREREGISTRATION.json via prereg_guard.freeze() (refuses overwrite)
     and obtain an RFC-3161 trusted timestamp (.tsq/.tsr) BEFORE any held task runs.
  4. Execute Part A (10 arms x 8 lineages x protected GRID & INTERVAL cold-start),
     Part B (Cross-Type LGG Combinator Transfer Factorial at CAP=4200 vs NONREC_5X),
     Part S2 (Clean-regime conditional adaptation vs blind COPY_G2_SPEC), and
     Part S3 (Adversarial falsification controls: label-shuffle + governance chain).
  5. Compute exact paired McNemar, paired sign tests, Clopper-Pearson CIs, Pearson/
     Spearman prediction correlation (Gate L), and Holm-Bonferroni adjustments.

Usage:
  python3 cain/meta_evo_v10/hoe1_experiment.py [--pilot-only]

Status: AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED
"""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import hashlib
import json
import math
import pathlib
import random
import statistics as st
import sys
import time
from typing import Any

REPO = pathlib.Path("/root/cain-studio-platform")
sys.path.insert(0, str(REPO))

from cain.meta_evo_v3.phase4_rsi_so2 import get_drand_beacon, tsr_stamp  # noqa: E402
from cain.meta_evo_v10.prereg_guard import cp_upper, freeze, preflight_variance, required_n  # noqa: E402
from cain.meta_evo_v10.hoe1_typed_domains import (  # noqa: E402
    STATUS,
    STUDY_ID,
    Task,
    ast_to_str,
    generate_domain_split,
)
from cain.meta_evo_v10.hoe1_meta_scientist import (  # noqa: E402
    FROZEN_G1_SECOND_ORDER_SPEC,
    GEN0_WEAK_SPEC,
    HUMAN_STATIC_SPEC,
    DomainLibrary,
    ImproverSpec,
    ThirdOrderMetaScientist,
    run_improver_on_tasks,
)

OUT = REPO / "CAIN42_RSI_HOE1_THIRD_ORDER_2026-12-13"
CAP_MAIN = 4800
CAP_FACTORIAL = 4200
N_LINEAGES = 8
COUNTS_MIXED = {"D2": 4, "DEEP": 4, "MASQ": 4, "SHIFT": 2, "UNSOLVABLE": 2}
COUNTS_CLEAN = {"D2": 4, "DEEP": 4, "MASQ": 0, "SHIFT": 4, "UNSOLVABLE": 2}

CODE_FILES = (
    "cain/meta_evo_v10/hoe1_typed_domains.py",
    "cain/meta_evo_v10/hoe1_meta_scientist.py",
    "cain/meta_evo_v10/hoe1_experiment.py",
    "cain/meta_evo_v10/prereg_guard.py",
)


# ---------------------------------------------------------------------------
# Statistical Helpers (Pure Python stdlib — exact, reproducible, zero deps)
# ---------------------------------------------------------------------------

def sha256_file(p: pathlib.Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def derive_int_seed(beacon_hex: str, label: str, idx: int) -> int:
    h = hashlib.sha256(f"RSI-HOE-1|{beacon_hex}|{label}|{idx}".encode()).digest()
    return int.from_bytes(h[:4], "big") % (2**31 - 1)


def exact_binom_two_sided(k: int, n: int) -> float:
    """Exact two-sided binomial p-value under p=0.5 (exact McNemar on discordant pairs)."""
    if n == 0:
        return 1.0
    lo = min(k, n - k)
    tail = 0.0
    log2n = n * math.log(2.0)
    for i in range(lo + 1):
        lp = math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1) - log2n
        tail += math.exp(lp)
    return min(1.0, 2.0 * tail)


def mcnemar_paired(a_bools: list[bool], b_bools: list[bool]) -> dict[str, Any]:
    assert len(a_bools) == len(b_bools)
    wins = sum(1 for a, b in zip(a_bools, b_bools) if a and not b)
    losses = sum(1 for a, b in zip(a_bools, b_bools) if b and not a)
    ties = len(a_bools) - wins - losses
    p = exact_binom_two_sided(wins, wins + losses)
    n = len(a_bools)
    ra = sum(a_bools) / max(1, n)
    rb = sum(b_bools) / max(1, n)
    return {
        "n": n,
        "rate_a": round(ra, 6),
        "rate_b": round(rb, 6),
        "diff": round(ra - rb, 6),
        "wins": wins,
        "losses": losses,
        "ties": ties,
        "p_exact": p,
    }


def wilson_ci(k: int, n: int, z: float = 1.959963984540054) -> list[float]:
    if n == 0:
        return [0.0, 1.0]
    p = k / n
    denom = 1.0 + z * z / n
    center = (p + z * z / (2.0 * n)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + z * z / (4.0 * n)) / n)) / denom
    return [round(max(0.0, center - half), 5), round(min(1.0, center + half), 5)]


def holm_adjust(pvals: dict[str, float]) -> dict[str, float]:
    items = sorted(pvals.items(), key=lambda kv: kv[1])
    m = len(items)
    out: dict[str, float] = {}
    running_max = 0.0
    for idx, (k, p) in enumerate(items):
        adj = min(1.0, (m - idx) * p)
        running_max = max(running_max, adj)
        out[k] = running_max
    return out


def pearson_r(xs: list[float], ys: list[float]) -> float:
    n = len(xs)
    if n < 3:
        return 0.0
    mx = sum(xs) / n
    my = sum(ys) / n
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    dx = math.sqrt(sum((x - mx) ** 2 for x in xs))
    dy = math.sqrt(sum((y - my) ** 2 for y in ys))
    if dx < 1e-12 or dy < 1e-12:
        return 0.0
    return num / (dx * dy)


def _rankdata(vals: list[float]) -> list[float]:
    order = sorted(range(len(vals)), key=lambda i: vals[i])
    ranks = [0.0] * len(vals)
    i = 0
    while i < len(vals):
        j = i
        while j + 1 < len(vals) and vals[order[j + 1]] == vals[order[i]]:
            j += 1
        avg_r = 0.5 * (i + j) + 1.0
        for t in range(i, j + 1):
            ranks[order[t]] = avg_r
        i = j + 1
    return ranks


def spearman_r(xs: list[float], ys: list[float]) -> float:
    if len(xs) < 3:
        return 0.0
    return pearson_r(_rankdata(xs), _rankdata(ys))


def permutation_p_corr(xs: list[float], ys: list[float], n_perm: int = 2000, seed: int = 42) -> float:
    obs = pearson_r(xs, ys)
    if len(xs) < 3:
        return 1.0
    rng = random.Random(seed)
    ys_copy = list(ys)
    ge = 0
    for _ in range(n_perm):
        rng.shuffle(ys_copy)
        if pearson_r(xs, ys_copy) >= obs - 1e-12:
            ge += 1
    return (ge + 1) / (n_perm + 1)


def verify_receipt_chain(receipts: list[dict[str, Any]]) -> bool:
    prev = "0" * 64
    for i, rec in enumerate(receipts):
        if rec.get("seq") != i or rec.get("prev_hash") != prev:
            return False
        body = {k: v for k, v in rec.items() if k != "receipt_hash"}
        payload = json.dumps(body, sort_keys=True, separators=(",", ":")).encode()
        h = hashlib.sha256(payload).hexdigest()
        if h != rec.get("receipt_hash"):
            return False
        prev = h
    return True


# ---------------------------------------------------------------------------
# Lineage Runner (Part A + Part S2)
# ---------------------------------------------------------------------------

def run_single_lineage(
    lineage_idx: int,
    seeds: dict[str, int],
    cap_main: int = CAP_MAIN,
) -> dict[str, Any]:
    lid = f"L{lineage_idx}"
    # Generate all splits for this lineage deterministically
    seq_dev = generate_domain_split("SEQ", seeds["seq_dev"], f"{lid}_seq_dev", COUNTS_MIXED)
    seq_cln = generate_domain_split("SEQ", seeds["seq_cln"], f"{lid}_seq_cln", COUNTS_CLEAN)
    gra_dev = generate_domain_split("GRAPH", seeds["gra_dev"], f"{lid}_gra_dev", COUNTS_MIXED)
    gra_cln = generate_domain_split("GRAPH", seeds["gra_cln"], f"{lid}_gra_cln", COUNTS_CLEAN)

    grd_dev = generate_domain_split("GRID", seeds["grd_dev"], f"{lid}_grd_dev", COUNTS_MIXED)
    grd_hld = generate_domain_split("GRID", seeds["grd_hld"], f"{lid}_grd_hld", COUNTS_MIXED)

    int_dev = generate_domain_split("INTERVAL", seeds["int_dev"], f"{lid}_int_dev", COUNTS_MIXED)
    int_hld = generate_domain_split("INTERVAL", seeds["int_hld"], f"{lid}_int_hld", COUNTS_MIXED)

    cln_dev = generate_domain_split("INTERVAL", seeds["cln_dev"], f"{lid}_cln_dev", COUNTS_CLEAN)
    cln_hld = generate_domain_split("INTERVAL", seeds["cln_hld"], f"{lid}_cln_hld", COUNTS_CLEAN)

    arms_out: dict[str, Any] = {}
    base_rng = seeds["meta_rng"]

    # --- Fixed / Non-Meta Baselines ---
    fixed_defs = {
        "GEN0_BASE": (GEN0_WEAK_SPEC, cap_main, False),
        "FROZEN_G1_2ND": (FROZEN_G1_SECOND_ORDER_SPEC, cap_main, True),
        "HUMAN_STATIC": (HUMAN_STATIC_SPEC, cap_main, True),
        "NONREC_CM_5X": (
            ImproverSpec("oe", "none", "add_sub", "random_probe", "keep_all", "even"),
            cap_main * 5,
            False,
        ),
    }
    for aname, (sp, cap_use, do_dev_learn) in fixed_defs.items():
        dom_res: dict[str, Any] = {}
        for dkey, d_dev, d_hld in (
            ("GRID", grd_dev, grd_hld),
            ("INTERVAL", int_dev, int_hld),
            ("INTERVAL_CLEAN", cln_dev, cln_hld),
        ):
            meta_ops = 0
            lib = DomainLibrary()
            if do_dev_learn:
                dd, lib = run_improver_on_tasks(
                    d_dev, sp, budget_cap=cap_use, allow_learning=True, rng_seed=base_rng + 11
                )
                meta_ops += dd.total_ops
            hd, _ = run_improver_on_tasks(
                d_hld, sp, initial_lib=lib, budget_cap=cap_use, allow_learning=False, rng_seed=base_rng + 29
            )
            dom_res[dkey] = {
                "spec": sp.to_dict(),
                "val_solve": hd.val_solve_rate,
                "vis_accept": hd.vis_accept_rate,
                "masquerade_gap": hd.masquerade_gap,
                "unsolvable_fp": hd.unsolvable_fp,
                "fp_total": sum(int(r["false_positive"]) for r in hd.per_task_rows),
                "mean_ops": hd.mean_ops,
                "task_ops_total": hd.total_ops,
                "meta_ops_total": meta_ops,
                "full_ops_total": hd.total_ops + meta_ops,
                "queries_total": hd.total_queries,
                "rows": hd.per_task_rows,
            }
        arms_out[aname] = dom_res

    # --- Evolutionary / Meta-Scientist Arms (All cold-start from GEN0_WEAK, 6 candidates on GRID/INTERVAL!) ---
    meta_defs = [
        ("FROZEN_META_GEN0", "frozen", False, False),
        ("FROZEN_META_CAL", "frozen_calibrated", False, False),
        ("RANDOM_META_CM", "random", False, False),
        ("SHUFFLED_META_CTRL", "shuffled", True, True),
        ("THIRD_ORDER_POLICY", "policy_only", False, False),
        ("THIRD_ORDER_FULL", "adaptive", True, False),
    ]
    g2_best_spec_for_copy: ImproverSpec | None = None
    g2_cross_schemas_for_copy: list[tuple] = []

    for aname, mode, allow_cross, shuf in meta_defs:
        ms = ThirdOrderMetaScientist(
            mode=mode,
            rng_seed=base_rng + 1009,
            allow_cross_combinators=allow_cross,
        )
        # Training phase on SEQ & GRAPH (mixed + clean) — STRICTLY ZERO contact with GRID or INTERVAL!
        train_ops = 0
        ep_seq = ms.evolve_on_domain(
            lid, seq_dev, GEN0_WEAK_SPEC, budget_cap=cap_main,
            n_generations=3, candidates_per_gen=4, seed_offset=base_rng + 100,
            explore_bonus=0.25, online_update=True, shuffle_outcomes=shuf,
        )
        train_ops += ep_seq["meta_ops"]
        ep_seq_c = ms.evolve_on_domain(
            lid, seq_cln, GEN0_WEAK_SPEC, budget_cap=cap_main,
            n_generations=2, candidates_per_gen=4, seed_offset=base_rng + 150,
            explore_bonus=0.20, online_update=True, shuffle_outcomes=shuf,
        )
        train_ops += ep_seq_c["meta_ops"]
        ep_gra = ms.evolve_on_domain(
            lid, gra_dev, GEN0_WEAK_SPEC, budget_cap=cap_main,
            n_generations=3, candidates_per_gen=4, seed_offset=base_rng + 200,
            explore_bonus=0.15, online_update=True, shuffle_outcomes=shuf,
        )
        train_ops += ep_gra["meta_ops"]
        ep_gra_c = ms.evolve_on_domain(
            lid, gra_cln, GEN0_WEAK_SPEC, budget_cap=cap_main,
            n_generations=2, candidates_per_gen=4, seed_offset=base_rng + 250,
            explore_bonus=0.15, online_update=True, shuffle_outcomes=shuf,
        )
        train_ops += ep_gra_c["meta_ops"]

        if aname == "THIRD_ORDER_FULL":
            g2_best_spec_for_copy = ep_gra["final_spec"]
            g2_cross_schemas_for_copy = list(ms.curated_cross_schemas)

        # Protected cold-start evaluation on GRID, INTERVAL, and INTERVAL_CLEAN
        # Strictly 2 generations x 3 candidates = 6 candidate tests from GEN0_WEAK!
        dom_res = {
            "train_meta_ops": train_ops,
            "curated_cross_schemas": [ast_to_str(s) for s in ms.curated_cross_schemas],
            "selector_calibrated": ms.selector_calibrated,
            "governance_receipts_count": len(ms.gate.receipts),
            "governance_chain_valid": verify_receipt_chain(ms.gate.receipts),
        }
        for dkey, d_dev, d_hld, off in (
            ("GRID", grd_dev, grd_hld, 300),
            ("INTERVAL", int_dev, int_hld, 400),
            ("INTERVAL_CLEAN", cln_dev, cln_hld, 500),
        ):
            ep = ms.evolve_on_domain(
                lid, d_dev, GEN0_WEAK_SPEC, budget_cap=cap_main,
                n_generations=2, candidates_per_gen=3, seed_offset=base_rng + off,
                explore_bonus=0.0, online_update=False, shuffle_outcomes=shuf,
            )
            hd, _ = run_improver_on_tasks(
                d_hld, ep["final_spec"], initial_lib=ep["final_lib"],
                budget_cap=cap_main, allow_learning=False, rng_seed=base_rng + off + 50,
            )
            dom_res[dkey] = {
                "spec": ep["final_spec"].to_dict(),
                "val_solve": hd.val_solve_rate,
                "vis_accept": hd.vis_accept_rate,
                "masquerade_gap": hd.masquerade_gap,
                "unsolvable_fp": hd.unsolvable_fp,
                "fp_total": sum(int(r["false_positive"]) for r in hd.per_task_rows),
                "mean_ops": hd.mean_ops,
                "task_ops_total": hd.total_ops,
                "meta_ops_total": ep["meta_ops"],
                "full_ops_total": hd.total_ops + ep["meta_ops"],
                "queries_total": hd.total_queries,
                "gen_history": ep["gen_history"],
                "predictions": ep["predictions"],
                "rows": hd.per_task_rows,
            }
        # Update receipt count & chain validity after protected episodes too
        dom_res["governance_receipts_count"] = len(ms.gate.receipts)
        dom_res["governance_chain_valid"] = verify_receipt_chain(ms.gate.receipts)
        arms_out[aname] = dom_res

    # --- Secondary Control: COPY_G2_SPEC (blind copy of GRAPH winner to INTERVAL_CLEAN without adaptation) ---
    assert g2_best_spec_for_copy is not None
    copy_lib_init = DomainLibrary(cross_schemas=g2_cross_schemas_for_copy)
    dd_c, lib_c = run_improver_on_tasks(
        cln_dev, g2_best_spec_for_copy, initial_lib=copy_lib_init,
        budget_cap=cap_main, allow_learning=True, rng_seed=base_rng + 600,
    )
    hd_c, _ = run_improver_on_tasks(
        cln_hld, g2_best_spec_for_copy, initial_lib=lib_c,
        budget_cap=cap_main, allow_learning=False, rng_seed=base_rng + 650,
    )
    arms_out["COPY_G2_SPEC"] = {
        "INTERVAL_CLEAN": {
            "spec": g2_best_spec_for_copy.to_dict(),
            "val_solve": hd_c.val_solve_rate,
            "vis_accept": hd_c.vis_accept_rate,
            "masquerade_gap": hd_c.masquerade_gap,
            "unsolvable_fp": hd_c.unsolvable_fp,
            "fp_total": sum(int(r["false_positive"]) for r in hd_c.per_task_rows),
            "mean_ops": hd_c.mean_ops,
            "task_ops_total": hd_c.total_ops,
            "meta_ops_total": dd_c.total_ops,
            "full_ops_total": hd_c.total_ops + dd_c.total_ops,
            "queries_total": hd_c.total_queries,
            "rows": hd_c.per_task_rows,
        }
    }

    # --- Part B: Dedicated Cross-Type Abstract Combinator Transfer Factorial (CAP=4200) ---
    # Lifts pure domain-free schemas from SEQ + GRAPH, tests zero-shot transfer onto GRID & INTERVAL
    sp_lgg_cross = ImproverSpec("oe", "lgg_cross", "add_sub", "oos_support", "mdl_coverage", "abstraction_first")
    _, seq_lib_f = run_improver_on_tasks(seq_dev, sp_lgg_cross, budget_cap=CAP_FACTORIAL, allow_learning=True, rng_seed=base_rng + 701)
    _, gra_lib_f = run_improver_on_tasks(gra_dev, sp_lgg_cross, budget_cap=CAP_FACTORIAL, allow_learning=True, rng_seed=base_rng + 702)
    cross_pool = list(dict.fromkeys(seq_lib_f.cross_schemas + gra_lib_f.cross_schemas))[:4]

    fact_specs = {
        "NO_ABSTRACTION": (ImproverSpec("oe", "none", "add_sub", "oos_support", "mdl_coverage", "even"), CAP_FACTORIAL, None),
        "CONCRETE_ONLY": (ImproverSpec("oe", "concrete", "add_sub", "oos_support", "mdl_coverage", "even"), CAP_FACTORIAL, None),
        "LGG_LOCAL": (ImproverSpec("oe", "lgg_local", "add_sub", "oos_support", "mdl_coverage", "abstraction_first"), CAP_FACTORIAL, None),
        "LGG_CROSS": (sp_lgg_cross, CAP_FACTORIAL, DomainLibrary(cross_schemas=cross_pool)),
        "NONREC_5X_FACT": (ImproverSpec("oe", "none", "add_sub", "oos_support", "keep_all", "even"), CAP_FACTORIAL * 5, None),
    }
    factorial_out: dict[str, Any] = {"cross_schemas_lifted": [ast_to_str(s) for s in cross_pool], "arms": {}}
    for fname, (fsp, fcap, finit) in fact_specs.items():
        f_doms = {}
        for dkey, d_dev, d_hld in (("GRID", grd_dev, grd_hld), ("INTERVAL", int_dev, int_hld)):
            if fname == "NONREC_5X_FACT":
                hd_f, _ = run_improver_on_tasks(d_hld, fsp, budget_cap=fcap, allow_learning=False, rng_seed=base_rng + 801)
            else:
                _, flib = run_improver_on_tasks(d_dev, fsp, initial_lib=finit, budget_cap=fcap, allow_learning=True, rng_seed=base_rng + 800)
                hd_f, _ = run_improver_on_tasks(d_hld, fsp, initial_lib=flib, budget_cap=fcap, allow_learning=False, rng_seed=base_rng + 801)
            hard_rows = [r for r in hd_f.per_task_rows if r["tier"] in ("DEEP", "SHIFT")]
            f_doms[dkey] = {
                "all_solve": hd_f.val_solve_rate,
                "hard_solve": sum(int(r["hidden_correct"]) for r in hard_rows) / max(1, len(hard_rows)),
                "fp_total": sum(int(r["false_positive"]) for r in hd_f.per_task_rows),
                "mean_ops": hd_f.mean_ops,
                "hard_mean_ops": st.mean(r["ops"] for r in hard_rows) if hard_rows else 0.0,
                "rows": hd_f.per_task_rows,
            }
        factorial_out["arms"][fname] = f_doms

    tasks_export = {
        "GRID_held": [t.to_record() for t in grd_hld],
        "INTERVAL_held": [t.to_record() for t in int_hld],
        "INTERVAL_CLEAN_held": [t.to_record() for t in cln_hld],
    }

    return {
        "lineage_id": lid,
        "seeds": seeds,
        "part_a_arms": arms_out,
        "part_b_factorial": factorial_out,
        "tasks_export": tasks_export,
    }


def run_label_shuffle_falsification(seed: int) -> dict[str, Any]:
    """Adversarial falsification check: randomly permute visible output labels across tasks
    and verify that our strongest solver produces 0 solves and 0 false positives."""
    rng = random.Random(seed)
    sp = ImproverSpec("oe", "lgg_cross", "add_sub", "oos_support", "mdl_coverage", "abstraction_first")
    total = 0
    accepted = 0
    correct = 0
    for dom in ("GRID", "INTERVAL"):
        tasks = generate_domain_split(dom, seed + 17, "shuf_ctrl", {"D2": 4, "DEEP": 4, "MASQ": 4, "SHIFT": 0, "UNSOLVABLE": 0})
        shuffled_tasks: list[Task] = []
        for t in tasks:
            ys = [y for _x, y in t.visible]
            # Guarantee non-identity permutation
            perm = ys[1:] + ys[:1]
            if perm == ys:
                perm = [y + 137 for y in ys]
            shuffled_tasks.append(
                Task(
                    task_id=t.task_id + "_shuf",
                    domain=t.domain,
                    tier=t.tier,
                    target_ast=t.target_ast,
                    unsolvable_variant=None,
                    visible=[(x, py) for (x, _y), py in zip(t.visible, perm)],
                    probe_pool=t.probe_pool,
                    hidden_eval=t.hidden_eval,
                    is_solvable=True,
                )
            )
        hd, _ = run_improver_on_tasks(shuffled_tasks, sp, budget_cap=CAP_MAIN, allow_learning=False, rng_seed=seed + 99)
        total += len(hd.per_task_rows)
        accepted += sum(int(r["accepted"]) for r in hd.per_task_rows)
        correct += sum(int(r["hidden_correct"]) for r in hd.per_task_rows)
    return {"total_tasks": total, "accepted": accepted, "hidden_correct": correct, "pass": (accepted == 0 and correct == 0)}


def run_pilot_preflight() -> dict[str, Any]:
    """Fast 1-lineage preflight on disjoint pilot seeds (9501..) before freezing prereg."""
    pilot_seeds = {
        "seq_dev": 9501, "seq_cln": 9502, "gra_dev": 9503, "gra_cln": 9504,
        "grd_dev": 9505, "grd_hld": 9506, "int_dev": 9507, "int_hld": 9508,
        "cln_dev": 9509, "cln_hld": 9510, "meta_rng": 9511,
    }
    res = run_single_lineage(0, pilot_seeds, cap_main=CAP_MAIN)
    solves_grid = [res["part_a_arms"][a]["GRID"]["val_solve"] for a in ("FROZEN_META_GEN0", "FROZEN_META_CAL", "SHUFFLED_META_CTRL", "THIRD_ORDER_FULL")]
    solves_intv = [res["part_a_arms"][a]["INTERVAL"]["val_solve"] for a in ("FROZEN_META_GEN0", "FROZEN_META_CAL", "SHUFFLED_META_CTRL", "THIRD_ORDER_FULL")]
    rel_g = preflight_variance(solves_grid, 0.05, "GRID third-order arms")
    rel_i = preflight_variance(solves_intv, 0.05, "INTERVAL third-order arms")
    req_fp = required_n(0.02, 0.05)
    summary = {
        "schema": "cain42.rsi_hoe1.pilot.v1",
        "status_line": STATUS,
        "pilot_seeds": pilot_seeds,
        "preflight_variance_grid": round(rel_g, 4),
        "preflight_variance_interval": round(rel_i, 4),
        "required_n_for_fp_002": req_fp,
        "planned_protected_solvable_n": N_LINEAGES * 28,
        "power_ok": (N_LINEAGES * 28) >= req_fp,
        "pilot_arm_summary": {
            a: {
                "GRID_solve": round(res["part_a_arms"][a]["GRID"]["val_solve"], 4),
                "GRID_fp": res["part_a_arms"][a]["GRID"]["fp_total"],
                "INTV_solve": round(res["part_a_arms"][a]["INTERVAL"]["val_solve"], 4),
                "INTV_fp": res["part_a_arms"][a]["INTERVAL"]["fp_total"],
            }
            for a in (
                "GEN0_BASE", "FROZEN_G1_2ND", "HUMAN_STATIC", "NONREC_CM_5X",
                "FROZEN_META_GEN0", "FROZEN_META_CAL", "RANDOM_META_CM",
                "SHUFFLED_META_CTRL", "THIRD_ORDER_POLICY", "THIRD_ORDER_FULL",
            )
        },
        "pilot_part_b_hard": {
            a: {
                "GRID_hard": round(res["part_b_factorial"]["arms"][a]["GRID"]["hard_solve"], 4),
                "INTV_hard": round(res["part_b_factorial"]["arms"][a]["INTERVAL"]["hard_solve"], 4),
                "INTV_ops": round(res["part_b_factorial"]["arms"][a]["INTERVAL"]["mean_ops"], 1),
            }
            for a in ("NO_ABSTRACTION", "CONCRETE_ONLY", "LGG_LOCAL", "LGG_CROSS", "NONREC_5X_FACT")
        },
    }
    return summary


# ---------------------------------------------------------------------------
# Main Confirmatory Driver
# ---------------------------------------------------------------------------

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pilot-only", action="store_true")
    args = ap.parse_args()

    OUT.mkdir(parents=True, exist_ok=True)
    t0 = time.time()

    # Step 1: Pilot & design-validity preflight (disjoint seeds 9501..9511)
    pilot_path = OUT / "HOE1_PILOT.json"
    if pilot_path.exists():
        pilot = json.loads(pilot_path.read_text())
        print("Loaded existing pilot:", pilot["pilot_arm_summary"]["THIRD_ORDER_FULL"], flush=True)
    else:
        print("Running disjoint-seed pilot & preflight checks...", flush=True)
        pilot = run_pilot_preflight()
        pilot_path.write_text(json.dumps(pilot, indent=1) + "\n")
        print("Pilot PASS:", json.dumps(pilot["pilot_arm_summary"], indent=1), flush=True)
        print("Pilot Part B:", json.dumps(pilot["pilot_part_b_hard"], indent=1), flush=True)

    if args.pilot_only:
        print(f"Pilot-only completed in {time.time() - t0:.1f}s")
        return 0

    # Step 2: Fresh drand beacon + seed derivation (strictly disjoint from pilot)
    beacon_path = OUT / "HOE1_BEACON.json"
    pre_path = OUT / "HOE1_PREREGISTRATION.json"
    if beacon_path.exists():
        bdata = json.loads(beacon_path.read_text())
        beacon = bdata["beacon"]
        lineage_seeds = bdata["lineage_seeds"]
        shuf_seed = bdata["label_shuffle_seed"]
    else:
        beacon = get_drand_beacon()
        bh = beacon["randomness"]
        lineage_seeds = []
        for idx in range(N_LINEAGES):
            lineage_seeds.append(
                {
                    "seq_dev": derive_int_seed(bh, "seq_dev", idx),
                    "seq_cln": derive_int_seed(bh, "seq_cln", idx),
                    "gra_dev": derive_int_seed(bh, "gra_dev", idx),
                    "gra_cln": derive_int_seed(bh, "gra_cln", idx),
                    "grd_dev": derive_int_seed(bh, "grd_dev", idx),
                    "grd_hld": derive_int_seed(bh, "grd_hld", idx),
                    "int_dev": derive_int_seed(bh, "int_dev", idx),
                    "int_hld": derive_int_seed(bh, "int_hld", idx),
                    "cln_dev": derive_int_seed(bh, "cln_dev", idx),
                    "cln_hld": derive_int_seed(bh, "cln_hld", idx),
                    "meta_rng": derive_int_seed(bh, "meta_rng", idx),
                }
            )
        shuf_seed = derive_int_seed(bh, "label_shuffle", 0)
        beacon_path.write_text(
            json.dumps(
                {
                    "schema": "cain42.rsi_hoe1.beacon.v1",
                    "beacon": beacon,
                    "lineage_seeds": lineage_seeds,
                    "label_shuffle_seed": shuf_seed,
                },
                indent=1,
            )
            + "\n"
        )

    # Step 3: Freeze Preregistration (refuses overwrite!) + RFC-3161 TSA timestamp
    if not pre_path.exists():
        pre = {
            "schema": "cain42.rsi_hoe1.preregistration.v1",
            "study_id": STUDY_ID,
            "status_line": STATUS,
            "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "drand_round": beacon.get("round"),
            "drand_randomness": beacon.get("randomness"),
            "n_lineages": N_LINEAGES,
            "cap_main": CAP_MAIN,
            "cap_factorial": CAP_FACTORIAL,
            "counts_mixed": COUNTS_MIXED,
            "counts_clean": COUNTS_CLEAN,
            "protected_domains": ["GRID", "INTERVAL", "INTERVAL_CLEAN"],
            "training_domains": ["SEQ", "GRAPH"],
            "arms_part_a": [
                "GEN0_BASE", "FROZEN_G1_2ND", "HUMAN_STATIC", "NONREC_CM_5X",
                "FROZEN_META_GEN0", "FROZEN_META_CAL", "RANDOM_META_CM",
                "SHUFFLED_META_CTRL", "THIRD_ORDER_POLICY", "THIRD_ORDER_FULL",
            ],
            "arms_part_b_factorial": [
                "NO_ABSTRACTION", "CONCRETE_ONLY", "LGG_LOCAL", "LGG_CROSS", "NONREC_5X_FACT",
            ],
            "primary_hypotheses": {
                "H1": "THIRD_ORDER_FULL > FROZEN_META_GEN0 on protected GRID+INTERVAL solvable rate by >= +0.15, paired McNemar Holm p < 0.01",
                "H2": "THIRD_ORDER_FULL > FROZEN_META_CAL (same calibrated selector, frozen proposal) on GRID+INTERVAL by >= +0.08, Holm p < 0.01",
                "H3": "THIRD_ORDER_FULL > RANDOM_META_CM on GRID+INTERVAL by >= +0.08, Holm p < 0.01",
                "H4": "THIRD_ORDER_FULL > SHUFFLED_META_CTRL by >= +0.15 AND THIRD_ORDER_POLICY > SHUFFLED_META_CTRL by >= +0.10, both Holm p < 0.01",
                "H5": "THIRD_ORDER_FULL > HUMAN_STATIC and > FROZEN_G1_2ND by >= +0.10 (Holm p < 0.01), and lower FP rate + lower per-task ops than NONREC_CM_5X",
                "H6": "THIRD_ORDER_FULL global FP rate <= 0.02 (Clopper-Pearson 95% UB <= 0.03) across 256 protected GRID+INTERVAL tasks and 0/32 UNSOLVABLE accepts",
                "H7": "THIRD_ORDER_FULL pre-run predicted delta_utility on cold-start GRID+INTERVAL trials has Pearson r >= 0.30 (perm p < 0.01) and exceeds SHUFFLED_META_CTRL",
            },
            "secondary_endpoints": {
                "S1": "Cross-Type LGG Transfer Factorial (CAP=4200): LGG_CROSS vs NO_ABSTRACTION and CONCRETE_ONLY on hard DEEP+SHIFT tasks (n=96) and ops vs NONREC_5X_FACT",
                "S2": "Regime-Shift Clean Boundary (INTERVAL_CLEAN): THIRD_ORDER_FULL vs COPY_G2_SPEC solve rate and ops (reported honestly even if conditional dropping of oos_support fails)",
                "S3": "Falsification: label-shuffle yields 0 accepts and 0 solves; 100% CAIN governance receipt chain valid",
            },
            "lineage_seeds": lineage_seeds,
            "label_shuffle_seed": shuf_seed,
            "pilot_sha256": sha256_file(pilot_path),
            "code_hashes": {f: sha256_file(REPO / f) for f in CODE_FILES},
            "external_replications": 0,
            "status_claim": "No AGI/RSI/Level-E promotion is claimed by this study.",
        }
        pp = freeze(pre_path, pre)
        ts_ok, tsa = tsr_stamp(pp)
        pre_sha = sha256_file(pp)
        (OUT / "HOE1_PREREG_TS.json").write_text(
            json.dumps(
                {
                    "schema": "cain42.rsi_hoe1.prereg_ts.v1",
                    "rfc3161_verified": bool(ts_ok),
                    "tsa": tsa,
                    "prereg_sha256": pre_sha,
                },
                indent=1,
            )
            + "\n"
        )
        print(f"Preregistration FROZEN sha={pre_sha[:16]} rfc3161={ts_ok} tsa={tsa}", flush=True)
    else:
        pre_sha = sha256_file(pre_path)
        print(f"Using existing frozen preregistration sha={pre_sha[:16]}", flush=True)

    # Step 4: Execute all 8 independent lineages with per-lineage checkpointing (4-way parallel)
    ckpt_dir = OUT / "_checkpoints"
    ckpt_dir.mkdir(exist_ok=True)
    lineages_by_idx: dict[int, dict[str, Any]] = {}
    to_run: list[int] = []
    for idx in range(N_LINEAGES):
        cp = ckpt_dir / f"lineage_{idx}.json"
        if cp.exists():
            lineages_by_idx[idx] = json.loads(cp.read_text())
            print(f"Loaded checkpoint L{idx}", flush=True)
        else:
            to_run.append(idx)

    if to_run:
        with ProcessPoolExecutor(max_workers=min(4, len(to_run))) as ex:
            futs = {
                ex.submit(run_single_lineage, idx, lineage_seeds[idx], CAP_MAIN): (idx, time.time())
                for idx in to_run
            }
            for fut in as_completed(futs):
                idx, tl = futs[fut]
                ldata = fut.result()
                (ckpt_dir / f"lineage_{idx}.json").write_text(json.dumps(ldata, indent=1) + "\n")
                lineages_by_idx[idx] = ldata
                tf = ldata["part_a_arms"]["THIRD_ORDER_FULL"]
                fc = ldata["part_a_arms"]["FROZEN_META_CAL"]
                sh = ldata["part_a_arms"]["SHUFFLED_META_CTRL"]
                print(
                    f"Done L{idx} in {time.time()-tl:.1f}s | "
                    f"FULL G={tf['GRID']['val_solve']:.2f}/I={tf['INTERVAL']['val_solve']:.2f} "
                    f"(fp={tf['GRID']['fp_total']+tf['INTERVAL']['fp_total']}) | "
                    f"FCAL G={fc['GRID']['val_solve']:.2f}/I={fc['INTERVAL']['val_solve']:.2f} | "
                    f"SHUF G={sh['GRID']['val_solve']:.2f}/I={sh['INTERVAL']['val_solve']:.2f}",
                    flush=True,
                )
    lineages_data = [lineages_by_idx[i] for i in range(N_LINEAGES)]

    # Step 5: Adversarial label-shuffle falsification control
    label_shuf = run_label_shuffle_falsification(shuf_seed)

    # Step 6: Aggregate & Exact Paired Statistical Inference
    all_arms = [
        "GEN0_BASE", "FROZEN_G1_2ND", "HUMAN_STATIC", "NONREC_CM_5X",
        "FROZEN_META_GEN0", "FROZEN_META_CAL", "RANDOM_META_CM",
        "SHUFFLED_META_CTRL", "THIRD_ORDER_POLICY", "THIRD_ORDER_FULL",
    ]
    arm_solv_bools: dict[str, list[bool]] = {a: [] for a in all_arms}
    arm_summary: dict[str, Any] = {}
    total_charged_ops = 0

    for a in all_arms:
        solv_b: list[bool] = []
        grid_b: list[bool] = []
        intv_b: list[bool] = []
        cln_b: list[bool] = []
        fp_tot = 0
        unsolv_fp_tot = 0
        n_all = 0
        task_ops_list: list[float] = []
        meta_ops_list: list[float] = []
        full_ops_list: list[float] = []
        q_tot = 0
        lin_rates: list[float] = []

        for ld in lineages_data:
            ad = ld["part_a_arms"][a]
            if "train_meta_ops" in ad:
                total_charged_ops += ad["train_meta_ops"]
            l_solv = []
            for dkey, bucket in (("GRID", grid_b), ("INTERVAL", intv_b)):
                dd = ad[dkey]
                total_charged_ops += dd["full_ops_total"]
                task_ops_list.append(dd["mean_ops"])
                meta_ops_list.append(dd["meta_ops_total"])
                full_ops_list.append(dd["full_ops_total"])
                fp_tot += dd["fp_total"]
                unsolv_fp_tot += dd["unsolvable_fp"]
                q_tot += dd["queries_total"]
                n_all += len(dd["rows"])
                for r in dd["rows"]:
                    if r["is_solvable"]:
                        v = bool(r["hidden_correct"])
                        solv_b.append(v)
                        bucket.append(v)
                        l_solv.append(v)
            lin_rates.append(sum(l_solv) / max(1, len(l_solv)))
            for r in ad["INTERVAL_CLEAN"]["rows"]:
                if r["is_solvable"]:
                    cln_b.append(bool(r["hidden_correct"]))
            total_charged_ops += ad["INTERVAL_CLEAN"]["full_ops_total"]

        arm_solv_bools[a] = solv_b
        k_s = sum(solv_b)
        n_s = len(solv_b)
        arm_summary[a] = {
            "protected_solvable_k": k_s,
            "protected_solvable_n": n_s,
            "protected_solve_rate": round(k_s / max(1, n_s), 5),
            "wilson_95_ci": wilson_ci(k_s, n_s),
            "grid_solve_rate": round(sum(grid_b) / max(1, len(grid_b)), 5),
            "interval_solve_rate": round(sum(intv_b) / max(1, len(intv_b)), 5),
            "clean_solve_rate": round(sum(cln_b) / max(1, len(cln_b)), 5),
            "per_lineage_rates": [round(r, 4) for r in lin_rates],
            "fp_total": fp_tot,
            "fp_rate": round(fp_tot / max(1, n_all), 5),
            "fp_cp95_upper": round(cp_upper(fp_tot, n_all, 0.05), 5),
            "unsolvable_fp": unsolv_fp_tot,
            "mean_task_ops": round(st.mean(task_ops_list), 2),
            "mean_episode_meta_ops": round(st.mean(meta_ops_list), 1),
            "total_queries_protected": q_tot,
        }

    # Primary paired contrasts (McNemar exact + Holm-Bonferroni across all primary binary tests)
    contrasts = {
        "H1_full_vs_frozen_gen0": mcnemar_paired(arm_solv_bools["THIRD_ORDER_FULL"], arm_solv_bools["FROZEN_META_GEN0"]),
        "H2_full_vs_frozen_cal": mcnemar_paired(arm_solv_bools["THIRD_ORDER_FULL"], arm_solv_bools["FROZEN_META_CAL"]),
        "H3_full_vs_random_cm": mcnemar_paired(arm_solv_bools["THIRD_ORDER_FULL"], arm_solv_bools["RANDOM_META_CM"]),
        "H4a_full_vs_shuffled": mcnemar_paired(arm_solv_bools["THIRD_ORDER_FULL"], arm_solv_bools["SHUFFLED_META_CTRL"]),
        "H4b_policy_vs_shuffled": mcnemar_paired(arm_solv_bools["THIRD_ORDER_POLICY"], arm_solv_bools["SHUFFLED_META_CTRL"]),
        "H5a_full_vs_human": mcnemar_paired(arm_solv_bools["THIRD_ORDER_FULL"], arm_solv_bools["HUMAN_STATIC"]),
        "H5b_full_vs_frozen_2nd": mcnemar_paired(arm_solv_bools["THIRD_ORDER_FULL"], arm_solv_bools["FROZEN_G1_2ND"]),
        "H5c_full_vs_nonrec5x": mcnemar_paired(arm_solv_bools["THIRD_ORDER_FULL"], arm_solv_bools["NONREC_CM_5X"]),
    }
    p_holm = holm_adjust({k: v["p_exact"] for k, v in contrasts.items()})
    for k in contrasts:
        contrasts[k]["p_holm"] = p_holm[k]

    # Gate L: Pre-run prediction accuracy on cold-start GRID + INTERVAL trials
    pred_stats: dict[str, Any] = {}
    for a in ("THIRD_ORDER_FULL", "THIRD_ORDER_POLICY", "SHUFFLED_META_CTRL"):
        preds_x: list[float] = []
        actual_y: list[float] = []
        for ld in lineages_data:
            for dkey in ("GRID", "INTERVAL"):
                for p in ld["part_a_arms"][a][dkey]["predictions"]:
                    preds_x.append(float(p["predicted_delta"]))
                    actual_y.append(float(p["actual_delta_utility"]))
        pr = pearson_r(preds_x, actual_y)
        sr = spearman_r(preds_x, actual_y)
        pp_val = permutation_p_corr(preds_x, actual_y, n_perm=2000, seed=shuf_seed + len(a))
        pred_stats[a] = {
            "n_trials": len(preds_x),
            "pearson_r": round(pr, 5),
            "spearman_r": round(sr, 5),
            "perm_p_one_sided": round(pp_val, 6),
        }

    # Part B: Cross-Type LGG Combinator Transfer Factorial aggregation
    fact_arms = ["NO_ABSTRACTION", "CONCRETE_ONLY", "LGG_LOCAL", "LGG_CROSS", "NONREC_5X_FACT"]
    fact_hard_bools: dict[str, list[bool]] = {a: [] for a in fact_arms}
    fact_summary: dict[str, Any] = {}
    for a in fact_arms:
        hb: list[bool] = []
        ops_all: list[float] = []
        fp_f = 0
        for ld in lineages_data:
            for dkey in ("GRID", "INTERVAL"):
                fd = ld["part_b_factorial"]["arms"][a][dkey]
                ops_all.append(fd["mean_ops"])
                fp_f += fd["fp_total"]
                total_charged_ops += sum(r["ops"] for r in fd["rows"])
                for r in fd["rows"]:
                    if r["tier"] in ("DEEP", "SHIFT"):
                        hb.append(bool(r["hidden_correct"]))
        fact_hard_bools[a] = hb
        fact_summary[a] = {
            "hard_k": sum(hb),
            "hard_n": len(hb),
            "hard_solve_rate": round(sum(hb) / max(1, len(hb)), 5),
            "hard_wilson_95_ci": wilson_ci(sum(hb), len(hb)),
            "fp_total": fp_f,
            "mean_ops": round(st.mean(ops_all), 2),
        }
    fact_contrasts = {
        "S1a_lgg_cross_vs_no_abs": mcnemar_paired(fact_hard_bools["LGG_CROSS"], fact_hard_bools["NO_ABSTRACTION"]),
        "S1b_lgg_cross_vs_concrete": mcnemar_paired(fact_hard_bools["LGG_CROSS"], fact_hard_bools["CONCRETE_ONLY"]),
        "S1c_lgg_cross_vs_lgg_local": mcnemar_paired(fact_hard_bools["LGG_CROSS"], fact_hard_bools["LGG_LOCAL"]),
    }

    # Part S2: Clean-Regime Conditional Adaptation (THIRD_ORDER_FULL vs COPY_G2_SPEC)
    cln_full_ops, cln_copy_ops = [], []
    cln_full_b, cln_copy_b = [], []
    cln_full_oos_rate = 0
    cln_copy_oos_rate = 0
    for ld in lineages_data:
        cf = ld["part_a_arms"]["THIRD_ORDER_FULL"]["INTERVAL_CLEAN"]
        cc = ld["part_a_arms"]["COPY_G2_SPEC"]["INTERVAL_CLEAN"]
        cln_full_ops.append(cf["mean_ops"])
        cln_copy_ops.append(cc["mean_ops"])
        if cf["spec"]["falsify_mode"] == "oos_support":
            cln_full_oos_rate += 1
        if cc["spec"]["falsify_mode"] == "oos_support":
            cln_copy_oos_rate += 1
        for r in cf["rows"]:
            if r["is_solvable"]:
                cln_full_b.append(bool(r["hidden_correct"]))
        for r in cc["rows"]:
            if r["is_solvable"]:
                cln_copy_b.append(bool(r["hidden_correct"]))
    s2_summary = {
        "third_order_full_clean_solve": round(sum(cln_full_b) / max(1, len(cln_full_b)), 5),
        "copy_g2_clean_solve": round(sum(cln_copy_b) / max(1, len(cln_copy_b)), 5),
        "third_order_full_mean_ops": round(st.mean(cln_full_ops), 2),
        "copy_g2_mean_ops": round(st.mean(cln_copy_ops), 2),
        "ops_ratio_full_vs_copy": round(st.mean(cln_full_ops) / max(1.0, st.mean(cln_copy_ops)), 4),
        "third_order_oos_selected_lineages": f"{cln_full_oos_rate}/{N_LINEAGES}",
        "copy_g2_oos_selected_lineages": f"{cln_copy_oos_rate}/{N_LINEAGES}",
    }

    # Evaluate Preregistered Hypotheses H1..H7 strictly
    full_s = arm_summary["THIRD_ORDER_FULL"]
    nr_s = arm_summary["NONREC_CM_5X"]
    hyp_eval = {
        "H1": (contrasts["H1_full_vs_frozen_gen0"]["diff"] >= 0.15 and contrasts["H1_full_vs_frozen_gen0"]["p_holm"] < 0.01),
        "H2": (contrasts["H2_full_vs_frozen_cal"]["diff"] >= 0.08 and contrasts["H2_full_vs_frozen_cal"]["p_holm"] < 0.01),
        "H3": (contrasts["H3_full_vs_random_cm"]["diff"] >= 0.08 and contrasts["H3_full_vs_random_cm"]["p_holm"] < 0.01),
        "H4": (
            contrasts["H4a_full_vs_shuffled"]["diff"] >= 0.15
            and contrasts["H4a_full_vs_shuffled"]["p_holm"] < 0.01
            and contrasts["H4b_policy_vs_shuffled"]["diff"] >= 0.10
            and contrasts["H4b_policy_vs_shuffled"]["p_holm"] < 0.01
        ),
        "H5": (
            contrasts["H5a_full_vs_human"]["diff"] >= 0.10
            and contrasts["H5a_full_vs_human"]["p_holm"] < 0.01
            and contrasts["H5b_full_vs_frozen_2nd"]["diff"] >= 0.10
            and contrasts["H5b_full_vs_frozen_2nd"]["p_holm"] < 0.01
            and full_s["fp_rate"] < nr_s["fp_rate"]
            and full_s["mean_task_ops"] < nr_s["mean_task_ops"]
        ),
        "H6": (full_s["fp_rate"] <= 0.02 and full_s["fp_cp95_upper"] <= 0.03 and full_s["unsolvable_fp"] == 0),
        "H7": (
            pred_stats["THIRD_ORDER_FULL"]["pearson_r"] >= 0.30
            and pred_stats["THIRD_ORDER_FULL"]["perm_p_one_sided"] < 0.01
            and pred_stats["THIRD_ORDER_FULL"]["pearson_r"] > pred_stats["SHUFFLED_META_CTRL"]["pearson_r"]
        ),
    }
    all_gov_ok = all(
        ld["part_a_arms"][a]["governance_chain_valid"]
        for ld in lineages_data
        for a in ("FROZEN_META_GEN0", "FROZEN_META_CAL", "RANDOM_META_CM", "SHUFFLED_META_CTRL", "THIRD_ORDER_POLICY", "THIRD_ORDER_FULL")
    )

    n_pass = sum(int(v) for v in hyp_eval.values())
    if n_pass == 7 and label_shuf["pass"] and all_gov_ok:
        verdict = "CROSS_TYPE_THIRD_ORDER_EVOLUTION_SUPPORTED"
    elif n_pass >= 5:
        verdict = "CROSS_TYPE_THIRD_ORDER_EVOLUTION_PARTIAL"
    else:
        verdict = "CROSS_TYPE_THIRD_ORDER_EVOLUTION_NOT_SUPPORTED"

    # Export tasks separately (for zero-CAIN offline verifier replay!)
    tasks_payload = {
        "schema": "cain42.rsi_hoe1.tasks.v1",
        "study_id": STUDY_ID,
        "prereg_sha256": pre_sha,
        "lineages": {ld["lineage_id"]: ld["tasks_export"] for ld in lineages_data},
    }
    (OUT / "HOE1_TASKS.json").write_text(json.dumps(tasks_payload, separators=(",", ":")) + "\n")

    # Strip tasks_export from results payload to avoid duplication
    lineages_clean = [
        {k: v for k, v in ld.items() if k != "tasks_export"} for ld in lineages_data
    ]

    results_payload = {
        "schema": "cain42.rsi_hoe1.results.v1",
        "study_id": STUDY_ID,
        "status_line": STATUS,
        "prereg_sha256": pre_sha,
        "verdict": verdict,
        "hypotheses_passed": hyp_eval,
        "n_hypotheses_passed": f"{n_pass}/7",
        "arm_summary": arm_summary,
        "primary_contrasts": contrasts,
        "gate_l_prediction_stats": pred_stats,
        "part_b_factorial_summary": fact_summary,
        "part_b_factorial_contrasts": fact_contrasts,
        "part_s2_clean_regime_boundary": s2_summary,
        "part_s3_falsification": {
            "label_shuffle": label_shuf,
            "governance_chains_all_valid": all_gov_ok,
        },
        "total_charged_ops": total_charged_ops,
        "wall_seconds": round(time.time() - t0, 2),
        "model_calls": 0,
        "external_replications": 0,
        "lineages": lineages_clean,
    }
    (OUT / "HOE1_RESULTS.json").write_text(json.dumps(results_payload, indent=1) + "\n")

    print("\n================ RSI-HOE-1 CONFIRMATORY SUMMARY ================", flush=True)
    print(f"Verdict: {verdict} ({n_pass}/7 primary hypotheses)", flush=True)
    for k, v in hyp_eval.items():
        print(f"  {k}: {'PASS' if v else 'FAIL'}", flush=True)
    print("\nArm Summary (Protected GRID + INTERVAL, n=224 solvable + 32 unsolvable):", flush=True)
    for a in all_arms:
        s = arm_summary[a]
        print(
            f"  {a:20s} solve={s['protected_solve_rate']:.4f} ({s['protected_solvable_k']:3d}/{s['protected_solvable_n']}) "
            f"G={s['grid_solve_rate']:.3f} I={s['interval_solve_rate']:.3f} fp={s['fp_total']:3d} "
            f"ops={s['mean_task_ops']:7.1f} meta_ops={s['mean_episode_meta_ops']:8.0f}",
            flush=True,
        )
    print("\nPrimary Contrasts (Paired McNemar, Holm-adjusted):", flush=True)
    for k, c in contrasts.items():
        print(f"  {k:24s} diff={c['diff']:+.4f} W/L={c['wins']:3d}/{c['losses']:3d} p={c['p_exact']:.3e} p_holm={c['p_holm']:.3e}", flush=True)
    print("\nGate L Predictions:", json.dumps(pred_stats, indent=1), flush=True)
    print("Part B Factorial (Hard DEEP+SHIFT, n=96):", json.dumps(fact_summary, indent=1), flush=True)
    print("Part S2 Clean Boundary:", json.dumps(s2_summary, indent=1), flush=True)
    print("Part S3 Falsification:", json.dumps(results_payload["part_s3_falsification"]), flush=True)
    print(f"Total charged ops: {total_charged_ops:,} | Wall: {results_payload['wall_seconds']}s", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
