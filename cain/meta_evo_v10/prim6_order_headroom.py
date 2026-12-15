"""RSI-PRIM-6 — third-order selector-policy selection with deliberately constructed headroom.

PRIM-5 (d8af4bdf1) tested third-order selector-policy selection on a balanced family and
found **no headroom**: every policy solved 1.000 on the test set, so the learned policy was
identical to the frozen one. Its own conclusion: a meta-meta experiment must construct
headroom deliberately.

PRIM-6 constructs it from the **deployment mix**. The task mix is G3-heavy (6 G3, 2 G2, 2 G1
per seed). The frozen selector order is G1->G2->G3 (PRIM-4); on a G3-heavy mix it wastes
fits on G1/G2 before reaching G3. A meta-meta process can choose the selector's grammar
order and acceptance threshold from a development split; on the same mix the optimal order
is G3-first. The human-designed policy (G3->G2->G1, 0.9) is a control.

Task table: PRIM-5's precomputed per-task grammar table (three grammars, validation
accuracy, refit, hidden outcome). Policies: 6 orders x 4 thresholds = 24, simulated exactly.

Dev: 8 seeds (10001..10008), 80 tasks. Test: 8 fresh seeds (10011..10018), 80 tasks.
Learned policy = best dev (max solve, then min ops). Frozen = (G1,G2,G3,1.0). Human =
(G3,G2,G1,0.9). Random = mean of all 24. Oracle = per-task best policy.

Preregistered:
  H1 HEADROOM  oracle test ops <= 0.90 * frozen test ops
  H2           learned test solve >= frozen test solve
  H3           learned test ops <= 0.80 * frozen test ops
  H4           learned ops <= human ops and learned solve >= random mean solve
  H5           zero false accepts (base FP sum == 0)
Decision:
  THIRD_ORDER_POLICY_HEADROOM_SUPPORTED iff H1-H5
  NO_HEADROOM iff not H1
  PARTIAL iff H1,H2,H3
  NOT_SUPPORTED otherwise.
Constructed G3-heavy deployment mix; one host; 0 model calls; external replications 0.
"""
from __future__ import annotations

import hashlib
import json
import multiprocessing as mp
import pathlib
import statistics as st
import sys
import time

REPO = pathlib.Path("/root/cain-studio-platform")
sys.path.insert(0, str(REPO))

from cain.meta_evo_v3.phase4_rsi_so2 import get_drand_beacon, tsr_stamp  # noqa: E402
from cain.meta_evo_v10 import prim5_policy_select as P5  # noqa: E402

OUT = REPO / "CAIN42_RSI_PRIM6_ORDER_HEADROOM_2026-12-13"
STATUS = "AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"
DEV_SEEDS = tuple(range(10001, 10009))
TEST_SEEDS = tuple(range(10011, 10019))
FROZEN = (("G1", "G2", "G3"), 1.0)
HUMAN = (("G3", "G2", "G1"), 0.9)


def tasks(seed):
    out = []
    for vid in range(6):
        out.append(("G3", seed, vid))
    for vid in range(2):
        out.append(("G2", seed, vid))
    for vid in range(2):
        out.append(("G1", seed, vid))
    return out


def _pre(key):
    return P5.precompute(key)


def precompute(seeds):
    keys = [k for s in seeds for k in tasks(s)]
    with mp.get_context("fork").Pool(8, maxtasksperchild=5) as p:
        return p.map(_pre, keys, chunksize=1)


def policy_result(rows, policy):
    sol, ops, out = P5.eval_policy(rows, policy)
    return {"policy": [list(policy[0]), policy[1]], "solve": sol, "ops": ops}


def oracle(rows):
    sol, ops = 0, 0
    for r in rows:
        best = None
        for p in P5.POLICIES:
            s, o, _ = P5.simulate(r, p[0], p[1])
            key = (0 if s else 1, o)
            if best is None or key < best[0]:
                best = (key, s, o)
        sol += 1 if best[1] else 0
        ops += best[2]
    return {"solve": sol / len(rows), "ops": ops}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    dev = precompute(DEV_SEEDS)
    devres = [(p, P5.eval_policy(dev, p)) for p in P5.POLICIES]
    best = min(devres, key=lambda z: (-z[1][0], z[1][1], z[0]))
    learned = best[0]
    print("dev tasks", len(dev), "learned", learned, "solve", best[1][0], "ops", best[1][1], flush=True)

    pre = {"schema": "cain42.rsi_prim6.preregistration.v1", "status_line": STATUS,
           "organization": "FIRME AI CORPORATION", "study_id": "RSI-PRIM-6-ORDER-HEADROOM",
           "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "question": "Does meta-level selection of the selector's grammar order and "
                       "threshold improve on the frozen policy when the deployment mix is "
                       "G3-heavy, a deliberately constructed headroom?",
           "mix": {"G3": 6, "G2": 2, "G1": 2, "dev_seeds": list(DEV_SEEDS),
                   "test_seeds": list(TEST_SEEDS)},
           "policies": len(P5.POLICIES),
           "dev_selection": {"learned": [list(learned[0]), learned[1]],
                             "dev_solve": best[1][0], "dev_ops": best[1][1],
                             "dev_top": [policy_result(dev, p) for p in P5.POLICIES]},
           "arms": {"FROZEN": [list(FROZEN[0]), FROZEN[1]],
                    "HUMAN": [list(HUMAN[0]), HUMAN[1]]},
           "hypotheses": {"H1": "oracle test ops <= 0.90 * frozen test ops",
                          "H2": "learned test solve >= frozen test solve",
                          "H3": "learned test ops <= 0.80 * frozen test ops",
                          "H4": "learned ops <= human ops and learned solve >= random mean solve",
                          "H5": "zero base false positives"},
           "decision": "THIRD_ORDER_POLICY_HEADROOM_SUPPORTED iff H1-H5; NO_HEADROOM iff not "
                       "H1; PARTIAL iff H1,H2,H3; NOT_SUPPORTED otherwise.",
           "randomness_beacon": get_drand_beacon(),
           "code_hashes": {f: hashlib.sha256((REPO / f).read_bytes()).hexdigest() for f in (
               "cain/meta_evo_v10/prim6_order_headroom.py",
               "cain/meta_evo_v10/prim5_policy_select.py",
               "cain/meta_evo_v10/prim3_grammar_select.py",
               "cain/meta_evo_v10/inv4_range.py")}}
    pp = OUT / "PRIM6_PREREGISTRATION.json"
    pp.write_text(json.dumps(pre, indent=1) + "\n")
    ts_ok, tsa = tsr_stamp(pp)
    pre_sha = hashlib.sha256(pp.read_bytes()).hexdigest()
    print("prereg", pre_sha[:16], "rfc3161", ts_ok, flush=True)

    test = precompute(TEST_SEEDS)
    lr = policy_result(test, learned)
    fr = policy_result(test, FROZEN)
    hr = policy_result(test, HUMAN)
    rr = [P5.eval_policy(test, p)[:2] for p in P5.POLICIES]
    rand_solve = st.fmean(x[0] for x in rr)
    rand_ops = st.fmean(x[1] for x in rr)
    orc = oracle(test)
    fp = sum(r.get("base_fp", 0) for r in test)
    F = {
        "H1": orc["ops"] <= 0.90 * fr["ops"],
        "H2": lr["solve"] >= fr["solve"],
        "H3": lr["ops"] <= 0.80 * fr["ops"],
        "H4": lr["ops"] <= hr["ops"] and lr["solve"] >= rand_solve,
        "H5": fp == 0,
    }
    verdict = ("THIRD_ORDER_POLICY_HEADROOM_SUPPORTED" if all(F.values()) else
               "NO_HEADROOM" if not F["H1"] else
               "PARTIAL" if (F["H1"] and F["H2"] and F["H3"]) else "NOT_SUPPORTED")
    out = {"schema": "cain42.rsi_prim6.results.v1", "status_line": STATUS,
           "study_id": pre["study_id"], "prereg_sha256": pre_sha,
           "rfc3161_verified": ts_ok, "rfc3161_tsa": tsa,
           "dev": {"learned": [list(learned[0]), learned[1]],
                   "solve": best[1][0], "ops": best[1][1]},
           "test": {"learned": lr, "frozen": fr, "human": hr,
                    "random_mean": {"solve": rand_solve, "ops": rand_ops},
                    "oracle": orc, "fp": fp},
           "flags": F, "verdict": verdict,
           "external_replications": 0, "n_tasks": len(test)}
    (OUT / "PRIM6_RESULTS.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({"dev": out["dev"], "test": out["test"], "flags": F, "verdict": verdict}, indent=1))


if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "run":
    main()
