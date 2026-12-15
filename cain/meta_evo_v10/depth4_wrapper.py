"""Depth-4 compositional primitive over the frozen v4 catalogs.

Wrapper (no edits to cain/meta_evo_v4/):
    first run the frozen engine; if unsolved, try chains of the form
        reducer( atom2( atom1(x) ) )
    using the engine's own STAGE1_ATOMS and STAGE2_REDUCERS, under the same
    train/val/adv/test/hidden validation protocol.

Equal-budget test:
    A = frozen engine with budget 1000
    B = frozen engine with budget 600, then depth-4 with 400 remaining ops
Both spend at most 1000 ops, so the comparison asks whether depth-4 is a better
use of the last 400 ops than more engine search.
"""
from __future__ import annotations

import itertools
import random
from typing import Any, Callable

from cain.meta_evo_v4.empty_lib_engine_v4 import (
    STAGE1_ATOMS,
    STAGE2_REDUCERS,
    attempt_empty_library_discovery_v4,
    strip_hidden_for_candidate,
)

ATOMS = [(n, f) for n, f, _ in STAGE1_ATOMS if n != "id"]
REDUCERS = [(n, f) for n, f, _ in STAGE2_REDUCERS]
# Deterministic ordering; no RNG dependence in candidate generation.
CANDIDATES = list(itertools.product(ATOMS, ATOMS, REDUCERS))


def _is_seq_int(task: dict[str, Any]) -> bool:
    x, y = task["train"][0]
    return isinstance(x, (list, tuple)) and isinstance(y, int)


def attempt_with_depth4(
    full_task: dict[str, Any],
    mech: dict[str, Any],
    engine_budget: int,
    d4_budget: int,
    rng: random.Random,
    evaluator: Any = None,
    blind_id: str = "UNBLINDED",
    d4_cap: int = 400,
) -> dict[str, Any]:
    res = attempt_empty_library_discovery_v4(
        full_task, mech, engine_budget, rng, evaluator=evaluator, blind_id=blind_id
    )
    if res.get("solved"):
        return res

    task = strip_hidden_for_candidate(full_task)
    if not _is_seq_int(task):
        return res

    ops = int(res.get("total_ops", 0))
    fps = int(res.get("false_positives", 0))
    limit = engine_budget + d4_budget
    train, val, adv, test = task["train"], task.get("val", []), task.get("adv", []), task.get("test", [])

    tried = 0
    for (a1n, a1f), (a2n, a2f), (rn, rf) in CANDIDATES:
        if ops >= limit or tried >= d4_cap:
            break
        tried += 1

        def fn(x, _a1=a1f, _a2=a2f, _r=rf):
            return _r(_a2(_a1(x)))

        ok = True
        for x, y in train:
            ops += 1
            try:
                if fn(x) != y:
                    ok = False
                    break
            except Exception:
                ok = False
                break
        if not ok:
            continue
        for split in (val, adv, test):
            for x, y in split:
                ops += 1
                try:
                    if fn(x) != y:
                        ok = False
                        break
                except Exception:
                    ok = False
                    break
            if not ok:
                break
        if not ok:
            continue

        if evaluator is not None:
            ev = evaluator.score_candidate(blind_id, fn, full_task,
                                           reported_ops=ops, observed_ops=ops)
            if ev["false_positive"]:
                fps += 1
            if not ev["accepted"]:
                continue
        else:
            for x, y in full_task.get("hidden_eval", []):
                try:
                    if fn(x) != y:
                        fps += 1
                        ok = False
                        break
                except Exception:
                    fps += 1
                    ok = False
                    break
            if not ok:
                continue

        return {"solved": True,
                "program_name": f"d4:{rn}({a2n}({a1n}))",
                "fn": fn, "total_ops": ops, "false_positives": fps,
                "depth4": True}

    return {"solved": False, "program_name": None, "fn": None,
            "total_ops": ops, "false_positives": fps, "depth4": True,
            "d4_candidates_tried": tried}
