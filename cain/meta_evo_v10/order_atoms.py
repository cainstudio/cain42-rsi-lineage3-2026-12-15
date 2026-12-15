"""HO-26: general order/sorting atoms as a DSL extension.

Predeclared before the run:
  sort_asc, sort_desc, rank_asc (dense rank), prefix_max, prefix_min

These are general building blocks (not the target functions of the novel suite).
They are composed with the frozen reducers, then with the existing new-atom class.
"""
from __future__ import annotations
from cain.meta_evo_v4.empty_lib_engine_v4 import (
    STAGE2_REDUCERS, attempt_empty_library_discovery_v4, strip_hidden_for_candidate,
)
from cain.meta_evo_v10.new_atoms import NEW_ATOMS

def sort_asc(xs):
    return sorted(int(v) for v in xs)

def sort_desc(xs):
    return sorted((int(v) for v in xs), reverse=True)

def rank_asc(xs):
    vals = sorted(set(int(v) for v in xs))
    pos = {v: i for i, v in enumerate(vals)}
    return [pos[int(v)] for v in xs]

def prefix_max(xs):
    out, m = [], None
    for v in xs:
        m = v if m is None or v > m else m
        out.append(m)
    return out

def prefix_min(xs):
    out, m = [], None
    for v in xs:
        m = v if m is None or v < m else m
        out.append(m)
    return out

ORDER_ATOMS = [("sort_asc", sort_asc), ("sort_desc", sort_desc), ("rank_asc", rank_asc),
               ("prefix_max", prefix_max), ("prefix_min", prefix_min)]
ALL_ATOMS = ORDER_ATOMS + NEW_ATOMS
REDUCERS = [(n, f) for n, f, _ in STAGE2_REDUCERS]

def attempt_with_order_atoms(full_task, mech, engine_budget=1000, extra_budget=400,
                             rng=None, evaluator=None, blind_id="UNBLINDED"):
    res = attempt_empty_library_discovery_v4(full_task, mech, engine_budget, rng,
                                             evaluator=evaluator, blind_id=blind_id)
    if res.get("solved"):
        return res
    task = strip_hidden_for_candidate(full_task)
    x0, y0 = task["train"][0]
    if not isinstance(x0, (list, tuple)) or not isinstance(y0, int):
        return res
    ops = int(res.get("total_ops", 0)); fps = int(res.get("false_positives", 0))
    limit = engine_budget + extra_budget
    for an, af in ALL_ATOMS:
        for rn, rf in REDUCERS:
            if ops >= limit:
                break
            def fn(x, _a=af, _r=rf):
                return _r(_a(list(x)))
            ok = True
            for x, y in task["train"]:
                ops += 1
                try:
                    if fn(x) != y:
                        ok = False; break
                except Exception:
                    ok = False; break
            if not ok:
                continue
            for split in (task.get("val", []), task.get("adv", []), task.get("test", [])):
                for x, y in split:
                    ops += 1
                    try:
                        if fn(x) != y:
                            ok = False; break
                    except Exception:
                        ok = False; break
                if not ok:
                    break
            if not ok:
                continue
            if evaluator is not None:
                ev = evaluator.score_candidate(blind_id, fn, full_task, reported_ops=ops, observed_ops=ops)
                if ev["false_positive"]:
                    fps += 1
                if not ev["accepted"]:
                    continue
            return {"solved": True, "program_name": f"ord:{rn}({an})", "fn": fn,
                    "total_ops": ops, "false_positives": fps}
    return {"solved": False, "program_name": None, "fn": None,
            "total_ops": ops, "false_positives": fps}
