"""RSI-HO-16 confirmatory — parameter-inference primitive synthesizer.

Frozen before execution.  The synthesizer infers (a, m) from the diagnostic
`at_final_state` task on fresh development seeds, then searches a generic
aggregation set over the inferred state sequence on FRESH held-out instances.
No task ids are used at solve time.

Primary (both required):
  P1 inferred held-out solve rate >= 0.90
  P2 random-parameter control rate <= 0.125
Secondary: inferred rate >= oracle rate - 0.0.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import random
import statistics as st
import sys
import time

REPO = pathlib.Path("/root/cain-studio-platform")
sys.path.insert(0, str(REPO))

from cain.meta_evo_v3.phase4_rsi_so2 import get_drand_beacon, tsr_stamp
from cain.meta_evo_v7.automata_family import build_automata_tasks
from cain.meta_evo_v10.primitive_synth import eval_family, infer_params

OUT = REPO / "CAIN42_RSI_HO16_SYNTH_2026-12-12"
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


def main():
    dr_dev, dev_seeds = seeds(12, "|ho16dev|", 9500000)
    dr_held, held_seeds = seeds(24, "|ho16held|", 9550000)
    pre = {
        "schema": "cain42.rsi_ho16.synth.preregistration.v1",
        "organization": "FIRME AI CORPORATION", "status_line": STATUS,
        "study_id": "RSI-HO-16-SYNTH",
        "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "question": "Can the system infer hidden representation parameters from a diagnostic task and synthesize a reusable family that generalizes to fresh instances?",
        "diagnostic": "at_final_state (train split)",
        "inference_grid": {"a": [2, 3, 4, 5], "m": list(range(2, 12))},
        "aggregations": ["final", "distinct", "transitions", "longest_run", "freq_max", "sum", "even_count", "cycle_len"],
        "dev_seeds": dev_seeds, "held_seeds": held_seeds,
        "beacons": {"dev": dr_dev, "held": dr_held},
        "primary": {"P1_inferred_rate": 0.90, "P2_random_rate_max": 0.125},
        "decision_rule": "SYNTH_PARAM_INFERENCE_SUPPORTED iff inferred held rate >= 0.90 and random control <= 0.125 and inferred >= oracle - 0.0.",
        "code_hashes": {f: hashlib.sha256((REPO / f).read_bytes()).hexdigest()
                        for f in ("cain/meta_evo_v10/phase_ho16_confirm.py",
                                  "cain/meta_evo_v10/primitive_synth.py",
                                  "cain/meta_evo_v7/automata_family.py")},
    }
    pre_p = OUT / "RSI_HO16_PREREGISTRATION.json"
    pre_p.write_text(json.dumps(pre, indent=1) + "\n")
    ts_ok, tsa = tsr_stamp(pre_p)
    pre_sha = hashlib.sha256(pre_p.read_bytes()).hexdigest()
    print("prereg", pre_sha[:16], "rfc3161", ts_ok, flush=True)

    diag = [next(t for t in build_automata_tasks(sd) if t["task_id"] == "at_final_state") for sd in dev_seeds]
    score, a, m, match, total = infer_params(diag)
    held = [t for sd in held_seeds for t in build_automata_tasks(sd)]
    inferred = eval_family(held, a, m)
    oracle = eval_family(held, 3, 7)
    rr = random.Random("ho16-confirm-random")
    rand = eval_family(held, rr.choice([2, 4, 5]), rr.choice([3, 5, 11]))
    p1 = inferred["rate"] >= 0.90
    p2 = rand["rate"] <= 0.125
    p3 = inferred["rate"] >= oracle["rate"] - 1e-9
    verdict = "SYNTH_PARAM_INFERENCE_SUPPORTED" if (p1 and p2 and p3) else "SYNTH_PARAM_INFERENCE_NOT_SUPPORTED"
    res = {"schema": "cain42.rsi_ho16.synth.results.v1", "organization": "FIRME AI CORPORATION",
           "status_line": STATUS, "study_id": "RSI-HO-16-SYNTH",
           "prereg_sha256": pre_sha, "rfc3161_verified": ts_ok, "rfc3161_tsa": tsa,
           "inference": {"score": round(score, 6), "a": a, "m": m, "matches": match, "total": total},
           "inferred_family": inferred, "oracle_family": oracle, "random_family": rand,
           "primary": {"P1": p1, "P2": p2, "P3": p3},
           "verdict": verdict}
    (OUT / "RSI_HO16_RESULTS.json").write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps({"inference": res["inference"], "inferred_rate": inferred["rate"],
                      "oracle_rate": oracle["rate"], "random_rate": rand["rate"],
                      "primary": res["primary"], "verdict": verdict}, indent=1))


if __name__ == "__main__":
    main()
