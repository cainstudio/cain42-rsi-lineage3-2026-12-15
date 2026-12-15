"""RSI-COMP-1 — composition-preserving selection: forward complementarity vs LODO.

HO-21 derived a 5-of-10 lever bundle by leave-one-lever-out (LODO) on four dev domains.
The bundle failed to recover the static all-lever engine (0.8594 vs 0.9486): LODO dropped
`el_three_stage_pipeline_synth` because removing it from ALL cost nothing on dev, even
though it matters on the protected domains. That is the signature of a **complementary**
lever: redundant when every lever is present, necessary in a reduced bundle.

This study tests a forward selection rule that is sensitive to that interaction:

  LODO  = { k : solve(ALL \\ {k}) - solve(ALL) < -0.02 }        (HO-21 rule)
  FWD   = greedy forward from LODO: at each step add the dropped lever whose marginal
          gain on dev is largest, if that gain > +0.02; repeat.

Dev: 4 LODO domains (algebraic, graph, sequential, dynamic), 12 seeds (fresh, non-sealed).
Confirm: 8 protected unseen domains, 24 fresh drand seeds, no outcome leakage.

Arms: ALL10, LODO, FWD, RAND (same size as FWD, random dropped levers), CM (compute-matched
nonrecursive). Primary endpoint: solve on the 8 protected domains.

Preregistered:
  H1  FWD > LODO                (paired one-sided sign test, p<0.05)
  H2  ALL10 - FWD <= 0.03       (recovers the static all-lever ceiling)
  H3  FWD > RAND                (same size; the selected levers, not just more levers)
  H4  FWD - LODO >= 0.03        (minimum effect of interest)
  H5  ops(FWD) / ops(ALL10) <= 1.05
Decision:
  COMPLEMENTARITY_SELECTION_SUPPORTED iff H1,H2,H3,H4,H5
  PARTIAL iff H1 and H3 and not (H2 and H4 and H5)
  NOT_SUPPORTED otherwise.
No model calls. Constructed domains; one host; external replications 0.
"""
from __future__ import annotations

import hashlib
import json
import multiprocessing as mp
import pathlib
import random
import statistics as st
import sys
import time

REPO = pathlib.Path("/root/cain-studio-platform")
sys.path.insert(0, str(REPO))

from cain.meta_evo_v3.phase4_rsi_so2 import get_drand_beacon, tsr_stamp  # noqa: E402
from cain.meta_evo_v4.blinded_evaluator_v4 import IndependentBlindedEvaluatorV4  # noqa: E402
from cain.meta_evo_v4.empty_lib_engine_v4 import attempt_empty_library_discovery_v4  # noqa: E402
from cain.meta_evo_v5.domains_12_v5 import build_task_v5, list_domain_specs_v5  # noqa: E402
from cain.meta_evo_v5.lodo_meta_evolver_v5 import EL_LEVER_CATALOG  # noqa: E402
from cain.meta_evo_v5.universal_nonrec_control_v5 import run_universal_nonrecursive_search  # noqa: E402

OUT = REPO / "CAIN42_RSI_COMP1_COMPLEMENTARITY_2026-12-13"
STATUS = "AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"
KEYS = sorted(EL_LEVER_CATALOG)
ALL = {k: True for k in KEYS}
T4 = ("algebraic", "graph", "sequential", "dynamic")
E8 = ("automata_pattern", "symbolic_logic_boolean", "physics_conservation_ode",
      "information_theory_coding", "optimization_scheduling", "causal_counterfactual",
      "program_transformation", "adversarial_nonstationary")
DEV_SEEDS = [9101 + i for i in range(12)]
N_CONFIRM = 24


def evalmap(mech, seed, domains, tag, budget=1000):
    ev = IndependentBlindedEvaluatorV4()
    bid = ev.blind_arm_id("comp1")
    ops = solved = total = fp = 0
    for dom in domains:
        for sp in list_domain_specs_v5(dom):
            inst = build_task_v5(dom, sp, seed + 100000, tag)
            r = attempt_empty_library_discovery_v4(
                inst, mech, budget,
                random.Random(f"comp1|{tag}|{seed}|{dom}|{sp['id']}"),
                evaluator=ev, blind_id=bid)
            ops += r["total_ops"]
            fp += r["false_positives"]
            total += 1
            solved += 1 if r["solved"] else 0
    return round(solved / max(1, total), 6), ops, fp


def bundle_mech(active):
    return {k: (k in active) for k in KEYS}


def dev_job(args):
    label, seed, active = args
    s, o, f = evalmap(bundle_mech(active), seed, T4, "comp1dev")
    return {"arm": label, "seed": seed, "solve": s, "ops": o, "fp": f,
            "size": len(active), "active": sorted(active)}


def dev():
    t0 = time.perf_counter()
    cache = {}

    def evaluate(active, label):
        key = tuple(sorted(active))
        if key not in cache:
            cache[key] = None
        return key

    # batch evaluator: (label, seed, active)
    jobs = []
    all_key = tuple(KEYS)
    jobs += [("ALL", s, set(KEYS)) for s in DEV_SEEDS]
    for k in KEYS:
        act = set(KEYS) - {k}
        jobs += [(f"-{k}", s, act) for s in DEV_SEEDS]
    with mp.get_context("fork").Pool(8, maxtasksperchild=20) as p:
        rows = p.map(dev_job, jobs, chunksize=1)
    by = {}
    for r in rows:
        by.setdefault(r["arm"], []).append(r)
    full = st.fmean(r["solve"] for r in by["ALL"])
    lodo = [k for k in KEYS if st.fmean(r["solve"] for r in by[f"-{k}"]) - full < -0.02]

    # greedy forward from LODO
    active = set(lodo)
    steps = []
    dropped = [k for k in KEYS if k not in active]
    while dropped:
        jobs = [(f"+{k}", s, active | {k}) for k in dropped for s in DEV_SEEDS]
        with mp.get_context("fork").Pool(8, maxtasksperchild=20) as p:
            frows = p.map(dev_job, jobs, chunksize=1)
        fb = {}
        for r in frows:
            fb.setdefault(r["arm"], []).append(r)
        base = st.fmean(r["solve"] for r in
                        [x for x in rows if x["arm"] == "ALL"])  # not used directly
        cur = st.fmean(evalmap(bundle_mech(active), s, T4, "comp1dev")[0] for s in DEV_SEEDS)
        gains = {k: round(st.fmean(r["solve"] for r in fb[f"+{k}"]) - cur, 4) for k in dropped}
        best = max(gains, key=lambda k: (gains[k], k))
        if gains[best] > 0.02:
            steps.append({"lever": best, "marginal_gain": gains[best]})
            active.add(best)
            dropped.remove(best)
        else:
            break

    out = {
        "schema": "cain42.rsi_comp1.dev.v1",
        "dev_domains": list(T4), "dev_seeds": DEV_SEEDS,
        "full_all": round(full, 4),
        "single_removal_deltas": {k: round(st.fmean(r["solve"] for r in by[f"-{k}"]) - full, 4)
                                  for k in KEYS},
        "lodo_bundle": sorted(lodo),
        "forward_steps": steps,
        "fwd_bundle": sorted(active),
        "fwd_gain_over_lodo": round(
            st.fmean(evalmap(bundle_mech(active), s, T4, "comp1dev")[0] for s in DEV_SEEDS)
            - st.fmean(evalmap(bundle_mech(lodo), s, T4, "comp1dev")[0] for s in DEV_SEEDS), 4),
        "wall_seconds": round(time.perf_counter() - t0, 1),
    }
    OUT.mkdir(exist_ok=True)
    (OUT / "COMP1_DEV.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


def conf_job(args):
    label, seed, active = args
    if label == "CM":
        ev = IndependentBlindedEvaluatorV4()
        bid = ev.blind_arm_id("cm")
        ops = solved = total = fp = 0
        for dom in E8:
            for sp in list_domain_specs_v5(dom):
                inst = build_task_v5(dom, sp, seed + 100000, "comp1conf")
                r = run_universal_nonrecursive_search(
                    inst, budget_ops=760,
                    rng=random.Random(f"comp1|cm|{seed}|{dom}|{sp['id']}"),
                    evaluator=ev, blind_id=bid)
                ops += r["total_ops"]
                fp += r["false_positives"]
                total += 1
                solved += 1 if r["solved"] else 0
        return {"arm": label, "seed": seed, "solve": round(solved / total, 6),
                "ops": ops, "fp": fp}
    s, o, f = evalmap(bundle_mech(active), seed, E8, "comp1conf")
    return {"arm": label, "seed": seed, "solve": s, "ops": o, "fp": f}


def confirm():
    devd = json.loads((OUT / "COMP1_DEV.json").read_text())
    lodo = set(devd["lodo_bundle"])
    fwd = set(devd["fwd_bundle"])
    dropped = [k for k in KEYS if k not in lodo]
    rng = random.Random("comp1|rand|" + hashlib.sha256(
        (OUT / "COMP1_DEV.json").read_bytes()).hexdigest())
    rand = set(rng.sample(dropped, min(len(fwd), len(dropped))))
    beacon = get_drand_beacon()
    bb = bytes.fromhex(beacon["randomness"])
    seeds, i = [], 0
    while len(seeds) < N_CONFIRM:
        s = int.from_bytes(hashlib.sha256(bb + b"|comp1|" + i.to_bytes(4, "big")).digest()[:4],
                           "big") % 90000 + 8100000
        if s not in seeds:
            seeds.append(s)
        i += 1
    arms = {"ALL10": set(KEYS), "LODO": lodo, "FWD": fwd, "RAND": rand}
    pre = {
        "schema": "cain42.rsi_comp1.preregistration.v1",
        "organization": "FIRME AI CORPORATION", "status_line": STATUS,
        "study_id": "RSI-COMP-1-COMPLEMENTARITY",
        "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "question": "Does forward marginal selection recover the complementary lever that "
                    "HO-21's LODO bundle dropped, matching the static all-lever ceiling "
                    "without enabling all levers?",
        "motivation": "HO-21 (BUNDLE_DOES_NOT_RECOVER): LODO dropped "
                      "el_three_stage_pipeline_synth (dev delta 0) but the 5-lever bundle "
                      "scored 0.8594 vs ALL10 0.9486 on 8 protected domains. LODO tests "
                      "removal from ALL, not marginal gain to the reduced bundle.",
        "dev": {"domains": list(T4), "seeds": DEV_SEEDS,
                "lodo_bundle": sorted(lodo), "fwd_bundle": sorted(fwd),
                "forward_steps": devd["forward_steps"],
                "single_removal_deltas": devd["single_removal_deltas"],
                "dev_source": "COMP1_DEV.json (non-sealed exploratory)"},
        "confirm": {"domains": list(E8), "n_seeds": N_CONFIRM, "seeds": seeds,
                    "batteries": {a: sorted(s) for a, s in arms.items()},
                    "cm": "universal nonrecursive, budget 760",
                    "endpoint": "solve on 8 protected unseen domains"},
        "hypotheses": {
            "H1": "FWD > LODO (paired one-sided sign test p<0.05)",
            "H2": "ALL10 - FWD <= 0.03",
            "H3": "FWD > RAND (same size)",
            "H4": "FWD - LODO >= 0.03",
            "H5": "ops(FWD)/ops(ALL10) <= 1.05",
        },
        "decision": "COMPLEMENTARITY_SELECTION_SUPPORTED iff H1,H2,H3,H4,H5; PARTIAL iff "
                    "H1 and H3; NOT_SUPPORTED otherwise.",
        "prediction": "Disclosed dev result: no dropped lever reached the +0.02 forward "
                      "threshold, so FWD = LODO. The marginal gain of "
                      "el_three_stage_pipeline_synth on the 4-domain dev set was exactly 0.0 "
                      "(and el_adaptive_budget_allocator was -0.029). Predict H1 fails and "
                      "ALL10 > LODO on fresh protected seeds: the discovery set, not the "
                      "selector, is the bottleneck. If ALL10 - LODO <= 0.03 the limit does not "
                      "replicate; if it does, no selection rule using this dev set can recover "
                      "the complementary lever.",
        "compute_limit": "dev 12 seeds x (1 ALL + 10 removals + forward steps) on 4 domains; "
                         "confirm 24 seeds x 5 arms on 8 domains; all evaluations charged.",
        "randomness_beacon": beacon,
        "code_hashes": {f: hashlib.sha256((REPO / f).read_bytes()).hexdigest() for f in (
            "cain/meta_evo_v10/comp1_complementarity.py",
            "cain/meta_evo_v4/empty_lib_engine_v4.py",
            "cain/meta_evo_v5/domains_12_v5.py",
            "cain/meta_evo_v5/lodo_meta_evolver_v5.py",
            "cain/meta_evo_v5/universal_nonrec_control_v5.py")},
    }
    pp = OUT / "COMP1_PREREGISTRATION.json"
    pp.write_text(json.dumps(pre, indent=1) + "\n")
    ts_ok, tsa = tsr_stamp(pp)
    pre_sha = hashlib.sha256(pp.read_bytes()).hexdigest()
    print("prereg", pre_sha[:16], "rfc3161", ts_ok, flush=True)

    jobs = [(a, s, arms[a]) for a in ("ALL10", "LODO", "FWD", "RAND") for s in seeds]
    jobs += [("CM", s, None) for s in seeds]
    t0 = time.perf_counter()
    with mp.get_context("fork").Pool(8, maxtasksperchild=20) as p:
        rows = p.map(conf_job, jobs, chunksize=1)
    wall = round(time.perf_counter() - t0, 2)
    by = {}
    for r in rows:
        by.setdefault(r["arm"], []).append(r)
    g = lambda a: [r["solve"] for r in sorted(by[a], key=lambda x: x["seed"])]
    full, lod, fwdv, rnd, cm = (st.fmean(g(a)) for a in ("ALL10", "LODO", "FWD", "RAND", "CM"))
    d = [x - y for x, y in zip(g("FWD"), g("LODO"))]
    m, sd = st.fmean(d), st.stdev(d)
    se = sd / len(d) ** 0.5
    opsf = st.fmean(r["ops"] for r in by["FWD"])
    opsa = st.fmean(r["ops"] for r in by["ALL10"])
    # exact one-sided sign tests
    def sign_p(b, c):
        n = b + c
        return 1.0 if n == 0 else sum(__import__("math").comb(n, k)
                                     for k in range(b, n + 1)) / 2 ** n
    def pair(a1, a2):
        b = c = 0
        for x, y in zip(g(a1), g(a2)):
            if x > y:
                b += 1
            elif x < y:
                c += 1
        return {"b": b, "c": c, "p": sign_p(b, c)}
    p_fwd_lodo = pair("FWD", "LODO")
    p_fwd_rand = pair("FWD", "RAND")
    F = {
        "H1": p_fwd_lodo["p"] < 0.05,
        "H2": full - fwdv <= 0.03,
        "H3": p_fwd_rand["p"] < 0.05,
        "H4": fwdv - lod >= 0.03,
        "H5": opsf / opsa <= 1.05,
    }
    verdict = ("COMPLEMENTARITY_SELECTION_SUPPORTED" if all(F.values()) else
               "PARTIAL" if (F["H1"] and F["H3"]) else "NOT_SUPPORTED")
    out = {
        "schema": "cain42.rsi_comp1.results.v1",
        "organization": "FIRME AI CORPORATION", "status_line": STATUS,
        "study_id": pre["study_id"], "prereg_sha256": pre_sha,
        "rfc3161_verified": ts_ok, "rfc3161_tsa": tsa, "wall_seconds": wall,
        "dev_bundle": {"lodo": sorted(lodo), "fwd": sorted(fwd),
                       "rand": sorted(rand), "forward_steps": devd["forward_steps"]},
        "arms": {a: {"solve": round(st.fmean(g(a)), 6),
                     "ops": round(st.fmean(r["ops"] for r in by[a])),
                     "fp": sum(r["fp"] for r in by[a]),
                     "size": len(arms.get(a, []))} for a in ("ALL10", "LODO", "FWD", "RAND", "CM")},
        "contrasts": {
            "FWD_vs_LODO": {"mean": round(m, 6),
                            "ci95": [round(m - 2.069 * se, 6), round(m + 2.069 * se, 6)],
                            "wins": p_fwd_lodo["b"], "losses": p_fwd_lodo["c"],
                            "p": p_fwd_lodo["p"]},
            "FWD_vs_RAND": p_fwd_rand,
            "FWD_vs_ALL": pair("FWD", "ALL10"),
            "FWD_vs_CM": pair("FWD", "CM"),
        },
        "ops_ratio_fwd_all": round(opsf / opsa, 4),
        "flags": F, "verdict": verdict,
        "external_replications": 0, "raw_rows": rows,
    }
    (OUT / "COMP1_RESULTS.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({k: out[k] for k in ("arms", "contrasts", "ops_ratio_fwd_all",
                                          "flags", "verdict")}, indent=1))


if __name__ == "__main__" and len(sys.argv) > 1:
    if sys.argv[1] == "dev":
        dev()
    elif sys.argv[1] == "confirm":
        confirm()
