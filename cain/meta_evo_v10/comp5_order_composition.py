"""RSI-COMP-5 — composition order: is a promoted primitive usable inside a new chain?

OOS-10 promoted E (an 8-stage chain) and solved A(u(E(x))) — the promoted primitive applied
first, a base unary after it. Its gate has a branch for exactly that order (`a(u(L(x)))`) and a
pair branch for two library entries (`a(L2(L1(x)))`), but **no branch for `a(L(u(x)))`** — the
promoted primitive applied *after* a new base unary. The full synthesis arm can build both orders
(chains of length <= 2 over base unaries + the library).

This study asks whether that asymmetry is real and whether it costs capability:

  EO  A(w(E(x)))   promoted primitive inside, new base unary outside   (gate branch exists)
  EI  A(E(w(x)))   new base unary inside, promoted primitive outside   (gate branch missing)

w is a base unary drawn per task. Both tasks are depth 9 and are filtered so LIB_C cannot solve
them; only a mechanism that composes E with w in the required order can.

Arms: BASE, LIB_C, LIB_CE, GATE_CE (OOS-10 gate), GATE_FIX (same gate + one fallback branch
`a(L(u(x)))` after the existing branches; no other change). Controls: CC8 (depth 8), D1 (depth 2),
A1 (depth 2).

Preregistered (after the design pilot, before held seeds):
  S1 REPRESENTATION  EI: LIB_CE >= 0.90, LIB_C <= 0.10, BASE <= 0.05
  S2 ASYMMETRY       EO: GATE_CE >= 0.90 and EI: GATE_CE <= 0.10
  S3 REPAIR          EI: GATE_FIX >= 0.90, EO: GATE_FIX >= 0.90, GATE_FIX overall ops <= 0.75*BASE
  S4 NO REGRESSION   GATE_FIX controls >= 0.95; accepted-but-hidden-wrong rate <= 0.02
Decision: ORDER_ASYMMETRY_CONFIRMED_AND_REPAIRED iff S1..S4;
          ASYMMETRY_NOT_CONFIRMED if not S2; REPAIR_FAILED if S2 and not S3.
Every primitive application and gate probe is charged.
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
from cain.meta_evo_v10 import oos5_vocabulary_pruning as P5  # noqa: E402
from cain.meta_evo_v10 import oos10_iterated_promotion as P10  # noqa: E402
from cain.meta_evo_v10.prereg_guard import freeze  # noqa: E402

OUT = REPO / "CAIN42_RSI_COMP5_ORDER_COMPOSITION_2026-12-13"
STATUS = "AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"
STUDY = "RSI-COMP-5-ORDER-COMPOSITION"
ROLES = ["EO", "EI", "CC8", "D1", "A1"]
E_ROLES = {"EO", "EI"}
CTRL = {"CC8", "D1", "A1"}
N_HELD = 10
COST_CAP = 30_000_000


def gate_fix(task, lib):
    """OOS-10's gate plus one fallback at the end: a(L(u(x))). Nothing else changes."""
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
    for L in lib:                      # the single added branch
        for un in O.UNARY:
            for an in O.ATOMS:
                ops += len(prop)
                if check(lambda x, a=O.ATOMS[an], l=fns[L], u=O.UNARY[un]: a(l(u(x)))):
                    return frozenset([L]), ops
    return frozenset(), ops


def _mk_order(seed, tid, role, e_chain, lib_c):
    rng = random.Random(f"comp5|{seed}|{tid}|{role}")
    w = rng.choice(list(O.UNARY))
    stages = (e_chain.split("+") + [w]) if role == "EO" else ([w] + e_chain.split("+"))
    t = P10._mk_deep(seed, tid, role, stages)
    if O.synth(t, S._unary_for(lib_c), [0])[1]:
        return _mk_order(seed, tid + 3000, role, e_chain, lib_c)
    t["chain"] = stages
    t["w"] = w
    t["role"] = role
    return t


def _mk_ctrl(seed, tid, role, comps):
    if role == "CC8":
        c = dict(comps)
        stages = c["C22"].split("+") + c["C11"].split("+")
    elif role == "D1":
        stages = ["diff1", "square"]
    elif role == "A1":
        stages = ["diff1", "win3_sum"]
    else:
        raise ValueError(role)
    t = P10._mk_deep(seed, tid, role, stages)
    t["chain"] = stages
    t["role"] = role
    return t


def make_stream(seed, e_chain, lib_c, comps):
    out = []
    for i, role in enumerate(ROLES):
        if role in E_ROLES:
            out.append(_mk_order(seed, i, role, e_chain, lib_c))
        else:
            out.append(_mk_ctrl(seed, i, role, comps))
    return out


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
        sub, go = P10.gate10(task, lib_ce)
        ops[0] += go
        u = _lib(list(sub)) if sub else O.UNARY
    elif arm == "GATE_FIX":
        sub, go = gate_fix(task, lib_ce)
        ops[0] += go
        u = _lib(list(sub)) if sub else O.UNARY
    else:
        raise ValueError(arm)
    name, acc, fp = O.synth(task, u, ops)
    return {"arm": arm, "task": task["task_id"], "role": task["role"],
            "solve": 1.0 if acc else 0.0, "ops": ops[0], "fp": fp,
            "program": name, "subset": sorted(sub)}


def _job(args):
    return eval_task(*args)


def main():
    OUT.mkdir(exist_ok=True)
    mode = sys.argv[1]
    la, _, _ = O.learn_library(S.make_dev(S.DEV_A, "A"))
    lb, _, _ = O.learn_library(S.make_dev(S.DEV_B, "B"))
    comps = P5.make_composites(la, lb)
    lib_c = list(la) + list(lb) + [c for _, c in comps]
    cbr = dict(comps)
    cnt = Counter()
    for s in P10.DEV_CC:
        t = P10._mk_deep(s, 0, "CC8", cbr["C22"].split("+") + cbr["C11"].split("+"))
        name, acc, _ = O.synth(t, S._unary_for(lib_c), [0])
        if acc and name and "+" in name:
            inner = name[name.index("(") + 1:-1]
            if len(inner.split("+")) >= 8:
                cnt[inner] += 1
    e_chain = cnt.most_common(1)[0][0] if cnt else ""
    lib_ce = lib_c + ([e_chain] if e_chain else [])
    assert e_chain, "no E promoted"
    print("E", e_chain, "counts", dict(cnt), flush=True)

    beacon = get_drand_beacon()
    bb = bytes.fromhex(beacon["randomness"])
    seeds, i = [], 0
    while len(seeds) < N_HELD:
        s = int.from_bytes(hashlib.sha256(bb + b"|comp5|" + i.to_bytes(4, "big")).digest()[:4],
                           "big") % 90000 + 181000
        if s not in seeds:
            seeds.append(s)
        i += 1
    streams = {s: make_stream(s, e_chain, lib_c, comps) for s in seeds}

    if mode == "pilot":
        rows = [_job((a, t, lib_c, lib_ce)) for a in
                ("BASE", "LIB_C", "LIB_CE", "GATE_CE", "GATE_FIX")
                for s in seeds[:2] for t in streams[s]]
        out = {}
        for a in ("BASE", "LIB_C", "LIB_CE", "GATE_CE", "GATE_FIX"):
            out[a] = {}
            for role in ROLES:
                rs = [r for r in rows if r["arm"] == a and r["role"] == role]
                out[a][role] = {"solve": st.fmean(r["solve"] for r in rs),
                                "ops": st.fmean(r["ops"] for r in rs)}
        (OUT / "PILOT.json").write_text(json.dumps(out, indent=1) + "\n")
        print(json.dumps(out, indent=1))
        ok = (out["LIB_CE"]["EI"]["solve"] >= 0.9 and out["GATE_CE"]["EI"]["solve"] <= 0.1
              and out["GATE_FIX"]["EI"]["solve"] >= 0.9 and out["GATE_CE"]["EO"]["solve"] >= 0.9)
        print("PILOT", "PASS" if ok else "FAIL")
        if not ok:
            (OUT / "PILOT_FAILED_NOT_REGISTERED.json").write_text(json.dumps(out, indent=1) + "\n")
        return

    pre = {"schema": "cain42.rsi_comp5.preregistration.v1", "status_line": STATUS,
           "organization": "FIRME AI CORPORATION", "study_id": STUDY,
           "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "question": "Is a promoted primitive a composable unit in both orders, or is the "
                       "OOS-10 gate restricted to A(u(E(x))) and blind to A(E(u(x)))?",
           "libraries": {"A": la, "B": lb, "C": comps, "E": e_chain,
                         "E_promotion_counts": dict(cnt)},
           "roles": ROLES, "e_roles": sorted(E_ROLES), "controls": sorted(CTRL),
           "held_seeds": seeds, "per_seed": len(ROLES),
           "arms": ["BASE", "LIB_C", "LIB_CE", "GATE_CE", "GATE_FIX"],
           "gate_fix": "OOS-10 gate plus one final fallback branch a(L(u(x))); no other change",
           "hypotheses": {
               "S1": "EI: LIB_CE>=0.90, LIB_C<=0.10, BASE<=0.05",
               "S2": "EO: GATE_CE>=0.90 and EI: GATE_CE<=0.10",
               "S3": "EI: GATE_FIX>=0.90, EO: GATE_FIX>=0.90, GATE_FIX overall ops<=0.75*BASE",
               "S4": "GATE_FIX controls>=0.95, accepted-hidden-wrong<=0.02",
           },
           "predictions": {"S1": "supported", "S2": "supported", "S3": "supported",
                           "S4": "supported"},
           "decision": "ORDER_ASYMMETRY_CONFIRMED_AND_REPAIRED iff S1..S4; "
                       "ASYMMETRY_NOT_CONFIRMED if not S2; REPAIR_FAILED if S2 and not S3",
           "cost_cap": COST_CAP, "external_replications": 0, "model_calls": 0,
           "randomness_beacon": beacon,
           "pilot": json.loads((OUT / "PILOT.json").read_text()),
           "code_hashes": {f: hashlib.sha256((REPO / f).read_bytes()).hexdigest() for f in (
               "cain/meta_evo_v10/comp5_order_composition.py",
               "cain/meta_evo_v10/oos10_iterated_promotion.py",
               "cain/meta_evo_v10/oos1_open_synth.py",
               "cain/meta_evo_v10/oos3_compositional_library.py",
               "cain/meta_evo_v10/prereg_guard.py")}}
    pp = freeze(OUT / "COMP5_PREREGISTRATION.json", pre)
    ts_ok, tsa = tsr_stamp(pp)
    sha = hashlib.sha256(pp.read_bytes()).hexdigest()
    print("prereg", sha[:16], "rfc3161", ts_ok, flush=True)

    (OUT / "COMP5_TASKS.json").write_text(json.dumps(
        {"streams": {str(s): [{"task_id": t["task_id"], "role": t["role"],
                               "chain": t["chain"], "train": t["train"],
                               "test": t["test"], "hidden_eval": t["hidden_eval"]}
                              for t in streams[s]] for s in seeds},
         "libraries": pre["libraries"]}, indent=1) + "\n")

    jobs = [(a, t, lib_c, lib_ce) for a in pre["arms"] for s in seeds for t in streams[s]]
    with mp.get_context("fork").Pool(8, maxtasksperchild=4) as p:
        rows = p.map(_job, jobs, chunksize=1)

    def agg(arm, roles=None):
        rs = [r for r in rows if r["arm"] == arm and (roles is None or r["role"] in roles)]
        return {"solve": st.fmean(r["solve"] for r in rs), "ops": st.fmean(r["ops"] for r in rs),
                "n": len(rs)}

    accepted = sum(1 for r in rows if r["solve"] > 0)
    fp = sum(r["fp"] for r in rows)
    fp_rate = fp / max(1, accepted)
    S1 = (agg("LIB_CE", E_ROLES)["solve"] >= 0.90
          and agg("LIB_C", E_ROLES)["solve"] <= 0.10
          and agg("BASE", E_ROLES)["solve"] <= 0.05)
    # S2 uses the EO/EI split of GATE_CE
    gate_eo = [r for r in rows if r["arm"] == "GATE_CE" and r["role"] == "EO"]
    gate_ei = [r for r in rows if r["arm"] == "GATE_CE" and r["role"] == "EI"]
    S2 = (st.fmean(r["solve"] for r in gate_eo) >= 0.90
          and st.fmean(r["solve"] for r in gate_ei) <= 0.10)
    fix_eo = [r for r in rows if r["arm"] == "GATE_FIX" and r["role"] == "EO"]
    fix_ei = [r for r in rows if r["arm"] == "GATE_FIX" and r["role"] == "EI"]
    S3 = (st.fmean(r["solve"] for r in fix_ei) >= 0.90
          and st.fmean(r["solve"] for r in fix_eo) >= 0.90
          and agg("GATE_FIX")["ops"] <= 0.75 * agg("BASE")["ops"])
    S4 = agg("GATE_FIX", CTRL)["solve"] >= 0.95 and fp_rate <= 0.02
    F = {"S1": bool(S1), "S2": bool(S2), "S3": bool(S3), "S4": bool(S4)}
    verdict = ("ORDER_ASYMMETRY_CONFIRMED_AND_REPAIRED" if all(F.values()) else
               "REPAIR_FAILED" if S2 else "ASYMMETRY_NOT_CONFIRMED")
    out = {"schema": "cain42.rsi_comp5.results.v1", "status_line": STATUS,
           "study_id": STUDY, "prereg_sha256": sha, "rfc3161_verified": ts_ok,
           "rfc3161_tsa": tsa, "held_seeds": seeds, "libraries": pre["libraries"],
           "stats": {a: agg(a) for a in pre["arms"]},
           "by_role": {a: {r: agg(a, {r}) for r in ROLES} for a in pre["arms"]},
           "fp": {"accepted": accepted, "wrong": fp, "rate": fp_rate},
           "flags": F, "verdict": verdict, "ops_total": sum(r["ops"] for r in rows),
           "external_replications": 0, "raw_rows": rows}
    (OUT / "COMP5_RESULTS.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({"stats": out["stats"], "by_role": out["by_role"], "flags": F,
                      "verdict": verdict, "fp": out["fp"]}, indent=1))


if __name__ == "__main__" and len(sys.argv) > 1:
    main()
