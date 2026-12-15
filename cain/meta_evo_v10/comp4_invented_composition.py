"""RSI-COMP-4 — do invented primitives COMPOSE with existing mechanisms?

INV-1 invented a length-gated scaling primitive and solved a family the engine cannot.
INV-2 induces the gated-transform template. Neither tests the compositional question:

    Can an invented primitive be combined with an existing mechanism to solve a task class
    that NEITHER component solves alone, and can the same selection procedure find a
    DIFFERENT composition for a structurally different family?

Composition space (declared, fitted on dev; hidden never used for fitting):
  preprocessors  id | gated_scale(T,k) | gated_neg(T) | gated_shift(T,c)
                 T in {10,12}, k in {2,-2}, c in {3,-3}
  generators     the engine's eight depth-3 recipes (INV-1 audit used the same set)

Families:
  X  gated_scale(10,2)  then  abs_max(diff1(diff1(x)))
  Y  gated_shift(12,-3) then  drawdown(horner_97_b3(x))
Each family has 8 task variants (input-length/value distributions spanning both sides of T).

Arms per task: ENGINE(1x), ENGINE_8X, COMPOSED (fitted pre x recipe), ABLATE (recipe only),
ABLATE_PRE (pre + sum), RANDOM_COMP (random pair), ORACLE (true pair).

Hypotheses:
  H1 GAP        ENGINE and ENGINE_8X <= 0.05 on both families
  H2            COMPOSED >= 0.90 on both families
  H3 SELECTION  fitted composition behaviourally matches the true one on >= 90% of tasks
  H4 CAUSAL     ABLATE and ABLATE_PRE <= 0.10
  H5 RANDOM     COMPOSED > RANDOM_COMP (p<0.05)
  H6 TRANSFER   the procedure selects different compositions for X and Y
  H7 COST       COMPOSED total <= 2.0x ENGINE_8X total
Decision: INVENTED_COMPOSITION_SUPPORTED iff H1,H2,H4,H5,H6.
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

OUT = REPO / "CAIN42_RSI_COMP4_INVENTED_COMPOSITION_2026-12-13"
STATUS = "AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"
BUDGET, BUDGET8 = 1000, 8000
DEV_SEEDS = [9601, 9602, 9603]
N_CONFIRM = 16
TGRID = (10, 12)
KGRID = (2, -2)
CGRID = (3, -3)

RECIPES = {
    "drawdown_horner": lambda xs: E._r_drawdown(E._t_horner_97_b3(xs)),
    "absmax_ddiff": lambda xs: E._r_abs_max(E._t_diff1(E._t_diff1(xs))),
    "sign_nz_diff": lambda xs: E._r_sign_changes(E._t_nz_filter(E._t_diff1(xs))),
    "lpr_prefix": lambda xs: E._r_longest_pos_run(E._t_prefix_sum(xs)),
    "mpz_sign": lambda xs: E._r_max_prefix_zero(E._t_sign_pm1(xs)),
    "max_win3": lambda xs: E._r_max(E._t_win3_span(xs)),
    "sum_maj": lambda xs: E._r_sum(E._t_win3_maj_pos(xs)),
    "absdiff_x0": lambda xs: (abs(xs[0]) + sum(E._t_abs_diff1(xs))) if xs else 0,
}


def preprocessors():
    out = [("id", {}, lambda xs: list(xs))]
    for T in TGRID:
        for k in KGRID:
            out.append((f"scale_{T}_{k}", {"T": T, "k": k},
                        lambda xs, _T=T, _k=k: [(_k * v if len(xs) >= _T else v) for v in xs]))
        out.append((f"neg_{T}", {"T": T},
                    lambda xs, _T=T: [(-v if len(xs) >= _T else v) for v in xs]))
        for c in CGRID:
            out.append((f"shift_{T}_{c}", {"T": T, "c": c},
                        lambda xs, _T=T, _c=c: [(v + _c if len(xs) >= _T else v) for v in xs]))
    return out


PRE = preprocessors()


def true_pair(fam):
    if fam == "X":
        return ("scale_10_2", RECIPES["absmax_ddiff"])
    return ("shift_12_-3", RECIPES["drawdown_horner"])


def build_variant(fam, seed, vid):
    rng = random.Random(f"comp4|{fam}|{seed}|{vid}")
    T = 10 if fam == "X" else 12
    pool = [max(3, T - 4), T - 2, T - 1, T, T + 1, T + 4, T + 7]
    vmax = [9, 5, 12, 7, 20, 9, 6, 15][vid]
    prep = [0.0, 0.2, 0.1, 0.3, 0.0, 0.15, 0.25, 0.1][vid]
    def gen(n):
        out = []
        for _ in range(n):
            L = rng.choice(pool)
            xs = []
            for j in range(L):
                r = rng.random()
                if r < 0.12:
                    xs.append(0)
                elif xs and r < 0.12 + prep:
                    xs.append(xs[-1])
                else:
                    xs.append(rng.randint(-vmax, vmax))
            out.append(xs)
        return out
    # guarantee both sides of the gate in the visible splits
    tr = gen(8) + [[1] * (T - 2), [2] * (T + 2)]
    te = gen(8) + [[-1] * (T - 1), [3] * (T + 1)]
    hi = gen(10)
    adv = [[0] * 5, [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12], [3, -3] * 6,
           [2] * 11, [-1] * 10 + [5], [1, 1, 2, 2, 3, 3, 4, 4, 5, 5]]
    pname, rec = true_pair(fam)
    pre = next(p for n, _p, p in PRE if n == pname)
    fn = lambda x: rec(pre(x))
    return {"task_id": f"comp4:{fam}:{vid}", "domain": "sequential", "tier": 4,
            "out_type": "int",
            "train": [(x, fn(x)) for x in tr], "adv": [(x, fn(x)) for x in adv],
            "test": [(x, fn(x)) for x in te], "hidden_eval": [(x, fn(x)) for x in hi]}


def fit(task):
    checks = task["train"] + task["adv"] + task["test"]
    ops = 0
    for pname, params, pfn in PRE:
        for rname, rfn in RECIPES.items():
            ok = True
            for x, y in checks:
                ops += 1
                try:
                    if rfn(pfn(x)) != y:
                        ok = False
                        break
                except Exception:
                    ok = False
                    break
            if ok:
                return {"pre": pname, "recipe": rname, "ops": ops}
    return {"pre": None, "recipe": None, "ops": ops}


def behavioral_match(task, fit_pre, fit_rec, true_pre, true_rec):
    if fit_pre is None:
        return False
    fp_ = next(p for n, _p, p in PRE if n == fit_pre)
    tp_ = next(p for n, _p, p in PRE if n == true_pre)
    fr, tr = RECIPES[fit_rec], RECIPES[true_rec]
    for x, _y in task["train"] + task["adv"] + task["test"] + task["hidden_eval"]:
        try:
            if fr(fp_(x)) != tr(tp_(x)):
                return False
        except Exception:
            return False
    return True


def score(task, pname, rname):
    if pname is None:
        return False
    pre = next(p for n, _p, p in PRE if n == pname)
    rec = RECIPES[rname]
    for x, y in task["hidden_eval"]:
        try:
            if rec(pre(x)) != y:
                return False
        except Exception:
            return False
    return True


def engine_run(task, budget, tag):
    ev = IndependentBlindedEvaluatorV4()
    r = E.attempt_empty_library_discovery_v4(
        task, {k: True for k in E.EL_LEVER_CATALOG}, budget,
        random.Random(f"comp4|{tag}|{task['task_id']}"),
        evaluator=ev, blind_id=ev.blind_arm_id("comp4"))
    return bool(r["solved"]), r["total_ops"], r["false_positives"]


def job(args):
    fam, seed, tag = args
    rows = []
    for vid in range(8):
        task = build_variant(fam, seed, vid)
        fitr = fit(task)
        true_p, _ = true_pair(fam)
        true_rec_name = "absmax_ddiff" if fam == "X" else "drawdown_horner"
        e1, o1, f1 = engine_run(task, BUDGET, "e1")
        e8, o8, f8 = engine_run(task, BUDGET8, "e8")
        comp = score(task, fitr["pre"], fitr["recipe"])
        oracle = score(task, true_p, true_rec_name)
        _, true_rfn = true_pair(fam)
        # ablations: recipe only; pre + sum
        def score_fn(pre_fn, rec_fn):
            try:
                return all(rec_fn(pre_fn(x)) == y for x, y in task["hidden_eval"])
            except Exception:
                return False
        true_prefn = next(p for n, _p, p in PRE if n == true_p)
        ablate = score_fn(lambda x: list(x), true_rfn)
        ablate_pre = score_fn(true_prefn, lambda v: sum(v))
        rnd = random.Random(f"comp4|rand|{fam}|{seed}|{vid}").choice(PRE)
        rand_score = score(task, rnd[0], random.Random(f"r|{fam}|{seed}|{vid}").choice(list(RECIPES)))
        rows.append({"family": fam, "seed": seed, "vid": vid,
                     "engine_1x": e1, "engine_8x": e8, "composed": comp,
                     "oracle": oracle, "ablate": ablate, "ablate_pre": ablate_pre,
                     "random_comp": rand_score,
                     "fit_pre": fitr["pre"], "fit_recipe": fitr["recipe"],
                     "fit_ok": fitr["pre"] is not None,
                     "selected_matches": behavioral_match(task, fitr["pre"], fitr["recipe"],
                                                          true_p, true_rec_name),
                     "fit_ops": fitr["ops"], "engine_ops_1x": o1, "engine_ops_8x": o8,
                     "fp": f1 + f8})
    return rows


def sign_p(b, c):
    n = b + c
    return 1.0 if n == 0 else sum(math.comb(n, k) for k in range(b, n + 1)) / 2 ** n


def main():
    OUT.mkdir(exist_ok=True)
    t0 = time.perf_counter()
    # dev sanity: fit must recover the true pair on dev seeds
    dev_ok = 0
    for fam in ("X", "Y"):
        for seed in DEV_SEEDS:
            for vid in range(8):
                task = build_variant(fam, seed, vid)
                f = fit(task)
                true_p, _ = true_pair(fam)
                true_r = "absmax_ddiff" if fam == "X" else "drawdown_horner"
                dev_ok += 1 if (f["pre"] == true_p and f["recipe"] == true_r) else 0
    # freeze + held-out
    beacon = get_drand_beacon()
    bb = bytes.fromhex(beacon["randomness"])
    seeds, i = [], 0
    while len(seeds) < N_CONFIRM:
        v = int.from_bytes(hashlib.sha256(bb + b"|comp4|" + i.to_bytes(4, "big")).digest()[:4],
                           "big") % 90000 + 8700000
        if v not in seeds:
            seeds.append(v)
        i += 1
    pre = {"schema": "cain42.rsi_comp4.preregistration.v1",
           "organization": "FIRME AI CORPORATION", "status_line": STATUS,
           "study_id": "RSI-COMP-4-INVENTED-COMPOSITION",
           "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "design": {"families": {"X": "scale(10,2) then absmax(ddiff)",
                                    "Y": "shift(12,-3) then drawdown(horner)"},
                      "space": {"preprocessors": [n for n, _p, _f in PRE],
                                "recipes": list(RECIPES)},
                      "dev_seeds": DEV_SEEDS, "confirm_seeds": seeds,
                      "n_confirm": N_CONFIRM, "budget": BUDGET, "budget8": BUDGET8},
           "hypotheses": {"H1": "engine 1x and 8x <=0.05 on X and Y",
                          "H2": "composed >=0.90 on both",
                          "H3": "fitted composition matches true >=0.90",
                          "H4": "ablate and ablate_pre <=0.10",
                          "H5": "composed > random composition p<0.05",
                          "H6": "procedure selects different compositions for X and Y",
                          "H7": "composed total <=2.0x engine_8x total"},
           "decision": "INVENTED_COMPOSITION_SUPPORTED iff H1,H2,H4,H5,H6.",
           "randomness_beacon": beacon,
           "code_hashes": {f: hashlib.sha256((REPO / f).read_bytes()).hexdigest() for f in (
               "cain/meta_evo_v10/comp4_invented_composition.py",
               "cain/meta_evo_v4/empty_lib_engine_v4.py")}}
    pp = OUT / "COMP4_PREREGISTRATION.json"
    pp.write_text(json.dumps(pre, indent=1) + "\n")
    ts_ok, tsa = tsr_stamp(pp)
    pre_sha = hashlib.sha256(pp.read_bytes()).hexdigest()
    print("dev exact fits", dev_ok, "/48; prereg", pre_sha[:16], "rfc3161", ts_ok, flush=True)

    with ProcessPoolExecutor(8) as ex:
        outs = list(ex.map(job, [(fam, s, "comp4confirm") for fam in ("X", "Y") for s in seeds]))
    rows = [r for rs in outs for r in rs]
    stats = {}
    for fam in ("X", "Y"):
        sub = [r for r in rows if r["family"] == fam]
        stats[fam] = {a: round(st.fmean(1.0 if r[a] else 0.0 for r in sub), 4)
                      for a in ("engine_1x", "engine_8x", "composed", "oracle",
                                "ablate", "ablate_pre", "random_comp")}
        stats[fam]["fit_ops"] = round(st.fmean(r["fit_ops"] for r in sub), 1)
        stats[fam]["selected_matches"] = round(st.fmean(1.0 if r["selected_matches"] else 0.0 for r in sub), 4)
        stats[fam]["selected_pairs"] = sorted({(r["fit_pre"], r["fit_recipe"]) for r in sub})
        stats[fam]["engine_ops_1x"] = round(st.fmean(r["engine_ops_1x"] for r in sub), 1)
        stats[fam]["engine_ops_8x"] = round(st.fmean(r["engine_ops_8x"] for r in sub), 1)
        stats[fam]["fp"] = sum(r["fp"] for r in sub)
    # pairwise composed vs random
    def pair(fam, a, b):
        d = [int(r[a]) - int(r[b]) for r in rows if r["family"] == fam]
        bb_ = sum(1 for x in d if x > 0); cc = sum(1 for x in d if x < 0)
        return {"b": bb_, "c": cc, "p_one_sided": sign_p(bb_, cc)}
    H = {
        "H1": all(stats[f]["engine_1x"] <= 0.05 and stats[f]["engine_8x"] <= 0.05 for f in ("X", "Y")),
        "H2": all(stats[f]["composed"] >= 0.90 for f in ("X", "Y")),
        "H3": all(stats[f]["selected_matches"] >= 0.90 for f in ("X", "Y")),
        "H4": all(stats[f]["ablate"] <= 0.10 and stats[f]["ablate_pre"] <= 0.10 for f in ("X", "Y")),
        "H5": all(pair(f, "composed", "random_comp")["p_one_sided"] < 0.05 for f in ("X", "Y")),
        "H6": {tuple(map(tuple, stats[f]["selected_pairs"])) for f in ("X", "Y")}.__len__() > 1,
        "H7": all(stats[f]["fit_ops"] + 20 <= 2.0 * stats[f]["engine_ops_8x"] for f in ("X", "Y")),
    }
    verdict = "INVENTED_COMPOSITION_SUPPORTED" if all(H[k] for k in ("H1", "H2", "H4", "H5", "H6")) else "NOT_SUPPORTED"
    res = {"schema": "cain42.rsi_comp4.results.v1", "status_line": STATUS,
           "study_id": pre["study_id"], "prereg_sha256": pre_sha, "rfc3161_verified": ts_ok,
           "rfc3161_tsa": tsa, "wall_seconds": round(time.perf_counter() - t0, 1),
           "confirm_seeds": seeds, "stats": stats, "flags": H, "verdict": verdict,
           "contrasts": {f: {"composed_vs_random": pair(f, "composed", "random_comp")} for f in ("X", "Y")},
           "external_replications": 0, "raw_rows": rows}
    (OUT / "COMP4_RESULTS.json").write_text(json.dumps(res, indent=1) + "\n")
    print("\n=== COMP-4 ===", verdict)
    print(json.dumps(stats, indent=1))
    print("flags", H)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
