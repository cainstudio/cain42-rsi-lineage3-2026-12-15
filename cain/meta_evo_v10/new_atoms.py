"""HO-22: a predeclared general primitives class for run-length and stateful
smoothing structure, motivated only by public domain descriptions
(automata/pattern, information/coding, dynamic/stateful), not by hidden task IDs.

New list->list atoms:
  rle_lengths(x)  : lengths of maximal constant runs
  rle_values(x)   : values of maximal constant runs
  ewma_3(x)       : integer exponential smoothing, alpha=0.3
  ewma_5(x)       : integer exponential smoothing, alpha=0.5
  cusum_pos(x)    : cumulative sum of positive first differences
  cusum_neg(x)    : cumulative sum of absolute negative first differences

They are composed with the frozen STAGE2_REDUCERS under the same validation
protocol. No v4 file is modified.
"""
from __future__ import annotations
from typing import Any, Callable

from cain.meta_evo_v4.empty_lib_engine_v4 import (
    STAGE2_REDUCERS, attempt_empty_library_discovery_v4, strip_hidden_for_candidate,
)


def rle_lengths(xs):
    out, run = [], 0
    for i, v in enumerate(xs):
        run += 1
        if i + 1 == len(xs) or xs[i + 1] != v:
            out.append(run); run = 0
    return out


def rle_values(xs):
    out = []
    for i, v in enumerate(xs):
        if i == 0 or xs[i - 1] != v:
            out.append(v)
    return out


def _ewma(xs, a):
    out = []
    for v in xs:
        if not out:
            out.append(int(v))
        else:
            out.append(int(round(a * out[-1] + (1 - a) * v)))
    return out


def ewma_3(xs):
    return _ewma(xs, 0.7)


def ewma_5(xs):
    return _ewma(xs, 0.5)


def cusum_pos(xs):
    out, s = [], 0
    for i in range(1, len(xs)):
        d = xs[i] - xs[i - 1]
        s += d if d > 0 else 0
        out.append(s)
    return out


def cusum_neg(xs):
    out, s = [], 0
    for i in range(1, len(xs)):
        d = xs[i] - xs[i - 1]
        s += -d if d < 0 else 0
        out.append(s)
    return out


NEW_ATOMS: list[tuple[str, Callable[[list[int]], list[int]]]] = [
    ("rle_lengths", rle_lengths),
    ("rle_values", rle_values),
    ("ewma_3", ewma_3),
    ("ewma_5", ewma_5),
    ("cusum_pos", cusum_pos),
    ("cusum_neg", cusum_neg),
]
REDUCERS = [(n, f) for n, f, _ in STAGE2_REDUCERS]


def attempt_with_new_atoms(full_task, mech, engine_budget=1000, extra_budget=300,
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
    for an, af in NEW_ATOMS:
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
            return {"solved": True, "program_name": f"new:{rn}({an})", "fn": fn,
                    "total_ops": ops, "false_positives": fps}
    return {"solved": False, "program_name": None, "fn": None,
            "total_ops": ops, "false_positives": fps}
