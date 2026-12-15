"""RSI-INH-2 — can the selector inherit the invented primitive?

INV-1/2/3 established a length-gated scaling primitive (LEN_SCALE) that solves tasks the
engine cannot represent; INV-2-TEMPLATE showed the family can be induced; INV-3 showed a
few active queries identify its parameters. COMP-3-cost showed cost-aware backward
selection prunes pure-overhead levers on homogeneous families and declines when pruning is
harmful.

INH-2 composes these discoveries. The candidate catalog is the 10 levers **plus** the
invented primitive (11 options). The family is mixed:

  L  : length-gated scaling tasks (need LEN_SCALE; the engine fails)
  D3 : depth-3 tasks (need three_stage; COMP-2R)
  D2 : depth-2 tasks (need stage1_beam + two_stage; COMP-2R)

The selector is cost-aware backward elimination on a selection/validation dev split. It is
not told which task type needs which mechanism. Held-out: fresh seeds.

Arms: ALL11 (10 levers + primitive), SELECTED, ALL10 (no primitive), SELECTED_NO_PRIM,
ONLY_PRIM (primitive alone), and per-type breakdowns.

Preregistered:
  H1 SELECTED solves L, D3 and D2 each >= 0.95
  H2 SELECTED includes the primitive
  H3 SELECTED mean ops < ALL11 mean ops (>= 5% lower)
  H4 ALL10 L solve <= 0.05 (the primitive is necessary)
  H5 SELECTED D3 >= ALL11 D3 - 0.02 and D2 >= ALL11 D2 - 0.02
Decision: PRIMITIVE_INHERITED_AND_SELECTED iff H1-H5; PARTIAL iff H1,H2,H4;
NOT_SUPPORTED otherwise.
All engine/fit/selection operations are charged. 0 model calls; external replications 0.
"""
from __future__ import annotations

import hashlib
import json
import math
import multiprocessing as mp
import pathlib
import random
import statistics as st
import sys
import time

REPO = pathlib.Path("/root/cain-studio-platform")
sys.path.insert(0, str(REPO))

from cain.meta_evo_v3.phase4_rsi_so2 import get_drand_beacon, tsr_stamp  # noqa: E402
from cain.meta_evo_v4.blinded_evaluator_v4 import IndependentBlindedEvaluatorV4  # noqa: E402
from cain.meta_evo_v10 import comp2_depth3 as C  # noqa: E402
from cain.meta_evo_v10 import inv1_len_scale as I  # noqa: E402

OUT = REPO / "CAIN42_RSI_INH2_PRIMITIVE_SELECTION_2026-12-13"
STATUS = "AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"
LEVERS = list(C.KEYS)
PRIM = "LEN_SCALE"
ALL11 = set(LEVERS) | {PRIM}
SEL_SEEDS = tuple(range(9701, 9707))
VAL_SEEDS = tuple(range(9711, 9717))
N_HELD = 12
BUDGET = 1000
SOLVE_TOL = 0.02
OPS_GAIN = 0.05

L_COMBOS = [(10, 2, "sum"), (10, -2, "max"), (12, 2, "sum")]
D3 = ("d3_absmax_d2", "d3_signchg_nz_d1", "d3_tv_absx0")
D2 = ("d2_max_diff1", "d2_sum_prefix")


def tasks_for(seed):
    out = []
    for T, k, red in L_COMBOS:
        t, _ = I.build(T, k, red, seed)
        out.append(("L", t))
    for name in D3:
        out.append(("D3", C.build_task(name, seed)))
    for name in D2:
        out.append(("D2", C.build_task(name, seed)))
    return out


def _engine(task, levers):
    ev = IndependentBlindedEvaluatorV4()
    r = C.E.attempt_empty_library_discovery_v4(
        task, {k: (k in levers) for k in LEVERS}, BUDGET,
        random.Random(f"inh2|eng|{task['task_id']}|{len(levers)}"),
        evaluator=ev, blind_id=ev.blind_arm_id("INH2"))
    return bool(r["solved"]), r["total_ops"], r["false_positives"]


def _prim_fit(task):
    fn, params, ops = I.fit(task)
    ok = fn is not None and all(fn(x) == y for x, y in task["hidden_eval"])
    return bool(ok), ops


def eval_bundle(levers, use_prim, seeds):
    per = {"L": [], "D3": [], "D2": []}
    ops = 0
    n = 0
    for seed in seeds:
        for kind, t in tasks_for(seed):
            solved, eops, _fp = _engine(t, levers)
            o = eops
            if use_prim:
                pok, pops = _prim_fit(t)
                o += pops
                solved = solved or pok
            per[kind].append(1.0 if solved else 0.0)
            ops += o
            n += 1
    return {k: st.fmean(v) for k, v in per.items()}, ops / max(1, n)


def select():
    cur_l, cur_p = set(LEVERS), True
    base_sel, base_ops = eval_bundle(cur_l, cur_p, SEL_SEEDS)
    base_val, base_vops = eval_bundle(cur_l, cur_p, VAL_SEEDS)
    steps = []
    while True:
        cands = []
        opts = [(l, False) for l in cur_l] + ([(PRIM, True)] if cur_p else [])
        for opt, is_prim in opts:
            l2 = set(cur_l) - ({opt} if not is_prim else set())
            p2 = False if is_prim else cur_p
            s, o = eval_bundle(l2, p2, SEL_SEEDS)
            ok_s = all(abs(s[k] - base_sel[k]) <= SOLVE_TOL for k in ("L", "D3", "D2"))
            ok_o = o <= base_ops * (1 + OPS_GAIN)
            if ok_s and ok_o:
                v, vo = eval_bundle(l2, p2, VAL_SEEDS)
                ok_v = all(abs(v[k] - base_val[k]) <= SOLVE_TOL for k in ("L", "D3", "D2"))
                ok_vo = vo <= base_vops * (1 + OPS_GAIN)
                if ok_v and ok_vo:
                    cands.append((o, opt, is_prim, l2, p2, s, v))
        if not cands:
            break
        o, opt, is_prim, l2, p2, s, v = min(cands, key=lambda z: (z[0], z[1]))
        steps.append({"removed": opt, "prim": is_prim, "solve": s, "ops": round(o, 1)})
        cur_l, cur_p = l2, p2
        base_sel, base_ops = s, o
        base_val, base_vops = v, eval_bundle(cur_l, cur_p, VAL_SEEDS)[1]
    return sorted(cur_l), cur_p, steps


def _job(args):
    kind, task, levers, use_prim = args
    solved, eops, fp = _engine(task, levers)
    o = eops
    if use_prim:
        pok, pops = _prim_fit(task)
        o += pops
        solved = solved or pok
    return {"kind": kind, "task": task["task_id"], "solve": 1.0 if solved else 0.0,
            "ops": o, "fp": fp}


def confirm():
    lodo_l, lodo_p, steps = select()
    beacon = get_drand_beacon()
    bb = bytes.fromhex(beacon["randomness"])
    seeds, i = [], 0
    while len(seeds) < N_HELD:
        s = int.from_bytes(hashlib.sha256(bb + b"|inh2|" + i.to_bytes(4, "big")).digest()[:4],
                           "big") % 90000 + 9800
        if s not in seeds:
            seeds.append(s)
        i += 1
    arms = {"ALL11": (set(LEVERS), True), "SELECTED": (set(lodo_l), lodo_p),
            "ALL10": (set(LEVERS), False), "SELECTED_NO_PRIM": (set(lodo_l), False),
            "ONLY_PRIM": (set(), True)}
    pre = {
        "schema": "cain42.rsi_inh2.preregistration.v1",
        "organization": "FIRME AI CORPORATION", "status_line": STATUS,
        "study_id": "RSI-INH-2-PRIMITIVE-SELECTION",
        "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "question": "Does cost-aware backward selection inherit the invented LEN_SCALE "
                    "primitive on a mixed family and prune pure-overhead levers without "
                    "losing any task type?",
        "family": {"L": L_COMBOS, "D3": list(D3), "D2": list(D2),
                   "sel_seeds": list(SEL_SEEDS), "val_seeds": list(VAL_SEEDS),
                   "held_seeds": seeds, "budget": BUDGET},
        "selection": {"bundle": sorted(lodo_l), "prim": lodo_p, "steps": steps},
        "arms": {a: {"levers": sorted(l), "prim": p} for a, (l, p) in arms.items()},
        "hypotheses": {
            "H1": "SELECTED L,D3,D2 each >= 0.95",
            "H2": "SELECTED includes the primitive",
            "H3": "SELECTED ops < ALL11 ops (>=5% lower)",
            "H4": "ALL10 L solve <= 0.05",
            "H5": "SELECTED D3/D2 >= ALL11 - 0.02",
        },
        "decision": "PRIMITIVE_INHERITED_AND_SELECTED iff H1-H5; PARTIAL iff H1,H2,H4; "
                    "NOT_SUPPORTED otherwise.",
        "prediction": "The selector keeps LEN_SCALE (L tasks), three_stage (D3) and "
                      "beam+two_stage (D2), prunes dual/gfix/cegis and some efficiency "
                      "levers, and covers all three types at lower ops than ALL11.",
        "compute_limit": "selection/validation 6+6 seeds x 8 tasks x <=11 removals; held 12 "
                         "seeds x 8 tasks x 5 arms; all ops charged.",
        "randomness_beacon": beacon,
        "code_hashes": {f: hashlib.sha256((REPO / f).read_bytes()).hexdigest() for f in (
            "cain/meta_evo_v10/inh2_primitive_selection.py",
            "cain/meta_evo_v10/comp2_depth3.py",
            "cain/meta_evo_v10/inv1_len_scale.py",
            "cain/meta_evo_v4/empty_lib_engine_v4.py")},
    }
    pp = OUT / "INH2_PREREGISTRATION.json"
    pp.write_text(json.dumps(pre, indent=1) + "\n")
    ts_ok, tsa = tsr_stamp(pp)
    pre_sha = hashlib.sha256(pp.read_bytes()).hexdigest()
    print("prereg", pre_sha[:16], "rfc3161", ts_ok, "bundle", sorted(lodo_l), lodo_p, flush=True)

    jobs = []
    for a, (l, p) in arms.items():
        for seed in seeds:
            for kind, t in tasks_for(seed):
                jobs.append((a, kind, t, l, p))
    with mp.get_context("fork").Pool(8, maxtasksperchild=50) as pool:
        rows = pool.map(_job_bundle, jobs, chunksize=1)
    by = {}
    for r in rows:
        by.setdefault(r["arm"], []).append(r)

    def m(a, k):
        vals = [r["solve"] for r in by[a] if r["kind"] == k]
        return st.fmean(vals) if vals else None

    def mo(a):
        return st.fmean(r["ops"] for r in by[a])

    stats = {a: {"L": m(a, "L"), "D3": m(a, "D3"), "D2": m(a, "D2"), "ops": mo(a),
                 "size": len(arms[a][0]) + (1 if arms[a][1] else 0),
                 "fp": sum(r["fp"] for r in by[a])} for a in arms}
    F = {
        "H1": all((stats["SELECTED"][k] or 0) >= 0.95 for k in ("L", "D3", "D2")),
        "H2": arms["SELECTED"][1],
        "H3": stats["SELECTED"]["ops"] <= 0.95 * stats["ALL11"]["ops"],
        "H4": (stats["ALL10"]["L"] or 0) <= 0.05,
        "H5": (stats["SELECTED"]["D3"] >= stats["ALL11"]["D3"] - SOLVE_TOL
               and stats["SELECTED"]["D2"] >= stats["ALL11"]["D2"] - SOLVE_TOL),
    }
    verdict = ("PRIMITIVE_INHERITED_AND_SELECTED" if all(F.values()) else
               "PARTIAL" if (F["H1"] and F["H2"] and F["H4"]) else "NOT_SUPPORTED")
    out = {"schema": "cain42.rsi_inh2.results.v1", "status_line": STATUS,
           "study_id": pre["study_id"], "prereg_sha256": pre_sha,
           "rfc3161_verified": ts_ok, "rfc3161_tsa": tsa,
           "held_seeds": seeds, "selection": pre["selection"], "arms": pre["arms"],
           "stats": stats, "flags": F, "verdict": verdict,
           "external_replications": 0, "raw_rows": rows}
    (OUT / "INH2_RESULTS.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({"stats": stats, "flags": F, "verdict": verdict}, indent=1))


def _job_bundle(args):
    arm, kind, task, levers, use_prim = args
    solved, eops, fp = _engine(task, levers)
    o = eops
    if use_prim:
        pok, pops = _prim_fit(task)
        o += pops
        solved = solved or pok
    return {"arm": arm, "kind": kind, "task": task["task_id"],
            "solve": 1.0 if solved else 0.0, "ops": o, "fp": fp}


if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "run":
    confirm()
