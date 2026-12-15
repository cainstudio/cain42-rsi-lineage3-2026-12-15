"""RSI-LATTICE-1 — declaration coverage: between-lattice bands are invisible until declared.

The audit ladder is a finite set of declared magnitude probes. A band with no ladder point in
it (e.g. 100–120) cannot be witnessed by any domain-safe audit, regardless of order or budget.
This module tests the boundary and its repair:

  DECLARED  the standard ladder (no 110/150); gap bands are silently false-committed.
  DENSE     the same mechanism with two extra declared probes (110, 150); gap bands are solved.
  ORACLE    the true band (information upper bound).

The f=0 coincident control is paired with each declaration: DECLARED uses the standard
coincident; DENSE uses COINCIDENT_EXT whose observable set includes the extra probes, so the
boundary moves with the declaration rather than leaking.
"""
from __future__ import annotations

import random

from . import label_bound as L
from . import observability_limit as O
from . import scaled_axis as S
from . import tiered_gate as G

DENSE_ORDER = [("mag", 110), ("mag", 150)] + list(G.REORDER)


def evaluate(task, order, pol, pats, k=None):
    if k is None:
        k = len(order)
    return G.evaluate_tier(task, pol, pats, order=order, k=k, R=4)


def oracle_program(task, axis, a, b):
    if axis == "len":
        return lambda x, _a=a, _b=b: sum(x) + (1 if _a <= len(x) <= _b else 0)
    return (lambda x, _a=a, _b=b:
            sum(x) + (1 if _a <= max((abs(v) for v in x), default=0) <= _b else 0))


def coincident_ext(seed):
    """Truth = sum+1 outside the extended observable set (domain + extra probes + task data)."""
    rng = random.Random(f"lattice1|coincident_ext|{seed}")
    vis = [[rng.randint(-9, 9) for _ in range(rng.randint(12, 16))] for _ in range(8)]
    hid = [[rng.randint(-9, 9) for _ in range(rng.randint(129, 192))] for _ in range(12)]
    obs = set(O.domain_set())
    obs |= {tuple([110]), tuple([150])}
    obs |= {tuple(x) for x in vis}
    for _ in range(20):
        obs.add(tuple([rng.randint(-3, 3) for _ in range(rng.randint(1, 8))]))

    def fn(x):
        return sum(x) + (1 if tuple(x) not in obs else 0)

    return {"kind": "COINCIDENT_EXT", "axis": "none", "f": 0.0, "name": "sum+1[ext-div]",
            "fn": fn, "visible": [(x, fn(x)) for x in vis],
            "hidden": [(x, fn(x)) for x in hid], "pool": [], "check": [],
            "oracle_probe": None}
