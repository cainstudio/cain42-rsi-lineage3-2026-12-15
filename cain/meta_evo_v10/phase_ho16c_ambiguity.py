"""RSI-HO-16c — ambiguity calibration under weak aggregate evidence.

Withhold most aggregates.  Enumerate every (a,m) consistent with the remaining
weak tasks on the dev train splits.  Report the consistent-set size, whether the
true (3,7) is in it, and the held-out quality spread across the set.  A calibrated
synthesizer must report the set, not a confident single guess.
"""
from __future__ import annotations

import json
import pathlib
import statistics as st
import sys
import time

sys.path.insert(0, "/root/cain-studio-platform")
from cain.meta_evo_v7.automata_family import build_automata_tasks
from cain.meta_evo_v10.primitive_synth import eval_family, states

OUT = pathlib.Path("/root/cain-studio-platform/CAIN42_RSI_HO16C_AMBIG_2026-12-12")
OUT.mkdir(exist_ok=True)
DEV = list(range(7001, 7013))
HELD = list(range(7101, 7125))
TRUE = (3, 7)
# which aggregate task constrains which observable
WEAK = {"at_sum_states": "sum", "at_distinct_states": "distinct"}


def fits(task, a, m, agg):
    fn = {"sum": lambda st: sum(st), "distinct": lambda st: len(set(st))}[agg]
    return all(fn(states(x[0], a, m)) == y for x, y in task["train"])


def consistent_set(weak_names):
    out = []
    for a in range(2, 6):
        for m in range(2, 12):
            ok = True
            for sd in DEV:
                for t in build_automata_tasks(sd):
                    if t["task_id"] in weak_names and not fits(t, a, m, WEAK[t["task_id"]]):
                        ok = False
                        break
                if not ok:
                    break
            if ok:
                out.append((a, m))
    return out


def main():
    rows = {}
    for label, weak in (("sum_distinct", set(WEAK)), ("sum_only", {"at_sum_states"})):
        cs = consistent_set(weak)
        held = [t for sd in HELD for t in build_automata_tasks(sd)]
        rates = {f"{a},{m}": eval_family(held, a, m)["rate"] for a, m in cs}
        rows[label] = {
            "weak_tasks": sorted(weak),
            "consistent_set": [f"{a},{m}" for a, m in cs],
            "size": len(cs),
            "true_in_set": TRUE in cs,
            "true_rate": eval_family(held, *TRUE)["rate"],
            "first_pick": f"{cs[0][0]},{cs[0][1]}" if cs else None,
            "first_rate": rates.get(f"{cs[0][0]},{cs[0][1]}") if cs else None,
            "rate_min": round(min(rates.values()), 4) if rates else None,
            "rate_median": round(st.median(rates.values()), 4) if rates else None,
            "rate_max": round(max(rates.values()), 4) if rates else None,
        }
    # calibrated if the weak evidence leaves >1 consistent hypothesis and the true one is retained
    calibrated = all(r["size"] > 1 and r["true_in_set"] for r in rows.values())
    out = {"schema": "cain42.rsi_ho16c.ambiguity.v1",
           "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "dev_seeds": DEV, "held_seeds": HELD, "true_params": list(TRUE),
           "results": rows,
           "verdict": "AMBIGUITY_DETECTED_TRUE_RETAINED" if calibrated else "AMBIGUITY_NOT_DEMONSTRATED",
           "interpretation": "Under weak aggregates the parameters are underdetermined; a calibrated synthesizer must return the consistent set (including the true parameters) rather than a single confident pick."}
    (OUT / "AMBIGUITY_RESULTS.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
