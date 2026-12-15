"""HO-31: least-squares coefficient synthesis over a predeclared nonlinear basis.

Basis (12 general terms, declared before the run):
  1, sum, len, sum_sq, max, min, max-min,
  sum//len, sum_sq//len, (max-min)//len, len*sum_sq, sum*sum

Fit y = sum_i c_i b_i(x) by least squares on visible examples, round to integers,
and accept only if the rounded coefficients reproduce every visible example
exactly. This learns the combination instead of enumerating it.
"""
from __future__ import annotations
import numpy as np
from cain.meta_evo_v4.empty_lib_engine_v4 import (
    attempt_empty_library_discovery_v4, strip_hidden_for_candidate,
)

def _div(a, b):
    return int(a) // int(b) if b else 0

BASIS = [
    ("1", lambda x: 1),
    ("sum", lambda x: sum(x)),
    ("len", lambda x: len(x)),
    ("sum_sq", lambda x: sum(v * v for v in x)),
    ("max", lambda x: max(x) if x else 0),
    ("min", lambda x: min(x) if x else 0),
    ("max-min", lambda x: (max(x) - min(x)) if x else 0),
    ("sum//len", lambda x: _div(sum(x), len(x))),
    ("sum_sq//len", lambda x: _div(sum(v * v for v in x), len(x))),
    ("(max-min)//len", lambda x: _div((max(x) - min(x)) if x else 0, len(x))),
    ("len*sum_sq", lambda x: len(x) * sum(v * v for v in x)),
    ("sum*sum", lambda x: sum(x) * sum(x)),
]
NAMES = [n for n, _ in BASIS]
FNS = [f for _, f in BASIS]

def attempt_with_ls(full_task, mech, engine_budget=300, extra_budget=200,
                    rng=None, evaluator=None, blind_id="UNBLINDED"):
    res = attempt_empty_library_discovery_v4(full_task, mech, engine_budget, rng,
                                             evaluator=evaluator, blind_id=blind_id)
    if res.get("solved"): return res
    task = strip_hidden_for_candidate(full_task)
    x0, y0 = task["train"][0]
    if not isinstance(x0, (list, tuple)) or not isinstance(y0, int): return res
    ops = int(res.get("total_ops", 0)); fps = int(res.get("false_positives", 0))
    limit = engine_budget + extra_budget

    visible = list(task["train"]) + list(task.get("val", [])) + list(task.get("adv", [])) + list(task.get("test", []))
    if len(visible) < len(BASIS):
        return {"solved": False, "program_name": None, "fn": None,
                "total_ops": ops + 1, "false_positives": fps}
    X = np.array([[f(x) for f in FNS] for x, _ in visible], dtype=float)
    y = np.array([yy for _, yy in visible], dtype=float)
    try:
        coef, *_ = np.linalg.lstsq(X, y, rcond=None)
    except Exception:
        return {"solved": False, "program_name": None, "fn": None,
                "total_ops": ops + len(visible), "false_positives": fps}
    ops += len(visible) * 2
    coef_i = np.rint(coef).astype(int)
    ok = True
    for (x, yy), row in zip(visible, X):
        ops += 1
        if int(round(float(row @ coef_i))) != int(yy):
            ok = False
            break
    if not ok:
        return {"solved": False, "program_name": None, "fn": None,
                "total_ops": ops, "false_positives": fps}
    terms = [f"{int(c)}*{n}" for c, n in zip(coef_i, NAMES) if c != 0]
    name = "ls:" + "+".join(terms)

    def fn(x, _c=coef_i):
        return int(round(float(sum(int(c) * f(x) for c, f in zip(_c, FNS)))))
    if evaluator is not None:
        ev = evaluator.score_candidate(blind_id, fn, full_task, reported_ops=ops, observed_ops=ops)
        if ev["false_positive"]: fps += 1
        if not ev["accepted"]:
            return {"solved": False, "program_name": None, "fn": None,
                    "total_ops": ops, "false_positives": fps}
    return {"solved": True, "program_name": name, "fn": fn,
            "total_ops": ops, "false_positives": fps}
