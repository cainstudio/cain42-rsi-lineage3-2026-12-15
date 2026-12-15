"""HO-27: algorithmic DSL extension.

Predeclared before the run:
  list->list atoms : prime_flags, local_min_flags, inc_run_lengths, alt_signed
  list->int direct : inversion_count, lis_length, fold_gcd
Composed with the frozen reducers (plus fold_gcd as a reducer) and the existing
order/run-length atoms.
"""
from __future__ import annotations
import math
from cain.meta_evo_v4.empty_lib_engine_v4 import (
    STAGE2_REDUCERS, attempt_empty_library_discovery_v4, strip_hidden_for_candidate,
)
from cain.meta_evo_v10.new_atoms import NEW_ATOMS
from cain.meta_evo_v10.order_atoms import ORDER_ATOMS

def _is_prime(v):
    if v < 2: return False
    for d in range(2, int(v ** 0.5) + 1):
        if v % d == 0: return False
    return True

def prime_flags(xs):
    return [1 if _is_prime(int(v)) else 0 for v in xs]

def local_min_flags(xs):
    n = len(xs)
    return [1 if (0 < i < n - 1 and xs[i] < xs[i - 1] and xs[i] < xs[i + 1]) else 0
            for i in range(n)]

def inc_run_lengths(xs):
    out, run = [], 1
    if not xs: return out
    for i in range(1, len(xs)):
        if xs[i] > xs[i - 1]:
            run += 1
        else:
            out.append(run); run = 1
    out.append(run)
    return out

def alt_signed(xs):
    return [v if i % 2 == 0 else -v for i, v in enumerate(xs)]

def inversion_count(xs):
    return sum(1 for i in range(len(xs)) for j in range(i + 1, len(xs)) if xs[i] > xs[j])

def lis_length(xs):
    import bisect
    tails = []
    for v in xs:
        i = bisect.bisect_left(tails, v)
        if i == len(tails): tails.append(v)
        else: tails[i] = v
    return len(tails)

def fold_gcd(xs):
    g = 0
    for v in xs: g = math.gcd(g, abs(int(v)))
    return g

ATOMS = list(ORDER_ATOMS) + list(NEW_ATOMS) + [
    ("prime_flags", prime_flags), ("local_min_flags", local_min_flags),
    ("inc_run_lengths", inc_run_lengths), ("alt_signed", alt_signed),
]
DIRECT = [("inversion_count", inversion_count), ("lis_length", lis_length), ("fold_gcd", fold_gcd)]
REDUCERS = [(n, f) for n, f, _ in STAGE2_REDUCERS] + [("fold_gcd", fold_gcd)]

def attempt_with_algo(full_task, mech, engine_budget=1000, extra_budget=600,
                      rng=None, evaluator=None, blind_id="UNBLINDED", use_direct=True):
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
            except Exception:
                return None
        for split in (task.get("val", []), task.get("adv", []), task.get("test", [])):
            for x, y in split:
                ops += 1
                try:
                    if fn(x) != y: return None
                except Exception:
                    return None
        if evaluator is not None:
            ev = evaluator.score_candidate(blind_id, fn, full_task, reported_ops=ops, observed_ops=ops)
            if ev["false_positive"]: fps += 1
            if not ev["accepted"]: return None
        return {"solved": True, "program_name": name, "fn": fn,
                "total_ops": ops, "false_positives": fps}

    if use_direct:
        for dn, df in DIRECT:
            if ops >= limit: break
            w = validate(lambda x, _f=df: _f(list(x)), f"algo:{dn}")
            if w: return w
    for an, af in ATOMS:
        for rn, rf in REDUCERS:
            if ops >= limit: break
            w = validate(lambda x, _a=af, _r=rf: _r(_a(list(x))), f"algo:{rn}({an})")
            if w: return w
    return {"solved": False, "program_name": None, "fn": None,
            "total_ops": ops, "false_positives": fps}
