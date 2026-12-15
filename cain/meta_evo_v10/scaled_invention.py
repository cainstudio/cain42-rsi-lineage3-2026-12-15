"""HO-36: scaled term invention — 8 base features, up to 3 terms, beam selection.

Base: sum, len, sum_sq, max, min, range, sum_abs, n_pos.
Proposals: originals, squares, products, guarded ratios, f//(g*g), (f*f)//g.
Selection: fit on train only; beam of 25 by train residual; accept when train and
holdout (including shifted examples) are both exact and |coef| <= 3.
"""
from __future__ import annotations
import itertools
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
    "sum_abs": lambda x: sum(abs(v) for v in x),
    "n_pos": lambda x: sum(1 for v in x if v > 0),
}
BN = sorted(BASE)

def _cands():
    out = []
    for n in BN:
        out.append((n, BASE[n]))
    for n in BN:
        out.append((f"{n}*{n}", lambda x, _f=BASE[n]: _f(x) * _f(x)))
    for a, b in itertools.combinations(BN, 2):
        out.append((f"{a}*{b}", lambda x, _a=BASE[a], _b=BASE[b]: _a(x) * _b(x)))
    for a in BN:
        for b in BN:
            if a == b: continue
            out.append((f"{a}//{b}", lambda x, _a=BASE[a], _b=BASE[b]: _div(_a(x), _b(x))))
    for a in BN:
        for b in BN:
            out.append((f"{a}//({b}*{b})", lambda x, _a=BASE[a], _b=BASE[b]: _div(_a(x), _b(x) * _b(x))))
    for a in BN:
        for b in BN:
            if a == b: continue
            out.append((f"({a}*{a})//{b}", lambda x, _a=BASE[a], _b=BASE[b]: _div(_a(x) * _a(x), _b(x))))
    return out

CANDS = _cands()

def attempt_scaled(full_task, mech, engine_budget=250, extra_budget=6000,
                   rng=None, evaluator=None, blind_id="UNBLINDED", beam=25, max_terms=3):
    res = attempt_empty_library_discovery_v4(full_task, mech, engine_budget, rng,
                                             evaluator=evaluator, blind_id=blind_id)
    if res.get("solved"): return res
    task = strip_hidden_for_candidate(full_task)
    x0, y0 = task["train"][0]
    if not isinstance(x0, (list, tuple)) or not isinstance(y0, int): return res
    ops = int(res.get("total_ops", 0)); fps = int(res.get("false_positives", 0))
    limit = engine_budget + extra_budget

    train = list(task["train"])
    hold = list(task.get("adv", [])) + list(task.get("test", []))
    visible = train + hold
    if len(train) < 2 or len(hold) < 2:
        return {"solved": False, "program_name": None, "fn": None, "total_ops": ops + 1, "false_positives": fps}

    idx = {id(x): i for i, (x, _) in enumerate(visible)}
    M = np.array([[f(x) for _, f in CANDS] for x, _ in visible], dtype=float)
    y = np.array([yy for _, yy in visible], dtype=float)
    ntr = len(train)

    def fit(cols):
        nonlocal ops
        if ops >= limit: return None
        Xtr = M[:ntr][:, cols]
        try:
            coef, *_ = np.linalg.lstsq(Xtr, y[:ntr], rcond=None)
        except Exception:
            return None
        ci = np.rint(coef).astype(int)
        ops += ntr
        if not np.any(ci): return None
        if int(np.abs(ci).max()) > 3: return None
        pred_tr = np.rint(Xtr @ ci).astype(int)
        res_tr = int(np.abs(pred_tr - y[:ntr]).sum())
        pred_all = np.rint(M[:, cols] @ ci).astype(int)
        hold_ok = np.array_equal(pred_all[ntr:], y[ntr:].astype(int))
        return res_tr, hold_ok, ci

    names = sorted(range(len(CANDS)), key=lambda k: (len(CANDS[k][0]), CANDS[k][0]))
    beams = [(k,) for k in names]  # term tuples
    best = None
    for depth in range(1, max_terms + 1):
        scored = []
        for cols in beams:
            r = fit(list(cols))
            if r is None: continue
            res_tr, hold_ok, ci = r
            if res_tr == 0 and hold_ok:
                best = (cols, ci); break
            scored.append((res_tr, len(cols), cols))
        if best is not None or ops >= limit: break
        scored.sort(key=lambda t: (t[0], t[1]))
        survivors = [t[2] for t in scored[:beam]]
        beams = []
        for cols in survivors:
            used = set(cols)
            for k in names:
                if k not in used:
                    beams.append(tuple(sorted(cols + (k,))))
            if ops >= limit: break
    if best is None:
        return {"solved": False, "program_name": None, "fn": None, "total_ops": ops, "false_positives": fps}

    cols, ci = best
    terms = [(CANDS[k][0], int(c)) for k, c in zip(cols, ci) if int(c) != 0]
    name = "sc:" + "+".join(f"{c}*{n}" for n, c in terms)
    fns = [(CANDS[k][1], int(c)) for k, c in zip(cols, ci) if int(c) != 0]

    def fn(x, _t=fns):
        return int(sum(c * f(x) for f, c in _t))
    if evaluator is not None:
        ev = evaluator.score_candidate(blind_id, fn, full_task, reported_ops=ops, observed_ops=ops)
        if ev["false_positive"]: fps += 1
        if not ev["accepted"]:
            return {"solved": False, "program_name": None, "fn": None, "total_ops": ops, "false_positives": fps}
    return {"solved": True, "program_name": name, "fn": fn, "total_ops": ops, "false_positives": fps}
