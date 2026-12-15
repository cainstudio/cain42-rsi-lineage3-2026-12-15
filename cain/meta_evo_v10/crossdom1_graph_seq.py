"""RSI-CROSS-DOM-1 — cross-data-type primitive selection (sequence + graph).

XCOMP-1 composed two sequence primitives. MULTIPRIM-1 composed two sequence primitives.
This study composes a **sequence** primitive (`LEN_SCALE`, with the INV-5 fast fitter) and a
**graph** primitive (CROSS-INV-1's aggregate/mask/neighborhood synthesis) in one process,
on a family that also needs the engine's depth-3/depth-2 mechanisms.

Family (8 tasks/seed):
  S1 : sequence length-gated scaling      (needs LEN_SCALE; engine fails)
  G1 : graph 1-hop/2-hop aggregation      (needs GRAPH; engine fails)
  D3 : sequence depth-3                   (engine solves)
  D2 : sequence depth-2                   (engine solves)

Catalog: 10 levers + LEN_SCALE + GRAPH = 12 options.
Invocation: engine first. On failure, route by input type: graph -> graph synthesis;
sequence -> fast LEN_SCALE fit. `ALWAYS` fits the relevant primitive on every task.

Dev calibration (3 seeds): measure the conditional saving vs ALWAYS and preregister
H3 at 80% of the observed saving (minimum 5%). Held: 12 fresh drand seeds.

Arms: ALL12, NO_GRAPH, NO_SEQ, ALL10, ALWAYS.

Preregistered:
  H1 ALL12 covers S1,G1,D3,D2 each >= 0.95
  H2 NO_GRAPH G1 <= 0.05 and NO_SEQ S1 <= 0.05
  H3 ALL12 ops <= (1 - calibrated_saving) * ALWAYS ops
  H4 ALL12 ops <= 1.50 * ALL10 ops
  H5 correct primitive per type >= 0.90
Decision: CROSS_DOMAIN_SELECTION_SUPPORTED iff H1-H5; PARTIAL iff H1,H2;
NOT_SUPPORTED otherwise.
All engine/fit ops charged. 0 model calls; external replications 0.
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
from cain.meta_evo_v10 import crossinv1_graph as G  # noqa: E402
from cain.meta_evo_v10 import inv1_len_scale as I  # noqa: E402
from cain.meta_evo_v10 import inv5_fast_fit as F  # noqa: E402

OUT = REPO / "CAIN42_RSI_CROSSDOM1_GRAPH_SEQ_2026-12-13"
STATUS = "AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"
LEVERS = list(C.KEYS)
N_HELD = 12
BUDGET = 1000
ARMS = ("ALL12", "NO_GRAPH", "NO_SEQ", "ALL10", "ALWAYS")
KINDS = ("S1", "G1", "D3", "D2")
DEV = (9851, 9852, 9853)


def tasks_for(seed):
    out = []
    for T, k, red in ((10, 2, "sum"), (12, -2, "max")):
        t, _ = I.build(T, k, red, seed)
        out.append(("S1", t))
    for fam in ("G2_hop1_max", "G3_hop2_min"):
        out.append(("G1", G.build(fam, seed, 0)))
    for name in ("d3_absmax_d2", "d3_signchg_nz_d1"):
        out.append(("D3", C.build_task(name, seed)))
    for name in ("d2_max_diff1", "d2_sum_prefix"):
        out.append(("D2", C.build_task(name, seed)))
    return out


def is_graph(task):
    return C.E._is_ksr_graph(task["train"][0][0])


def engine(task):
    ev = IndependentBlindedEvaluatorV4()
    r = C.E.attempt_empty_library_discovery_v4(
        task, {k: True for k in LEVERS}, BUDGET,
        random.Random(f"crossdom|eng|{task['task_id']}"),
        evaluator=ev, blind_id=ev.blind_arm_id("CROSSDOM"))
    return bool(r["solved"]), r["total_ops"], r["false_positives"]


def fit_graph(task):
    key, ops = G.fit(task)
    ok = key is not None and all(G.PROGRAMS[key](x) == y for x, y in task["hidden_eval"])
    return bool(ok), ops, key


def fit_seq(task):
    fn, params, ops = F.fit_fast(task)
    ok = fn is not None and all(fn(x) == y for x, y in task["hidden_eval"])
    return bool(ok), ops, params


def eval_task(arm, kind, task):
    solved, eops, fp = engine(task)
    ops = eops
    used = None
    do = arm == "ALWAYS" or not solved
    g = is_graph(task)
    if do and arm in ("ALL12", "NO_SEQ", "ALWAYS") and g:
        ok, fo, key = fit_graph(task)
        ops += fo
        solved = solved or ok
        used = "GRAPH" if ok else used
    if do and arm in ("ALL12", "NO_GRAPH", "ALWAYS") and not g:
        ok, fo, par = fit_seq(task)
        ops += fo
        solved = solved or ok
        used = "SEQ" if ok else used
    return {"arm": arm, "kind": kind, "task": task["task_id"],
            "solve": 1.0 if solved else 0.0, "ops": ops, "fp": fp, "used": used}


def _job(args):
    arm, kind, task = args
    return eval_task(arm, kind, task)


def summarize(rows, seeds, arms):
    by = {a: [] for a in arms}
    for r in rows:
        by[r["arm"]].append(r)
    stats = {}
    for a in arms:
        d = {k: st.fmean([r["solve"] for r in by[a] if r["kind"] == k]) for k in KINDS}
        d["ops"] = st.fmean(r["ops"] for r in by[a])
        d["fp"] = sum(r["fp"] for r in by[a])
        d["used"] = {k: sum(1 for r in by[a] if r["kind"] == k and r["used"] == k)
                     for k in ("SEQ", "GRAPH")}
        stats[a] = d
    return stats


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    # dev calibration
    devjobs = [(a, k, t) for a in ("ALL12", "ALWAYS") for s in DEV for k, t in tasks_for(s)]
    with mp.get_context("fork").Pool(8, maxtasksperchild=10) as p:
        devrows = p.map(_job, devjobs, chunksize=1)
    ds = summarize(devrows, DEV, ("ALL12", "ALWAYS"))
    pred = 1.0 - ds["ALL12"]["ops"] / ds["ALWAYS"]["ops"]
    thr = max(0.05, 0.8 * pred)

    beacon = get_drand_beacon()
    bb = bytes.fromhex(beacon["randomness"])
    seeds, i = [], 0
    while len(seeds) < N_HELD:
        s = int.from_bytes(hashlib.sha256(bb + b"|crossdom|" + i.to_bytes(4, "big")).digest()[:4],
                           "big") % 90000 + 10900
        if s not in seeds:
            seeds.append(s)
        i += 1
    pre = {"schema": "cain42.rsi_crossdom1.preregistration.v1", "status_line": STATUS,
           "organization": "FIRME AI CORPORATION", "study_id": "RSI-CROSS-DOM-1",
           "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "question": "Can one process select and conditionally invoke a sequence "
                       "primitive and a graph primitive on a mixed four-type family?",
           "family": {"S1": "length-gated scaling", "G1": "graph aggregation",
                      "D3": "depth-3", "D2": "depth-2",
                      "dev_seeds": list(DEV), "held_seeds": seeds, "budget": BUDGET},
           "catalog": {"levers": LEVERS, "primitives": ["LEN_SCALE", "GRAPH"]},
           "dev_calibration": {"arms": ds, "predicted_saving": round(pred, 4),
                               "H3_threshold": round(thr, 4)},
           "arms": list(ARMS),
           "hypotheses": {
               "H1": "ALL12 S1,G1,D3,D2 each >= 0.95",
               "H2": "NO_GRAPH G1 <= 0.05 and NO_SEQ S1 <= 0.05",
               "H3": f"ALL12 ops <= {round(1 - thr, 4)} * ALWAYS ops",
               "H4": "ALL12 ops <= 1.50 * ALL10 ops",
               "H5": "correct primitive per type >= 0.90 (S1 by SEQ, G1 by GRAPH)",
           },
           "decision": "CROSS_DOMAIN_SELECTION_SUPPORTED iff H1-H5; PARTIAL iff H1,H2; "
                       "NOT_SUPPORTED otherwise.",
           "compute_limit": "dev 3 seeds x 8 tasks x 2 arms; held 12 seeds x 8 tasks x 5 arms; "
                            "all ops charged.",
           "randomness_beacon": beacon,
           "code_hashes": {f: hashlib.sha256((REPO / f).read_bytes()).hexdigest() for f in (
               "cain/meta_evo_v10/crossdom1_graph_seq.py",
               "cain/meta_evo_v10/comp2_depth3.py",
               "cain/meta_evo_v10/crossinv1_graph.py",
               "cain/meta_evo_v10/inv1_len_scale.py",
               "cain/meta_evo_v10/inv5_fast_fit.py",
               "cain/meta_evo_v4/empty_lib_engine_v4.py")}}
    pp = OUT / "CROSSDOM1_PREREGISTRATION.json"
    pp.write_text(json.dumps(pre, indent=1) + "\n")
    ts_ok, tsa = tsr_stamp(pp)
    pre_sha = hashlib.sha256(pp.read_bytes()).hexdigest()
    print("prereg", pre_sha[:16], "pred", round(pred, 3), "thr", round(thr, 3), "rfc3161", ts_ok, flush=True)

    jobs = [(a, k, t) for a in ARMS for s in seeds for k, t in tasks_for(s)]
    with mp.get_context("fork").Pool(8, maxtasksperchild=20) as p:
        rows = p.map(_job, jobs, chunksize=1)
    stt = summarize(rows, seeds, ARMS)
    F = {
        "H1": all(stt["ALL12"][k] >= 0.95 for k in KINDS),
        "H2": stt["NO_GRAPH"]["G1"] <= 0.05 and stt["NO_SEQ"]["S1"] <= 0.05,
        "H3": stt["ALL12"]["ops"] <= (1 - thr) * stt["ALWAYS"]["ops"],
        "H4": stt["ALL12"]["ops"] <= 1.50 * stt["ALL10"]["ops"],
        "H5": (stt["ALL12"]["used"]["SEQ"] / 24.0 >= 0.90
               and stt["ALL12"]["used"]["GRAPH"] / 24.0 >= 0.90),
    }
    verdict = ("CROSS_DOMAIN_SELECTION_SUPPORTED" if all(F.values()) else
               "PARTIAL" if (F["H1"] and F["H2"]) else "NOT_SUPPORTED")
    out = {"schema": "cain42.rsi_crossdom1.results.v1", "status_line": STATUS,
           "study_id": pre["study_id"], "prereg_sha256": pre_sha,
           "rfc3161_verified": ts_ok, "rfc3161_tsa": tsa,
           "held_seeds": seeds, "dev_calibration": pre["dev_calibration"],
           "stats": stt, "flags": F, "verdict": verdict,
           "external_replications": 0, "raw_rows": rows}
    (OUT / "CROSSDOM1_RESULTS.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({"stats": stt, "flags": F, "verdict": verdict}, indent=1))


if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "run":
    main()
