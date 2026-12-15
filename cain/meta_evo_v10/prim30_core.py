"""RSI-PRIM-30 core: declared basis, canonical algebra, honest operation accounting,
task construction, serializable programs, and statistics.

This module is deliberately dependency-free (Python standard library only) so the
offline verifier and the external reproduction kit can re-implement the same
semantics without importing the CAIN engine.

Status line is fixed for this lineage:
    AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED
"""
from __future__ import annotations

import hashlib
import json
import math
import random
from collections import Counter

STATUS = "AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"
STUDY_ID = "RSI-PRIM-30-OPEN-INVENTION-AND-THIRD-ORDER-SELF-EVOLUTION"

# ---------------------------------------------------------------------------
# 1. Declared base features (identical semantics to PRIM-29 for comparability)
# ---------------------------------------------------------------------------

BASE = {
    "sum": lambda x: sum(x),
    "len": lambda x: len(x),
    "sum_sq": lambda x: sum(v * v for v in x),
    "max": lambda x: max(x) if x else 0,
    "min": lambda x: min(x) if x else 0,
    "range": lambda x: (max(x) - min(x)) if x else 0,
}
BASE_NAMES = sorted(BASE)


def _div(a, b):
    return int(a) // int(b) if b else 0


def raw_candidates():
    """The 57 declared depth-1 candidates used by PRIM-28/29."""
    out = []
    for n in BASE_NAMES:
        out.append((n, BASE[n]))
        out.append((f"{n}*{n}", lambda x, _f=BASE[n]: _f(x) * _f(x)))
    for i in range(len(BASE_NAMES)):
        for j in range(i + 1, len(BASE_NAMES)):
            a, b = BASE_NAMES[i], BASE_NAMES[j]
            out.append((f"{a}*{b}", lambda x, _a=BASE[a], _b=BASE[b]: _a(x) * _b(x)))
    for i in range(len(BASE_NAMES)):
        for j in range(len(BASE_NAMES)):
            if i == j:
                continue
            a, b = BASE_NAMES[i], BASE_NAMES[j]
            out.append((f"{a}//{b}", lambda x, _a=BASE[a], _b=BASE[b]: _div(_a(x), _b(x))))
    return out


# ---------------------------------------------------------------------------
# 2. Canonical factor-multiset algebra
# ---------------------------------------------------------------------------

def atomic_factors(name: str) -> tuple[str, ...]:
    """Sorted multiset of multiplicative factors; guarded ratios stay atomic."""
    raw = [p.strip() for p in name.split("*") if p.strip()]
    norm = [f"({p})" if "//" in p and not (p.startswith("(") and p.endswith(")")) else p
            for p in raw]
    return tuple(sorted(norm))


def canonical_name(factors) -> str:
    return "*".join(sorted(factors))


def combine_factors(n1: str, n2: str) -> tuple[str, ...]:
    return tuple(sorted(atomic_factors(n1) + atomic_factors(n2)))


def build_basis(extra: list[tuple[str, object]] | None = None):
    """Deduplicated declared basis C0, optionally extended by an invented library."""
    seen = set()
    out = []
    for name, fn in raw_candidates():
        key = atomic_factors(name)
        if key not in seen:
            seen.add(key)
            out.append((canonical_name(key), key, fn))
    for name, fn in (extra or []):
        key = atomic_factors(name)
        if key not in seen:
            seen.add(key)
            out.append((canonical_name(key), key, fn))
    return out


# ---------------------------------------------------------------------------
# 3. Honest operation accounting
# ---------------------------------------------------------------------------

class Ops:
    """Algorithmic operation proxy.

    Every candidate evaluation, arithmetic op, comparison, index build/lookup,
    residual check, verification check and cache access is charged one unit.
    This is not a CPU-instruction count and not wall time; both are reported
    separately.  The point is a frozen, identical proxy across arms.
    """

    __slots__ = ("n", "cap", "exceeded")

    def __init__(self, cap: int = 5_000_000):
        self.n = 0
        self.cap = cap
        self.exceeded = False

    def add(self, k: int = 1):
        self.n += k
        if self.n > self.cap:
            self.exceeded = True
        return self.n

    def can(self, k: int = 1) -> bool:
        return not self.exceeded and self.n + k <= self.cap


class Ctx:
    """Evaluation context with optional (charged) anchor cache."""

    __slots__ = ("ops", "cache", "use_cache")

    def __init__(self, cap: int = 5_000_000, use_cache: bool = False):
        self.ops = Ops(cap)
        self.cache = {}
        self.use_cache = use_cache

    def ev(self, name: str, fn, x, charge: int = 1):
        key = None
        if self.use_cache:
            key = (name, tuple(x))
            if key in self.cache:
                self.ops.add(charge)
                return self.cache[key]
        self.ops.add(charge)
        v = fn(x)
        if key is not None:
            self.cache[key] = v
        return v


# ---------------------------------------------------------------------------
# 4. Task construction
# ---------------------------------------------------------------------------

def gen_lists(rng: random.Random, n: int, lo: int = 3, hi: int = 16,
              vlo: int = -9, vhi: int = 9):
    return [[rng.randint(vlo, vhi) for _ in range(rng.randint(lo, hi))] for _ in range(n)]


def build_task(fn, seed: int, tag: str, n_train: int = 12, n_test: int = 12,
               n_hidden: int = 16, value_range=(-9, 9)) -> dict:
    rng = random.Random(f"prim30|{tag}|{seed}")
    tr = gen_lists(rng, n_train, 3, 16, *value_range)
    te = gen_lists(rng, n_test, 3, 16, *value_range)
    hi = gen_lists(rng, n_hidden, 5, 22, *value_range)
    return {
        "tag": tag,
        "seed": seed,
        "train": [(x, fn(x)) for x in tr],
        "test": [(x, fn(x)) for x in te],
        "hidden_eval": [(x, fn(x)) for x in hi],
    }


def strip_hidden(task: dict) -> dict:
    """Strict isolation boundary: discovery never receives hidden_eval."""
    return {"tag": task["tag"], "seed": task["seed"],
            "train": task["train"], "test": task["test"]}


def visible_pairs(task: dict):
    return task["train"] + task["test"]


# ---------------------------------------------------------------------------
# 5. Serializable program semantics
# ---------------------------------------------------------------------------

def eval_factor_tok(tok: str, x, base=None):
    base = base or BASE
    t = tok.strip()
    if t.startswith("(") and t.endswith(")"):
        t = t[1:-1].strip()
    if "//" in t:
        a, b = t.split("//", 1)
        va, vb = base[a.strip()](x), base[b.strip()](x)
        return int(va) // int(vb) if vb else 0
    return base[t](x)


def eval_expr(expr: str, x, base=None):
    prod = 1
    for tok in expr.split("*"):
        tok = tok.strip()
        if tok:
            prod *= eval_factor_tok(tok, x, base)
    return prod


def eval_program(prog: dict, x, base=None):
    """Evaluate a serialized PRIM-30 program. Mirrored by the offline verifier."""
    kind = prog.get("kind", "monomial")
    base = base or BASE
    if kind == "monomial":
        return eval_expr(prog["expr"], x, base)
    if kind == "linear":
        return int(sum(int(c) * eval_expr(e, x, base) for e, c in prog["terms"]))
    if kind == "residual":
        bv = eval_expr(prog["f"], x, base) * eval_expr(prog["g"], x, base)
        m = prog["residual"]
        model = m["model"]
        if model == "exact":
            return bv
        if model == "const":
            return bv + int(m["c"])
        if model == "linear":
            return bv + int(m["c"]) * eval_expr(m["u"], x, base)
        if model == "sparse":
            return bv  # sparse corruption is a training-label artefact, not a predictor
        raise ValueError(f"unknown residual model {model}")
    if kind == "schema":
        schema = prog["schema"]
        T = eval_expr(prog["T"], x, base) if "T" in prog else 0
        if schema == "SELF_DIAG":
            return T * T
        if schema == "FIXED_FACTOR":
            return eval_expr(prog["u"], x, base) * T
        if schema == "AFFINE_SQ":
            return T * T + T
        if schema == "SQ_PLUS_U2":
            u = eval_expr(prog["u"], x, base)
            return T * T + u * u
        if schema == "NESTED":
            return T * T * eval_expr(prog["u"], x, base)
        if schema == "SQ_PLUS_C":
            return T * T + int(prog["c"])
        if schema == "AFFINE_SQ_LIN":
            return int(prog["c1"]) * T * T + int(prog["c2"]) * eval_expr(prog["u"], x, base)
        if schema == "SQUARE_OF_SUM":
            return (eval_expr(prog["f"], x, base) + eval_expr(prog["g"], x, base)) ** 2
        if schema == "SQ_MINUS_U2":
            u = eval_expr(prog["u"], x, base)
            return T * T - u * u
        if schema == "PROD_PLUS_LIN":
            return T * eval_expr(prog["u"], x, base) + int(prog["c"]) * eval_expr(prog["w"], x, base)
        if schema == "PAIR_PRODUCT":
            return T * eval_expr(prog["h"], x, base)
        raise ValueError(f"unknown schema {schema}")
    if kind == "primitive":
        op = prog["op"]
        v = PRIMITIVES[op](x)
        for e in prog.get("terms", []):
            v *= eval_expr(e, x, base)
        return v
    if kind == "compose":
        op = prog["op"]
        v = eval_program(prog["inner"], x, base)
        if op == "AFF":
            return v * v + v
        if op == "SQ":
            return v * v
        if op == "ADD":
            return v + eval_expr(prog["u"], x, base)
        if op == "MUL":
            return v * eval_expr(prog["u"], x, base)
        if op == "NEST2":
            return v * v * eval_expr(prog["u"], x, base)
        if op == "AFF_LIN":
            return int(prog["c1"]) * v * v + int(prog["c2"]) * eval_expr(prog["u"], x, base)
        raise ValueError(f"unknown compose op {op}")
    raise ValueError(f"unknown program kind {kind}")


def program_matches(prog: dict, pairs, tol: int = 0, base=None) -> bool:
    try:
        for x, y in pairs:
            if abs(eval_program(prog, x, base) - y) > tol:
                return False
        return True
    except Exception:
        return False


# ---------------------------------------------------------------------------
# 6. Novel primitive semantics (Objective H). Declared primitive grammar.
# ---------------------------------------------------------------------------

def prefix_max_sum(x):
    s = 0
    best = None
    for v in x:
        s += v
        if best is None or s > best:
            best = s
    return best if best is not None else 0


def prefix_min_sum(x):
    s = 0
    best = None
    for v in x:
        s += v
        if best is None or s < best:
            best = s
    return best if best is not None else 0


def positive_sum(x):
    return sum(v for v in x if v > 0)


def negative_sum(x):
    return sum(v for v in x if v < 0)


def even_sum(x):
    return sum(v for v in x if v % 2 == 0)


def max_run_positive(x):
    best = cur = 0
    for v in x:
        if v > 0:
            cur += 1
            best = max(best, cur)
        else:
            cur = 0
    return best


def lis_length(x):
    """Longest strictly increasing subsequence length (bounded DP primitive)."""
    import bisect
    tails = []
    for v in x:
        i = bisect.bisect_left(tails, v)
        if i == len(tails):
            tails.append(v)
        else:
            tails[i] = v
    return len(tails)


PRIMITIVES = {
    "prefix_max_sum": prefix_max_sum,
    "prefix_min_sum": prefix_min_sum,
    "positive_sum": positive_sum,
    "negative_sum": negative_sum,
    "even_sum": even_sum,
    "max_run_positive": max_run_positive,
    "lis_length": lis_length,
}

# Declared primitive grammar metadata used by the inventor (not by the solver).
PRIMITIVE_GRAMMAR = [
    {"op": "prefix_max_sum", "class": "stateful_fold", "cost": "O(n)", "params": 0},
    {"op": "prefix_min_sum", "class": "stateful_fold", "cost": "O(n)", "params": 0},
    {"op": "positive_sum", "class": "conditional_aggregate", "cost": "O(n)", "params": 0},
    {"op": "negative_sum", "class": "conditional_aggregate", "cost": "O(n)", "params": 0},
    {"op": "even_sum", "class": "conditional_aggregate", "cost": "O(n)", "params": 0},
    {"op": "max_run_positive", "class": "run_state", "cost": "O(n)", "params": 0},
    {"op": "lis_length", "class": "bounded_dp", "cost": "O(n log n)", "params": 0},
]


# ---------------------------------------------------------------------------
# 7. Statistics
# ---------------------------------------------------------------------------

def wilson(k: int, n: int, z: float = 1.959963984540054):
    if n == 0:
        return [0.0, 1.0]
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return [max(0.0, (c - h) / d), min(1.0, (c + h) / d)]


def cp_upper(k: int, n: int, alpha: float = 0.05) -> float:
    if n == 0 or k == n:
        return 1.0
    lo, hi = k / n, 1.0
    for _ in range(200):
        mid = (lo + hi) / 2
        cdf = 0.0
        for i in range(k + 1):
            cdf += math.exp(math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1)
                            + i * math.log(mid) + (n - i) * math.log(1 - mid))
        if cdf > alpha:
            lo = mid
        else:
            hi = mid
    return hi


def sign_test(wins: int, losses: int):
    """Exact two-sided paired sign test."""
    n = wins + losses
    if n == 0:
        return 1.0
    k = min(wins, losses)
    p = 2.0 * sum(math.comb(n, i) for i in range(k + 1)) / (2 ** n)
    return min(1.0, p)


def holm(pvals: dict[str, float]) -> dict[str, float]:
    items = sorted(pvals.items(), key=lambda kv: kv[1])
    m = len(items)
    out = {}
    prev = 0.0
    for i, (k, p) in enumerate(items):
        adj = min(1.0, max(prev, (m - i) * p))
        out[k] = adj
        prev = adj
    return out


def sha256_text(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


def sha256_file(p) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()
