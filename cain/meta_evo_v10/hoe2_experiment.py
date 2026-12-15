#!/usr/bin/env python3
"""RSI-HOE-2 confirmatory experiment driver: Epistatic Dual-Kernel Third-Order Meta-Scientist
head-to-head against HOE-1 Additive Predecessor and rigorous controls.

Usage:
  python3 cain/meta_evo_v10/hoe2_experiment.py [--pilot-only]

Status: AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED
"""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import hashlib
import json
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
)
from cain.meta_evo_v10.hoe1_experiment import (  # noqa: E402
    COUNTS_CLEAN,
    COUNTS_MIXED,
    holm_adjust,
    mcnemar_paired,
    pearson_r,
    permutation_p_corr,
    run_label_shuffle_falsification,
    spearman_r,
    verify_receipt_chain,
    wilson_ci,
)
from cain.meta_evo_v10.hoe2_epistatic_scientist import (  # noqa: E402
    EpistaticMetaScientist,
    evolve_hoe1_on_v2,
    run_improver_v2,
)

STUDY_ID = "RSI-HOE-2-EPISTATIC-THIRD-ORDER-EVOLUTION"
OUT = REPO / "CAIN42_RSI_HOE2_EPISTATIC_THIRD_ORDER_2026-12-13"
CAP_MAIN = 4800
N_LINEAGES = 8

CODE_FILES = (
    "cain/meta_evo_v10/hoe1_typed_domains.py",
    "cain/meta_evo_v10/hoe1_meta_scientist.py",
    "cain/meta_evo_v10/hoe2_epistatic_scientist.py",
    "cain/meta_evo_v10/hoe2_experiment.py",
    "cain/meta_evo_v10/prereg_guard.py",
)

ALL_ARMS = [
    "FROZEN_G1_2ND",
    "HUMAN_STATIC",
    "NONREC_CM_5X",
    "FROZEN_META_CAL",
    "RANDOM_META_CM",
    "SHUFFLED_EPISTATIC_CTRL",
    "THIRD_ORDER_ADDITIVE_HOE1",
    "THIRD_ORDER_EPISTATIC_NOCROSS",
    "THIRD_ORDER_EPISTATIC_FULL",
]


def sha256_file(p: pathlib.Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def derive_int_seed(beacon_hex: str, label: str, idx: int) -> int:
    h = hashlib.sha256(f"RSI-HOE-2|{beacon_hex}|{label}|{idx}".encode()).digest()
    return int.from_bytes(h[:4], "big") % (2**31 - 1)


def run_single_lineage(lineage_idx: int, seeds: dict[str, int], cap_main: int = CAP_MAIN) -> dict[str, Any]:
    lid = f"L{lineage_idx}"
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

    # 1. Fixed / Non-Meta Baselines
    fixed_defs = {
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
                dd, lib = run_improver_v2(d_dev, sp, budget_cap=cap_use, allow_learning=True, rng_seed=base_rng + 11)
                meta_ops += dd.total_ops
            hd, _ = run_improver_v2(d_hld, sp, initial_lib=lib, budget_cap=cap_use, allow_learning=False, rng_seed=base_rng + 29)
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

    # 2. HOE-1 Gen-1 Meta Baselines (FROZEN_META_CAL, RANDOM_META_CM, THIRD_ORDER_ADDITIVE_HOE1)
    hoe1_defs = [
        ("FROZEN_META_CAL", "frozen_calibrated", False),
        ("RANDOM_META_CM", "random", False),
        ("THIRD_ORDER_ADDITIVE_HOE1", "adaptive", True),
    ]
    for aname, mode, allow_cross in hoe1_defs:
        ms = ThirdOrderMetaScientist(mode=mode, rng_seed=base_rng + 1009, allow_cross_combinators=allow_cross)
        train_ops = 0
        for dtasks, ngen, off, expb in (
            (seq_dev, 3, 100, 0.25),
            (seq_cln, 2, 150, 0.20),
            (gra_dev, 3, 200, 0.15),
            (gra_cln, 2, 250, 0.15),
        ):
            ep_t = evolve_hoe1_on_v2(
                ms, lid, dtasks, GEN0_WEAK_SPEC, budget_cap=cap_main,
                n_generations=ngen, candidates_per_gen=4, seed_offset=base_rng + off,
                explore_bonus=expb, online_update=True, shuffle_outcomes=False,
            )
            train_ops += ep_t["meta_ops"]

        dom_res = {
            "train_meta_ops": train_ops,
            "curated_cross_schemas": [ast_to_str(s) for s in ms.curated_cross_schemas],
            "selector_calibrated": ms.selector_calibrated,
        }
        for dkey, d_dev, d_hld, off in (
            ("GRID", grd_dev, grd_hld, 300),
            ("INTERVAL", int_dev, int_hld, 400),
            ("INTERVAL_CLEAN", cln_dev, cln_hld, 500),
        ):
            ep = evolve_hoe1_on_v2(
                ms, lid, d_dev, GEN0_WEAK_SPEC, budget_cap=cap_main,
                n_generations=2, candidates_per_gen=3, seed_offset=base_rng + off,
                explore_bonus=0.0, online_update=False, shuffle_outcomes=False,
            )
            hd, _ = run_improver_v2(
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
        dom_res["governance_receipts_count"] = len(ms.gate.receipts)
        dom_res["governance_chain_valid"] = verify_receipt_chain(ms.gate.receipts)
        arms_out[aname] = dom_res

    # 3. HOE-2 Gen-2 Epistatic Dual-Kernel Meta-Scientist Arms (IDENTICAL trial budget!)
    hoe2_defs = [
        ("SHUFFLED_EPISTATIC_CTRL", True, True),
        ("THIRD_ORDER_EPISTATIC_NOCROSS", False, False),
        ("THIRD_ORDER_EPISTATIC_FULL", True, False),
    ]
    g2_copy_spec: ImproverSpec | None = None
    g2_copy_schemas: list[tuple] = []

    for aname, allow_cross, shuf in hoe2_defs:
        ems = EpistaticMetaScientist(
            rng_seed=base_rng + 2027,
            allow_cross_combinators=allow_cross,
            shuffle_outcomes=shuf,
        )
        train_ops = 0
        # Exact same training episodes & trial counts as HOE-1 (3+2+3+2 = 10 gens x 4 = 40 trials)
        ep_last_mixed = None
        for dtasks, ngen, off in (
            (seq_dev, 3, 100),
            (seq_cln, 2, 150),
            (gra_dev, 3, 200),
            (gra_cln, 2, 250),
        ):
            ep_t = ems.evolve_on_domain(
                lid, dtasks, GEN0_WEAK_SPEC, budget_cap=cap_main,
                n_generations=ngen, candidates_per_gen=4, seed_offset=base_rng + off,
                is_training=True,
            )
            train_ops += ep_t["meta_ops"]
            if off == 200:
                ep_last_mixed = ep_t

        if aname == "THIRD_ORDER_EPISTATIC_FULL" and ep_last_mixed is not None:
            g2_copy_spec = ep_last_mixed["final_spec"]
            g2_copy_schemas = list(ems.curated_cross_schemas)

        dom_res = {
            "train_meta_ops": train_ops,
            "curated_cross_schemas": [ast_to_str(s) for s in ems.curated_cross_schemas],
            "selector_calibrated": ems.selector_calibrated,
        }
        for dkey, d_dev, d_hld, off in (
            ("GRID", grd_dev, grd_hld, 300),
            ("INTERVAL", int_dev, int_hld, 400),
            ("INTERVAL_CLEAN", cln_dev, cln_hld, 500),
        ):
            ep = ems.evolve_on_domain(
                lid, d_dev, GEN0_WEAK_SPEC, budget_cap=cap_main,
                n_generations=2, candidates_per_gen=3, seed_offset=base_rng + off,
                is_training=False,
            )
            hd, _ = run_improver_v2(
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
        dom_res["governance_receipts_count"] = len(ems.gate.receipts)
        dom_res["governance_chain_valid"] = verify_receipt_chain(ems.gate.receipts)
        arms_out[aname] = dom_res

    # 4. Blind Copy Baseline on INTERVAL_CLEAN
    assert g2_copy_spec is not None
    dd_c, lib_c = run_improver_v2(
        cln_dev, g2_copy_spec, initial_lib=DomainLibrary(cross_schemas=g2_copy_schemas),
        budget_cap=cap_main, allow_learning=True, rng_seed=base_rng + 600,
    )
    hd_c, _ = run_improver_v2(
        cln_hld, g2_copy_spec, initial_lib=lib_c,
        budget_cap=cap_main, allow_learning=False, rng_seed=base_rng + 650,
    )
    arms_out["COPY_G2_SPEC"] = {
        "INTERVAL_CLEAN": {
            "spec": g2_copy_spec.to_dict(),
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

    return {
        "lineage_id": lid,
        "seeds": seeds,
        "arms": arms_out,
        "tasks_export": {
            "GRID_held": [t.to_record() for t in grd_hld],
            "INTERVAL_held": [t.to_record() for t in int_hld],
            "INTERVAL_CLEAN_held": [t.to_record() for t in cln_hld],
        },
    }


def run_pilot() -> dict[str, Any]:
    p_seeds = {
        "seq_dev": 9701, "seq_cln": 9702, "gra_dev": 9703, "gra_cln": 9704,
        "grd_dev": 9705, "grd_hld": 9706, "int_dev": 9707, "int_hld": 9708,
        "cln_dev": 9709, "cln_hld": 9710, "meta_rng": 9711,
    }
    res = run_single_lineage(0, p_seeds, cap_main=CAP_MAIN)
    arms = res["arms"]
    sg = [arms[a]["GRID"]["val_solve"] for a in ("FROZEN_META_CAL", "SHUFFLED_EPISTATIC_CTRL", "THIRD_ORDER_ADDITIVE_HOE1", "THIRD_ORDER_EPISTATIC_FULL")]
    si = [arms[a]["INTERVAL"]["val_solve"] for a in ("FROZEN_META_CAL", "SHUFFLED_EPISTATIC_CTRL", "THIRD_ORDER_ADDITIVE_HOE1", "THIRD_ORDER_EPISTATIC_FULL")]
    rg = preflight_variance(sg, 0.05, "HOE2 GRID arms")
    ri = preflight_variance(si, 0.05, "HOE2 INTERVAL arms")
    return {
        "schema": "cain42.rsi_hoe2.pilot.v1",
        "status_line": STATUS,
        "pilot_seeds": p_seeds,
        "preflight_variance_grid": round(rg, 4),
        "preflight_variance_interval": round(ri, 4),
        "required_n_for_fp_002": required_n(0.02, 0.05),
        "pilot_summary": {
            a: {
                "GRID_solve": round(arms[a]["GRID"]["val_solve"], 4),
                "GRID_fp": arms[a]["GRID"]["fp_total"],
                "GRID_spec": "|".join(arms[a]["GRID"]["spec"].values()),
                "INTV_solve": round(arms[a]["INTERVAL"]["val_solve"], 4),
                "INTV_fp": arms[a]["INTERVAL"]["fp_total"],
                "INTV_spec": "|".join(arms[a]["INTERVAL"]["spec"].values()),
                "CLN_solve": round(arms[a]["INTERVAL_CLEAN"]["val_solve"], 4),
                "CLN_fals": arms[a]["INTERVAL_CLEAN"]["spec"]["falsify_mode"],
            }
            for a in ALL_ARMS
        },
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pilot-only", action="store_true")
    args = ap.parse_args()

    OUT.mkdir(parents=True, exist_ok=True)
    t0 = time.time()

    pilot_path = OUT / "HOE2_PILOT.json"
    if pilot_path.exists():
        pilot = json.loads(pilot_path.read_text())
        print("Loaded existing HOE-2 pilot.", flush=True)
    else:
        print("Running HOE-2 disjoint-seed pilot & preflight...", flush=True)
        pilot = run_pilot()
        pilot_path.write_text(json.dumps(pilot, indent=1) + "\n")
        for a, s in pilot["pilot_summary"].items():
            print(
                f"  {a:30s} G={s['GRID_solve']:.3f}(fp={s['GRID_fp']}) I={s['INTV_solve']:.3f}(fp={s['INTV_fp']}) "
                f"CLN={s['CLN_solve']:.3f}({s['CLN_fals']}) | I:[{s['INTV_spec']}]",
                flush=True,
            )

    if args.pilot_only:
        print(f"HOE-2 pilot completed in {time.time()-t0:.1f}s")
        return 0

    # Step 2: Fresh drand beacon
    beacon_path = OUT / "HOE2_BEACON.json"
    pre_path = OUT / "HOE2_PREREGISTRATION.json"
    if beacon_path.exists():
        bdata = json.loads(beacon_path.read_text())
        beacon = bdata["beacon"]
        lineage_seeds = bdata["lineage_seeds"]
        shuf_seed = bdata["label_shuffle_seed"]
    else:
        beacon = get_drand_beacon()
        bh = beacon["randomness"]
        lineage_seeds = [
            {
                lbl: derive_int_seed(bh, lbl, idx)
                for lbl in (
                    "seq_dev", "seq_cln", "gra_dev", "gra_cln",
                    "grd_dev", "grd_hld", "int_dev", "int_hld",
                    "cln_dev", "cln_hld", "meta_rng",
                )
            }
            for idx in range(N_LINEAGES)
        ]
        shuf_seed = derive_int_seed(bh, "label_shuffle", 0)
        beacon_path.write_text(
            json.dumps(
                {
                    "schema": "cain42.rsi_hoe2.beacon.v1",
                    "beacon": beacon,
                    "lineage_seeds": lineage_seeds,
                    "label_shuffle_seed": shuf_seed,
                },
                indent=1,
            )
            + "\n"
        )

    # Step 3: Freeze Preregistration + RFC-3161 TSA
    if not pre_path.exists():
        pre = {
            "schema": "cain42.rsi_hoe2.preregistration.v1",
            "study_id": STUDY_ID,
            "status_line": STATUS,
            "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "drand_round": beacon.get("round"),
            "drand_randomness": beacon.get("randomness"),
            "n_lineages": N_LINEAGES,
            "cap_main": CAP_MAIN,
            "counts_mixed": COUNTS_MIXED,
            "counts_clean": COUNTS_CLEAN,
            "arms": ALL_ARMS,
            "primary_hypotheses": {
                "H1": "Gen-2 THIRD_ORDER_EPISTATIC_FULL > Gen-1 THIRD_ORDER_ADDITIVE_HOE1 on protected GRID+INTERVAL by >= +0.08, paired McNemar Holm p < 0.01",
                "H2": "THIRD_ORDER_EPISTATIC_FULL > FROZEN_META_CAL (same calibrated selector, frozen proposal) by >= +0.12, Holm p < 0.01",
                "H3": "THIRD_ORDER_EPISTATIC_FULL > RANDOM_META_CM by >= +0.10, Holm p < 0.01",
                "H4": "Both THIRD_ORDER_EPISTATIC_FULL and THIRD_ORDER_EPISTATIC_NOCROSS > SHUFFLED_EPISTATIC_CTRL by >= +0.18, both Holm p < 0.01",
                "H5": "THIRD_ORDER_EPISTATIC_FULL > HUMAN_STATIC and > FROZEN_G1_2ND by >= +0.15 (Holm p < 0.01), AND lower FP rate + lower mean task ops than NONREC_CM_5X",
                "H6": "THIRD_ORDER_EPISTATIC_FULL global FP rate <= 0.02 (Clopper-Pearson 95% UB <= 0.03) across 256 protected GRID+INTERVAL tasks and 0/32 UNSOLVABLE accepts",
                "H7": "Gate L: THIRD_ORDER_EPISTATIC_FULL pre-run predicted absolute utility on 96 cold-start GRID+INTERVAL trials has Pearson r >= 0.40 (perm p < 0.01) exceeding SHUFFLED_EPISTATIC_CTRL, AND promotes lgg_cross more often than THIRD_ORDER_ADDITIVE_HOE1",
            },
            "secondary_endpoints": {
                "S1": "Ablation: THIRD_ORDER_EPISTATIC_FULL vs THIRD_ORDER_EPISTATIC_NOCROSS (cross-type combinator lift inside full evolutionary loop)",
                "S2": "Regime-Shift Clean Boundary (INTERVAL_CLEAN): THIRD_ORDER_EPISTATIC_FULL vs COPY_G2_SPEC solve rate, ops, and oos_support drop rate",
                "S3": "Falsification: label-shuffle 0 accepts/0 solves; 100% CAIN governance receipt chain valid",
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
        (OUT / "HOE2_PREREG_TS.json").write_text(
            json.dumps(
                {
                    "schema": "cain42.rsi_hoe2.prereg_ts.v1",
                    "rfc3161_verified": bool(ts_ok),
                    "tsa": tsa,
                    "prereg_sha256": pre_sha,
                },
                indent=1,
            )
            + "\n"
        )
        print(f"HOE-2 Prereg FROZEN sha={pre_sha[:16]} rfc3161={ts_ok} tsa={tsa}", flush=True)
    else:
        pre_sha = sha256_file(pre_path)

    # Step 4: Execute all 8 independent lineages (4-way parallel, checkpointed)
    ckpt_dir = OUT / "_checkpoints"
    ckpt_dir.mkdir(exist_ok=True)
    lineages_by_idx: dict[int, dict[str, Any]] = {}
    to_run: list[int] = []
    for idx in range(N_LINEAGES):
        cp = ckpt_dir / f"lineage_{idx}.json"
        if cp.exists():
            lineages_by_idx[idx] = json.loads(cp.read_text())
        else:
            to_run.append(idx)

    if to_run:
        with ProcessPoolExecutor(max_workers=min(4, len(to_run))) as ex:
            futs = {ex.submit(run_single_lineage, idx, lineage_seeds[idx], CAP_MAIN): (idx, time.time()) for idx in to_run}
            for fut in as_completed(futs):
                idx, tl = futs[fut]
                ldata = fut.result()
                (ckpt_dir / f"lineage_{idx}.json").write_text(json.dumps(ldata, indent=1) + "\n")
                lineages_by_idx[idx] = ldata
                ef = ldata["arms"]["THIRD_ORDER_EPISTATIC_FULL"]
                ad = ldata["arms"]["THIRD_ORDER_ADDITIVE_HOE1"]
                fc = ldata["arms"]["FROZEN_META_CAL"]
                print(
                    f"Done L{idx} in {time.time()-tl:.1f}s | "
                    f"EPIST G={ef['GRID']['val_solve']:.2f}/I={ef['INTERVAL']['val_solve']:.2f}(fp={ef['GRID']['fp_total']+ef['INTERVAL']['fp_total']}) | "
                    f"ADD_HOE1 G={ad['GRID']['val_solve']:.2f}/I={ad['INTERVAL']['val_solve']:.2f} | "
                    f"FCAL G={fc['GRID']['val_solve']:.2f}/I={fc['INTERVAL']['val_solve']:.2f}",
                    flush=True,
                )
    lineages_data = [lineages_by_idx[i] for i in range(N_LINEAGES)]

    # Step 5: Falsification label-shuffle
    label_shuf = run_label_shuffle_falsification(shuf_seed)

    # Step 6: Aggregate & Exact Paired Statistics
    arm_solv_bools: dict[str, list[bool]] = {a: [] for a in ALL_ARMS}
    arm_summary: dict[str, Any] = {}
    total_charged_ops = 0

    for a in ALL_ARMS:
        solv_b, grid_b, intv_b, cln_b = [], [], [], []
        fp_tot, unsolv_fp_tot, n_all, q_tot = 0, 0, 0, 0
        task_ops_list, meta_ops_list, lin_rates = [], [], []
        lgg_cross_promoted = 0

        for ld in lineages_data:
            ad = ld["arms"][a]
            if "train_meta_ops" in ad:
                total_charged_ops += ad["train_meta_ops"]
            l_solv = []
            for dkey, bucket in (("GRID", grid_b), ("INTERVAL", intv_b)):
                dd = ad[dkey]
                total_charged_ops += dd["full_ops_total"]
                task_ops_list.append(dd["mean_ops"])
                meta_ops_list.append(dd["meta_ops_total"])
                fp_tot += dd["fp_total"]
                unsolv_fp_tot += dd["unsolvable_fp"]
                q_tot += dd["queries_total"]
                n_all += len(dd["rows"])
                if dd["spec"].get("abstraction_mode") == "lgg_cross":
                    lgg_cross_promoted += 1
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
        k_s, n_s = sum(solv_b), len(solv_b)
        arm_summary[a] = {
            "protected_solvable_k": k_s,
            "protected_solvable_n": n_s,
            "protected_solve_rate": round(k_s / max(1, n_s), 5),
            "wilson_95_ci": wilson_ci(k_s, n_s),
            "grid_solve_rate": round(sum(grid_b) / max(1, len(grid_b)), 5),
            "interval_solve_rate": round(sum(intv_b) / max(1, len(intv_b)), 5),
            "clean_solve_rate": round(sum(cln_b) / max(1, len(cln_b)), 5),
            "per_lineage_rates": [round(r, 4) for r in lin_rates],
            "lgg_cross_promoted_episodes": lgg_cross_promoted,
            "fp_total": fp_tot,
            "fp_rate": round(fp_tot / max(1, n_all), 5),
            "fp_cp95_upper": round(cp_upper(fp_tot, n_all, 0.05), 5),
            "unsolvable_fp": unsolv_fp_tot,
            "mean_task_ops": round(st.mean(task_ops_list), 2),
            "mean_episode_meta_ops": round(st.mean(meta_ops_list), 1),
            "total_queries_protected": q_tot,
        }

    contrasts = {
        "H1_epistatic_vs_additive_hoe1": mcnemar_paired(arm_solv_bools["THIRD_ORDER_EPISTATIC_FULL"], arm_solv_bools["THIRD_ORDER_ADDITIVE_HOE1"]),
        "H2_epistatic_vs_frozen_cal": mcnemar_paired(arm_solv_bools["THIRD_ORDER_EPISTATIC_FULL"], arm_solv_bools["FROZEN_META_CAL"]),
        "H3_epistatic_vs_random_cm": mcnemar_paired(arm_solv_bools["THIRD_ORDER_EPISTATIC_FULL"], arm_solv_bools["RANDOM_META_CM"]),
        "H4a_epistatic_vs_shuffled": mcnemar_paired(arm_solv_bools["THIRD_ORDER_EPISTATIC_FULL"], arm_solv_bools["SHUFFLED_EPISTATIC_CTRL"]),
        "H4b_nocross_vs_shuffled": mcnemar_paired(arm_solv_bools["THIRD_ORDER_EPISTATIC_NOCROSS"], arm_solv_bools["SHUFFLED_EPISTATIC_CTRL"]),
        "H5a_epistatic_vs_human": mcnemar_paired(arm_solv_bools["THIRD_ORDER_EPISTATIC_FULL"], arm_solv_bools["HUMAN_STATIC"]),
        "H5b_epistatic_vs_frozen_2nd": mcnemar_paired(arm_solv_bools["THIRD_ORDER_EPISTATIC_FULL"], arm_solv_bools["FROZEN_G1_2ND"]),
        "S1_epistatic_full_vs_nocross": mcnemar_paired(arm_solv_bools["THIRD_ORDER_EPISTATIC_FULL"], arm_solv_bools["THIRD_ORDER_EPISTATIC_NOCROSS"]),
    }
    prim_keys = [k for k in contrasts if not k.startswith("S1_")]
    p_holm = holm_adjust({k: contrasts[k]["p_exact"] for k in prim_keys})
    for k in prim_keys:
        contrasts[k]["p_holm"] = p_holm[k]

    # Gate L Prediction Accuracy (absolute utility prediction on cold-start trials)
    pred_stats: dict[str, Any] = {}
    for a in ("THIRD_ORDER_EPISTATIC_FULL", "THIRD_ORDER_EPISTATIC_NOCROSS", "SHUFFLED_EPISTATIC_CTRL"):
        xs, ys = [], []
        for ld in lineages_data:
            for dkey in ("GRID", "INTERVAL"):
                for p in ld["arms"][a][dkey]["predictions"]:
                    xs.append(float(p["predicted_abs_utility"]))
                    ys.append(float(p["actual_abs_utility"]))
        pr = pearson_r(xs, ys)
        sr = spearman_r(xs, ys)
        pp_v = permutation_p_corr(xs, ys, n_perm=2000, seed=shuf_seed + len(a))
        pred_stats[a] = {"n_trials": len(xs), "pearson_r": round(pr, 5), "spearman_r": round(sr, 5), "perm_p_one_sided": round(pp_v, 6)}

    # S2 Clean Regime Boundary
    cln_ef_ops, cln_cp_ops, cln_ef_b, cln_cp_b = [], [], [], []
    ef_oos_n, cp_oos_n = 0, 0
    for ld in lineages_data:
        cf = ld["arms"]["THIRD_ORDER_EPISTATIC_FULL"]["INTERVAL_CLEAN"]
        cc = ld["arms"]["COPY_G2_SPEC"]["INTERVAL_CLEAN"]
        cln_ef_ops.append(cf["mean_ops"])
        cln_cp_ops.append(cc["mean_ops"])
        if cf["spec"]["falsify_mode"] == "oos_support":
            ef_oos_n += 1
        if cc["spec"]["falsify_mode"] == "oos_support":
            cp_oos_n += 1
        cln_ef_b.extend(bool(r["hidden_correct"]) for r in cf["rows"] if r["is_solvable"])
        cln_cp_b.extend(bool(r["hidden_correct"]) for r in cc["rows"] if r["is_solvable"])
    s2_summary = {
        "epistatic_clean_solve": round(sum(cln_ef_b) / max(1, len(cln_ef_b)), 5),
        "copy_g2_clean_solve": round(sum(cln_cp_b) / max(1, len(cln_cp_b)), 5),
        "epistatic_clean_mean_ops": round(st.mean(cln_ef_ops), 2),
        "copy_g2_clean_mean_ops": round(st.mean(cln_cp_ops), 2),
        "ops_ratio_epistatic_vs_copy": round(st.mean(cln_ef_ops) / max(1.0, st.mean(cln_cp_ops)), 4),
        "epistatic_oos_selected_lineages": f"{ef_oos_n}/{N_LINEAGES}",
        "copy_g2_oos_selected_lineages": f"{cp_oos_n}/{N_LINEAGES}",
    }

    ef_s = arm_summary["THIRD_ORDER_EPISTATIC_FULL"]
    ad_s = arm_summary["THIRD_ORDER_ADDITIVE_HOE1"]
    nr_s = arm_summary["NONREC_CM_5X"]

    hyp_eval = {
        "H1": (contrasts["H1_epistatic_vs_additive_hoe1"]["diff"] >= 0.08 and contrasts["H1_epistatic_vs_additive_hoe1"]["p_holm"] < 0.01),
        "H2": (contrasts["H2_epistatic_vs_frozen_cal"]["diff"] >= 0.12 and contrasts["H2_epistatic_vs_frozen_cal"]["p_holm"] < 0.01),
        "H3": (contrasts["H3_epistatic_vs_random_cm"]["diff"] >= 0.10 and contrasts["H3_epistatic_vs_random_cm"]["p_holm"] < 0.01),
        "H4": (
            contrasts["H4a_epistatic_vs_shuffled"]["diff"] >= 0.18
            and contrasts["H4a_epistatic_vs_shuffled"]["p_holm"] < 0.01
            and contrasts["H4b_nocross_vs_shuffled"]["diff"] >= 0.18
            and contrasts["H4b_nocross_vs_shuffled"]["p_holm"] < 0.01
        ),
        "H5": (
            contrasts["H5a_epistatic_vs_human"]["diff"] >= 0.15
            and contrasts["H5a_epistatic_vs_human"]["p_holm"] < 0.01
            and contrasts["H5b_epistatic_vs_frozen_2nd"]["diff"] >= 0.15
            and contrasts["H5b_epistatic_vs_frozen_2nd"]["p_holm"] < 0.01
            and ef_s["fp_rate"] < nr_s["fp_rate"]
            and ef_s["mean_task_ops"] < nr_s["mean_task_ops"]
        ),
        "H6": (ef_s["fp_rate"] <= 0.02 and ef_s["fp_cp95_upper"] <= 0.03 and ef_s["unsolvable_fp"] == 0),
        "H7": (
            pred_stats["THIRD_ORDER_EPISTATIC_FULL"]["pearson_r"] >= 0.40
            and pred_stats["THIRD_ORDER_EPISTATIC_FULL"]["perm_p_one_sided"] < 0.01
            and pred_stats["THIRD_ORDER_EPISTATIC_FULL"]["pearson_r"] > pred_stats["SHUFFLED_EPISTATIC_CTRL"]["pearson_r"]
            and ef_s["lgg_cross_promoted_episodes"] > ad_s["lgg_cross_promoted_episodes"]
        ),
    }

    gov_arms = ("FROZEN_META_CAL", "RANDOM_META_CM", "THIRD_ORDER_ADDITIVE_HOE1", "SHUFFLED_EPISTATIC_CTRL", "THIRD_ORDER_EPISTATIC_NOCROSS", "THIRD_ORDER_EPISTATIC_FULL")
    all_gov_ok = all(ld["arms"][a]["governance_chain_valid"] for ld in lineages_data for a in gov_arms)

    n_pass = sum(int(v) for v in hyp_eval.values())
    if n_pass == 7 and label_shuf["pass"] and all_gov_ok:
        verdict = "EPISTATIC_THIRD_ORDER_EVOLUTION_SUPPORTED"
    elif n_pass >= 5:
        verdict = "EPISTATIC_THIRD_ORDER_EVOLUTION_PARTIAL"
    else:
        verdict = "EPISTATIC_THIRD_ORDER_EVOLUTION_NOT_SUPPORTED"

    tasks_payload = {
        "schema": "cain42.rsi_hoe2.tasks.v1",
        "study_id": STUDY_ID,
        "prereg_sha256": pre_sha,
        "lineages": {ld["lineage_id"]: ld["tasks_export"] for ld in lineages_data},
    }
    (OUT / "HOE2_TASKS.json").write_text(json.dumps(tasks_payload, separators=(",", ":")) + "\n")

    lineages_clean = [{k: v for k, v in ld.items() if k != "tasks_export"} for ld in lineages_data]
    results_payload = {
        "schema": "cain42.rsi_hoe2.results.v1",
        "study_id": STUDY_ID,
        "status_line": STATUS,
        "prereg_sha256": pre_sha,
        "verdict": verdict,
        "hypotheses_passed": hyp_eval,
        "n_hypotheses_passed": f"{n_pass}/7",
        "arm_summary": arm_summary,
        "contrasts": contrasts,
        "gate_l_prediction_stats": pred_stats,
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
    (OUT / "HOE2_RESULTS.json").write_text(json.dumps(results_payload, indent=1) + "\n")

    print("\n================ RSI-HOE-2 CONFIRMATORY SUMMARY ================", flush=True)
    print(f"Verdict: {verdict} ({n_pass}/7 primary hypotheses)", flush=True)
    for k, v in hyp_eval.items():
        print(f"  {k}: {'PASS' if v else 'FAIL'}", flush=True)
    for a in ALL_ARMS:
        s = arm_summary[a]
        print(
            f"  {a:30s} solve={s['protected_solve_rate']:.4f} ({s['protected_solvable_k']:3d}/{s['protected_solvable_n']}) "
            f"G={s['grid_solve_rate']:.3f} I={s['interval_solve_rate']:.3f} lggX={s['lgg_cross_promoted_episodes']:2d}/16 "
            f"fp={s['fp_total']:2d} ops={s['mean_task_ops']:6.1f}",
            flush=True,
        )
    print("\nPaired McNemar Contrasts:", flush=True)
    for k, c in contrasts.items():
        ph = f" p_holm={c['p_holm']:.3e}" if "p_holm" in c else ""
        print(f"  {k:32s} diff={c['diff']:+.4f} W/L={c['wins']:3d}/{c['losses']:3d} p={c['p_exact']:.3e}{ph}", flush=True)
    print("\nGate L Predictions:", json.dumps(pred_stats, indent=1), flush=True)
    print("S2 Clean Boundary:", json.dumps(s2_summary, indent=1), flush=True)
    print(f"Total charged ops: {total_charged_ops:,} | Wall: {results_payload['wall_seconds']}s", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
