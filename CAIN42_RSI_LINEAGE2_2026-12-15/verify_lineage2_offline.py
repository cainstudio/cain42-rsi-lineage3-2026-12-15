#!/usr/bin/env python3
"""Offline verifier for RSI-LINEAGE-2.

Independently of the run: checks the preregistration hash, frozen-code hashes and seed
commitments; rebuilds every dev/val/test table from the frozen bench; re-scores every recorded
genome; recomputes every summary statistic, hypothesis, outcome and the primary endpoint; and
checks that each recorded G1/G2 genome is reachable from its parent by the declared operator
(<= 2 one-step moves).  Prints VERIFY: PASS / FAIL.  Writes nothing.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run_lineage2 as R  # noqa: E402  (asserts frozen code hashes on import)
P, B, V = R.P, R.B, R.V


def steps(a, b):
    """Minimum number of one-step moves between two genomes (per-tier BFS, summed)."""
    tot = 0
    for x, y in zip(a, b):
        if x == y:
            continue
        seen, frontier, d = {x}, [x], 0
        while y not in seen:
            d += 1
            frontier = [n for f in frontier for n in P.neighbours(f) if n not in seen]
            seen.update(frontier)
            if d > 6:
                return 99
        tot += d
    return tot


def main():
    errs = []
    res = json.loads((HERE / "LINEAGE2_RESULTS.json").read_text())
    pre_sha = hashlib.sha256((HERE / "LINEAGE2_PREREGISTRATION.json").read_bytes()).hexdigest()
    if res["prereg_sha256"] != pre_sha:
        errs.append("prereg hash")
    pol, pats = B.setup()
    seeds = res["test_seeds_revealed"]
    if R.seeds_commit(seeds["test_L1"]) != R.PRE["splits"]["test_L1"]["commitment_sha256"]:
        errs.append("test_L1 commitment")
    if R.seeds_commit(seeds["test_C"]) != R.PRE["splits"]["test_C"]["commitment_sha256"]:
        errs.append("test_C commitment")
    specs = {"dev": V.specs_for_split(B.SPLITS["dev"]), "val": V.specs_for_split(B.SPLITS["val"]),
             "test_L1": V.specs_for_split(seeds["test_L1"]), "test_C": V.specs_for_split(seeds["test_C"])}
    tabs = {s: R.build_table(sp, pol, pats) for s, sp in specs.items()}
    rows = [{**r, "genomes": {k: tuple(v) for k, v in r["genomes"].items()}} for r in res["raw"]]
    for r in rows:
        for s in tabs:
            r.setdefault("_s", {})[s] = {k: R.eval_genome(g, tabs[s]) for k, g in r["genomes"].items()}
        if r["_s"] != r["scores"]:
            errs.append(f"scores rep {r['rep']} {r['lineage']}")
        r["scores"] = r.pop("_s")
        if r["lineage"] in ("A_success", "B_cost"):
            g = r["genomes"]
            if steps(g["G0"], g["G1"]) > 2 or steps(g["G1"], g["G2"]) > 2:
                errs.append(f"operator violated rep {r['rep']} {r['lineage']}")
    lk = R.leakage(rows, specs["test_L1"], pol, pats)
    if lk != res["leakage_controls"]:
        errs.append("leakage controls")
    outs = []
    for s in ("test_L1", "test_C"):
        summ = json.loads(json.dumps(R.analyse(rows, s, tabs[s])))
        if summ != res["splits"][s]["summary"]:
            errs.append(f"summary {s}")
        o = R.outcome(summ["A_success"]["hypotheses"], lk["H9"])
        outs.append(o)
        if o != res["splits"][s]["outcome_A_success"]:
            errs.append(f"outcome {s}")
    final = outs[0] if outs[0] == outs[1] else min(outs, key=R.ORDER.index)
    if final != res["final_outcome"]:
        errs.append("final outcome")
    print(json.dumps({"final_outcome": final, "per_split": outs, "errors": errs}, indent=1))
    print("VERIFY: PASS (0 errors)" if not errs else f"VERIFY: FAIL ({len(errs)} errors)")
    return 1 if errs else 0


if __name__ == "__main__":
    raise SystemExit(main())
