"""HO-16: reusable sub-program abstraction.

Stage 1 (mine): run the depth-4 search on development tasks and record every
composition that solves a task; count recurring (atom2, atom1, reducer) triples.
Keep the top-K as a *learned library*.

Stage 2 (confirm): on fresh seeds, at equal budget,
    A = frozen engine, budget 1000
    B = frozen engine, budget 600, then only the K learned compositions (11
        reducers each) with 400 ops.
Because the library is targeted (mined), B should have a far higher hit rate
than the generic depth-4 enumeration tested in HO-15.
"""
from __future__ import annotations

import collections
import hashlib
import json
import math
import multiprocessing as mp
import pathlib
import random
import statistics as st
import sys
import time

from cain.meta_evo_v3.phase4_rsi_so2 import get_drand_beacon, tsr_stamp
from cain.meta_evo_v4.blinded_evaluator_v4 import IndependentBlindedEvaluatorV4
from cain.meta_evo_v4.domains_8_v4 import (
    UNSEEN_5_DOMAINS,
    build_task_with_hidden_split,
    list_domain_specs,
)
from cain.meta_evo_v4.empty_lib_engine_v4 import (
    M0_EL_WEAK,
    STAGE2_REDUCERS,
    attempt_empty_library_discovery_v4,
)
from cain.meta_evo_v10.depth4_wrapper import ATOMS, attempt_with_depth4
from cain.meta_evo_v5.lodo_meta_evolver_v5 import EL_LEVER_CATALOG

REPO = pathlib.Path("/root/cain-studio-platform")
OUT = REPO / "CAIN42_RSI_HO7_2026-12-12"
STATUS = "AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"
ATOM_BY_NAME = dict(ATOMS)
RED_BY_NAME = {n: f for n, f, _ in STAGE2_REDUCERS}
N_CONFIRM = 24
TOPK = 8


def modal_map():
    dev = json.loads((OUT / "RSI_HO7_LEVER_PRIOR_DEV.json").read_text())
    keys = list(EL_LEVER_CATALOG)
    counts = {k: 0 for k in keys}
    for rec in dev["per_seed"]:
        for lv in set(rec.get("levers", [])):
            if lv in counts:
                counts[lv] += 1
    return {k: counts[k] > len(dev["per_seed"]) / 2 for k in keys}


def mine_job(arg):
    seed, mech = arg
    ev = IndependentBlindedEvaluatorV4()
    bid = ev.blind_arm_id("mine")
    found = []
    for dom in UNSEEN_5_DOMAINS:
        for sp in list_domain_specs(dom):
            inst = build_task_with_hidden_split(dom, sp, seed + 991000, "ho7_final_5unseen")
            r = attempt_with_depth4(
                inst, mech, 600, 400,
                random.Random(f"ho16m|{seed}|{dom}|{sp['id']}"),
                evaluator=ev, blind_id=bid)
            name = str(r.get("program_name") or "")
            if name.startswith("d4:"):
                # d4:<reducer>(<atom2>(<atom1>))
                try:
                    body = name[3:]
                    red = body.split("(", 1)[0]
                    inner = body[len(red) + 1:-1]
                    a2 = inner.split("(", 1)[0]
                    a1 = inner.split("(", 1)[1][:-1]
                    found.append([a1, a2, red])
                except Exception:
                    pass
    return found


def mine():
    mech = modal_map()
    seeds = [8201, 8202, 8203, 8204]
    with mp.get_context("fork").Pool(4, maxtasksperchild=10) as pool:
        chunks = pool.map(mine_job, [(s, mech) for s in seeds], chunksize=1)
    counter = collections.Counter()
    for ch in chunks:
        for triple in ch:
            counter[tuple(triple)] += 1
    library = [list(t) for t, _ in counter.most_common(TOPK)]
    out = {"dev_seeds": seeds, "counts": {"|".join(k): v for k, v in counter.most_common()},
           "library": library}
    (OUT / "RSI_HO16_LIBRARY.json").write_text(json.dumps(out, indent=2) + "\n")
    print(json.dumps(out, indent=1))


def lib_candidates(library):
    return [(a1, a2, r) for a1, a2, r in library]


def run_arm(arg):
    label, seed, mech, library = arg
    ev = IndependentBlindedEvaluatorV4()
    bid = ev.blind_arm_id(label)
    ops = solved = total = fps = lib_solves = 0
    cands = lib_candidates(library) if label == "B_ENGINE600_LIB" else []
    for dom in UNSEEN_5_DOMAINS:
        for sp in list_domain_specs(dom):
            inst = build_task_with_hidden_split(dom, sp, seed + 991000, "ho7_final_5unseen")
            if label == "A_ENGINE1000":
                r = attempt_empty_library_discovery_v4(
                    inst, mech, 1000,
                    random.Random(f"ho16|a|{seed}|{dom}|{sp['id']}"),
                    evaluator=ev, blind_id=bid)
            else:
                r = attempt_empty_library_discovery_v4(
                    inst, mech, 600,
                    random.Random(f"ho16|b|{seed}|{dom}|{sp['id']}"),
                    evaluator=ev, blind_id=bid)
                if not r["solved"]:
                    r = try_library(inst, r, cands, ev, bid, seed, dom, sp)
            ops += r["total_ops"]
            fps += r["false_positives"]
            if r["solved"]:
                solved += 1
                if str(r.get("program_name", "")).startswith("lib:"):
                    lib_solves += 1
            total += 1
    return {"arm": label, "seed": seed, "solve": round(solved / max(1, total), 6),
            "ops": ops, "fp": fps, "lib_solves": lib_solves}


def try_library(inst, base, cands, ev, bid, seed, dom, sp, limit=1000):
    from cain.meta_evo_v4.empty_lib_engine_v4 import strip_hidden_for_candidate
    task = strip_hidden_for_candidate(inst)
    x0, y0 = task["train"][0]
    if not isinstance(x0, (list, tuple)) or not isinstance(y0, int):
        return base
    ops = int(base.get("total_ops", 0))
    fps = int(base.get("false_positives", 0))
    for a1, a2, rn in cands:
        if ops >= limit:
            break
        f1, f2, rf = ATOM_BY_NAME.get(a1), ATOM_BY_NAME.get(a2), RED_BY_NAME.get(rn)
        if not (f1 and f2 and rf):
            continue

        def fn(x, _1=f1, _2=f2, _r=rf):
            return _r(_2(_1(x)))

        ok = True
        for x, y in task["train"]:
            ops += 1
            try:
                if fn(x) != y:
                    ok = False
                    break
            except Exception:
                ok = False
                break
        if not ok:
            continue
        for split in (task.get("val", []), task.get("adv", []), task.get("test", [])):
            for x, y in split:
                ops += 1
                try:
                    if fn(x) != y:
                        ok = False
                        break
                except Exception:
                    ok = False
                    break
            if not ok:
                break
        if not ok:
            continue
        evr = ev.score_candidate(bid, fn, inst, reported_ops=ops, observed_ops=ops)
        if evr["false_positive"]:
            fps += 1
        if not evr["accepted"]:
            continue
        return {"solved": True, "program_name": f"lib:{rn}({a2}({a1}))", "fn": fn,
                "total_ops": ops, "false_positives": fps}
    return {"solved": False, "program_name": None, "fn": None,
            "total_ops": ops, "false_positives": fps}


def confirm():
    lib = json.loads((OUT / "RSI_HO16_LIBRARY.json").read_text())["library"]
    mech = modal_map()
    dr = get_drand_beacon()
    b = bytes.fromhex(dr["randomness"])
    seeds, i = [], 0
    while len(seeds) < N_CONFIRM:
        s = int.from_bytes(hashlib.sha256(b + b"ho16" + i.to_bytes(4, "big")).digest()[:4], "big") % 90000 + 4600000
        if s not in seeds:
            seeds.append(s)
        i += 1
    pre = {"schema": "cain42.rsi_ho16.library.v1", "status_line": STATUS,
           "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "hypothesis": "Mined reusable compositions beat 400 more ops of engine search at equal budget.",
           "library": lib, "arms": {"A_ENGINE1000": 1000, "B_ENGINE600_LIB": 1000},
           "n_seeds": N_CONFIRM, "randomness_beacon": dr, "seeds": seeds,
           "primary": {"contrast": "B - A", "sesoi": 0.02, "max_ops_ratio": 1.05,
                       "require_zero_fp": True}}
    pp = OUT / "RSI_HO16_LIBRARY_PREREGISTRATION.json"
    pp.write_text(json.dumps(pre, indent=2) + "\n")
    ts_ok, tsa = tsr_stamp(pp)
    jobs = [(l, s, mech, lib) for l in ("A_ENGINE1000", "B_ENGINE600_LIB") for s in seeds]
    with mp.get_context("fork").Pool(8, maxtasksperchild=20) as pool:
        rows = pool.map(run_arm, jobs, chunksize=1)
    by = {}
    for r in rows:
        by.setdefault(r["arm"], {})[r["seed"]] = r
    v = lambda a, k: [by[a][s][k] for s in seeds]
    d = [x - y for x, y in zip(v("B_ENGINE600_LIB", "solve"), v("A_ENGINE1000", "solve"))]
    m, sd = st.fmean(d), st.stdev(d)
    se = sd / math.sqrt(len(d))
    ops_ratio = st.fmean(v("B_ENGINE600_LIB", "ops")) / st.fmean(v("A_ENGINE1000", "ops"))
    fp = sum(v("B_ENGINE600_LIB", "fp")) + sum(v("A_ENGINE1000", "fp"))
    passed = bool(m >= 0.02 and m - 2.069 * se > 0 and ops_ratio <= 1.05 and fp == 0)
    res = {"schema": "cain42.rsi_ho16.library.results.v1", "status_line": STATUS,
           "prereg_sha256": hashlib.sha256(pp.read_bytes()).hexdigest(),
           "rfc3161_verified": ts_ok, "tsa": tsa, "n_seeds": N_CONFIRM,
           "library": lib,
           "arms": {a: {"solve": round(st.fmean(v(a, "solve")), 6),
                        "ops": round(st.fmean(v(a, "ops")), 1),
                        "fp": sum(v(a, "fp")),
                        "lib_solves": sum(v(a, "lib_solves"))}
                    for a in ("A_ENGINE1000", "B_ENGINE600_LIB")},
           "mean_diff": round(m, 6),
           "ci95": [round(m - 2.069 * se, 6), round(m + 2.069 * se, 6)],
           "wins": sum(1 for x in d if x > 0), "losses": sum(1 for x in d if x < 0),
           "ops_ratio": round(ops_ratio, 4), "fp": fp,
           "verdict": "LEARNED_LIBRARY_SUPPORTED" if passed else "LEARNED_LIBRARY_NOT_SUPPORTED",
           "raw_rows": rows}
    (OUT / "RSI_HO16_LIBRARY_RESULTS.json").write_text(json.dumps(res, indent=2) + "\n")
    print(json.dumps({k: res[k] for k in ("arms", "mean_diff", "ci95", "wins",
                                          "losses", "ops_ratio", "fp", "verdict")}, indent=1))


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "confirm":
        confirm()
    else:
        mine()
