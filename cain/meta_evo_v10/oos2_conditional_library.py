"""RSI-OOS-2 — conditional library invocation and library-enabled depth-4 composition.

OOS-1 established two facts:
  (i)  a vocabulary compressed from solved dev tasks makes fresh same-motif tasks 7.5x
       cheaper (0.134x ops) at equal solve;
  (ii) used unconditionally it is a NET COST: 1.61x base on an unseen motif, 1.41x on binary
       tasks, 1.24x overall, because the expanded alphabet delays matches where the motif is
       absent. PRIM-8 independently found the same same-family/no-transfer pattern for a
       learned fitter order.

This study asks the question that pattern forces: can the system decide AT SOLVE TIME whether
its amortised knowledge applies? Mechanism: a **propose-and-validate gate**. Before choosing a search space, test whether any
library-containing candidate matches 3 disjoint training examples (proposal) AND 6 further
disjoint examples (validation). That costs ~1.5k primitive applications and is independent
of the main search.

Second question: is the learned library only a speedup, or a genuine CAPABILITY expansion?
Held tasks include depth-4 targets A(u(motif(x))) that base search (chains of length <=2)
cannot express at all; with the library, the same target is a 2-chain over the expanded
alphabet and becomes reachable.

Arms (per task, every primitive application charged):
  BASE       : base grammar (chains of length <=2 + one binary form)
  UNCOND     : base grammar plus the learned library, always engaged
  GATE       : propose-and-validate gate; library space if it engages, base otherwise
  RAND_GATE  : same decision cost, but engages at the measured GATE rate at random

Task mix per seed (8): M1/M2/M3 depth-3 (represented), D4M1/D4M2 depth-4 (library-only),
M4 depth-3 (unseen), bin x2 (library-irrelevant).

Hypotheses (frozen after dev, before held seeds):
  G1 gate engages on >=0.90 of represented depth-3/4 tasks
  G2 gate disengages on >=0.80 of unrepresented tasks (M4 + bin)
  H1 GATE depth-4 solve >=0.90 (BASE depth-4 is constructed to be 0 and verified as M2)
  H2 GATE ops on represented tasks <=0.60 * BASE ops
  H3 GATE ops on unrepresented tasks <=1.10 * BASE ops
  H4 GATE overall ops <=0.85 * BASE and GATE solve >= BASE solve
  H5 GATE overall ops < RAND_GATE overall ops (gate accuracy, not just engagement rate)
  H6 accepted-but-hidden-wrong rate <=0.02
Decision: CONDITIONAL_LIBRARY_SUPPORTED iff G1,G2,H1..H6; PARTIAL iff G1,G2,H1,H2,H3;
NOT_SUPPORTED otherwise.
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

OUT = REPO / "CAIN42_RSI_OOS2_CONDITIONAL_LIBRARY_2026-12-13"
STATUS = "AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"
DEV = (12001, 12002, 12003, 12004, 12005, 12006)
N_HELD = 16
PREFIX = 3
VALID = 6

# role -> (motif, depth). None motif = binary.
ROLES = ["M1", "M2", "M3", "D4M1", "D4M2", "M4", "bin", "bin"]
REPRESENTED = {"M1", "M2", "M3", "D4M1", "D4M2"}
UNREPRESENTED = {"M4", "bin"}


def _mk(seed, tid, role):
    rng = random.Random(f"oos2|{seed}|{tid}|{role}")
    if role == "bin":
        bn = rng.choice(list(O.BIN))
        a1n = rng.choice(O.BIN_ATOMS)
        a2n = rng.choice(O.BIN_ATOMS)
        u = rng.choice(list(O.UNARY))
        fn = lambda x, b=O.BIN[bn], a1=O.ATOMS[a1n], a2=O.ATOMS[a2n], u=O.UNARY[u]: b(a1(x), a2(u(x)))
        meta = {"motif": None, "shape": "bin", "role": role}
    elif role.startswith("D4"):
        m = role[2:]
        v, u = O.MOTIFS[m]
        w = rng.choice(list(O.UNARY))
        an = rng.choice(list(O.ATOMS))
        fn = lambda x, a=O.ATOMS[an], v=O.UNARY[v], u=O.UNARY[u], w=O.UNARY[w]: a(w(u(v(x))))
        meta = {"motif": m, "shape": "d4", "role": role}
    else:
        v, u = O.MOTIFS[role]
        an = rng.choice(list(O.ATOMS))
        fn = lambda x, a=O.ATOMS[an], v=O.UNARY[v], u=O.UNARY[u]: a(u(v(x)))
        meta = {"motif": role, "shape": "d3", "role": role}
    conv = lambda xs: [(x, O.ev(fn, x)) for x in xs]
    tr = conv(O._gen_lists(rng, 10))
    va = conv(O._gen_lists(rng, 3))
    te = conv(O._gen_lists(rng, 3))
    hi = conv(O._gen_lists(rng, 5, lo=15, hi=20))
    if len({y for _, y in hi}) < 2:
        return _mk(seed, tid + 1000, role)
    task = {"task_id": f"oos2:{seed}:{tid}", "domain": "sequential", "tier": 4,
            "out_type": "int", "train": tr, "adv": te[:1], "test": va,
            "hidden_eval": hi, **meta}
    if any(O._matches_visible(f, task) for f in O.DEPTH1):
        return _mk(seed, tid + 2000, role)
    if role.startswith("D4") and O.synth(task, O.UNARY, [0])[1]:
        return _mk(seed, tid + 3000, role)  # depth-4 must be beyond base search
    return task


def make_tasks(seeds):
    return [_mk(s, i, r) for s in seeds for i, r in enumerate(ROLES)]


def _unary_for(lib):
    u = OrderedDict(O.UNARY)
    for n in lib:
        parts = n.split("+")
        u[n] = O._seq([O.UNARY[p] for p in parts])
    return u


def gate(task, lib):
    """Propose-and-validate gate. Returns (engage, charged ops).

    A library candidate must match PROPOSE disjoint training examples and then VALIDATE
    further disjoint examples before the library space is selected.
    """
    ops = 0
    prop = task["train"][:PREFIX]
    val = task["train"][PREFIX:PREFIX + VALID]
    for L in lib:
        lf = _unary_for([L])[L]
        for an in O.ATOMS:
            ops += len(prop)
            if all(O.ev(O.ATOMS[an], O.ev(lf, x)) == y for x, y in prop):
                ops += len(val)
                if all(O.ev(O.ATOMS[an], O.ev(lf, x)) == y for x, y in val):
                    return True, ops
        for un in O.UNARY:
            for an in O.ATOMS:
                ops += len(prop)
                if all(O.ev(O.ATOMS[an], O.ev(O.UNARY[un], O.ev(lf, x))) == y for x, y in prop):
                    ops += len(val)
                    if all(O.ev(O.ATOMS[an], O.ev(O.UNARY[un], O.ev(lf, x))) == y
                           for x, y in val):
                        return True, ops
    return False, ops


def eval_task(arm, task, lib, engage_rate=0.0):
    ops = [0]
    if arm == "BASE":
        name, acc, fp = O.synth(task, O.UNARY, ops)
    elif arm == "UNCOND":
        name, acc, fp = O.synth(task, _unary_for(lib), ops)
    elif arm == "GATE":
        use, go = gate(task, lib)
        ops[0] += go
        name, acc, fp = O.synth(task, _unary_for(lib) if use else O.UNARY, ops)
    elif arm == "RAND_GATE":
        _, go = gate(task, lib)  # pay the same decision cost
        ops[0] += go
        use = random.Random(f"randgate|{task['task_id']}").random() < engage_rate
        name, acc, fp = O.synth(task, _unary_for(lib) if use else O.UNARY, ops)
    else:
        raise ValueError(arm)
    return {"arm": arm, "task": task["task_id"], "motif": task["motif"],
            "shape": task["shape"], "role": task["role"],
            "solve": 1.0 if acc else 0.0, "ops": ops[0], "fp": fp, "program": name}


def _job(args):
    return eval_task(*args)


def summarize(rows):
    out = {}
    for a in sorted({r["arm"] for r in rows}):
        rs = [r for r in rows if r["arm"] == a]
        d = {"solve": st.fmean(r["solve"] for r in rs),
             "ops": st.fmean(r["ops"] for r in rs),
             "fp": sum(r["fp"] for r in rs),
             "accepted": sum(1 for r in rs if r["solve"] > 0), "n": len(rs)}
        for k in ("d3", "d4", "bin"):
            sub = [r["solve"] for r in rs if r["shape"] == k]
            d[k] = st.fmean(sub) if sub else None
        out[a] = d
    return out


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    dev = O.make_tasks(DEV, dev=True)
    lib, dev_solved, stage_counts = O.learn_library(dev)
    print("library", lib, "dev solved", dev_solved, flush=True)

    beacon = get_drand_beacon()
    bb = bytes.fromhex(beacon["randomness"])
    seeds, i = [], 0
    while len(seeds) < N_HELD:
        s = int.from_bytes(hashlib.sha256(bb + b"|oos2|" + i.to_bytes(4, "big")).digest()[:4],
                           "big") % 90000 + 31000
        if s not in seeds:
            seeds.append(s)
        i += 1
    held = make_tasks(seeds)

    # measure the gate's engagement rate on held tasks (used only by RAND_GATE,
    # which pays the same decision cost; this is a control parameter, not a result)
    eng, _ = zip(*[gate(t, lib) for t in held])
    er = sum(eng) / len(eng)
    print("gate engagement rate", round(er, 3), flush=True)

    pre = {"schema": "cain42.rsi_oos2.preregistration.v1", "status_line": STATUS,
           "organization": "FIRME AI CORPORATION", "study_id": "RSI-OOS-2",
           "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "question": "Can a solve-time verified-prefix gate keep the library's same-motif "
                       "saving, remove its tax on unrepresented tasks, and make depth-4 "
                       "targets reachable?",
           "library": {"learned_from_dev": lib, "dev_solved": dev_solved,
                       "stage_counts": stage_counts},
           "roles": ROLES, "represented": sorted(REPRESENTED),
           "unrepresented": sorted(UNREPRESENTED),
           "gate": {"proposal_examples": PREFIX, "validation_examples": VALID,
                    "rule": "engage iff some A(L(x)) or A(u(L(x))) matches PREFIX disjoint "
                            "train examples AND VALID further disjoint examples"},
           "targets": {"dev_seeds": list(DEV), "held_seeds": seeds,
                       "per_seed": len(ROLES), "hidden_lengths": [15, 20],
                       "constraint": "no depth-1 expression matches train+val"},
           "arms": ["BASE", "UNCOND", "GATE", "RAND_GATE"],
           "rand_gate_rate": er,
           "hypotheses": {
               "G1": "gate engages on >=0.90 of represented tasks",
               "G2": "gate disengages on >=0.80 of unrepresented tasks",
               "H1": "GATE d4 solve >=0.90 and BASE d4 solve <=0.10",
               "H2": "GATE ops on represented <=0.60 * BASE ops",
               "H3": "GATE ops on unrepresented <=1.10 * BASE ops",
               "H4": "GATE overall ops <=0.85 * BASE and GATE solve >= BASE solve",
               "H5": "GATE overall ops < RAND_GATE overall ops",
               "H6": "accepted-but-hidden-wrong rate <=0.02",
           },
           "decision": "CONDITIONAL_LIBRARY_SUPPORTED iff G1,G2,H1..H6; "
                       "PARTIAL iff G1,G2,H1,H2,H3; NOT_SUPPORTED otherwise.",
           "compute_limit": "held 16 seeds x 8 tasks x 4 arms; every primitive application "
                            "and every gate probe charged.",
           "randomness_beacon": beacon,
           "code_hashes": {f: hashlib.sha256((REPO / f).read_bytes()).hexdigest() for f in (
               "cain/meta_evo_v10/oos2_conditional_library.py",
               "cain/meta_evo_v10/oos1_open_synth.py")}}
    pp = OUT / "OOS2_PREREGISTRATION.json"
    pp.write_text(json.dumps(pre, indent=1) + "\n")
    ts_ok, tsa = tsr_stamp(pp)
    pre_sha = hashlib.sha256(pp.read_bytes()).hexdigest()
    print("prereg", pre_sha[:16], "rfc3161", ts_ok, flush=True)

    jobs = [(a, t, lib, er) for a in ("BASE", "UNCOND", "GATE", "RAND_GATE") for t in held]
    with mp.get_context("fork").Pool(8, maxtasksperchild=8) as p:
        rows = p.map(_job, jobs, chunksize=1)
    stats = summarize(rows)

    def sub(arm, roles):
        rs = [r for r in rows if r["arm"] == arm and r["role"] in roles]
        return {"solve": st.fmean(r["solve"] for r in rs), "ops": st.fmean(r["ops"] for r in rs),
                "n": len(rs)}

    # gate behaviour per role
    gate_rows = [r for r in rows if r["arm"] == "GATE"]
    engage = {}
    for t in held:
        e, _ = gate(t, lib)
        engage[t["task_id"]] = e
    rep_eng = st.fmean(engage[t["task_id"]] for t in held if t["role"] in REPRESENTED)
    unrep_dis = st.fmean(0.0 if engage[t["task_id"]] else 1.0
                         for t in held if t["role"] in UNREPRESENTED)
    accepted = sum(s["accepted"] for s in stats.values())
    fp = sum(s["fp"] for s in stats.values())
    fp_rate = fp / max(1, accepted)

    rep, unrep = sub("GATE", REPRESENTED), sub("GATE", UNREPRESENTED)
    base_rep, base_unrep = sub("BASE", REPRESENTED), sub("BASE", UNREPRESENTED)
    F = {
        "G1": rep_eng >= 0.90,
        "G2": unrep_dis >= 0.80,
        "H1": sub("GATE", {"D4M1", "D4M2"})["solve"] >= 0.90
              and sub("BASE", {"D4M1", "D4M2"})["solve"] <= 0.10,
        "H2": rep["ops"] <= 0.60 * base_rep["ops"],
        "H3": unrep["ops"] <= 1.10 * base_unrep["ops"],
        "H4": (stats["GATE"]["ops"] <= 0.85 * stats["BASE"]["ops"]
               and stats["GATE"]["solve"] >= stats["BASE"]["solve"]),
        "H5": stats["GATE"]["ops"] < stats["RAND_GATE"]["ops"],
        "H6": fp_rate <= 0.02,
    }
    verdict = ("CONDITIONAL_LIBRARY_SUPPORTED" if all(F.values()) else
               "PARTIAL" if all(F[k] for k in ("G1", "G2", "H1", "H2", "H3")) else
               "NOT_SUPPORTED")
    out = {"schema": "cain42.rsi_oos2.results.v1", "status_line": STATUS,
           "study_id": pre["study_id"], "prereg_sha256": pre_sha,
           "rfc3161_verified": ts_ok, "rfc3161_tsa": tsa, "held_seeds": seeds,
           "library": pre["library"], "rand_gate_rate": er,
           "gate_behaviour": {"represented_engage": rep_eng,
                              "unrepresented_disengage": unrep_dis},
           "stats": stats,
           "contrasts": {"represented": {"gate": rep, "base": base_rep},
                         "unrepresented": {"gate": unrep, "base": base_unrep},
                         "d4": {"gate": sub("GATE", {"D4M1", "D4M2"}),
                                "base": sub("BASE", {"D4M1", "D4M2"}),
                                "uncond": sub("UNCOND", {"D4M1", "D4M2"})}},
           "fp": {"accepted": accepted, "wrong": fp, "rate": fp_rate},
           "flags": F, "verdict": verdict,
           "external_replications": 0, "raw_rows": rows,
           "gate_map": {t["task_id"]: engage[t["task_id"]] for t in held}}
    (OUT / "OOS2_RESULTS.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({"stats": stats, "gate": out["gate_behaviour"],
                      "contrasts": out["contrasts"], "flags": F, "verdict": verdict,
                      "fp": out["fp"]}, indent=1))


if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "pilot":
    dev = O.make_tasks((9001, 9002, 9003), dev=True)
    lib, ds, sc = O.learn_library(dev)
    held = make_tasks((9201, 9202, 9203))
    eng = [gate(t, lib)[0] for t in held]
    er = sum(eng) / len(eng)
    print("lib", lib, "dev", ds, "engage rate", round(er, 3))
    rows = [_job((a, t, lib, er)) for a in ("BASE", "UNCOND", "GATE", "RAND_GATE") for t in held]
    print(json.dumps(summarize(rows), indent=1))
    for r in rows:
        if r["arm"] == "GATE":
            print(r["role"], r["shape"], "solve", r["solve"], "ops", r["ops"], "prog", r["program"])
elif __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "run":
    main()
