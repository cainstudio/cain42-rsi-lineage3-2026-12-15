#!/usr/bin/env python3
"""Offline verifier for RSI-LINEAGE-3. Writes nothing.

Checks the preregistration hash, frozen-code hashes (on import) and all three seed commitments;
rebuilds every dev/dev2/val/test table from the frozen bench; re-scores every recorded genome;
recomputes every analysis (means, deltas, CIs, permutation p-values, Holm, hypotheses), the
leakage controls and every outcome; checks each G(n) genome is within two one-step moves of its
generation's start genome. Prints VERIFY: PASS / FAIL.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run_lineage3 as R  # noqa: E402  (asserts frozen code hashes on import)
P, B, V = R.P, R.B, R.V


def steps(a, b):
    tot = 0
    for x, y in zip(a, b):
        if x == y:
            continue
        seen, fr, d = {x}, [x], 0
        while y not in seen:
            d += 1
            fr = [n for f in fr for n in P.neighbours(f) if n not in seen]
            seen.update(fr)
            if d > 4:
                return 99
        tot += d
    return tot


def main():
    errs = []
    res = json.loads((HERE / "LINEAGE3_RESULTS.json").read_text())
    if res["prereg_sha256"] != hashlib.sha256((HERE / "LINEAGE3_PREREGISTRATION.json").read_bytes()).hexdigest():
        errs.append("prereg hash")
    seeds = res["test_seeds_revealed"]
    for k, v in seeds.items():
        if R.seeds_commit(v) != R.PRE["splits"][k]["commitment_sha256"]:
            errs.append(f"commitment {k}")
    pol, pats = B.setup()
    specs = {"dev": V.specs_for_split(B.SPLITS["dev"]), "dev2": V.specs_for_split(R.DEV2),
             "val": V.specs_for_split(B.SPLITS["val"])}
    specs.update({k: V.specs_for_split(v) for k, v in seeds.items()})
    tabs = {k: R.build_table(v, pol, pats) for k, v in specs.items()}
    rows = [{**r, "genomes": {k: tuple(v) for k, v in r["genomes"].items()}} for r in res["raw"]]
    for r in rows:
        rec = r.pop("scores")
        for s in tabs:
            R.score([r], tabs[s], s)
        if r["scores"] != rec:
            errs.append(f"scores rep {r['rep']}")
        g = r["genomes"]
        for arm in ("S_INHERIT", "S_HUMAN", "S_SHUFFLED", "COLD_LEARNED", "COLD_HUMAN"):
            prev = g["COLD_G0" if arm.startswith("COLD") else "G0"]
            for n in (1, 2, 3):
                if steps(prev, g[f"{arm}_G{n}"]) > 2:
                    errs.append(f"operator {arm} G{n} rep {r['rep']}")
                prev = g[f"{arm}_G{n}"]
        for arm in ("S_ONLY", "NO_INHERIT"):
            for n in (1, 2, 3):
                if steps(R.HUMAN, g[f"{arm}_G{n}"]) > 2:
                    errs.append(f"operator {arm} G{n} rep {r['rep']}")
    lk = R.leakage(rows, specs["test_D"], pol, pats)
    if lk != res["leakage_controls"]:
        errs.append("leakage")
    for s in ("test_D", "test_L1", "test_C"):
        a = json.loads(json.dumps(R.analyse(rows, s, tabs[s])))
        if a != res["splits"][s]["analysis"]:
            errs.append(f"analysis {s}")
        if R.outcome(a["hypotheses"], lk["ok"]) != res["splits"][s]["outcome"]:
            errs.append(f"outcome {s}")
    final = R.outcome(json.loads(json.dumps(R.analyse(rows, "test_D", tabs["test_D"])))["hypotheses"], lk["ok"])
    if final != res["final_outcome"]:
        errs.append("final outcome")
    print(json.dumps({"final_outcome": final, "errors": errs}, indent=1))
    print("VERIFY: PASS (0 errors)" if not errs else f"VERIFY: FAIL ({len(errs)} errors)")
    return 1 if errs else 0


if __name__ == "__main__":
    raise SystemExit(main())
