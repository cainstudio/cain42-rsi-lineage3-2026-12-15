"""RSI-OOS-8 — composition under distribution shift and partial applicability.

OOS-7 showed composition generalizes to a third library and unseen pairings, all in-range.
This study attacks the two generalization gaps that remain:

  SHIFT   the same pairings, but inputs 2-3x longer and values outside the fitted range
          (train lengths 20-40, values -100..100; hidden 45-60). Does the composite still
          solve, and does the gate still select it?
  PARTIAL tasks where a composite explains only one regime: even-length inputs use
          A(C(x)), odd-length inputs use sum(x). No DSL program fits all examples, so forced
          composition must fail; the gate should disengage and fail cheaply.

Roles per seed (9):
  X_ctrl    A(D1(C11(x))) in-range                 (control)
  X_shift   A(D1(C11(x))) shifted
  C_shift   A(u(C11(x))) shifted
  P1        partial: even -> A(C11(x)), odd -> sum(x)
  P2        partial: even -> A(C22(x)), odd -> sum(x)
  D1_shift  A(D1(x)) shifted
  U_shift   A(diff1(sort_asc(x))) shifted
  bin_shift binary target, shifted
  A1_shift  A(A1(x)) shifted

Arms: BASE, LIB_CD (A+B+C+D always), GATE_CD (13-of-14 propose-and-validate subset).

Hypotheses (frozen after dev, before held seeds):
  S1 shifted cross (X_shift,C_shift): LIB_CD >=0.90, BASE <=0.10
  S2 GATE shifted cross >=0.90 and GATE ops <=0.60*BASE on those tasks
  S3 LIB_CD shifted cross >= LIB_CD in-range control - 0.10
  P1 partial tasks: LIB_CD <=0.10 (forced composition cannot fit the regime switch)
  P2 GATE disengages on >=0.80 of partial tasks
  P3 GATE partial ops <=1.10*BASE on partial tasks
  P4 accepted-but-hidden-wrong rate <=0.02
Decision: SHIFT_COMPOSITION_SUPPORTED iff S1,S2,S3,P1,P2,P3,P4; PARTIAL iff S1,S2,P1,P4;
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
from cain.meta_evo_v10 import oos7_unseen_pairings as P7  # noqa: E402

OUT = REPO / "CAIN42_RSI_OOS8_SHIFT_PARTIAL_2026-12-13"
STATUS = "AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"
N_HELD = 10
ROLES = ["X_ctrl", "X_shift", "C_shift", "P1", "P2", "D1_shift", "U_shift", "bin_shift", "A1_shift"]
SHIFT_CROSS = {"X_shift", "C_shift"}
PARTIAL = {"P1", "P2"}
UNREP_SHIFT = {"U_shift", "bin_shift"}


def _gen(rng, n, lo, hi, vlo, vhi):
    xs = [[rng.randint(vlo, vhi) for _ in range(rng.randint(lo, hi))] for _ in range(n)]
    xs += [[0], [1, 1, 1], [-1, 2, -3, 4], [vhi, vlo, vhi, vlo]]
    return xs


def _task(seed, tid, role, fn, shift):
    rng = random.Random(f"oos8|{seed}|{tid}|{role}")
    lo, hi, vlo, vhi = (20, 40, -100, 100) if shift else (6, 14, -20, 20)
    hlo, hhi = (45, 60) if shift else (15, 20)
    conv = lambda xs: [(x, O.ev(fn, x)) for x in xs]
    tr = conv(_gen(rng, 10, lo, hi, vlo, vhi))
    va = conv(_gen(rng, 3, lo, hi, vlo, vhi))
    te = conv(_gen(rng, 3, lo, hi, vlo, vhi))
    hi_ = conv(_gen(rng, 5, hlo, hhi, vlo, vhi))
    if len({y for _, y in hi_}) < 2:
        return _task(seed, tid + 1000, role, fn, shift)
    task = {"task_id": f"oos8:{seed}:{tid}:{role}", "domain": "sequential", "tier": 4,
            "out_type": "int", "train": tr, "adv": te[:1], "test": va,
            "hidden_eval": hi_, "motif": role, "shape": "shift" if shift else "inrange",
            "role": role}
    if any(O._matches_visible(f, task) for f in O.DEPTH1):
        return _task(seed, tid + 2000, role, fn, shift)
    return task


def make_stream(seed, lib_a, lib_b, lib_d, lib_c):
    cbr = dict(P5.make_composites(lib_a, lib_b))
    c11, c22 = cbr["C11"], cbr["C22"]
    f11 = S._unary_for([c11])[c11]
    f22 = S._unary_for([c22])[c22]
    d1 = S._unary_for([lib_d[0]])[lib_d[0]]
    a1 = S._unary_for([lib_a[0]])[lib_a[0]]
    u = ("diff1", "sort_asc")
    out = []
    for i, role in enumerate(ROLES):
        if role == "X_ctrl":
            out.append(_task(seed, i, role, lambda x, c=f11, d=d1: O.ATOMS["sum"](d(c(x))), False))
        elif role == "X_shift":
            t = _task(seed, i, role, lambda x, c=f11, d=d1: O.ATOMS["sum"](d(c(x))), True)
            if O.synth(t, S._unary_for(lib_c), [0])[1]:
                t = _task(seed, i + 3000, role, lambda x, c=f11, d=d1: O.ATOMS["sum"](d(c(x))), True)
            out.append(t)
        elif role == "C_shift":
            w = O.UNARY["win3_sum"]
            fn = lambda x, c=f11, u=w: O.ATOMS["sum"](u(c(x)))
            t = _task(seed, i, role, fn, True)
            if O.synth(t, S._unary_for(lib_c), [0])[1]:
                t = _task(seed, i + 3000, role, fn, True)
            out.append(t)
        elif role == "P1":
            fn = lambda x, c=f11: O.ATOMS["sum"](c(x)) if len(x) % 2 == 0 else O.ATOMS["sum"](x)
            out.append(_task(seed, i, role, fn, False))
        elif role == "P2":
            fn = lambda x, c=f22: O.ATOMS["sum"](c(x)) if len(x) % 2 == 0 else O.ATOMS["sum"](x)
            out.append(_task(seed, i, role, fn, False))
        elif role == "D1_shift":
            out.append(_task(seed, i, role, lambda x, d=d1: O.ATOMS["sum"](d(x)), True))
        elif role == "U_shift":
            out.append(_task(seed, i, role,
                             lambda x: O.ATOMS["sum"](O.UNARY["diff1"](O.UNARY["sort_asc"](x))), True))
        elif role == "bin_shift":
            out.append(_task(seed, i, role,
                             lambda x: O.ATOMS["sum"](x) +
                             O.ATOMS["max"](O.UNARY["sign"](x)), True))
        elif role == "A1_shift":
            out.append(_task(seed, i, role, lambda x, a=a1: O.ATOMS["sum"](a(x)), True))
    return out


def _lib(names):
    return S._unary_for(names) if names else O.UNARY


def eval_task(arm, task, lib_cd):
    ops = [0]
    sub = frozenset()
    if arm == "BASE":
        u = O.UNARY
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
    ld, ds, dc = O.learn_library(
        [P7._mk_motif(s, i, r, P7.MOT_D[r]) for s in P7.DEV_D
         for i, r in enumerate(("D1", "D2"))])
    lib_cd = lib_c + ld
    print("A", la, "B", lb, "C", comps, "D", ld, "D solved", ds, flush=True)

    beacon = get_drand_beacon()
    bb = bytes.fromhex(beacon["randomness"])
    seeds, i = [], 0
    while len(seeds) < N_HELD:
        s = int.from_bytes(hashlib.sha256(bb + b"|oos8|" + i.to_bytes(4, "big")).digest()[:4],
                           "big") % 90000 + 91000
        if s not in seeds:
            seeds.append(s)
        i += 1
    streams = {s: make_stream(s, la, lb, ld, lib_c) for s in seeds}
    (OUT / "OOS8_TASKS.json").write_text(json.dumps(
        {"note": "written by the run itself; per-seed streams in order",
         "streams": {str(s): [{"task_id": t["task_id"], "role": t["role"],
                               "shape": t["shape"], "train": t["train"],
                               "test": t["test"], "hidden_eval": t["hidden_eval"]}
                              for t in st_] for s, st_ in streams.items()}}, indent=0) + "\n")

    pre = {"schema": "cain42.rsi_oos8.preregistration.v1", "status_line": STATUS,
           "organization": "FIRME AI CORPORATION", "study_id": "RSI-OOS-8",
           "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "question": "Does learned composition survive out-of-range inputs, and does the "
                       "gate refuse to force a composite that explains only one regime?",
           "libraries": {"A": la, "B": lb, "C": comps, "D": ld},
           "roles": ROLES,
           "shift": {"train_lengths": [20, 40], "hidden_lengths": [45, 60],
                     "values": [-100, 100], "in_range_lengths": [6, 14],
                     "in_range_values": [-20, 20]},
           "partial": {"regime": "len(x) even -> composite, odd -> sum(x)"},
           "targets": {"held": seeds, "per_seed": len(ROLES)},
           "gate": {"proposal_examples": 3, "validation_examples": 10},
           "arms": ["BASE", "LIB_CD", "GATE_CD"],
           "hypotheses": {
               "S1": "shifted cross: LIB_CD>=0.90, BASE<=0.10",
               "S2": "GATE shifted cross>=0.90 and GATE ops<=0.60*BASE there",
               "S3": "LIB_CD shifted cross >= LIB_CD in-range control - 0.10",
               "P1": "partial: LIB_CD<=0.10",
               "P2": "GATE disengages on >=0.80 of partial tasks",
               "P3": "GATE partial ops <=1.10*BASE on partial tasks",
               "P4": "accepted-but-hidden-wrong rate <=0.02",
           },
           "decision": "SHIFT_COMPOSITION_SUPPORTED iff S1,S2,S3,P1,P2,P3,P4; PARTIAL iff "
                       "S1,S2,P1,P4; NOT_SUPPORTED otherwise.",
           "compute_limit": "10 seeds x 9 tasks x 3 arms; shifted inputs 2-3x longer; every "
                            "primitive application and gate probe charged.",
           "randomness_beacon": beacon,
           "code_hashes": {f: hashlib.sha256((REPO / f).read_bytes()).hexdigest() for f in (
               "cain/meta_evo_v10/oos8_shift_partial.py",
               "cain/meta_evo_v10/oos7_unseen_pairings.py",
               "cain/meta_evo_v10/oos5_vocabulary_pruning.py",
               "cain/meta_evo_v10/oos4_primitive_promotion.py",
               "cain/meta_evo_v10/oos3_compositional_library.py",
               "cain/meta_evo_v10/oos1_open_synth.py")}}
    pp = OUT / "OOS8_PREREGISTRATION.json"
    pp.write_text(json.dumps(pre, indent=1) + "\n")
    ts_ok, tsa = tsr_stamp(pp)
    pre_sha = hashlib.sha256(pp.read_bytes()).hexdigest()
    print("prereg", pre_sha[:16], "rfc3161", ts_ok, flush=True)

    jobs = [(a, t, lib_cd) for a in ("BASE", "LIB_CD", "GATE_CD")
            for s in seeds for t in streams[s]]
    with mp.get_context("fork").Pool(8, maxtasksperchild=4) as p:
        rows = p.map(_job, jobs, chunksize=1)

    def agg(arm, roles=None):
        rs = [r for r in rows if r["arm"] == arm and (roles is None or r["role"] in roles)]
        return {"solve": st.fmean(r["solve"] for r in rs), "ops": st.fmean(r["ops"] for r in rs),
                "n": len(rs)}

    gate_part = [r for r in rows if r["arm"] == "GATE_CD" and r["role"] in PARTIAL]
    disengage = st.fmean(0.0 if r["subset"] else 1.0 for r in gate_part)
    accepted = sum(1 for r in rows if r["solve"] > 0)
    fp = sum(r["fp"] for r in rows)
    fp_rate = fp / max(1, accepted)
    F = {
        "S1": (agg("LIB_CD", SHIFT_CROSS)["solve"] >= 0.90
               and agg("BASE", SHIFT_CROSS)["solve"] <= 0.10),
        "S2": (agg("GATE_CD", SHIFT_CROSS)["solve"] >= 0.90
               and agg("GATE_CD", SHIFT_CROSS)["ops"] <= 0.60 * agg("BASE", SHIFT_CROSS)["ops"]),
        "S3": (agg("LIB_CD", SHIFT_CROSS)["solve"] >= agg("LIB_CD", {"X_ctrl"})["solve"] - 0.10),
        "P1": agg("LIB_CD", PARTIAL)["solve"] <= 0.10,
        "P2": disengage >= 0.80,
        "P3": agg("GATE_CD", PARTIAL)["ops"] <= 1.10 * agg("BASE", PARTIAL)["ops"],
        "P4": fp_rate <= 0.02,
    }
    verdict = ("SHIFT_COMPOSITION_SUPPORTED" if all(F.values()) else
               "PARTIAL" if all(F[k] for k in ("S1", "S2", "P1", "P4")) else
               "NOT_SUPPORTED")
    out = {"schema": "cain42.rsi_oos8.results.v1", "status_line": STATUS,
           "study_id": pre["study_id"], "prereg_sha256": pre_sha,
           "rfc3161_verified": ts_ok, "rfc3161_tsa": tsa, "held_seeds": seeds,
           "libraries": pre["libraries"], "stats": {a: agg(a) for a in pre["arms"]},
           "contrasts": {"shift_cross": {a: agg(a, SHIFT_CROSS) for a in pre["arms"]},
                         "inrange_ctrl": {a: agg(a, {"X_ctrl"}) for a in pre["arms"]},
                         "partial": {a: agg(a, PARTIAL) for a in pre["arms"]},
                         "shift_controls": {a: agg(a, {"D1_shift", "U_shift", "bin_shift", "A1_shift"})
                                            for a in pre["arms"]}},
           "disengage_partial": disengage,
           "fp": {"accepted": accepted, "wrong": fp, "rate": fp_rate},
           "flags": F, "verdict": verdict,
           "external_replications": 0, "raw_rows": rows}
    (OUT / "OOS8_RESULTS.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({"contrasts": out["contrasts"], "disengage": disengage,
                      "flags": F, "verdict": verdict, "fp": out["fp"]}, indent=1))


if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "pilot":
    la, _, _ = O.learn_library(S.make_dev(S.DEV_A, "A"))
    lb, _, _ = O.learn_library(S.make_dev(S.DEV_B, "B"))
    comps = P5.make_composites(la, lb)
    lib_c = list(la) + list(lb) + [c for _, c in comps]
    ld, _, _ = O.learn_library(
        [P7._mk_motif(s, i, r, P7.MOT_D[r]) for s in (16001, 16002, 16003)
         for i, r in enumerate(("D1", "D2"))])
    lib_cd = lib_c + ld
    streams = {s: make_stream(s, la, lb, ld, lib_c) for s in (9801, 9802)}
    rows = [_job((a, t, lib_cd)) for a in ("BASE", "LIB_CD", "GATE_CD")
            for s in streams for t in streams[s]]
    for a in ("BASE", "LIB_CD", "GATE_CD"):
        for nm, roles in (("shift", SHIFT_CROSS), ("ctrl", {"X_ctrl"}),
                          ("part", PARTIAL), ("shiftctl", {"D1_shift", "U_shift", "bin_shift", "A1_shift"})):
            rs = [r for r in rows if r["arm"] == a and r["role"] in roles]
            print(a, nm, round(st.fmean(r["solve"] for r in rs), 3),
                  round(st.fmean(r["ops"] for r in rs), 0))
    print("disengage", st.fmean(0.0 if r["subset"] else 1.0 for r in rows
                                if r["arm"] == "GATE_CD" and r["role"] in PARTIAL))
elif __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "run":
    main()
