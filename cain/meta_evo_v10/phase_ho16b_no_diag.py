"""RSI-HO-16b — synthesizer without the diagnostic final-state task.

The synthesizer sees only the seven aggregate tasks (distinct, transitions,
longest_run, freq_max, sum, even_count, cycle_len).  It infers (a, m) by
maximizing the number of DEV tasks for which some generic aggregation fits the
train split, then evaluates on fresh held-out instances.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import random
import sys
import time

REPO = pathlib.Path("/root/cain-studio-platform")
sys.path.insert(0, str(REPO))

from cain.meta_evo_v3.phase4_rsi_so2 import get_drand_beacon, tsr_stamp
from cain.meta_evo_v7.automata_family import build_automata_tasks
from cain.meta_evo_v10.primitive_synth import AGGS, eval_family, states

OUT = REPO / "CAIN42_RSI_HO16B_NODIAG_2026-12-12"
OUT.mkdir(exist_ok=True)
STATUS = "AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"


def seeds(n, tag, lo):
    dr = get_drand_beacon()
    b = bytes.fromhex(dr["randomness"])
    out, i = [], 0
    while len(out) < n:
        s = int.from_bytes(hashlib.sha256(b + tag.encode() + i.to_bytes(4, "big")).digest()[:4], "big") % 90000 + lo
        if s not in out:
            out.append(s)
        i += 1
    return dr, out


def fits_train(task, a, m):
    for agg in AGGS.values():
        if all(agg(states(x[0], a, m)) == y for x, y in task["train"]):
            return True
    return False


def infer_no_diag(dev_tasks, a_range=range(2, 6), m_range=range(2, 12)):
    best = None
    for a in a_range:
        for m in m_range:
            solved = sum(1 for t in dev_tasks if fits_train(t, a, m))
            score = solved / max(1, len(dev_tasks))
            if best is None or score > best[0]:
                best = (score, a, m, solved, len(dev_tasks))
    return best


def main():
    dr_dev, dev_seeds = seeds(12, "|ho16bdev|", 9600000)
    dr_held, held_seeds = seeds(24, "|ho16bheld|", 9650000)
    # exclude the diagnostic task from inference
    dev_tasks = []
    for sd in dev_seeds:
        for t in build_automata_tasks(sd):
            if t["task_id"] != "at_final_state":
                dev_tasks.append(t)
    pre = {"schema": "cain42.rsi_ho16b.nodiag.preregistration.v1",
           "organization": "FIRME AI CORPORATION", "status_line": STATUS,
           "study_id": "RSI-HO-16B-NODIAG",
           "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "question": "Can the synthesizer infer (a,m) from aggregate tasks only, without the final-state diagnostic?",
           "inference_grid": {"a": [2, 3, 4, 5], "m": list(range(2, 12))},
           "excluded_task": "at_final_state",
           "dev_seeds": dev_seeds, "held_seeds": held_seeds,
           "beacons": {"dev": dr_dev, "held": dr_held},
           "primary": {"P1_inferred_rate": 0.90, "P2_random_rate_max": 0.125},
           "decision_rule": "SYNTH_NO_DIAG_SUPPORTED iff inferred held rate >= 0.90 and random <= 0.125 and inferred >= oracle - 0.0.",
           "code_hashes": {f: hashlib.sha256((REPO / f).read_bytes()).hexdigest()
                           for f in ("cain/meta_evo_v10/phase_ho16b_no_diag.py",
                                     "cain/meta_evo_v10/primitive_synth.py",
                                     "cain/meta_evo_v7/automata_family.py")}}
    pre_p = OUT / "RSI_HO16B_PREREGISTRATION.json"
    pre_p.write_text(json.dumps(pre, indent=1) + "\n")
    ts_ok, tsa = tsr_stamp(pre_p)
    pre_sha = hashlib.sha256(pre_p.read_bytes()).hexdigest()
    print("prereg", pre_sha[:16], "rfc3161", ts_ok, flush=True)

    score, a, m, solved, total = infer_no_diag(dev_tasks)
    held = [t for sd in held_seeds for t in build_automata_tasks(sd)]
    inferred = eval_family(held, a, m)
    oracle = eval_family(held, 3, 7)
    rr = random.Random("ho16b-random")
    rand = eval_family(held, rr.choice([2, 4, 5]), rr.choice([3, 5, 11]))
    p1 = inferred["rate"] >= 0.90
    p2 = rand["rate"] <= 0.125
    p3 = inferred["rate"] >= oracle["rate"] - 1e-9
    verdict = "SYNTH_NO_DIAG_SUPPORTED" if (p1 and p2 and p3) else "SYNTH_NO_DIAG_NOT_SUPPORTED"
    res = {"schema": "cain42.rsi_ho16b.nodiag.results.v1",
           "organization": "FIRME AI CORPORATION", "status_line": STATUS,
           "study_id": "RSI-HO-16B-NODIAG", "prereg_sha256": pre_sha,
           "rfc3161_verified": ts_ok, "rfc3161_tsa": tsa,
           "inference": {"score": round(score, 6), "a": a, "m": m, "solved_tasks": solved, "total_tasks": total},
           "inferred_family": inferred, "oracle_family": oracle, "random_family": rand,
           "primary": {"P1": p1, "P2": p2, "P3": p3}, "verdict": verdict}
    (OUT / "RSI_HO16B_RESULTS.json").write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps({"inference": res["inference"], "inferred_rate": inferred["rate"],
                      "oracle_rate": oracle["rate"], "random_rate": rand["rate"],
                      "primary": res["primary"], "verdict": verdict}, indent=1))


if __name__ == "__main__":
    main()
