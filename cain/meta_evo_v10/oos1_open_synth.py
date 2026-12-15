"""RSI-OOS-1 — open-ended synthesis and compression-derived library learning.

Structural limitation addressed
-------------------------------
Every "invented" primitive so far (INV-1..6, PRIM-2..7, CROSS-INV-1, CROSS-DOM-1) was
selected from, or fitted inside, a finite catalog supplied by the experimenter. This study
asks two questions the prior line never asked:

  Q1 CONSTRUCTION: can the process construct a program that is in no supplied candidate
     list? Targets are latent programs; the synthesizer enumerates a typed grammar at solve
     time and returns a constructed expression.
  Q2 PRIMITIVE INVENTION: after solving development tasks, can it compress recurring
     sub-programs into a reusable library and search cheaper on fresh tasks from the same
     latent motifs -- versus a random library of equal size, and without harming a task
     drawn from an unseen motif?

Design
------
Typed DSL list[int] -> int. Atoms (13), unary list->list (12), binary int x int (5, over a
6-atom subset). Latent motif families are fixed 2-stage chains:
  M1 = win3_sum after diff1      M2 = sign after abs_diff1
  M3 = mod3 after prefix_sum     M4 = parity_mask after sort_asc  (UNSEEN in development)

Targets: A(motif(x)) and B(A1(x), A2(u(x))). Targets are filtered at construction time so
no depth-1 expression (atom, atom-after-one-unary) matches the visible examples.

Search (sound, no approximate dedup): meet-in-the-middle over unary chains. Each chain is
evaluated once per example and shared across all atoms, so ops are charged as primitive
applications (chain steps + atom), not per whole-expression invocation. MDL order: shorter
chains first, then declared name order.

Arms:
  CATALOG       : exhaustive depth-1 space (atom, atom-after-one-unary) -- manipulation check
  SYNTH         : sound depth-3 grammar search (chains of length <=2, plus one binary form)
  SYNTH_LIB     : same, plus motifs learned from SOLVED dev tasks (frequency >= 3, top 3)
  SYNTH_RLIB    : same, plus a random 2-stage library of equal size (specificity control)
  RANDOM_SEARCH : uniform random expression sampling at SYNTH-matched ops (descriptive bound)
  ENGINE        : strongest prior baseline, v4 empty-library engine, all levers, 500 ops

Hypotheses (frozen before held seeds):
  M1 CATALOG solve == 0                    (manipulation check)
  H1 SYNTH solve >= 0.95
  H2 on motifs promoted into the library: SYNTH_LIB solve >= SYNTH solve and
     SYNTH_LIB ops <= 0.75 * SYNTH ops
  H3 on those same tasks: SYNTH_LIB ops < SYNTH_RLIB ops (specificity)
  H4 unseen motif M4: SYNTH_LIB solve == SYNTH_RLIB solve and
     SYNTH_LIB ops <= 1.10 * SYNTH_RLIB ops (no negative transfer)
  H5 accepted-but-hidden-wrong rate <= 0.02
Decision: CONSTRUCTION_AND_LIBRARY_SUPPORTED iff M1,H1,H2,H3,H4,H5;
CONSTRUCTION_SUPPORTED iff M1,H1,H5; PARTIAL iff M1; else NOT_SUPPORTED.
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
from collections import OrderedDict, Counter

REPO = pathlib.Path("/root/cain-studio-platform")
sys.path.insert(0, str(REPO))

from cain.meta_evo_v3.phase4_rsi_so2 import get_drand_beacon, tsr_stamp  # noqa: E402
from cain.meta_evo_v10 import comp2_depth3 as C  # noqa: E402
from cain.meta_evo_v4.blinded_evaluator_v4 import IndependentBlindedEvaluatorV4  # noqa: E402

OUT = REPO / "CAIN42_RSI_OOS1_OPEN_SYNTHESIS_2026-12-13"
STATUS = "AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"
LEVERS = {k: True for k in C.KEYS}
DEV = (12001, 12002, 12003, 12004, 12005, 12006)
N_HELD = 16


def ev(fn, x):
    try:
        return fn(x)
    except Exception:
        return 0


def eb(fn, a, b):
    try:
        return fn(a, b)
    except Exception:
        return 0


ATOMS: "OrderedDict[str, callable]" = OrderedDict([
    ("sum", lambda x: sum(x)),
    ("max", lambda x: max(x) if x else 0),
    ("min", lambda x: min(x) if x else 0),
    ("len", lambda x: len(x)),
    ("first", lambda x: x[0] if x else 0),
    ("last", lambda x: x[-1] if x else 0),
    ("distinct", lambda x: len(set(x))),
    ("count_pos", lambda x: sum(1 for v in x if v > 0)),
    ("count_neg", lambda x: sum(1 for v in x if v < 0)),
    ("count_even", lambda x: sum(1 for v in x if v % 2 == 0)),
    ("max_abs", lambda x: max((abs(v) for v in x), default=0)),
    ("sign_changes", lambda x: sum(1 for i in range(1, len(x)) if (x[i] > 0) != (x[i - 1] > 0))),
    ("longest_run", lambda x: max((len(list(g)) for _, g in itertools.groupby(x)), default=0)),
])

UNARY: "OrderedDict[str, callable]" = OrderedDict([
    ("diff1", lambda x: [x[i + 1] - x[i] for i in range(len(x) - 1)]),
    ("abs_diff1", lambda x: [abs(x[i + 1] - x[i]) for i in range(len(x) - 1)]),
    ("sign", lambda x: [1 if v > 0 else (-1 if v < 0 else 0) for v in x]),
    ("prefix_sum", lambda x: list(itertools.accumulate(x))),
    ("win3_sum", lambda x: [sum(x[i:i + 3]) for i in range(max(0, len(x) - 2))]),
    ("sort_asc", lambda x: sorted(x)),
    ("reverse", lambda x: list(reversed(x))),
    ("square", lambda x: [v * v for v in x]),
    ("negate", lambda x: [-v for v in x]),
    ("nz_filter", lambda x: [v for v in x if v != 0]),
    ("parity_mask", lambda x: [v % 2 for v in x]),
    ("mod3", lambda x: [v % 3 for v in x]),
])

BIN_ATOMS = ("sum", "max", "min", "len", "first", "last")
BIN: "OrderedDict[str, callable]" = OrderedDict([
    ("add", lambda a, b: a + b),
    ("sub", lambda a, b: a - b),
    ("absdiff", lambda a, b: abs(a - b)),
    ("max2", lambda a, b: max(a, b)),
    ("mul", lambda a, b: a * b),
])

MOTIFS = {
    "M1": ("diff1", "win3_sum"),
    "M2": ("abs_diff1", "sign"),
    "M3": ("prefix_sum", "mod3"),
    "M4": ("sort_asc", "parity_mask"),  # unseen in development
}


def _seq(fns):
    def f(x):
        v = x
        for fn in fns:
            v = fn(v)
        return v
    return f


def catalyst(atom, chain):
    def f(x):
        v = x
        for fn in chain:
            v = fn(v)
        return atom(v)
    return f


def build_chains(unary):
    """Deterministic chain list: (), (u,), (v,u)."""
    out = [((), lambda x: x)]
    for un, uf in unary.items():
        out.append(((un,), uf))
    for vn, vf in unary.items():
        for un, uf in unary.items():
            out.append(((vn, un), _seq([vf, uf])))
    return out


DEPTH1_NODES = 2


# ---------------- targets ----------------
def _gen_lists(rng, n, lo=6, hi=14):
    xs = [[rng.randint(-20, 20) for _ in range(rng.randint(lo, hi))] for _ in range(n)]
    xs += [[0], [1, 1, 1], [-1, 2, -3, 4], [5, -5, 5, -5]]
    return xs


def _matches_visible(expr, task):
    return (all(ev(expr, x) == y for x, y in task["train"])
            and all(ev(expr, x) == y for x, y in task["test"]))


def _depth1_space():
    out = []
    for an, af in ATOMS.items():
        out.append(catalyst(af, []))
        for un, uf in UNARY.items():
            out.append(catalyst(af, [uf]))
    return out


DEPTH1 = _depth1_space()


def _mk(seed, tid, role):
    rng = random.Random(f"oos1|{seed}|{tid}|{role}")
    if role == "bin":
        bn = rng.choice(list(BIN))
        a1n = rng.choice(BIN_ATOMS)
        a2n = rng.choice(BIN_ATOMS)
        u = rng.choice(list(UNARY))
        fn = lambda x, b=BIN[bn], a1=ATOMS[a1n], a2=ATOMS[a2n], u=UNARY[u]: b(a1(x), a2(u(x)))
        meta = {"motif": None, "shape": "bin", "desc": f"{bn}({a1n},{a2n}({u}))"}
    else:
        v, u = MOTIFS[role]
        an = rng.choice(list(ATOMS))
        fn = lambda x, a=ATOMS[an], v=UNARY[v], u=UNARY[u]: a(u(v(x)))
        meta = {"motif": role, "shape": "d3", "desc": f"{an}({u}({v}))"}
    conv = lambda xs: [(x, ev(fn, x)) for x in xs]
    tr = conv(_gen_lists(rng, 10))
    va = conv(_gen_lists(rng, 3))
    te = conv(_gen_lists(rng, 3))
    hi = conv(_gen_lists(rng, 5, lo=15, hi=20))
    if len({y for _, y in hi}) < 2:
        return _mk(seed, tid + 1000, role)
    task = {"task_id": f"oos1:{seed}:{tid}", "domain": "sequential", "tier": 4,
            "out_type": "int", "train": tr, "adv": te[:1], "test": va,
            "hidden_eval": hi, **meta}
    if any(_matches_visible(f, task) for f in DEPTH1):
        return _mk(seed, tid + 2000, role)
    return task


def make_tasks(seeds, dev=False):
    tasks = []
    for s in seeds:
        roles = (["M1", "M2", "M3", "M1"] + ["bin", "bin"]) if dev else \
                (["M1", "M2", "M3", "M4"] + ["bin", "bin"])
        for i, r in enumerate(roles):
            tasks.append(_mk(s, i, r))
    return tasks


# ---------------- sound synthesis ----------------
def synth(task, unary, ops):
    train, val, hid = task["train"], task["test"], task["hidden_eval"]
    chains = build_chains(unary)
    for names, cf in sorted(chains, key=lambda z: (len(z[0]), z[0])):
        ops[0] += len(names) * len(train)
        outs = [ev(cf, x) for x, _ in train]
        for an, af in ATOMS.items():
            ops[0] += len(train)
            if all(ev(af, o) == y for o, (_, y) in zip(outs, train)):
                ops[0] += len(val)
                if all(ev(af, ev(cf, x)) == y for x, y in val):
                    ops[0] += len(hid)
                    ok = all(ev(af, ev(cf, x)) == y for x, y in hid)
                    name = an if not names else f"{an}({'+'.join(names)})"
                    return name, True, (0 if ok else 1)
    for bn, bf in BIN.items():
        for a1n in BIN_ATOMS:
            a1f = ATOMS[a1n]
            for un, uf in unary.items():
                for a2n in BIN_ATOMS:
                    a2f = ATOMS[a2n]
                    ops[0] += 2 * len(train)
                    if all(eb(bf, ev(a1f, x), ev(a2f, ev(uf, x))) == y for x, y in train):
                        ops[0] += len(val)
                        if all(eb(bf, ev(a1f, x), ev(a2f, ev(uf, x))) == y for x, y in val):
                            ops[0] += len(hid)
                            ok = all(eb(bf, ev(a1f, x), ev(a2f, ev(uf, x))) == y
                                     for x, y in hid)
                            return f"{bn}({a1n},{a2n}({un}))", True, (0 if ok else 1)
    return None, False, 0


def random_search(task, unary, ops, budget):
    """Uniform random expression sampling at a matched ops budget (descriptive bound)."""
    train, val, hid = task["train"], task["test"], task["hidden_eval"]
    chains = build_chains(unary)
    rng = random.Random(f"rand|{task['task_id']}")
    while ops[0] < budget:
        names, cf = chains[rng.randrange(len(chains))]
        an, af = list(ATOMS.items())[rng.randrange(len(ATOMS))]
        ops[0] += (len(names) + 1) * len(train)
        if all(ev(af, ev(cf, x)) == y for x, y in train):
            ops[0] += len(val)
            if all(ev(af, ev(cf, x)) == y for x, y in val):
                ops[0] += len(hid)
                ok = all(ev(af, ev(cf, x)) == y for x, y in hid)
                return f"{an}({'+'.join(names)})", True, (0 if ok else 1)
    return None, False, 0


def engine(task, budget=500):
    evl = IndependentBlindedEvaluatorV4()
    r = C.E.attempt_empty_library_discovery_v4(
        task, dict(LEVERS), budget, random.Random(f"oos1|eng|{task['task_id']}"),
        evaluator=evl, blind_id=evl.blind_arm_id("OOS1"))
    return bool(r["solved"]), r["total_ops"], r["false_positives"]


# ---------------- library learning ----------------
def learn_library(dev_tasks, n_promote=3):
    cnt = Counter()
    solved = 0
    for t in dev_tasks:
        ops = [0]
        name, acc, _ = synth(t, UNARY, ops)
        if acc:
            solved += 1
            if name and "(" in name and "+" in name:
                inner = name[name.index("(") + 1:-1]
                if "+" in inner:
                    cnt[inner] += 1
    lib = [m for m, n in cnt.most_common(n_promote) if n >= 3]
    return lib, solved, dict(cnt)


def _with_lib(fns):
    u = OrderedDict(UNARY)
    for n in fns:
        parts = n.split("+")
        u[parts[0] + "+" + parts[1]] = _seq([UNARY[p] for p in parts])
    return u


# ---------------- jobs ----------------
def eval_task(arm, task, lib_names, rand_names, budget=None):
    ops = [0]
    if arm == "CATALOG":
        exprs = DEPTH1
        hit = False
        for f in exprs:
            ops[0] += len(task["train"])
            if all(ev(f, x) == y for x, y in task["train"]):
                ops[0] += len(task["test"])
                if all(ev(f, x) == y for x, y in task["test"]):
                    ops[0] += len(task["hidden_eval"])
                    ok = all(ev(f, x) == y for x, y in task["hidden_eval"])
                    hit = True
                    fp = 0 if ok else 1
                    break
        if not hit:
            return {"arm": arm, "task": task["task_id"], "motif": task["motif"],
                    "shape": task["shape"], "solve": 0.0, "ops": ops[0], "fp": 0,
                    "program": None}
        return {"arm": arm, "task": task["task_id"], "motif": task["motif"],
                "shape": task["shape"], "solve": 1.0, "ops": ops[0], "fp": fp,
                "program": "depth1"}
    if arm == "ENGINE":
        ok, o, fp = engine(task)
        return {"arm": arm, "task": task["task_id"], "motif": task["motif"],
                "shape": task["shape"], "solve": 1.0 if ok else 0.0, "ops": o, "fp": fp,
                "program": None}
    if arm == "RANDOM_SEARCH":
        name, acc, fp = random_search(task, UNARY, ops, budget or 30000)
        return {"arm": arm, "task": task["task_id"], "motif": task["motif"],
                "shape": task["shape"], "solve": 1.0 if acc else 0.0, "ops": ops[0],
                "fp": fp, "program": name}
    if arm == "SYNTH":
        u = UNARY
    elif arm == "SYNTH_LIB":
        u = _with_lib(lib_names)
    elif arm == "SYNTH_RLIB":
        u = _with_lib(rand_names)
    else:
        raise ValueError(arm)
    name, acc, fp = synth(task, u, ops)
    return {"arm": arm, "task": task["task_id"], "motif": task["motif"],
            "shape": task["shape"], "solve": 1.0 if acc else 0.0, "ops": ops[0],
            "fp": fp, "program": name}


def _job(args):
    return eval_task(*args)


def summarize(rows):
    arms = sorted({r["arm"] for r in rows})
    out = {}
    for a in arms:
        rs = [r for r in rows if r["arm"] == a]
        d = {"solve": st.fmean(r["solve"] for r in rs),
             "ops": st.fmean(r["ops"] for r in rs),
             "fp": sum(r["fp"] for r in rs),
             "accepted": sum(1 for r in rs if r["solve"] > 0), "n": len(rs)}
        for k in ("M1", "M2", "M3", "M4"):
            sub = [r["solve"] for r in rs if r["motif"] == k]
            d[k] = st.fmean(sub) if sub else None
        out[a] = d
    return out


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    dev_tasks = make_tasks(DEV, dev=True)
    lib_names, dev_solved, stage_counts = learn_library(dev_tasks)
    rng = random.Random("oos1|randlib")
    pool = [f"{a}+{b}" for a, b in itertools.permutations(UNARY, 2)
            if f"{a}+{b}" not in lib_names]
    rand_names = rng.sample(pool, len(lib_names))
    print("dev solved", dev_solved, "/", len(dev_tasks), "lib", lib_names,
          "rand", rand_names, flush=True)

    beacon = get_drand_beacon()
    bb = bytes.fromhex(beacon["randomness"])
    seeds, i = [], 0
    while len(seeds) < N_HELD:
        s = int.from_bytes(hashlib.sha256(bb + b"|oos1|" + i.to_bytes(4, "big")).digest()[:4],
                           "big") % 90000 + 21000
        if s not in seeds:
            seeds.append(s)
        i += 1
    held = make_tasks(seeds)

    pre = {"schema": "cain42.rsi_oos1.preregistration.v1", "status_line": STATUS,
           "organization": "FIRME AI CORPORATION", "study_id": "RSI-OOS-1",
           "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "question": "Can the process construct programs outside any supplied catalog, and "
                       "invent a reusable primitive vocabulary by compressing solved tasks?",
           "dsl": {"atoms": list(ATOMS), "unary": list(UNARY), "binary": list(BIN),
                   "binary_atoms": list(BIN_ATOMS)},
           "motifs": {k: list(v) for k, v in MOTIFS.items()},
           "targets": {"roles_dev": ["M1", "M2", "M3", "M1", "bin", "bin"],
                       "roles_held": ["M1", "M2", "M3", "M4", "bin", "bin"],
                       "dev_seeds": list(DEV), "held_seeds": seeds, "per_seed": 6,
                       "hidden_lengths": [15, 20],
                       "constraint": "no depth-1 expression matches train+val"},
           "search": {"order": "MDL (chain length asc, then name)",
                      "ops_unit": "primitive application per example"},
           "library_learning": {"dev_solved": dev_solved, "stage_counts": stage_counts,
                                "promoted": lib_names, "random_control": rand_names,
                                "rule": "promote 2-stage chains in >=3 solved dev tasks, top 3"},
           "arms": ["CATALOG", "SYNTH", "SYNTH_LIB", "SYNTH_RLIB", "RANDOM_SEARCH", "ENGINE"],
           "hypotheses": {
               "M1": "CATALOG held solve == 0",
               "H1": "SYNTH held solve >= 0.95",
               "H2": "on promoted motifs: SYNTH_LIB solve >= SYNTH solve and "
                     "SYNTH_LIB ops <= 0.75 * SYNTH ops",
               "H3": "on promoted motifs: SYNTH_LIB ops < SYNTH_RLIB ops",
               "H4": "unseen M4: SYNTH_LIB solve == SYNTH_RLIB solve and "
                     "SYNTH_LIB ops <= 1.10 * SYNTH_RLIB ops",
               "H5": "accepted-but-hidden-wrong rate <= 0.02",
           },
           "decision": "CONSTRUCTION_AND_LIBRARY_SUPPORTED iff M1,H1,H2,H3,H4,H5; "
                       "CONSTRUCTION_SUPPORTED iff M1,H1,H5; PARTIAL iff M1; else NOT_SUPPORTED.",
           "compute_limit": "dev 6 seeds x 6 tasks (library learning); held 16 seeds x 6 tasks "
                            "x 6 arms; every primitive application charged.",
           "randomness_beacon": beacon,
           "code_hashes": {f: hashlib.sha256((REPO / f).read_bytes()).hexdigest() for f in (
               "cain/meta_evo_v10/oos1_open_synth.py",
               "cain/meta_evo_v4/empty_lib_engine_v4.py")}}
    pp = OUT / "OOS1_PREREGISTRATION.json"
    pp.write_text(json.dumps(pre, indent=1) + "\n")
    ts_ok, tsa = tsr_stamp(pp)
    pre_sha = hashlib.sha256(pp.read_bytes()).hexdigest()
    print("prereg", pre_sha[:16], "rfc3161", ts_ok, flush=True)

    base_arms = ("CATALOG", "SYNTH", "SYNTH_LIB", "SYNTH_RLIB", "ENGINE")
    jobs = [(a, t, lib_names, rand_names) for a in base_arms for t in held]
    with mp.get_context("fork").Pool(8, maxtasksperchild=8) as p:
        rows = p.map(_job, jobs, chunksize=1)
    syn_ops = {r["task"]: r["ops"] for r in rows if r["arm"] == "SYNTH"}
    rjobs = [("RANDOM_SEARCH", t, lib_names, rand_names, syn_ops[t["task_id"]]) for t in held]
    with mp.get_context("fork").Pool(8, maxtasksperchild=8) as p:
        rows += p.map(_job, rjobs, chunksize=1)
    stats = summarize(rows)
    accepted = sum(s["accepted"] for s in stats.values())
    fp = sum(s["fp"] for s in stats.values())
    fp_rate = fp / max(1, accepted)

    def sub(arm, motifs=None):
        rs = [r for r in rows if r["arm"] == arm and (motifs is None or r["motif"] in motifs)]
        return {"solve": st.fmean(r["solve"] for r in rs),
                "ops": st.fmean(r["ops"] for r in rs), "n": len(rs)}

    promoted = set(lib_names)
    promoted_motifs = {k for k, v in MOTIFS.items() if "+".join(v) in promoted}
    if not promoted_motifs:
        promoted_motifs = set(MOTIFS) - {"M4"}
    pm = promoted_motifs
    lib_p, syn_p, rlib_p = sub("SYNTH_LIB", pm), sub("SYNTH", pm), sub("SYNTH_RLIB", pm)
    lib_m4, rlib_m4 = sub("SYNTH_LIB", {"M4"}), sub("SYNTH_RLIB", {"M4"})
    F = {
        "M1": stats["CATALOG"]["solve"] == 0.0,
        "H1": stats["SYNTH"]["solve"] >= 0.95,
        "H2": lib_p["solve"] >= syn_p["solve"] and lib_p["ops"] <= 0.75 * syn_p["ops"],
        "H3": lib_p["ops"] < rlib_p["ops"],
        "H4": lib_m4["solve"] == rlib_m4["solve"] and lib_m4["ops"] <= 1.10 * rlib_m4["ops"],
        "H5": fp_rate <= 0.02,
    }
    verdict = ("CONSTRUCTION_AND_LIBRARY_SUPPORTED" if all(F.values()) else
               "CONSTRUCTION_SUPPORTED" if (F["M1"] and F["H1"] and F["H5"]) else
               "PARTIAL" if F["M1"] else "NOT_SUPPORTED")
    out = {"schema": "cain42.rsi_oos1.results.v1", "status_line": STATUS,
           "study_id": pre["study_id"], "prereg_sha256": pre_sha,
           "rfc3161_verified": ts_ok, "rfc3161_tsa": tsa, "held_seeds": seeds,
           "library": {"promoted": lib_names, "random_control": rand_names,
                       "stage_counts": stage_counts, "dev_solved": dev_solved,
                       "promoted_motifs": sorted(pm)},
           "space_sizes": {"catalog": len(DEPTH1),
                           "full_expressions": len(ATOMS) * (1 + len(UNARY) + len(UNARY) ** 2)
                           + len(BIN) * len(BIN_ATOMS) ** 2 * len(UNARY)},
           "stats": stats,
           "contrasts": {"promoted": {"lib": lib_p, "synth": syn_p, "rlib": rlib_p},
                         "m4": {"lib": lib_m4, "rlib": rlib_m4}},
           "fp": {"accepted": accepted, "wrong": fp, "rate": fp_rate},
           "flags": F, "verdict": verdict,
           "external_replications": 0, "raw_rows": rows}
    (OUT / "OOS1_RESULTS.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({"stats": stats, "contrasts": out["contrasts"], "flags": F,
                      "verdict": verdict, "fp": out["fp"]}, indent=1))


if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "pilot":
    dev = make_tasks((9001, 9002, 9003), dev=True)
    ln, ds, sc = learn_library(dev)
    rn = [f"{a}+{b}" for a, b in itertools.permutations(UNARY, 2) if f"{a}+{b}" not in ln][:len(ln)]
    print("pilot dev solved", ds, "/", len(dev), "lib", ln, "stages", sc)
    held = make_tasks((9101, 9102, 9103, 9104))
    rows = [_job((a, t, ln, rn)) for a in
            ("CATALOG", "SYNTH", "SYNTH_LIB", "SYNTH_RLIB", "RANDOM_SEARCH", "ENGINE")
            for t in held]
    print(json.dumps(summarize(rows), indent=1))
elif __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "run":
    main()
