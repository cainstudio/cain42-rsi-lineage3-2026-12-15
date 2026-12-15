"""RSI-OOS-6 — cheap detection for vocabulary pruning: staged probing vs free provenance.

OOS-5 verified a negative: two unused promoted composites tax a stream by 21.9%, the oracle
alphabet saves 18%, but a uniform 2-example applicability probe costs ~0.5-1.3k ops per task
and still admits distractor false positives, so net savings missed the gates. PRIM-18
concurrently found the bottleneck of structure exploitation is verification cost.

This study asks whether a better detector closes the gap:

  PROV    free provenance: during the ordinary search, mark a composite used when any
          composite-containing candidate matches the training data. Costs nothing, but a
          shorter/earlier shortcut can hide the composite.
  STAGED  one example to propose a composite, then 4 held examples to confirm it. The first
          stage is cheap (1 op per candidate); only survivors pay the confirmation.

Stream per seed (12 tasks):
  C11, A1, C22, B1, U, bin, C11, C22, A2, B2, C11, C22
Tasks 1-4 are warm-up; pruning (if any) happens at task 5. Only C11/C22 are needed; C12/C21
are promoted distractors.

Arms: BASE, KEEP_ALL, ORACLE (A+B+{C11,C22}), PROV, STAGED.

Hypotheses (frozen after pilot calibration, before held seeds). The pilot showed free
provenance pruned perfectly while the staged probe still kept a distractor, so PROV is primary
and STAGED is the charged control:
  H1 KEEP_ALL post-warmup ops >=1.10 * ORACLE (tax exists)
  H2 PROV post ops <=0.90 * KEEP_ALL and solve >= KEEP_ALL
  H3 PROV post ops <=1.10 * ORACLE
  H4 C tasks solve >=0.95 and PROV ops <=1.10 * KEEP_ALL
  H5 PROV overall ops <=0.95 * KEEP_ALL and solve >= BASE
  H6 PROV post ops <=1.10 * STAGED post and solve >= STAGED
  H7 accepted-but-hidden-wrong rate <=0.02
Decision: PROVENANCE_VOCABULARY_PRUNING_SUPPORTED iff H1..H7; PARTIAL iff H1,H2,H4,H7;
NOT_SUPPORTED otherwise. Every primitive application and probe evaluation is charged.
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
from cain.meta_evo_v10 import oos3_compositional_library as S  # noqa: E402
from cain.meta_evo_v10 import oos5_vocabulary_pruning as P5  # noqa: E402

OUT = REPO / "CAIN42_RSI_OOS6_CHEAP_DETECTION_2026-12-13"
STATUS = "AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"
N_HELD = 12
ROLES = ["C11", "A1", "C22", "B1", "U", "bin", "C11", "C22", "A2", "B2", "C11", "C22"]
C_ROLES = {"C11", "C22"}
WARMUP = 4
POST = set(range(5, 12))


def make_stream(seed, cbr, lib_a, lib_b):
    out = []
    for i, role in enumerate(ROLES):
        if role in C_ROLES:
            out.append(P5._mk_c(seed, i, role, cbr[role], lib_a, lib_b))
        else:
            out.append(S._mk(seed, i, role))
    return out


def _lib(names):
    return S._unary_for(names) if names else O.UNARY


def synth_marked(task, unary, ops, comp_names, used):
    """O.synth plus free provenance: mark composites on any train-matching candidate."""
    train, val, hid = task["train"], task["test"], task["hidden_eval"]
    for names, cf in sorted(O.build_chains(unary), key=lambda z: (len(z[0]), z[0])):
        ops[0] += len(names) * len(train)
        outs = [O.ev(cf, x) for x, _ in train]
        for an, af in O.ATOMS.items():
            ops[0] += len(train)
            if all(O.ev(af, o) == y for o, (_, y) in zip(outs, train)):
                for n in names:
                    if n in comp_names:
                        used.add(n)
                ops[0] += len(val)
                if all(O.ev(af, O.ev(cf, x)) == y for x, y in val):
                    ops[0] += len(hid)
                    ok = all(O.ev(af, O.ev(cf, x)) == y for x, y in hid)
                    return (an if not names else f"{an}({'+'.join(names)})"), True, (0 if ok else 1)
    for bn, bf in O.BIN.items():
        for a1n in O.BIN_ATOMS:
            a1f = O.ATOMS[a1n]
            for un, uf in unary.items():
                for a2n in O.BIN_ATOMS:
                    a2f = O.ATOMS[a2n]
                    ops[0] += 2 * len(train)
                    if all(O.eb(bf, O.ev(a1f, x), O.ev(a2f, O.ev(uf, x))) == y
                           for x, y in train):
                        for n in (un,):
                            if n in comp_names:
                                used.add(n)
                        ops[0] += len(val)
                        if all(O.eb(bf, O.ev(a1f, x), O.ev(a2f, O.ev(uf, x))) == y
                               for x, y in val):
                            ops[0] += len(hid)
                            ok = all(O.eb(bf, O.ev(a1f, x), O.ev(a2f, O.ev(uf, x))) == y
                                     for x, y in hid)
                            return f"{bn}({a1n},{a2n}({un}))", True, (0 if ok else 1)
    return None, False, 0


def staged_touch(task, comps):
    """One example proposes, four held examples confirm. Returns (charged ops, hits)."""
    ops = 0
    hit = set()
    pre = task["train"][:1]
    con = task["train"][1:5]
    for n, c in comps:
        cf = O._seq([O.UNARY[p] for p in c.split("+")])
        found = False
        for an, af in O.ATOMS.items():
            ops += 1
            if all(O.ev(af, O.ev(cf, x)) == y for x, y in pre):
                ops += len(con)
                if all(O.ev(af, O.ev(cf, x)) == y for x, y in con):
                    hit.add(c)
                    found = True
                    break
            for un, uf in O.UNARY.items():
                ops += 1
                if all(O.ev(af, O.ev(uf, O.ev(cf, x))) == y for x, y in pre):
                    ops += len(con)
                    if all(O.ev(af, O.ev(uf, O.ev(cf, x))) == y for x, y in con):
                        hit.add(c)
                        found = True
                        break
            if found:
                break
    return ops, hit


def run_stream(arm, stream, lib_a, lib_b, comps):
    vocab = list(lib_a) + list(lib_b) + [c for _, c in comps]
    comp_names = {c for _, c in comps}
    pruned, used = set(), set()
    rows = []
    for idx, task in enumerate(stream):
        extra = 0
        if arm == "BASE":
            u = O.UNARY
        elif arm == "KEEP_ALL":
            u = _lib(vocab)
        elif arm == "ORACLE":
            u = _lib(list(lib_a) + list(lib_b) + [c for n, c in comps if n in ("C11", "C22")])
        elif arm in ("PROV", "STAGED"):
            if idx < WARMUP:
                if arm == "STAGED":
                    e2, touched = staged_touch(task, comps)
                    extra += e2
                    used |= touched
            if idx == WARMUP:
                pruned = {c for _, c in comps if c not in used}
            u = _lib([v for v in vocab if v not in pruned])
        else:
            raise ValueError(arm)
        ops = [extra]
        if arm == "PROV":
            name, acc, fp = synth_marked(task, u, ops, comp_names, used)
        else:
            name, acc, fp = O.synth(task, u, ops)
        rows.append({"arm": arm, "task": task["task_id"], "role": task["role"],
                     "shape": task["shape"], "idx": idx,
                     "solve": 1.0 if acc else 0.0, "ops": ops[0], "fp": fp,
                     "program": name, "vocab_size": len(u)})
    return rows


def _job(args):
    arm, seed, cbr, lib_a, lib_b = args
    return run_stream(arm, make_stream(seed, cbr, lib_a, lib_b), lib_a, lib_b,
                      cbr["_list"])


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    la, _, _ = O.learn_library(S.make_dev(S.DEV_A, "A"))
    lb, _, _ = O.learn_library(S.make_dev(S.DEV_B, "B"))
    comps = P5.make_composites(la, lb)
    cbr = {"C11": dict(comps)["C11"], "C22": dict(comps)["C22"], "_list": comps}
    print("lib_a", la, "lib_b", lb, "comps", comps, flush=True)

    beacon = get_drand_beacon()
    bb = bytes.fromhex(beacon["randomness"])
    seeds, i = [], 0
    while len(seeds) < N_HELD:
        s = int.from_bytes(hashlib.sha256(bb + b"|oos6|" + i.to_bytes(4, "big")).digest()[:4],
                           "big") % 90000 + 71000
        if s not in seeds:
            seeds.append(s)
        i += 1
    streams = {s: make_stream(s, cbr, la, lb) for s in seeds}
    (OUT / "OOS6_TASKS.json").write_text(json.dumps(
        {"note": "written by the run itself; per-seed streams in order",
         "streams": {str(s): [{"task_id": t["task_id"], "role": t["role"],
                               "shape": t["shape"], "train": t["train"],
                               "test": t["test"], "hidden_eval": t["hidden_eval"]}
                              for t in st_] for s, st_ in streams.items()}}, indent=0) + "\n")

    pre = {"schema": "cain42.rsi_oos6.preregistration.v1", "status_line": STATUS,
           "organization": "FIRME AI CORPORATION", "study_id": "RSI-OOS-6",
           "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "question": "Does a staged applicability probe (1 propose + 4 confirm) capture the "
                       "pruning headroom OOS-5 lost, and how does it compare with free "
                       "in-search provenance?",
           "libraries": {"A": la, "B": lb, "composites": comps},
           "stream": {"roles": ROLES, "warmup": WARMUP, "post_window": [5, 12],
                      "seeds": seeds, "needed": ["C11", "C22"],
                      "distractors": ["C12", "C21"]},
           "arms": ["BASE", "KEEP_ALL", "ORACLE", "PROV", "STAGED"],
           "hypotheses": {
               "H1": "KEEP_ALL post ops >=1.10*ORACLE",
               "H2": "PROV post ops <=0.90*KEEP_ALL and solve>=KEEP_ALL",
               "H3": "PROV post ops <=1.10*ORACLE",
               "H4": "C tasks solve>=0.95 and PROV ops<=1.10*KEEP_ALL",
               "H5": "PROV overall ops <=0.95*KEEP_ALL and solve>=BASE",
               "H6": "PROV post ops <=1.10*STAGED post and solve>=STAGED",
               "H7": "accepted-but-hidden-wrong rate <=0.02",
           },
           "decision": "PROVENANCE_VOCABULARY_PRUNING_SUPPORTED iff H1..H7; PARTIAL iff "
                       "H1,H2,H4,H7; NOT_SUPPORTED otherwise.",
           "compute_limit": "12 seeds x 12 tasks x 5 arms, sequential per seed; every "
                            "primitive application and probe evaluation charged.",
           "randomness_beacon": beacon,
           "code_hashes": {f: hashlib.sha256((REPO / f).read_bytes()).hexdigest() for f in (
               "cain/meta_evo_v10/oos6_cheap_detection.py",
               "cain/meta_evo_v10/oos5_vocabulary_pruning.py",
               "cain/meta_evo_v10/oos3_compositional_library.py",
               "cain/meta_evo_v10/oos1_open_synth.py")}}
    pp = OUT / "OOS6_PREREGISTRATION.json"
    pp.write_text(json.dumps(pre, indent=1) + "\n")
    ts_ok, tsa = tsr_stamp(pp)
    pre_sha = hashlib.sha256(pp.read_bytes()).hexdigest()
    print("prereg", pre_sha[:16], "rfc3161", ts_ok, flush=True)

    jobs = [(a, s, cbr, la, lb) for a in ("BASE", "KEEP_ALL", "ORACLE", "PROV", "STAGED")
            for s in seeds]
    with mp.get_context("fork").Pool(8, maxtasksperchild=4) as p:
        nested = p.map(_job, jobs, chunksize=1)
    rows = [r for rs in nested for r in rs]

    def agg(arm, idxs=None, roles=None):
        rs = [r for r in rows if r["arm"] == arm
              and (idxs is None or r["idx"] in idxs)
              and (roles is None or r["role"] in roles)]
        return {"solve": st.fmean(r["solve"] for r in rs),
                "ops": st.fmean(r["ops"] for r in rs), "n": len(rs)}

    accepted = sum(1 for r in rows if r["solve"] > 0)
    fp = sum(r["fp"] for r in rows)
    fp_rate = fp / max(1, accepted)
    kp, op = agg("KEEP_ALL", POST), agg("ORACLE", POST)
    sp, pp_ = agg("STAGED", POST), agg("PROV", POST)
    F = {
        "H1": kp["ops"] >= 1.10 * op["ops"],
        "H2": pp_["ops"] <= 0.90 * kp["ops"] and pp_["solve"] >= kp["solve"],
        "H3": pp_["ops"] <= 1.10 * op["ops"],
        "H4": (agg("PROV", roles=C_ROLES)["solve"] >= 0.95
               and agg("PROV", roles=C_ROLES)["ops"] <= 1.10 * agg("KEEP_ALL", roles=C_ROLES)["ops"]),
        "H5": (agg("PROV")["ops"] <= 0.95 * agg("KEEP_ALL")["ops"]
               and agg("PROV")["solve"] >= agg("BASE")["solve"]),
        "H6": pp_["ops"] <= 1.10 * sp["ops"] and pp_["solve"] >= sp["solve"],
        "H7": fp_rate <= 0.02,
    }
    verdict = ("PROVENANCE_VOCABULARY_PRUNING_SUPPORTED" if all(F.values()) else
               "PARTIAL" if all(F[k] for k in ("H1", "H2", "H4", "H7")) else
               "NOT_SUPPORTED")
    out = {"schema": "cain42.rsi_oos6.results.v1", "status_line": STATUS,
           "study_id": pre["study_id"], "prereg_sha256": pre_sha,
           "rfc3161_verified": ts_ok, "rfc3161_tsa": tsa, "held_seeds": seeds,
           "libraries": pre["libraries"], "arms": pre["arms"],
           "stats": {a: agg(a) for a in pre["arms"]},
           "window": {"post_5_12": {a: agg(a, POST) for a in pre["arms"]},
                      "c_tasks": {a: agg(a, roles=C_ROLES) for a in pre["arms"]},
                      "warmup_1_4": {a: agg(a, set(range(4))) for a in pre["arms"]}},
           "fp": {"accepted": accepted, "wrong": fp, "rate": fp_rate},
           "flags": F, "verdict": verdict,
           "external_replications": 0, "raw_rows": rows}
    (OUT / "OOS6_RESULTS.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({"window": out["window"], "flags": F, "verdict": verdict,
                      "fp": out["fp"]}, indent=1))


if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "pilot":
    ap = OUT
    la, _, _ = O.learn_library(S.make_dev(S.DEV_A, "A"))
    lb, _, _ = O.learn_library(S.make_dev(S.DEV_B, "B"))
    comps = P5.make_composites(la, lb)
    cbr = {"C11": dict(comps)["C11"], "C22": dict(comps)["C22"], "_list": comps}
    rows = []
    for a in ("BASE", "KEEP_ALL", "ORACLE", "PROV", "STAGED"):
        for s in (9601, 9602, 9603):
            rows += run_stream(a, make_stream(s, cbr, la, lb), la, lb, comps)
    for a in ("BASE", "KEEP_ALL", "ORACLE", "PROV", "STAGED"):
        post = [r for r in rows if r["arm"] == a and r["idx"] in POST]
        c = [r for r in rows if r["arm"] == a and r["role"] in C_ROLES]
        print(a, "post", round(st.fmean(r["solve"] for r in post), 3),
              round(st.fmean(r["ops"] for r in post), 0),
              "C", round(st.fmean(r["solve"] for r in c), 3),
              "all", round(st.fmean(r["ops"] for r in rows if r["arm"] == a), 0))
elif __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "run":
    main()
