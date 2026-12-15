"""RSI-OOS-7 — unseen compositional pairings with a third library.

OOS-3 showed two learned libraries compose zero-shot (B(A(x))) and a gate picks the subset;
OOS-4 promoted those compositions into primitives. Both tested only the pairs seen in
development. This study asks whether the composition mechanism generalizes to a **third
library and pairings never seen together**.

Libraries:
  A: win3_sum.diff1,       square.prefix_sum
  B: mod3.prefix_sum,      diff1.square
  C: B1.A1 (C11), B2.A2 (C22)          promoted compositions (OOS-4)
  D: diff1.square, win3_sum.sign       a new family learned from disjoint dev seeds

Held roles per seed (10):
  C11, C22                    within-family controls
  X1 = A(D1(C11(x)))          D after C
  X2 = A(D2(C22(x)))
  X3 = A(C11(D1(x)))          C after D
  X4 = A(C22(D2(x)))
  D1, D2                      new-family controls
  U, bin                      unrepresented

Cross roles are constructed so the A+B+C vocabulary cannot solve them (filtered at
construction); they are expressible only when D is present, as a 2-chain over the vocabulary.

Arms: BASE, LIB_C (A+B+C), LIB_CD (A+B+C+D), GATE_CD (propose-and-validate subset over LIB_CD).

Hypotheses (frozen after dev, before held seeds):
  X1 cross solve: LIB_CD >=0.90, LIB_C <=0.10, BASE <=0.10
  X2 controls (C11,C22,D1,D2) solve >=0.95 with LIB_CD
  X3 GATE cross solve >=0.90 and GATE overall ops <=0.75*BASE
  X4 GATE solve >= LIB_CD solve - 0.02 and GATE ops <=1.10*LIB_CD
  X5 accepted-but-hidden-wrong rate <=0.02
Decision: UNSEEN_PAIRING_COMPOSITION_SUPPORTED iff X1..X5; PARTIAL iff X1,X2,X5;
NOT_SUPPORTED otherwise. Every primitive application and gate probe is charged.
"""
from __future__ import annotations

import hashlib
import itertools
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
from cain.meta_evo_v10 import oos1_open_synth as O  # noqa: E402
from cain.meta_evo_v10 import oos3_compositional_library as S  # noqa: E402
from cain.meta_evo_v10 import oos4_primitive_promotion as P4  # noqa: E402
from cain.meta_evo_v10 import oos5_vocabulary_pruning as P5  # noqa: E402

OUT = REPO / "CAIN42_RSI_OOS7_UNSEEN_PAIRINGS_2026-12-13"
STATUS = "AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"
DEV_D = (16001, 16002, 16003, 16004, 16005, 16006)
N_HELD = 12
ROLES = ["C11", "C22", "X1", "X2", "X3", "X4", "D1", "D2", "U", "bin"]
CROSS = {"X1", "X2", "X3", "X4"}
CONTROLS = {"C11", "C22", "D1", "D2"}
UNREP = {"U", "bin"}
MOT_D = {"D1": ("diff1", "square"), "D2": ("win3_sum", "sign")}


def _mk_motif(seed, tid, role, motif, atom="sum"):
    rng = random.Random(f"oos7|{seed}|{tid}|{role}")
    v, u = motif
    an = atom if atom in O.ATOMS else "sum"
    fn = lambda x, a=O.ATOMS[an], v=O.UNARY[v], u=O.UNARY[u]: a(u(v(x)))
    conv = lambda xs: [(x, O.ev(fn, x)) for x in xs]
    tr = conv(O._gen_lists(rng, 10))
    va = conv(O._gen_lists(rng, 3))
    te = conv(O._gen_lists(rng, 3))
    hi = conv(O._gen_lists(rng, 5, lo=15, hi=20))
    if len({y for _, y in hi}) < 2:
        return _mk_motif(seed, tid + 1000, role, motif, atom)
    task = {"task_id": f"oos7:{seed}:{tid}:{role}", "domain": "sequential", "tier": 4,
            "out_type": "int", "train": tr, "adv": te[:1], "test": va,
            "hidden_eval": hi, "motif": role, "shape": "d3", "role": role}
    if any(O._matches_visible(f, task) for f in O.DEPTH1):
        return _mk_motif(seed, tid + 2000, role, motif, atom)
    return task


def _mk_cross(seed, tid, role, outer, inner, c_chain, d_chain, lib_c):
    """A(D(C(x))) or A(C(D(x))) where the two chains are library primitives."""
    rng = random.Random(f"oos7|{seed}|{tid}|{role}")
    f_c = S._unary_for([c_chain])[c_chain]
    f_d = S._unary_for([d_chain])[d_chain]
    if outer == "D":
        fn = lambda x, a=O.ATOMS["sum"], c=f_c, d=f_d: a(d(c(x)))
    else:
        fn = lambda x, a=O.ATOMS["sum"], c=f_c, d=f_d: a(c(d(x)))
    conv = lambda xs: [(x, O.ev(fn, x)) for x in xs]
    tr = conv(O._gen_lists(rng, 10))
    va = conv(O._gen_lists(rng, 3))
    te = conv(O._gen_lists(rng, 3))
    hi = conv(O._gen_lists(rng, 5, lo=15, hi=20))
    if len({y for _, y in hi}) < 2:
        return _mk_cross(seed, tid + 1000, role, outer, inner, c_chain, d_chain, lib_c)
    task = {"task_id": f"oos7:{seed}:{tid}:{role}", "domain": "sequential", "tier": 4,
            "out_type": "int", "train": tr, "adv": te[:1], "test": va,
            "hidden_eval": hi, "motif": role, "shape": "cross", "role": role}
    if any(O._matches_visible(f, task) for f in O.DEPTH1):
        return _mk_cross(seed, tid + 2000, role, outer, inner, c_chain, d_chain, lib_c)
    if O.synth(task, S._unary_for(lib_c), [0])[1]:
        return _mk_cross(seed, tid + 3000, role, outer, inner, c_chain, d_chain, lib_c)
    return task


def make_stream(seed, lib_a, lib_b, lib_c, lib_d):
    comps = dict(P5.make_composites(lib_a, lib_b))
    c11, c22 = comps["C11"], comps["C22"]
    d1, d2 = lib_d[0], lib_d[1]
    out = []
    for i, role in enumerate(ROLES):
        if role == "C11":
            out.append(P5._mk_c(seed, i, role, c11, lib_a, lib_b))
        elif role == "C22":
            out.append(P5._mk_c(seed, i, role, c22, lib_a, lib_b))
        elif role == "X1":
            out.append(_mk_cross(seed, i, role, "D", "C", c11, d1, lib_c))
        elif role == "X2":
            out.append(_mk_cross(seed, i, role, "D", "C", c22, d2, lib_c))
        elif role == "X3":
            out.append(_mk_cross(seed, i, role, "C", "D", c11, d1, lib_c))
        elif role == "X4":
            out.append(_mk_cross(seed, i, role, "C", "D", c22, d2, lib_c))
        elif role == "D1":
            out.append(_mk_motif(seed, i, role, MOT_D["D1"]))
        elif role == "D2":
            out.append(_mk_motif(seed, i, role, MOT_D["D2"]))
        else:
            out.append(S._mk(seed, i, role))
    return out


def _lib(names):
    return S._unary_for(names) if names else O.UNARY


def eval_task(arm, task, lib_c, lib_cd):
    ops = [0]
    sub = frozenset()
    if arm == "BASE":
        u = O.UNARY
    elif arm == "LIB_C":
        u = _lib(lib_c)
    elif arm == "LIB_CD":
        u = _lib(lib_cd)
    elif arm == "GATE_CD":
        sub, go = P4.gate(task, lib_cd)
        ops[0] += go
        u = _lib(list(sub)) if sub else O.UNARY
    else:
        raise ValueError(arm)
    name, acc, fp = O.synth(task, u, ops)
    return {"arm": arm, "task": task["task_id"], "role": task["role"],
            "shape": task["shape"], "solve": 1.0 if acc else 0.0,
            "ops": ops[0], "fp": fp, "program": name, "subset": sorted(sub)}


def _job(args):
    return eval_task(*args)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    la, _, _ = O.learn_library(S.make_dev(S.DEV_A, "A"))
    lb, _, _ = O.learn_library(S.make_dev(S.DEV_B, "B"))
    comps = P5.make_composites(la, lb)
    lib_c = list(la) + list(lb) + [c for _, c in comps]
    ld, dsolved, dcounts = O.learn_library(
        [_mk_motif(s, i, r, MOT_D[r]) for s in DEV_D for i, r in enumerate(("D1", "D2"))])
    lib_d = ld
    lib_cd = lib_c + lib_d
    print("A", la, "B", lb, "C", comps, "D", lib_d, "D solved", dsolved, flush=True)

    beacon = get_drand_beacon()
    bb = bytes.fromhex(beacon["randomness"])
    seeds, i = [], 0
    while len(seeds) < N_HELD:
        s = int.from_bytes(hashlib.sha256(bb + b"|oos7|" + i.to_bytes(4, "big")).digest()[:4],
                           "big") % 90000 + 81000
        if s not in seeds:
            seeds.append(s)
        i += 1
    streams = {s: make_stream(s, la, lb, lib_c, lib_d) for s in seeds}
    (OUT / "OOS7_TASKS.json").write_text(json.dumps(
        {"note": "written by the run itself; per-seed streams in order",
         "streams": {str(s): [{"task_id": t["task_id"], "role": t["role"],
                               "shape": t["shape"], "train": t["train"],
                               "test": t["test"], "hidden_eval": t["hidden_eval"]}
                              for t in st_] for s, st_ in streams.items()}}, indent=0) + "\n")

    pre = {"schema": "cain42.rsi_oos7.preregistration.v1", "status_line": STATUS,
           "organization": "FIRME AI CORPORATION", "study_id": "RSI-OOS-7",
           "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "question": "Does the composition mechanism generalize to a third library and to "
                       "pairings never seen together in development?",
           "libraries": {"A": la, "B": lb, "C": comps, "D": lib_d,
                         "D_dev_solved": dsolved, "D_counts": dcounts},
           "roles": ROLES, "cross": sorted(CROSS), "controls": sorted(CONTROLS),
           "targets": {"dev_d": list(DEV_D), "held": seeds, "per_seed": len(ROLES),
                       "hidden_lengths": [15, 20],
                       "constraint": "cross targets not solvable by the A+B+C vocabulary"},
           "gate": {"proposal_examples": 3, "validation_examples": 10},
           "arms": ["BASE", "LIB_C", "LIB_CD", "GATE_CD"],
           "hypotheses": {
               "X1": "cross solve: LIB_CD>=0.90, LIB_C<=0.10, BASE<=0.10",
               "X2": "controls solve >=0.95 with LIB_CD",
               "X3": "GATE cross solve>=0.90 and GATE overall ops<=0.75*BASE",
               "X4": "GATE solve >= LIB_CD solve-0.02 and GATE ops <=1.10*LIB_CD",
               "X5": "accepted-but-hidden-wrong rate <=0.02",
           },
           "decision": "UNSEEN_PAIRING_COMPOSITION_SUPPORTED iff X1..X5; PARTIAL iff X1,X2,X5; "
                       "NOT_SUPPORTED otherwise.",
           "compute_limit": "12 seeds x 10 tasks x 4 arms; construction filters charged "
                            "separately; every primitive application and gate probe charged.",
           "randomness_beacon": beacon,
           "code_hashes": {f: hashlib.sha256((REPO / f).read_bytes()).hexdigest() for f in (
               "cain/meta_evo_v10/oos7_unseen_pairings.py",
               "cain/meta_evo_v10/oos5_vocabulary_pruning.py",
               "cain/meta_evo_v10/oos4_primitive_promotion.py",
               "cain/meta_evo_v10/oos3_compositional_library.py",
               "cain/meta_evo_v10/oos1_open_synth.py")}}
    pp = OUT / "OOS7_PREREGISTRATION.json"
    pp.write_text(json.dumps(pre, indent=1) + "\n")
    ts_ok, tsa = tsr_stamp(pp)
    pre_sha = hashlib.sha256(pp.read_bytes()).hexdigest()
    print("prereg", pre_sha[:16], "rfc3161", ts_ok, flush=True)

    jobs = [(a, t, lib_c, lib_cd) for a in ("BASE", "LIB_C", "LIB_CD", "GATE_CD")
            for s in seeds for t in streams[s]]
    with mp.get_context("fork").Pool(8, maxtasksperchild=8) as p:
        rows = p.map(_job, jobs, chunksize=1)

    def agg(arm, roles=None):
        rs = [r for r in rows if r["arm"] == arm and (roles is None or r["role"] in roles)]
        return {"solve": st.fmean(r["solve"] for r in rs), "ops": st.fmean(r["ops"] for r in rs),
                "n": len(rs)}

    accepted = sum(1 for r in rows if r["solve"] > 0)
    fp = sum(r["fp"] for r in rows)
    fp_rate = fp / max(1, accepted)
    F = {
        "X1": (agg("LIB_CD", CROSS)["solve"] >= 0.90 and agg("LIB_C", CROSS)["solve"] <= 0.10
               and agg("BASE", CROSS)["solve"] <= 0.10),
        "X2": agg("LIB_CD", CONTROLS)["solve"] >= 0.95,
        "X3": (agg("GATE_CD", CROSS)["solve"] >= 0.90
               and agg("GATE_CD")["ops"] <= 0.75 * agg("BASE")["ops"]),
        "X4": (agg("GATE_CD")["solve"] >= agg("LIB_CD")["solve"] - 0.02
               and agg("GATE_CD")["ops"] <= 1.10 * agg("LIB_CD")["ops"]),
        "X5": fp_rate <= 0.02,
    }
    verdict = ("UNSEEN_PAIRING_COMPOSITION_SUPPORTED" if all(F.values()) else
               "PARTIAL" if all(F[k] for k in ("X1", "X2", "X5")) else "NOT_SUPPORTED")
    out = {"schema": "cain42.rsi_oos7.results.v1", "status_line": STATUS,
           "study_id": pre["study_id"], "prereg_sha256": pre_sha,
           "rfc3161_verified": ts_ok, "rfc3161_tsa": tsa, "held_seeds": seeds,
           "libraries": pre["libraries"], "stats": {a: agg(a) for a in pre["arms"]},
           "contrasts": {"cross": {a: agg(a, CROSS) for a in pre["arms"]},
                         "controls": {a: agg(a, CONTROLS) for a in pre["arms"]},
                         "unrepresented": {a: agg(a, UNREP) for a in pre["arms"]}},
           "fp": {"accepted": accepted, "wrong": fp, "rate": fp_rate},
           "flags": F, "verdict": verdict,
           "external_replications": 0, "raw_rows": rows}
    (OUT / "OOS7_RESULTS.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({"stats": out["stats"], "contrasts": out["contrasts"], "flags": F,
                      "verdict": verdict, "fp": out["fp"]}, indent=1))


if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "pilot":
    la, _, _ = O.learn_library(S.make_dev(S.DEV_A, "A"))
    lb, _, _ = O.learn_library(S.make_dev(S.DEV_B, "B"))
    comps = P5.make_composites(la, lb)
    lib_c = list(la) + list(lb) + [c for _, c in comps]
    ld, ds, _ = O.learn_library(
        [_mk_motif(s, i, r, MOT_D[r]) for s in (16001, 16002, 16003) for i, r in enumerate(("D1", "D2"))])
    lib_cd = lib_c + ld
    print("A", la, "B", lb, "C", comps, "D", ld, "Dsolved", ds)
    streams = {s: make_stream(s, la, lb, lib_c, ld) for s in (9701, 9702, 9703)}
    rows = [_job((a, t, lib_c, lib_cd)) for a in ("BASE", "LIB_C", "LIB_CD", "GATE_CD")
            for s in streams for t in streams[s]]
    for a in ("BASE", "LIB_C", "LIB_CD", "GATE_CD"):
        for nm, roles in (("cross", CROSS), ("ctrl", CONTROLS), ("unrep", UNREP)):
            rs = [r for r in rows if r["arm"] == a and r["role"] in roles]
            print(a, nm, round(st.fmean(r["solve"] for r in rs), 3),
                  round(st.fmean(r["ops"] for r in rs), 0))
elif __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "run":
    main()
