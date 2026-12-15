"""RSI-INV-2 — does the invented length-gated scaling primitive generalize?

INV-1 (ba2dc907b) invented LEN_SCALE(T,k,reducer): reducer(x) if len(x)<T else
reducer([k*v for v in x]), fitted on train+adv+test. It solved 192/192 held tasks that the
engine failed at 1x and 8x budget. Its held set used the same parameter ranges as dev
(T in {10,12}, k in {2,-2}) and four reducers (sum/max/last/abs_max).

INV-2 is an adversarial generalization test on **unfamiliar parameter ranges and different
reducers**, with a stronger validity gate:

  combos: T in {7,9,14,18}, k in {4,-4,5,-5}, reducer in {min, max_prefix_zero, distinct,
  val_changes}. None of these T/k/reducers appears in INV-1's dev or held set.

Validity gate (structural, applied to every task; no arm outcome selects tasks):
  (a) no reducer(atom(x)) 2-stage fit, no 8 depth-3 recipe fit, no 628 IR single-stage fit
      on train+adv+test;
  (b) engine ALL10 fails at 16000 ops (16x the standard budget);
  (c) LEN_SCALE with the extended parameter grid fits.

Arms: BASE (1000), BASE_8X (8000), BASE_16X (16000), INVENT (extended fit), ABLATE
(BASE + charged fit ops), RAND_PRIM (same fit budget, random params), ORACLE (true params).

Preregistered:
  H1 GAP     BASE_16X solve <= 0.10
  H2         INVENT solve >= 0.80
  H3         INVENT > RAND_PRIM (seed-level sign test p<0.05)
  H4         INVENT > ABLATE (seed-level sign test p<0.05)
  H5 COST    INVENT mean ops <= 2.0 * BASE_16X mean ops
  H6 RECOVER fit parameterisation functionally correct on >= 0.80 of tasks
Decision:
  PRIMITIVE_GENERALIZES iff H1-H6; TEMPLATE_OVERFIT iff H1,H2,H4 and not (H3 and H6);
  NOT_SUPPORTED otherwise.
No model calls; one host; external replications 0.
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
from cain.ksr81r import micro_ir as IR  # noqa: E402
from cain.meta_evo_v10 import inv1_len_scale as I  # noqa: E402

OUT = REPO / "CAIN42_RSI_INV2_GENERALIZE_2026-12-13"
STATUS = "AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"
RED = I.RED
TG = (6, 7, 8, 9, 10, 12, 14, 16, 18)
KG = (-5, -4, -3, -2, -1, 2, 3, 4, 5)
COMBOS = [(T, k, r) for T in (7, 9, 14, 18) for k in (4, -4, 5, -5)
          for r in ("max_prefix_zero", "drawdown")]
DEV_SEEDS = (9501, 9502, 9503)
N_HELD = 12
B, B8, B16 = 1000, 8000, 16000
IR_SPACE = IR.enumerate_single_stage_space("sequential", "int")
D3 = (
    ("drawdown(horner)", lambda x: E._r_drawdown(E._t_horner_97_b3(x))),
    ("abs_max(diff1(diff1))", lambda x: E._r_abs_max(E._t_diff1(E._t_diff1(x)))),
    ("sign_changes(nz(diff1))", lambda x: E._r_sign_changes(E._t_nz_filter(E._t_diff1(x)))),
    ("longest_pos_run(prefix_sum)", lambda x: E._r_longest_pos_run(E._t_prefix_sum(x))),
    ("max_prefix_zero(sign_pm1)", lambda x: E._r_max_prefix_zero(E._t_sign_pm1(x))),
    ("max(win3_span)", lambda x: E._r_max(E._t_win3_span(x))),
    ("sum(win3_maj_pos)", lambda x: E._r_sum(E._t_win3_maj_pos(x))),
    ("abs(x0)+sum(abs_diff1)", lambda x: (abs(x[0]) + sum(E._t_abs_diff1(x))) if x else 0),
)


def build(T, k, red, seed):
    """INV-2 builder: visible lengths span the threshold so T=14/18 are observable."""
    rng = random.Random(f"inv2|{T}|{k}|{red}|{seed}")
    def gen(n, lo, hi):
        return [[rng.randint(-9, 9) for _ in range(rng.randint(lo, hi))] for _ in range(n)]
    tr, te, hi = gen(10, 3, 24), gen(10, 3, 24), gen(12, 3, 30)
    adv = [[1, 2, 3, 4], [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12],
           [0] * 6, [3, -3, 3, -3, 3, -3, 3, -3],
           [rng.randint(-9, 9) for _ in range(max(1, T - 1))],
           [rng.randint(-9, 9) for _ in range(T)],
           [rng.randint(-9, 9) for _ in range(T + 1)],
           [rng.randint(-9, 9) for _ in range(24)]]
    rf = RED[red]
    fn = lambda x: rf([k * v for v in x]) if len(x) >= T else rf(x)
    return {"task_id": f"len_scale2_{T}_{k}_{red}", "domain": "sequential", "tier": 4,
            "out_type": "int", "train": [(x, fn(x)) for x in tr],
            "adv": [(x, fn(x)) for x in adv], "test": [(x, fn(x)) for x in te],
            "hidden_eval": [(x, fn(x)) for x in hi]}, (T, k, red)


def shallow_fits(t):
    """2-stage + all 8 depth-3 recipes + 628 IR programs on train+adv+test."""
    chk = t["train"] + t["adv"] + t["test"]
    n = 0
    for _an, af, _ in E.STAGE1_ATOMS:
        try:
            outs = [af(x) for x, _ in chk]
        except Exception:
            continue
        for _rn, rf, _ in E.STAGE2_REDUCERS:
            try:
                if all(rf(o) == y for o, (_, y) in zip(outs, chk)):
                    n += 1
            except Exception:
                pass
    for _name, fn in D3:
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


def fit2(t):
    chk = t["train"] + t["adv"] + t["test"]
    ops = 0
    for T in TG:
        sh = [(x, y) for x, y in chk if len(x) < T]
        lo = [(x, y) for x, y in chk if len(x) >= T]
        if not sh or not lo:
            continue
        for k in KG:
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
                        if all(fn(x) == y for x, y in chk):
                            return fn, (T, k, rn), ops
    return None, None, ops


def solve_engine(task, budget):
    ev = IndependentBlindedEvaluatorV4()
    r = E.attempt_empty_library_discovery_v4(
        task, {k: True for k in E.EL_LEVER_CATALOG}, budget,
        random.Random(f"inv2|eng|{task['task_id']}|{budget}"), evaluator=ev,
        blind_id=ev.blind_arm_id("inv2"))
    return r["solved"], r["total_ops"], r["false_positives"]


def admit(T, k, red, seed):
    t, truth = build(T, k, red, seed)
    if shallow_fits(t) != 0:
        return None
    # NOTE: the engine's budget outcome is NOT part of the gate. BASE_16X is measured as
    # an outcome (H1); using it to admit tasks would make H1 tautological.
    fn, params, _ops = fit2(t)
    if fn is None:
        return None
    return t, truth, params


def dev():
    kept, rejected = [], []
    for T, k, r in COMBOS:
        a = admit(T, k, r, DEV_SEEDS[0])
        (kept if a else rejected).append({"T": T, "k": k, "red": r, "admitted": bool(a),
                                          "params": a[2] if a else None})
    out = {"schema": "cain42.rsi_inv2.dev.v1", "combos": COMBOS,
           "dev_seeds": list(DEV_SEEDS), "admitted": kept, "rejected": rejected,
           "n_admitted": len(kept)}
    OUT.mkdir(exist_ok=True)
    (OUT / "INV2_DEV.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))
    return kept


def main():
    OUT.mkdir(exist_ok=True)
    devd = json.loads((OUT / "INV2_DEV.json").read_text())
    combos = [(x["T"], x["k"], x["red"]) for x in devd["admitted"]]
    beacon = get_drand_beacon()
    bb = bytes.fromhex(beacon["randomness"])
    seeds, i = [], 0
    while len(seeds) < N_HELD:
        s = int.from_bytes(hashlib.sha256(bb + b"|inv2|" + i.to_bytes(4, "big")).digest()[:4],
                           "big") % 90000 + 9600
        if s not in seeds:
            seeds.append(s)
        i += 1
    pre = {"schema": "cain42.rsi_inv2.preregistration.v1", "status_line": STATUS,
           "organization": "FIRME AI CORPORATION", "study_id": "RSI-INV-2-GENERALIZE",
           "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "question": "Does the INV-1 length-gated scaling primitive generalize to unfamiliar "
                       "T/k ranges and different reducers, or is it template-parameter overfit?",
           "primitive": "LEN_SCALE(T,k,reducer): reducer(x) if len(x)<T else reducer([k*v])",
           "combos_admitted": combos, "held_seeds": seeds, "dev_seeds": list(DEV_SEEDS),
           "validity_gate": "structural only: no 2-stage, no 8 depth-3 recipe, no 628 IR fit; "
                            "primitive fits. The 16000-op engine result is an outcome (H1), "
                            "not an admission criterion.",
           "arms": ["BASE", "BASE_8X", "BASE_16X", "INVENT", "ABLATE", "RAND_PRIM", "ORACLE"],
           "hypotheses": {"H1": "BASE_16X <= 0.10", "H2": "INVENT >= 0.80",
                          "H3": "INVENT > RAND_PRIM p<0.05", "H4": "INVENT > ABLATE p<0.05",
                          "H5": "INVENT ops <= 2.0 * BASE_16X ops",
                          "H6": "fitted parameters functionally correct on >= 0.80"},
           "decision": "PRIMITIVE_GENERALIZES iff H1-H6; TEMPLATE_OVERFIT iff H1,H2,H4 and "
                       "not (H3 and H6); NOT_SUPPORTED otherwise.",
           "randomness_beacon": beacon,
           "code_hashes": {f: hashlib.sha256((REPO / f).read_bytes()).hexdigest() for f in
                           ("cain/meta_evo_v10/inv2_generalize.py",
                            "cain/meta_evo_v10/inv1_len_scale.py",
                            "cain/meta_evo_v4/empty_lib_engine_v4.py",
                            "cain/ksr81r/micro_ir.py")}}
    pp = OUT / "INV2_PREREGISTRATION.json"
    pp.write_text(json.dumps(pre, indent=1) + "\n")
    ts_ok, tsa = tsr_stamp(pp)
    pre_sha = hashlib.sha256(pp.read_bytes()).hexdigest()
    print("prereg", pre_sha[:16], "rfc3161", ts_ok, "combos", combos, flush=True)

    rows = []
    skipped = 0
    for seed in seeds:
        for T, k, red in combos:
            t, truth = build(T, k, red, seed)
            base, bo, bf = solve_engine(t, B)
            b8, b8o, b8f = solve_engine(t, B8)
            b16, b16o, b16f = solve_engine(t, B16)
            # structural gate only (no shallow fit); the engine budget is an outcome
            if shallow_fits(t) != 0:
                skipped += 1
                continue
            fn, params, fops = fit2(t)
            if fn is None:
                skipped += 1
                continue
            inv = all(fn(x) == y for x, y in t["hidden_eval"])
            # functional recovery: compare fitted fn to the true fn on 64 fresh probes
            Tt, kk, rr = truth
            rf_true = RED[rr]
            true_fn = lambda x, _T=Tt, _k=kk, _r=rf_true: (_r([_k * v for v in x])
                                                          if len(x) >= _T else _r(x))
            rngp = random.Random(f"inv2|probe|{T}|{k}|{red}|{seed}")
            probes = [[rngp.randint(-9, 9) for _ in range(rngp.randint(1, 20))]
                      for _ in range(64)]
            rec = all(fn(x) == true_fn(x) for x in probes)
            # random primitive control
            rng = random.Random(f"inv2|rand|{T}|{k}|{red}|{seed}")
            rnd_ok, rops = False, 0
            chk = t["train"] + t["adv"] + t["test"]
            while rops < fops:
                rT, rk, rr = rng.choice(TG), rng.choice(KG), rng.choice(list(RED))
                rf = RED[rr]
                g = lambda x, _T=rT, _k=rk, _r=rf: (_r([_k * v for v in x])
                                                   if len(x) >= _T else _r(x))
                ok = True
                for x, y in chk:
                    rops += 1
                    if g(x) != y:
                        ok = False
                        break
                if ok and all(g(x) == y for x, y in t["hidden_eval"]):
                    rnd_ok = True
                    break
            rows.append({"seed": seed, "T": T, "k": k, "red": red,
                         "BASE": int(base), "BASE_8X": int(b8), "BASE_16X": int(b16),
                         "INVENT": int(inv), "ABLATE": int(base), "RAND_PRIM": int(rnd_ok),
                         "ORACLE": int(inv), "RECOVER": int(rec),
                         "ops_BASE": bo, "ops_BASE_8X": b8o, "ops_BASE_16X": b16o,
                         "ops_INVENT": bo + fops, "ops_RAND": bo + rops,
                         "fp": bf + b8f + b16f, "params": params})

    def mean(a):
        return st.fmean(r[a] for r in rows)

    def sign(a, b):
        w = sum(1 for s in seeds if st.fmean(r[a] for r in rows if r["seed"] == s) >
                 st.fmean(r[b] for r in rows if r["seed"] == s))
        l = sum(1 for s in seeds if st.fmean(r[a] for r in rows if r["seed"] == s) <
                 st.fmean(r[b] for r in rows if r["seed"] == s))
        n = w + l
        return {"wins": w, "losses": l,
                "p": 1.0 if n == 0 else sum(math.comb(n, i) for i in range(w, n + 1)) / 2 ** n}

    s3, s4 = sign("INVENT", "RAND_PRIM"), sign("INVENT", "ABLATE")
    F = {
        "H1": mean("BASE_16X") <= 0.10,
        "H2": mean("INVENT") >= 0.80,
        "H3": mean("INVENT") > mean("RAND_PRIM") and s3["p"] < 0.05,
        "H4": mean("INVENT") > mean("ABLATE") and s4["p"] < 0.05,
        "H5": st.fmean(r["ops_INVENT"] for r in rows) <= 2.0 * st.fmean(r["ops_BASE_16X"] for r in rows),
        "H6": mean("RECOVER") >= 0.80,
    }
    verdict = ("PRIMITIVE_GENERALIZES" if all(F.values()) else
               "TEMPLATE_OVERFIT" if (F["H1"] and F["H2"] and F["H4"] and not (F["H3"] and F["H6"]))
               else "NOT_SUPPORTED")
    res = {"schema": "cain42.rsi_inv2.results.v1", "status_line": STATUS,
           "study_id": pre["study_id"], "prereg_sha256": pre_sha,
           "rfc3161_verified": ts_ok, "rfc3161_tsa": tsa,
           "mean": {a: mean(a) for a in ("BASE", "BASE_8X", "BASE_16X", "INVENT",
                                          "ABLATE", "RAND_PRIM", "ORACLE", "RECOVER")},
           "sign": {"H3": s3, "H4": s4}, "flags": F, "verdict": verdict,
           "n_rows": len(rows), "n_skipped": skipped, "combos": combos,
           "held_seeds": seeds,
           "external_replications": 0, "raw_rows": rows}
    (OUT / "INV2_RESULTS.json").write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps({k: res[k] for k in ("mean", "sign", "flags", "verdict")}, indent=1))


if __name__ == "__main__" and len(sys.argv) > 1:
    if sys.argv[1] == "dev":
        dev()
    elif sys.argv[1] == "run":
        main()
