"""RSI-SCHEMA-2 — validation-placement wrapper around the frozen SCHEMA-1 mechanism.

SCHEMA-1 (`schema_critic.py`) is frozen.  This wrapper changes *only* the `VALIDATION` list used
after a schema candidate is inferred; inference, bisection, the behavioural certificate and all
charging remain SCHEMA-1's.  A context-style restore guarantees no global leak between tasks.

Validation placements:
  FIXED      SCHEMA-1's `[-40,-5,5,40,80]`
  EXTREMAL   pilot's `[64,-64,40,-40,5]`
  INTERIOR   `[2,-2,3,-3,1]` (small-magnitude support witnesses)
  RANDOM2    two task-deterministic uniform unit inputs in [-64,64] (coverage control)
  NO_INV     SCHEMA-1's ABSTAIN policy (safety baseline; no invented commit)
"""
from __future__ import annotations

import random

from . import schema_critic as SC

LISTS = {
    "FIXED": [-40, -5, 5, 40, 80],
    "EXTREMAL": [64, -64, 40, -40, 5],
    "INTERIOR": [2, -2, 3, -3, 1],
}


def random2(task, seed):
    rng = random.Random(f"schema2rand|{seed}|{task['kind']}|{task['name']}")
    return [rng.randint(-64, 64), rng.randint(-64, 64)]


def evaluate(task, policy, validation, seed=0, max_probes=10, valid_probes=2):
    if validation == "NO_INV":
        return SC.evaluate(task, policy="ABSTAIN", seed=seed, max_probes=max_probes,
                           valid_probes=valid_probes)
    if validation == "RANDOM2":
        vals = random2(task, seed)
    else:
        vals = LISTS[validation]
    old = SC.VALIDATION
    SC.VALIDATION = list(vals)
    try:
        return SC.evaluate(task, policy=policy, seed=seed, max_probes=max_probes,
                           valid_probes=valid_probes)
    finally:
        SC.VALIDATION = old
