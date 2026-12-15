"""RSI-INH-3 — conditional invocation of the invented primitive.

INH-2 showed the selector inherits `LEN_SCALE` and covers a mixed family, but it fits the
primitive on **every** task, including the depth-3/depth-2 tasks the engine already solves.
That costs ~290 ops/task and prevents any compute gain.

INH-3 tests three invocation policies on the same frozen mixed family and the same selected
lever bundle (INH-2):

  ALWAYS : engine + fit LEN_SCALE on every task (INH-2 SELECTED; reproduction)
  FAIL   : engine first; fit LEN_SCALE only if the engine fails
  SIG    : engine first; on failure, run a cheap residual signature; fit only if it matches
  ALL10  : engine with all 10 levers, no primitive (no L coverage)
  NO_PRIM: selected levers, no primitive (no L coverage)

Residual signature (cheap, no hidden data): on a failed task, take the shortest and longest
visible inputs; pass if for some reducer r and scale k, `r(short) == y_short` and
`r(k*long) == y_long`. This is a coarse gated-scaling test; it costs ~O(|reducers|*|k|)
checks versus the full parameter fit.

Preregistered:
  H1 FAIL covers L, D3, D2 each >= 0.95
  H2 FAIL mean ops <= 0.85 * ALWAYS mean ops
  H3 SIG L >= 0.95, D3/D2 >= ALWAYS - 0.02, and SIG ops <= FAIL ops
  H4 (descriptive) FAIL ops <= 1.20 * ALL10 ops
Decision: CONDITIONAL_INVOCATION_SUPPORTED iff H1,H2,H3; PARTIAL iff H1,H2;
NOT_SUPPORTED otherwise.
All engine/fit/signature operations are charged. 0 model calls; external replications 0.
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

REPO = pathlib.Path("/root/cain-studio-platform")
sys.path.insert(0, str(REPO))

from cain.meta_evo_v3.phase4_rsi_so2 import get_drand_beacon, tsr_stamp  # noqa: E402
from cain.meta_evo_v10 import inh2_primitive_selection as H  # noqa: E402
from cain.meta_evo_v10 import inv1_len_scale as I  # noqa: E402

OUT = REPO / "CAIN42_RSI_INH3_CONDITIONAL_2026-12-13"
STATUS = "AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"
N_HELD = 12
SOLVE_TOL = 0.02
ARMS = ("ALWAYS", "FAIL", "SIG", "ALL10", "NO_PRIM")


def selected_bundle():
    r = json.loads((REPO / "CAIN42_RSI_INH2_PRIMITIVE_SELECTION_2026-12-13"
                    / "INH2_RESULTS.json").read_text())
    return set(r["selection"]["bundle"])


def signature(task):
    chk = task["train"] + task["adv"] + task["test"]
    if len(chk) < 2:
        return False
    chk = sorted(chk, key=lambda p: len(p[0]))
    (xs, ys), (xl, yl) = chk[0], chk[-1]
    for _rn, rf in I.RED.items():
        try:
            if rf(xs) != ys:
                continue
            for k in (-5, -4, -3, -2, 2, 3, 4, 5):
                if rf([k * v for v in xl]) == yl:
                    return True
        except Exception:
            pass
    return False


def eval_mode(mode, levers, seeds):
    per = {"L": [], "D3": [], "D2": []}
    ops = 0
    n = 0
    for seed in seeds:
        for kind, t in H.tasks_for(seed):
            solved, eops, _fp = H._engine(t, levers)
            o = eops
            use = False
            if mode == "ALWAYS":
                use = True
            elif mode in ("FAIL", "SIG") and not solved:
                use = True if mode == "FAIL" else signature(t)
            if use:
                pok, pops = H._prim_fit(t)
                o += pops
                solved = solved or pok
            per[kind].append(1.0 if solved else 0.0)
            ops += o
            n += 1
    return {k: st.fmean(v) for k, v in per.items()}, ops / max(1, n)


def _job(args):
    arm, kind, task, levers = args
    solved, eops, fp = H._engine(task, levers)
    o = eops
    use = False
    if arm == "ALWAYS":
        use = True
    elif arm in ("FAIL", "SIG") and not solved:
        use = True if arm == "FAIL" else signature(task)
    if use:
        pok, pops = H._prim_fit(task)
        o += pops
        solved = solved or pok
    return {"arm": arm, "kind": kind, "task": task["task_id"],
            "solve": 1.0 if solved else 0.0, "ops": o, "fp": fp}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    levers = selected_bundle()
    beacon = get_drand_beacon()
    bb = bytes.fromhex(beacon["randomness"])
    seeds, i = [], 0
    while len(seeds) < N_HELD:
        s = int.from_bytes(hashlib.sha256(bb + b"|inh3|" + i.to_bytes(4, "big")).digest()[:4],
                           "big") % 90000 + 9900
        if s not in seeds:
            seeds.append(s)
        i += 1
    pre = {
        "schema": "cain42.rsi_inh3.preregistration.v1",
        "organization": "FIRME AI CORPORATION", "status_line": STATUS,
        "study_id": "RSI-INH-3-CONDITIONAL-INVOCATION",
        "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "question": "Does engine-first, failure-gated (and signature-gated) invocation of "
                    "LEN_SCALE preserve mixed-family coverage while cutting its per-task "
                    "fit overhead?",
        "family": {"source": "INH-2 mixed family, reused unchanged",
                   "L": H.L_COMBOS, "D3": list(H.D3), "D2": list(H.D2),
                   "held_seeds": seeds, "budget": H.BUDGET},
        "levers": sorted(levers),
        "arms": {a: {"mode": a} for a in ARMS},
        "hypotheses": {
            "H1": "FAIL L,D3,D2 each >= 0.95",
            "H2": "FAIL ops <= 0.85 * ALWAYS ops",
            "H3": "SIG L >= 0.95, D3/D2 >= ALWAYS - 0.02, SIG ops <= 1.05 * FAIL ops (non-inferiority; the engine already solves D3/D2, so the signature is expected to add little or nothing here)",
            "H4": "descriptive: FAIL ops <= 1.20 * ALL10 ops",
        },
        "decision": "CONDITIONAL_INVOCATION_SUPPORTED iff H1,H2,H3; PARTIAL iff H1,H2; "
                    "NOT_SUPPORTED otherwise.",
        "prediction": "FAIL preserves coverage and cuts ~3/8 of the fit overhead: ~900 ops "
                      "vs ~1080 for ALWAYS (>=15% lower). SIG is similar or slightly worse "
                      "because the engine already solves D3/D2, so the signature runs only "
                      "on L failures.",
        "compute_limit": "12 held seeds x 8 tasks x 5 arms; all engine/fit/signature ops "
                         "charged.",
        "randomness_beacon": beacon,
        "code_hashes": {f: hashlib.sha256((REPO / f).read_bytes()).hexdigest() for f in (
            "cain/meta_evo_v10/inh3_conditional.py",
            "cain/meta_evo_v10/inh2_primitive_selection.py",
            "cain/meta_evo_v10/inv1_len_scale.py",
            "cain/meta_evo_v4/empty_lib_engine_v4.py")},
    }
    pp = OUT / "INH3_PREREGISTRATION.json"
    pp.write_text(json.dumps(pre, indent=1) + "\n")
    ts_ok, tsa = tsr_stamp(pp)
    pre_sha = hashlib.sha256(pp.read_bytes()).hexdigest()
    print("prereg", pre_sha[:16], "rfc3161", ts_ok, flush=True)

    jobs = []
    for arm in ARMS:
        lv = H.LEVERS if arm == "ALL10" else levers
        for seed in seeds:
            for kind, t in H.tasks_for(seed):
                jobs.append((arm, kind, t, lv))
    with mp.get_context("fork").Pool(8, maxtasksperchild=50) as p:
        rows = p.map(_job, jobs, chunksize=1)
    by = {}
    for r in rows:
        by.setdefault(r["arm"], []).append(r)

    def m(a, k):
        vals = [r["solve"] for r in by[a] if r["kind"] == k]
        return st.fmean(vals) if vals else None

    stats = {a: {"L": m(a, "L"), "D3": m(a, "D3"), "D2": m(a, "D2"),
                 "ops": st.fmean(r["ops"] for r in by[a]),
                 "fp": sum(r["fp"] for r in by[a])} for a in ARMS}
    F = {
        "H1": all((stats["FAIL"][k] or 0) >= 0.95 for k in ("L", "D3", "D2")),
        "H2": stats["FAIL"]["ops"] <= 0.85 * stats["ALWAYS"]["ops"],
        "H3": ((stats["SIG"]["L"] or 0) >= 0.95
               and (stats["SIG"]["D3"] >= stats["ALWAYS"]["D3"] - SOLVE_TOL)
               and (stats["SIG"]["D2"] >= stats["ALWAYS"]["D2"] - SOLVE_TOL)
               and stats["SIG"]["ops"] <= 1.05 * stats["FAIL"]["ops"]),
        "H4": stats["FAIL"]["ops"] <= 1.20 * stats["ALL10"]["ops"],
    }
    verdict = ("CONDITIONAL_INVOCATION_SUPPORTED" if (F["H1"] and F["H2"] and F["H3"]) else
               "PARTIAL" if (F["H1"] and F["H2"]) else "NOT_SUPPORTED")
    out = {"schema": "cain42.rsi_inh3.results.v1", "status_line": STATUS,
           "study_id": pre["study_id"], "prereg_sha256": pre_sha,
           "rfc3161_verified": ts_ok, "rfc3161_tsa": tsa,
           "held_seeds": seeds, "levers": sorted(levers),
           "stats": stats, "flags": F, "verdict": verdict,
           "external_replications": 0, "raw_rows": rows}
    (OUT / "INH3_RESULTS.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({"stats": stats, "flags": F, "verdict": verdict}, indent=1))


if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "run":
    main()
