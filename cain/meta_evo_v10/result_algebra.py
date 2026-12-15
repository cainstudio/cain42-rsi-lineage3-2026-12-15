"""HO-30: result algebra — combine scalar feature outputs arithmetically.

Predeclared feature set: total_pairs, pair_count(gt), pair_count(eq),
pair_count(lt), sum, max, min, len.

Search space: a*f1 + b*f2 + c with a,b in {-2,-1,1,2}, c in {-5..5}, plus
single-feature a*f+c. This allows deriving a withheld statistic from the others
(e.g. inc_pairs = total - gt - eq), which the flat map/reduce DSL cannot do.
"""
from __future__ import annotations
from cain.meta_evo_v4.empty_lib_engine_v4 import (
    attempt_empty_library_discovery_v4, strip_hidden_for_candidate,
)

def _pc(xs, pred):
    n = len(xs); c = 0
    for i in range(n):
        for j in range(i + 1, n):
            a, b = xs[i], xs[j]
            if pred == "gt" and a > b: c += 1
            elif pred == "eq" and a == b: c += 1
            elif pred == "lt" and a < b: c += 1
    return c

FEATURES = {
    "total_pairs": lambda xs: len(xs) * (len(xs) - 1) // 2,
    "gt_pairs": lambda xs: _pc(xs, "gt"),
    "eq_pairs": lambda xs: _pc(xs, "eq"),
    "lt_pairs": lambda xs: _pc(xs, "lt"),
    "sum": lambda xs: sum(xs),
    "max": lambda xs: max(xs) if xs else 0,
    "min": lambda xs: min(xs) if xs else 0,
    "len": lambda xs: len(xs),
}
NAMES = sorted(FEATURES)
A = [-2, -1, 1, 2]
C = list(range(-5, 6))

def attempt_with_algebra(full_task, mech, engine_budget=600, extra_budget=500,
                         rng=None, evaluator=None, blind_id="UNBLINDED", cap=4000):
    res = attempt_empty_library_discovery_v4(full_task, mech, engine_budget, rng,
                                             evaluator=evaluator, blind_id=blind_id)
    if res.get("solved"): return res
    task = strip_hidden_for_candidate(full_task)
    x0, y0 = task["train"][0]
    if not isinstance(x0, (list, tuple)) or not isinstance(y0, int): return res
    ops = int(res.get("total_ops", 0)); fps = int(res.get("false_positives", 0))
    limit = engine_budget + extra_budget

    feat_cache = {}
    def feats(x):
        key = tuple(x)
        if key not in feat_cache:
            feat_cache[key] = {n: FEATURES[n](list(x)) for n in NAMES}
        return feat_cache[key]

    def validate(fn, name):
        nonlocal ops, fps
        for x, y in task["train"]:
            ops += 1
            try:
                if fn(x) != y: return None
            except Exception: return None
        for split in (task.get("val", []), task.get("adv", []), task.get("test", [])):
            for x, y in split:
                ops += 1
                try:
                    if fn(x) != y: return None
                except Exception: return None
        if evaluator is not None:
            ev = evaluator.score_candidate(blind_id, fn, full_task, reported_ops=ops, observed_ops=ops)
            if ev["false_positive"]: fps += 1
            if not ev["accepted"]: return None
        return {"solved": True, "program_name": name, "fn": fn,
                "total_ops": ops, "false_positives": fps}

    tried = 0
    # single feature a*f + c
    for f in NAMES:
        for a in A + [1]:
            for c in C:
                if ops >= limit or tried >= cap: break
                tried += 1
                def fn(x, _f=f, _a=a, _c=c):
                    return _a * feats(x)[_f] + _c
                w = validate(fn, f"alg:{a}*{f}{'+' if c>=0 else ''}{c}")
                if w: return w
    # two features a*f1 + b*f2 + c
    for i in range(len(NAMES)):
        for j in range(i + 1, len(NAMES)):
            f1, f2 = NAMES[i], NAMES[j]
            for a in A:
                for b in A:
                    for c in C:
                        if ops >= limit or tried >= cap: break
                        tried += 1
                        def fn(x, _1=f1, _2=f2, _a=a, _b=b, _c=c):
                            ff = feats(x); return _a * ff[_1] + _b * ff[_2] + _c
                        w = validate(fn, f"alg:{a}*{f1}{'+' if b>=0 else ''}{b}*{f2}{'+' if c>=0 else ''}{c}")
                        if w: return w
    return {"solved": False, "program_name": None, "fn": None,
            "total_ops": ops, "false_positives": fps}
