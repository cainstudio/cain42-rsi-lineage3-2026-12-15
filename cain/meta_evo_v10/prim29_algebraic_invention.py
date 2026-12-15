"""RSI-PRIM-29 — Algebraic Quotient-Guided Primitive Invention, Schema Lifting,
Compositional Transfer, and Depth-3 Recursive Compounding across Two Independent Lineages.

Motivation (direct successor to RSI-PRIM-28, commit 559b77f98):
  PRIM-28 achieved the first capability breakthrough in the PRIM line (0.000 -> 1.000 on
  depth-2 composable tasks), but exposed four decisive scientific limitations:
    1. Redundancy & brute force: exhaustive O(|C|^2) pair scan cost 119,016 ops and emitted
       6 redundant terms for 3 distinct concepts (commutations reported separately).
    2. Untested transfer boundary: PRIM-28 tested invented terms ONLY on the exact generator
       families they were discovered on, leaving open whether invention is reusable primitive
       discovery or per-family memorization.
    3. No structural generalization across factor substitutions (partial-factor unseen tasks).
    4. No multi-generation recursive compounding (depth-3 tasks unreachable by Gen-1 pairs).

Novel Mechanisms Introduced:
  1. CanonicalAlgebra: canonical sorted factor-multiset keys eliminating commutative duplicates.
  2. QuotientFactorizer (QUOTIENT_INVENT): O(|C| * m0) exact integer divisibility-quotient
     residual matching with wildcard inverted index (zero-safe), honest per-op accounting.
  3. ASTSchemaInducer (SCHEMA_GUIDED): automatic second-order structural pattern extraction
     from Gen-1 canonical ASTs (comparing SELF_DIAG Phi(t)=t*t vs FIXED_FACTOR(u) Phi_u(t)=u*t
     by support/branching-factor score), used as a prioritized front-end with automatic fallback
     to QuotientFactorizer when a new family breaks the induced schema.
  4. CompositionalLinearTransfer (ZERO_SHOT_LINEAR): exact arbitrary-precision integer 2-term
     Cramer solver over inherited basis C_1 = C_0 U P_1 (zero floating-point loss).
  5. RecursiveG2Compounder (RECURSIVE_G2): applies QuotientFactorizer over C_1 = C_0 U P_1 to
     discover 5-factor depth-3 primitives unreachable by any depth-2 pair over C_0.

Two Independent Lineages (testing lineage-specific schema induction & cross-lineage control):
  Lineage A (square-structured G1):    (len*range)^2, (sum*len)^2, (sum_sq*range)^2
                                       -> induces SELF_DIAG: Phi(t) = t * t
  Lineage B (shared-factor G1):        sum_sq*(len*range), sum_sq*(sum*max), sum_sq*(min*range)
                                       -> induces FIXED_FACTOR(sum_sq): Phi(t) = sum_sq * t

Six Protected Task Families per Lineage:
  T1  Same-family held-out replication (3 generators)
  T2  Zero-shot linear-shift transfer: a*P(x) + b*g(x) (3 unseen generators; NO new invention)
  T3  Unseen factor-substituted / partial-factor generators (4 unseen generators per lineage)
  T4  Schema-mismatch adversarial depth-2 generators (3 unseen generators breaking lineage schema)
  T5  Depth-3 recursive compounding: 5-factor monomials P(x)*h(x) (3 unseen generators per lineage)
  T6  Non-composable negative controls: parity_count, alt_product, alt_sum (3 generators)

Honest Compute Accounting:
  Every single candidate evaluation f(x), arithmetic/divisibility/comparison op, index lookup
  comparison, Cramer step, and visible verification check increments `ops` by +1.
  `hidden_eval` is strictly separated and NEVER passed to discovery or solver functions.
"""
from __future__ import annotations

import hashlib
import itertools
import json
import math
import pathlib
import random
import statistics as st
import sys
import time
from collections import Counter

REPO = pathlib.Path("/root/cain-studio-platform")
sys.path.insert(0, str(REPO))

from cain.meta_evo_v3.phase4_rsi_so2 import get_drand_beacon, tsr_stamp  # noqa: E402
from cain.meta_evo_v10.basis_invention import BASE, CANDS  # noqa: E402
from cain.meta_evo_v10.prereg_guard import (  # noqa: E402
    cp_upper,
    freeze,
    preflight_variance,
)

OUT = REPO / "CAIN42_RSI_PRIM29_ALGEBRAIC_TRANSFER_2026-12-13"
STATUS = "AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"
DEV_SEEDS = (41001, 41002, 41003)
N_TEST_SEEDS = 12
PROBE_K = 6


# ---------------------------------------------------------------------------
# 1. Canonical Factor-Multiset Algebra
# ---------------------------------------------------------------------------

def atomic_factors(name: str) -> tuple[str, ...]:
    """Canonical sorted multiset of multiplicative factors.

    Guarded integer ratios `a//b` are non-associative with `*` over Z, so each
    ratio token `(a//b)` is kept atomic while `*`-products flatten and sort.
    """
    raw = [p.strip() for p in name.split("*") if p.strip()]
    norm = [f"({p})" if "//" in p and not (p.startswith("(") and p.endswith(")")) else p
            for p in raw]
    return tuple(sorted(norm))


def canonical_name(factors: tuple[str, ...]) -> str:
    return "*".join(sorted(factors))


def combine_factors(n1: str, n2: str) -> tuple[str, ...]:
    return tuple(sorted(atomic_factors(n1) + atomic_factors(n2)))


def is_pure_monomial(factors: tuple[str, ...]) -> bool:
    return all("//" not in f for f in factors)


def build_base_basis() -> list[tuple[str, tuple[str, ...], object]]:
    """Return deduplicated declared basis C_0 from basis_invention.CANDS."""
    seen = set()
    out = []
    for name, fn in CANDS:
        key = atomic_factors(name)
        if key not in seen:
            seen.add(key)
            out.append((canonical_name(key), key, fn))
    return out


BASE_BASIS = build_base_basis()


# ---------------------------------------------------------------------------
# 2. Task Families for Two Independent Lineages (A: Square, B: Shared-Factor)
# ---------------------------------------------------------------------------

def _b(name: str):
    return BASE[name]


LINEAGES = {
    "A": {
        "description": "Square-structured G1 discovery -> induces SELF_DIAG Phi(t)=t*t",
        "expected_schema": "SELF_DIAG",
        "g1_train": [
            ("A_len_range_sq", lambda x: (_b("len")(x) * _b("range")(x)) ** 2),
            ("A_sum_len_sq", lambda x: (_b("sum")(x) * _b("len")(x)) ** 2),
            ("A_sumsq_range_sq", lambda x: (_b("sum_sq")(x) * _b("range")(x)) ** 2),
        ],
        "t2_linear": [
            ("A_lin_len_range_sq", lambda x: 3 * (_b("len")(x) * _b("range")(x)) ** 2 - 2 * _b("sum")(x)),
            ("A_lin_sum_len_sq", lambda x: 2 * (_b("sum")(x) * _b("len")(x)) ** 2 + 5 * _b("max")(x)),
            ("A_lin_sumsq_range_sq", lambda x: 4 * (_b("sum_sq")(x) * _b("range")(x)) ** 2 - 3 * _b("len")(x)),
        ],
        "t3_schema_transfer": [
            ("A_unseen_max_range_sq", lambda x: (_b("max")(x) * _b("range")(x)) ** 2),
            ("A_unseen_sum_range_sq", lambda x: (_b("sum")(x) * _b("range")(x)) ** 2),
            ("A_unseen_min_len_sq", lambda x: (_b("min")(x) * _b("len")(x)) ** 2),
            ("A_unseen_min_max_sq", lambda x: (_b("min")(x) * _b("max")(x)) ** 2),
        ],
        "t4_schema_mismatch": [
            ("A_mis_lr_sm", lambda x: (_b("len")(x) * _b("range")(x)) * (_b("sum")(x) * _b("max")(x))),
            ("A_mis_sl_mr", lambda x: (_b("sum")(x) * _b("len")(x)) * (_b("min")(x) * _b("range")(x))),
            ("A_mis_sql_mr", lambda x: (_b("sum_sq")(x) * _b("len")(x)) * (_b("max")(x) * _b("range")(x))),
        ],
        "t5_depth3": [
            ("A_d3_lrsq_sum", lambda x: ((_b("len")(x) * _b("range")(x)) ** 2) * _b("sum")(x)),
            ("A_d3_slsq_range", lambda x: ((_b("sum")(x) * _b("len")(x)) ** 2) * _b("range")(x)),
            ("A_d3_sqrsq_max", lambda x: ((_b("sum_sq")(x) * _b("range")(x)) ** 2) * _b("max")(x)),
        ],
    },
    "B": {
        "description": "Shared-factor G1 discovery -> induces FIXED_FACTOR(sum_sq) Phi(t)=sum_sq*t",
        "expected_schema": "FIXED_FACTOR:sum_sq",
        "g1_train": [
            ("B_sumsq_len_range", lambda x: _b("sum_sq")(x) * _b("len")(x) * _b("range")(x)),
            ("B_sumsq_sum_max", lambda x: _b("sum_sq")(x) * _b("sum")(x) * _b("max")(x)),
            ("B_sumsq_min_range", lambda x: _b("sum_sq")(x) * _b("min")(x) * _b("range")(x)),
        ],
        "t2_linear": [
            ("B_lin_sumsq_lr", lambda x: 3 * (_b("sum_sq")(x) * _b("len")(x) * _b("range")(x)) - 2 * _b("sum")(x)),
            ("B_lin_sumsq_sm", lambda x: 2 * (_b("sum_sq")(x) * _b("sum")(x) * _b("max")(x)) + 5 * _b("range")(x)),
            ("B_lin_sumsq_mr", lambda x: 4 * (_b("sum_sq")(x) * _b("min")(x) * _b("range")(x)) - 3 * _b("len")(x)),
        ],
        "t3_schema_transfer": [
            ("B_unseen_sumsq_max_range", lambda x: _b("sum_sq")(x) * _b("max")(x) * _b("range")(x)),
            ("B_unseen_sumsq_min_len", lambda x: _b("sum_sq")(x) * _b("min")(x) * _b("len")(x)),
            ("B_unseen_sumsq_sum_range", lambda x: _b("sum_sq")(x) * _b("sum")(x) * _b("range")(x)),
            ("B_unseen_sumsq_len_max", lambda x: _b("sum_sq")(x) * _b("len")(x) * _b("max")(x)),
        ],
        "t4_schema_mismatch": [
            ("B_mis_len_range_sq", lambda x: (_b("len")(x) * _b("range")(x)) ** 2),
            ("B_mis_sum_len_sq", lambda x: (_b("sum")(x) * _b("len")(x)) ** 2),
            ("B_mis_max_min_lr", lambda x: (_b("max")(x) * _b("min")(x)) * (_b("len")(x) * _b("range")(x))),
        ],
        "t5_depth3": [
            ("B_d3_sslr_sumsq2", lambda x: (_b("sum_sq")(x) * _b("len")(x) * _b("range")(x)) * (_b("sum")(x) ** 2)),
            ("B_d3_sssm_lensq", lambda x: (_b("sum_sq")(x) * _b("sum")(x) * _b("max")(x)) * (_b("len")(x) ** 2)),
            ("B_d3_ssmr_maxsq", lambda x: (_b("sum_sq")(x) * _b("min")(x) * _b("range")(x)) * (_b("max")(x) ** 2)),
        ],
    },
}

NON_COMPOSABLE = [
    ("nc_parity_count", lambda x: sum(1 for v in x if v % 2 != 0)),
    ("nc_alt_product", lambda x: (x[0] if x else 0) * (x[-1] if x else 0)),
    ("nc_alt_sum", lambda x: sum((v if i % 2 == 0 else -v) for i, v in enumerate(x))),
]


def build_task(fn, seed: int, tag: str) -> dict:
    rng = random.Random(f"prim29|{tag}|{seed}")

    def gen(n: int, lo: int = 3, hi: int = 18):
        return [[rng.randint(-9, 9) for _ in range(rng.randint(lo, hi))] for _ in range(n)]

    tr = gen(12, 3, 16)
    te = gen(12, 3, 16)
    # Hidden eval uses slightly shifted lengths (5..22) to catch length-overfit hacks
    hi = gen(16, 5, 22)
    return {
        "tag": tag,
        "seed": seed,
        "train": [(x, fn(x)) for x in tr],
        "test": [(x, fn(x)) for x in te],
        "hidden_eval": [(x, fn(x)) for x in hi],
    }


def strip_hidden(task: dict) -> dict:
    """Strict isolation boundary: solvers and inventors NEVER see hidden_eval."""
    return {"tag": task["tag"], "seed": task["seed"],
            "train": task["train"], "test": task["test"]}


def visible_pairs(task: dict) -> list[tuple[list[int], int]]:
    return task["train"] + task["test"]


def eval_hidden(fn, full_task: dict) -> bool:
    try:
        return all(fn(x) == y for x, y in full_task["hidden_eval"])
    except Exception:
        return False


# ---------------------------------------------------------------------------
# 3. Discovery Algorithms (with Strict, Identical Per-Op Accounting)
# ---------------------------------------------------------------------------

def _find_nonzero_anchor(vis: list[tuple[list[int], int]], ops: list[int]) -> int:
    """Find first visible index p0 with y != 0 (avoids degenerate 0-divisibility wildcards)."""
    for idx, (_x, y) in enumerate(vis):
        ops[0] += 1
        if y != 0:
            return idx
    return -1


def _verify_product_on_tasks(f1, f2, vis_list: list[list[tuple]], skip_idx: int,
                             ops: list[int]) -> bool:
    """Verify f1(x)*f2(x) == y across all discovery tasks; charges every eval & mul."""
    for ti, vis in enumerate(vis_list):
        for ei, (x, y) in enumerate(vis):
            if ti == 0 and ei == skip_idx:
                continue
            v1 = f1(x)
            v2 = f2(x)
            ops[0] += 3  # 2 evals + 1 mul/compare
            if v1 * v2 != y:
                return False
    return True


def discover_prim28_brute(basis, disc_tasks: list[dict], dedup: bool = False,
                          cost_cap: int = 200000, max_terms: int = 3):
    """Previous-gen PRIM-28 brute-force pair enumeration (honest early-exit & PRIM-28 nominal).

    Charges every evaluation and multiplication honestly. Also tracks `prim28_nominal_ops`
    matching PRIM-28's original `len(visible(tasks[0]))` per pair formula for direct comparison.
    """
    vis_list = [visible_pairs(strip_hidden(t)) for t in disc_tasks]
    v0 = vis_list[0]
    ops = [0]
    nominal_ops = 0
    found = []
    seen = set()
    n = len(basis)
    for i in range(n):
        n1, k1, f1 = basis[i]
        for j in range(i, n):
            n2, k2, f2 = basis[j]
            nominal_ops += len(v0)
            ok0 = True
            for x, y in v0:
                ops[0] += 3  # f1(x), f2(x), mul+cmp
                if f1(x) * f2(x) != y:
                    ok0 = False
                    break
            if ops[0] > cost_cap:
                return found, ops[0], nominal_ops, True
            if not ok0:
                continue
            ok_rest = True
            for vis in vis_list[1:]:
                for x, y in vis:
                    ops[0] += 3
                    if f1(x) * f2(x) != y:
                        ok_rest = False
                        break
                if not ok_rest:
                    break
            if ok_rest:
                key = combine_factors(n1, n2)
                cname = canonical_name(key) if dedup else f"{n1}*{n2}"
                dedup_id = key if dedup else cname
                if dedup_id not in seen:
                    seen.add(dedup_id)
                    fn = lambda x, _a=f1, _b=f2: _a(x) * _b(x)
                    found.append((cname, key, fn))
                    if len(found) >= max_terms:
                        return found, ops[0], nominal_ops, False
    return found, ops[0], nominal_ops, False


def discover_precomp_brute(basis, disc_tasks: list[dict], cost_cap: int = 200000):
    """Strongest fair O(|C|^2) brute-force pair baseline: uses the SAME single-probe anchor
    precomputation as QuotientFactorizer, then scans all N*(N+1)/2 pairs on the anchor with
    lazy full-visible verification and canonical deduplication."""
    vis_list = [visible_pairs(strip_hidden(t)) for t in disc_tasks]
    ops = [0]
    p0 = _find_nonzero_anchor(vis_list[0], ops)
    if p0 < 0:
        return [], ops[0], False
    x0, y0 = vis_list[0][p0]
    n = len(basis)

    vals0 = []
    for _nm, _k, fn in basis:
        vals0.append(fn(x0))
        ops[0] += 1

    seen = set()
    for i in range(n):
        vi = vals0[i]
        for j in range(i, n):
            ops[0] += 1  # 1 mul+compare on anchor
            if ops[0] > cost_cap:
                return [], ops[0], True
            if vi * vals0[j] != y0:
                continue
            key = combine_factors(basis[i][0], basis[j][0])
            if key in seen:
                continue
            if _verify_product_on_tasks(basis[i][2], basis[j][2], vis_list, p0, ops):
                seen.add(key)
                fn = lambda x, _a=basis[i][2], _b=basis[j][2]: _a(x) * _b(x)
                return [(canonical_name(key), key, fn)], ops[0], False
    return [], ops[0], False


def discover_quotient(basis, disc_tasks: list[dict], cost_cap: int = 200000,
                      precomp_p0: tuple[int, list[int]] | None = None):
    """Novel Primitive: 1-Probe Lazy Algebraic Residual-Quotient Factorization O(|C|).

    1. Select the first visible anchor p0 with y_p0 != 0 (eliminates 0-divisibility wildcards).
    2. Evaluate all N candidates on x_p0 once (reusing precomp_p0 if handed off from schema),
       indexing nonzero outputs in val_to_cands[v] -> [indices].
    3. For each candidate i with v = vals0[i] != 0: check exact divisibility y_p0 % v == 0;
       look up partner candidates j >= i with vals0[j] == y_p0 // v in O(1).
    4. Deduplicate by canonical factor multiset and verify exact product on all remaining
       visible examples across all discovery tasks.
    Every eval, index op, divisibility check, lookup, and verification is charged +1 to ops.
    """
    vis_list = [visible_pairs(strip_hidden(t)) for t in disc_tasks]
    ops = [0]
    if precomp_p0 is not None:
        p0, vals0 = precomp_p0
    else:
        p0 = _find_nonzero_anchor(vis_list[0], ops)
        if p0 < 0:
            return [], ops[0], False
        x0 = vis_list[0][p0][0]
        vals0 = []
        for _nm, _k, fn in basis:
            vals0.append(fn(x0))
            ops[0] += 1

    y0 = vis_list[0][p0][1]
    n = len(basis)
    val_idx: dict[int, list[int]] = {}
    for i, v in enumerate(vals0):
        ops[0] += 1  # charge indexing
        if v != 0:
            val_idx.setdefault(v, []).append(i)

    seen_keys = set()
    for i in range(n):
        v = vals0[i]
        ops[0] += 1  # charge divisibility / nonzero check
        if v == 0 or y0 % v != 0:
            continue
        q = y0 // v
        ops[0] += 1  # charge hash lookup
        partners = val_idx.get(q)
        if not partners:
            continue
        for j in partners:
            if j < i:
                continue
            key = combine_factors(basis[i][0], basis[j][0])
            if key in seen_keys:
                continue
            if _verify_product_on_tasks(basis[i][2], basis[j][2], vis_list, p0, ops):
                seen_keys.add(key)
                fn = lambda x, _a=basis[i][2], _b=basis[j][2]: _a(x) * _b(x)
                return [(canonical_name(key), key, fn)], ops[0], False
            if ops[0] > cost_cap:
                return [], ops[0], True

    return [], ops[0], False


def discover_random_compose(basis, disc_tasks: list[dict], budget: int, seed: int):
    """Compute-matched random pair composition control over `basis` (same 1-probe anchor)."""
    vis_list = [visible_pairs(strip_hidden(t)) for t in disc_tasks]
    ops = [0]
    p0 = _find_nonzero_anchor(vis_list[0], ops)
    if p0 < 0:
        return [], ops[0], False
    x0, y0 = vis_list[0][p0]
    n = len(basis)
    rng = random.Random(f"rand_compose|{seed}|{disc_tasks[0]['tag']}")

    vals0 = []
    for _nm, _k, fn in basis:
        vals0.append(fn(x0))
        ops[0] += 1

    all_pairs = [(i, j) for i in range(n) for j in range(i, n)]
    rng.shuffle(all_pairs)
    for i, j in all_pairs:
        if ops[0] >= budget:
            return [], ops[0], True
        ops[0] += 1
        if vals0[i] * vals0[j] != y0:
            continue
        if _verify_product_on_tasks(basis[i][2], basis[j][2], vis_list, p0, ops):
            key = combine_factors(basis[i][0], basis[j][0])
            fn = lambda x, _a=basis[i][2], _b=basis[j][2]: _a(x) * _b(x)
            return [(canonical_name(key), key, fn)], ops[0], False
    return [], ops[0], False


def discover_nonrec_depth3(basis, disc_tasks: list[dict], budget: int, seed: int):
    """Compute-matched non-recursive depth-3 triple search over C_0 (without inherited P_1).

    Uses the SAME 1-probe nonzero anchor precomputation + random triple order, capped at `budget`.
    """
    vis_list = [visible_pairs(strip_hidden(t)) for t in disc_tasks]
    ops = [0]
    p0 = _find_nonzero_anchor(vis_list[0], ops)
    if p0 < 0:
        return [], ops[0], False
    x0, y0 = vis_list[0][p0]
    n = len(basis)
    rng = random.Random(f"nonrec_d3|{seed}|{disc_tasks[0]['tag']}")

    vals0 = []
    for _nm, _k, fn in basis:
        vals0.append(fn(x0))
        ops[0] += 1

    tried = set()
    max_triples = n * (n + 1) * (n + 2) // 6
    while ops[0] < budget and len(tried) < max_triples:
        a = rng.randrange(n)
        b = rng.randrange(n)
        c = rng.randrange(n)
        tri = tuple(sorted((a, b, c)))
        if tri in tried:
            continue
        tried.add(tri)
        i, j, k = tri
        ops[0] += 2  # 2 muls + compare
        if vals0[i] * vals0[j] * vals0[k] != y0:
            continue
        # Verify on full visible
        ok_full = True
        f1, f2, f3 = basis[i][2], basis[j][2], basis[k][2]
        for ti, vis in enumerate(vis_list):
            for ei, (x, y) in enumerate(vis):
                if ti == 0 and ei == p0:
                    continue
                ops[0] += 5
                if f1(x) * f2(x) * f3(x) != y:
                    ok_full = False
                    break
            if not ok_full:
                break
        if ok_full:
            key = tuple(sorted(atomic_factors(basis[i][0])
                               + atomic_factors(basis[j][0])
                               + atomic_factors(basis[k][0])))
            fn = lambda x, _a=f1, _b=f2, _c=f3: _a(x) * _b(x) * _c(x)
            return [(canonical_name(key), key, fn)], ops[0], False
    return [], ops[0], True


# ---------------------------------------------------------------------------
# 4. Automatic Higher-Order Schema Induction (ASTSchemaInducer)
# ---------------------------------------------------------------------------

def induce_schema(discovered_terms: list[tuple[str, tuple[str, ...], object]],
                  basis: list[tuple[str, tuple[str, ...], object]]) -> dict:
    """Automatically extract the highest-scoring structural operator schema from G1 ASTs.

    Candidate higher-order schemas (all evaluated strictly from canonical factor multisets):
      - SELF_DIAG:        Phi(t) = t * t   (matches any pure monomial with all even exponents)
      - FIXED_FACTOR:<u>: Phi_u(t) = u * t (for each base factor u appearing in discovered terms)

    Score = support_fraction / branching_factor (here every candidate schema has branching
    factor |basis| = 57, vs |basis|*(|basis|+1)/2 = 1653 for general pairs).
    Promotes the unique top schema with support >= 2/3 of discovered terms (deterministic tie-break).
    """
    n_terms = len(discovered_terms)
    if n_terms == 0:
        return {"schema": None, "support": 0.0, "counts": {}}

    counts: Counter[str] = Counter()
    for _cname, key, _fn in discovered_terms:
        fac_cnt = Counter(key)
        # SELF_DIAG check: all factor multiplicities even
        if is_pure_monomial(key) and all(c % 2 == 0 for c in fac_cnt.values()):
            counts["SELF_DIAG"] += 1
        # FIXED_FACTOR(u) check for each distinct base factor u present in key
        for u in fac_cnt:
            if u in BASE:
                counts[f"FIXED_FACTOR:{u}"] += 1

    bf = len(basis)
    ranked = sorted(
        counts.items(),
        key=lambda kv: (-kv[1] / (n_terms * bf), 0 if kv[0] == "SELF_DIAG" else 1, kv[0]),
    )
    if not ranked:
        return {"schema": None, "support": 0.0, "counts": dict(counts)}
    best_name, best_cnt = ranked[0]
    sup = best_cnt / n_terms
    promoted = best_name if sup >= (2.0 / 3.0 - 1e-9) else None
    return {
        "schema": promoted,
        "support": round(sup, 4),
        "branching_factor": bf,
        "counts": dict(counts),
    }


def discover_with_schema(schema_name: str | None, basis, disc_tasks: list[dict],
                         fallback_to_quotient: bool = True, cost_cap: int = 200000):
    """Execute an induced higher-order schema Phi over `basis` with optional Quotient fallback.

    Uses the SAME nonzero anchor p0 as QuotientFactorizer. Charges every candidate eval and
    arithmetic op honestly. If `fallback_to_quotient=True` and the schema misses, passes the
    already-computed anchor values `(p0, vals0)` directly into `discover_quotient` so no work
    is wasted or hidden.
    """
    vis_list = [visible_pairs(strip_hidden(t)) for t in disc_tasks]
    ops = [0]
    p0 = _find_nonzero_anchor(vis_list[0], ops)
    if p0 < 0:
        return [], ops[0], "DEGENERATE_ZERO", False
    x0, y0 = vis_list[0][p0]
    vals0_cache: list[int] = []

    if schema_name == "SELF_DIAG":
        for i, (nm, _k, fn) in enumerate(basis):
            v = fn(x0)
            vals0_cache.append(v)
            ops[0] += 2  # eval + sq/cmp
            if v * v != y0:
                continue
            ok = True
            for ti, vis in enumerate(vis_list):
                for ei, (x, y) in enumerate(vis):
                    if ti == 0 and ei == p0:
                        continue
                    val = fn(x)
                    ops[0] += 2
                    if val * val != y:
                        ok = False
                        break
                if not ok:
                    break
            if ok:
                key = combine_factors(nm, nm)
                out_fn = lambda x, _f=fn: _f(x) * _f(x)
                return [(canonical_name(key), key, out_fn)], ops[0], "SCHEMA", False

    elif schema_name is not None and schema_name.startswith("FIXED_FACTOR:"):
        u_name = schema_name.split(":", 1)[1]
        u_fn = BASE[u_name]
        u0 = u_fn(x0)
        ops[0] += 1
        for i, (nm, _k, fn) in enumerate(basis):
            v = fn(x0)
            vals0_cache.append(v)
            ops[0] += 2  # eval + mul/cmp
            if u0 * v != y0:
                continue
            ok = True
            for ti, vis in enumerate(vis_list):
                for ei, (x, y) in enumerate(vis):
                    if ti == 0 and ei == p0:
                        continue
                    ops[0] += 3  # u(x), fn(x), mul/cmp
                    if u_fn(x) * fn(x) != y:
                        ok = False
                        break
                if not ok:
                    break
            if ok:
                key = combine_factors(u_name, nm)
                out_fn = lambda x, _u=u_fn, _f=fn: _u(x) * _f(x)
                return [(canonical_name(key), key, out_fn)], ops[0], "SCHEMA", False

    if not fallback_to_quotient:
        return [], ops[0], "SCHEMA_MISS", False

    reuse = (p0, vals0_cache) if len(vals0_cache) == len(basis) else None
    found, q_ops, capped = discover_quotient(basis, disc_tasks,
                                             cost_cap=max(1, cost_cap - ops[0]),
                                             precomp_p0=reuse)
    return found, ops[0] + q_ops, ("QUOTIENT_FALLBACK" if found else "MISS"), capped


# ---------------------------------------------------------------------------
# 5. Solvers for Held-Out Evaluation (Single-Term & Exact 2-Term Linear Transfer)
# ---------------------------------------------------------------------------

def solve_single_term(basis, full_task: dict) -> dict:
    """Exact single-term match on visible data, then independent hidden_eval check."""
    vis = visible_pairs(strip_hidden(full_task))
    ops = 0
    for nm, _k, fn in basis:
        ok = True
        for x, y in vis:
            ops += 1
            if fn(x) != y:
                ok = False
                break
        if ok:
            hid_ok = eval_hidden(fn, full_task)
            return {"solved": bool(hid_ok), "accepted": True, "false_positive": not hid_ok,
                    "ops": ops, "program": nm}
    return {"solved": False, "accepted": False, "false_positive": False,
            "ops": ops, "program": None}


def solve_linear_2term(basis, full_task: dict, promoted_indices: list[int] | None = None) -> dict:
    """Exact arbitrary-precision integer 2-term linear solver y = c1*f_i(x) + c2*f_j(x).

    Zero floating-point loss (pure integer Cramer's rule). Searches pairs involving promoted
    primitives first if `promoted_indices` is provided, then remaining pairs.
    Every evaluation, determinant, division, and visible check is charged honestly to `ops`.
    """
    vis = visible_pairs(strip_hidden(full_task))
    xs = [x for x, _ in vis]
    ys = [y for _, y in vis]
    m = len(vis)
    n = len(basis)
    ops = 0

    # Precompute all basis values on visible examples once (charged honestly)
    vals = []
    for _nm, _k, fn in basis:
        vals.append([fn(x) for x in xs])
        ops += m

    # Build pair scan order: promoted x all first, then remaining pairs
    prom_set = set(promoted_indices or [])
    pair_order = []
    if prom_set:
        for i in sorted(prom_set):
            for j in range(n):
                if i != j and (j not in prom_set or i < j):
                    pair_order.append((i, j))
    for i in range(n):
        if i in prom_set:
            continue
        for j in range(i + 1, n):
            if j in prom_set:
                continue
            pair_order.append((i, j))

    for i, j in pair_order:
        vi, vj = vals[i], vals[j]
        # Find two linearly independent rows among first 8 examples
        r0, r1, det = -1, -1, 0
        for a in range(min(6, m)):
            if vi[a] == 0 and vj[a] == 0:
                continue
            for b in range(a + 1, min(10, m)):
                ops += 1
                d = vi[a] * vj[b] - vi[b] * vj[a]
                if d != 0:
                    r0, r1, det = a, b, d
                    break
            if det != 0:
                break
        if det == 0:
            continue
        num1 = ys[r0] * vj[r1] - ys[r1] * vj[r0]
        num2 = vi[r0] * ys[r1] - vi[r1] * ys[r0]
        ops += 2
        if num1 % det != 0 or num2 % det != 0:
            continue
        c1 = num1 // det
        c2 = num2 // det
        if c1 == 0 and c2 == 0:
            continue
        ok = True
        for p in range(m):
            ops += 1
            if c1 * vi[p] + c2 * vj[p] != ys[p]:
                ok = False
                break
        if ok:
            f1, f2 = basis[i][2], basis[j][2]
            prog_fn = lambda x, _c1=c1, _f1=f1, _c2=c2, _f2=f2: _c1 * _f1(x) + _c2 * _f2(x)
            hid_ok = eval_hidden(prog_fn, full_task)
            prog_str = f"({c1})*({basis[i][0]})+({c2})*({basis[j][0]})"
            return {"solved": bool(hid_ok), "accepted": True, "false_positive": not hid_ok,
                    "ops": ops, "program": prog_str, "c1": c1, "c2": c2,
                    "term1": basis[i][0], "term2": basis[j][0]}
    return {"solved": False, "accepted": False, "false_positive": False,
            "ops": ops, "program": None}


# ---------------------------------------------------------------------------
# 6. Statistical Helpers (Zero External Dependencies)
# ---------------------------------------------------------------------------

def wilson_ci(k: int, n: int, z: float = 1.959963984540054) -> tuple[float, float]:
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    denom = 1.0 + z * z / n
    center = (p + z * z / (2.0 * n)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + z * z / (4.0 * n)) / n)) / denom
    return (round(max(0.0, center - half), 6), round(min(1.0, center + half), 6))


def exact_sign_test_two_sided(pos: int, neg: int) -> float:
    """Exact two-sided binomial sign test p-value for paired wins vs losses."""
    n = pos + neg
    if n == 0:
        return 1.0
    k = min(pos, neg)
    cdf = 0.0
    for i in range(k + 1):
        cdf += math.exp(math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1)
                        - n * math.log(2.0))
    return min(1.0, 2.0 * cdf)


def holm_bonferroni(pvals: dict[str, float]) -> dict[str, float]:
    items = sorted(pvals.items(), key=lambda kv: kv[1])
    m = len(items)
    adj = {}
    running = 0.0
    for idx, (k, p) in enumerate(items):
        val = min(1.0, p * (m - idx))
        running = max(running, val)
        adj[k] = round(running, 10)
    return adj


# ---------------------------------------------------------------------------
# 7. Lineage Execution Pipeline (Used for Both Dev Pilot and Held-Out Run)
# ---------------------------------------------------------------------------

def run_lineage_discovery(lineage_id: str, disc_seeds: tuple[int, ...] | list[int]):
    """Run G1 discovery on `disc_seeds` ONLY; returns all discovery artifacts & op counts."""
    spec = LINEAGES[lineage_id]
    groups = [[build_task(fn, s, name) for s in disc_seeds] for name, fn in spec["g1_train"]]

    # Previous-gen PRIM-28 brute force (without dedup, exact PRIM-28 behaviour)
    p28_terms, p28_ops, p28_nom_ops = [], 0, 0
    for grp in groups:
        t, op, nom, _ = discover_prim28_brute(BASE_BASIS, grp, dedup=False)
        p28_terms.extend(t)
        p28_ops += op
        p28_nom_ops += nom

    # Strongest fair brute-force baseline (precomputed + early exit + canonical dedup)
    pb_terms, pb_ops = [], 0
    for grp in groups:
        t, op, _ = discover_precomp_brute(BASE_BASIS, grp)
        pb_terms.extend(t)
        pb_ops += op

    # Novel QUOTIENT_INVENT (O(|C|*m0) algebraic residual-quotient factorization + canonical dedup)
    q_terms, q_ops = [], 0
    for grp in groups:
        t, op, _ = discover_quotient(BASE_BASIS, grp)
        q_terms.extend(t)
        q_ops += op

    # Deduplicate union across families by canonical key
    def dedup_union(terms):
        seen, out = set(), []
        for nm, key, fn in terms:
            if key not in seen:
                seen.add(key)
                out.append((nm, key, fn))
        return out

    q_unique = dedup_union(q_terms)
    pb_unique = dedup_union(pb_terms)

    # Automatic second-order schema induction from G1's discovered canonical ASTs
    schema_info = induce_schema(q_unique, BASE_BASIS)

    return {
        "lineage": lineage_id,
        "prim28_brute": {
            "raw_terms": [nm for nm, _, _ in p28_terms],
            "distinct_concepts": len({k for _, k, _ in p28_terms}),
            "honest_ops": p28_ops,
            "prim28_nominal_ops": p28_nom_ops,
        },
        "precomp_brute": {
            "terms": [nm for nm, _, _ in pb_unique],
            "distinct_concepts": len(pb_unique),
            "ops": pb_ops,
        },
        "quotient_invent": {
            "terms": [nm for nm, _, _ in q_unique],
            "distinct_concepts": len(q_unique),
            "ops": q_ops,
        },
        "schema_induced": schema_info,
        "_q_basis_entries": q_unique,
    }


def evaluate_all_families(disc_A: dict, disc_B: dict, test_seeds: list[int],
                          dump_tasks: bool = False):
    """Evaluate all 6 protected families (T1..T6) across both lineages on `test_seeds`."""
    disc_map = {"A": disc_A, "B": disc_B}
    basis_c1 = {
        L: list(BASE_BASIS) + list(disc_map[L]["_q_basis_entries"])
        for L in ("A", "B")
    }
    schema_map = {L: disc_map[L]["schema_induced"]["schema"] for L in ("A", "B")}
    other_L = {"A": "B", "B": "A"}

    rows = {
        "T1_same_family": [],
        "T2_linear_transfer": [],
        "T3_schema_transfer": [],
        "T4_schema_mismatch": [],
        "T5_depth3_recursive": [],
        "T6_non_composable": [],
    }
    dumped_tasks = {}

    def record_task(full_t):
        if dump_tasks:
            key = f"{full_t['tag']}|{full_t['seed']}"
            if key not in dumped_tasks:
                dumped_tasks[key] = {
                    "tag": full_t["tag"], "seed": full_t["seed"],
                    "train": full_t["train"], "test": full_t["test"],
                    "hidden_eval": full_t["hidden_eval"],
                }

    for L in ("A", "B"):
        spec = LINEAGES[L]
        c1 = basis_c1[L]
        c1_other = basis_c1[other_L[L]]
        prom_idx = list(range(len(BASE_BASIS), len(c1)))
        prom_idx_other = list(range(len(BASE_BASIS), len(c1_other)))
        sch = schema_map[L]
        sch_other = schema_map[other_L[L]]

        # --- T1: Same-family held-out replication ---
        for gname, gfn in spec["g1_train"]:
            for s in test_seeds:
                ft = build_task(gfn, s, gname)
                record_task(ft)
                for arm, bas in (("BASELINE", BASE_BASIS), ("QUOTIENT_G1", c1)):
                    r = solve_single_term(bas, ft)
                    rows["T1_same_family"].append({
                        "lineage": L, "gen": gname, "seed": s, "arm": arm, **r,
                    })

        # --- T2: Zero-shot linear-shift compositional transfer (NO new invention) ---
        for gname, gfn in spec["t2_linear"]:
            for s in test_seeds:
                ft = build_task(gfn, s, gname)
                record_task(ft)
                r_base = solve_linear_2term(BASE_BASIS, ft)
                r_single = solve_single_term(c1, ft)
                r_wrong = solve_linear_2term(c1_other, ft, promoted_indices=prom_idx_other)
                r_xfer = solve_linear_2term(c1, ft, promoted_indices=prom_idx)
                for arm, r in (
                    ("BASELINE_LIN", r_base),
                    ("SINGLE_TERM_G1", r_single),
                    ("WRONG_LINEAGE_PRIM", r_wrong),
                    ("G1_LINEAR_TRANSFER", r_xfer),
                ):
                    rows["T2_linear_transfer"].append({
                        "lineage": L, "gen": gname, "seed": s, "arm": arm, **r,
                    })

        # --- T3: Unseen partial-factor / factor-substituted generators ---
        # Per-task online discovery + hidden eval: tests object-level G1 boundary AND
        # higher-order schema transfer vs cold QUOTIENT, PRECOMP_BRUTE, CROSS_LINEAGE_SCHEMA
        for gname, gfn in spec["t3_schema_transfer"]:
            for s in test_seeds:
                ft = build_task(gfn, s, gname)
                record_task(ft)
                # Object-level G1 terms only (no new discovery) -> tests PRIM-28 boundary!
                r_g1only = solve_single_term(c1, ft)
                rows["T3_schema_transfer"].append({
                    "lineage": L, "gen": gname, "seed": s, "arm": "G1_TERMS_ONLY",
                    "discovery_ops": 0, "mode": "NO_INVENT", **r_g1only,
                })
                # Online discovery arms on the single task's visible data ONLY
                for arm, fn_call in (
                    ("PRECOMP_BRUTE", lambda _ft=ft: (
                        *discover_precomp_brute(BASE_BASIS, [_ft])[:2], "BRUTE")),
                    ("QUOTIENT_COLD", lambda _ft=ft: (
                        *discover_quotient(BASE_BASIS, [_ft])[:2], "QUOTIENT")),
                    ("SCHEMA_ONLY", lambda _ft=ft, _sch=sch: (
                        discover_with_schema(_sch, BASE_BASIS, [_ft], fallback_to_quotient=False)[:3])),
                    ("CROSS_LINEAGE_SCHEMA_ONLY", lambda _ft=ft, _so=sch_other: (
                        discover_with_schema(_so, BASE_BASIS, [_ft], fallback_to_quotient=False)[:3])),
                    ("SCHEMA_GUIDED", lambda _ft=ft, _sch=sch: (
                        discover_with_schema(_sch, BASE_BASIS, [_ft], fallback_to_quotient=True)[:3])),
                ):
                    terms, d_ops, mode = fn_call()
                    if terms:
                        nm, _k, fn = terms[0]
                        hid_ok = eval_hidden(fn, ft)
                        rec = {"solved": bool(hid_ok), "accepted": True,
                               "false_positive": not hid_ok, "ops": d_ops,
                               "discovery_ops": d_ops, "program": nm, "mode": mode}
                    else:
                        rec = {"solved": False, "accepted": False, "false_positive": False,
                               "ops": d_ops, "discovery_ops": d_ops, "program": None, "mode": mode}
                    rows["T3_schema_transfer"].append({
                        "lineage": L, "gen": gname, "seed": s, "arm": arm, **rec,
                    })

        # --- T4: Schema-mismatch adversarial depth-2 generators ---
        for gname, gfn in spec["t4_schema_mismatch"]:
            for s in test_seeds:
                ft = build_task(gfn, s, gname)
                record_task(ft)
                for arm, fn_call in (
                    ("PRECOMP_BRUTE", lambda _ft=ft: (
                        *discover_precomp_brute(BASE_BASIS, [_ft])[:2], "BRUTE")),
                    ("QUOTIENT_COLD", lambda _ft=ft: (
                        *discover_quotient(BASE_BASIS, [_ft])[:2], "QUOTIENT")),
                    ("SCHEMA_ONLY", lambda _ft=ft, _sch=sch: (
                        discover_with_schema(_sch, BASE_BASIS, [_ft], fallback_to_quotient=False)[:3])),
                    ("SCHEMA_GUIDED", lambda _ft=ft, _sch=sch: (
                        discover_with_schema(_sch, BASE_BASIS, [_ft], fallback_to_quotient=True)[:3])),
                ):
                    terms, d_ops, mode = fn_call()
                    if terms:
                        nm, _k, fn = terms[0]
                        hid_ok = eval_hidden(fn, ft)
                        rec = {"solved": bool(hid_ok), "accepted": True,
                               "false_positive": not hid_ok, "ops": d_ops,
                               "discovery_ops": d_ops, "program": nm, "mode": mode}
                    else:
                        rec = {"solved": False, "accepted": False, "false_positive": False,
                               "ops": d_ops, "discovery_ops": d_ops, "program": None, "mode": mode}
                    rows["T4_schema_mismatch"].append({
                        "lineage": L, "gen": gname, "seed": s, "arm": arm, **rec,
                    })

        # --- T5: Depth-3 recursive compounding vs compute-matched non-recursive control ---
        for gname, gfn in spec["t5_depth3"]:
            for s in test_seeds:
                ft = build_task(gfn, s, gname)
                record_task(ft)
                # 1. Recursive G2 Quotient over inherited C_1 = C_0 U P_1
                rec_terms, rec_ops, _ = discover_quotient(c1, [ft])
                if rec_terms:
                    nm, _k, fn = rec_terms[0]
                    hid_ok = eval_hidden(fn, ft)
                    r_rec = {"solved": bool(hid_ok), "accepted": True,
                             "false_positive": not hid_ok, "ops": rec_ops,
                             "program": nm, "budget": None}
                else:
                    r_rec = {"solved": False, "accepted": False, "false_positive": False,
                             "ops": rec_ops, "program": None, "budget": None}
                rows["T5_depth3_recursive"].append({
                    "lineage": L, "gen": gname, "seed": s, "arm": "RECURSIVE_G2_QUOTIENT", **r_rec,
                })

                # 2. Non-recursive G1 Quotient over C_0 ONLY (provably cannot reach 5-factor D3)
                nr_q_terms, nr_q_ops, _ = discover_quotient(BASE_BASIS, [ft])
                r_nrq = _pack_disc_result(nr_q_terms, nr_q_ops, ft, budget=None)
                rows["T5_depth3_recursive"].append({
                    "lineage": L, "gen": gname, "seed": s, "arm": "NONREC_G1_QUOTIENT", **r_nrq,
                })

                # 3. Exact 1x compute-matched non-recursive Depth-3 triple search over C_0
                nr1_terms, nr1_ops, _ = discover_nonrec_depth3(BASE_BASIS, [ft],
                                                               budget=rec_ops, seed=s)
                r_nr1 = _pack_disc_result(nr1_terms, nr1_ops, ft, budget=rec_ops)
                rows["T5_depth3_recursive"].append({
                    "lineage": L, "gen": gname, "seed": s, "arm": "NONREC_D3_1X_MATCHED", **r_nr1,
                })

                # 4. Generous 5x compute non-recursive Depth-3 triple search over C_0
                b5 = 5 * rec_ops
                nr5_terms, nr5_ops, _ = discover_nonrec_depth3(BASE_BASIS, [ft],
                                                               budget=b5, seed=s + 777777)
                r_nr5 = _pack_disc_result(nr5_terms, nr5_ops, ft, budget=b5)
                rows["T5_depth3_recursive"].append({
                    "lineage": L, "gen": gname, "seed": s, "arm": "NONREC_D3_5X_COMPUTE", **r_nr5,
                })

                # 5. Exact 1x compute-matched random pair composition over C_1
                rc_terms, rc_ops, _ = discover_random_compose(c1, [ft], budget=rec_ops, seed=s)
                r_rc = _pack_disc_result(rc_terms, rc_ops, ft, budget=rec_ops)
                rows["T5_depth3_recursive"].append({
                    "lineage": L, "gen": gname, "seed": s, "arm": "RANDOM_COMPOSE_C1_1X", **r_rc,
                })

                # 6. Wrong-lineage recursive control: Quotient over C_0 U P_{other_lineage}
                wl_terms, wl_ops, _ = discover_quotient(c1_other, [ft])
                r_wl = _pack_disc_result(wl_terms, wl_ops, ft, budget=None)
                rows["T5_depth3_recursive"].append({
                    "lineage": L, "gen": gname, "seed": s, "arm": "WRONG_LINEAGE_G2", **r_wl,
                })

    # --- T6: Non-composable negative controls (anti-noise-fitting across ALL mechanisms) ---
    for gname, gfn in NON_COMPOSABLE:
        for s in test_seeds:
            ft = build_task(gfn, s, gname)
            record_task(ft)
            for arm, res in (
                ("BASELINE_SINGLE", solve_single_term(BASE_BASIS, ft)),
                ("G1A_LINEAR", solve_linear_2term(basis_c1["A"], ft)),
                ("G1B_LINEAR", solve_linear_2term(basis_c1["B"], ft)),
                ("SCHEMA_GUIDED_A", _pack_disc_result(
                    *discover_with_schema(schema_map["A"], basis_c1["A"], [ft], True)[:2], ft)),
                ("SCHEMA_GUIDED_B", _pack_disc_result(
                    *discover_with_schema(schema_map["B"], basis_c1["B"], [ft], True)[:2], ft)),
            ):
                rows["T6_non_composable"].append({
                    "lineage": "CTRL", "gen": gname, "seed": s, "arm": arm, **res,
                })

    return rows, dumped_tasks


def _pack_disc_result(terms, ops: int, full_task: dict, budget: int | None = None) -> dict:
    if terms:
        nm, _k, fn = terms[0]
        hid_ok = eval_hidden(fn, full_task)
        return {"solved": bool(hid_ok), "accepted": True, "false_positive": not hid_ok,
                "ops": ops, "program": nm, "budget": budget}
    return {"solved": False, "accepted": False, "false_positive": False,
            "ops": ops, "program": None, "budget": budget}


# ---------------------------------------------------------------------------
# 8. Aggregation, Hypothesis Evaluation & Statistical Testing
# ---------------------------------------------------------------------------

def summarise_family(family_rows: list[dict]) -> dict:
    arms = sorted({r["arm"] for r in family_rows})
    out = {}
    for arm in arms:
        rr = [r for r in family_rows if r["arm"] == arm]
        n = len(rr)
        k_solve = sum(1 for r in rr if r["solved"])
        k_acc = sum(1 for r in rr if r["accepted"])
        k_fp = sum(1 for r in rr if r["false_positive"])
        ops_list = [r["ops"] for r in rr]
        out[arm] = {
            "n": n,
            "solved": k_solve,
            "solve_rate": round(k_solve / n, 6) if n else 0.0,
            "solve_wilson_95ci": list(wilson_ci(k_solve, n)),
            "accepted": k_acc,
            "false_positives": k_fp,
            "fp_cp95_upper": round(cp_upper(k_fp, max(1, k_acc)), 6) if k_acc else 0.0,
            "mean_ops": round(st.fmean(ops_list), 2) if ops_list else 0.0,
            "median_ops": round(st.median(ops_list), 2) if ops_list else 0.0,
            "total_ops": sum(ops_list),
        }
    return out


def paired_win_loss(family_rows: list[dict], arm_a: str, arm_b: str, metric: str = "ops",
                    lower_is_better: bool = True) -> dict:
    """Paired comparison matched on (lineage, gen, seed)."""
    idx_a = {(r["lineage"], r["gen"], r["seed"]): r for r in family_rows if r["arm"] == arm_a}
    idx_b = {(r["lineage"], r["gen"], r["seed"]): r for r in family_rows if r["arm"] == arm_b}
    wins, losses, ties = 0, 0, 0
    for key, ra in idx_a.items():
        rb = idx_b[key]
        va, vb = ra[metric], rb[metric]
        if va == vb:
            ties += 1
        elif (va < vb) if lower_is_better else (va > vb):
            wins += 1
        else:
            losses += 1
    return {"wins": wins, "losses": losses, "ties": ties,
            "p_exact": round(exact_sign_test_two_sided(wins, losses), 12)}


def evaluate_hypotheses(disc_A: dict, disc_B: dict, rows: dict) -> dict:
    agg = {fam: summarise_family(rr) for fam, rr in rows.items()}

    # Discovery efficiency & deduplication across both lineages
    q_ops_total = disc_A["quotient_invent"]["ops"] + disc_B["quotient_invent"]["ops"]
    pb_ops_total = disc_A["precomp_brute"]["ops"] + disc_B["precomp_brute"]["ops"]
    p28_honest_total = disc_A["prim28_brute"]["honest_ops"] + disc_B["prim28_brute"]["honest_ops"]
    p28_nom_total = (disc_A["prim28_brute"]["prim28_nominal_ops"]
                     + disc_B["prim28_brute"]["prim28_nominal_ops"])
    zero_redundancy = (
        len(disc_A["quotient_invent"]["terms"]) == disc_A["quotient_invent"]["distinct_concepts"] == 3
        and len(disc_B["quotient_invent"]["terms"]) == disc_B["quotient_invent"]["distinct_concepts"] == 3
    )

    # Paired exact statistical tests (with Holm-Bonferroni correction across primary contrasts)
    paired = {
        "T1_quotient_vs_base_solve": paired_win_loss(
            rows["T1_same_family"], "QUOTIENT_G1", "BASELINE", "solved", lower_is_better=False),
        "T2_transfer_vs_base_solve": paired_win_loss(
            rows["T2_linear_transfer"], "G1_LINEAR_TRANSFER", "BASELINE_LIN", "solved", lower_is_better=False),
        "T2_transfer_vs_wrong_prim": paired_win_loss(
            rows["T2_linear_transfer"], "G1_LINEAR_TRANSFER", "WRONG_LINEAGE_PRIM", "solved", lower_is_better=False),
        "T3_schema_vs_quotient_ops": paired_win_loss(
            rows["T3_schema_transfer"], "SCHEMA_GUIDED", "QUOTIENT_COLD", "ops", lower_is_better=True),
        "T3_schema_vs_brute_ops": paired_win_loss(
            rows["T3_schema_transfer"], "SCHEMA_GUIDED", "PRECOMP_BRUTE", "ops", lower_is_better=True),
        "T4_quotient_vs_brute_ops": paired_win_loss(
            rows["T4_schema_mismatch"], "QUOTIENT_COLD", "PRECOMP_BRUTE", "ops", lower_is_better=True),
        "T5_recursive_vs_nonrec_1x": paired_win_loss(
            rows["T5_depth3_recursive"], "RECURSIVE_G2_QUOTIENT", "NONREC_D3_1X_MATCHED",
            "solved", lower_is_better=False),
        "T5_recursive_vs_nonrec_5x": paired_win_loss(
            rows["T5_depth3_recursive"], "RECURSIVE_G2_QUOTIENT", "NONREC_D3_5X_COMPUTE",
            "solved", lower_is_better=False),
        "T5_recursive_vs_random_1x": paired_win_loss(
            rows["T5_depth3_recursive"], "RECURSIVE_G2_QUOTIENT", "RANDOM_COMPOSE_C1_1X",
            "solved", lower_is_better=False),
    }
    holm = holm_bonferroni({k: v["p_exact"] for k, v in paired.items()})
    for k in paired:
        paired[k]["p_holm"] = holm[k]

    # Total false positives across all families and arms
    total_acc = sum(1 for rr in rows.values() for r in rr if r["accepted"])
    total_fp = sum(1 for rr in rows.values() for r in rr if r["false_positive"])
    fp_rate = total_fp / max(1, total_acc)

    # Preregistered Hypotheses H1..H7
    H1 = (
        agg["T1_same_family"]["QUOTIENT_G1"]["solve_rate"] >= 0.95
        and agg["T1_same_family"]["BASELINE"]["solve_rate"] <= 0.05
        and zero_redundancy
        and q_ops_total <= 0.80 * pb_ops_total
        and q_ops_total <= 0.15 * p28_honest_total
        and agg["T4_schema_mismatch"]["QUOTIENT_COLD"]["mean_ops"]
            <= 0.50 * agg["T4_schema_mismatch"]["PRECOMP_BRUTE"]["mean_ops"]
    )
    H2 = (
        agg["T2_linear_transfer"]["G1_LINEAR_TRANSFER"]["solve_rate"] >= 0.95
        and agg["T2_linear_transfer"]["BASELINE_LIN"]["solve_rate"] <= 0.05
        and agg["T2_linear_transfer"]["SINGLE_TERM_G1"]["solve_rate"] <= 0.05
        and agg["T2_linear_transfer"]["WRONG_LINEAGE_PRIM"]["solve_rate"] <= 0.05
        and paired["T2_transfer_vs_base_solve"]["p_holm"] < 0.001
    )
    H3 = (
        disc_A["schema_induced"]["schema"] == "SELF_DIAG"
        and disc_B["schema_induced"]["schema"] == "FIXED_FACTOR:sum_sq"
        and agg["T3_schema_transfer"]["G1_TERMS_ONLY"]["solve_rate"] <= 0.05
        and agg["T3_schema_transfer"]["SCHEMA_ONLY"]["solve_rate"] >= 0.95
        and agg["T3_schema_transfer"]["CROSS_LINEAGE_SCHEMA_ONLY"]["solve_rate"] <= 0.05
        and agg["T3_schema_transfer"]["SCHEMA_GUIDED"]["solve_rate"] >= 0.95
        and agg["T3_schema_transfer"]["SCHEMA_GUIDED"]["mean_ops"]
            <= 0.60 * agg["T3_schema_transfer"]["QUOTIENT_COLD"]["mean_ops"]
        and agg["T3_schema_transfer"]["SCHEMA_GUIDED"]["mean_ops"]
            <= 0.45 * agg["T3_schema_transfer"]["PRECOMP_BRUTE"]["mean_ops"]
        and paired["T3_schema_vs_quotient_ops"]["p_holm"] < 0.001
    )
    H4 = (
        agg["T4_schema_mismatch"]["SCHEMA_ONLY"]["solve_rate"] <= 0.05
        and agg["T4_schema_mismatch"]["SCHEMA_GUIDED"]["solve_rate"] >= 0.95
        and agg["T4_schema_mismatch"]["SCHEMA_GUIDED"]["mean_ops"]
            <= 1.40 * agg["T4_schema_mismatch"]["QUOTIENT_COLD"]["mean_ops"]
        and agg["T4_schema_mismatch"]["SCHEMA_GUIDED"]["mean_ops"]
            <= 0.60 * agg["T4_schema_mismatch"]["PRECOMP_BRUTE"]["mean_ops"]
    )
    H5 = (
        agg["T5_depth3_recursive"]["RECURSIVE_G2_QUOTIENT"]["solve_rate"] >= 0.95
        and agg["T5_depth3_recursive"]["NONREC_G1_QUOTIENT"]["solve_rate"] <= 0.05
        and agg["T5_depth3_recursive"]["WRONG_LINEAGE_G2"]["solve_rate"] <= 0.05
        and agg["T5_depth3_recursive"]["NONREC_D3_1X_MATCHED"]["solve_rate"] <= 0.10
        and agg["T5_depth3_recursive"]["NONREC_D3_5X_COMPUTE"]["solve_rate"] <= 0.35
        and agg["T5_depth3_recursive"]["RANDOM_COMPOSE_C1_1X"]["solve_rate"] <= 0.25
        and paired["T5_recursive_vs_nonrec_1x"]["p_holm"] < 0.001
        and paired["T5_recursive_vs_nonrec_5x"]["p_holm"] < 0.001
        and paired["T5_recursive_vs_random_1x"]["p_holm"] < 0.001
    )
    H6 = all(v["solve_rate"] == 0.0 and v["false_positives"] == 0
             for v in agg["T6_non_composable"].values())
    H7 = (total_fp == 0 and cp_upper(total_fp, max(1, total_acc)) <= 0.01)

    flags = {"H1": bool(H1), "H2": bool(H2), "H3": bool(H3), "H4": bool(H4),
             "H5": bool(H5), "H6": bool(H6), "H7": bool(H7)}
    if all(flags.values()):
        verdict = "ALGEBRAIC_INVENTION_TRANSFER_AND_RECURSION_SUPPORTED"
    elif flags["H1"] and flags["H6"] and flags["H7"] and any(flags[k] for k in ("H2", "H3", "H5")):
        verdict = "PARTIAL"
    else:
        verdict = "NOT_SUPPORTED"

    return {
        "discovery_summary": {
            "quotient_ops_total": q_ops_total,
            "precomp_brute_ops_total": pb_ops_total,
            "prim28_honest_ops_total": p28_honest_total,
            "prim28_nominal_ops_total": p28_nom_total,
            "quotient_vs_precomp_ratio": round(q_ops_total / max(1, pb_ops_total), 4),
            "quotient_vs_prim28_honest_ratio": round(q_ops_total / max(1, p28_honest_total), 4),
            "quotient_vs_prim28_nominal_ratio": round(q_ops_total / max(1, p28_nom_total), 4),
            "zero_redundancy": zero_redundancy,
        },
        "aggregate": agg,
        "paired_tests": paired,
        "false_positives": {
            "total_accepted": total_acc,
            "total_fp": total_fp,
            "fp_rate": round(fp_rate, 6),
            "cp95_upper": round(cp_upper(total_fp, max(1, total_acc)), 6),
        },
        "flags": flags,
        "verdict": verdict,
    }


# ---------------------------------------------------------------------------
# 9. Pilot & Confirmatory Drivers
# ---------------------------------------------------------------------------

def run_pilot():
    """Unsealed dev-only pilot checking headroom, preflight variance, and zero leakage."""
    print("=== RSI-PRIM-29 DEV PILOT (UNSEALED, DEV SEEDS ONLY) ===")
    disc_A = run_lineage_discovery("A", DEV_SEEDS[:2])
    disc_B = run_lineage_discovery("B", DEV_SEEDS[:2])
    for d in (disc_A, disc_B):
        clean = {k: v for k, v in d.items() if not k.startswith("_")}
        print(f"Lineage {d['lineage']} discovery:", json.dumps(clean, indent=1))

    # Evaluate on DEV_SEEDS[2:] only (never touches confirmatory seeds!)
    rows, _ = evaluate_all_families(disc_A, disc_B, list(DEV_SEEDS[2:]), dump_tasks=False)
    ev = evaluate_hypotheses(disc_A, disc_B, rows)

    # Preflight variance checks (prereg_guard)
    v_disc = preflight_variance(
        [ev["discovery_summary"]["quotient_ops_total"],
         ev["discovery_summary"]["precomp_brute_ops_total"]],
        0.10, "quotient vs precomp brute discovery ops")
    v_t3 = preflight_variance(
        [ev["aggregate"]["T3_schema_transfer"]["SCHEMA_GUIDED"]["mean_ops"],
         ev["aggregate"]["T3_schema_transfer"]["QUOTIENT_COLD"]["mean_ops"]],
        0.10, "schema_guided vs quotient_cold T3 ops")
    print(f"Preflight variance OK: disc={v_disc:.3f}, T3={v_t3:.3f}")
    print("Discovery summary:", json.dumps(ev["discovery_summary"], indent=1))
    for fam, s in ev["aggregate"].items():
        print(f"\n[{fam}]")
        for arm, m in s.items():
            print(f"  {arm:26s} solve={m['solve_rate']:.3f} ({m['solved']}/{m['n']}) "
                  f"mean_ops={m['mean_ops']:8.1f} fp={m['false_positives']}")
    print("\nFalse positives:", ev["false_positives"])
    print("Pilot flags (informational, n_seed=1):", ev["flags"], "->", ev["verdict"])


def run_confirmatory():
    """Full preregistered confirmatory run on fresh drand-derived held-out seeds."""
    OUT.mkdir(parents=True, exist_ok=True)
    t0 = time.time()

    # Step 1: G1 discovery strictly on DEV_SEEDS[:2] (frozen before drand & test seeds)
    disc_A = run_lineage_discovery("A", DEV_SEEDS[:2])
    disc_B = run_lineage_discovery("B", DEV_SEEDS[:2])

    # Step 2: Dev preflight check on DEV_SEEDS[2:]
    pilot_rows, _ = evaluate_all_families(disc_A, disc_B, [DEV_SEEDS[2]], dump_tasks=False)
    pilot_ev = evaluate_hypotheses(disc_A, disc_B, pilot_rows)
    preflight_variance(
        [pilot_ev["discovery_summary"]["quotient_ops_total"],
         pilot_ev["discovery_summary"]["precomp_brute_ops_total"]],
        0.10, "quotient vs precomp brute discovery ops")
    preflight_variance(
        [pilot_ev["aggregate"]["T3_schema_transfer"]["SCHEMA_GUIDED"]["mean_ops"],
         pilot_ev["aggregate"]["T3_schema_transfer"]["QUOTIENT_COLD"]["mean_ops"]],
        0.10, "schema_guided vs quotient_cold T3 ops")

    # Step 3: Draw fresh public drand randomness beacon for held-out confirmatory seeds
    beacon = get_drand_beacon()
    bb = bytes.fromhex(beacon["randomness"])
    test_seeds, idx = [], 0
    while len(test_seeds) < N_TEST_SEEDS:
        s = int.from_bytes(
            hashlib.sha256(bb + b"|prim29|" + idx.to_bytes(4, "big")).digest()[:4], "big"
        ) % 900000 + 100000
        if s not in test_seeds and s not in DEV_SEEDS:
            test_seeds.append(s)
        idx += 1

    clean_disc = {
        L: {k: v for k, v in d.items() if not k.startswith("_")}
        for L, d in (("A", disc_A), ("B", disc_B))
    }

    # Step 4: Freeze Preregistration BEFORE executing on test_seeds!
    pre = {
        "schema": "cain42.rsi_prim29.preregistration.v1",
        "organization": "FIRME AI CORPORATION",
        "status_line": STATUS,
        "study_id": "RSI-PRIM-29-ALGEBRAIC-INVENTION-TRANSFER-AND-RECURSION",
        "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "question": (
            "Can exact algebraic residual-quotient factorization with canonical factor-multiset "
            "deduplication and automatic higher-order AST schema induction (1) eliminate PRIM-28's "
            "redundancy and cut discovery cost, (2) enable zero-shot linear compositional transfer "
            "and lineage-specific schema transfer across unseen factor substitutions while "
            "surviving schema mismatch, and (3) unlock depth-3 recursive compounding beyond "
            "5x-compute-matched non-recursive search and random composition, with zero false accepts?"
        ),
        "base_basis_size": len(BASE_BASIS),
        "base_basis_names": [nm for nm, _, _ in BASE_BASIS],
        "dev_discovery_seeds": list(DEV_SEEDS[:2]),
        "dev_preflight_seed": DEV_SEEDS[2],
        "test_seeds": test_seeds,
        "n_test_seeds": N_TEST_SEEDS,
        "probe_k": PROBE_K,
        "lineages": {
            L: {
                "description": LINEAGES[L]["description"],
                "expected_schema": LINEAGES[L]["expected_schema"],
                "g1_train": [n for n, _ in LINEAGES[L]["g1_train"]],
                "t2_linear": [n for n, _ in LINEAGES[L]["t2_linear"]],
                "t3_schema_transfer": [n for n, _ in LINEAGES[L]["t3_schema_transfer"]],
                "t4_schema_mismatch": [n for n, _ in LINEAGES[L]["t4_schema_mismatch"]],
                "t5_depth3": [n for n, _ in LINEAGES[L]["t5_depth3"]],
            }
            for L in ("A", "B")
        },
        "non_composable_controls": [n for n, _ in NON_COMPOSABLE],
        "frozen_g1_discovery": clean_disc,
        "hypotheses": {
            "H1": ("T1 replication + deduplication + efficiency: QUOTIENT_G1 solve>=0.95, "
                   "BASELINE<=0.05, zero commutative duplicates (3/3 per lineage), "
                   "quotient_ops <= 0.80*precomp_brute and <= 0.15*prim28_honest, "
                   "and T4 QUOTIENT_COLD <= 0.50*PRECOMP_BRUTE"),
            "H2": ("T2 zero-shot linear transfer: G1_LINEAR_TRANSFER>=0.95, BASELINE_LIN<=0.05, "
                   "SINGLE_TERM_G1<=0.05, WRONG_LINEAGE_PRIM<=0.05, Holm p<0.001"),
            "H3": ("T3 lineage-specific schema transfer + object-level boundary: "
                   "Lineage A induces SELF_DIAG & Lineage B induces FIXED_FACTOR:sum_sq; "
                   "G1_TERMS_ONLY<=0.05; SCHEMA_ONLY>=0.95; CROSS_LINEAGE_SCHEMA_ONLY<=0.05; "
                   "SCHEMA_GUIDED>=0.95 at <=0.60x QUOTIENT_COLD and <=0.45x PRECOMP_BRUTE ops, "
                   "Holm p<0.001"),
            "H4": ("T4 schema-mismatch robustness: SCHEMA_ONLY<=0.05, SCHEMA_GUIDED>=0.95 "
                   "at <=1.40x QUOTIENT_COLD ops and <=0.60x PRECOMP_BRUTE ops"),
            "H5": ("T5 depth-3 recursive compounding vs compute-matched controls: "
                   "RECURSIVE_G2_QUOTIENT>=0.95, NONREC_G1_QUOTIENT<=0.05, WRONG_LINEAGE_G2<=0.05, "
                   "NONREC_D3_1X_MATCHED<=0.10, NONREC_D3_5X_COMPUTE<=0.35, "
                   "RANDOM_COMPOSE_C1_1X<=0.25, Holm p<0.001 for all three contrasts"),
            "H6": "T6 non-composable negative controls: 0 solves and 0 false positives across ALL arms",
            "H7": "Global soundness: 0 hidden-wrong false accepts across all families & arms, CP95 upper<=0.01",
        },
        "decision": (
            "ALGEBRAIC_INVENTION_TRANSFER_AND_RECURSION_SUPPORTED iff H1..H7; "
            "PARTIAL iff H1,H6,H7 and at least one of H2,H3,H5; else NOT_SUPPORTED."
        ),
        "compute_policy": (
            "Every candidate evaluation, divisibility/quotient/mul op, index lookup, Cramer step, "
            "and visible verification check charged +1 to ops. hidden_eval strictly isolated."
        ),
        "randomness_beacon": beacon,
        "code_hashes": {
            f: hashlib.sha256((REPO / f).read_bytes()).hexdigest()
            for f in (
                "cain/meta_evo_v10/prim29_algebraic_invention.py",
                "cain/meta_evo_v10/basis_invention.py",
                "cain/meta_evo_v10/prereg_guard.py",
            )
        },
        "external_replications": 0,
    }

    pp = freeze(OUT / "PRIM29_PREREGISTRATION.json", pre)
    ts_ok, tsa = tsr_stamp(pp)
    pre_sha = hashlib.sha256(pp.read_bytes()).hexdigest()
    print(f"Prereg frozen: {pre_sha[:16]} rfc3161={ts_ok} ({tsa}) seeds={test_seeds}", flush=True)

    # Step 5: Execute confirmatory evaluation on protected held-out test_seeds
    rows, dumped_tasks = evaluate_all_families(disc_A, disc_B, test_seeds, dump_tasks=True)
    ev = evaluate_hypotheses(disc_A, disc_B, rows)
    elapsed = round(time.time() - t0, 2)

    total_charged_ops = (
        ev["discovery_summary"]["quotient_ops_total"]
        + ev["discovery_summary"]["precomp_brute_ops_total"]
        + ev["discovery_summary"]["prim28_honest_ops_total"]
        + sum(r["ops"] for rr in rows.values() for r in rr)
    )

    res = {
        "schema": "cain42.rsi_prim29.results.v1",
        "organization": "FIRME AI CORPORATION",
        "status_line": STATUS,
        "study_id": pre["study_id"],
        "prereg_sha256": pre_sha,
        "rfc3161_verified": bool(ts_ok),
        "rfc3161_tsa": tsa,
        "test_seeds": test_seeds,
        "n_test_seeds": N_TEST_SEEDS,
        "frozen_g1_discovery": clean_disc,
        "discovery_summary": ev["discovery_summary"],
        "aggregate": ev["aggregate"],
        "paired_tests": ev["paired_tests"],
        "false_positives": ev["false_positives"],
        "flags": ev["flags"],
        "verdict": ev["verdict"],
        "total_charged_ops": total_charged_ops,
        "wall_seconds": elapsed,
        "model_calls": 0,
        "external_replications": 0,
    }

    (OUT / "PRIM29_RESULTS.json").write_text(json.dumps(res, indent=1) + "\n")
    (OUT / "PRIM29_ROWS.json").write_text(json.dumps({
        "schema": "cain42.rsi_prim29.rows.v1",
        "prereg_sha256": pre_sha,
        "test_seeds": test_seeds,
        "rows": rows,
    }, indent=1) + "\n")
    (OUT / "PRIM29_TASKS.json").write_text(json.dumps({
        "schema": "cain42.rsi_prim29.tasks.v1",
        "prereg_sha256": pre_sha,
        "tasks": dumped_tasks,
    }, separators=(",", ":")) + "\n")

    print(f"\n=== RSI-PRIM-29 CONFIRMATORY COMPLETE ({elapsed}s) ===")
    print("Discovery summary:", json.dumps(ev["discovery_summary"], indent=1))
    for fam, s in ev["aggregate"].items():
        print(f"\n[{fam}]")
        for arm, m in s.items():
            print(f"  {arm:26s} solve={m['solve_rate']:.4f} ({m['solved']:3d}/{m['n']:3d}) "
                  f"CI={m['solve_wilson_95ci']} mean_ops={m['mean_ops']:8.1f} fp={m['false_positives']}")
    print("\nPaired tests:", json.dumps(ev["paired_tests"], indent=1))
    print("False positives:", ev["false_positives"])
    print("Flags:", ev["flags"])
    print("VERDICT:", ev["verdict"])
    print("Total charged ops:", total_charged_ops)


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "pilot"
    if mode == "pilot":
        run_pilot()
    elif mode == "run":
        run_confirmatory()
    else:
        print("Usage: prim29_algebraic_invention.py [pilot|run]")
        sys.exit(2)
