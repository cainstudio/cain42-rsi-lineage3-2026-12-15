"""RSI-COMP-2 — composition-exposing discovery and architecture falsification.

Builds a task family that genuinely requires depth-3 composition, verifies that
`el_three_stage_pipeline_synth` has a nonzero marginal gain on a separate development
salt, freezes the family, then runs forward selection on a fresh held-out discovery set.

Family (frozen): 3 functions x 4 input regimes = 12 tasks.
  t1 = abs_max(diff1(diff1(x)))            two list transforms + reducer
  t2 = sign_changes(nz(diff1(x)))          two list transforms + reducer
  t3 = abs(x0) + sum(abs_diff1(x))         list transform + reducer + residual
The engine's single-atom and 2-stage spaces cannot express these; only the depth-3
lever's recipes can (verified analytically in `two_stage_equivalents` and empirically
by the ablations).

Phases:
  A  reproduce COMP-1 baseline (external to this module; verifier already PASS)
  B  dev salt D1: validity gates V1-V8; separate dev salt D2: 3-stage marginal gain
  C  freeze design; draw held-out salt D3 from drand
  D  forward selection from LODO on D2, confirm on D3 vs controls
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
from cain.meta_evo_v5.universal_nonrec_control_v5 import run_universal_nonrecursive_search  # noqa: E402

OUT = REPO / "CAIN42_RSI_COMP2_COMPOSITION_EXPOSING_2026-12-13"
STATUS = "AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"
KEYS = sorted(E.EL_LEVER_CATALOG)
LODO = ["el_dual_register_grammar", "el_fail_fast", "el_fixpoint_graph_grammar",
        "el_stage1_beam_abstraction", "el_two_stage_compositional_synth"]
BUDGET = 1000
DEV_SEEDS = [9201 + i for i in range(12)]
DEV2_SEEDS = [9301 + i for i in range(12)]
N_CONFIRM = 24
REGIMES = {
    "r1": dict(lo=8, hi=16, vmax=9, p_zero=0.18, p_rep=0.20, spike=False),
    "r2": dict(lo=4, hi=8, vmax=5, p_zero=0.10, p_rep=0.40, spike=False),
    "r3": dict(lo=16, hi=24, vmax=20, p_zero=0.05, p_rep=0.10, spike=True),
    "r4": dict(lo=6, hi=10, vmax=9, p_zero=0.0, p_rep=0.30, spike=False),
    "r5": dict(lo=20, hi=30, vmax=12, p_zero=0.02, p_rep=0.05, spike=False),
    "r6": dict(lo=5, hi=7, vmax=3, p_zero=0.25, p_rep=0.25, spike=False),
    "r7": dict(lo=10, hi=14, vmax=30, p_zero=0.10, p_rep=0.15, spike=True),
    "r8": dict(lo=12, hi=18, vmax=6, p_zero=0.30, p_rep=0.35, spike=False),
}
# Dev attempt 1 (preserved in COMP2_DEV_ATTEMPT1_T2_REDUNDANT.json) tested three recipes.
# Two were rejected for cause, not for results:
#   t2 = sign_changes(nz(diff1(x))) is behaviourally identical to sign_changes(diff1(x)):
#        zero and negative share the same sign bucket, so removing zeros cannot change the
#        count. It is a 2-stage function in disguise.
#   t3 = abs(x0) + sum(abs_diff1(x)) is repaired by the CEGIS lever
#        ("cegis_abs_x0(el2:sum(abs_diff1))"), so it is solvable without the 3-stage lever.
# Of the lever's eight recipes, only t1 is strictly beyond every other lever.
FUNCS = {
    "t1_second_diff_peak": lambda xs: E._r_abs_max(E._t_diff1(E._t_diff1(xs))),
}
SURROGATES = {
    "s1_abs_max_diff1": lambda xs: E._r_abs_max(E._t_diff1(xs)),
    "s2_longest_pos_run_prefix": lambda xs: E._r_longest_pos_run(E._t_prefix_sum(xs)),
}
TASKS = [(fn, reg) for fn in FUNCS for reg in REGIMES]


def gen_inputs(rng, reg, n):
    c = REGIMES[reg]
    out = []
    for _ in range(n):
        L = rng.randint(c["lo"], c["hi"])
        xs = []
        for j in range(L):
            r = rng.random()
            if r < c["p_zero"]:
                xs.append(0)
            elif xs and r < c["p_zero"] + c["p_rep"]:
                xs.append(xs[-1])
            elif c["spike"] and r > 0.92:
                xs.append(rng.choice([-25, 25, 40]))
            else:
                xs.append(rng.randint(-c["vmax"], c["vmax"]))
        out.append(xs)
    return out


def task_valid(fn_name, inst):
    """Reject tasks on which a known 2-stage shortcut already matches every visible split."""
    xs = [x for k in ("train", "adv", "test") for x, _ in inst[k]]
    if fn_name.startswith("t1"):
        return any(len(x) >= 3 and E._r_abs_max(E._t_diff1(E._t_diff1(x))) != E._r_abs_max(E._t_diff1(x))
                   for x in xs)
    if fn_name.startswith("t3"):
        return any(x and x[0] != 0 for x in xs)
    return True


def _build_once(fn_name, reg, seed, tag, fn, attempt):
    rt = random.Random(f"comp2|tr|{fn_name}|{reg}|{seed}|{tag}|{attempt}")
    re_ = random.Random(f"comp2|te|{fn_name}|{reg}|{seed}|{tag}|{attempt}")
    rh = random.Random(f"comp2|hi|{fn_name}|{reg}|{seed}|{tag}|{attempt}")
    adv = [[0] * 5, [3, 0, 3, 0, 3, 0, 3], [-3, 0, -3, 0, -3, 0, -3],
           [1, 1, 2, 2, 3, 3], [-5, -2, 0, 2, 5, -1], [2, 2, 2, 2, 2]]
    return {"task_id": f"comp2:{fn_name}:{reg}", "domain": "comp2_depth3", "tier": 4,
            "out_type": "int",
            "train": [(x, fn(x)) for x in gen_inputs(rt, reg, 6)],
            "adv": [(x, fn(x)) for x in adv],
            "test": [(x, fn(x)) for x in gen_inputs(re_, reg, 6)],
            "hidden_eval": [(x, fn(x)) for x in gen_inputs(rh, reg, 8)]}


def build_task(fn_name, reg, seed, tag, fn=None):
    fn = fn or FUNCS[fn_name]
    for attempt in range(60):
        inst = _build_once(fn_name, reg, seed, tag, fn, attempt)
        if task_valid(fn_name, inst):
            return inst
    raise RuntimeError(f"no valid task for {fn_name}/{reg}/{seed}")


def mech(active):
    return {k: (k in active) for k in KEYS}


def eval_seed(active, seed, tag, tasks=TASKS, budget=BUDGET, shuffle=False, fn_over=None):
    ev = IndependentBlindedEvaluatorV4()
    bid = ev.blind_arm_id("comp2")
    solved = total = ops = fp = 0
    for fn_name, reg in tasks:
        fn = fn_over.get(fn_name) if fn_over else None
        inst = build_task(fn_name, reg, seed, tag, fn)
        if shuffle:
            rng = random.Random(f"comp2|shuffle|{fn_name}|{reg}|{seed}|{tag}")
            for k in ("train", "adv", "test"):
                ys = [y for _, y in inst[k]]
                rng.shuffle(ys)
                inst[k] = [(x, y) for (x, _), y in zip(inst[k], ys)]
        if active is None:
            r = run_universal_nonrecursive_search(
                inst, budget_ops=760,
                rng=random.Random(f"comp2|cm|{seed}|{fn_name}|{reg}|{tag}"),
                evaluator=ev, blind_id=bid)
        else:
            r = E.attempt_empty_library_discovery_v4(
                inst, mech(active), budget,
                random.Random(f"comp2|{tag}|{seed}|{fn_name}|{reg}"),
                evaluator=ev, blind_id=bid)
        ops += r["total_ops"]; fp += r["false_positives"]; total += 1
        solved += 1 if r["solved"] else 0
    return {"solve": solved / max(1, total), "ops": ops, "fp": fp, "n": total}


def job(args):
    label, active, seed, tag = args
    r = eval_seed(active, seed, tag)
    r.update({"arm": label, "seed": seed})
    return r


def run_arms(jobs):
    with ProcessPoolExecutor(8) as ex:
        return list(ex.map(job, jobs, chunksize=1))


def mean_arm(rows, arm, key="solve"):
    return st.fmean(r[key] for r in rows if r["arm"] == arm)


def pair(rows, a, b, key="solve"):
    by = {}
    for r in rows:
        by.setdefault(r["seed"], {})[r["arm"]] = r[key]
    seeds = sorted(s for s in by if a in by[s] and b in by[s])
    d = [by[s][a] - by[s][b] for s in seeds]
    b_, c_ = sum(1 for x in d if x > 1e-12), sum(1 for x in d if x < -1e-12)
    n = b_ + c_
    p = 1.0 if n == 0 else sum(math.comb(n, k) for k in range(b_, n + 1)) / 2 ** n
    return {"mean": st.fmean(d), "b": b_, "c": c_, "p_one_sided": p, "n": len(seeds)}


def two_stage_equivalents():
    """Count STAGE1 x STAGE2 expressions that match a family function on visible splits."""
    out = {}
    for fn_name, fn in FUNCS.items():
        eq = 0
        for seed in (1, 2, 3):
            inst = build_task(fn_name, "r1", seed, "equiv")
            splits = inst["train"] + inst["adv"] + inst["test"]
            for _an, afn, _ in E.STAGE1_ATOMS:
                for _rn, rfn, _ in E.STAGE2_REDUCERS:
                    try:
                        if all(rfn(afn(x)) == y for x, y in splits):
                            eq += 1
                    except Exception:
                        pass
        out[fn_name] = eq
    return out


def main():
    OUT.mkdir(exist_ok=True)
    t0 = time.perf_counter()
    # ---------------- Phase B1: validity gates on dev salt D1 ----------------
    single = [k for k in KEYS if k != "el_three_stage_pipeline_synth"]
    arms = {
        "ALL10": set(KEYS),
        "ALL9_no3": set(KEYS) - {"el_three_stage_pipeline_synth"},
        "ONLY3": {"el_three_stage_pipeline_synth"},
        "TWO_STAGE": {"el_stage1_beam_abstraction", "el_two_stage_compositional_synth"},
        "EMPTY": set(),
    }
    for k in single:
        arms["ONLY_" + k] = {k}
    jobs = [(a, sorted(v), s, "comp2dev") for a, v in arms.items() for s in DEV_SEEDS]
    dev_rows = run_arms(jobs)
    dev = {a: {"solve": round(mean_arm(dev_rows, a), 4),
               "ops": round(mean_arm(dev_rows, a, "ops"), 1),
               "fp": sum(r["fp"] for r in dev_rows if r["arm"] == a)}
           for a in arms}
    # controls
    shuf = [eval_seed(set(KEYS), s, "comp2dev", shuffle=True) for s in DEV_SEEDS[:4]]
    sur_tasks = [(n, r) for n in SURROGATES for r in REGIMES]
    sur = st.fmean(eval_seed(sorted(arms["ALL9_no3"]), s, "comp2sur",
                             tasks=sur_tasks, fn_over=SURROGATES)["solve"]
                   for s in DEV_SEEDS[:6])
    equiv = two_stage_equivalents()

    # ---------------- Phase B2: separate dev salt D2 marginal gain ----------------
    d2 = {}
    for a in ("ALL10", "ALL9_no3", "LODO", "LODO_PLUS3"):
        active = (set(KEYS) if a == "ALL10" else
                  set(KEYS) - {"el_three_stage_pipeline_synth"} if a == "ALL9_no3" else
                  set(LODO) if a == "LODO" else set(LODO) | {"el_three_stage_pipeline_synth"})
        d2[a] = round(mean_arm(run_arms([(a, sorted(active), s, "comp2dev2")
                                         for s in DEV2_SEEDS]), a), 4)
    gain2 = round(d2["ALL10"] - d2["ALL9_no3"], 4)

    gates = {
        "V1_ONLY3_ge_0.98": dev["ONLY3"]["solve"] >= 0.98,
        "V2_ALL9_le_0.02": dev["ALL9_no3"]["solve"] <= 0.02,
        "V3_TWO_STAGE_le_0.02": dev["TWO_STAGE"]["solve"] <= 0.02,
        "V4_no_single_lever_gt_0.02": all(dev["ONLY_" + k]["solve"] <= 0.02 for k in single),
        "V5_zero_fp": all(v["fp"] == 0 for v in dev.values()),
        "V6a_shuffled_le_0.02": st.fmean(r["solve"] for r in shuf) <= 0.02,
        "V6b_depth2_surrogate_ge_0.90": sur >= 0.90,
        "V7_dev2_gain_ge_0.50": gain2 >= 0.50,
        "V8_zero_two_stage_equivalents": all(v == 0 for v in equiv.values()),
    }
    all_pass = all(gates.values())
    dev_block = {"schema": "cain42.rsi_comp2.dev.v1", "status_line": STATUS,
                 "budget": BUDGET, "tasks": len(TASKS), "dev_seeds": DEV_SEEDS,
                 "dev2_seeds": DEV2_SEEDS, "arms": dev, "dev2": d2,
                 "dev2_gain_all10_minus_all9": gain2,
                 "surrogate_all9_solve": round(sur, 4),
                 "two_stage_equivalents": equiv,
                 "shuffled_solve": round(st.fmean(r["solve"] for r in shuf), 4),
                 "gates": gates, "all_valid": all_pass,
                 "wall_seconds": round(time.perf_counter() - t0, 1)}
    (OUT / "COMP2_DEV.json").write_text(json.dumps(dev_block, indent=1) + "\n")
    print("DEV", json.dumps(dev, indent=1)); print("D2", d2, "gain", gain2)
    print("gates", gates)
    if not all_pass:
        print("FAMILY INVALID — stopping before freeze/confirm.")
        return 1

    # ---------------- Phase C: freeze + held-out salt ----------------
    beacon = get_drand_beacon()
    bb = bytes.fromhex(beacon["randomness"])
    seeds, i = [], 0
    while len(seeds) < N_CONFIRM:
        s = int.from_bytes(hashlib.sha256(bb + b"|comp2|" + i.to_bytes(4, "big")).digest()[:4],
                           "big") % 90000 + 8300000
        if s not in seeds:
            seeds.append(s)
        i += 1
    family_spec = {"functions": list(FUNCS), "regimes": REGIMES, "tasks": TASKS,
                   "budget": BUDGET, "lodo": LODO, "arms": list(arms)}
    family_hash = hashlib.sha256(json.dumps(family_spec, sort_keys=True).encode()).hexdigest()
    pre = {
        "schema": "cain42.rsi_comp2.preregistration.v1",
        "organization": "FIRME AI CORPORATION", "status_line": STATUS,
        "study_id": "RSI-COMP-2-COMPOSITION-EXPOSING",
        "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "family_spec_sha256": family_hash,
        "dev_evidence_sha256": hashlib.sha256((OUT / "COMP2_DEV.json").read_bytes()).hexdigest(),
        "design": {"family": family_spec, "dev_seeds": DEV_SEEDS, "dev2_seeds": DEV2_SEEDS,
                   "confirm_seeds": seeds, "n_confirm": N_CONFIRM,
                   "forward_start": LODO, "forward_gain_threshold": 0.02,
                   "max_forward_steps": 6},
        "hypotheses": {
            "H1": "FWD > LODO on held-out solve (paired one-sided p<0.05)",
            "H2": "FWD recovers ALL10 within <=6 forward steps AND ALL10-FWD <= 0.03",
            "H3": "FWD > RAND (same size) (p<0.05)",
            "H4": "FWD - LODO >= 0.03",
            "H5": "ops(FWD)/ops(ALL10) <= 1.05",
            "H6": "ALL10 - FWD <= 0.03 (capability parity with static all-lever)"},
        "decision": "SUPPORTED iff H1,H2,H3,H4,H6; PARTIAL_SUFFICIENT_BUNDLE iff "
                    "H1,H3,H4,H6 and not H2; NOT_SUPPORTED otherwise.",
        "prediction": "The 3-stage lever is added first (dev gain ~1.0). The four other "
                      "dropped levers may show ~0 on this family, so FWD may reach 6 levers, "
                      "not ALL10; H2 is genuinely at risk and will be reported as measured.",
        "randomness_beacon": beacon,
        "code_hashes": {f: hashlib.sha256((REPO / f).read_bytes()).hexdigest() for f in (
            "cain/meta_evo_v10/comp2_composition_exposing.py",
            "cain/meta_evo_v4/empty_lib_engine_v4.py",
            "cain/meta_evo_v5/universal_nonrec_control_v5.py")},
    }
    pp = OUT / "COMP2_PREREGISTRATION.json"
    pp.write_text(json.dumps(pre, indent=1) + "\n")
    ts_ok, tsa = tsr_stamp(pp)
    pre_sha = hashlib.sha256(pp.read_bytes()).hexdigest()
    print("frozen", pre_sha[:16], "rfc3161", ts_ok)

    # ---------------- Phase D: forward selection on D2 ----------------
    active = set(LODO)
    steps = []
    fwd_select_ops = 0
    for _ in range(6):
        dropped = [k for k in KEYS if k not in active]
        if not dropped:
            break
        base_rows = run_arms([("base", sorted(active), s, "comp2dev2") for s in DEV2_SEEDS])
        fwd_select_ops += sum(r["ops"] for r in base_rows)
        base = mean_arm(base_rows, "base")
        jobs = [(f"+{k}", sorted(active | {k}), s, "comp2dev2") for k in dropped for s in DEV2_SEEDS]
        rows = run_arms(jobs)
        fwd_select_ops += sum(r["ops"] for r in rows)
        gains = {k: mean_arm(rows, f"+{k}") - base for k in dropped}
        best = max(gains, key=lambda k: (gains[k], k))
        if gains[best] > 0.02:
            steps.append({"lever": best, "gain": round(gains[best], 4)})
            active.add(best)
        else:
            break
    fwd = set(active)

    # ---------------- Phase D confirm on held-out D3 ----------------
    rng = random.Random("comp2|rand|" + pre_sha)
    rand = set(rng.sample([k for k in KEYS if k not in LODO], min(len(fwd), len(KEYS) - len(LODO))))
    confirm_arms = {
        "ALL10": set(KEYS), "LODO": set(LODO), "FWD": set(fwd),
        "RAND": rand, "ALL9_no3": set(KEYS) - {"el_three_stage_pipeline_synth"},
        "TWO_STAGE": {"el_stage1_beam_abstraction", "el_two_stage_compositional_synth"},
        "ONLY3": {"el_three_stage_pipeline_synth"}, "EMPTY": set(),
    }
    jobs = [(a, sorted(v), s, "comp2confirm") for a, v in confirm_arms.items() for s in seeds]
    jobs += [("CM", None, s, "comp2confirm") for s in seeds]
    rows = run_arms(jobs)
    stats = {a: {"solve": round(mean_arm(rows, a), 4),
                 "ops": round(mean_arm(rows, a, "ops"), 1),
                 "fp": sum(r["fp"] for r in rows if r["arm"] == a)} for a in list(confirm_arms) + ["CM"]}
    contrasts = {
        "FWD_vs_LODO": pair(rows, "FWD", "LODO"),
        "FWD_vs_RAND": pair(rows, "FWD", "RAND"),
        "FWD_vs_ALL10": pair(rows, "FWD", "ALL10"),
        "FWD_vs_ALL9": pair(rows, "FWD", "ALL9_no3"),
        "FWD_vs_CM": pair(rows, "FWD", "CM"),
    }
    H = {
        "H1": contrasts["FWD_vs_LODO"]["p_one_sided"] < 0.05 and contrasts["FWD_vs_LODO"]["mean"] > 0,
        "H2": (fwd == set(KEYS)) and len(steps) <= 6 and (stats["ALL10"]["solve"] - stats["FWD"]["solve"]) <= 0.03,
        "H3": contrasts["FWD_vs_RAND"]["p_one_sided"] < 0.05 and contrasts["FWD_vs_RAND"]["mean"] > 0,
        "H4": contrasts["FWD_vs_LODO"]["mean"] >= 0.03,
        "H5": ((stats["FWD"]["ops"] * N_CONFIRM + fwd_select_ops)
               / (stats["ALL10"]["ops"] * N_CONFIRM)) <= 1.05,
        "H6": (stats["ALL10"]["solve"] - stats["FWD"]["solve"]) <= 0.03,
    }
    if all(H[k] for k in ("H1", "H2", "H3", "H4", "H6")):
        verdict = "COMPOSITION_EXPOSING_SELECTION_SUPPORTED"
    elif all(H[k] for k in ("H1", "H3", "H4", "H6")):
        verdict = "PARTIAL_SUFFICIENT_BUNDLE"
    else:
        verdict = "NOT_SUPPORTED"
    res = {"schema": "cain42.rsi_comp2.results.v1", "status_line": STATUS,
           "study_id": pre["study_id"], "prereg_sha256": pre_sha, "rfc3161_verified": ts_ok,
           "rfc3161_tsa": tsa, "wall_seconds": round(time.perf_counter() - t0, 1),
           "family_spec_sha256": family_hash, "confirm_seeds": seeds,
           "forward_steps": steps, "forward_select_ops": fwd_select_ops,
           "fwd_total_ops_incl_selection": stats["FWD"]["ops"] * N_CONFIRM + fwd_select_ops,
           "all10_total_ops": stats["ALL10"]["ops"] * N_CONFIRM,
           "fwd_bundle": sorted(fwd), "fwd_size": len(fwd),
           "arms": stats, "contrasts": contrasts, "flags": H, "verdict": verdict,
           "external_replications": 0, "raw_rows": rows}
    (OUT / "COMP2_RESULTS.json").write_text(json.dumps(res, indent=1) + "\n")
    print("\n=== COMP-2 ===", verdict)
    print("fwd", sorted(fwd), "steps", steps)
    print("arms", stats)
    print("contrasts", contrasts)
    print("flags", H)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
