"""RSI-OOS-10 — iterated promotion: primitives from primitives from primitives.

OOS-4 promoted a discovered composition B∘A into a primitive C and reached depth 5/8. The
open recursion is whether promotion itself iterates: can the depth-8 composition C2∘C1 be
promoted into a new primitive E, and does the mechanism stay sound and useful at the third
generation?

Pipeline:
  gen 0  base unaries
  gen 1  libraries A, B (2-stage motifs) learned from disjoint dev sets
  gen 2  C11 = B1∘A1, C22 = B2∘A2 (4 stages), promoted from composition dev tasks
  gen 3  E = C22∘C11 (8 stages), promoted from depth-8 dev tasks solved with C

Held roles per seed (8):
  C5    A(u(C11(x)))            depth 5   (needs C)
  CC8   A(C22(C11(x)))          depth 8   (needs both C)
  E9    A(u(E(x)))              depth 9   (needs E)
  EE16  A(E(E(x)))              depth 16  (composition of E with itself)
  D1, A1, U, bin                controls / unrepresented

Arms: BASE, LIB_C (A+B+C), LIB_CE (A+B+C+E), GATE_CE (13-of-14 subset gate).

Hypotheses (frozen after dev, before held seeds):
  R1 E tasks: LIB_CE>=0.90, LIB_C<=0.10
  R2 controls (C5,CC8,A1,D1): LIB_CE>=0.95
  R3 GATE E tasks>=0.90 and GATE overall ops<=0.75*BASE
  R4 GATE overall solve>=LIB_CE-0.02 and GATE ops<=1.10*LIB_CE
  R5 accepted-but-hidden-wrong rate<=0.02
Decision: ITERATED_PROMOTION_SUPPORTED iff R1..R5; PARTIAL iff R1,R2,R5;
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
from collections import Counter

REPO = pathlib.Path("/root/cain-studio-platform")
sys.path.insert(0, str(REPO))

from cain.meta_evo_v3.phase4_rsi_so2 import get_drand_beacon, tsr_stamp  # noqa: E402
from cain.meta_evo_v10 import oos1_open_synth as O  # noqa: E402
from cain.meta_evo_v10 import oos3_compositional_library as S  # noqa: E402
from cain.meta_evo_v10 import oos4_primitive_promotion as P4  # noqa: E402
from cain.meta_evo_v10 import oos5_vocabulary_pruning as P5  # noqa: E402

OUT = REPO / "CAIN42_RSI_OOS10_ITERATED_PROMOTION_2026-12-13"
STATUS = "AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"
DEV_CC = (17001, 17002, 17003, 17004, 17005, 17006)
N_HELD = 10
ROLES = ["C5", "CC8", "E9", "EE16", "D1", "A1", "U", "bin"]
E_ROLES = {"E9", "EE16"}
CTRL = {"C5", "CC8", "D1", "A1"}


def _mk_deep(seed, tid, role, stages, atom="sum"):
    """A(chain(x)) where stages is a list of base unary names (innermost first)."""
    rng = random.Random(f"oos10|{seed}|{tid}|{role}")
    fs = [O.UNARY[n] for n in stages]
    an = atom if atom in O.ATOMS else "sum"
    fn = lambda x, a=O.ATOMS[an], fs=tuple(fs): a(_apply(fs, x))
    conv = lambda xs: [(x, O.ev(fn, x)) for x in xs]
    tr = conv(O._gen_lists(rng, 10))
    va = conv(O._gen_lists(rng, 3))
    te = conv(O._gen_lists(rng, 3))
    hi = conv(O._gen_lists(rng, 5, lo=15, hi=20))
    if len({y for _, y in hi}) < 2:
        return _mk_deep(seed, tid + 1000, role, stages, atom)
    task = {"task_id": f"oos10:{seed}:{tid}:{role}", "domain": "sequential", "tier": 4,
            "out_type": "int", "train": tr, "adv": te[:1], "test": va,
            "hidden_eval": hi, "motif": role, "shape": "deep", "role": role}
    if any(O._matches_visible(f, task) for f in O.DEPTH1):
        return _mk_deep(seed, tid + 2000, role, stages, atom)
    return task


def _apply(fs, x):
    v = x
    for f in fs:
        v = f(v)
    return v


def _mk_e(seed, tid, role, e_chain, lib_c):
    if role == "E9":
        rng = random.Random(f"oos10|{seed}|{tid}|{role}")
        w = rng.choice(list(O.UNARY))
        stages = e_chain.split("+") + [w]
    else:  # EE16
        stages = e_chain.split("+") + e_chain.split("+")
    t = _mk_deep(seed, tid, role, stages)
    if O.synth(t, S._unary_for(lib_c), [0])[1]:
        return _mk_e(seed, tid + 3000, role, e_chain, lib_c)
    return t


def make_stream(seed, la, lb, comps, e_chain, lib_c):
    cbr = dict(comps)
    c11, c22 = cbr["C11"], cbr["C22"]
    out = []
    for i, role in enumerate(ROLES):
        if role == "C5":
            out.append(P5._mk_c(seed, i, role, c11, la, lb))
        elif role == "CC8":
            t = _mk_deep(seed, i, role, c22.split("+") + c11.split("+"))
            out.append(t)
        elif role in E_ROLES:
            out.append(_mk_e(seed, i, role, e_chain, lib_c))
        elif role == "D1":
            out.append(_mk_deep(seed, i, role, ["diff1", "square"]))
        else:
            out.append(S._mk(seed, i, role))
    return out


def gate10(task, lib):
    """13-of-14 propose-and-validate gate, including self-pairs L2 == L1."""
    ops = 0
    prop = task["train"][:3]
    val = task["train"][3:13]
    fns = {n: S._unary_for([n])[n] for n in lib}

    def check(f):
        return (all(O.ev(f, x) == y for x, y in prop)
                and all(O.ev(f, x) == y for x, y in val))

    for L in lib:
        for an in O.ATOMS:
            ops += len(prop)
            if check(lambda x, a=O.ATOMS[an], l=fns[L]: a(l(x))):
                return frozenset([L]), ops
        for un in O.UNARY:
            for an in O.ATOMS:
                ops += len(prop)
                if check(lambda x, a=O.ATOMS[an], l=fns[L], u=O.UNARY[un]: a(u(l(x)))):
                    return frozenset([L]), ops
    for L1, L2 in itertools.product(lib, repeat=2):
        for an in O.ATOMS:
            ops += len(prop)
            if check(lambda x, a=O.ATOMS[an], l1=fns[L1], l2=fns[L2]: a(l2(l1(x)))):
                return frozenset([L1, L2]), ops
    return frozenset(), ops


def _lib(names):
    return S._unary_for(names) if names else O.UNARY


def eval_task(arm, task, lib_c, lib_ce):
    ops = [0]
    sub = frozenset()
    if arm == "BASE":
        u = O.UNARY
    elif arm == "LIB_C":
        u = _lib(lib_c)
    elif arm == "LIB_CE":
        u = _lib(lib_ce)
    elif arm == "GATE_CE":
        sub, go = gate10(task, lib_ce)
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
    # promote E = C22.C11 from depth-8 dev tasks solved with C
    cbr = dict(comps)
    cnt = Counter()
    for s in DEV_CC:
        t = _mk_deep(s, 0, "CC8", cbr["C22"].split("+") + cbr["C11"].split("+"))
        ops = [0]
        name, acc, _ = O.synth(t, S._unary_for(lib_c), ops)
        if acc and name and "+" in name:
            inner = name[name.index("(") + 1:-1]
            if len(inner.split("+")) >= 8:
                cnt[inner] += 1
    e_chain = cnt.most_common(1)[0][0] if cnt else ""
    lib_ce = lib_c + ([e_chain] if e_chain else [])
    print("A", la, "B", lb, "C", comps, "E", e_chain, "counts", dict(cnt), flush=True)

    beacon = get_drand_beacon()
    bb = bytes.fromhex(beacon["randomness"])
    seeds, i = [], 0
    while len(seeds) < N_HELD:
        s = int.from_bytes(hashlib.sha256(bb + b"|oos10|" + i.to_bytes(4, "big")).digest()[:4],
                           "big") % 90000 + 101000
        if s not in seeds:
            seeds.append(s)
        i += 1
    streams = {s: make_stream(s, la, lb, comps, e_chain, lib_c) for s in seeds}
    (OUT / "OOS10_TASKS.json").write_text(json.dumps(
        {"note": "written by the run itself; per-seed streams in order",
         "streams": {str(s): [{"task_id": t["task_id"], "role": t["role"],
                               "shape": t["shape"], "train": t["train"],
                               "test": t["test"], "hidden_eval": t["hidden_eval"]}
                              for t in st_] for s, st_ in streams.items()}}, indent=0) + "\n")

    pre = {"schema": "cain42.rsi_oos10.preregistration.v1", "status_line": STATUS,
           "organization": "FIRME AI CORPORATION", "study_id": "RSI-OOS-10",
           "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "question": "Does promotion iterate: can a promoted composition itself be promoted "
                       "into a third-generation primitive that reaches depth 9-16?",
           "libraries": {"A": la, "B": lb, "C": comps, "E": e_chain,
                         "E_promotion_counts": dict(cnt)},
           "roles": ROLES, "e_roles": sorted(E_ROLES), "controls": sorted(CTRL),
           "targets": {"dev_cc": list(DEV_CC), "held": seeds, "per_seed": len(ROLES)},
           "gate": {"proposal_examples": 3, "validation_examples": 10,
                    "pairs": "ordered, including L2 == L1"},
           "arms": ["BASE", "LIB_C", "LIB_CE", "GATE_CE"],
           "hypotheses": {
               "R1": "E tasks: LIB_CE>=0.90, LIB_C<=0.10",
               "R2": "controls: LIB_CE>=0.95",
               "R3": "GATE E tasks>=0.90 and GATE overall ops<=0.75*BASE",
               "R4": "GATE solve>=LIB_CE-0.02 and GATE ops<=1.10*LIB_CE",
               "R5": "accepted-but-hidden-wrong rate<=0.02",
           },
           "decision": "ITERATED_PROMOTION_SUPPORTED iff R1..R5; PARTIAL iff R1,R2,R5; "
                       "NOT_SUPPORTED otherwise.",
           "compute_limit": "10 seeds x 8 tasks x 4 arms; construction filters charged "
                            "separately; every primitive application and gate probe charged.",
           "randomness_beacon": beacon,
           "code_hashes": {f: hashlib.sha256((REPO / f).read_bytes()).hexdigest() for f in (
               "cain/meta_evo_v10/oos10_iterated_promotion.py",
               "cain/meta_evo_v10/oos5_vocabulary_pruning.py",
               "cain/meta_evo_v10/oos4_primitive_promotion.py",
               "cain/meta_evo_v10/oos3_compositional_library.py",
               "cain/meta_evo_v10/oos1_open_synth.py")}}
    pp = OUT / "OOS10_PREREGISTRATION.json"
    pp.write_text(json.dumps(pre, indent=1) + "\n")
    ts_ok, tsa = tsr_stamp(pp)
    pre_sha = hashlib.sha256(pp.read_bytes()).hexdigest()
    print("prereg", pre_sha[:16], "rfc3161", ts_ok, flush=True)

    jobs = [(a, t, lib_c, lib_ce) for a in ("BASE", "LIB_C", "LIB_CE", "GATE_CE")
            for s in seeds for t in streams[s]]
    with mp.get_context("fork").Pool(8, maxtasksperchild=4) as p:
        rows = p.map(_job, jobs, chunksize=1)

    def agg(arm, roles=None):
        rs = [r for r in rows if r["arm"] == arm and (roles is None or r["role"] in roles)]
        return {"solve": st.fmean(r["solve"] for r in rs), "ops": st.fmean(r["ops"] for r in rs),
                "n": len(rs)}

    accepted = sum(1 for r in rows if r["solve"] > 0)
    fp = sum(r["fp"] for r in rows)
    fp_rate = fp / max(1, accepted)
    F = {
        "R1": agg("LIB_CE", E_ROLES)["solve"] >= 0.90 and agg("LIB_C", E_ROLES)["solve"] <= 0.10,
        "R2": agg("LIB_CE", CTRL)["solve"] >= 0.95,
        "R3": (agg("GATE_CE", E_ROLES)["solve"] >= 0.90
               and agg("GATE_CE")["ops"] <= 0.75 * agg("BASE")["ops"]),
        "R4": (agg("GATE_CE")["solve"] >= agg("LIB_CE")["solve"] - 0.02
               and agg("GATE_CE")["ops"] <= 1.10 * agg("LIB_CE")["ops"]),
        "R5": fp_rate <= 0.02,
    }
    verdict = ("ITERATED_PROMOTION_SUPPORTED" if all(F.values()) else
               "PARTIAL" if all(F[k] for k in ("R1", "R2", "R5")) else "NOT_SUPPORTED")
    out = {"schema": "cain42.rsi_oos10.results.v1", "status_line": STATUS,
           "study_id": pre["study_id"], "prereg_sha256": pre_sha,
           "rfc3161_verified": ts_ok, "rfc3161_tsa": tsa, "held_seeds": seeds,
           "libraries": pre["libraries"], "stats": {a: agg(a) for a in pre["arms"]},
           "contrasts": {"e": {a: agg(a, E_ROLES) for a in pre["arms"]},
                         "controls": {a: agg(a, CTRL) for a in pre["arms"]}},
           "fp": {"accepted": accepted, "wrong": fp, "rate": fp_rate},
           "flags": F, "verdict": verdict,
           "external_replications": 0, "raw_rows": rows}
    (OUT / "OOS10_RESULTS.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({"stats": out["stats"], "contrasts": out["contrasts"], "flags": F,
                      "verdict": verdict, "fp": out["fp"]}, indent=1))


if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "pilot":
    la, _, _ = O.learn_library(S.make_dev(S.DEV_A, "A"))
    lb, _, _ = O.learn_library(S.make_dev(S.DEV_B, "B"))
    comps = P5.make_composites(la, lb)
    lib_c = list(la) + list(lb) + [c for _, c in comps]
    cbr = dict(comps)
    cnt = Counter()
    for s in (17001, 17002, 17003):
        t = _mk_deep(s, 0, "CC8", cbr["C22"].split("+") + cbr["C11"].split("+"))
        name, acc, _ = O.synth(t, S._unary_for(lib_c), [0])
        if acc and name and "+" in name:
            inner = name[name.index("(") + 1:-1]
            if len(inner.split("+")) >= 8:
                cnt[inner] += 1
    e_chain = cnt.most_common(1)[0][0] if cnt else ""
    lib_ce = lib_c + ([e_chain] if e_chain else [])
    print("C", comps, "E", e_chain, "counts", dict(cnt))
    streams = {s: make_stream(s, la, lb, comps, e_chain, lib_c) for s in (9901, 9902)}
    rows = [_job((a, t, lib_c, lib_ce)) for a in ("BASE", "LIB_C", "LIB_CE", "GATE_CE")
            for s in streams for t in streams[s]]
    for a in ("BASE", "LIB_C", "LIB_CE", "GATE_CE"):
        for nm, roles in (("E", E_ROLES), ("ctrl", CTRL)):
            rs = [r for r in rows if r["arm"] == a and r["role"] in roles]
            print(a, nm, round(st.fmean(r["solve"] for r in rs), 3),
                  round(st.fmean(r["ops"] for r in rs), 0))
elif __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "run":
    main()
