"""RSI-XCOMP-1 — do the two independently invented primitive classes compose?

COMP-4 composed the length-gated transform with an *existing* engine generator.
PRIM-2 synthesized a second, structurally different class: global-context gating.
This study composes the two INVENTED classes:

    f(x) = global_program( gated_transform(x) )

Families:
  X1  count_eq_max( scale(2) if len>=10 else x )
  X2  sum_idx_eq_max( neg      if len>=12 else x )

Neither class solves these alone: the gate primitive has no global aggregate; the global
program has no gate (it is wrong on the long side). The engine has neither.

Composition space (fitted on dev; hidden scoring-only):
  preprocessors: id | scale(T,k) | neg(T) | shift(T,c), T in {10,12},
                 k in {2,-2}, c in {3,-3}            (11)
  global programs: aggregate{max,min} x mask{eq01,ge01,le01,idx_eq} x reduce{sum,count,max} (24)
Fit enumerates pre x program on train+adv+test and selects an exact match.

Arms per task: ENGINE 1x/8x, COMPOSED, GATE_ONLY (gate + sum), GLOBAL_ONLY (program, id),
RANDOM_COMP, ORACLE.

Hypotheses:
  H1 GAP      engine 1x and 8x <=0.05, gate-only and global-only <=0.10
  H2          composed >=0.90 on both families
  H3 NOVEL    0 catalog 2-/3-stage equivalents; selected compositions differ across families
  H4 CAUSAL   ablating either class <=0.10; composed > random (p<0.05)
  H5 TRANSFER the same procedure selects different compositions for X1 and X2
  H6 COST     fit checks + scoring <=3.0x engine 8x ops
Decision: TWO_INVENTED_PRIMITIVES_COMPOSE iff H1,H2,H3,H4,H5,H6.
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
from concurrent.futures import ProcessPoolExecutor

REPO = pathlib.Path("/root/cain-studio-platform")
sys.path.insert(0, str(REPO))
mp.set_start_method("fork", force=True)

from cain.meta_evo_v3.phase4_rsi_so2 import get_drand_beacon, tsr_stamp  # noqa: E402
from cain.meta_evo_v4 import empty_lib_engine_v4 as E  # noqa: E402
from cain.meta_evo_v4.blinded_evaluator_v4 import IndependentBlindedEvaluatorV4  # noqa: E402
from cain.meta_evo_v10 import prim2_global_context as P  # noqa: E402

OUT = REPO / "CAIN42_RSI_XCOMP1_TWO_PRIMITIVES_2026-12-13"
STATUS = "AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"
BUDGET, BUDGET8 = 1000, 8000
DEV_SEEDS = [9801, 9802, 9803]
N_CONFIRM = 16


def make_pre():
    out = [("id", lambda xs: list(xs))]
    for T in (10, 12):
        for k in (2, -2):
            out.append((f"scale_{T}_{k}", lambda xs, _T=T, _k=k: [(_k * v if len(xs) >= _T else v) for v in xs]))
        out.append((f"neg_{T}", lambda xs, _T=T: [(-v if len(xs) >= _T else v) for v in xs]))
        for c in (3, -3):
            out.append((f"shift_{T}_{c}", lambda xs, _T=T, _c=c: [(v + _c if len(xs) >= _T else v) for v in xs]))
    return out


PRE = make_pre()
# Positive scaling and shifts preserve order/equality, so they are invisible to the
# global-context programs. The only gate that changes the target is a SIGN FLIP:
#   short: count_eq_max(x)      long: count_eq_min(x)
#   short: idx_sum_eq_max(x)    long: idx_sum_eq_min(x)
# Dev attempt 1 with scale(2) was behaviourally identical to no gate (global_only 1.0)
# and is preserved in XCOMP1_DEV_ATTEMPT1_SCALE_INVISIBLE.json.
FAMS = {
    "X1_count_flip": ("neg_10", ("eq01", "max", "sum")),
    "X2_idxsum_flip": ("neg_12", ("idx_eq", "max", "sum")),
}


def build_variant(fam, seed, vid):
    rng = random.Random(f"xcomp|{fam}|{seed}|{vid}")
    pname, key = FAMS[fam]
    T = int(pname.split("_")[1])
    pool = [max(3, T - 4), T - 2, T - 1, T, T + 1, T + 4, T + 7]
    vmax = [9, 6, 12, 8, 20, 5, 15, 7][vid]
    prep = [0.3, 0.2, 0.35, 0.15, 0.25, 0.4, 0.1, 0.3][vid]
    def gen(n):
        out = []
        for _ in range(n):
            L = rng.choice(pool)
            xs = []
            for j in range(L):
                r = rng.random()
                if xs and r < prep:
                    xs.append(xs[-1])
                elif r < 0.12:
                    xs.append(0)
                else:
                    xs.append(rng.randint(-vmax, vmax))
            out.append(xs)
        return out
    # Identifiability discriminators: max-count != min-count on BOTH sides of T, so the
    # gate and the global program are identifiable from visible data (no post-hoc filter).
    disc_short = [[5, 1, 5], [2, 7, 2, 7], [1, 5, 1]]
    disc_long = [[5, 1, 5] * 4 + [5], [1, 5, 1] * 4 + [1], [7, 2, 7, 2, 7]]
    tr = gen(8) + disc_short + disc_long + [[1] * (T - 2), [2] * (T + 2)]
    te = gen(8) + disc_short + disc_long + [[-1] * (T - 1), [3] * (T + 1)]
    hi = gen(10) + disc_short[:2] + disc_long[:2]
    adv = [[0] * 5, [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12], [3, -3] * 6,
           [2] * 11, [-1] * 10 + [5], [1, 1, 2, 2, 3, 3, 4, 4, 5, 5]]
    pfn = next(p for n, p in PRE if n == pname)
    gfn = P.PROGRAMS[key]
    fn = lambda x: gfn(pfn(x))
    return {"task_id": f"xcomp:{fam}:{vid}", "domain": "sequential", "tier": 4, "out_type": "int",
            "train": [(x, fn(x)) for x in tr], "adv": [(x, fn(x)) for x in adv],
            "test": [(x, fn(x)) for x in te], "hidden_eval": [(x, fn(x)) for x in hi]}


def fit(task):
    checks = task["train"] + task["adv"] + task["test"]
    ops = 0
    for pname, pfn in PRE:
        for key, gfn in P.PROGRAMS.items():
            ok = True
            for x, y in checks:
                ops += 1
                try:
                    if gfn(pfn(x)) != y:
                        ok = False
                        break
                except Exception:
                    ok = False
                    break
            if ok:
                return (pname, key), ops
    return (None, None), ops


def score(task, pair):
    pname, key = pair
    if pname is None:
        return False
    pfn = next(p for n, p in PRE if n == pname)
    gfn = P.PROGRAMS[key]
    for x, y in task["hidden_eval"]:
        try:
            if gfn(pfn(x)) != y:
                return False
        except Exception:
            return False
    return True


def engine_run(task, budget, tag):
    ev = IndependentBlindedEvaluatorV4()
    r = E.attempt_empty_library_discovery_v4(
        task, {k: True for k in E.EL_LEVER_CATALOG}, budget,
        random.Random(f"xcomp|{tag}|{task['task_id']}"),
        evaluator=ev, blind_id=ev.blind_arm_id("xcomp"))
    return bool(r["solved"]), r["total_ops"], r["false_positives"]


def novelty(task):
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


def behavioral_match(task, pair, true_pre, true_key):
    if pair[0] is None:
        return False
    pfn = next(p for n, p in PRE if n == pair[0])
    gfn = P.PROGRAMS[pair[1]]
    tp = next(p for n, p in PRE if n == true_pre)
    tg = P.PROGRAMS[true_key]
    for x, _y in task["train"] + task["adv"] + task["test"] + task["hidden_eval"]:
        try:
            if gfn(pfn(x)) != tg(tp(x)):
                return False
        except Exception:
            return False
    return True


def job(args):
    fam, seed, tag = args
    rows = []
    true_pre, true_key = FAMS[fam]
    true_g = P.PROGRAMS[true_key]
    for vid in range(8):
        task = build_variant(fam, seed, vid)
        pair, fops = fit(task)
        e1, o1, f1 = engine_run(task, BUDGET, "e1")
        e8, o8, f8 = engine_run(task, BUDGET8, "e8")
        comp = score(task, pair)
        true_pfn = next(p for n, p in PRE if n == true_pre)
        gate_only = all(sum(true_pfn(x)) == y for x, y in task["hidden_eval"])
        global_only = all(true_g(x) == y for x, y in task["hidden_eval"])
        rp = random.Random(f"xcomp|rand|{fam}|{seed}|{vid}").choice(PRE)
        rk = random.Random(f"xcomp|r|{fam}|{seed}|{vid}").choice(list(P.PROGRAMS))
        rnd = score(task, (rp[0], rk))
        rows.append({"family": fam, "seed": seed, "vid": vid,
                     "engine_1x": e1, "engine_8x": e8, "composed": comp,
                     "gate_only": gate_only, "global_only": global_only, "random": rnd,
                     "fit_pair": [pair[0], list(pair[1]) if pair[1] else None],
                     "match_true": behavioral_match(task, pair, true_pre, true_key),
                     "fit_ops": fops, "engine_ops_1x": o1, "engine_ops_8x": o8,
                     "novel_matches": novelty(task), "fp": f1 + f8})
    return rows


def sign_p(b, c):
    n = b + c
    return 1.0 if n == 0 else sum(math.comb(n, k) for k in range(b, n + 1)) / 2 ** n


def main():
    OUT.mkdir(exist_ok=True)
    t0 = time.perf_counter()
    dev_ok = 0
    for fam in FAMS:
        for seed in DEV_SEEDS:
            for vid in range(8):
                task = build_variant(fam, seed, vid)
                pair, _ = fit(task)
                dev_ok += 1 if behavioral_match(task, pair, *FAMS[fam]) else 0
    beacon = get_drand_beacon()
    bb = bytes.fromhex(beacon["randomness"])
    seeds, i = [], 0
    while len(seeds) < N_CONFIRM:
        v = int.from_bytes(hashlib.sha256(bb + b"|xcomp|" + i.to_bytes(4, "big")).digest()[:4],
                           "big") % 90000 + 9100000
        if v not in seeds:
            seeds.append(v)
        i += 1
    pre = {"schema": "cain42.rsi_xcomp1.preregistration.v1",
           "organization": "FIRME AI CORPORATION", "status_line": STATUS,
           "study_id": "RSI-XCOMP-1-TWO-INVENTED-PRIMITIVES",
           "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "design": {"families": {k: [v[0], list(v[1])] for k, v in FAMS.items()},
                      "preprocessors": [n for n, _p in PRE],
                      "global_programs": len(P.PROGRAMS),
                      "dev_seeds": DEV_SEEDS, "confirm_seeds": seeds, "n_confirm": N_CONFIRM,
                      "budget": BUDGET, "budget8": BUDGET8},
           "hypotheses": {"H1": "engine 1x/8x <=0.05; gate_only and global_only <=0.10",
                          "H2": "composed >=0.90 on both families",
                          "H3": "0 catalog equivalents; compositions differ across families",
                          "H4": "ablations <=0.10; composed > random p<0.05",
                          "H5": "different compositions selected for X1/X2",
                          "H6": "fit ops + 20 <=3.0x engine 8x"},
           "decision": "TWO_INVENTED_PRIMITIVES_COMPOSE iff H1,H2,H3,H4,H5,H6.",
           "randomness_beacon": beacon,
           "code_hashes": {f: hashlib.sha256((REPO / f).read_bytes()).hexdigest() for f in (
               "cain/meta_evo_v10/xcomp1_two_primitives.py",
               "cain/meta_evo_v10/prim2_global_context.py",
               "cain/meta_evo_v4/empty_lib_engine_v4.py")}}
    pp = OUT / "XCOMP1_PREREGISTRATION.json"
    pp.write_text(json.dumps(pre, indent=1) + "\n")
    ts_ok, tsa = tsr_stamp(pp)
    pre_sha = hashlib.sha256(pp.read_bytes()).hexdigest()
    print("dev exact", dev_ok, "/48; prereg", pre_sha[:16], "rfc3161", ts_ok, flush=True)

    with ProcessPoolExecutor(8) as ex:
        outs = list(ex.map(job, [(f, s, "xcomp1") for f in FAMS for s in seeds]))
    rows = [r for rs in outs for r in rs]
    stats = {}
    for fam in FAMS:
        sub = [r for r in rows if r["family"] == fam]
        stats[fam] = {a: round(st.fmean(1.0 if r[a] else 0.0 for r in sub), 4)
                      for a in ("engine_1x", "engine_8x", "composed", "gate_only",
                                "global_only", "random")}
        stats[fam]["fit_ops"] = round(st.fmean(r["fit_ops"] for r in sub), 1)
        stats[fam]["engine_ops_8x"] = round(st.fmean(r["engine_ops_8x"] for r in sub), 1)
        stats[fam]["match_true"] = round(st.fmean(1.0 if r["match_true"] else 0.0 for r in sub), 4)
        stats[fam]["pairs"] = sorted({(r["fit_pair"][0],
                                       tuple(r["fit_pair"][1]) if r["fit_pair"][1] else None)
                                      for r in sub})
        stats[fam]["novel"] = sum(r["novel_matches"] for r in sub)
        stats[fam]["fp"] = sum(r["fp"] for r in sub)

    def pair(fam):
        d = [int(r["composed"]) - int(r["random"]) for r in rows if r["family"] == fam]
        b, c = sum(1 for x in d if x > 0), sum(1 for x in d if x < 0)
        return {"b": b, "c": c, "p_one_sided": sign_p(b, c)}
    pr = {f: pair(f) for f in FAMS}
    programsets = {frozenset(tuple(r["fit_pair"][1]) for r in rows
                             if r["family"] == f and r["fit_pair"][1]) for f in FAMS}
    H = {
        "H1": all(stats[f]["engine_1x"] <= 0.05 and stats[f]["engine_8x"] <= 0.05
                  and stats[f]["gate_only"] <= 0.10 and stats[f]["global_only"] <= 0.10 for f in FAMS),
        "H2": all(stats[f]["composed"] >= 0.90 for f in FAMS),
        "H3": all(stats[f]["novel"] == 0 for f in FAMS) and len(programsets) > 1,
        "H4": all(stats[f]["gate_only"] <= 0.10 and stats[f]["global_only"] <= 0.10 for f in FAMS)
              and all(pr[f]["p_one_sided"] < 0.05 for f in FAMS),
        "H5": len(programsets) > 1,
        "H6": all(stats[f]["fit_ops"] + 20 <= 3.0 * stats[f]["engine_ops_8x"] for f in FAMS),
    }
    verdict = "TWO_INVENTED_PRIMITIVES_COMPOSE" if all(H.values()) else "NOT_SUPPORTED"
    res = {"schema": "cain42.rsi_xcomp1.results.v1", "status_line": STATUS,
           "study_id": pre["study_id"], "prereg_sha256": pre_sha, "rfc3161_verified": ts_ok,
           "rfc3161_tsa": tsa, "wall_seconds": round(time.perf_counter() - t0, 1),
           "confirm_seeds": seeds, "stats": stats, "contrasts": pr, "flags": H,
           "verdict": verdict, "external_replications": 0, "raw_rows": rows}
    (OUT / "XCOMP1_RESULTS.json").write_text(json.dumps(res, indent=1) + "\n")
    print("\n=== XCOMP-1 ===", verdict)
    print(json.dumps(stats, indent=1))
    print("flags", H)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
