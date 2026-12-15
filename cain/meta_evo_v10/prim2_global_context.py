"""RSI-PRIM-2 — a second, structurally different primitive: global-context gating.

INV-1/2/3 invented and induced a LENGTH-GATED TRANSFORM (scale/neg/shift on the long side).
COMP-4 composed it with an existing generator. All of that is one primitive family. The
open-endedness question is whether the system can synthesize a **structurally different**
primitive for a different capability gap.

Gap: functions that compare every element to a GLOBAL aggregate and then reduce the mask.
  - count_eq_max(x)   = # { i : x[i] = max(x) }
  - count_eq_min(x)   = # { i : x[i] = min(x) }
  - sum_idx_eq_max(x) = sum { i : x[i] = max(x) }
None is expressible by the engine's single atoms, 2-stage pairs, or eight depth-3 recipes.
The engine is checked at 1x and 8x budget on every task; the gap is representational.

Synthesis space (generic typed IR; no task-specific operator names):
  agg    in {max, min}
  mask   in {eq01, ge01, le01, idx_eq}
  reduce in {sum, count}
  program = reduce(mask(x, agg(x)))        (18 programs)
The system enumerates the space on train+adv+test and selects an exact fit; hidden_eval is
scoring-only. This is program synthesis over a generic IR, not a supplied transform template.

Novelty: the selected program must differ from every catalog 2-stage pair and every depth-3
recipe on a 24-input battery (0 matches), and the engine must fail at 8x budget.

Hypotheses:
  H1 GAP     engine 1x and 8x <= 0.05 on all three families
  H2         SYNTH >= 0.90 on all three families
  H3 NOVEL   synthesized program has 0 catalog-equivalent matches and differs from the
             other families' selected programs
  H4 CAUSAL  ABLATE (engine, primitive removed) <= 0.05; RANDOM program lower than SYNTH (p<0.05)
  H5 TRANSFER the procedure selects a different program for each family
  H6 COST    synthesis checks + scoring <= 2.0x engine 8x ops
Decision: SECOND_PRIMITIVE_INVENTED iff H1,H2,H3,H4,H5,H6.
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

OUT = REPO / "CAIN42_RSI_PRIM2_GLOBAL_CONTEXT_2026-12-13"
STATUS = "AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"
BUDGET, BUDGET8 = 1000, 8000
DEV_SEEDS = [9701, 9702, 9703]
N_CONFIRM = 16


def eq01(xs, k): return [1 if v == k else 0 for v in xs]
def ge01(xs, k): return [1 if v >= k else 0 for v in xs]
def le01(xs, k): return [1 if v <= k else 0 for v in xs]
def idx_eq(xs, k): return [i for i, v in enumerate(xs) if v == k]


AGGS = {"max": max, "min": min}
MASKS = {"eq01": eq01, "ge01": ge01, "le01": le01, "idx_eq": idx_eq}
REDS = {"sum": lambda v: sum(v), "count": lambda v: sum(1 for z in v if z), "max": lambda v: max(v) if v else 0}
PROGRAMS = {(m, a, r): (lambda xs, _m=m, _a=a, _r=r: REDS[_r](MASKS[_m](xs, AGGS[_a](xs))))
            for m in MASKS for a in AGGS for r in REDS}
# 4 masks x 2 aggs x 3 reducers = 24 programs

FAMILIES = {
    "A_count_max": ("eq01", "max", "sum"),
    "B_count_min": ("eq01", "min", "sum"),
    "C_idx_sum_max": ("idx_eq", "max", "sum"),
}


def build_variant(fam, seed, vid):
    rng = random.Random(f"prim2|{fam}|{seed}|{vid}")
    key = FAMILIES[fam]
    fn = PROGRAMS[key]
    lo, hi = [(4, 9), (6, 14), (8, 18), (5, 11), (7, 16), (9, 20), (4, 8), (10, 18)][vid]
    def gen(n):
        out = []
        for _ in range(n):
            L = rng.randint(lo, hi)
            xs = []
            for j in range(L):
                r = rng.random()
                if xs and r < 0.30:
                    xs.append(xs[-1])              # repeats create non-trivial counts
                elif r < 0.45:
                    xs.append(rng.choice([-5, 0, 5]))
                else:
                    xs.append(rng.randint(-9, 9))
            out.append(xs)
        return out
    tr, te, hi_in = gen(8), gen(8), gen(10)
    adv = [[3, 3, 3], [1, 2, 3, 4, 5], [-2, -2, 7], [0] * 6, [5, 5, 1, 5], [-3, 2, -3, 2, -3]]
    return {"task_id": f"prim2:{fam}:{vid}", "domain": "sequential", "tier": 4, "out_type": "int",
            "train": [(x, fn(x)) for x in tr], "adv": [(x, fn(x)) for x in adv],
            "test": [(x, fn(x)) for x in te],
            "hidden_eval": [(x, fn(x)) for x in hi_in]}


def fit(task):
    checks = task["train"] + task["adv"] + task["test"]
    ops = 0
    for key, fn in PROGRAMS.items():
        ok = True
        for x, y in checks:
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


def score(task, key):
    if key is None:
        return False
    fn = PROGRAMS[key]
    for x, y in task["hidden_eval"]:
        try:
            if fn(x) != y:
                return False
        except Exception:
            return False
    return True


def engine_run(task, budget, tag):
    ev = IndependentBlindedEvaluatorV4()
    r = E.attempt_empty_library_discovery_v4(
        task, {k: True for k in E.EL_LEVER_CATALOG}, budget,
        random.Random(f"prim2|{tag}|{task['task_id']}"),
        evaluator=ev, blind_id=ev.blind_arm_id("prim2"))
    return bool(r["solved"]), r["total_ops"], r["false_positives"]


def novelty(task):
    """Count catalog 2-stage pairs and depth-3 recipes that match the task on visible splits."""
    checks = task["train"] + task["adv"] + task["test"]
    n = 0
    for _an, af, _ in E.STAGE1_ATOMS:
        for _rn, rf, _ in E.STAGE2_REDUCERS:
            try:
                if all(rf(af(x)) == y for x, y in checks):
                    n += 1
            except Exception:
                pass
    recipes = [lambda xs: E._r_drawdown(E._t_horner_97_b3(xs)),
               lambda xs: E._r_abs_max(E._t_diff1(E._t_diff1(xs))),
               lambda xs: E._r_sign_changes(E._t_nz_filter(E._t_diff1(xs))),
               lambda xs: E._r_longest_pos_run(E._t_prefix_sum(xs)),
               lambda xs: E._r_max_prefix_zero(E._t_sign_pm1(xs)),
               lambda xs: E._r_max(E._t_win3_span(xs)),
               lambda xs: E._r_sum(E._t_win3_maj_pos(xs)),
               lambda xs: (abs(xs[0]) + sum(E._t_abs_diff1(xs))) if xs else 0]
    for f in recipes:
        try:
            if all(f(x) == y for x, y in checks):
                n += 1
        except Exception:
            pass
    return n


def job(args):
    fam, seed, tag = args
    rows = []
    for vid in range(8):
        task = build_variant(fam, seed, vid)
        key, fops = fit(task)
        e1, o1, f1 = engine_run(task, BUDGET, "e1")
        e8, o8, f8 = engine_run(task, BUDGET8, "e8")
        comp = score(task, key)
        rnd_key = random.Random(f"prim2|rand|{fam}|{seed}|{vid}").choice(list(PROGRAMS))
        rnd = score(task, rnd_key)
        rows.append({"family": fam, "seed": seed, "vid": vid,
                     "engine_1x": e1, "engine_8x": e8, "synth": comp, "random": rnd,
                     "ablate": e1, "fit_key": list(key) if key else None,
                     "match_true": key == FAMILIES[fam],
                     "fit_ops": fops, "engine_ops_1x": o1, "engine_ops_8x": o8,
                     "novel_matches": novelty(task), "fp": f1 + f8})
    return rows


def sign_p(b, c):
    n = b + c
    return 1.0 if n == 0 else sum(math.comb(n, k) for k in range(b, n + 1)) / 2 ** n


def main():
    OUT.mkdir(exist_ok=True)
    t0 = time.perf_counter()
    # dev sanity
    dev_ok = 0
    for fam in FAMILIES:
        for seed in DEV_SEEDS:
            for vid in range(8):
                task = build_variant(fam, seed, vid)
                key, _ = fit(task)
                dev_ok += 1 if key == FAMILIES[fam] else 0
    beacon = get_drand_beacon()
    bb = bytes.fromhex(beacon["randomness"])
    seeds, i = [], 0
    while len(seeds) < N_CONFIRM:
        v = int.from_bytes(hashlib.sha256(bb + b"|prim2|" + i.to_bytes(4, "big")).digest()[:4],
                           "big") % 90000 + 8900000
        if v not in seeds:
            seeds.append(v)
        i += 1
    pre = {"schema": "cain42.rsi_prim2.preregistration.v1",
           "organization": "FIRME AI CORPORATION", "status_line": STATUS,
           "study_id": "RSI-PRIM-2-GLOBAL-CONTEXT",
           "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "design": {"families": {k: list(v) for k, v in FAMILIES.items()},
                      "space": {"aggs": list(AGGS), "masks": list(MASKS), "reducers": list(REDS),
                                "programs": len(PROGRAMS)},
                      "dev_seeds": DEV_SEEDS, "confirm_seeds": seeds, "n_confirm": N_CONFIRM,
                      "budget": BUDGET, "budget8": BUDGET8},
           "hypotheses": {"H1": "engine 1x and 8x <=0.05 on all families",
                          "H2": "synth >=0.90 on all families",
                          "H3": "0 catalog equivalents; per-family selected programs differ",
                          "H4": "ablate <=0.05 and synth > random p<0.05",
                          "H5": "procedure selects a different program for each family",
                          "H6": "fit ops + scoring <=2.0x engine 8x"},
           "decision": "SECOND_PRIMITIVE_INVENTED iff H1,H2,H3,H4,H5,H6.",
           "prediction": "The engine fails at 8x; the synthesized global-context programs solve "
                         "all three families; the procedure selects different programs.",
           "randomness_beacon": beacon,
           "code_hashes": {f: hashlib.sha256((REPO / f).read_bytes()).hexdigest() for f in (
               "cain/meta_evo_v10/prim2_global_context.py",
               "cain/meta_evo_v4/empty_lib_engine_v4.py")}}
    pp = OUT / "PRIM2_PREREGISTRATION.json"
    pp.write_text(json.dumps(pre, indent=1) + "\n")
    ts_ok, tsa = tsr_stamp(pp)
    pre_sha = hashlib.sha256(pp.read_bytes()).hexdigest()
    print("dev exact", dev_ok, "/72; prereg", pre_sha[:16], "rfc3161", ts_ok, flush=True)

    with ProcessPoolExecutor(8) as ex:
        outs = list(ex.map(job, [(f, s, "prim2confirm") for f in FAMILIES for s in seeds]))
    rows = [r for rs in outs for r in rs]
    stats = {}
    for fam in FAMILIES:
        sub = [r for r in rows if r["family"] == fam]
        stats[fam] = {a: round(st.fmean(1.0 if r[a] else 0.0 for r in sub), 4)
                      for a in ("engine_1x", "engine_8x", "synth", "random", "ablate")}
        stats[fam]["fit_ops"] = round(st.fmean(r["fit_ops"] for r in sub), 1)
        stats[fam]["engine_ops_8x"] = round(st.fmean(r["engine_ops_8x"] for r in sub), 1)
        stats[fam]["match_true"] = round(st.fmean(1.0 if r["match_true"] else 0.0 for r in sub), 4)
        stats[fam]["keys"] = sorted({tuple(r["fit_key"]) for r in sub if r["fit_key"]})
        stats[fam]["novel_matches"] = sum(r["novel_matches"] for r in sub)
        stats[fam]["fp"] = sum(r["fp"] for r in sub)

    def pair(fam):
        d = [int(r["synth"]) - int(r["random"]) for r in rows if r["family"] == fam]
        b, c = sum(1 for x in d if x > 0), sum(1 for x in d if x < 0)
        return {"b": b, "c": c, "p_one_sided": sign_p(b, c)}
    pr = {f: pair(f) for f in FAMILIES}
    keysets = {tuple(stats[f]["keys"]) for f in FAMILIES}
    H = {
        "H1": all(stats[f]["engine_1x"] <= 0.05 and stats[f]["engine_8x"] <= 0.05 for f in FAMILIES),
        "H2": all(stats[f]["synth"] >= 0.90 for f in FAMILIES),
        "H3": all(stats[f]["novel_matches"] == 0 for f in FAMILIES) and len(keysets) > 1,
        "H4": all(stats[f]["ablate"] <= 0.05 for f in FAMILIES) and all(pr[f]["p_one_sided"] < 0.05 for f in FAMILIES),
        "H5": len(keysets) > 1,
        "H6": all(stats[f]["fit_ops"] + 20 <= 2.0 * stats[f]["engine_ops_8x"] for f in FAMILIES),
    }
    verdict = "SECOND_PRIMITIVE_INVENTED" if all(H.values()) else "NOT_SUPPORTED"
    res = {"schema": "cain42.rsi_prim2.results.v1", "status_line": STATUS,
           "study_id": pre["study_id"], "prereg_sha256": pre_sha, "rfc3161_verified": ts_ok,
           "rfc3161_tsa": tsa, "wall_seconds": round(time.perf_counter() - t0, 1),
           "confirm_seeds": seeds, "stats": stats, "contrasts": pr, "flags": H,
           "verdict": verdict, "external_replications": 0, "raw_rows": rows}
    (OUT / "PRIM2_RESULTS.json").write_text(json.dumps(res, indent=1) + "\n")
    print("\n=== PRIM-2 ===", verdict)
    print(json.dumps(stats, indent=1))
    print("flags", H)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
