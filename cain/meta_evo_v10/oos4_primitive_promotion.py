"""RSI-OOS-4 — primitives from primitives: reify a discovered composition, then search deeper.

OOS-3 showed two independently learned libraries compose zero-shot (B(A(x)) 32/32) and a
propose-and-validate gate selects the right subset. The next recursion is to make the SYSTEM'S
OWN DISCOVERY a primitive: after solving composition tasks, promote the discovered chain
B∘A into the library as a new primitive C, then ask whether the successor reaches programs
that were previously out of reach, without losing what it had.

Design
------
Families and libraries as OOS-3 (disjoint dev sets):
  A: win3_sum.diff1, square.prefix_sum
  B: mod3.prefix_sum, diff1.square
Composition dev tasks (12) are solved with the union; the full inner chain of each winning
program is counted, and the top 2 chains are promoted as composites C1, C2 (4 base stages
each). This is learned promotion, not a hand-written macro.

Held roles per seed (11):
  A1, A2, B1, B2          need one library
  AB1, AB2                B(A(x))                 (needs both)
  C1D5, C2D5              A(u(C(x)))              (depth 5, only reachable via C)
  CC                      A(C2(C1(x)))            (depth 8, composition of composites)
  U, bin                  unrepresented

Arms:
  BASE      base grammar
  LIB_AB    A + B, always
  LIB_C     A + B + C, always
  GATE_AB   gate over A + B
  GATE_C    gate over A + B + C

Hypotheses (frozen after dev, before held seeds):
  P1 C-depth5: LIB_C >=0.90; LIB_AB <=0.10; BASE <=0.10
  P2 CC (depth 8): LIB_C >=0.90; LIB_AB <=0.10; BASE <=0.10
  P3 gate reaches them: GATE_C C-depth5 >=0.90 and CC >=0.90
  P4 GATE_C overall ops <=0.75 * BASE and solve >= BASE
  P5 non-degradation: on A/B/AB tasks GATE_C ops <=1.10 * GATE_AB and solve >= GATE_AB
  P6 GATE_C selects a composite on >=0.90 of C tasks
  P7 accepted-but-hidden-wrong rate <=0.02
Decision: PRIMITIVES_FROM_PRIMITIVES_SUPPORTED iff P1..P7; PARTIAL iff P1,P2,P4,P7;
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
from collections import Counter, OrderedDict

REPO = pathlib.Path("/root/cain-studio-platform")
sys.path.insert(0, str(REPO))

from cain.meta_evo_v3.phase4_rsi_so2 import get_drand_beacon, tsr_stamp  # noqa: E402
from cain.meta_evo_v10 import oos1_open_synth as O  # noqa: E402
from cain.meta_evo_v10 import oos3_compositional_library as S  # noqa: E402

OUT = REPO / "CAIN42_RSI_OOS4_PRIMITIVE_PROMOTION_2026-12-13"
STATUS = "AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"
DEV_AB = (15001, 15002, 15003, 15004, 15005, 15006)
N_HELD = 16
PREFIX, VALID = 3, 10
ROLES = ["A1", "A2", "B1", "B2", "AB1", "AB2", "C1D5", "C2D5", "CC", "U", "bin"]
C_ROLES = {"C1D5", "C2D5", "CC"}
CONSTRUCT_OPS = [0]
PLAIN = {"A1", "A2", "B1", "B2", "AB1", "AB2"}


def _mk_c(seed, tid, role, comps, lib_a, lib_b):
    rng = random.Random(f"oos4|{seed}|{tid}|{role}")
    c1 = comps[0]
    c2 = comps[1] if len(comps) > 1 else comps[0]
    f1 = S._unary_for([c1])[c1]
    f2 = S._unary_for([c2])[c2]
    if role == "C1D5":
        w = rng.choice(list(O.UNARY))
        an = rng.choice(S.RICH_ATOMS)
        fn = lambda x, a=O.ATOMS[an], u=O.UNARY[w], c=f1: a(u(c(x)))
    elif role == "C2D5":
        w = rng.choice(list(O.UNARY))
        an = rng.choice(S.RICH_ATOMS)
        fn = lambda x, a=O.ATOMS[an], u=O.UNARY[w], c=f2: a(u(c(x)))
    else:  # CC
        an = "sum"
        fn = lambda x, a=O.ATOMS[an], c1=f1, c2=f2: a(c2(c1(x)))
    conv = lambda xs: [(x, O.ev(fn, x)) for x in xs]
    tr = conv(O._gen_lists(rng, 10))
    va = conv(O._gen_lists(rng, 3))
    te = conv(O._gen_lists(rng, 3))
    hi = conv(O._gen_lists(rng, 5, lo=15, hi=20))
    if len({y for _, y in hi}) < 2:
        return _mk_c(seed, tid + 1000, role, comps, lib_a, lib_b)
    task = {"task_id": f"oos4:{seed}:{tid}:{role}", "domain": "sequential", "tier": 4,
            "out_type": "int", "train": tr, "adv": te[:1], "test": va,
            "hidden_eval": hi, "motif": role, "shape": "c", "role": role}
    if any(O._matches_visible(f, task) for f in O.DEPTH1):
        return _mk_c(seed, tid + 3000, role, comps, lib_a, lib_b)
    cops = [0]
    if O.synth(task, S._unary_for(lib_a + lib_b), cops)[1]:
        CONSTRUCT_OPS[0] += cops[0]
        return _mk_c(seed, tid + 5000, role, comps, lib_a, lib_b)  # C must need the composite
    return task


def make_held(seeds, comps, lib_a, lib_b):
    out = []
    for s in seeds:
        for i, r in enumerate(ROLES):
            if r in C_ROLES:
                out.append(_mk_c(s, i, r, comps, lib_a, lib_b))
            else:
                out.append(S._mk(s, i, r))
    return out


def learn_composites(dev_ab, lib_a, lib_b):
    cnt = Counter()
    solved = 0
    for t in dev_ab:
        ops = [0]
        name, acc, fp = O.synth(t, S._unary_for(lib_a + lib_b), ops)
        if acc:
            solved += 1
            if name and "(" in name and "+" in name:
                inner = name[name.index("(") + 1:-1]
                if len(inner.split("+")) >= 4:
                    cnt[inner] += 1
    comps = [c for c, n in cnt.most_common(2)]
    return comps, solved, dict(cnt)


def gate(task, lib):
    """OOS-4 propose-and-validate gate: 3 proposal + 10 validation examples (13 of 14)."""
    ops = 0
    prop = task["train"][:PREFIX]
    val = task["train"][PREFIX:PREFIX + VALID]
    fns = {n: O._seq([O.UNARY[p] for p in n.split("+")]) for n in lib}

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
    for L1, L2 in itertools.permutations(lib, 2):
        for an in O.ATOMS:
            ops += len(prop)
            if check(lambda x, a=O.ATOMS[an], l1=fns[L1], l2=fns[L2]: a(l2(l1(x)))):
                return frozenset([L1, L2]), ops
    return frozenset(), ops


def _lib(names):
    return S._unary_for(names) if names else O.UNARY


def eval_task(arm, task, lib_a, lib_b, comps, gate_map=None):
    ops = [0]
    ab = list(lib_a) + list(lib_b)
    if arm == "BASE":
        u, sub = O.UNARY, frozenset()
    elif arm == "LIB_AB":
        u, sub = _lib(ab), frozenset(ab)
    elif arm == "LIB_C":
        u, sub = _lib(ab + comps), frozenset(ab + comps)
    elif arm == "GATE_AB":
        sub, go = gate(task, ab)
        ops[0] += go
        u = _lib(list(sub)) if sub else O.UNARY
    elif arm == "GATE_C":
        sub, go = gate(task, ab + comps)
        ops[0] += go
        u = _lib(list(sub)) if sub else O.UNARY
    else:
        raise ValueError(arm)
    name, acc, fp = O.synth(task, u, ops)
    return {"arm": arm, "task": task["task_id"], "motif": task["motif"],
            "shape": task["shape"], "role": task["role"],
            "solve": 1.0 if acc else 0.0, "ops": ops[0], "fp": fp, "program": name,
            "subset": sorted(sub) if arm.startswith("GATE") else None}


def _job(args):
    return eval_task(*args)


def summarize(rows):
    out = {}
    for a in sorted({r["arm"] for r in rows}):
        rs = [r for r in rows if r["arm"] == a]
        d = {"solve": st.fmean(r["solve"] for r in rs), "ops": st.fmean(r["ops"] for r in rs),
             "fp": sum(r["fp"] for r in rs),
             "accepted": sum(1 for r in rs if r["solve"] > 0), "n": len(rs)}
        for k in ("c", "ab", "bin"):
            sub = [r["solve"] for r in rs if r["shape"] == k]
            d[k] = st.fmean(sub) if sub else None
        out[a] = d
    return out


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    dev_a, dev_b = S.make_dev(S.DEV_A, "A"), S.make_dev(S.DEV_B, "B")
    lib_a, sa, _ = O.learn_library(dev_a)
    lib_b, sb, _ = O.learn_library(dev_b)
    dev_ab = [S._mk(s, i, "AB1") for s in DEV_AB for i in (0,)] + \
             [S._mk(s, i, "AB2") for s in DEV_AB for i in (0,)]
    comps, dev_solved, comp_counts = learn_composites(dev_ab, lib_a, lib_b)
    print("lib_a", lib_a, "lib_b", lib_b, "| composites", comps, dev_solved, flush=True)

    beacon = get_drand_beacon()
    bb = bytes.fromhex(beacon["randomness"])
    seeds, i = [], 0
    while len(seeds) < N_HELD:
        s = int.from_bytes(hashlib.sha256(bb + b"|oos4|" + i.to_bytes(4, "big")).digest()[:4],
                           "big") % 90000 + 51000
        if s not in seeds:
            seeds.append(s)
        i += 1
    held = make_held(seeds, comps, lib_a, lib_b)
    (OUT / "OOS4_TASKS.json").write_text(json.dumps(
        {"note": "written by the run itself; index aligns with each arm's row order",
         "tasks": [{"task_id": t["task_id"], "motif": t["motif"], "shape": t["shape"],
                    "role": t["role"], "train": t["train"], "test": t["test"],
                    "hidden_eval": t["hidden_eval"]} for t in held]}, indent=0) + "\n")

    pre = {"schema": "cain42.rsi_oos4.preregistration.v1", "status_line": STATUS,
           "organization": "FIRME AI CORPORATION", "study_id": "RSI-OOS-4",
           "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "question": "Can the system reify a discovered composition into a new primitive and "
                       "use it to reach strictly deeper programs without degrading existing "
                       "capabilities?",
           "libraries": {"A": lib_a, "B": lib_b, "composites": comps,
                         "composition_dev_solved": dev_solved, "counts": comp_counts},
           "roles": ROLES,
           "targets": {"dev_ab": list(DEV_AB), "held": seeds, "per_seed": len(ROLES),
                       "hidden_lengths": [15, 20],
                       "constraint": "no depth-1 expression matches train+val"},
           "gate": {"proposal_examples": PREFIX, "validation_examples": VALID,
                    "candidates": "A(L(x)), A(u(L(x))), A(L2(L1(x)))"},
           "arms": ["BASE", "LIB_AB", "LIB_C", "GATE_AB", "GATE_C"],
           "hypotheses": {
               "P1": "C-depth5: LIB_C>=0.90, LIB_AB<=0.10, BASE<=0.10",
               "P2": "CC depth8: LIB_C>=0.90, LIB_AB<=0.10, BASE<=0.10",
               "P3": "GATE_C C-depth5>=0.90 and CC>=0.90",
               "P4": "GATE_C overall ops <=0.75*BASE and solve>=BASE",
               "P5": "A/B/AB tasks: GATE_C ops <=1.10*GATE_AB and solve>=GATE_AB",
               "P6": "GATE_C selects a composite on >=0.90 of C tasks",
               "P7": "accepted-but-hidden-wrong rate <=0.02",
           },
           "decision": "PRIMITIVES_FROM_PRIMITIVES_SUPPORTED iff P1..P7; PARTIAL iff P1,P2,P4,P7; "
                       "NOT_SUPPORTED otherwise.",
           "compute_limit": "dev 6+6+12 tasks; held 16 seeds x 11 tasks x 5 arms; every "
                            "primitive application and gate probe charged. C-task construction "
                            "filter (union search) charged separately as construction_ops.",
           "construction_ops": CONSTRUCT_OPS[0],
           "randomness_beacon": beacon,
           "code_hashes": {f: hashlib.sha256((REPO / f).read_bytes()).hexdigest() for f in (
               "cain/meta_evo_v10/oos4_primitive_promotion.py",
               "cain/meta_evo_v10/oos3_compositional_library.py",
               "cain/meta_evo_v10/oos1_open_synth.py")}}
    pp = OUT / "OOS4_PREREGISTRATION.json"
    pp.write_text(json.dumps(pre, indent=1) + "\n")
    ts_ok, tsa = tsr_stamp(pp)
    pre_sha = hashlib.sha256(pp.read_bytes()).hexdigest()
    print("prereg", pre_sha[:16], "rfc3161", ts_ok, flush=True)

    jobs = [(a, t, lib_a, lib_b, comps, None) for a in
            ("BASE", "LIB_AB", "LIB_C", "GATE_AB", "GATE_C") for t in held]
    with mp.get_context("fork").Pool(8, maxtasksperchild=8) as p:
        rows = p.map(_job, jobs, chunksize=1)
    stats = summarize(rows)

    def sub(arm, roles):
        rs = [r for r in rows if r["arm"] == arm and r["role"] in roles]
        return {"solve": st.fmean(r["solve"] for r in rs), "ops": st.fmean(r["ops"] for r in rs),
                "n": len(rs)}

    accepted = sum(s["accepted"] for s in stats.values())
    fp = sum(s["fp"] for s in stats.values())
    fp_rate = fp / max(1, accepted)
    C5 = {"C1D5", "C2D5"}
    F = {
        "P1": (sub("LIB_C", C5)["solve"] >= 0.90 and sub("LIB_AB", C5)["solve"] <= 0.10
               and sub("BASE", C5)["solve"] <= 0.10),
        "P2": (sub("LIB_C", {"CC"})["solve"] >= 0.90 and sub("LIB_AB", {"CC"})["solve"] <= 0.10
               and sub("BASE", {"CC"})["solve"] <= 0.10),
        "P3": sub("GATE_C", C5)["solve"] >= 0.90 and sub("GATE_C", {"CC"})["solve"] >= 0.90,
        "P4": (stats["GATE_C"]["ops"] <= 0.75 * stats["BASE"]["ops"]
               and stats["GATE_C"]["solve"] >= stats["BASE"]["solve"]),
        "P5": (sub("GATE_C", PLAIN)["ops"] <= 1.10 * sub("GATE_AB", PLAIN)["ops"]
               and sub("GATE_C", PLAIN)["solve"] >= sub("GATE_AB", PLAIN)["solve"]),
        "P6": st.fmean(1.0 if any(c in (r["subset"] or []) for c in comps) else 0.0
                       for r in rows if r["arm"] == "GATE_C" and r["role"] in C_ROLES) >= 0.90,
        "P7": fp_rate <= 0.02,
    }
    verdict = ("PRIMITIVES_FROM_PRIMITIVES_SUPPORTED" if all(F.values()) else
               "PARTIAL" if all(F[k] for k in ("P1", "P2", "P4", "P7")) else
               "NOT_SUPPORTED")
    out = {"schema": "cain42.rsi_oos4.results.v1", "status_line": STATUS,
           "study_id": pre["study_id"], "prereg_sha256": pre_sha,
           "rfc3161_verified": ts_ok, "rfc3161_tsa": tsa, "held_seeds": seeds,
           "libraries": pre["libraries"], "stats": stats,
           "contrasts": {"c5": {a: sub(a, C5) for a in ("LIB_C", "LIB_AB", "BASE", "GATE_C")},
                         "cc": {a: sub(a, {"CC"}) for a in ("LIB_C", "LIB_AB", "BASE", "GATE_C")},
                         "plain": {"gate_c": sub("GATE_C", PLAIN),
                                   "gate_ab": sub("GATE_AB", PLAIN)}},
           "construction_ops": CONSTRUCT_OPS[0],
           "fp": {"accepted": accepted, "wrong": fp, "rate": fp_rate},
           "flags": F, "verdict": verdict,
           "external_replications": 0, "raw_rows": rows}
    (OUT / "OOS4_RESULTS.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({"stats": stats, "contrasts": out["contrasts"], "flags": F,
                      "verdict": verdict, "fp": out["fp"]}, indent=1))


if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "pilot":
    da, db = S.make_dev(S.DEV_A, "A"), S.make_dev(S.DEV_B, "B")
    la, _, _ = O.learn_library(da)
    lb, _, _ = O.learn_library(db)
    dab = [S._mk(s, 0, "AB1") for s in (15001, 15002, 15003)] + \
          [S._mk(s, 0, "AB2") for s in (15001, 15002, 15003)]
    comps, ds, cc = learn_composites(dab, la, lb)
    print("lib", la, lb, "comps", comps, "dev solved", ds, cc)
    held = make_held((9401, 9402), comps, la, lb)
    rows = [_job((a, t, la, lb, comps, None)) for a in
            ("BASE", "LIB_AB", "LIB_C", "GATE_AB", "GATE_C") for t in held]
    print(json.dumps(summarize(rows), indent=1))
    for r in rows:
        if r["arm"] == "GATE_C" and r["role"] in ("C1D5", "C2D5", "CC", "A1", "AB1"):
            print(r["role"], r["solve"], r["ops"], r["subset"], r["program"])
elif __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "run":
    main()
