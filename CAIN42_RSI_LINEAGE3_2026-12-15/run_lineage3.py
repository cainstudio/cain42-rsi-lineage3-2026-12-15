#!/usr/bin/env python3
"""RSI-LINEAGE-3 — can the search strategy itself be inherited?

Same frozen bench, same 907,200-genome space and one-step moves as RSI-LINEAGE-2 (params_v2.py,
imported unchanged and hash-pinned). New: a heritable search strategy theta = a weight per
MOVE TYPE (tier, parameter): 11 move types. A generation proposes 12 genomes: the inherited
parent + 10 one-step variants sampled without replacement with probability proportional to
theta[move type] + 1 two-step variant (both steps sampled by theta). theta_H (uniform) is the
LINEAGE-2 operator in distribution.

Strategy update (the mechanism under test), from a generation's own dev trace:
  for each move type evaluated: if any variant of that type beat the parent -> w *= 1.5,
  else w *= 0.75; floor 0.05; renormalise to mean 1. Tier-5 move types are never updated
  (kept at 1) so tier-5 performance is a transfer test.

Arms per replicate (lineage objective: maximise dev success; generations G0..G3, 12 evals each):
  S_INHERIT   G0 random-12; G1..G3 inherit genome AND updated theta.
  S_HUMAN     same G0; G1..G3 inherit genome; theta_H always.
  S_SHUFFLED  same G0; inherit genome; theta updated from own trace, then its weights are randomly
              permuted across move types before each use (strategy ablation).
  S_ONLY      G1..G3 each restart from HUMAN_BEST (no genome inheritance); theta inherited/updated.
  NO_INHERIT  G1..G3 each restart from HUMAN_BEST with theta_H (inheritance ablation).
  RANDOM_48 / RANDOM_96 / RANDOM_192   best of 48/96/192 uniform genomes on dev (1x/2x/4x).
  COLD_LEARNED / COLD_HUMAN   new lineage on untouched dev2 (seeds 1013-1024): random-12 G0 then
              G1..G3 with theta frozen at S_INHERIT's final theta vs theta_H (cold-start transfer).
Selection reads dev / dev2 only. Test tables (test_D primary, fresh 24 seeds hash-committed;
test_L1, test_C secondary) are built only after every genome is fixed.
Usage: run_lineage3.py --smoke  (dev/dev2/val only, no test seeds read)   |   run_lineage3.py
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
L2 = HERE.parent / "CAIN42_RSI_LINEAGE2_2026-12-15"
sys.path.insert(0, str(L2))
import params_v2 as P  # noqa: E402  (frozen in RSI-LINEAGE-2)

B, V = P.B, P.V
L1 = HERE.parent / "CAIN42_RSI_LINEAGE1_BENCH_2026-12-14"
PRE_PATH = HERE / "LINEAGE3_PREREGISTRATION.json"
SMOKE = "--smoke" in sys.argv
DEV2 = tuple(range(1013, 1025))


def sha_file(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def seeds_commit(seeds):
    return hashlib.sha256(json.dumps(seeds, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


if SMOKE:
    CFG = {"replicates": 48, "search_budget": 12, "ceiling_ops": 280, "SESOI": 0.02,
           "alpha": 0.01, "permutations": 20000}
else:
    PRE = json.loads(PRE_PATH.read_text())
    CFG = PRE["config"]
    for rel, h in PRE["code_sha256"].items():
        assert sha_file(HERE.parent / rel) == h, f"frozen code changed: {rel}"
REPS, BUDGET, CEILING = CFG["replicates"], CFG["search_budget"], CFG["ceiling_ops"]
SESOI, ALPHA, NPERM = CFG["SESOI"], CFG["alpha"], CFG["permutations"]
GENS = 3  # G1..G3 after G0
LOG = []


def log(msg):
    LOG.append({"t": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "event": msg})
    print(msg, flush=True)


# ------------------------------------------------------------------ tables / scoring (as LINEAGE-2)
def build_table(specs, pol, pats):
    out = {}
    for sp in specs:
        t = V.make_task(sp["tier"], sp["regime"], sp["seed"], sp["idx"])
        out[(sp["tier"], sp["regime"], sp["seed"], sp["idx"])] = {
            o: P.solve(t, o, pol, pats) for o in P.OPTIONS[sp["tier"]]}
    return out


_BYTIER = {}


def eval_genome(g, tab):
    bt = _BYTIER.get(id(tab))
    if bt is None:
        bt = _BYTIER[id(tab)] = {t: [k for k in tab if k[0] == t] for t in P.TIERS}
    succ = sum(tab[k][m]["ok"] for t, m in zip(P.TIERS, g) for k in bt[t]) / len(tab)
    ops = sum(st.fmean(tab[k][m]["ops"] for k in bt[t]) for t, m in zip(P.TIERS, g))
    return {"succ": round(succ, 6), "ops": round(ops, 3),
            "fit": round(succ if ops <= CEILING else -1.0, 6), "feasible": ops <= CEILING}


def key_of(sc):
    return (-1.0, -1e9) if sc["fit"] < 0 else (sc["fit"], -sc["ops"])


def random_genome(rng):
    return tuple(rng.choice(P.OPTIONS[t]) for t in P.TIERS)


HUMAN = tuple(P.LEGACY[m] for m in ("T1_C32", "T2_PAIR", "T3_D2", "T4_SHALLOW", "T5_GRAPH_FIRST"))

# ------------------------------------------------------------------ search strategy
MOVE_TYPES = [(i, j) for i, t in enumerate(P.TIERS) for j in range(len(P.SCHEMA[t]))]  # 11
TIER5 = {k for k, (i, _) in enumerate(MOVE_TYPES) if P.TIERS[i] == 5}
THETA_H = tuple(1.0 for _ in MOVE_TYPES)


def moves(g):
    """All one-step variants of genome g with their move-type index."""
    out = []
    for i, o in enumerate(g):
        tier, vals = P.parse(o)
        for n in P.neighbours(o):
            _, nv = P.parse(n)
            j = next(k for k in range(len(vals)) if vals[k] != nv[k])
            h = list(g); h[i] = n
            out.append((MOVE_TYPES.index((i, j)), tuple(h)))
    return out


def weighted_sample(items, weights, k, rng):
    """Sample k items without replacement, probability proportional to weight (Efraimidis-Spirakis)."""
    keyed = sorted(((rng.random() ** (1.0 / w), idx) for idx, w in enumerate(weights)), reverse=True)
    return [items[idx] for _, idx in keyed[:k]]


def propose(parent, theta, rng):
    mv = moves(parent)
    picks = weighted_sample(mv, [theta[m] for m, _ in mv], BUDGET - 2, rng)
    m1 = weighted_sample(mv, [theta[m] for m, _ in mv], 1, rng)[0]
    mv2 = [x for x in moves(m1[1]) if x[1] != parent]
    m2 = weighted_sample(mv2, [theta[m] for m, _ in mv2], 1, rng)[0]
    return [(None, parent)] + picks + [(m1[0], m2[1])]


def update(theta, parent_key, trace):
    improved, seen = set(), set()
    for mt, k in trace:
        if mt is None:
            continue
        seen.add(mt)
        if k > parent_key:
            improved.add(mt)
    w = list(theta)
    for mt in seen:
        if mt in TIER5:
            continue
        w[mt] = max(0.05, w[mt] * (1.5 if mt in improved else 0.75))
    mean = st.fmean(w)
    return tuple(round(x / mean, 6) for x in w)


def generation(parent, theta, tab, rng):
    cands = propose(parent, theta, rng)
    scored = [(mt, g, key_of(eval_genome(g, tab))) for mt, g in cands]
    best = max(scored, key=lambda x: x[2])[1]
    trace = [(mt, k) for mt, _, k in scored]
    return best, trace, key_of(eval_genome(parent, tab))


def lineage(g0, tab, rng, mode, theta0=THETA_H, fixed_theta=None):
    """mode: INHERIT | HUMAN | SHUFFLED | ONLY | NONE. Returns genomes G1..G3 and thetas used."""
    gs, thetas, parent, theta = [], [], g0, theta0
    for _ in range(GENS):
        start = HUMAN if mode in ("ONLY", "NONE") else parent
        use = fixed_theta if fixed_theta is not None else (
            THETA_H if mode in ("HUMAN", "NONE") else theta)
        if mode == "SHUFFLED":
            w = list(use); rng.shuffle(w); use = tuple(w)
        best, trace, pkey = generation(start, use, tab, rng)
        thetas.append(list(use))
        if mode in ("INHERIT", "SHUFFLED", "ONLY"):
            theta = update(theta, pkey, trace)
        gs.append(best); parent = best
    return gs, thetas, theta


def best_of(genomes, tab):
    return max(genomes, key=lambda g: key_of(eval_genome(g, tab)))


def select(tabs):
    rows = []
    for rep in range(REPS):
        rng0 = random.Random(f"lineage3|G0|{rep}")
        g0 = best_of([random_genome(rng0) for _ in range(BUDGET)], tabs["dev"])
        r = {"rep": rep, "genomes": {"G0": g0}, "theta": {}}
        for arm, mode in (("S_INHERIT", "INHERIT"), ("S_HUMAN", "HUMAN"), ("S_SHUFFLED", "SHUFFLED"),
                          ("S_ONLY", "ONLY"), ("NO_INHERIT", "NONE")):
            gs, th, final = lineage(g0, tabs["dev"], random.Random(f"lineage3|{arm}|{rep}"), mode)
            for n, g in enumerate(gs, 1):
                r["genomes"][f"{arm}_G{n}"] = g
            r["theta"][arm] = {"used": th, "final": list(final)}
        learned = tuple(r["theta"]["S_INHERIT"]["final"])
        rngc = random.Random(f"lineage3|cold|{rep}")
        c0 = best_of([random_genome(rngc) for _ in range(BUDGET)], tabs["dev2"])
        r["genomes"]["COLD_G0"] = c0
        for arm, th in (("COLD_LEARNED", learned), ("COLD_HUMAN", THETA_H)):
            gs, _, _ = lineage(c0, tabs["dev2"], random.Random(f"lineage3|{arm}|{rep}"), "INHERIT",
                               fixed_theta=th)
            for n, g in enumerate(gs, 1):
                r["genomes"][f"{arm}_G{n}"] = g
        for n in (48, 96, 192):
            rr = random.Random(f"lineage3|random{n}|{rep}")
            r["genomes"][f"RANDOM_{n}"] = best_of([random_genome(rr) for _ in range(n)], tabs["dev"])
        rows.append(r)
        if (rep + 1) % 8 == 0:
            log(f"replicate {rep + 1}/{REPS}")
    return rows


def score(rows, tab, split, keys=None):
    for r in rows:
        r.setdefault("scores", {})[split] = {k: eval_genome(g, tab) for k, g in r["genomes"].items()
                                             if keys is None or k in keys}


# ------------------------------------------------------------------ statistics
def perm_p(d, seed):
    """One-sided paired sign-flip permutation test of mean(d) > 0."""
    obs = st.fmean(d)
    rng = random.Random(seed)
    ge = sum(1 for _ in range(NPERM) if st.fmean(x if rng.random() < 0.5 else -x for x in d) >= obs - 1e-15)
    return (ge + 1) / (NPERM + 1)


def boot_ci(xs, n=10000, seed=11):
    rng = random.Random(seed)
    ms = sorted(st.fmean(rng.choice(xs) for _ in xs) for _ in range(n))
    return [round(ms[int(0.025 * n)], 4), round(ms[int(0.975 * n) - 1], 4)]


def holm(p):
    items = sorted(p.items(), key=lambda kv: kv[1]); m, out, run = len(items), {}, 0.0
    for i, (k, v) in enumerate(items):
        run = max(run, min(1.0, (m - i) * v)); out[k] = round(run, 6)
    return out


ORDER = ["NO_EFFECT", "COMPUTE", "GENOME_ONLY", "STRATEGY_INHERITANCE", "SECOND_ORDER"]


def analyse(rows, split, tab):
    S = lambda k: [r["scores"][split][k]["succ"] for r in rows]
    D = lambda a, b: [x - y for x, y in zip(S(a), S(b))]
    t5 = [k for k in tab if k[0] == 5]
    t5s = lambda r, k: st.fmean(tab[q][r["genomes"][k][4]]["ok"] for q in t5)
    arms = ["G0"] + [f"{a}_G{n}" for a in ("S_INHERIT", "S_HUMAN", "S_SHUFFLED", "S_ONLY", "NO_INHERIT")
                     for n in (1, 2, 3)] + ["RANDOM_48", "RANDOM_96", "RANDOM_192", "COLD_G0"] + \
        [f"{a}_G{n}" for a in ("COLD_LEARNED", "COLD_HUMAN") for n in (1, 2, 3)]
    mean = {a: round(st.fmean(S(a)), 4) for a in arms}
    d1 = D("S_INHERIT_G3", "S_HUMAN_G3")
    d2 = D("S_ONLY_G3", "NO_INHERIT_G3")
    d3 = D("S_INHERIT_G3", "S_SHUFFLED_G3")
    d4a = [x - SESOI for x in D("S_INHERIT_G3", "RANDOM_96")]
    d4b = D("S_INHERIT_G3", "RANDOM_192")
    d5 = D("COLD_LEARNED_G3", "COLD_HUMAN_G3")
    d6 = [t5s(r, "S_INHERIT_G3") - t5s(r, "S_HUMAN_G3") for r in rows]
    p = {"H1": perm_p(d1, 1), "H2": perm_p(d2, 2), "H3": perm_p(d3, 3), "H4": perm_p(d4a, 4)}
    ph = holm(p)
    reg = 0
    for r in rows:
        v = [r["scores"]["val"][k]["succ"] for k in ("G0", "S_INHERIT_G1", "S_INHERIT_G2", "S_INHERIT_G3")] \
            if "val" in r["scores"] else []
        if any(v[i + 1] < v[i] - 0.01 for i in range(len(v) - 1)):
            reg += 1
    m = lambda d: st.fmean(d)
    H = {"H1": m(d1) >= SESOI and ph["H1"] < ALPHA,
         "H2": m(d2) >= SESOI and ph["H2"] < ALPHA,
         "H3": m(d3) > 0 and m(d3) >= 0.5 * max(m(d1), 1e-9) and ph["H3"] < ALPHA,
         "H4": ph["H4"] < ALPHA and m(d4b) >= 0,
         "H5": m(d5) >= SESOI and perm_p(d5, 5) < ALPHA,
         "H6": m(d6) >= SESOI,
         "H_reg": reg <= 0.25 * len(rows)}
    return {"mean": mean,
            "delta": {"H1 S_INHERIT-S_HUMAN": round(m(d1), 4), "H2 S_ONLY-NO_INHERIT": round(m(d2), 4),
                      "H3 S_INHERIT-S_SHUFFLED": round(m(d3), 4),
                      "H4 S_INHERIT-RANDOM_96": round(m(d4a) + SESOI, 4),
                      "H4 S_INHERIT-RANDOM_192": round(m(d4b), 4),
                      "H5 COLD_LEARNED-COLD_HUMAN": round(m(d5), 4), "H6 tier5": round(m(d6), 4)},
            "ci95": {"H1": boot_ci(d1), "H2": boot_ci(d2), "H3": boot_ci(d3), "H5": boot_ci(d5)},
            "p_one_sided": {k: round(v, 6) for k, v in p.items()}, "p_holm": ph,
            "regression_replicates": reg, "hypotheses": H}


def outcome(H, leak_ok):
    if not H["H1"]:
        return "NO_EFFECT"
    if not H["H4"]:
        return "COMPUTE"
    if not H["H2"] or not H["H3"]:
        return "GENOME_ONLY"
    if H["H5"] and H["H_reg"] and leak_ok:
        return "SECOND_ORDER"
    return "STRATEGY_INHERITANCE"


def leakage(rows, test_specs, pol, pats):
    g = rows[0]["genomes"]["S_INHERIT_G3"]
    ok = n = 0
    for sp in [x for x in test_specs if x["tier"] in (2, 3, 5)][:24]:
        t = V.make_task(sp["tier"], sp["regime"], sp["seed"], sp["idx"])
        t2 = dict(t); t2["visible"] = [(x, y + 1) for x, y in t["visible"]]
        ok += 1 if P.solve(t2, g[sp["tier"] - 1], pol, pats)["ok"] else 0; n += 1
    coin = [B.evaluate(B.O.build_task(B.M.coincident(), 900000 + i), pol, pats,
                       {"order": "C32", "depth": 589}) for i in range(12)]
    false = st.fmean(1.0 if r["false_commit"] else 0.0 for r in coin)
    return {"shuffled_success": round(ok / max(n, 1), 3), "n": n, "coincident_false": round(false, 3),
            "ok": ok / max(n, 1) <= 0.20 and false >= 0.95}


def main():
    t0 = time.time()
    pol, pats = B.setup()
    sp = {"dev": V.specs_for_split(B.SPLITS["dev"]), "dev2": V.specs_for_split(DEV2),
          "val": V.specs_for_split(B.SPLITS["val"])}
    log("building dev/dev2/val tables")
    tabs = {k: build_table(v, pol, pats) for k, v in sp.items()}
    log("selection start (dev/dev2 only)")
    rows = select(tabs)
    log("selection done; all genomes fixed")
    for s in ("dev", "dev2", "val"):
        score(rows, tabs[s], s)
    if SMOKE:
        m = lambda k, s="dev": round(st.fmean(r["scores"][s][k]["succ"] for r in rows), 4)
        print(json.dumps({"smoke": True, "seconds": round(time.time() - t0, 1), "dev_means": {
            k: m(k) for k in ("G0", "S_INHERIT_G3", "S_HUMAN_G3", "S_SHUFFLED_G3", "S_ONLY_G3",
                              "NO_INHERIT_G3", "RANDOM_48", "RANDOM_96", "RANDOM_192")},
            "dev2_means": {k: m(k, "dev2") for k in ("COLD_G0", "COLD_LEARNED_G3", "COLD_HUMAN_G3")},
            "theta_final_example": rows[0]["theta"]["S_INHERIT"]["final"]}, indent=1))
        return
    seeds = {"test_D": json.loads((HERE / "TEST_D_SEEDS_SEALED.json").read_text())["seeds"],
             "test_L1": json.loads((L1 / "TEST_SEEDS_SEALED.json").read_text())["seeds"],
             "test_C": json.loads((L2 / "TEST_C_SEEDS_SEALED.json").read_text())["seeds"]}
    for k, v in seeds.items():
        assert seeds_commit(v) == PRE["splits"][k]["commitment_sha256"], k
    log("test seeds checked against commitments; building test tables")
    tspec = {k: V.specs_for_split(v) for k, v in seeds.items()}
    res_split = {}
    lk = None
    for s in ("test_D", "test_L1", "test_C"):
        tabs[s] = build_table(tspec[s], pol, pats)
        score(rows, tabs[s], s)
        if lk is None:
            lk = leakage(rows, tspec["test_D"], pol, pats)
        a = analyse(rows, s, tabs[s])
        res_split[s] = {"analysis": a, "outcome": outcome(a["hypotheses"], lk["ok"])}
    final = res_split["test_D"]["outcome"]
    res = {"schema": "cain42.rsi_lineage3.results.v1", "study_id": "RSI-LINEAGE-3",
           "status_line": B.STATUS, "prereg_sha256": sha_file(PRE_PATH),
           "primary_split": "test_D", "final_outcome": final, "splits": res_split,
           "secondary_outcomes_agree": all(v["outcome"] == final for v in res_split.values()),
           "leakage_controls": lk, "test_seeds_revealed": seeds,
           "compute": {"replicates": REPS, "wall_seconds": round(time.time() - t0, 1),
                       "model_calls": 0, "external_api_calls": 0},
           "phase_log": LOG,
           "raw": [{**r, "genomes": {k: list(v) for k, v in r["genomes"].items()}} for r in rows]}
    (HERE / "LINEAGE3_RESULTS.json").write_text(json.dumps(res, indent=1) + "\n")
    log("done")
    print(json.dumps({"final_outcome": final,
                      "outcomes": {k: v["outcome"] for k, v in res_split.items()},
                      "test_D_delta": res_split["test_D"]["analysis"]["delta"],
                      "test_D_hypotheses": res_split["test_D"]["analysis"]["hypotheses"],
                      "test_D_p_holm": res_split["test_D"]["analysis"]["p_holm"]}, indent=1))


if __name__ == "__main__":
    main()
