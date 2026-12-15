"""RSI-OOS-5 — pruning the promoted vocabulary: keep what is used, forget what is not.

OOS-4 showed a discovered composition can be reified as a primitive and reaches strictly
deeper programs. But promotion is unbounded: every composite stays in the alphabet and taxes
searches where it is irrelevant. Concurrent work (PRIM-11/12/14/15) studies forgetting of the
*fitter order*; this study forgets whole *library entries*.

Design
------
Libraries A (win3_sum.diff1, square.prefix_sum) and B (mod3.prefix_sum, diff1.square) are
learned from disjoint dev sets. Four composites are promoted from the 2x2 pairs:
  C11 = B1.A1, C12 = B2.A1, C21 = B1.A2, C22 = B2.A2
All four are validated on composition dev tasks. The held stream needs only C11 and C22;
C12 and C21 are pure distractors.

Stream per seed (8 tasks):
  1 C11 | 2 A1 | 3 C22 | 4 B1 | 5 U | 6 bin | 7 C11 | 8 C22
Tasks 5-8 are post-warm-up and are the primary measurement window.

Arms:
  BASE        no library
  KEEP_ALL    A + B + all four composites
  ORACLE      A + B + {C11, C22} only (upper bound on pruning, uses held knowledge)
  USAGE       A + B + all four; during the 4-task warm-up, a composite counts as used if a
              cheap 2-example applicability probe (A(c(x)) or A(u(c(x)))) can match, whether or
              not the solver chose it. After the warm-up, permanently drop unused composites.

Hypotheses (frozen after dev, before held seeds):
  F1 KEEP_ALL post-warm-up ops >=1.10 * ORACLE (the unused-composite tax exists)
  F2 USAGE post-warm-up ops <=0.90 * KEEP_ALL and solve >= KEEP_ALL
  F3 C-task (1,3,7,8) solve >=0.95 and USAGE ops <=1.10 * KEEP_ALL
  F4 USAGE post-warm-up ops <=1.10 * ORACLE (pruning recovers the oracle alphabet)
  F5 USAGE overall ops <=0.95 * KEEP_ALL and solve >= BASE
  F6 accepted-but-hidden-wrong rate <=0.02
Decision: VOCABULARY_PRUNING_SUPPORTED iff F1..F6; PARTIAL iff F1,F2,F3,F6;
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
from cain.meta_evo_v10 import oos3_compositional_library as S  # noqa: E402
from cain.meta_evo_v10 import oos4_primitive_promotion as P4  # noqa: E402

OUT = REPO / "CAIN42_RSI_OOS5_VOCAB_PRUNING_2026-12-13"
STATUS = "AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"
N_HELD = 12
ROLES = ["C11", "A1", "C22", "B1", "U", "bin", "C11", "C22"]
C_ROLES = {"C11", "C22"}
POST = {4, 5, 6, 7}  # zero-based indices of tasks 5-8


def make_composites(lib_a, lib_b):
    """Promote the four 2x2 composites and validate each on one dev composition task."""
    out = []
    for ai, la in enumerate(lib_a):
        for bi, lb in enumerate(lib_b):
            comp = la + "+" + lb
            out.append((f"C{ai+1}{bi+1}", comp))
    return out


def _mk_c(seed, tid, role, comp, lib_a, lib_b):
    rng = random.Random(f"oos5|{seed}|{tid}|{role}")
    cf = S._unary_for([comp])[comp]
    w = rng.choice(list(O.UNARY))
    an = rng.choice(S.RICH_ATOMS)
    fn = lambda x, a=O.ATOMS[an], u=O.UNARY[w], c=cf: a(u(c(x)))
    conv = lambda xs: [(x, O.ev(fn, x)) for x in xs]
    tr = conv(O._gen_lists(rng, 10))
    va = conv(O._gen_lists(rng, 3))
    te = conv(O._gen_lists(rng, 3))
    hi = conv(O._gen_lists(rng, 5, lo=15, hi=20))
    if len({y for _, y in hi}) < 2:
        return _mk_c(seed, tid + 1000, role, comp, lib_a, lib_b)
    task = {"task_id": f"oos5:{seed}:{tid}:{role}", "domain": "sequential", "tier": 4,
            "out_type": "int", "train": tr, "adv": te[:1], "test": va,
            "hidden_eval": hi, "motif": role, "shape": "c", "role": role}
    if any(O._matches_visible(f, task) for f in O.DEPTH1):
        return _mk_c(seed, tid + 2000, role, comp, lib_a, lib_b)
    return task


def make_stream(seed, comps_by_role, lib_a, lib_b):
    out = []
    for i, role in enumerate(ROLES):
        if role in C_ROLES:
            out.append(_mk_c(seed, i, role, comps_by_role[role], lib_a, lib_b))
        else:
            out.append(S._mk(seed, i, role))
    return out


def _lib(names):
    return S._unary_for(names) if names else O.UNARY


def _touch(task, comps):
    """Cheap applicability probe: which composites can match the first 2 train examples?"""
    ops = 0
    hit = set()
    pre = task["train"][:2]
    for n, c in comps:
        cf = O._seq([O.UNARY[p] for p in c.split("+")])
        for an in O.ATOMS:
            ops += len(pre)
            if all(O.ev(O.ATOMS[an], O.ev(cf, x)) == y for x, y in pre):
                hit.add(c)
                break
            for un in O.UNARY:
                ops += len(pre)
                if all(O.ev(O.ATOMS[an], O.ev(O.UNARY[un], O.ev(cf, x))) == y for x, y in pre):
                    hit.add(c)
                    break
            if c in hit:
                break
    return ops, hit


def run_stream(arm, stream, lib_a, lib_b, comps):
    """Sequential per-stream arm. Returns rows; USAGE prunes after the warm-up."""
    vocab = list(lib_a) + list(lib_b) + [c for _, c in comps]
    pruned = set()
    used = set()
    rows = []
    for idx, task in enumerate(stream):
        extra = 0
        if arm == "BASE":
            u = O.UNARY
        elif arm == "KEEP_ALL":
            u = _lib(vocab)
        elif arm == "ORACLE":
            u = _lib(list(lib_a) + list(lib_b) + [c for n, c in comps if n in ("C11", "C22")])
        elif arm == "USAGE":
            if idx < 4:
                e2, touched = _touch(task, comps)
                extra += e2
                used |= touched
            if idx == 4:
                pruned = {c for n, c in comps if c not in used}
            u = _lib([v for v in vocab if v not in pruned])
        else:
            raise ValueError(arm)
        ops = [extra]
        name, acc, fp = O.synth(task, u, ops)
        if acc and name:
            for n, c in comps:
                if c in name:
                    used.add(c)
        rows.append({"arm": arm, "task": task["task_id"], "role": task["role"],
                     "shape": task["shape"], "idx": idx,
                     "solve": 1.0 if acc else 0.0, "ops": ops[0], "fp": fp,
                     "program": name,
                     "vocab_size": len(u)})
    return rows


def _job(args):
    arm, seed, comps_by_role, lib_a, lib_b = args
    stream = make_stream(seed, comps_by_role, lib_a, lib_b)
    return run_stream(arm, stream, lib_a, lib_b,
                      [(n, c) for n, c in comps_by_role["_list"]])


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    dev_a, dev_b = S.make_dev(S.DEV_A, "A"), S.make_dev(S.DEV_B, "B")
    lib_a, sa, _ = O.learn_library(dev_a)
    lib_b, sb, _ = O.learn_library(dev_b)
    comps = make_composites(lib_a, lib_b)
    comps_by_role = {"C11": dict(comps)["C11"], "C22": dict(comps)["C22"],
                     "_list": comps}
    print("lib_a", lib_a, "lib_b", lib_b, "comps", comps, flush=True)

    beacon = get_drand_beacon()
    bb = bytes.fromhex(beacon["randomness"])
    seeds, i = [], 0
    while len(seeds) < N_HELD:
        s = int.from_bytes(hashlib.sha256(bb + b"|oos5|" + i.to_bytes(4, "big")).digest()[:4],
                           "big") % 90000 + 61000
        if s not in seeds:
            seeds.append(s)
        i += 1
    # dump the run's own task tables (one per seed) for independent replay
    streams = {s: make_stream(s, comps_by_role, lib_a, lib_b) for s in seeds}
    (OUT / "OOS5_TASKS.json").write_text(json.dumps(
        {"note": "written by the run itself; per-seed streams in order",
         "streams": {str(s): [{"task_id": t["task_id"], "role": t["role"],
                               "shape": t["shape"], "train": t["train"],
                               "test": t["test"], "hidden_eval": t["hidden_eval"]}
                              for t in st_] for s, st_ in streams.items()}}, indent=0) + "\n")

    pre = {"schema": "cain42.rsi_oos5.preregistration.v1", "status_line": STATUS,
           "organization": "FIRME AI CORPORATION", "study_id": "RSI-OOS-5",
           "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "question": "Should promoted primitives that are never used be forgotten, and does "
                       "zero-use pruning recover the oracle alphabet without losing capability?",
           "libraries": {"A": lib_a, "B": lib_b, "composites": comps},
           "stream": {"roles": ROLES, "warmup": 4, "post_window": [5, 8],
                      "seeds": seeds, "needed": ["C11", "C22"],
                      "distractors": ["C12", "C21"]},
           "arms": ["BASE", "KEEP_ALL", "ORACLE", "USAGE"],
           "hypotheses": {
               "F1": "KEEP_ALL post-warmup ops >=1.10*ORACLE",
               "F2": "USAGE post-warmup ops <=0.90*KEEP_ALL and solve>=KEEP_ALL",
               "F3": "C tasks solve>=0.95 and USAGE ops<=1.10*KEEP_ALL",
               "F4": "USAGE post-warmup ops <=1.10*ORACLE",
               "F5": "USAGE overall ops <=0.95*KEEP_ALL and solve>=BASE",
               "F6": "accepted-but-hidden-wrong rate <=0.02",
           },
           "decision": "VOCABULARY_PRUNING_SUPPORTED iff F1..F6; PARTIAL iff F1,F2,F3,F6; "
                       "NOT_SUPPORTED otherwise.",
           "compute_limit": "12 seeds x 8 tasks x 4 arms, sequential per seed; every "
                            "primitive application charged.",
           "randomness_beacon": beacon,
           "code_hashes": {f: hashlib.sha256((REPO / f).read_bytes()).hexdigest() for f in (
               "cain/meta_evo_v10/oos5_vocabulary_pruning.py",
               "cain/meta_evo_v10/oos4_primitive_promotion.py",
               "cain/meta_evo_v10/oos3_compositional_library.py",
               "cain/meta_evo_v10/oos1_open_synth.py")}}
    pp = OUT / "OOS5_PREREGISTRATION.json"
    pp.write_text(json.dumps(pre, indent=1) + "\n")
    ts_ok, tsa = tsr_stamp(pp)
    pre_sha = hashlib.sha256(pp.read_bytes()).hexdigest()
    print("prereg", pre_sha[:16], "rfc3161", ts_ok, flush=True)

    jobs = [(a, s, comps_by_role, lib_a, lib_b) for a in
            ("BASE", "KEEP_ALL", "ORACLE", "USAGE") for s in seeds]
    with mp.get_context("fork").Pool(8, maxtasksperchild=4) as p:
        nested = p.map(_job, jobs, chunksize=1)
    rows = [r for rs in nested for r in rs]

    def agg(arm, indices=None, roles=None):
        rs = [r for r in rows if r["arm"] == arm
              and (indices is None or r["idx"] in indices)
              and (roles is None or r["role"] in roles)]
        return {"solve": st.fmean(r["solve"] for r in rs),
                "ops": st.fmean(r["ops"] for r in rs), "n": len(rs)}

    accepted = sum(1 for r in rows if r["solve"] > 0)
    fp = sum(r["fp"] for r in rows)
    fp_rate = fp / max(1, accepted)
    base_post, keep_post = agg("BASE", POST), agg("KEEP_ALL", POST)
    use_post, orc_post = agg("USAGE", POST), agg("ORACLE", POST)
    F = {
        "F1": keep_post["ops"] >= 1.10 * orc_post["ops"],
        "F2": (use_post["ops"] <= 0.90 * keep_post["ops"]
               and use_post["solve"] >= keep_post["solve"]),
        "F3": (agg("USAGE", roles=C_ROLES)["solve"] >= 0.95
               and agg("USAGE", roles=C_ROLES)["ops"] <= 1.10 * agg("KEEP_ALL", roles=C_ROLES)["ops"]),
        "F4": use_post["ops"] <= 1.10 * orc_post["ops"],
        "F5": (agg("USAGE")["ops"] <= 0.95 * agg("KEEP_ALL")["ops"]
               and agg("USAGE")["solve"] >= agg("BASE")["solve"]),
        "F6": fp_rate <= 0.02,
    }
    verdict = ("VOCABULARY_PRUNING_SUPPORTED" if all(F.values()) else
               "PARTIAL" if all(F[k] for k in ("F1", "F2", "F3", "F6")) else
               "NOT_SUPPORTED")
    out = {"schema": "cain42.rsi_oos5.results.v1", "status_line": STATUS,
           "study_id": pre["study_id"], "prereg_sha256": pre_sha,
           "rfc3161_verified": ts_ok, "rfc3161_tsa": tsa, "held_seeds": seeds,
           "libraries": pre["libraries"], "arms": pre["arms"],
           "stats": {a: agg(a) for a in pre["arms"]},
           "window": {"post_5_8": {a: agg(a, POST) for a in pre["arms"]},
                      "c_tasks": {a: agg(a, roles=C_ROLES) for a in pre["arms"]},
                      "warmup_1_4": {a: agg(a, {0, 1, 2, 3}) for a in pre["arms"]}},
           "fp": {"accepted": accepted, "wrong": fp, "rate": fp_rate},
           "flags": F, "verdict": verdict,
           "external_replications": 0, "raw_rows": rows}
    (OUT / "OOS5_RESULTS.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({"window": out["window"], "flags": F, "verdict": verdict,
                      "fp": out["fp"]}, indent=1))


if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "pilot":
    da, db = S.make_dev(S.DEV_A, "A"), S.make_dev(S.DEV_B, "B")
    la, _, _ = O.learn_library(da)
    lb, _, _ = O.learn_library(db)
    comps = make_composites(la, lb)
    cbr = {"C11": dict(comps)["C11"], "C22": dict(comps)["C22"], "_list": comps}
    rows = []
    for a in ("BASE", "KEEP_ALL", "ORACLE", "USAGE"):
        for s in (9501, 9502):
            rows += run_stream(a, make_stream(s, cbr, la, lb), la, lb, comps)
    import collections
    for a in ("BASE", "KEEP_ALL", "ORACLE", "USAGE"):
        for w, idx in (("post", {4, 5, 6, 7}), ("all", None), ("C", None)):
            rs = [r for r in rows if r["arm"] == a and (idx is None or r["idx"] in idx)
                  and (w != "C" or r["role"] in C_ROLES)]
            print(a, w, round(st.fmean(r["solve"] for r in rs), 3),
                  round(st.fmean(r["ops"] for r in rs), 0),
                  sorted({r["vocab_size"] for r in rs}))
elif __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "run":
    main()
