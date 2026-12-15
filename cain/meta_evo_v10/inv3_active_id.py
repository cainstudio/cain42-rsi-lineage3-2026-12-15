"""RSI-INV-3 — active boundary identification: closing the parameter-ambiguity gap.

INV-2 / INV-2-GENERALIZE showed the induced primitive is limited by *parameter
identifiability*: when the visible inputs contain no length that separates T from T-1, the
fit picks the first consistent T and hidden boundary inputs expose the error (3/384, all
T=7 cases where T=6 was chosen; 5/384 recovery boundary cases).

This study asks: can a small number of **active membership queries** at boundary lengths
resolve the ambiguity that passive fitting cannot? The hidden_eval is never queried; all
queries are on fresh training-distribution inputs, charged as labels.

Design
------
Family: LEN_SCALE(T,k,reducer): reducer(x) below T, reducer([k*v]) at/above T.
Visible lengths are deliberately gapped around T: {3,4,5,6,10,11,12,20,21,22}; hidden
inputs include the boundary band {7,8,9,13..19}. Candidate grid: T in 6..19, k in {±4,±5}.

Arms (per task):
  PASSIVE   first exact fit on train+adv+test (smallest T) — the INV-2 rule
  ACTIVE    version-space pruning: find a probe length where surviving candidates
            disagree, query its true label, prune, repeat (<= Q queries)
  ACTIVE_R  same number of queries at random lengths (control)
  ORACLE    true (T,k)
  ABLATE    no primitive
Ambiguous task = passive candidate set size > 1.

Preregistered:
  H1  on ambiguous tasks, ACTIVE > PASSIVE (paired sign test, p<0.05)
  H2  ACTIVE overall >= 0.95
  H3  ACTIVE > ACTIVE_R (p<0.05)
  H4  mean queries <= 3
  H5  no regression: on unambiguous tasks ACTIVE >= PASSIVE - 0.01
Decision: ACTIVE_IDENTIFIABILITY_SUPPORTED iff H1,H2,H3,H4,H5; PARTIAL iff H1,H2,H4;
else NOT_SUPPORTED. Constructed family, one host, external replications 0.
"""
from __future__ import annotations
import hashlib, json, math, pathlib, random, statistics as st, sys, time
REPO = pathlib.Path("/root/cain-studio-platform"); sys.path.insert(0, str(REPO))
from cain.meta_evo_v3.phase4_rsi_so2 import get_drand_beacon, tsr_stamp  # noqa: E402
from cain.meta_evo_v4 import empty_lib_engine_v4 as E  # noqa: E402
from cain.meta_evo_v4.blinded_evaluator_v4 import IndependentBlindedEvaluatorV4  # noqa: E402

OUT = REPO / "CAIN42_RSI_INV3_ACTIVE_ID_2026-12-13"
STATUS = "AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"
RED = {n: f for n, f, _ in E.STAGE2_REDUCERS}
VIS = [3, 4, 5, 6, 10, 11, 12, 20, 21, 22]
HID = [3, 5, 7, 8, 9, 10, 13, 14, 15, 16, 17, 18, 19, 21, 24]
TG = tuple(range(6, 20)); KG = (4, 5, -4, -5)
QMAX = 6
DEV = [(T, 9501) for T in (7, 9, 14, 18)] + [(T, 9502) for T in (7, 9, 14, 18)]
N_HELD = 12
FAM = [(T, r) for T in (7, 9, 14, 18) for r in ("sum", "max_prefix_zero")]


def make_fn(T, k, red):
    rf = RED[red]
    return lambda x: rf([k * v for v in x]) if len(x) >= T else rf(x)


def task(T, k, red, seed):
    rng = random.Random(f"inv3|{T}|{k}|{red}|{seed}")
    def gen(lens):
        return [[rng.randint(-9, 9) for _ in range(L)] for L in lens]
    tr = gen(VIS); te = gen(VIS); hi = gen(HID)
    adv = [[1, 2, 3, 4], [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14],
           [0] * 6, [3, -3, 3, -3, 3, -3, 3, -3, 3, -3, 3, -3]]
    f = make_fn(T, k, red)
    return {"task_id": f"{T}_{k}_{red}", "domain": "sequential", "tier": 4,
            "out_type": "int", "train": [(x, f(x)) for x in tr],
            "adv": [(x, f(x)) for x in adv], "test": [(x, f(x)) for x in te],
            "hidden_eval": [(x, f(x)) for x in hi]}, f


def fits(task, red):
    checks = task["train"] + task["adv"] + task["test"]
    out = []
    for T in TG:
        for k in KG:
            fn = make_fn(T, k, red)
            if all(fn(x) == y for x, y in checks):
                out.append((T, k, fn))
    return out


def passive(task, red):
    fs = fits(task, red)
    return (fs[0] if fs else (None, None, None)), len(fs)


def active(task, red, true_fn, rng, qmax=QMAX):
    fs = fits(task, red); q = 0
    while len(fs) > 1 and q < qmax:
        probe = None
        for L in range(3, 25):
            x = [rng.randint(-9, 9) for _ in range(L)]
            preds = {fn(x) for _T, _k, fn in fs}
            if len(preds) > 1:
                probe = x
                break
        if probe is None:
            break
        y = true_fn(probe); q += 1
        fs = [c for c in fs if c[2](probe) == y]
    return (fs[0] if fs else (None, None, None)), q


def active_rand(task, red, true_fn, rng, q):
    fs = fits(task, red)
    for _ in range(q):
        L = rng.randint(3, 24)
        x = [rng.randint(-9, 9) for _ in range(L)]
        y = true_fn(x)
        fs = [c for c in fs if c[2](x) == y]
    return (fs[0] if fs else (None, None, None))


def dev_stage():
    rows = []
    for T, seed in DEV:
        t, f = task(T, 4, "sum", seed)
        (pT, pk, pfn), ncand = passive(t, "sum")
        (aT, ak, afn), q = active(t, "sum", f, random.Random(f"a|{T}|{seed}"))
        p_ok = pfn is not None and all(pfn(x) == y for x, y in t["hidden_eval"])
        a_ok = afn is not None and all(afn(x) == y for x, y in t["hidden_eval"])
        rows.append({"T": T, "seed": seed, "candidates": ncand,
                     "passive": (pT, pk), "active": (aT, ak), "queries": q,
                     "passive_ok": p_ok, "active_ok": a_ok})
    out = {"schema": "cain42.rsi_inv3.dev.v1", "rows": rows}
    OUT.mkdir(exist_ok=True)
    (OUT / "INV3_DEV.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))


def main():
    OUT.mkdir(exist_ok=True)
    beacon = get_drand_beacon(); bb = bytes.fromhex(beacon["randomness"])
    seeds, i = [], 0
    while len(seeds) < N_HELD:
        s = int.from_bytes(hashlib.sha256(bb + b"|inv3|" + i.to_bytes(4, "big")).digest()[:4],
                           "big") % 90000 + 8500000
        if s not in seeds: seeds.append(s)
        i += 1
    pre = {"schema": "cain42.rsi_inv3.preregistration.v1", "status_line": STATUS,
           "organization": "FIRME AI CORPORATION", "study_id": "RSI-INV-3-ACTIVE-ID",
           "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "question": "Can active boundary membership queries resolve the parameter "
                       "ambiguity that passive fitting cannot (INV-2's 3/384 failures)?",
           "visible_lengths": VIS, "hidden_lengths": HID, "T_grid": list(TG),
           "k_grid": list(KG), "qmax": QMAX, "held_seeds": seeds, "tasks": FAM,
           "arms": ["PASSIVE", "ACTIVE", "ACTIVE_R", "ORACLE", "ABLATE"],
           "hypotheses": {"H1": "ambiguous: ACTIVE > PASSIVE p<0.05",
                          "H2": "ACTIVE >= 0.95", "H3": "ACTIVE > ACTIVE_R p<0.05",
                          "H4": "mean queries <= 3",
                          "H5": "unambiguous: ACTIVE >= PASSIVE - 0.01"},
           "decision": "ACTIVE_IDENTIFIABILITY_SUPPORTED iff H1,H2,H3,H4,H5; PARTIAL iff "
                       "H1,H2,H4; else NOT_SUPPORTED",
           "randomness_beacon": beacon,
           "code_hashes": {f: hashlib.sha256((REPO / f).read_bytes()).hexdigest() for f in
                           ("cain/meta_evo_v10/inv3_active_id.py",
                            "cain/meta_evo_v4/empty_lib_engine_v4.py")}}
    pp = OUT / "INV3_PREREGISTRATION.json"
    pp.write_text(json.dumps(pre, indent=1) + "\n")
    ts_ok, tsa = tsr_stamp(pp); pre_sha = hashlib.sha256(pp.read_bytes()).hexdigest()
    print("prereg", pre_sha[:16], "rfc3161", ts_ok, flush=True)
    rows = []
    for seed in seeds:
        for T, red in FAM:
            t, f = task(T, 4, red, seed)
            (pT, pk, pfn), ncand = passive(t, red)
            (aT, ak, afn), q = active(t, red, f, random.Random(f"a|{T}|{red}|{seed}"))
            rr = active_rand(t, red, f, random.Random(f"r|{T}|{red}|{seed}"), q)
            rfn = rr[2] if rr else None
            p_ok = pfn is not None and all(pfn(x) == y for x, y in t["hidden_eval"])
            a_ok = afn is not None and all(afn(x) == y for x, y in t["hidden_eval"])
            rr_ok = rfn is not None and all(rfn(x) == y for x, y in t["hidden_eval"])
            rows.append({"seed": seed, "T": T, "red": red, "candidates": ncand,
                         "passive": int(p_ok), "active": int(a_ok), "active_r": int(rr_ok),
                         "oracle": 1, "ablate": 0, "queries": q,
                         "selected_T": aT, "passive_T": pT})
    amb = [r for r in rows if r["candidates"] > 1]
    unamb = [r for r in rows if r["candidates"] == 1]
    def rate(rs, a): return st.fmean(r[a] for r in rs) if rs else float("nan")
    def sign(rs, a, b):
        w = sum(1 for r in rs if r[a] > r[b]); l = sum(1 for r in rs if r[a] < r[b])
        n = w + l
        return {"wins": w, "losses": l, "p": 1.0 if n == 0 else sum(math.comb(n, k) for k in range(w, n + 1)) / 2 ** n}
    F = {"H1": bool(amb) and sign(amb, "active", "passive")["p"] < 0.05 and rate(amb, "active") > rate(amb, "passive"),
         "H2": rate(rows, "active") >= 0.95,
         "H3": sign(rows, "active", "active_r")["p"] < 0.05 and rate(rows, "active") > rate(rows, "active_r"),
         "H4": st.fmean(r["queries"] for r in rows) <= 3,
         "H5": (not unamb) or rate(unamb, "active") >= rate(unamb, "passive") - 0.01}
    verdict = ("ACTIVE_IDENTIFIABILITY_SUPPORTED" if all(F.values()) else
               "PARTIAL" if F["H1"] and F["H2"] and F["H4"] else "NOT_SUPPORTED")
    res = {"schema": "cain42.rsi_inv3.results.v1", "status_line": STATUS,
           "study_id": pre["study_id"], "prereg_sha256": pre_sha,
           "rfc3161_verified": ts_ok, "rfc3161_tsa": tsa,
           "n_ambiguous": len(amb), "n_unambiguous": len(unamb),
           "ambiguous": {"passive": rate(amb, "passive"), "active": rate(amb, "active"),
                         "active_r": rate(amb, "active_r"), "sign": sign(amb, "active", "passive")},
           "overall": {a: rate(rows, a) for a in ("passive", "active", "active_r", "oracle", "ablate")},
           "mean_queries": st.fmean(r["queries"] for r in rows),
           "flags": F, "verdict": verdict, "n_rows": len(rows),
           "external_replications": 0, "raw_rows": rows}
    (OUT / "INV3_RESULTS.json").write_text(json.dumps(res, indent=1))
    print(json.dumps({k: res[k] for k in ("n_ambiguous", "n_unambiguous", "ambiguous", "overall",
                                          "mean_queries", "flags", "verdict")}, indent=1))


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "dev": dev_stage()
    elif len(sys.argv) > 1 and sys.argv[1] == "run": main()
