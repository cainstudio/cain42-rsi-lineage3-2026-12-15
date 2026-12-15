"""RSI-CROSS-INV-1 — can the invention process transfer to a graph domain?

Every invented primitive so far operates on sequences (length-gated scaling, global-context
masks over a sequence). The open generalization question is whether the same
synthesis-and-novelty procedure can invent a primitive for a **structurally different**
input type: graphs.

Capability gaps (graph (adj, vals, _)):
  G2_hop1_max : sum of vals in the 1-hop neighborhood of the max-valued node
  G3_hop2_min : sum of vals in the 2-hop neighborhood of the min-valued node
  G4_hop1_count_max : number of nodes in the 1-hop neighborhood of the max node

Synthesis space (generic typed IR, no task names):
  aggregate in {max,min}; mask in {eq,ge,le}; neighborhood in {self,1-hop,2-hop};
  reduce in {sum,count,max}  -> 54 programs. Fit on train+adv+test; hidden is scoring-only.

Validity gate (structural): zero matches among the engine's graph fixpoint candidates and
all graph single-stage IR programs on train+adv+test; the synthesis space fits. The engine
budget outcome is measured (H1), not used to admit tasks.

Arms: BASE (1000), BASE_8X (8000), SYNTH, RAND (random program), ABLATE (same cost, no
primitive). Held: 12 fresh seeds x 3 families x 2 graph variants.

Preregistered:
  H1 GAP    BASE_8X <= 0.10
  H2        SYNTH >= 0.80
  H3        SYNTH > RAND (seed-level sign test p<0.05)
  H4        SYNTH > ABLATE (p<0.05)
  H5 NOVEL  zero catalog/IR matches on every admitted task
  H6 COST   SYNTH mean ops <= 2.0 * BASE_8X mean ops
Decision: CROSS_DOMAIN_PRIMITIVE_INVENTED iff H1-H6; PARTIAL iff H1,H2,H5;
NOT_SUPPORTED otherwise.
Constructed graph family; one host; 0 model calls; external replications 0.
"""
from __future__ import annotations

import hashlib
import json
import math
import multiprocessing as mp
import pathlib
import random
import statistics as st
import sys
import time

REPO = pathlib.Path("/root/cain-studio-platform")
sys.path.insert(0, str(REPO))

from cain.meta_evo_v3.phase4_rsi_so2 import get_drand_beacon, tsr_stamp  # noqa: E402
from cain.meta_evo_v4 import empty_lib_engine_v4 as E  # noqa: E402
from cain.meta_evo_v4.blinded_evaluator_v4 import IndependentBlindedEvaluatorV4  # noqa: E402
from cain.ksr81r import micro_ir as IR  # noqa: E402

OUT = REPO / "CAIN42_RSI_CROSSINV1_GRAPH_2026-12-13"
STATUS = "AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"
N_HELD = 12
B, B8 = 1000, 8000
FAMS = ("G2_hop1_max", "G3_hop2_min", "G4_hop1_count_max")
VARIANTS = (0, 1)
IR_SPACE = IR.enumerate_single_stage_space("graph", "int")


def _bfs(adj, src):
    d = {src: 0}
    q = [src]
    for u in q:
        for v in adj[u]:
            if v not in d:
                d[v] = d[u] + 1
                q.append(v)
    return d


def _nbhd(adj, seeds, hops):
    S = set(seeds)
    for _ in range(hops):
        S |= {v for u in list(S) for v in adj[u]}
    return S


def _make_graph(rng, n):
    adj = [set() for _ in range(n)]
    for i in range(1, n):
        j = rng.randrange(i)
        adj[i].add(j); adj[j].add(i)
    for _ in range(rng.randint(0, n)):
        i, j = rng.sample(range(n), 2)
        adj[i].add(j); adj[j].add(i)
    return [sorted(s) for s in adj], [rng.randint(-9, 9) for _ in range(n)]


def target(fam, xs):
    adj, vals = xs[0], xs[1]
    if fam == "G2_hop1_max":
        a = max(vals)
        S = _nbhd(adj, {i for i, v in enumerate(vals) if v == a}, 1)
        return sum(vals[i] for i in S)
    if fam == "G3_hop2_min":
        a = min(vals)
        S = _nbhd(adj, {i for i, v in enumerate(vals) if v == a}, 2)
        return sum(vals[i] for i in S)
    if fam == "G4_hop1_count_max":
        a = max(vals)
        return len(_nbhd(adj, {i for i, v in enumerate(vals) if v == a}, 1))
    raise KeyError(fam)


AGGS = {"max": max, "min": min}
MASKS = {"eq": lambda v, a: v == a, "ge": lambda v, a: v >= a, "le": lambda v, a: v <= a}
REDS = {"sum": lambda vs: sum(vs), "count": lambda vs: len(vs),
        "max": lambda vs: max(vs) if vs else 0}
PROGRAMS = {}
for _a, _af in AGGS.items():
    for _m, _mf in MASKS.items():
        for _h in (0, 1, 2):
            for _r, _rf in REDS.items():
                def _fn(xs, _af=_af, _mf=_mf, _h=_h, _rf=_rf):
                    adj, vals = xs[0], xs[1]
                    agg = _af(vals)
                    seeds = {i for i, v in enumerate(vals) if _mf(v, agg)}
                    S = _nbhd(adj, seeds, _h)
                    return _rf([vals[i] for i in S])
                PROGRAMS[(_a, _m, _h, _r)] = _fn


def build(fam, seed, vid):
    rng = random.Random(f"crossinv1|{fam}|{seed}|{vid}")
    n = (6, 8, 10)[vid]
    parts = {}
    for name, k in (("train", 8), ("val", 4), ("adv", 4), ("test", 6), ("hidden_eval", 8)):
        ps = []
        while len(ps) < k:
            adj, vals = _make_graph(rng, n)
            xs = (adj, vals, 0)
            try:
                y = target(fam, xs)
            except Exception:
                continue
            if any(xs[0] == a and xs[1] == b for (a, b, _), _ in ps):
                continue
            ps.append((xs, y))
        parts[name] = ps
    return {"task_id": f"crossinv1:{fam}:{seed}:{vid}", "domain": "graph", "tier": 5,
            "out_type": "int", **parts}


def novelty(task):
    chk = task["train"] + task["val"] + task["adv"] + task["test"]
    n = 0
    for _name, fn in E.GRAPH_FIX_CANDS:
        try:
            if all(fn(x) == y for x, y in chk):
                n += 1
        except Exception:
            pass
    for p in IR_SPACE:
        try:
            if all(IR.run_micro_program(p, x) == y for x, y in chk):
                n += 1
        except Exception:
            pass
    return n


def fit(task):
    chk = task["train"] + task["adv"] + task["test"]
    ops = 0
    for key, fn in PROGRAMS.items():
        ok = True
        for x, y in chk:
            ops += 1
            try:
                if fn(x) != y:
                    ok = False
                    break
            except Exception:
                ok = False
                break
        if ok:
            return key, ops
    return None, ops


def engine(task, budget):
    ev = IndependentBlindedEvaluatorV4()
    r = E.attempt_empty_library_discovery_v4(
        task, {k: True for k in E.EL_LEVER_CATALOG}, budget,
        random.Random(f"crossinv1|eng|{task['task_id']}|{budget}"),
        evaluator=ev, blind_id=ev.blind_arm_id("CROSSINV1"))
    return bool(r["solved"]), r["total_ops"], r["false_positives"]


def _job(args):
    fam, seed, vid, arm = args
    t = build(fam, seed, vid)
    base, bo, bf = engine(t, B)
    b8, b8o, b8f = engine(t, B8)
    key, fops = fit(t)
    ok = False
    if key is not None:
        fn = PROGRAMS[key]
        ok = all(fn(x) == y for x, y in t["hidden_eval"])
    rng = random.Random(f"crossinv1|rand|{t['task_id']}")
    rkey = rng.choice(list(PROGRAMS))
    rf = PROGRAMS[rkey]
    rok = all(rf(x) == y for x, y in t["hidden_eval"])
    if arm == "BASE":
        solved, ops = base, bo
    elif arm == "BASE_8X":
        solved, ops = b8, b8o
    elif arm == "SYNTH":
        solved, ops = (base or ok), bo + fops
    elif arm == "RAND":
        solved, ops = (base or rok), bo + fops
    else:  # ABLATE
        solved, ops = base, bo + fops
    return {"fam": fam, "seed": seed, "vid": vid, "arm": arm,
            "solve": 1.0 if solved else 0.0, "ops": ops,
            "novelty": novelty(t), "fp": bf + b8f}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    beacon = get_drand_beacon()
    bb = bytes.fromhex(beacon["randomness"])
    seeds, i = [], 0
    while len(seeds) < N_HELD:
        s = int.from_bytes(hashlib.sha256(bb + b"|crossinv1|" + i.to_bytes(4, "big")).digest()[:4],
                           "big") % 90000 + 10600
        if s not in seeds:
            seeds.append(s)
        i += 1
    pre = {"schema": "cain42.rsi_crossinv1.preregistration.v1", "status_line": STATUS,
           "organization": "FIRME AI CORPORATION", "study_id": "RSI-CROSS-INV-1-GRAPH",
           "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "question": "Can the synthesis-and-novelty invention procedure invent a primitive "
                       "for a graph domain, a structurally different input type?",
           "families": list(FAMS), "variants": list(VARIANTS), "held_seeds": seeds,
           "budgets": {"BASE": B, "BASE_8X": B8},
           "validity_gate": "zero graph fixpoint/IR matches on visible; synthesis fits. "
                            "Engine budget is an outcome, not a gate.",
           "arms": ["BASE", "BASE_8X", "SYNTH", "RAND", "ABLATE"],
           "hypotheses": {"H1": "BASE_8X <= 0.10", "H2": "SYNTH >= 0.80",
                          "H3": "SYNTH > RAND p<0.05", "H4": "SYNTH > ABLATE p<0.05",
                          "H5": "zero novelty matches on every task",
                          "H6": "SYNTH ops <= 2.0 * BASE_8X ops"},
           "decision": "CROSS_DOMAIN_PRIMITIVE_INVENTED iff H1-H6; PARTIAL iff H1,H2,H5; "
                       "NOT_SUPPORTED otherwise.",
           "randomness_beacon": beacon,
           "code_hashes": {f: hashlib.sha256((REPO / f).read_bytes()).hexdigest() for f in
                           ("cain/meta_evo_v10/crossinv1_graph.py",
                            "cain/meta_evo_v4/empty_lib_engine_v4.py",
                            "cain/ksr81r/micro_ir.py")}}
    pp = OUT / "CROSSINV1_PREREGISTRATION.json"
    pp.write_text(json.dumps(pre, indent=1) + "\n")
    ts_ok, tsa = tsr_stamp(pp)
    pre_sha = hashlib.sha256(pp.read_bytes()).hexdigest()
    print("prereg", pre_sha[:16], "rfc3161", ts_ok, flush=True)

    jobs = [(f, s, v, a) for f in FAMS for s in seeds for v in VARIANTS
            for a in ("BASE", "BASE_8X", "SYNTH", "RAND", "ABLATE")]
    with mp.get_context("fork").Pool(8, maxtasksperchild=20) as p:
        rows = p.map(_job, jobs, chunksize=1)
    by = {}
    for r in rows:
        by.setdefault(r["arm"], []).append(r)

    def mean(a, f="solve"):
        return st.fmean(r[f] for r in by[a])

    def sign(a, b):
        w = sum(1 for s in seeds if st.fmean(r[a] for r in by[a] if r["seed"] == s) >
                 st.fmean(r[b] for r in by[b] if r["seed"] == s))
        l = sum(1 for s in seeds if st.fmean(r[a] for r in by[a] if r["seed"] == s) <
                 st.fmean(r[b] for r in by[b] if r["seed"] == s))
        n = w + l
        return {"wins": w, "losses": l,
                "p": 1.0 if n == 0 else sum(math.comb(n, k) for k in range(w, n + 1)) / 2 ** n}

    s3, s4 = sign("SYNTH", "RAND"), sign("SYNTH", "ABLATE")
    F = {
        "H1": mean("BASE_8X") <= 0.10,
        "H2": mean("SYNTH") >= 0.80,
        "H3": mean("SYNTH") > mean("RAND") and s3["p"] < 0.05,
        "H4": mean("SYNTH") > mean("ABLATE") and s4["p"] < 0.05,
        "H5": all(r["novelty"] == 0 for r in by["SYNTH"]),
        "H6": mean("SYNTH", "ops") <= 2.0 * mean("BASE_8X", "ops"),
    }
    verdict = ("CROSS_DOMAIN_PRIMITIVE_INVENTED" if all(F.values()) else
               "PARTIAL" if (F["H1"] and F["H2"] and F["H5"]) else "NOT_SUPPORTED")
    out = {"schema": "cain42.rsi_crossinv1.results.v1", "status_line": STATUS,
           "study_id": pre["study_id"], "prereg_sha256": pre_sha,
           "rfc3161_verified": ts_ok, "rfc3161_tsa": tsa,
           "held_seeds": seeds, "mean": {a: mean(a) for a in by},
           "ops": {a: mean(a, "ops") for a in by},
           "sign": {"H3": s3, "H4": s4}, "flags": F, "verdict": verdict,
           "n_rows": len(rows), "external_replications": 0, "raw_rows": rows}
    (OUT / "CROSSINV1_RESULTS.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({k: out[k] for k in ("mean", "ops", "sign", "flags", "verdict")}, indent=1))


if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "run":
    main()
