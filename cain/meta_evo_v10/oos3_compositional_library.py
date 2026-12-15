"""RSI-OOS-3 — zero-shot composition of two independently learned primitive libraries.

Prior line:
  * MULTIPRIM-1 / XCOMP-1: two primitives coexist and are *routed*; each task needs one.
  * OOS-1: one library learned by compression; OOS-2: a gate makes it a conditional win and
    reaches depth-4 as library + one BASE unary.
  * PRIM-10/11: online order adaptation and strategic forgetting (concurrent).
  * OAR-4: 1D->2D->graph modality transfer (concurrent).

Untouched question: are learned abstractions COMPOSABLE? If family A yields primitive LA and a
disjoint family B yields LB, can the system solve a task A(LB(LA(x))) that requires BOTH,
never having seen them together -- and can a gate select the right subset without paying for
the union?

Design
------
Same typed list->int DSL as OOS-1. Two disjoint development families:
  A: A1 = win3_sum.diff1,  A2 = sign.abs_diff1
  B: B1 = mod3.prefix_sum, B2 = negate.sort_asc
Each family's library is learned only from that family's solved dev tasks. U = unseen motif
(parity_mask.sort_asc). Binary tasks are library-irrelevant.

Held roles per seed (8):
  A1, A2            need library A            (depth 3)
  B1, B2            need library B            (depth 3)
  AB1 = B1(A1(x)), AB2 = B2(A2(x))           need BOTH libraries (depth 4)
  U                 unseen motif
  bin               binary

Targets are filtered so no depth-1 expression matches the visible examples; AB targets are
additionally filtered so BASE search cannot express them (chains of length <=2).

Arms:
  BASE       base grammar only
  LIB_A      library A only
  LIB_B      library B only
  LIB_AB     union, always on
  GATE       propose-and-validate subset selector over the union: a candidate A(L(x)),
             A(u(L(x))) or A(L2(L1(x))) must match 3 proposal + 6 validation examples; the
             gate returns the minimal set of libraries that candidate uses
  RAND_SUBSET same gate cost, random subset of the same size (selection-quality control)

Hypotheses (frozen after dev, before held seeds):
  C1 AB-compose solve: LIB_AB >=0.90, LIB_A <=0.10, LIB_B <=0.10, BASE <=0.10
  C2 GATE AB solve >=0.90 and GATE overall ops < LIB_AB overall ops
  C3 GATE A-only ops <=0.60 * BASE and B-only ops <=0.60 * BASE
  C4 GATE unrepresented (U + bin) ops <=1.10 * BASE
  C5 GATE overall ops <=0.85 * BASE and GATE overall solve >= BASE
  C6 GATE overall ops < RAND_SUBSET overall ops
  C7 accepted-but-hidden-wrong rate <=0.02
Decision: COMPOSITIONAL_LIBRARY_SUPPORTED iff C1..C7; PARTIAL iff C1,C3,C5,C7;
NOT_SUPPORTED otherwise. Every primitive application is charged.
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
from collections import OrderedDict

REPO = pathlib.Path("/root/cain-studio-platform")
sys.path.insert(0, str(REPO))

from cain.meta_evo_v3.phase4_rsi_so2 import get_drand_beacon, tsr_stamp  # noqa: E402
from cain.meta_evo_v10 import oos1_open_synth as O  # noqa: E402

OUT = REPO / "CAIN42_RSI_OOS3_COMPOSITIONAL_LIBRARY_2026-12-13"
STATUS = "AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"
DEV_A = (13001, 13002, 13003, 13004, 13005, 13006)
DEV_B = (14001, 14002, 14003, 14004, 14005, 14006)
N_HELD = 16
PREFIX, VALID = 3, 6

MOT_A = {"A1": ("diff1", "win3_sum"), "A2": ("prefix_sum", "square")}
MOT_B = {"B1": ("prefix_sum", "mod3"), "B2": ("square", "diff1")}
MOT_U = {"U": ("sort_asc", "diff1")}
ROLES = ["A1", "A2", "B1", "B2", "AB1", "AB2", "U", "bin"]
RICH_ATOMS = ["sum", "max", "min", "first", "last", "max_abs", "sign_changes", "longest_run"]
DEV_ATOM = {"A1": "sum", "A2": "sum", "B1": "sum", "B2": "first"}
AB_OF = {"AB1": ("B1", "A1"), "AB2": ("B2", "A2")}


def _mk(seed, tid, role, dev=False, _depth=0):
    if _depth > 30:
        raise RuntimeError(f"construction failed for {role} seed {seed}")
    rng = random.Random(f"oos3|{seed}|{tid}|{role}")
    if role == "bin":
        bn = rng.choice(list(O.BIN))
        a1n = rng.choice(O.BIN_ATOMS)
        a2n = rng.choice(O.BIN_ATOMS)
        u = rng.choice(list(O.UNARY))
        fn = lambda x, b=O.BIN[bn], a1=O.ATOMS[a1n], a2=O.ATOMS[a2n], u=O.UNARY[u]: b(a1(x), a2(u(x)))
        meta = {"motif": None, "shape": "bin", "role": role}
    elif role in AB_OF:
        outer, inner = AB_OF[role]
        v1, u1 = MOT_A[inner]
        v2, u2 = MOT_B[outer]
        an = "sum"
        fn = (lambda x, a=O.ATOMS[an], v1=O.UNARY[v1], u1=O.UNARY[u1],
              v2=O.UNARY[v2], u2=O.UNARY[u2]: a(u2(v2(u1(v1(x))))))
        meta = {"motif": f"{outer}+{inner}", "shape": "ab", "role": role}
    else:
        src = MOT_A if role in MOT_A else (MOT_B if role in MOT_B else MOT_U)
        v, u = src[role]
        an = DEV_ATOM.get(role, "sum")
        fn = lambda x, a=O.ATOMS[an], v=O.UNARY[v], u=O.UNARY[u]: a(u(v(x)))
        meta = {"motif": role, "shape": "d3", "role": role}
    conv = lambda xs: [(x, O.ev(fn, x)) for x in xs]
    tr = conv(O._gen_lists(rng, 10))
    va = conv(O._gen_lists(rng, 3))
    te = conv(O._gen_lists(rng, 3))
    hi = conv(O._gen_lists(rng, 5, lo=15, hi=20))
    if len({y for _, y in hi}) < 2:
        return _mk(seed, tid + 1000, role, dev, _depth + 1)
    task = {"task_id": f"oos3:{seed}:{tid}:{role}", "domain": "sequential", "tier": 4,
            "out_type": "int", "train": tr, "adv": te[:1], "test": va,
            "hidden_eval": hi, **meta}
    if any(O._matches_visible(f, task) for f in O.DEPTH1):
        return _mk(seed, tid + 2000, role, dev, _depth + 1)
    if role in AB_OF and O.synth(task, O.UNARY, [0])[1]:
        return _mk(seed, tid + 3000, role, dev, _depth + 1)  # AB targets must be beyond base search
    return task


def make_dev(seeds, family):
    roles = ["A1", "A2"] if family == "A" else ["B1", "B2"]
    return [_mk(s, i, r, dev=True) for s in seeds for i, r in enumerate(roles)]


def make_held(seeds):
    return [_mk(s, i, r) for s in seeds for i, r in enumerate(ROLES)]


def _unary_for(lib):
    u = OrderedDict(O.UNARY)
    for n in lib:
        u[n] = O._seq([O.UNARY[p] for p in n.split("+")])
    return u


def gate(task, lib):
    """Propose-and-validate subset gate. Returns (frozenset subset, charged ops)."""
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


def eval_task(arm, task, lib_a, lib_b, gate_map=None):
    ops = [0]
    if arm == "BASE":
        u, subset = O.UNARY, frozenset()
    elif arm == "LIB_A":
        u, subset = _unary_for(lib_a), frozenset(lib_a)
    elif arm == "LIB_B":
        u, subset = _unary_for(lib_b), frozenset(lib_b)
    elif arm == "LIB_AB":
        u, subset = _unary_for(list(lib_a) + list(lib_b)), frozenset(lib_a) | frozenset(lib_b)
    elif arm == "GATE":
        subset, go = gate(task, list(lib_a) + list(lib_b))
        ops[0] += go
        u = _unary_for(list(subset)) if subset else O.UNARY
    elif arm == "RAND_SUBSET":
        subset, go = gate(task, list(lib_a) + list(lib_b))
        ops[0] += go
        pool = list(lib_a) + list(lib_b)
        rng = random.Random(f"randsub|{task['task_id']}")
        subset = frozenset(rng.sample(pool, len(subset)))
        u = _unary_for(list(subset)) if subset else O.UNARY
    else:
        raise ValueError(arm)
    name, acc, fp = O.synth(task, u, ops)
    return {"arm": arm, "task": task["task_id"], "motif": task["motif"],
            "shape": task["shape"], "role": task["role"],
            "solve": 1.0 if acc else 0.0, "ops": ops[0], "fp": fp, "program": name,
            "subset": sorted(subset) if arm in ("GATE", "RAND_SUBSET") else None}


def _job(args):
    return eval_task(*args)


def summarize(rows):
    out = {}
    for a in sorted({r["arm"] for r in rows}):
        rs = [r for r in rows if r["arm"] == a]
        d = {"solve": st.fmean(r["solve"] for r in rs), "ops": st.fmean(r["ops"] for r in rs),
             "fp": sum(r["fp"] for r in rs),
             "accepted": sum(1 for r in rs if r["solve"] > 0), "n": len(rs)}
        for k in ("d3", "ab", "bin"):
            sub = [r["solve"] for r in rs if r["shape"] == k]
            d[k] = st.fmean(sub) if sub else None
        out[a] = d
    return out


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    dev_a, dev_b = make_dev(DEV_A, "A"), make_dev(DEV_B, "B")
    lib_a, solved_a, cnt_a = O.learn_library(dev_a)
    lib_b, solved_b, cnt_b = O.learn_library(dev_b)
    print("lib_a", lib_a, "solved", solved_a, "| lib_b", lib_b, "solved", solved_b, flush=True)

    beacon = get_drand_beacon()
    bb = bytes.fromhex(beacon["randomness"])
    seeds, i = [], 0
    while len(seeds) < N_HELD:
        s = int.from_bytes(hashlib.sha256(bb + b"|oos3|" + i.to_bytes(4, "big")).digest()[:4],
                           "big") % 90000 + 41000
        if s not in seeds:
            seeds.append(s)
        i += 1
    held = make_held(seeds)
    gmap = {t["task_id"]: sorted(gate(t, lib_a + lib_b)[0]) for t in held}
    # the run dumps its own task table so verification never depends on regeneration
    (OUT / "OOS3_TASKS.json").write_text(json.dumps(
        {"note": "written by the run itself; index aligns with each arm's row order",
         "tasks": [{"task_id": t["task_id"], "motif": t["motif"], "shape": t["shape"],
                    "role": t["role"], "train": t["train"], "test": t["test"],
                    "hidden_eval": t["hidden_eval"]} for t in held]}, indent=0) + "\n")

    pre = {"schema": "cain42.rsi_oos3.preregistration.v1", "status_line": STATUS,
           "organization": "FIRME AI CORPORATION", "study_id": "RSI-OOS-3",
           "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "question": "Do two independently learned primitive libraries compose zero-shot "
                       "into programs requiring both, and can a gate select the right subset?",
           "libraries": {"A": {"learned": lib_a, "dev_solved": solved_a, "counts": cnt_a},
                         "B": {"learned": lib_b, "dev_solved": solved_b, "counts": cnt_b}},
           "motifs": {"A": {k: list(v) for k, v in MOT_A.items()},
                      "B": {k: list(v) for k, v in MOT_B.items()},
                      "U": {k: list(v) for k, v in MOT_U.items()}},
           "roles": ROLES, "ab_pairs": {k: list(v) for k, v in AB_OF.items()},
           "targets": {"dev_a": list(DEV_A), "dev_b": list(DEV_B), "held": seeds,
                       "per_seed": len(ROLES), "hidden_lengths": [15, 20],
                       "constraint": "no depth-1 expression matches train+val; AB targets "
                                     "also not expressible by the base grammar"},
           "gate": {"proposal_examples": PREFIX, "validation_examples": VALID,
                    "candidates": "A(L(x)), A(u(L(x))), A(L2(L1(x)))",
                    "returns": "minimal library subset used by the first matching candidate"},
           "arms": ["BASE", "LIB_A", "LIB_B", "LIB_AB", "GATE", "RAND_SUBSET"],
           "hypotheses": {
               "C1": "AB solve: LIB_AB>=0.90, LIB_A<=0.10, LIB_B<=0.10, BASE<=0.10",
               "C2": "GATE AB solve>=0.90 and GATE overall ops < LIB_AB overall ops",
               "C3": "GATE A-only<=0.60*BASE and B-only<=0.60*BASE",
               "C4": "GATE unrepresented (U+bin) <=1.10*BASE",
               "C5": "GATE overall <=0.85*BASE and solve>=BASE",
               "C6": "GATE overall ops < RAND_SUBSET overall ops",
               "C7": "accepted-but-hidden-wrong rate <=0.02",
           },
           "decision": "COMPOSITIONAL_LIBRARY_SUPPORTED iff C1..C7; PARTIAL iff C1,C3,C5,C7; "
                       "NOT_SUPPORTED otherwise.",
           "compute_limit": "dev 6+6 seeds x 2 tasks; held 16 seeds x 8 tasks x 6 arms; every "
                            "primitive application and gate probe charged.",
           "randomness_beacon": beacon,
           "code_hashes": {f: hashlib.sha256((REPO / f).read_bytes()).hexdigest() for f in (
               "cain/meta_evo_v10/oos3_compositional_library.py",
               "cain/meta_evo_v10/oos1_open_synth.py")}}
    pp = OUT / "OOS3_PREREGISTRATION.json"
    pp.write_text(json.dumps(pre, indent=1) + "\n")
    ts_ok, tsa = tsr_stamp(pp)
    pre_sha = hashlib.sha256(pp.read_bytes()).hexdigest()
    print("prereg", pre_sha[:16], "rfc3161", ts_ok, flush=True)

    jobs = [(a, t, lib_a, lib_b, gmap) for a in
            ("BASE", "LIB_A", "LIB_B", "LIB_AB", "GATE", "RAND_SUBSET") for t in held]
    with mp.get_context("fork").Pool(8, maxtasksperchild=8) as p:
        rows = p.map(_job, jobs, chunksize=1)
    stats = summarize(rows)

    def sub(arm, roles):
        rs = [r for r in rows if r["arm"] == arm and r["role"] in roles]
        return {"solve": st.fmean(r["solve"] for r in rs), "ops": st.fmean(r["ops"] for r in rs),
                "n": len(rs)}

    A_ONLY, B_ONLY = {"A1", "A2"}, {"B1", "B2"}
    AB, UNREP = {"AB1", "AB2"}, {"U", "bin"}
    accepted = sum(s["accepted"] for s in stats.values())
    fp = sum(s["fp"] for s in stats.values())
    fp_rate = fp / max(1, accepted)
    ab = {a: sub(a, AB) for a in ("LIB_AB", "LIB_A", "LIB_B", "BASE", "GATE")}
    F = {
        "C1": (ab["LIB_AB"]["solve"] >= 0.90 and ab["LIB_A"]["solve"] <= 0.10
               and ab["LIB_B"]["solve"] <= 0.10 and ab["BASE"]["solve"] <= 0.10),
        "C2": (ab["GATE"]["solve"] >= 0.90
               and stats["GATE"]["ops"] < stats["LIB_AB"]["ops"]),
        "C3": (sub("GATE", A_ONLY)["ops"] <= 0.60 * sub("BASE", A_ONLY)["ops"]
               and sub("GATE", B_ONLY)["ops"] <= 0.60 * sub("BASE", B_ONLY)["ops"]),
        "C4": sub("GATE", UNREP)["ops"] <= 1.10 * sub("BASE", UNREP)["ops"],
        "C5": (stats["GATE"]["ops"] <= 0.85 * stats["BASE"]["ops"]
               and stats["GATE"]["solve"] >= stats["BASE"]["solve"]),
        "C6": stats["GATE"]["ops"] < stats["RAND_SUBSET"]["ops"],
        "C7": fp_rate <= 0.02,
    }
    verdict = ("COMPOSITIONAL_LIBRARY_SUPPORTED" if all(F.values()) else
               "PARTIAL" if all(F[k] for k in ("C1", "C3", "C5", "C7")) else
               "NOT_SUPPORTED")
    out = {"schema": "cain42.rsi_oos3.results.v1", "status_line": STATUS,
           "study_id": pre["study_id"], "prereg_sha256": pre_sha,
           "rfc3161_verified": ts_ok, "rfc3161_tsa": tsa, "held_seeds": seeds,
           "libraries": pre["libraries"], "stats": stats,
           "contrasts": {"ab": ab, "a_only": {"gate": sub("GATE", A_ONLY),
                                              "base": sub("BASE", A_ONLY)},
                         "b_only": {"gate": sub("GATE", B_ONLY),
                                    "base": sub("BASE", B_ONLY)},
                         "unrepresented": {"gate": sub("GATE", UNREP),
                                           "base": sub("BASE", UNREP)}},
           "gate_map": gmap,
           "fp": {"accepted": accepted, "wrong": fp, "rate": fp_rate},
           "flags": F, "verdict": verdict,
           "external_replications": 0, "raw_rows": rows}
    (OUT / "OOS3_RESULTS.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({"stats": stats, "contrasts": out["contrasts"], "flags": F,
                      "verdict": verdict, "fp": out["fp"]}, indent=1))


if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "pilot":
    da, db = make_dev((9001, 9002, 9003), "A"), make_dev((9101, 9102, 9103), "B")
    la, sa, _ = O.learn_library(da)
    lb, sb, _ = O.learn_library(db)
    print("lib_a", la, sa, "lib_b", lb, sb)
    held = make_held((9301, 9302, 9303))
    rows = [_job((a, t, la, lb, None)) for a in
            ("BASE", "LIB_A", "LIB_B", "LIB_AB", "GATE") for t in held]
    print(json.dumps(summarize(rows), indent=1))
    for t in held:
        s, go = gate(t, la + lb)
        print(t["role"], sorted(s), "gateops", go)
elif __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "run":
    main()
