"""RSI-MULTIPRIM-1 — managing two invented primitives in one process.

The primitive line now has two structurally different inventions:

  LEN_SCALE(T,k,reducer)          length-gated scaling (INV-1/2/5)
  GLOBAL_CONTEXT(mask,agg,reduce) mask over a global aggregate (PRIM-2)

Each was tested alone. MULTIPRIM-1 tests whether one process can retain both, route to the
right one, and invoke them only after the engine fails, on a mixed family:

  P1 : length-gated scaling      (needs LEN_SCALE)
  P2 : global-context gating     (needs GLOBAL_CONTEXT)
  D3 : depth-3 recipes           (needs three_stage)
  D2 : depth-2 recipes           (needs stage1_beam + two_stage)

Catalog: 10 levers + LEN_SCALE + GLOBAL_CONTEXT = 12 options.
Invocation: run the engine first. On failure, try the cheap GLOBAL_CONTEXT fit (24
programs); if it fails, try the LEN_SCALE fast fit. The order is cost-aware: the
global-context fit is ~22-41 ops, the length-gated fit is ~400 ops.

Arms:
  ALL12   engine + both primitives, conditional on engine failure (primary)
  NO_P2   engine + LEN_SCALE only
  NO_P1   engine + GLOBAL_CONTEXT only
  ALL10   engine only
  ALWAYS  engine + both primitives fitted on every task (even if the engine solved)

Preregistered:
  H1 ALL12 covers P1,P2,D3,D2 each >= 0.95
  H2 NO_P2 P2 <= 0.05 and NO_P1 P1 <= 0.05 (each primitive necessary)
  H3 ALL12 ops <= 0.80 * ALWAYS ops (conditional invocation saves >=20%)
  H4 ALL12 ops <= 1.50 * ALL10 ops (capability-for-compute bound)
  H5 the correct primitive solves the corresponding type on >= 0.90 of tasks
Decision: MULTI_PRIMITIVE_COMPOSITION_SUPPORTED iff H1-H5; PARTIAL iff H1,H2;
NOT_SUPPORTED otherwise.
All engine/fit operations are charged. 0 model calls; external replications 0.
"""
from __future__ import annotations

import hashlib
import json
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
from cain.meta_evo_v10 import inv5_fast_fit as F  # noqa: E402
from cain.meta_evo_v10 import prim2_global_context as P  # noqa: E402

OUT = REPO / "CAIN42_RSI_MULTIPRIM1_TWO_PRIMITIVES_2026-12-13"
STATUS = "AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"
LEVERS = list(C.KEYS)
N_HELD = 12
BUDGET = 1000
ARMS = ("ALL12", "NO_P2", "NO_P1", "ALL10", "ALWAYS")
KINDS = ("P1", "P2", "D3", "D2")
P1_COMBOS = [(10, 2, "sum"), (12, -2, "max")]
P2_FAMS = ("A_count_max", "C_idx_sum_max")
D3 = ("d3_absmax_d2", "d3_signchg_nz_d1")
D2 = ("d2_max_diff1", "d2_sum_prefix")


def tasks_for(seed):
    out = []
    for T, k, red in P1_COMBOS:
        t, _ = I.build(T, k, red, seed)
        out.append(("P1", t))
    for fam in P2_FAMS:
        out.append(("P2", P.build_variant(fam, seed, 0)))
    for n in D3:
        out.append(("D3", C.build_task(n, seed)))
    for n in D2:
        out.append(("D2", C.build_task(n, seed)))
    return out


def _engine(task):
    ev = IndependentBlindedEvaluatorV4()
    r = C.E.attempt_empty_library_discovery_v4(
        task, {k: True for k in LEVERS}, BUDGET,
        random.Random(f"multiprim|eng|{task['task_id']}"),
        evaluator=ev, blind_id=ev.blind_arm_id("MULTIPRIM"))
    return bool(r["solved"]), r["total_ops"], r["false_positives"]


def _p1(task):
    fn, params, ops = F.fit_fast(task)
    ok = fn is not None and all(fn(x) == y for x, y in task["hidden_eval"])
    return bool(ok), ops, params


def _p2(task):
    key, ops = P.fit(task)
    ok = P.score(task, key)
    return bool(ok), ops, key


def eval_task(arm, kind, task):
    solved, eops, fp = _engine(task)
    ops = eops
    used = None
    if arm == "ALL10":
        return {"arm": arm, "kind": kind, "task": task["task_id"],
                "solve": 1.0 if solved else 0.0, "ops": ops, "fp": fp, "used": None}
    do = (arm == "ALWAYS") or (not solved)
    if do and arm in ("ALL12", "NO_P1", "ALWAYS"):
        ok, po, key = _p2(task)
        ops += po
        solved = solved or ok
        used = "P2" if ok else used
    if do and arm in ("ALL12", "NO_P2", "ALWAYS"):
        ok, po, par = _p1(task)
        ops += po
        solved = solved or ok
        used = "P1" if ok else used
    return {"arm": arm, "kind": kind, "task": task["task_id"],
            "solve": 1.0 if solved else 0.0, "ops": ops, "fp": fp, "used": used}


def _job(args):
    arm, kind, task = args
    return eval_task(arm, kind, task)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    beacon = get_drand_beacon()
    bb = bytes.fromhex(beacon["randomness"])
    seeds, i = [], 0
    while len(seeds) < N_HELD:
        s = int.from_bytes(hashlib.sha256(bb + b"|multiprim|" + i.to_bytes(4, "big")).digest()[:4],
                           "big") % 90000 + 10200
        if s not in seeds:
            seeds.append(s)
        i += 1
    pre = {
        "schema": "cain42.rsi_multiprim1.preregistration.v1",
        "organization": "FIRME AI CORPORATION", "status_line": STATUS,
        "study_id": "RSI-MULTIPRIM-1-TWO-PRIMITIVES",
        "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "question": "Can one process retain two structurally different invented primitives, "
                    "route to the right one, and invoke them conditionally on a four-type "
                    "mixed family?",
        "family": {"P1": P1_COMBOS, "P2": list(P2_FAMS), "D3": list(D3), "D2": list(D2),
                   "held_seeds": seeds, "budget": BUDGET},
        "catalog": {"levers": LEVERS, "primitives": ["LEN_SCALE", "GLOBAL_CONTEXT"]},
        "arms": {a: a for a in ARMS},
        "hypotheses": {
            "H1": "ALL12 P1,P2,D3,D2 each >= 0.95",
            "H2": "NO_P2 P2 <= 0.05 and NO_P1 P1 <= 0.05",
            "H3": "ALL12 ops <= 0.80 * ALWAYS ops",
            "H4": "ALL12 ops <= 1.50 * ALL10 ops",
            "H5": "correct primitive solves its type on >= 0.90 (P1 by LEN_SCALE, P2 by GLOBAL)",
        },
        "decision": "MULTI_PRIMITIVE_COMPOSITION_SUPPORTED iff H1-H5; PARTIAL iff H1,H2; "
                    "NOT_SUPPORTED otherwise.",
        "prediction": "ALL12 covers all four types; removing either primitive zeroes its "
                      "type; conditional invocation costs far less than ALWAYS (fits only on "
                      "the 4/8 failing tasks) and within 1.5x ALL10. The P2-first order is "
                      "cheap because the global-context fit is ~30 ops.",
        "compute_limit": "12 held seeds x 8 tasks x 5 arms; all engine/fit ops charged.",
        "randomness_beacon": beacon,
        "code_hashes": {f: hashlib.sha256((REPO / f).read_bytes()).hexdigest() for f in (
            "cain/meta_evo_v10/multiprim1.py",
            "cain/meta_evo_v10/comp2_depth3.py",
            "cain/meta_evo_v10/inv1_len_scale.py",
            "cain/meta_evo_v10/inv5_fast_fit.py",
            "cain/meta_evo_v10/prim2_global_context.py",
            "cain/meta_evo_v4/empty_lib_engine_v4.py")},
    }
    pp = OUT / "MULTIPRIM1_PREREGISTRATION.json"
    pp.write_text(json.dumps(pre, indent=1) + "\n")
    ts_ok, tsa = tsr_stamp(pp)
    pre_sha = hashlib.sha256(pp.read_bytes()).hexdigest()
    print("prereg", pre_sha[:16], "rfc3161", ts_ok, flush=True)

    jobs = [(arm, kind, t) for arm in ARMS for seed in seeds for kind, t in tasks_for(seed)]
    with mp.get_context("fork").Pool(8, maxtasksperchild=50) as p:
        rows = p.map(_job, jobs, chunksize=1)
    by = {}
    for r in rows:
        by.setdefault(r["arm"], []).append(r)

    def m(a, k):
        vals = [r["solve"] for r in by[a] if r["kind"] == k]
        return st.fmean(vals) if vals else None

    stats = {a: {k: m(a, k) for k in KINDS} | {
        "ops": st.fmean(r["ops"] for r in by[a]),
        "fp": sum(r["fp"] for r in by[a]),
        "used": {k: sum(1 for r in by[a] if r["kind"] == k and r["used"] == k)
                 for k in ("P1", "P2")}} for a in ARMS}
    F = {
        "H1": all((stats["ALL12"][k] or 0) >= 0.95 for k in KINDS),
        "H2": (stats["NO_P2"]["P2"] or 0) <= 0.05 and (stats["NO_P1"]["P1"] or 0) <= 0.05,
        "H3": stats["ALL12"]["ops"] <= 0.80 * stats["ALWAYS"]["ops"],
        "H4": stats["ALL12"]["ops"] <= 1.50 * stats["ALL10"]["ops"],
        "H5": ((stats["ALL12"]["used"]["P1"] / max(1, 12 * 2)) >= 0.90
               and (stats["ALL12"]["used"]["P2"] / max(1, 12 * 2)) >= 0.90),
    }
    verdict = ("MULTI_PRIMITIVE_COMPOSITION_SUPPORTED" if all(F.values()) else
               "PARTIAL" if (F["H1"] and F["H2"]) else "NOT_SUPPORTED")
    out = {"schema": "cain42.rsi_multiprim1.results.v1", "status_line": STATUS,
           "study_id": pre["study_id"], "prereg_sha256": pre_sha,
           "rfc3161_verified": ts_ok, "rfc3161_tsa": tsa,
           "held_seeds": seeds, "stats": stats, "flags": F, "verdict": verdict,
           "external_replications": 0, "raw_rows": rows}
    (OUT / "MULTIPRIM1_RESULTS.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({"stats": stats, "flags": F, "verdict": verdict}, indent=1))


if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "run":
    main()
