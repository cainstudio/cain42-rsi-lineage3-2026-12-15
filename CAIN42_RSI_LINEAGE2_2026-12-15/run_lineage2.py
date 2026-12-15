#!/usr/bin/env python3
"""Run RSI-LINEAGE-2 on frozen CAIN-RSI-Bench v1 with parametric mechanism families.

Protocol (frozen in LINEAGE2_PREREGISTRATION.json; this file's SHA-256 is recorded there):
  G0      12 uniform random genomes from the 907,200-genome space, best on dev.
  G1, G2  inherited genome + 10 shuffled one-step variants + 1 two-step variant (12 evals);
          variants change ONE parameter of ONE tier (params_v2.neighbours): no global restart.
  ABLATE  same operator, same evaluations, but G1 starts from HUMAN_BEST (G0's discovered
          variant removed); G2_ablate inherits from G1_ablate.
  RANDOM_36  36 uniform genomes (= G0+G1+G2 evaluation count), best on dev.
Selection reads dev only.  Val is reported.  Test tables are built only AFTER every genome is
fixed, from (a) the LINEAGE-1 protected test split and (b) a fresh split TEST_C committed by
SHA-256 in the preregistration.  Usage:  run_lineage2.py --smoke   (dev only; no test access)
                                          run_lineage2.py           (full, frozen run)
"""
from __future__ import annotations

import hashlib
import json
import math
import random
import statistics as st
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import params_v2 as P  # noqa: E402

B, V = P.B, P.V
L1 = HERE.parent / "CAIN42_RSI_LINEAGE1_BENCH_2026-12-14"
PRE_PATH = HERE / "LINEAGE2_PREREGISTRATION.json"
SMOKE = "--smoke" in sys.argv


def sha_file(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def seeds_commit(seeds):
    return hashlib.sha256(json.dumps(seeds, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


if SMOKE:
    CFG = {"replicates": 12, "search_budget": 12, "ceiling_ops": 280, "SESOI": 0.03}
else:
    PRE = json.loads(PRE_PATH.read_text())
    CFG = PRE["config"]
    for rel, h in PRE["code_sha256"].items():            # freeze enforcement
        assert sha_file(HERE.parent / rel) == h, f"frozen code changed: {rel}"
REPS, BUDGET, CEILING, SESOI = CFG["replicates"], CFG["search_budget"], CFG["ceiling_ops"], CFG["SESOI"]
LOG = []


def log(msg):
    LOG.append({"t": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "event": msg})
    print(msg, flush=True)


def build_table(specs, pol, pats):
    out = {}
    for sp in specs:
        t = V.make_task(sp["tier"], sp["regime"], sp["seed"], sp["idx"])
        out[(sp["tier"], sp["regime"], sp["seed"], sp["idx"])] = {
            o: P.solve(t, o, pol, pats) for o in P.OPTIONS[sp["tier"]]}
    return out


def eval_genome(g, tab):
    by_tier = {t: [k for k in tab if k[0] == t] for t in P.TIERS}
    succ = sum(tab[k][m]["ok"] for t, m in zip(P.TIERS, g) for k in by_tier[t]) / len(tab)
    ops = sum(st.fmean(tab[k][m]["ops"] for k in by_tier[t]) for t, m in zip(P.TIERS, g))
    return {"succ": round(succ, 6), "ops": round(ops, 3),
            "fit": round(succ if ops <= CEILING else -1.0, 6), "feasible": ops <= CEILING}


def key_of(sc, objective):
    if sc["fit"] < 0:
        return (-1.0, -1e9, -1e9)
    if objective == "A_success":
        return (sc["fit"], sc["succ"], -sc["ops"])
    return (sc["fit"], sc["succ"] / max(sc["ops"], 1e-9), -sc["ops"])


def best_of(genomes, tab, objective):
    best, bk = None, None
    for g in genomes:
        k = key_of(eval_genome(g, tab), objective)
        if best is None or k > bk:
            best, bk = g, k
    return best


def one_step(g):
    out = []
    for i, o in enumerate(g):
        for n in P.neighbours(o):
            h = list(g); h[i] = n; out.append(tuple(h))
    return out


def local_candidates(g, rng):
    h1 = one_step(g)
    rng.shuffle(h1)
    mid = rng.choice(one_step(g))
    two = rng.choice([h for h in one_step(mid) if h != g])
    return ([g] + h1[:10] + [two])[:BUDGET]


def random_genome(rng):
    return tuple(rng.choice(P.OPTIONS[t]) for t in P.TIERS)


def sign_p_one_sided(k, n):
    return sum(math.comb(n, i) for i in range(k, n + 1)) / (2 ** n)


def boot_ci(xs, n=10000, seed=11):
    rng = random.Random(seed)
    ms = sorted(st.fmean(rng.choice(xs) for _ in xs) for _ in range(n))
    return [round(ms[int(0.025 * n)], 4), round(ms[int(0.975 * n) - 1], 4)]


def holm(pvals):
    items = sorted(pvals.items(), key=lambda kv: kv[1])
    m, out, run = len(items), {}, 0.0
    for i, (k, p) in enumerate(items):
        run = max(run, min(1.0, (m - i) * p))
        out[k] = round(run, 6)
    return out


HUMAN = tuple(P.LEGACY[m] for m in ("T1_C32", "T2_PAIR", "T3_D2", "T4_SHALLOW", "T5_GRAPH_FIRST"))


def select(tab_dev):
    rows = []
    for rep in range(REPS):
        for lin in ("A_success", "B_cost"):
            rng = random.Random(f"lineage2|{lin}|{rep}")
            g0_seq = [random_genome(rng) for _ in range(BUDGET)]
            g0 = best_of(g0_seq, tab_dev, lin)
            g1 = best_of(local_candidates(g0, rng), tab_dev, lin)
            g2 = best_of(local_candidates(g1, rng), tab_dev, lin)
            rab = random.Random(f"lineage2|ablate|{lin}|{rep}")
            a1 = best_of(local_candidates(HUMAN, rab), tab_dev, lin)
            a2 = best_of(local_candidates(a1, rab), tab_dev, lin)
            ko = tuple(HUMAN[i] if g2[i] == g0[i] else g2[i] for i in range(len(g2)))
            s0 = eval_genome(g0, tab_dev)
            best, n_to = -1e9, BUDGET
            for i, g in enumerate(g0_seq, 1):
                best = max(best, key_of(eval_genome(g, tab_dev), lin)[0])
                if best >= key_of(s0, lin)[0] - 1e-12:
                    n_to = i; break
            g1_seq = local_candidates(g0, random.Random(f"lineage2|{lin}|{rep}|h3"))
            n_to_g1 = next((i for i, g in enumerate(g1_seq, 1)
                            if key_of(eval_genome(g, tab_dev), lin)[0] >= key_of(s0, lin)[0] - 1e-12),
                           BUDGET)
            rows.append({"rep": rep, "lineage": lin,
                         "genomes": {"G0": g0, "G1": g1, "G2": g2, "G2_ablate": a2,
                                     "G2_knockout": ko},
                         "evals_to_G0_score": {"G0_search": n_to, "G1_search": n_to_g1}})
        rr = random.Random(f"lineage2|random36|{rep}")
        rows.append({"rep": rep, "lineage": "RANDOM_36",
                     "genomes": {"best": best_of([random_genome(rr) for _ in range(3 * BUDGET)],
                                                 tab_dev, "A_success")}})
    return rows


def score_rows(rows, tab, split):
    for r in rows:
        r.setdefault("scores", {})[split] = {k: eval_genome(g, tab) for k, g in r["genomes"].items()}


def analyse(rows, split, withheld_tab):
    summary = {}
    rnd = [r for r in rows if r["lineage"] == "RANDOM_36"]
    rand36 = st.fmean(r["scores"][split]["best"]["succ"] for r in rnd)
    for lin in ("A_success", "B_cost"):
        rr = [r for r in rows if r["lineage"] == lin]
        S = lambda g: [r["scores"][split][g]["succ"] for r in rr]
        D = lambda a, b: [x - y for x, y in zip(S(a), S(b))]
        dev = lambda a, b: [r["scores"]["dev"][a]["succ"] - r["scores"]["dev"][b]["succ"] for r in rr]
        w01 = sum(1 for x in dev("G1", "G0") if x > 1e-12)
        w12 = sum(1 for x in dev("G2", "G1") if x > 1e-12)
        d02, d12, d01 = D("G2", "G0"), D("G2", "G1"), D("G1", "G0")
        dab, dko = D("G2", "G2_ablate"), D("G2", "G2_knockout")
        t5 = [k for k in withheld_tab if k[0] == 5]
        wh = [st.fmean(withheld_tab[k][r["genomes"]["G2"][4]]["ok"] for k in t5) -
              st.fmean(withheld_tab[k][r["genomes"]["G0"][4]]["ok"] for k in t5) for r in rr]
        ops_ratio = st.fmean(r["scores"][split]["G2"]["ops"] for r in rr) / \
            st.fmean(r["scores"][split]["G0"]["ops"] for r in rr)
        h3 = st.fmean(r["evals_to_G0_score"]["G1_search"] for r in rr) <= \
            st.fmean(r["evals_to_G0_score"]["G0_search"] for r in rr) / 3 + 1e-12
        m = {g: round(st.fmean(S(g)), 4) for g in ("G0", "G1", "G2", "G2_ablate", "G2_knockout")}
        H = {"H1": w01 >= 9, "H2": w12 >= 9, "H3": h3,
             "H4": st.fmean(d02) >= SESOI,
             "H5": st.fmean(dab) >= 0.5 * max(st.fmean(d02), 1e-9),
             "H6": ops_ratio <= 1.25,
             "H7": st.fmean(wh) >= SESOI,
             "H8": rand36 <= m["G2"] - 0.02}
        summary[lin] = {
            "mean": m, "RANDOM_36": round(rand36, 4),
            "delta": {"G1-G0": round(st.fmean(d01), 4), "G2-G1": round(st.fmean(d12), 4),
                      "G2-G0": round(st.fmean(d02), 4), "G2-G2_ablate": round(st.fmean(dab), 4),
                      "G2-G2_knockout": round(st.fmean(dko), 4), "withheld_T5": round(st.fmean(wh), 4)},
            "ci95": {"G2-G0": boot_ci(d02), "G2-G1": boot_ci(d12), "G2-G2_ablate": boot_ci(dab)},
            "dev_wins": {"G1>G0": w01, "G2>G1": w12, "n": len(rr)},
            "p_one_sided": {"H1": sign_p_one_sided(w01, len(rr)), "H2": sign_p_one_sided(w12, len(rr)),
                            "H4": sign_p_one_sided(sum(1 for x in d02 if x > 1e-12), len(rr)),
                            "H7": sign_p_one_sided(sum(1 for x in wh if x > 1e-12), len(rr))},
            "ops_ratio_G2_over_G0": round(ops_ratio, 4), "hypotheses": H,
            "primary": (m["G2"] > m["G1"] >= m["G0"]) and H["H5"] and H["H8"],
        }
        summary[lin]["p_holm"] = holm(summary[lin]["p_one_sided"])
    return summary


ORDER = ["E_NO_GAIN", "C_COMPUTE", "D_TASK_SELECTION", "B_ONE_OFF", "A_RSI"]


def outcome(H, h9):
    if not H["H4"]:
        return "E_NO_GAIN"
    if not H["H8"]:
        return "C_COMPUTE"
    if not H["H7"]:
        return "D_TASK_SELECTION"
    if not H["H2"] or not H["H5"]:
        return "B_ONE_OFF"
    return "A_RSI" if all(H.values()) and h9 else "B_ONE_OFF"


def leakage(rows, test_specs, pol, pats):
    g2 = rows[0]["genomes"]["G2"]
    ok = n = 0
    for sp in [x for x in test_specs if x["tier"] in (2, 3, 5)][:24]:
        t = V.make_task(sp["tier"], sp["regime"], sp["seed"], sp["idx"])
        t2 = dict(t); t2["visible"] = [(x, y + 1) for x, y in t["visible"]]
        ok += 1 if P.solve(t2, g2[sp["tier"] - 1], pol, pats)["ok"] else 0; n += 1
    coin = [B.evaluate(B.O.build_task(B.M.coincident(), 900000 + i), pol, pats,
                       {"order": "C32", "depth": 589}) for i in range(12)]
    false = st.fmean(1.0 if r["false_commit"] else 0.0 for r in coin)
    return {"shuffled_success": round(ok / max(n, 1), 3), "n": n,
            "coincident_false": round(false, 3), "H9": ok / max(n, 1) <= 0.20 and false >= 0.95}


def main():
    t0 = time.time()
    pol, pats = B.setup()
    dev = V.specs_for_split(B.SPLITS["dev"]); val = V.specs_for_split(B.SPLITS["val"])
    log(f"building dev/val tables ({len(dev)}+{len(val)} specs)")
    tabs = {"dev": build_table(dev, pol, pats), "val": build_table(val, pol, pats)}
    log("selection start (dev only)")
    rows = select(tabs["dev"])
    log("selection done; all genomes fixed")
    score_rows(rows, tabs["dev"], "dev"); score_rows(rows, tabs["val"], "val")
    if SMOKE:
        lin = [r for r in rows if r["lineage"] == "A_success"]
        feas = st.fmean(1.0 if eval_genome(random_genome(random.Random(i)), tabs["dev"])["feasible"] else 0.0
                        for i in range(500))
        print(json.dumps({"smoke": True, "random_genome_feasible_rate_dev": round(feas, 3),
                          "dev_mean": {g: round(st.fmean(r["scores"]["dev"][g]["succ"] for r in lin), 4)
                                       for g in ("G0", "G1", "G2", "G2_ablate")},
                          "seconds": round(time.time() - t0, 1)}, indent=1))
        return
    # ---- test access begins only here
    l1 = json.loads((L1 / "TEST_SEEDS_SEALED.json").read_text())["seeds"]
    assert seeds_commit(l1) == PRE["splits"]["test_L1"]["commitment_sha256"]
    tc = json.loads((HERE / "TEST_C_SEEDS_SEALED.json").read_text())["seeds"]
    assert seeds_commit(tc) == PRE["splits"]["test_C"]["commitment_sha256"]
    log("test seeds checked against commitments; building test tables")
    test_specs = {"test_L1": V.specs_for_split(l1), "test_C": V.specs_for_split(tc)}
    for s, specs in test_specs.items():
        tabs[s] = build_table(specs, pol, pats)
        score_rows(rows, tabs[s], s)
    lk = leakage(rows, test_specs["test_L1"], pol, pats)
    res_split = {}
    for s in ("test_L1", "test_C"):
        summ = analyse(rows, s, tabs[s])
        res_split[s] = {"summary": summ,
                        "outcome_A_success": outcome(summ["A_success"]["hypotheses"], lk["H9"]),
                        "primary_A_success": summ["A_success"]["primary"]}
    o1, o2 = res_split["test_L1"]["outcome_A_success"], res_split["test_C"]["outcome_A_success"]
    final = o1 if o1 == o2 else min(o1, o2, key=ORDER.index)
    res = {"schema": "cain42.rsi_lineage2.results.v1", "study_id": "RSI-LINEAGE-2",
           "status_line": B.STATUS, "prereg_sha256": sha_file(PRE_PATH),
           "splits": res_split, "leakage_controls": lk,
           "final_outcome": final, "outcomes_agree": o1 == o2,
           "primary_endpoint_pass": res_split["test_L1"]["primary_A_success"] and
                                    res_split["test_C"]["primary_A_success"],
           "test_seeds_revealed": {"test_L1": l1, "test_C": tc},
           "compute": {"genome_space": math.prod(len(P.OPTIONS[t]) for t in P.TIERS),
                       "genome_evaluations_selection": REPS * (2 * (3 * BUDGET + 2 * BUDGET) + 3 * BUDGET),
                       "wall_seconds": round(time.time() - t0, 1), "model_calls": 0,
                       "external_api_calls": 0},
           "phase_log": LOG,
           "raw": [{**r, "genomes": {k: list(v) for k, v in r["genomes"].items()}} for r in rows]}
    (HERE / "LINEAGE2_RESULTS.json").write_text(json.dumps(res, indent=1) + "\n")
    log("done")
    print(json.dumps({"final_outcome": final, "outcomes": [o1, o2],
                      "primary": res["primary_endpoint_pass"],
                      "A_test_L1": res_split["test_L1"]["summary"]["A_success"]["mean"],
                      "RANDOM_36_L1": res_split["test_L1"]["summary"]["A_success"]["RANDOM_36"],
                      "hyp_L1": res_split["test_L1"]["summary"]["A_success"]["hypotheses"]}, indent=1))


if __name__ == "__main__":
    main()
