"""RSI-PRIM-30 task families.

All generators are deterministic functions of (tag, seed).  Hidden evaluation
uses a length shift (5..22 vs visible 3..16) exactly as PRIM-29 did.  Ground
truth stays in this module and is never passed to a discovery engine.
"""
from __future__ import annotations

import random

from cain.meta_evo_v10.prim30_core import BASE, PRIMITIVES, build_task

PAIRS_TRAIN = [("len", "range"), ("sum", "len"), ("sum_sq", "range"), ("max", "min")]
PAIRS_HELDOUT = [("sum", "range"), ("min", "len"), ("max", "range"), ("sum_sq", "min")]
PAIRS_ALT = [("len", "max"), ("sum", "range"), ("sum_sq", "min"), ("max", "range")]


def _b(n):
    return BASE[n]


def _pair(a, b):
    return lambda x: _b(a)(x) * _b(b)(x)


def _sq_pair(a, b):
    return lambda x: (_b(a)(x) * _b(b)(x)) ** 2


# ---------------------------------------------------------------------------
# Objective B: schema families (ground truth)
# ---------------------------------------------------------------------------

SCHEMA_FAMILIES = {}


def _params(rel, pairs, **kw):
    out = []
    for a, b in pairs:
        d = {"a": a, "b": b}
        d.update(kw)
        out.append(d)
    return out


SCHEMA_FAMILIES["SELF_DIAG"] = {
    "relation": "SELF_DIAG", "known": True,
    "train": _params("SELF_DIAG", PAIRS_TRAIN),
    "heldout": _params("SELF_DIAG", PAIRS_HELDOUT),
}
SCHEMA_FAMILIES["FIXED_FACTOR"] = {
    "relation": "FIXED_FACTOR", "known": True,
    "train": _params("FIXED_FACTOR", PAIRS_TRAIN, u="sum_sq"),
    "heldout": _params("FIXED_FACTOR", PAIRS_ALT, u="sum_sq"),
}
SCHEMA_FAMILIES["AFFINE_SQ"] = {
    "relation": "AFFINE_SQ", "known": False,
    "train": _params("AFFINE_SQ", PAIRS_TRAIN),
    "heldout": _params("AFFINE_SQ", PAIRS_HELDOUT),
}
SCHEMA_FAMILIES["SQ_PLUS_U2"] = {
    "relation": "SQ_PLUS_U2", "known": False,
    "train": [{"a": a, "b": b, "u": u} for (a, b), u in zip(
        PAIRS_TRAIN, ["sum", "max", "min", "range"])],
    "heldout": [{"a": a, "b": b, "u": u} for (a, b), u in zip(
        PAIRS_HELDOUT, ["max", "sum", "range", "len"])],
}
SCHEMA_FAMILIES["NESTED"] = {
    "relation": "NESTED", "known": False,
    "train": [{"a": a, "b": b, "u": u} for (a, b), u in zip(
        PAIRS_TRAIN, ["sum", "max", "range", "len"])],
    "heldout": [{"a": a, "b": b, "u": u} for (a, b), u in zip(
        PAIRS_HELDOUT, ["min", "range", "sum", "max"])],
}
SCHEMA_FAMILIES["SQUARE_OF_SUM"] = {
    "relation": "SQUARE_OF_SUM", "known": False,
    "train": _params("SQUARE_OF_SUM", PAIRS_TRAIN),
    "heldout": _params("SQUARE_OF_SUM", PAIRS_HELDOUT),
}
SCHEMA_FAMILIES["SQ_PLUS_C"] = {
    "relation": "SQ_PLUS_C", "known": False,
    "train": _params("SQ_PLUS_C", PAIRS_TRAIN, c=7),
    "heldout": _params("SQ_PLUS_C", PAIRS_HELDOUT, c=7),
}
SCHEMA_FAMILIES["AFFINE_SQ_LIN"] = {
    "relation": "AFFINE_SQ_LIN", "known": False,
    "train": [{"a": a, "b": b, "u": u, "c1": 2, "c2": -3} for (a, b), u in zip(
        PAIRS_TRAIN, ["sum", "max", "min", "range"])],
    "heldout": [{"a": a, "b": b, "u": u, "c1": 2, "c2": -3} for (a, b), u in zip(
        PAIRS_HELDOUT, ["max", "len", "sum", "range"])],
}
SCHEMA_FAMILIES["SQ_MINUS_U2"] = {
    "relation": "SQ_MINUS_U2", "known": False,
    "train": [{"a": a, "b": b, "u": u} for (a, b), u in zip(
        PAIRS_TRAIN, ["min", "range", "len", "sum"])],
    "heldout": [{"a": a, "b": b, "u": u} for (a, b), u in zip(
        PAIRS_HELDOUT, ["sum", "len", "min", "range"])],
}
SCHEMA_FAMILIES["PROD_PLUS_LIN"] = {
    "relation": "PROD_PLUS_LIN", "known": False,
    "train": [{"a": a, "b": b, "u": u, "w": w, "c": 3} for (a, b), u, w in zip(
        PAIRS_TRAIN, ["sum", "max", "min", "range"],
        ["len", "sum", "max", "min"])],
    "heldout": [{"a": a, "b": b, "u": u, "w": w, "c": 3} for (a, b), u, w in zip(
        PAIRS_HELDOUT, ["max", "len", "sum", "range"],
        ["min", "max", "len", "sum"])],
}


def schema_fn(rel, p):
    a, b = p["a"], p["b"]
    T = _pair(a, b)
    if rel == "SELF_DIAG":
        return lambda x: T(x) ** 2
    if rel == "FIXED_FACTOR":
        u = p["u"]
        return lambda x: _b(u)(x) * T(x)
    if rel == "AFFINE_SQ":
        return lambda x: T(x) ** 2 + T(x)
    if rel == "SQ_PLUS_U2":
        u = p["u"]
        return lambda x: T(x) ** 2 + _b(u)(x) ** 2
    if rel == "NESTED":
        u = p["u"]
        return lambda x: T(x) ** 2 * _b(u)(x)
    if rel == "SQUARE_OF_SUM":
        return lambda x: (_b(a)(x) + _b(b)(x)) ** 2
    if rel == "SQ_PLUS_C":
        c = p["c"]
        return lambda x: T(x) ** 2 + c
    if rel == "AFFINE_SQ_LIN":
        u, c1, c2 = p["u"], p["c1"], p["c2"]
        return lambda x: c1 * T(x) ** 2 + c2 * _b(u)(x)
    if rel == "SQ_MINUS_U2":
        u = p["u"]
        return lambda x: T(x) ** 2 - _b(u)(x) ** 2
    if rel == "PROD_PLUS_LIN":
        u, w, c = p["u"], p["w"], p["c"]
        return lambda x: T(x) * _b(u)(x) + c * _b(w)(x)
    raise ValueError(rel)


def schema_tasks(family, split, seed, n_train=12, n_test=12, n_hidden=16):
    spec = SCHEMA_FAMILIES[family]
    params = spec[split]
    out = []
    for i, p in enumerate(params):
        tag = f"{family}|{split}|{i}"
        out.append(build_task(schema_fn(spec["relation"], p), seed,
                              tag, n_train, n_test, n_hidden))
    return out


# ---------------------------------------------------------------------------
# Objective A: residual families
# ---------------------------------------------------------------------------

RESIDUAL_FAMILIES = {
    "EXACT": {"B": 0, "models": ("exact",), "truth_relation": "exact"},
    "DENSE_CONST": {"B": 12, "models": ("exact", "const"), "truth_relation": "const"},
    "DENSE_LINEAR": {"B": 512, "models": ("exact", "const", "linear"), "truth_relation": "linear"},
    "SPARSE_CORRUPT": {"B": 12, "models": ("exact", "sparse"), "truth_relation": "sparse"},
    "DENSE_UNMODELLED": {"B": 512, "models": ("exact", "const", "linear", "sparse"),
                         "truth_relation": "unmodelled"},
}

RESIDUAL_PARAMS = [
    {"a": "len", "b": "range", "u": "sum", "c": 7},
    {"a": "sum", "b": "len", "u": "max", "c": -5},
    {"a": "sum_sq", "b": "range", "u": "len", "c": 3},
    {"a": "max", "b": "min", "u": "range", "c": 11},
]


def residual_fn(kind, p):
    a, b = p["a"], p["b"]
    T = _pair(a, b)
    if kind == "EXACT":
        return T
    if kind == "DENSE_CONST":
        c = p["c"]
        return lambda x: T(x) + c
    if kind == "DENSE_LINEAR":
        c, u = p["c"], p["u"]
        return lambda x: T(x) + c * _b(u)(x)
    if kind == "SPARSE_CORRUPT":
        return T  # corruption applied to labels, not the function
    if kind == "DENSE_UNMODELLED":
        # dense residual that is a product of two base features, outside the
        # declared const/linear-in-one-feature/sparse residual grammar
        return lambda x: T(x) + _b("max")(x) * _b("max")(x) + 7
    raise ValueError(kind)


def residual_tasks(kind, seed, params=None, n_train=12, n_test=12, n_hidden=16,
                   n_corrupt=2, B=12):
    params = params or RESIDUAL_PARAMS
    out = []
    for i, p in enumerate(params):
        tag = f"{kind}|{i}"
        t = build_task(residual_fn(kind, p), seed, tag, n_train, n_test, n_hidden)
        if kind == "SPARSE_CORRUPT":
            rng = random.Random(f"corrupt|{kind}|{i}|{seed}")
            vis = t["train"] + t["test"]
            idxs = rng.sample(range(len(vis)), n_corrupt)
            for j in idxs:
                x, y = vis[j]
                off = rng.choice([v for v in range(-B, B + 1) if v])
                vis[j] = (x, y + off)
            t["train"] = vis[:len(t["train"])]
            t["test"] = vis[len(t["train"]):]
        out.append(t)
    return out


def residual_truth(p):
    return p


# ---------------------------------------------------------------------------
# Objective E: recursive composition families
# ---------------------------------------------------------------------------

DEPTH_PAIRS = [
    ("len", "range"), ("sum", "len"), ("sum_sq", "range"), ("max", "min"),
    ("len", "max"), ("sum", "range"), ("sum_sq", "min"), ("max", "range"),
]
DEPTH_US = ["sum", "max", "range", "len", "min", "sum_sq"]


def depth_target(level, p):
    """level 2 = (a*b)^2; 3 = P2*u; 4 = P3*v; 5 = P4*w."""
    a, b = p["a"], p["b"]
    base = _sq_pair(a, b)
    if level == 2:
        return base
    if level == 3:
        u = p["u"]
        return lambda x: base(x) * _b(u)(x)
    if level == 4:
        u, v = p["u"], p["v"]
        return lambda x: base(x) * _b(u)(x) * _b(v)(x)
    if level == 5:
        u, v, w = p["u"], p["v"], p["w"]
        return lambda x: base(x) * _b(u)(x) * _b(v)(x) * _b(w)(x)
    raise ValueError(level)


def depth_tasks(level, split, seed, n=4, n_train=12, n_test=12, n_hidden=16):
    pairs = DEPTH_PAIRS[:n]
    out = []
    for i in range(n):
        a, b = pairs[i]
        p = {"a": a, "b": b}
        if level >= 3:
            p["u"] = DEPTH_US[i % len(DEPTH_US)]
        if level >= 4:
            p["v"] = DEPTH_US[(i + 2) % len(DEPTH_US)]
        if level >= 5:
            p["w"] = DEPTH_US[(i + 4) % len(DEPTH_US)]
        tag = f"D{level}|{split}|{i}"
        out.append(build_task(depth_target(level, p), seed, tag, n_train, n_test, n_hidden))
    return out


def depth_heldout_tasks(level, seed, n=4, new_pairs=False, n_train=12, n_test=12,
                        n_hidden=16):
    pairs = [("sum", "max"), ("min", "range"), ("sum_sq", "len"), ("max", "sum_sq")] \
        if new_pairs else DEPTH_PAIRS[:n]
    out = []
    for i in range(n):
        a, b = pairs[i]
        p = {"a": a, "b": b}
        if level >= 3:
            p["u"] = DEPTH_US[(i + 1) % len(DEPTH_US)]
        if level >= 4:
            p["v"] = DEPTH_US[(i + 3) % len(DEPTH_US)]
        if level >= 5:
            p["w"] = DEPTH_US[(i + 4) % len(DEPTH_US)]
        tag = f"D{level}|heldout_new{int(new_pairs)}|{i}"
        out.append(build_task(depth_target(level, p), seed, tag, n_train, n_test, n_hidden))
    return out


def mixed_depth_tasks(seed, n=4, n_train=12, n_test=12, n_hidden=16):
    out = []
    for i in range(n):
        a, b = DEPTH_PAIRS[i]
        u = DEPTH_US[i % len(DEPTH_US)]
        c = [7, -5, 3, 11][i]
        fn = (lambda x, a=a, b=b, u=u, c=c:
              (_b(a)(x) * _b(b)(x)) ** 2 * _b(u)(x) + c)
        out.append(build_task(fn, seed, f"MIX|{i}", n_train, n_test, n_hidden))
    return out


# ---------------------------------------------------------------------------
# Objective F: primitive gap families
# ---------------------------------------------------------------------------

PRIMITIVE_GAPS = {
    "prefix_max_sum": (lambda x: PRIMITIVES["prefix_max_sum"](x), "stateful_fold"),
    "positive_sum": (lambda x: PRIMITIVES["positive_sum"](x), "conditional_aggregate"),
    "max_run_positive": (lambda x: PRIMITIVES["max_run_positive"](x), "run_state"),
    "lis_length": (lambda x: PRIMITIVES["lis_length"](x), "bounded_dp"),
    "prefix_max_sum_x_len": (lambda x: PRIMITIVES["prefix_max_sum"](x) * _b("len")(x),
                             "compositional"),
    "positive_sum_x_range": (lambda x: PRIMITIVES["positive_sum"](x) * _b("range")(x),
                             "compositional"),
    "max_run_x_len": (lambda x: PRIMITIVES["max_run_positive"](x) * _b("len")(x),
                      "compositional"),
}


def primitive_gap_tasks(seed, names=None, n_train=12, n_test=12, n_hidden=16):
    names = names or list(PRIMITIVE_GAPS)
    out = []
    for nm in names:
        fn, _cls = PRIMITIVE_GAPS[nm]
        out.append(build_task(fn, seed, f"P|{nm}", n_train, n_test, n_hidden))
    return out


def primitive_adversarial_tasks(seed):
    """Hand-built edge cases for termination and order-sensitivity checks."""
    cases = {
        "empty": [],
        "all_negative": [-1, -2, -3, -4],
        "all_zero": [0, 0, 0, 0],
        "alternating": [1, -1, 1, -1, 1],
        "constant": [5, 5, 5, 5, 5],
    }
    return cases


def primitive_op(op, x):
    return PRIMITIVES[op](x)


# ---------------------------------------------------------------------------
# Objective G: cross-lineage families
# ---------------------------------------------------------------------------

LINEAGES = {
    "L1_SQUARE": {
        "train_pairs": [("len", "range"), ("sum", "len"), ("sum_sq", "range")],
        "kind": "square",
    },
    "L2_SHARED": {
        "train_pairs": [("len", "range"), ("sum", "max"), ("min", "range")],
        "kind": "shared_sum_sq",
    },
    "L3_CUBIC": {
        "train_pairs": [("len", "range", "sum"), ("sum", "max", "len"),
                        ("sum_sq", "min", "range")],
        "kind": "cubic",
    },
    "L4_MIXED": {
        "train_pairs": [("len", "max"), ("sum", "range"), ("sum_sq", "min")],
        "kind": "shared_sum_sq",
    },
}


def lineage_fn(kind, p):
    if kind == "square":
        a, b = p
        return _sq_pair(a, b)
    if kind == "shared_sum_sq":
        a, b = p
        return lambda x: _b("sum_sq")(x) * _b(a)(x) * _b(b)(x)
    if kind == "cubic":
        a, b, c = p
        return lambda x: _b(a)(x) * _b(b)(x) * _b(c)(x)
    raise ValueError(kind)


def lineage_tasks(name, seed, n_train=12, n_test=12, n_hidden=16):
    spec = LINEAGES[name]
    out = []
    for i, p in enumerate(spec["train_pairs"]):
        out.append(build_task(lineage_fn(spec["kind"], p), seed,
                              f"{name}|{i}", n_train, n_test, n_hidden))
    return out


TRANSFER_TARGETS = {
    "T_SQUARE_D3": {
        "level": 3, "a": "len", "b": "range", "u": "sum",
        "needs": "L1_SQUARE",
        "fn": lambda x: (_b("len")(x) * _b("range")(x)) ** 2 * _b("sum")(x),
    },
    "T_SHARED_D3": {
        "level": 3, "a": "max", "b": "range", "u": "sum",
        "needs": "L2_SHARED",
        "fn": lambda x: _b("sum_sq")(x) * _b("max")(x) * _b("range")(x) * _b("sum")(x) * _b("len")(x),
    },
    "T_UNRELATED": {
        "level": 2, "a": "sum", "b": "min", "u": None,
        "needs": None,
        "fn": lambda x: _b("sum")(x) * _b("min")(x),
    },
}


def transfer_tasks(target, seed, n_train=12, n_test=12, n_hidden=16):
    spec = TRANSFER_TARGETS[target]
    return build_task(spec["fn"], seed, f"XFER|{target}", n_train, n_test, n_hidden)


# ---------------------------------------------------------------------------
# Objective I: string domain (method-transfer probe)
# ---------------------------------------------------------------------------

STR_BASE = {
    "len": lambda s: len(s),
    "count_a": lambda s: s.count("a"),
    "count_b": lambda s: s.count("b"),
    "count_c": lambda s: s.count("c"),
    "distinct": lambda s: len(set(s)),
    "max_run": lambda s: max((len(r) for r in _runs(s)), default=0),
}


def _runs(s):
    if not s:
        return []
    out = [s[0]]
    for ch in s[1:]:
        if out[-1] and out[-1][0] == ch:
            out[-1] += ch
        else:
            out.append(ch)
    return out


STR_BASE_NAMES = sorted(STR_BASE)


def _str_candidates():
    out = []
    for n in STR_BASE_NAMES:
        out.append((n, STR_BASE[n]))
        out.append((f"{n}*{n}", lambda s, _f=STR_BASE[n]: _f(s) * _f(s)))
    for i in range(len(STR_BASE_NAMES)):
        for j in range(i + 1, len(STR_BASE_NAMES)):
            a, b = STR_BASE_NAMES[i], STR_BASE_NAMES[j]
            out.append((f"{a}*{b}", lambda s, _a=STR_BASE[a], _b=STR_BASE[b]: _a(s) * _b(s)))
    for i in range(len(STR_BASE_NAMES)):
        for j in range(len(STR_BASE_NAMES)):
            if i == j:
                continue
            a, b = STR_BASE_NAMES[i], STR_BASE_NAMES[j]
            out.append((f"{a}//{b}",
                        lambda s, _a=STR_BASE[a], _b=STR_BASE[b]:
                        (int(_a(s)) // int(_b(s))) if _b(s) else 0))
    return out


def build_str_basis():
    seen = set()
    out = []
    for name, fn in _str_candidates():
        from cain.meta_evo_v10.prim30_core import atomic_factors, canonical_name
        k = atomic_factors(name)
        if k not in seen:
            seen.add(k)
            out.append((canonical_name(k), k, fn))
    return out


def gen_strings(rng, n, lo=3, hi=16):
    return ["".join(rng.choice("abc") for _ in range(rng.randint(lo, hi))) for _ in range(n)]


def build_str_task(fn, seed, tag, n_train=12, n_test=12, n_hidden=16):
    rng = random.Random(f"prim30str|{tag}|{seed}")
    tr = gen_strings(rng, n_train, 3, 16)
    te = gen_strings(rng, n_test, 3, 16)
    hi = gen_strings(rng, n_hidden, 4, 20)
    return {"tag": tag, "seed": seed,
            "train": [(s, fn(s)) for s in tr],
            "test": [(s, fn(s)) for s in te],
            "hidden_eval": [(s, fn(s)) for s in hi]}


STR_FAMILIES = {
    "ST1_monomial": lambda s: STR_BASE["len"](s) * STR_BASE["max_run"](s),
    "ST2_additive": lambda s: STR_BASE["count_a"](s) ** 2 + STR_BASE["count_b"](s),
    "ST3_square": lambda s: (STR_BASE["distinct"](s) * STR_BASE["len"](s)) ** 2,
    "ST4_residual": lambda s: (STR_BASE["len"](s) * STR_BASE["distinct"](s)) ** 2
                              + 7 * STR_BASE["count_c"](s),
}


def string_tasks(seed, n_train=12, n_test=12, n_hidden=16):
    return {nm: build_str_task(fn, seed, nm, n_train, n_test, n_hidden)
            for nm, fn in STR_FAMILIES.items()}


RESIDUAL_PARAMS_HELDOUT = [
    {"a": "sum", "b": "range", "u": "max", "c": 9},
    {"a": "min", "b": "len", "u": "sum", "c": -7},
    {"a": "max", "b": "range", "u": "min", "c": 5},
    {"a": "sum", "b": "sum_sq", "u": "len", "c": -11},
]
