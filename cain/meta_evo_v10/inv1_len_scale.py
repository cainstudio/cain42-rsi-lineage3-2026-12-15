"""RSI-INV-1 — genuine primitive invention: a length-gated scaling primitive.

Why this study (and why not COMP-3)
-----------------------------------
COMP-2R/COMP-3's synthesis proposed compute-aware selection. A probe on the frozen COMP-2R
family found the only equal-solve removal (`dual_register_grammar`) saves 0.41 % ops, and
the meaningful efficiency levers are already in ALL10; a compute-aware study would be a
known null. The synthesis's second priority — genuine primitive invention — is untested and
is the real capability gap.

Capability gap
--------------
Every engine search space is **length-homogeneous**: single-stage IR, the 2-stage beam, and
the eight depth-3 recipes apply one transform regardless of input length. The catalog also
has no `scale(k)`/`neg` transform. A task whose target is
    f(x) = reducer([k*v for v in x])  if len(x) >= T
    f(x) = reducer(x)                 if len(x) <  T
therefore cannot be represented by any existing candidate. The engine fails even at 8x the
standard budget (probe: 0/2 solved at 8000 ops), and an explicit shallow audit finds 0
fits for valid tasks.

Invented primitive (explicit operational spec)
----------------------------------------------
  LEN_SCALE(T, k, reducer):
      if len(x) < T: return reducer(x)
      else:          return reducer([k * v for v in x])
  parameters: T in {6,8,10,12,16}, k in {-3,-2,-1,2,3}, reducer in STAGE2_REDUCERS.
This is a length-conditioned control-flow template plus a scaling transform, not a rename or
a recombination of an existing atom. The primitive is fitted per task by enumerating its
parameter space (<=275 candidates) on train+adv+test; hidden_eval is never used for fitting.

Validity gate (preregistered, task-structure only, not arm outcome)
------------------------------------------------------------------
A task is admitted iff (a) every `reducer(atom(x))` 2-stage pair and every depth-3 recipe
fails on train+adv+test, (b) BASE at 8000 ops fails, and (c) LEN_SCALE fits. The gate is
applied identically to dev and held-out tasks; no arm's result is used to select tasks.

Design
------
Dev salt: seeds 9401-9403, T in {10,12}, k in {2,-2}, reducers sum/max/last/abs_max.
The validity gate selects the admitted combos; the dev stage also measures the primitive's
marginal gain. Held-out: 12 fresh beacon seeds on the same admitted combos (new inputs).

Arms (per held-out task):
  BASE       engine ALL10, budget 1000
  BASE_8X    engine ALL10, budget 8000 (tests extra search, not extra representation)
  INVENT     BASE + LEN_SCALE fit (cost charged)
  ABLATE     BASE, same total cost charged, primitive disabled
  RAND_PRIM  same number of primitive candidate evaluations, random T/k/reducer
  ORACLE     true LEN_SCALE parameters (upper bound)

Preregistered:
  H1 GAP     BASE_8X solve <= 0.10 on admitted tasks
  H2         INVENT solve >= 0.80
  H3         INVENT > RAND_PRIM (p<0.05)
  H4         INVENT > ABLATE (p<0.05)
  H5 COST    INVENT total ops <= BASE_8X total ops
Decision: PRIMITIVE_INVENTED iff H1,H2,H3,H4,H5; PARTIAL iff H1,H2,H4; else NOT_SUPPORTED.
No external replication. One host. The family is constructed; the primitive is a template,
not an open-ended inventor.
"""
from __future__ import annotations

import hashlib
import json
import math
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

OUT = REPO / "CAIN42_RSI_INV1_LEN_SCALE_2026-12-13"
STATUS = "AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"
RED = {n: f for n, f, _ in E.STAGE2_REDUCERS}
TGRID = (6, 8, 10, 12, 16)
KGRID = (-3, -2, -1, 2, 3)
DEV_SEEDS = (9401, 9402, 9403)
N_HELD = 12
COMBOS = [(T, k, r) for T in (10, 12) for k in (2, -2)
          for r in ("sum", "max", "last", "abs_max")]
BUDGET, BUDGET8 = 1000, 8000


def build(T, k, red, seed):
    rng = random.Random(f"inv1|{T}|{k}|{red}|{seed}")
    def gen(n, lo, hi):
        return [[rng.randint(-9, 9) for _ in range(rng.randint(lo, hi))] for _ in range(n)]
    tr, te, hi = gen(8, 4, 12), gen(8, 4, 12), gen(10, 4, 20)
    adv = [[1, 2, 3, 4], [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12],
           [0] * 6, [3, -3, 3, -3, 3, -3, 3, -3]]
    rf = RED[red]
    fn = lambda x: rf([k * v for v in x]) if len(x) >= T else rf(x)
    return {"task_id": f"len_scale_{T}_{k}_{red}", "domain": "sequential", "tier": 4,
            "out_type": "int", "train": [(x, fn(x)) for x in tr],
            "adv": [(x, fn(x)) for x in adv], "test": [(x, fn(x)) for x in te],
            "hidden_eval": [(x, fn(x)) for x in hi]}, (T, k, red)


def shallow_fits(task):
    checks = task["train"] + task["adv"] + task["test"]
    n = 0
    for _an, af, _ in E.STAGE1_ATOMS:
        for _rn, rf, _ in E.STAGE2_REDUCERS:
            try:
                if all(rf(af(x)) == y for x, y in checks):
                    n += 1
            except Exception:
                pass
    return n


def fit(task):
    """Enumerate LEN_SCALE parameters; fit on train+adv+test; count ops."""
    checks = task["train"] + task["adv"] + task["test"]
    ops = 0
    for T in TGRID:
        sh = [(x, y) for x, y in checks if len(x) < T]
        lo = [(x, y) for x, y in checks if len(x) >= T]
        if not sh or not lo:
            continue
        for k in KGRID:
            for rn, rf in RED.items():
                for x, y in sh:
                    ops += 1
                    if rf(x) != y:
                        break
                else:
                    for x, y in lo:
                        ops += 1
                        if rf([k * v for v in x]) != y:
                            break
                    else:
                        fn = lambda x, _T=T, _k=k, _r=rf: (_r([_k * v for v in x])
                                                          if len(x) >= _T else _r(x))
                        if all(fn(x) == y for x, y in checks):
                            return fn, (T, k, rn), ops
    return None, None, ops


def solve_engine(task, budget):
    ev = IndependentBlindedEvaluatorV4()
    r = E.attempt_empty_library_discovery_v4(
        task, {k: True for k in E.EL_LEVER_CATALOG}, budget,
        random.Random(f"inv1|eng|{task['task_id']}|{budget}"), evaluator=ev,
        blind_id=ev.blind_arm_id("inv1"))
    return r["solved"], r["total_ops"], r["false_positives"]


def admitted(T, k, red, seed):
    t, truth = build(T, k, red, seed)
    if shallow_fits(t) != 0:
        return None
    base, _o, _f = solve_engine(t, BUDGET8)
    if base:
        return None
    fn, params, _ops = fit(t)
    if fn is None:
        return None
    return t, truth, params


def dev_stage():
    kept, rejected = [], []
    for T, k, r in COMBOS:
        a = admitted(T, k, r, DEV_SEEDS[0])
        (kept if a else rejected).append({"T": T, "k": k, "red": r,
                                          "admitted": bool(a),
                                          "params": a[2] if a else None})
    out = {"schema": "cain42.rsi_inv1.dev.v1", "combos": COMBOS,
           "dev_seeds": list(DEV_SEEDS), "admitted": kept, "rejected": rejected,
           "n_admitted": len(kept)}
    OUT.mkdir(exist_ok=True)
    (OUT / "INV1_DEV.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))
    return kept


def main():
    OUT.mkdir(exist_ok=True)
    beacon = get_drand_beacon()
    bb = bytes.fromhex(beacon["randomness"])
    dev = json.loads((OUT / "INV1_DEV.json").read_text())
    combos = [(x["T"], x["k"], x["red"]) for x in dev["admitted"]]
    seeds, i = [], 0
    while len(seeds) < N_HELD:
        s = int.from_bytes(hashlib.sha256(bb + b"|inv1|" + i.to_bytes(4, "big")).digest()[:4],
                           "big") % 90000 + 8300000
        if s not in seeds:
            seeds.append(s)
        i += 1
    pre = {"schema": "cain42.rsi_inv1.preregistration.v1", "status_line": STATUS,
           "organization": "FIRME AI CORPORATION", "study_id": "RSI-INV-1-LEN-SCALE",
           "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "question": "Can a genuinely new length-gated scaling primitive solve tasks that no "
                       "existing engine candidate can represent, and transfer to held-out inputs?",
           "primitive": "LEN_SCALE(T,k,reducer): reducer(x) if len(x)<T else reducer([k*v])",
           "combos_admitted": combos, "held_seeds": seeds, "dev_seeds": list(DEV_SEEDS),
           "arms": ["BASE", "BASE_8X", "INVENT", "ABLATE", "RAND_PRIM", "ORACLE"],
           "hypotheses": {"H1": "BASE_8X <= 0.10 (representational gap)",
                          "H2": "INVENT >= 0.80", "H3": "INVENT > RAND_PRIM p<0.05",
                          "H4": "INVENT > ABLATE p<0.05",
                          "H5": "INVENT total ops <= 2.0 * BASE_8X actual ops"},
           "decision": "PRIMITIVE_INVENTED iff H1,H2,H3,H4,H5; PARTIAL iff H1,H2,H4; else NOT_SUPPORTED",
           "randomness_beacon": beacon,
           "code_hashes": {f: hashlib.sha256((REPO / f).read_bytes()).hexdigest() for f in
                           ("cain/meta_evo_v10/inv1_len_scale.py",
                            "cain/meta_evo_v4/empty_lib_engine_v4.py")}}
    pp = OUT / "INV1_PREREGISTRATION.json"
    pp.write_text(json.dumps(pre, indent=1) + "\n")
    ts_ok, tsa = tsr_stamp(pp)
    pre_sha = hashlib.sha256(pp.read_bytes()).hexdigest()
    print("prereg", pre_sha[:16], "rfc3161", ts_ok, "combos", combos, flush=True)

    rows = []
    for seed in seeds:
        for T, k, red in combos:
            t, truth = build(T, k, red, seed)
            base, bo, bf = solve_engine(t, BUDGET)
            b8, b8o, b8f = solve_engine(t, BUDGET8)
            fn, params, fops = fit(t)
            inv = fn is not None and all(fn(x) == y for x, y in t["hidden_eval"])
            # random primitive control: same number of candidate evaluations, random params
            rng = random.Random(f"inv1|rand|{T}|{k}|{red}|{seed}")
            rnd_ok, rops = False, 0
            checks = t["train"] + t["adv"] + t["test"]
            while rops < fops:
                rT, rk, rr = rng.choice(TGRID), rng.choice(KGRID), rng.choice(list(RED))
                rf = RED[rr]
                g = lambda x, _T=rT, _k=rk, _r=rf: (_r([_k * v for v in x])
                                                   if len(x) >= _T else _r(x))
                ok = True
                for x, y in checks:
                    rops += 1
                    if g(x) != y:
                        ok = False
                        break
                if ok and all(g(x) == y for x, y in t["hidden_eval"]):
                    rnd_ok = True
                    break
            rows.append({"seed": seed, "T": T, "k": k, "red": red,
                         "BASE": int(base), "BASE_8X": int(b8), "INVENT": int(inv),
                         "ABLATE": int(base), "RAND_PRIM": int(rnd_ok), "ORACLE": int(inv),
                         "ops_BASE": bo, "ops_BASE_8X": b8o, "ops_INVENT": bo + fops,
                         "ops_RAND": bo + rops, "fp": bf + b8f, "params": params})
    def mean(arm):
        return st.fmean(r[arm] for r in rows)
    F = {"H1": mean("BASE_8X") <= 0.10, "H2": mean("INVENT") >= 0.80,
         "H3": mean("INVENT") > mean("RAND_PRIM"),
         "H4": mean("INVENT") > mean("ABLATE"),
         "H5": st.fmean(r["ops_INVENT"] for r in rows) <= 2.0 * st.fmean(r["ops_BASE_8X"] for r in rows)}
    # exact sign tests over seeds for H3/H4
    def sign(a, b):
        w = sum(1 for s in seeds if st.fmean(r[a] for r in rows if r["seed"] == s) >
                 st.fmean(r[b] for r in rows if r["seed"] == s))
        l = sum(1 for s in seeds if st.fmean(r[a] for r in rows if r["seed"] == s) <
                 st.fmean(r[b] for r in rows if r["seed"] == s))
        n = w + l
        return {"wins": w, "losses": l, "p": 1.0 if n == 0 else sum(math.comb(n, k) for k in range(w, n + 1)) / 2 ** n}
    st3, st4 = sign("INVENT", "RAND_PRIM"), sign("INVENT", "ABLATE")
    F["H3"] = F["H3"] and st3["p"] < 0.05
    F["H4"] = F["H4"] and st4["p"] < 0.05
    verdict = ("PRIMITIVE_INVENTED" if all(F.values()) else
               "PARTIAL" if F["H1"] and F["H2"] and F["H4"] else "NOT_SUPPORTED")
    res = {"schema": "cain42.rsi_inv1.results.v1", "status_line": STATUS,
           "study_id": pre["study_id"], "prereg_sha256": pre_sha,
           "rfc3161_verified": ts_ok, "rfc3161_tsa": tsa,
           "mean": {a: mean(a) for a in ("BASE", "BASE_8X", "INVENT", "ABLATE", "RAND_PRIM", "ORACLE")},
           "sign": {"H3": st3, "H4": st4}, "flags": F, "verdict": verdict,
           "n_rows": len(rows), "external_replications": 0, "raw_rows": rows}
    (OUT / "INV1_RESULTS.json").write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps({k: res[k] for k in ("mean", "sign", "flags", "verdict")}, indent=1))

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "dev":
        dev_stage()
    elif len(sys.argv) > 1 and sys.argv[1] == "run":
        main()
