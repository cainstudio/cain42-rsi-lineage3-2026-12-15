"""RSI-PRIM-34: post-detection cross-strategy consensus guard.

PRIM-33's adaptive controller reduced regime false alarms but increased
hidden-wrong accepts.  The extra false accepts are two named modes:
  * LINEAR spurious guarded-ratio fits on NOISE (7 of 9);
  * BRQ wrong residual fits on ADD (2 of 9).
This guard accepts a program only if a second independent strategy produces a
program that agrees with it on fresh synthetic inputs in the same domain.
"""
from __future__ import annotations

import random

from cain.meta_evo_v10.prim30_core import eval_program
from cain.meta_evo_v10.prim30_regime import DEFAULT_PHI, STRATEGIES
from cain.meta_evo_v10.prim33_adaptive import AdaptiveWindowController, per_regime

SECOND = ["LINEAR", "BRQ", "EXACT_C1", "SCHEMA2", "EXACT_C0"]
RISKY_RESIDUAL = {"const", "linear", "sparse", "permissive"}


def _risky(prog):
    if not prog:
        return True
    if prog.get("kind") == "linear":
        return any("//" in e for e, _c in prog.get("terms", []))
    if prog.get("kind") == "residual":
        return (prog.get("residual") or {}).get("model") in RISKY_RESIDUAL
    return False


def _synthetic(seed, n=12):
    rng = random.Random(f"guard|{seed}")
    return [[rng.randint(-9, 9) for _ in range(rng.randint(3, 16))] for _ in range(n)]


def _agree(p1, p2, seed):
    xs = _synthetic(seed)
    try:
        return all(eval_program(p1, x) == eval_program(p2, x) for x in xs)
    except Exception:
        return False


def guard_decision(prog, row, first, seed, mode="always", in_recovery=False):
    """Return (accept, second_strategy, reason)."""
    if mode == "recovery" and not in_recovery:
        return True, None, "guard_inactive"
    for s in SECOND:
        if s == first:
            continue
        o = row.get(s)
        if o and o.get("accepted") and o.get("program") is not None:
            if _agree(prog, o["program"], seed):
                return True, s, "consensus"
            return False, s, "disagreement"
    # no independent program: only accept a non-risky model
    return (not _risky(prog)), None, ("no_second_nonrisky" if not _risky(prog)
                                      else "no_second_risky")


def simulate_guarded(phi, outcomes, labels, mode="always"):
    ctrl = AdaptiveWindowController(phi, seed=11)
    ctrl.reset()
    rows = []
    rng = random.Random(12345)
    for i, (row, lab) in enumerate(zip(outcomes, labels)):
        order = ctrl.choose(i, row, rng)
        in_rec = i <= ctrl.recovery_until
        spent = 0
        solved = accepted_any = fp = False
        chosen = "ABSTAIN"
        tried = []
        for s in order[:int(ctrl.phi.get("max_tries", 10))]:
            o = row[s]
            spent += o["ops"]
            tried.append(s)
            if not o["accepted"]:
                continue
            ok, second, reason = guard_decision(o["program"], row, s, i,
                                                mode=mode, in_recovery=in_rec)
            if not ok:
                continue
            accepted_any = True
            chosen = s
            solved = bool(o["solved"])
            fp = bool(not solved)
            break
        trace = [(s, row[s]["accepted"], row[s]["solved"], row[s]["ops"]) for s in tried]
        ctrl.update(i, trace)
        rows.append({"regime": lab, "strategy": chosen, "solved": solved,
                     "accepted": accepted_any, "fp": fp, "ops": spent,
                     "tried": tried})
    return rows


def summarize(rows, labels):
    from cain.meta_evo_v10.prim30_regime import metrics, oracle_rows
    # oracle not needed for these headline metrics
    n = len(rows)
    solved = sum(r["solved"] for r in rows)
    ops = sum(r["ops"] for r in rows)
    fp = sum(1 for r in rows if r["fp"])
    sw = stat = 0
    for i in range(1, n):
        if labels[i] == labels[i - 1]:
            stat += 1
            if rows[i]["tried"][:1] != rows[i - 1]["tried"][:1]:
                sw += 1
    return {"n": n, "solve_rate": solved / max(1, n), "ops_per_task": ops / max(1, n),
            "false_positives": fp, "fp_per_stream": fp / max(1, n),
            "false_alarm_rate": sw / max(1, stat),
            "per_regime": per_regime(rows)}


def simulate_targeted(phi, outcomes, labels):
    """Targeted override: prefer a simpler accepted model, never blanket-reject."""
    ctrl = AdaptiveWindowController(phi, seed=11)
    ctrl.reset()
    rows = []
    rng = random.Random(12345)
    for i, (row, lab) in enumerate(zip(outcomes, labels)):
        order = ctrl.choose(i, row, rng)
        spent = 0
        solved = accepted_any = fp = False
        chosen = "ABSTAIN"
        tried = []
        for s in order[:int(ctrl.phi.get("max_tries", 10))]:
            o = row[s]
            spent += o["ops"]
            tried.append(s)
            if not o["accepted"]:
                continue
            # targeted model preference
            if s == "LINEAR" and any("//" in e for e, _c in (o["program"] or {}).get("terms", [])):
                for alt in ("BRQ", "EXACT_C1"):
                    if row[alt]["accepted"]:
                        if alt not in tried:
                            spent += row[alt]["ops"]
                            tried.append(alt)
                        s, o = alt, row[alt]
                        break
            elif s == "BRQ" and row["LINEAR"]["accepted"]:
                if "LINEAR" not in tried:
                    spent += row["LINEAR"]["ops"]
                    tried.append("LINEAR")
                s, o = "LINEAR", row["LINEAR"]
            accepted_any = True
            chosen = s
            solved = bool(o["solved"])
            fp = bool(not solved)
            break
        trace = [(t, row[t]["accepted"], row[t]["solved"], row[t]["ops"]) for t in tried]
        ctrl.update(i, trace)
        rows.append({"regime": lab, "strategy": chosen, "solved": solved,
                     "accepted": accepted_any, "fp": fp, "ops": spent,
                     "tried": tried})
    return rows
