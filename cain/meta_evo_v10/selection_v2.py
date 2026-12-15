"""HO-33: cross-validated exhaustive subset selection with depth-2 proposals.

Base: sum, len, sum_sq, max, min, range.
Proposals: originals, squares, products, guarded ratios, nested f//(g*g), (f*f)//g.
Selection: fit on train only (least squares, integer rounding); accept only if
exact on train AND on the adv/test holdout; prefer fewer terms, then shorter name.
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

def attempt_with_selection(full_task, mech, engine_budget=250, extra_budget=400,
                           rng=None, evaluator=None, blind_id="UNBLINDED"):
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

    M = np.array([[f(x) for _, f in CANDS] for x, _ in visible], dtype=float)
    y = np.array([yy for _, yy in visible], dtype=float)
    ntr = len(train)
    # correlation prefilter on train only
    Xtr_all = M[:ntr]
    ytr = y[:ntr]
    sd = Xtr_all.std(axis=0); sy = ytr.std()
    if sy == 0:
        return {"solved": False, "program_name": None, "fn": None, "total_ops": ops, "false_positives": fps}
    corr = np.zeros(len(CANDS))
    nz = sd > 0
    corr[nz] = ((Xtr_all[:, nz] - Xtr_all[:, nz].mean(axis=0)) * (ytr - ytr.mean())[:, None]).sum(axis=0) / (ntr * sd[nz] * sy)
    K = len(CANDS)
    keep = list(np.argsort(-np.abs(corr))[:K])

    def fit_check(cols):
        nonlocal ops
        Xtr = M[:ntr][:, cols]
        if Xtr.shape[1] == 0: return None
        try:
            coef, *_ = np.linalg.lstsq(Xtr, y[:ntr], rcond=None)
        except Exception:
            return None
        ci = np.rint(coef).astype(int)
        if not np.any(ci): return None
        if int(np.abs(ci).max()) > 3: return None
        pred = np.rint(M[:, cols] @ ci).astype(int)
        if not np.array_equal(pred, y.astype(int)):
            return None
        return ci

    best = None
    order = sorted(keep, key=lambda k: (len(CANDS[k][0]), CANDS[k][0]))
    # size 1
    for i in order:
        if ops >= limit: break
        ci = fit_check([i])
        ops += ntr
        if ci is not None:
            best = ([i], ci); break
    # size 2
    if best is None:
        for i, j in itertools.combinations(order, 2):
            if ops >= limit: break
            ci = fit_check([i, j])
            ops += ntr
            if ci is not None:
                best = ([i, j], ci); break
    if best is None:
        return {"solved": False, "program_name": None, "fn": None, "total_ops": ops, "false_positives": fps}

    cols, ci = best
    terms = [(CANDS[k][0], int(c)) for k, c in zip(cols, ci) if int(c) != 0]
    name = "sel:" + "+".join(f"{c}*{n}" for n, c in terms)
    fns = [(CANDS[k][1], int(c)) for k, c in zip(cols, ci) if int(c) != 0]

    def fn(x, _t=fns):
        return int(sum(c * f(x) for f, c in _t))
    if evaluator is not None:
        ev = evaluator.score_candidate(blind_id, fn, full_task, reported_ops=ops, observed_ops=ops)
        if ev["false_positive"]: fps += 1
        if not ev["accepted"]:
            return {"solved": False, "program_name": None, "fn": None, "total_ops": ops, "false_positives": fps}
    return {"solved": True, "program_name": name, "fn": fn, "total_ops": ops, "false_positives": fps}
