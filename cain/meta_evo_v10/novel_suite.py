"""HO-25: a predeclared novel function-class suite.

Functions require structure outside the current atom vocabulary: sorting /
selection, number theory, and combinatorial DP. Declared before any run.
"""
from __future__ import annotations
import math
import random

def inv_count(xs):
    return sum(1 for i in range(len(xs)) for j in range(i + 1, len(xs)) if xs[i] > xs[j])

def gcd_list(xs):
    g = 0
    for v in xs:
        g = math.gcd(g, abs(int(v)))
    return g

def prime_count(xs):
    def is_p(v):
        if v < 2: return False
        for d in range(2, int(v ** 0.5) + 1):
            if v % d == 0: return False
        return True
    return sum(1 for v in xs if is_p(int(v)))

def lis_len(xs):
    import bisect
    tails = []
    for v in xs:
        i = bisect.bisect_left(tails, v)
        if i == len(tails): tails.append(v)
        else: tails[i] = v
    return len(tails)

def mode_freq(xs):
    from collections import Counter
    return max(Counter(xs).values()) if xs else 0

def inc_run_longest(xs):
    best = cur = 1 if xs else 0
    for i in range(1, len(xs)):
        if xs[i] > xs[i - 1]: cur += 1; best = max(best, cur)
        else: cur = 1
    return best

def local_min_count(xs):
    return sum(1 for i in range(1, len(xs) - 1) if xs[i] < xs[i - 1] and xs[i] < xs[i + 1])

def alt_sum(xs):
    return sum(v if i % 2 == 0 else -v for i, v in enumerate(xs))

SPECS = [
    {"id": "nov_inv_count", "fn": inv_count},
    {"id": "nov_gcd_list", "fn": gcd_list},
    {"id": "nov_prime_count", "fn": prime_count},
    {"id": "nov_lis_len", "fn": lis_len},
    {"id": "nov_mode_freq", "fn": mode_freq},
    {"id": "nov_inc_run_longest", "fn": inc_run_longest},
    {"id": "nov_local_min_count", "fn": local_min_count},
    {"id": "nov_alt_sum", "fn": alt_sum},
]

def _gen(rng, n):
    return [[rng.randint(-9, 9) for _ in range(rng.randint(8, 16))] for _ in range(n)]

def build_novel(spec, seed, tag):
    fn = spec["fn"]
    r1 = random.Random(f"nov|tr|{spec['id']}|{seed}|{tag}")
    r2 = random.Random(f"nov|te|{spec['id']}|{seed}|{tag}")
    r3 = random.Random(f"nov|HI|{spec['id']}|{seed + 77771}|{tag}")
    tr = _gen(r1, 6); te = _gen(r2, 6); hi = _gen(r3, 8)
    adv = [[0, 0, 0, 0], [1, 2, 3, 4, 5, 6], [6, 5, 4, 3, 2, 1],
           [2, 2, 2, 3, 3, 1, 1, 1], [-9, 9, -9, 9], [0, 1, 4, 9, 16], [7] * 9,
           [-1, 3, -5, 7, -9, 11]]
    return {"task_id": spec["id"], "domain": "novel_class", "tier": 3, "out_type": "int",
            "train": [(x, fn(x)) for x in tr],
            "adv": [(x, fn(x)) for x in adv],
            "test": [(x, fn(x)) for x in te],
            "hidden_eval": [(x, fn(x)) for x in hi]}
