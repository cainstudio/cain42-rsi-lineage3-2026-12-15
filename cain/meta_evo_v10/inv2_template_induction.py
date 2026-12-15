"""RSI-INV-2 — residual-driven template induction: propose the primitive family, not just fit it.

INV-1 (ba2dc907) fitted a *supplied* length-gated scaling template and solved 192/192 tasks
the engine could not. Its stated next step: can the system **infer the template family from
the failing tasks**, rather than being handed it?

Design
------
Four primitive families, all unrepresentable by the engine (length-homogeneous spaces, no
scale/neg/shift atom). With reducer sum:
  GATED_SCALE  y = sum(k*x) if len>=T else sum(x),  k in {2,3}
  GATED_NEG    y = sum(-x)  if len>=T else sum(x)
  GATED_SHIFT  y = sum(x)+c*len if len>=T else sum(x), c in {3,-2}
  PLAIN_SCALE  y = sum(k*x) for all lengths, k in {2,3}

Residual signature (train only, base = sum(x)):
  gated families: residual 0 below T, nonzero above; ratio r/base -> k-1 (scale),
  -2 (neg); r/len -> c (shift). Plain scale: ratio r/base = k-1 at every length.
The induction procedure enumerates each family's parameters on train+adv+test and selects
the family with an exact fit; if none, it returns NULL. It is *not* told the family.

Dev salt: 4 families x 2 seeds; the selected family is recorded (template-selection
accuracy). Held-out: 12 fresh beacon seeds x 4 families x 2 parameter variants = 96 tasks;
the selected family is fitted on the task's train+adv+test and evaluated on hidden_eval.

Arms: BASE (engine ALL10, 8000), INDUCED (selected family), SUPPLIED (true family),
RANDOM (random family), ABLATE (BASE). Preregistered:
  H1 GAP   BASE solve <= 0.10
  H2       INDUCED solve >= 0.90
  H3       INDUCED >= SUPPLIED - 0.05
  H4       dev template-selection accuracy = 4/4 families
  H5       INDUCED > RANDOM (p<0.05 over seeds)
  H6 COST  INDUCED ops <= 4 x SUPPLIED ops (the grammar has four families)
Decision: TEMPLATE_INDUCTION_SUPPORTED iff H1,H2,H3,H4,H5,H6; PARTIAL iff H1,H2,H4; else
NOT_SUPPORTED. One host, constructed family, no external replication.
"""
from __future__ import annotations
import hashlib, json, math, pathlib, random, statistics as st, sys, time
REPO = pathlib.Path("/root/cain-studio-platform"); sys.path.insert(0, str(REPO))
from cain.meta_evo_v3.phase4_rsi_so2 import get_drand_beacon, tsr_stamp  # noqa: E402
from cain.meta_evo_v4 import empty_lib_engine_v4 as E  # noqa: E402
from cain.meta_evo_v4.blinded_evaluator_v4 import IndependentBlindedEvaluatorV4  # noqa: E402

OUT = REPO / "CAIN42_RSI_INV2_TEMPLATE_INDUCTION_2026-12-13"
STATUS = "AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"
TGRID = (8, 10, 12)
FAMILIES = ("GATED_SCALE", "GATED_NEG", "GATED_SHIFT", "PLAIN_SCALE")
DEV = [(f, s) for f in FAMILIES for s in (9501, 9502)]
N_HELD = 12
VARIANT = {"GATED_SCALE": ((10, 2), (12, 3)), "GATED_NEG": ((10, -1), (12, -1)),
           "GATED_SHIFT": ((10, 3), (12, -2)), "PLAIN_SCALE": ((0, 2), (0, 3))}
BUDGET = 8000


def make_fn(fam, T, k):
    if fam == "GATED_SCALE":
        return lambda x: sum(k * v for v in x) if len(x) >= T else sum(x)
    if fam == "GATED_NEG":
        return lambda x: -sum(x) if len(x) >= T else sum(x)
    if fam == "GATED_SHIFT":
        return lambda x: sum(x) + k * len(x) if len(x) >= T else sum(x)
    return lambda x: sum(k * v for v in x)


def build(fam, T, k, seed):
    rng = random.Random(f"inv2|{fam}|{T}|{k}|{seed}")
    def gen(n, lo, hi):
        return [[rng.randint(-9, 9) for _ in range(rng.randint(lo, hi))] for _ in range(n)]
    tr, te, hi = gen(10, 4, 18), gen(8, 4, 18), gen(10, 4, 24)
    adv = [[1, 2, 3, 4], [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14],
           [0] * 6, [3, -3, 3, -3, 3, -3, 3, -3, 3, -3, 3, -3]]
    f = make_fn(fam, T, k)
    return {"task_id": f"{fam}_{T}_{k}", "domain": "sequential", "tier": 4,
            "out_type": "int", "train": [(x, f(x)) for x in tr],
            "adv": [(x, f(x)) for x in adv], "test": [(x, f(x)) for x in te],
            "hidden_eval": [(x, f(x)) for x in hi]}, (fam, T, k)


def fit_family(task, fam):
    checks = task["train"] + task["adv"] + task["test"]
    ops = 0
    grid = []
    if fam == "GATED_SCALE":
        grid = [(T, k) for T in TGRID for k in (2, 3)]
    elif fam == "GATED_NEG":
        grid = [(T, -1) for T in TGRID]
    elif fam == "GATED_SHIFT":
        grid = [(T, c) for T in TGRID for c in (3, -2)]
    else:
        grid = [(0, k) for k in (2, 3)]
    for T, k in grid:
        if fam == "GATED_SCALE":
            fn = lambda x, _T=T, _k=k: sum(_k * v for v in x) if len(x) >= _T else sum(x)
        elif fam == "GATED_NEG":
            fn = lambda x, _T=T: -sum(x) if len(x) >= _T else sum(x)
        elif fam == "GATED_SHIFT":
            fn = lambda x, _T=T, _c=k: sum(x) + _c * len(x) if len(x) >= _T else sum(x)
        else:
            fn = lambda x, _k=k: sum(_k * v for v in x)
        ok = True
        for x, y in checks:
            ops += 1
            if fn(x) != y:
                ok = False
                break
        if ok:
            return fn, (fam, T, k), ops
    return None, None, ops


def engine(task):
    ev = IndependentBlindedEvaluatorV4()
    r = E.attempt_empty_library_discovery_v4(
        task, {k: True for k in E.EL_LEVER_CATALOG}, BUDGET,
        random.Random(f"inv2|eng|{task['task_id']}"), evaluator=ev,
        blind_id=ev.blind_arm_id("inv2"))
    return r["solved"], r["total_ops"], r["false_positives"]


def infer(task):
    """Select the primitive family from evidence; charge ALL families evaluated."""
    best, total = None, 0
    for fam in FAMILIES:
        fn, params, ops = fit_family(task, fam)
        total += ops
        if fn is not None:
            score = {"PLAIN_SCALE": 0, "GATED_SCALE": 1, "GATED_NEG": 1,
                     "GATED_SHIFT": 1}[fam]
            if best is None or score < best[0]:
                best = (score, fam, fn, params)
    if best is None:
        return None, None, None, total
    return best[1], best[2], best[3], total


def dev_stage():
    rows = []
    for fam, seed in DEV:
        T, k = VARIANT[fam][0]
        t, truth = build(fam, T, k, seed)
        sel, fn, params, ops = infer(t)
        ok = fn is not None and all(fn(x) == y for x, y in t["hidden_eval"])
        rows.append({"true": fam, "selected": sel, "params": params,
                     "correct": sel == fam, "solved_hidden": ok})
    acc = sum(r["correct"] for r in rows) / len(rows)
    out = {"schema": "cain42.rsi_inv2.dev.v1", "rows": rows, "accuracy": acc}
    OUT.mkdir(exist_ok=True)
    (OUT / "INV2_DEV.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1)); return out


def main():
    OUT.mkdir(exist_ok=True)
    beacon = get_drand_beacon(); bb = bytes.fromhex(beacon["randomness"])
    dev = json.loads((OUT / "INV2_DEV.json").read_text())
    seeds, i = [], 0
    while len(seeds) < N_HELD:
        s = int.from_bytes(hashlib.sha256(bb + b"|inv2|" + i.to_bytes(4, "big")).digest()[:4],
                           "big") % 90000 + 8400000
        if s not in seeds: seeds.append(s)
        i += 1
    pre = {"schema": "cain42.rsi_inv2.preregistration.v1", "status_line": STATUS,
           "organization": "FIRME AI CORPORATION", "study_id": "RSI-INV-2-TEMPLATE-INDUCTION",
           "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "question": "Can the system infer the missing primitive family from failing-task "
                       "evidence, then fit and transfer it?",
           "families": list(FAMILIES), "dev": dev, "held_seeds": seeds,
           "variants": {k: [list(x) for x in v] for k, v in VARIANT.items()},
           "arms": ["BASE", "INDUCED", "SUPPLIED", "RANDOM", "ABLATE"],
           "hypotheses": {"H1": "BASE <= 0.10", "H2": "INDUCED >= 0.90",
                          "H3": "INDUCED >= SUPPLIED - 0.05",
                          "H4": "dev selection accuracy = 1.0 (4/4 families)",
                          "H5": "INDUCED > RANDOM p<0.05", "H6": "cost <= 4x SUPPLIED (one fit per family)"},
           "decision": "TEMPLATE_INDUCTION_SUPPORTED iff H1,H2,H3,H4,H5,H6; PARTIAL iff "
                       "H1,H2,H4; else NOT_SUPPORTED",
           "randomness_beacon": beacon,
           "code_hashes": {f: hashlib.sha256((REPO / f).read_bytes()).hexdigest() for f in
                           ("cain/meta_evo_v10/inv2_template_induction.py",
                            "cain/meta_evo_v4/empty_lib_engine_v4.py")}}
    pp = OUT / "INV2_PREREGISTRATION.json"
    pp.write_text(json.dumps(pre, indent=1) + "\n")
    ts_ok, tsa = tsr_stamp(pp); pre_sha = hashlib.sha256(pp.read_bytes()).hexdigest()
    print("prereg", pre_sha[:16], "rfc3161", ts_ok, flush=True)
    rows = []
    for seed in seeds:
        for fam in FAMILIES:
            for T, k in VARIANT[fam]:
                t, truth = build(fam, T, k, seed)
                base, bo, bf = engine(t)
                sel, fn, params, iops = infer(t)
                inv = fn is not None and all(fn(x) == y for x, y in t["hidden_eval"])
                sfn = make_fn(fam, T, k)
                sops = len(t["train"]) + len(t["adv"]) + len(t["test"]) + len(t["hidden_eval"])
                sup = all(sfn(x) == y for x, y in t["hidden_eval"])
                rf = random.Random(f"inv2|rand|{fam}|{seed}|{T}")
                rfam = rf.choice(FAMILIES)
                rfn, _rp, rops = fit_family(t, rfam)
                rnd = rfn is not None and all(rfn(x) == y for x, y in t["hidden_eval"])
                rows.append({"seed": seed, "true": fam, "T": T, "k": k,
                             "selected": sel, "params": params,
                             "BASE": int(base), "INDUCED": int(inv), "SUPPLIED": int(sup),
                             "RANDOM": int(rnd), "ABLATE": int(base),
                             "ops_BASE": bo, "ops_INDUCED": bo + iops,
                             "ops_SUPPLIED": bo + sops, "ops_RANDOM": bo + iops,
                             "fp": bf})
    mean = {a: st.fmean(r[a] for r in rows) for a in
            ("BASE", "INDUCED", "SUPPLIED", "RANDOM", "ABLATE")}
    def sign(a, b):
        w = l = 0
        for s in seeds:
            va = st.fmean(r[a] for r in rows if r["seed"] == s)
            vb = st.fmean(r[b] for r in rows if r["seed"] == s)
            if va > vb: w += 1
            elif va < vb: l += 1
        n = w + l
        return {"wins": w, "losses": l,
                "p": 1.0 if n == 0 else sum(math.comb(n, k2) for k2 in range(w, n + 1)) / 2 ** n}
    s5 = sign("INDUCED", "RANDOM")
    ci = st.fmean(r["ops_INDUCED"] for r in rows); cs = st.fmean(r["ops_SUPPLIED"] for r in rows)
    F = {"H1": mean["BASE"] <= 0.10, "H2": mean["INDUCED"] >= 0.90,
         "H3": mean["INDUCED"] >= mean["SUPPLIED"] - 0.05,
         "H4": dev["accuracy"] == 1.0,
         "H5": mean["INDUCED"] > mean["RANDOM"] and s5["p"] < 0.05,
         "H6": ci <= 4.0 * cs}
    verdict = ("TEMPLATE_INDUCTION_SUPPORTED" if all(F.values()) else
               "PARTIAL" if F["H1"] and F["H2"] and F["H4"] else "NOT_SUPPORTED")
    res = {"schema": "cain42.rsi_inv2.results.v1", "status_line": STATUS,
           "study_id": pre["study_id"], "prereg_sha256": pre_sha,
           "rfc3161_verified": ts_ok, "rfc3161_tsa": tsa,
           "mean": mean, "sign": {"H5": s5}, "flags": F, "verdict": verdict,
           "ops": {"INDUCED": ci, "SUPPLIED": cs, "BASE": st.fmean(r["ops_BASE"] for r in rows)},
           "n_rows": len(rows), "external_replications": 0, "raw_rows": rows}
    (OUT / "INV2_RESULTS.json").write_text(json.dumps(res, indent=1))
    print(json.dumps({k: res[k] for k in ("mean", "sign", "flags", "verdict", "ops")}, indent=1))


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "dev": dev_stage()
    elif len(sys.argv) > 1 and sys.argv[1] == "run": main()
