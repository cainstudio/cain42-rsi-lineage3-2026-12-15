"""HO-29: parameterized stateful DP families.

General combinators (not task-specific):
  pair_count(pred)  for pred in {gt, lt, eq, sum_gt_0, sum_lt_0, diff_gt_2}
  subseq_len(mode)  for mode in {inc, dec}   (dynamic programming over prefixes)

Held-out micro-suite (different parameter values from the motivating tasks):
  equal_pairs       = pair_count(eq)
  positive_sum_pairs= pair_count(sum_gt_0)
  inc_pairs         = pair_count(lt)
  lds_len           = subseq_len(dec)
"""
from __future__ import annotations
from cain.meta_evo_v4.empty_lib_engine_v4 import (
    attempt_empty_library_discovery_v4, strip_hidden_for_candidate,
)

def _pred(name, a, b):
    if name == "gt": return a > b
    if name == "lt": return a < b
    if name == "eq": return a == b
    if name == "sum_gt_0": return a + b > 0
    if name == "sum_lt_0": return a + b < 0
    if name == "diff_gt_2": return abs(a - b) > 2
    raise ValueError(name)

def pair_count(xs, pred):
    n = len(xs)
    return sum(1 for i in range(n) for j in range(i + 1, n) if _pred(pred, xs[i], xs[j]))

def subseq_len(xs, mode):
    import bisect
    tails = []
    for v in xs:
        w = v if mode == "inc" else -v
        i = bisect.bisect_left(tails, w)
        if i == len(tails): tails.append(w)
        else: tails[i] = w
    return len(tails)

PAIR_PREDS = ["gt", "lt", "eq", "sum_gt_0", "sum_lt_0", "diff_gt_2"]
SUBSEQ_MODES = ["inc", "dec"]

def attempt_with_dp(full_task, mech, engine_budget=1000, extra_budget=400,
                    rng=None, evaluator=None, blind_id="UNBLINDED"):
    res = attempt_empty_library_discovery_v4(full_task, mech, engine_budget, rng,
                                             evaluator=evaluator, blind_id=blind_id)
    if res.get("solved"): return res
    task = strip_hidden_for_candidate(full_task)
    x0, y0 = task["train"][0]
    if not isinstance(x0, (list, tuple)) or not isinstance(y0, int): return res
    ops = int(res.get("total_ops", 0)); fps = int(res.get("false_positives", 0))
    limit = engine_budget + extra_budget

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

    for p in PAIR_PREDS:
        if ops >= limit: break
        w = validate(lambda x, _p=p: pair_count(list(x), _p), f"dp:pair_count({p})")
        if w: return w
    for m in SUBSEQ_MODES:
        if ops >= limit: break
        w = validate(lambda x, _m=m: subseq_len(list(x), _m), f"dp:subseq_len({m})")
        if w: return w
    return {"solved": False, "program_name": None, "fn": None,
            "total_ops": ops, "false_positives": fps}
