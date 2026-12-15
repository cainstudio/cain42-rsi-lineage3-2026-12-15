"""HO-32: basis invention by candidate-term proposal + greedy fit.

Base features: sum, len, sum_sq, max, min, range=max-min.
Proposed terms (depth-1 composites, declared before the run):
  originals, squares, products f*g, guarded ratios f//g.
Selection: greedy forward addition by least-squares residual, integer rounding,
exact verification on all visible examples, then hidden validation.
"""
from __future__ import annotations
import numpy as np
from cain.meta_evo_v4.empty_lib_engine_v4 import (
    attempt_empty_library_discovery_v4, strip_hidden_for_candidate,
)

def _div(a, b):
    return int(a) // int(b) if b else 0

BASE = {
    "sum": lambda x: sum(x),
    "len": lambda x: len(x),
    "sum_sq": lambda x: sum(v * v for v in x),
    "max": lambda x: max(x) if x else 0,
    "min": lambda x: min(x) if x else 0,
    "range": lambda x: (max(x) - min(x)) if x else 0,
}
BN = sorted(BASE)

def candidates():
    out = []
    for n in BN:
        out.append((n, BASE[n]))
        out.append((f"{n}*{n}", lambda x, _f=BASE[n]: _f(x) * _f(x)))
    for i in range(len(BN)):
        for j in range(i + 1, len(BN)):
            a, b = BN[i], BN[j]
            out.append((f"{a}*{b}", lambda x, _a=BASE[a], _b=BASE[b]: _a(x) * _b(x)))
    for i in range(len(BN)):
        for j in range(len(BN)):
            if i == j: continue
            a, b = BN[i], BN[j]
            out.append((f"{a}//{b}", lambda x, _a=BASE[a], _b=BASE[b]: _div(_a(x), _b(x))))
    return out

CANDS = candidates()

def attempt_with_basis(full_task, mech, engine_budget=300, extra_budget=300,
                       rng=None, evaluator=None, blind_id="UNBLINDED", max_terms=4):
    res = attempt_empty_library_discovery_v4(full_task, mech, engine_budget, rng,
                                             evaluator=evaluator, blind_id=blind_id)
    if res.get("solved"): return res
    task = strip_hidden_for_candidate(full_task)
    x0, y0 = task["train"][0]
    if not isinstance(x0, (list, tuple)) or not isinstance(y0, int): return res
    ops = int(res.get("total_ops", 0)); fps = int(res.get("false_positives", 0))
    limit = engine_budget + extra_budget

    visible = list(task["train"]) + list(task.get("val", [])) + list(task.get("adv", [])) + list(task.get("test", []))
    if len(visible) < 3:
        return {"solved": False, "program_name": None, "fn": None, "total_ops": ops + 1, "false_positives": fps}
    y = np.array([yy for _, yy in visible], dtype=float)

    selected = []
    remaining = list(range(len(CANDS)))
    best_coef = None
    for _ in range(max_terms):
        best = None
        for idx in remaining:
            cols = selected + [idx]
            X = np.array([[CANDS[k][1](x) for k in cols] for x, _ in visible], dtype=float)
            ops += len(visible)
            if ops >= limit: break
            try:
                coef, *_ = np.linalg.lstsq(X, y, rcond=None)
            except Exception:
                continue
            ci = np.rint(coef).astype(int)
            pred = np.rint(X @ ci).astype(int)
            err = int(np.abs(pred - y).sum())
            if best is None or err < best[0] or (err == best[0] and len(str(CANDS[idx][0])) < len(str(CANDS[best[1]][0]))):
                best = (err, idx, ci, cols)
        if best is None:
            break
        err, idx, ci, cols = best
        selected = cols
        remaining = [k for k in remaining if k not in selected]
        best_coef = ci
        if err == 0:
            break
        if ops >= limit:
            break

    if best_coef is None or selected is None:
        return {"solved": False, "program_name": None, "fn": None, "total_ops": ops, "false_positives": fps}
    terms = [(CANDS[k][0], int(c)) for k, c in zip(selected, best_coef) if int(c) != 0]
    if not terms:
        return {"solved": False, "program_name": None, "fn": None, "total_ops": ops, "false_positives": fps}
    name = "basis:" + "+".join(f"{c}*{n}" for n, c in terms)
    fns = [(CANDS[k][1], int(c)) for k, c in zip(selected, best_coef) if int(c) != 0]

    def fn(x, _t=fns):
        return int(sum(c * f(x) for f, c in _t))
    ok = True
    for x, yy in visible:
        ops += 1
        try:
            if fn(x) != yy:
                ok = False; break
        except Exception:
            ok = False; break
    if not ok:
        return {"solved": False, "program_name": None, "fn": None, "total_ops": ops, "false_positives": fps}
    if evaluator is not None:
        ev = evaluator.score_candidate(blind_id, fn, full_task, reported_ops=ops, observed_ops=ops)
        if ev["false_positive"]: fps += 1
        if not ev["accepted"]:
            return {"solved": False, "program_name": None, "fn": None, "total_ops": ops, "false_positives": fps}
    return {"solved": True, "program_name": name, "fn": fn, "total_ops": ops, "false_positives": fps}
