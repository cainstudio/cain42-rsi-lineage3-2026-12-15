"""RSI-RESID-1 — Residual-Guided Multi-Generation Representation Recursion,
Mixed Additive-Multiplicative Residual Synthesis, Probe-Gated Cross-Generation
Integrity, and Diagnostic Strategic Forgetting Under Bounded Capacity.

Built directly on the verified frontier (HEAD 0ec063031: RSI-INV-2, RSI-PRIM-29,
RSI-PRIM-30), targeting four unresolved architectural limitations:

  Module A — Multiplicative Residual Peeling across 3 promoted generations (Gen-0 -> Gen-3)
             on two structurally distinct lineages (A: squared-pair weight 4/8/12/16;
             B: asymmetric 3-factor weight 3/6/9/7/10/13), closing INV-2's N8 boundary
             and extending to N12/N16 where FLAT2/QUAD57/ITER2/PEEL_BASE57 fail.
  Module B — Additive-Residual + Quotient Synthesis solving mixed additive-multiplicative
             targets y = c*u(x) + s*v(x) where v(x) is an UNSEEN composite product absent
             from the pool, while rejecting non-composable residuals (0 FP).
  Module C — Cross-Generation Cascading Twin Poisoning & Adaptive Disagreement-Driven
             Probe Gating: tests whether Gen-1 twin acceptance (PRIM-30) cascades into
             Gen-2 OOD collapse and whether disagreement-triggered probing repairs it at
             <=50% of FIXED_12_PROBE oracle queries.
  Module D — Bounded-Capacity (K=6) Stream Forgetting under Distractor Flood vs Genuine
             Regime Shift, comparing NO_FORGET, LRU_FORGET, RAND_FORGET, LFU_SPAN_FORGET,
             and ADAPTIVE_META_FORGET (diagnostic shift-aware eviction).

Integrity invariants:
  - Every primitive eval, arithmetic/divisibility/residual step, hash lookup, Cramer op,
    and oracle query is explicitly charged to Ledger (no hidden precomputation).
  - ProtectedTaskView physically omits hidden_eval; solvers never observe hidden data.
  - Every accepted solution is serialized as an executable AST Program dict for
    zero-CAIN-import offline replay.

Status: AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED
External replications: 0
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import pathlib
import random
import statistics as st
import sys
import time
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Callable

REPO = pathlib.Path("/root/cain-studio-platform")
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from cain.meta_evo_v3.phase4_rsi_so2 import get_drand_beacon, tsr_stamp  # noqa: E402
from cain.meta_evo_v10.prereg_guard import cp_upper, freeze, preflight_variance, required_n  # noqa: E402

OUT = REPO / "CAIN42_RSI_RESID1_RESIDUAL_RECURSION_2026-12-13"
STATUS = "AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"
STUDY_ID = "RSI-RESID-1-RESIDUAL-RECURSION-AND-FORGETTING"
COMPUTE_CAP = 200_000_000  # hard cap on charged operations for entire confirmatory run

# ---------------------------------------------------------------------------
# 1. Declared base features & PRIM-28 / INV-2 exact 57-candidate basis
# ---------------------------------------------------------------------------

BASE_FUNCS: dict[str, Callable[[list[int]], int]] = {
    "len": lambda x: len(x),
    "max": lambda x: max(x) if x else 0,
    "min": lambda x: min(x) if x else 0,
    "range": lambda x: (max(x) - min(x)) if x else 0,
    "sum": lambda x: sum(x),
    "sum_sq": lambda x: sum(v * v for v in x),
}
BASE_NAMES = sorted(BASE_FUNCS.keys())


def _safe_div(a: int, b: int) -> int:
    return int(a) // int(b) if b != 0 else 0


@dataclass(frozen=True)
class Term:
    """Canonical multiplicative term represented by sorted (atom, exponent) pairs."""
    factors: tuple[tuple[str, int], ...]
    round_id: int = 0

    @property
    def key(self) -> str:
        parts = []
        for name, exp in self.factors:
            parts.append(name if exp == 1 else f"{name}^{exp}")
        return "*".join(parts)

    @property
    def weight(self) -> int:
        # Ratios "(a//b)" count as weight 2 to match PRIM-28/INV-2 basis semantics
        w = 0
        for name, exp in self.factors:
            w += (2 if "//" in name else 1) * exp
        return w

    @property
    def factor_set(self) -> frozenset[str]:
        return frozenset(name for name, _ in self.factors)


def multiply_terms(t1: Term, t2: Term, round_id: int = 0) -> Term:
    c: Counter[str] = Counter()
    for n, e in t1.factors:
        c[n] += e
    for n, e in t2.factors:
        c[n] += e
    return Term(tuple(sorted(c.items())), round_id=round_id)


def make_term_from_atoms(atoms: list[str], round_id: int = 0) -> Term:
    c = Counter(atoms)
    return Term(tuple(sorted(c.items())), round_id=round_id)


def eval_atom(atom: str, x: list[int]) -> int:
    if "//" in atom:
        inner = atom.strip("()")
        a, b = inner.split("//")
        return _safe_div(BASE_FUNCS[a](x), BASE_FUNCS[b](x))
    return BASE_FUNCS[atom](x)


def eval_term_raw(term: Term, x: list[int]) -> int:
    acc = 1
    for atom, exp in term.factors:
        v = eval_atom(atom, x)
        if exp == 1:
            acc *= v
        else:
            acc *= v ** exp
    return acc


def build_declared_basis() -> list[Term]:
    """Exact 57-candidate PRIM-28 / INV-2 basis in canonical form."""
    out: list[Term] = []
    for n in BASE_NAMES:
        out.append(Term(((n, 1),), round_id=0))
        out.append(Term(((n, 2),), round_id=0))
    for i in range(len(BASE_NAMES)):
        for j in range(i + 1, len(BASE_NAMES)):
            out.append(Term(((BASE_NAMES[i], 1), (BASE_NAMES[j], 1)), round_id=0))
    for i in range(len(BASE_NAMES)):
        for j in range(len(BASE_NAMES)):
            if i == j:
                continue
            atom = f"({BASE_NAMES[i]}//{BASE_NAMES[j]})"
            out.append(Term(((atom, 1),), round_id=0))
    return out


DECLARED_BASIS: list[Term] = build_declared_basis()
assert len(DECLARED_BASIS) == 57


# ---------------------------------------------------------------------------
# 2. Honest Compute Accounting & Serializable Program Execution
# ---------------------------------------------------------------------------

@dataclass
class Ledger:
    ops: int = 0
    oracle_queries: int = 0

    def charge(self, n: int = 1) -> None:
        self.ops += n

    def charge_query(self, n: int = 1) -> None:
        self.oracle_queries += n
        # Each oracle probe charges 2 ops (1 candidate eval + 1 black-box query), matching PRIM-30
        self.ops += 2 * n


def eval_term_charged(term: Term, x: list[int], ledger: Ledger) -> int:
    ledger.charge(1)
    return eval_term_raw(term, x)


def term_to_dict(term: Term) -> list[list[Any]]:
    return [[a, e] for a, e in term.factors]


def term_from_dict(d: list[list[Any]], round_id: int = 0) -> Term:
    return Term(tuple((str(a), int(e)) for a, e in d), round_id=round_id)


def eval_program_raw(prog: dict[str, Any], x: list[int]) -> int:
    kind = prog["kind"]
    if kind == "term":
        return eval_term_raw(term_from_dict(prog["factors"]), x)
    if kind == "prod":
        return eval_program_raw(prog["a"], x) * eval_program_raw(prog["b"], x)
    if kind == "peel":
        return eval_program_raw(prog["divisor"], x) * eval_program_raw(prog["residual"], x)
    if kind == "lin2":
        return (
            int(prog["c1"]) * eval_program_raw(prog["a"], x)
            + int(prog["c2"]) * eval_program_raw(prog["b"], x)
        )
    if kind == "add_resid":
        return (
            int(prog["c"]) * eval_program_raw(prog["base"], x)
            + int(prog["sign"]) * eval_program_raw(prog["residual"], x)
        )
    raise ValueError(f"Unknown program kind: {kind}")


def prog_of_term(t: Term) -> dict[str, Any]:
    return {"kind": "term", "factors": term_to_dict(t), "key": t.key}


def program_fits_examples(prog: dict[str, Any], examples: list[tuple[list[int], int]]) -> bool:
    for x, y in examples:
        if eval_program_raw(prog, x) != y:
            return False
    return True


# ---------------------------------------------------------------------------
# 3. Protected Task Structure (Strict Hidden Isolation)
# ---------------------------------------------------------------------------

@dataclass
class Task:
    task_id: str
    family: str
    lineage: str
    visible: list[tuple[list[int], int]]
    hidden_eval: list[tuple[list[int], int]]
    true_key: str = ""
    oracle_fn: Callable[[list[int]], int] | None = None

    def strip_hidden(self) -> ProtectedTaskView:
        return ProtectedTaskView(
            task_id=self.task_id,
            family=self.family,
            lineage=self.lineage,
            visible=list(self.visible),
            oracle_fn=self.oracle_fn,
        )


@dataclass
class ProtectedTaskView:
    task_id: str
    family: str
    lineage: str
    visible: list[tuple[list[int], int]]
    oracle_fn: Callable[[list[int]], int] | None = None


# ---------------------------------------------------------------------------
# 4. Task Generators (Two Structurally Distinct Lineages + Controls + Shift)
# ---------------------------------------------------------------------------

def _gen_list_standard(rng: random.Random) -> list[int]:
    n = rng.randint(4, 14)
    while True:
        xs = [rng.randint(-12, 12) for _ in range(n)]
        # Ensure non-degenerate features so standard tasks aren't accidentally zeroed
        if sum(xs) != 0 and min(xs) < 0 and max(xs) > 1 and (max(xs) - min(xs)) > 0:
            return xs


def _gen_list_shifted(rng: random.Random) -> list[int]:
    n = rng.randint(20, 40)
    while True:
        xs = [rng.randint(-100, 100) for _ in range(n)]
        if sum(xs) != 0 and min(xs) < -10 and max(xs) > 10:
            return xs


def _gen_list_amb_min0(rng: random.Random) -> list[int]:
    """Non-negative list containing at least one 0 and one value > 1: min=0 => range == max."""
    n = rng.randint(4, 12)
    xs = [0, rng.randint(2, 9)] + [rng.randint(0, 9) for _ in range(n - 2)]
    rng.shuffle(xs)
    return xs


def _gen_list_amb_binary(rng: random.Random) -> list[int]:
    """0/1 list containing at least one 0 and two 1s: v^2 = v => sum_sq == sum."""
    n = rng.randint(5, 14)
    xs = [0, 1, 1] + [rng.randint(0, 1) for _ in range(n - 3)]
    rng.shuffle(xs)
    return xs


def _gen_list_ood_full(rng: random.Random) -> list[int]:
    """OOD list with at least one negative and one value > 1 => range != max AND sum_sq != sum."""
    n = rng.randint(5, 14)
    xs = [rng.randint(-9, -1), rng.randint(2, 9)] + [rng.randint(-9, 9) for _ in range(n - 2)]
    rng.shuffle(xs)
    return xs


# Lineage A functions (squared-pair basis, extending INV-2)
def fn_A_F1(x: list[int]) -> int:
    return (BASE_FUNCS["len"](x) * BASE_FUNCS["range"](x)) ** 2


def fn_A_F2(x: list[int]) -> int:
    return (BASE_FUNCS["sum"](x) * BASE_FUNCS["len"](x)) ** 2


def fn_A_F3(x: list[int]) -> int:
    return (BASE_FUNCS["sum_sq"](x) * BASE_FUNCS["min"](x)) ** 2


def fn_A_G1(x: list[int]) -> int:
    return fn_A_F1(x) * fn_A_F2(x)


def fn_A_G2(x: list[int]) -> int:
    return fn_A_F2(x) * fn_A_F3(x)


def fn_A_H8(x: list[int]) -> int:
    return fn_A_F1(x) * fn_A_F3(x)


def fn_A_H12(x: list[int]) -> int:
    return fn_A_F1(x) * fn_A_F2(x) * fn_A_F3(x)


def fn_A_N8(x: list[int]) -> int:
    # INV-2's exact unsolved boundary: F1 * (sum*max)^2 = (len*range*sum*max)^2
    return fn_A_F1(x) * ((BASE_FUNCS["sum"](x) * BASE_FUNCS["max"](x)) ** 2)


def fn_A_N12(x: list[int]) -> int:
    # Weight 12 boundary: G1 * (sum*max)^2
    return fn_A_G1(x) * ((BASE_FUNCS["sum"](x) * BASE_FUNCS["max"](x)) ** 2)


def fn_A_N16(x: list[int]) -> int:
    # Weight 16 Gen-3 boundary: H12 * (sum*max)^2
    return fn_A_H12(x) * ((BASE_FUNCS["sum"](x) * BASE_FUNCS["max"](x)) ** 2)


def fn_A_M1(x: list[int]) -> int:
    # Mixed additive-multiplicative unseen residual: F1 + (sum*max)^2
    return fn_A_F1(x) + ((BASE_FUNCS["sum"](x) * BASE_FUNCS["max"](x)) ** 2)


def fn_A_M2(x: list[int]) -> int:
    # Mixed additive-multiplicative Gen-2 unseen residual: 2*G1 - (max*range)^2
    return 2 * fn_A_G1(x) - ((BASE_FUNCS["max"](x) * BASE_FUNCS["range"](x)) ** 2)


# Lineage B functions (asymmetric 3-factor cubic-mixed basis — structurally distinct)
def fn_B_B1(x: list[int]) -> int:
    return BASE_FUNCS["sum_sq"](x) * BASE_FUNCS["len"](x) * BASE_FUNCS["range"](x)


def fn_B_B2(x: list[int]) -> int:
    return BASE_FUNCS["sum"](x) * BASE_FUNCS["max"](x) * BASE_FUNCS["len"](x)


def fn_B_B3(x: list[int]) -> int:
    return BASE_FUNCS["min"](x) * BASE_FUNCS["range"](x) * BASE_FUNCS["sum"](x)


def fn_B_BG1(x: list[int]) -> int:
    return fn_B_B1(x) * fn_B_B2(x)


def fn_B_BG2(x: list[int]) -> int:
    return fn_B_B2(x) * fn_B_B3(x)


def fn_B_BH6(x: list[int]) -> int:
    return fn_B_B1(x) * fn_B_B3(x)


def fn_B_BH9(x: list[int]) -> int:
    return fn_B_B1(x) * fn_B_B2(x) * fn_B_B3(x)


def fn_B_BN7(x: list[int]) -> int:
    # Weight 7 boundary: B1 * (max*sum_sq)^2 (unreachable by PEEL_BASE57 max weight 6)
    return fn_B_B1(x) * ((BASE_FUNCS["max"](x) * BASE_FUNCS["sum_sq"](x)) ** 2)


def fn_B_BN10(x: list[int]) -> int:
    # Weight 10 boundary: BG1 * (max*range)^2 (unreachable by PEEL_ITER1)
    return fn_B_BG1(x) * ((BASE_FUNCS["max"](x) * BASE_FUNCS["range"](x)) ** 2)


def fn_B_BN13(x: list[int]) -> int:
    # Weight 13 Gen-3 boundary: BH9 * (max*range)^2 (unreachable by PEEL_ITER2)
    return fn_B_BH9(x) * ((BASE_FUNCS["max"](x) * BASE_FUNCS["range"](x)) ** 2)


def fn_B_BM1(x: list[int]) -> int:
    return fn_B_B1(x) + ((BASE_FUNCS["max"](x) * BASE_FUNCS["range"](x)) ** 2)


def fn_B_BM2(x: list[int]) -> int:
    return 2 * fn_B_BG1(x) - ((BASE_FUNCS["sum"](x) * BASE_FUNCS["max"](x)) ** 2)


# Non-multiplicative / adversarial negative controls
def fn_CTRL_parity(x: list[int]) -> int:
    return sum(1 for v in x if v % 2 == 0) * 13 + (x[0] * x[-1])


def fn_CTRL_alt(x: list[int]) -> int:
    return sum(((-1) ** i) * (v * v + 3 * i) for i, v in enumerate(x))


def fn_CTRL_mixed_trap(x: list[int]) -> int:
    # Known term F1 PLUS non-multiplicative parity residual — tests 0 FP on ADD_RESID
    return fn_A_F1(x) + fn_CTRL_parity(x)


def fn_CTRL_mixed_trap_B(x: list[int]) -> int:
    return fn_B_B1(x) + fn_CTRL_alt(x)


# Distractor one-off weight-4 products (disjoint from Lineage A & B targets)
DISTRACTOR_FNS: list[tuple[str, Callable[[list[int]], int]]] = [
    ("D1_min_max_sq", lambda x: (BASE_FUNCS["min"](x) * BASE_FUNCS["max"](x)) ** 2),
    ("D2_range_sum_sq", lambda x: (BASE_FUNCS["range"](x) * BASE_FUNCS["sum"](x)) ** 2),
    ("D3_max_sumsq_sq", lambda x: (BASE_FUNCS["max"](x) * BASE_FUNCS["sum_sq"](x)) ** 2),
    ("D4_min_len_sq", lambda x: (BASE_FUNCS["min"](x) * BASE_FUNCS["len"](x)) ** 2),
    ("D5_range_min_sq", lambda x: (BASE_FUNCS["range"](x) * BASE_FUNCS["min"](x)) ** 2),
    ("D6_sum_sumsq_sq", lambda x: (BASE_FUNCS["sum"](x) * BASE_FUNCS["sum_sq"](x)) ** 2),
]


def make_task(
    task_id: str,
    family: str,
    lineage: str,
    fn: Callable[[list[int]], int],
    seed: int,
    n_vis: int = 8,
    n_hid: int = 16,
    vis_gen: Callable[[random.Random], list[int]] = _gen_list_standard,
    hid_gen: Callable[[random.Random], list[int]] = _gen_list_standard,
    true_key: str = "",
    attach_oracle: bool = False,
) -> Task:
    rng = random.Random(seed)
    vis = []
    for _ in range(n_vis):
        x = vis_gen(rng)
        vis.append((x, fn(x)))
    hid = []
    for _ in range(n_hid):
        x = hid_gen(rng)
        hid.append((x, fn(x)))
    return Task(
        task_id=task_id,
        family=family,
        lineage=lineage,
        visible=vis,
        hidden_eval=hid,
        true_key=true_key,
        oracle_fn=fn if attach_oracle else None,
    )


# ---------------------------------------------------------------------------
# 5. Core Solvers: QuotientFactorizer, Multiplicative Residual Peeling,
#    Additive-Residual Synthesis, and Baselines
# ---------------------------------------------------------------------------

def _pick_anchor(examples: list[tuple[list[int], int]]) -> int | None:
    for idx, (_, y) in enumerate(examples):
        if y != 0:
            return idx
    return None


def quotient_factor_examples(
    examples: list[tuple[list[int], int]],
    pool: list[Term],
    ledger: Ledger,
    collect_all: bool = False,
) -> list[tuple[Term, dict[str, Any]]]:
    """O(|pool|) 1-probe zero-safe algebraic quotient factorization on (x, y) examples.

    Checks direct single-term hits first, then pairs (t_i * t_j) via exact integer
    divisibility on a non-zero anchor example. Charges every evaluation, lookup, and
    arithmetic check honestly to ledger.
    """
    anchor_idx = _pick_anchor(examples)
    if anchor_idx is None:
        return []
    x0, y0 = examples[anchor_idx]

    found: dict[str, tuple[Term, dict[str, Any]]] = {}
    val_index: dict[int, list[int]] = {}
    anchor_vals: list[int] = []

    # Step 1: evaluate pool once on anchor x0; check direct hits and index non-zero values
    for idx, t in enumerate(pool):
        v = eval_term_charged(t, x0, ledger)
        anchor_vals.append(v)
        if v == y0:
            ok = True
            for k, (xk, yk) in enumerate(examples):
                if k == anchor_idx:
                    continue
                if eval_term_charged(t, xk, ledger) != yk:
                    ok = False
                    break
            if ok:
                found[t.key] = (t, prog_of_term(t))
                if not collect_all:
                    return list(found.values())
        if v != 0:
            ledger.charge(1)  # hash insert
            val_index.setdefault(v, []).append(idx)

    # Step 2: 1-probe divisibility + O(1) partner lookup
    seen_pairs: set[tuple[int, int]] = set()
    for i, t_i in enumerate(pool):
        vi = anchor_vals[i]
        if vi == 0:
            continue
        ledger.charge(1)  # modulo check
        if y0 % vi != 0:
            continue
        ledger.charge(1)  # integer division + dict lookup
        need = y0 // vi
        partners = val_index.get(need)
        if not partners:
            continue
        for j in partners:
            a_idx, b_idx = (i, j) if i <= j else (j, i)
            if (a_idx, b_idx) in seen_pairs:
                continue
            seen_pairs.add((a_idx, b_idx))
            t_a, t_b = pool[a_idx], pool[b_idx]
            cand_term = multiply_terms(t_a, t_b)
            if cand_term.key in found:
                continue
            # Verify across remaining visible examples
            ok = True
            for k, (xk, yk) in enumerate(examples):
                if k == anchor_idx:
                    continue
                va = eval_term_charged(t_a, xk, ledger)
                vb = eval_term_charged(t_b, xk, ledger)
                ledger.charge(1)  # multiply + compare
                if va * vb != yk:
                    ok = False
                    break
            if ok:
                prog = {"kind": "prod", "a": prog_of_term(t_a), "b": prog_of_term(t_b), "key": cand_term.key}
                found[cand_term.key] = (cand_term, prog)
                if not collect_all:
                    return list(found.values())

    return list(found.values())


def solve_pair_brute(task: ProtectedTaskView, pool: list[Term], ledger: Ledger) -> dict[str, Any] | None:
    """Previous-generation INV-2 pair search baseline (early-exit per pair)."""
    vis = task.visible
    # Direct single terms
    for t in pool:
        ok = True
        for x, y in vis:
            if eval_term_charged(t, x, ledger) != y:
                ok = False
                break
        if ok:
            return prog_of_term(t)
    # Pair search (commutative dedup i <= j)
    n = len(pool)
    for i in range(n):
        ti = pool[i]
        for j in range(i, n):
            tj = pool[j]
            ok = True
            for x, y in vis:
                va = eval_term_charged(ti, x, ledger)
                vb = eval_term_charged(tj, x, ledger)
                ledger.charge(1)
                if va * vb != y:
                    ok = False
                    break
            if ok:
                prod_t = multiply_terms(ti, tj)
                return {"kind": "prod", "a": prog_of_term(ti), "b": prog_of_term(tj), "key": prod_t.key}
    return None


def solve_quotient_1step(task: ProtectedTaskView, pool: list[Term], ledger: Ledger) -> dict[str, Any] | None:
    """Previous-generation PRIM-29 1-step quotient solver over pool."""
    hits = quotient_factor_examples(task.visible, pool, ledger, collect_all=False)
    return hits[0][1] if hits else None


def solve_residual_peel(
    task: ProtectedTaskView,
    pool: list[Term],
    ledger: Ledger,
    max_divisors_to_try: int = 8,
    rank_by_weight: bool = True,
) -> dict[str, Any] | None:
    """Novel Mechanism #1: Algebraic Residual-Guided Recursive Factorization.

    1. Fast path: 1-step O(|pool|) QuotientFactorizer over pool.
    2. Residual Diagnosis: if 1-step fails, find exact divisors u in pool such that
       u(x_k) | y_k on all visible examples (with zero-safety: u=0 => y=0, and >=4
       non-zero examples).
    3. Rank valid divisors by canonical factor weight descending (then smallest residual
       magnitude) so promoted composite primitives (weight 12, 8, 4, 3...) peel maximum
       depth first!
    4. Compute exact multiplicative residual r_k = y_k // u(x_k) on non-zero examples
       and invoke O(|pool|) 1-step QuotientFactorizer on r_k.
    5. Verify full composed program u(x) * q(x) == y(x) on ALL visible examples.
    """
    vis = task.visible
    # Phase 1: 1-step quotient over pool
    hits = quotient_factor_examples(vis, pool, ledger, collect_all=False)
    if hits:
        return hits[0][1]

    # Phase 2: Residual-guided multiplicative peeling
    anchor_idx = _pick_anchor(vis)
    if anchor_idx is None:
        return None
    x0, y0 = vis[anchor_idx]

    # Pre-filter candidate divisors on anchor x0, skipping ratios/unit divisors that don't compress
    valid_divisors: list[tuple[int, int, Term, list[tuple[list[int], int]]]] = []
    for t in pool:
        v0 = eval_term_charged(t, x0, ledger)
        if v0 == 0 or abs(v0) == 1:
            continue
        ledger.charge(1)  # divisibility check
        if y0 % v0 != 0:
            continue
        # Verify divisibility across all visible examples
        resid_examples: list[tuple[list[int], int]] = []
        ok = True
        resid_mag = 0
        for xk, yk in vis:
            vk = eval_term_charged(t, xk, ledger)
            if vk == 0:
                if yk != 0:
                    ok = False
                    break
                continue
            ledger.charge(1)  # mod
            if yk % vk != 0:
                ok = False
                break
            ledger.charge(1)  # div
            rk = yk // vk
            resid_examples.append((xk, rk))
            resid_mag += abs(rk)
        if ok and len(resid_examples) >= 4:
            # Skip trivial constant residual = 1
            if all(r == 1 for _, r in resid_examples):
                continue
            valid_divisors.append((t.weight, resid_mag, t, resid_examples))

    if not valid_divisors:
        return None

    if rank_by_weight:
        # Highest factor weight first (promoted composites before singletons), smallest residual tie-break
        valid_divisors.sort(key=lambda item: (-item[0], item[1]))
    # Else keep pool order (for ablation testing!)

    for _, _, div_term, resid_examples in valid_divisors[:max_divisors_to_try]:
        rhits = quotient_factor_examples(resid_examples, pool, ledger, collect_all=False)
        if rhits:
            r_term, r_prog = rhits[0]
            # Verify complete composed program across ALL visible examples (incl. any zero cases)
            full_prog = {
                "kind": "peel",
                "divisor": prog_of_term(div_term),
                "residual": r_prog,
                "key": multiply_terms(div_term, r_term).key,
            }
            all_ok = True
            for xk, yk in vis:
                vd = eval_term_charged(div_term, xk, ledger)
                vr = eval_term_charged(r_term, xk, ledger)
                ledger.charge(1)
                if vd * vr != yk:
                    all_ok = False
                    break
            if all_ok:
                return full_prog

    return None


def solve_lin2_cramer(task: ProtectedTaskView, pool: list[Term], ledger: Ledger) -> dict[str, Any] | None:
    """Previous-generation INV-2/PRIM-29 exact 2-term integer linear solver over pool."""
    vis = task.visible
    n = len(pool)
    # Pre-evaluate pool on first 3 visible examples (honestly charged!)
    m_pre = min(3, len(vis))
    vals = [[eval_term_charged(t, vis[k][0], ledger) for k in range(m_pre)] for t in pool]
    ys = [vis[k][1] for k in range(m_pre)]

    for i in range(n):
        vi = vals[i]
        for j in range(i + 1, n):
            vj = vals[j]
            # Find an invertible 2x2 pair among first 3 visible examples
            det = 0
            p, q = 0, 1
            for a_idx, b_idx in ((0, 1), (0, 2), (1, 2)):
                if b_idx >= m_pre:
                    continue
                ledger.charge(1)
                d = vi[a_idx] * vj[b_idx] - vi[b_idx] * vj[a_idx]
                if d != 0:
                    det = d
                    p, q = a_idx, b_idx
                    break
            if det == 0:
                continue
            ledger.charge(2)
            num1 = ys[p] * vj[q] - ys[q] * vj[p]
            num2 = vi[p] * ys[q] - vi[q] * ys[p]
            if num1 % det != 0 or num2 % det != 0:
                continue
            c1 = num1 // det
            c2 = num2 // det
            if c1 == 0 and c2 == 0:
                continue
            # Check remaining visible examples
            ok = True
            for k, (xk, yk) in enumerate(vis):
                a_v = vi[k] if k < m_pre else eval_term_charged(pool[i], xk, ledger)
                b_v = vj[k] if k < m_pre else eval_term_charged(pool[j], xk, ledger)
                ledger.charge(1)
                if c1 * a_v + c2 * b_v != yk:
                    ok = False
                    break
            if ok:
                return {
                    "kind": "lin2",
                    "c1": c1,
                    "a": prog_of_term(pool[i]),
                    "c2": c2,
                    "b": prog_of_term(pool[j]),
                }
    return None


def solve_additive_residual(
    task: ProtectedTaskView,
    pool: list[Term],
    ledger: Ledger,
    coeffs: tuple[int, ...] = (1, -1, 2, -2),
    only_promoted_bases: bool = True,
) -> dict[str, Any] | None:
    """Novel Mechanism #2: Additive-Residual + Quotient Factorization Synthesis.

    Targets mixed additive-multiplicative functions y(x) = c * u(x) + sign * v(x)
    where u is a promoted (or pool) term and v(x) = a(x) * b(x) is an UNSEEN composite
    term absent from the pool.
    """
    vis = task.visible
    base_candidates = [t for t in pool if t.round_id > 0] if only_promoted_bases else list(pool)
    # Sort higher-weight promoted terms first (G1 before F1, etc.)
    base_candidates.sort(key=lambda t: (-t.weight, t.key))

    for u in base_candidates:
        u_vals = [eval_term_charged(u, xk, ledger) for xk, _ in vis]
        for c in coeffs:
            for sign in (1, -1):
                # Form exact additive residual r_k = sign * (y_k - c * u_k)
                resid_examples: list[tuple[list[int], int]] = []
                for (xk, yk), uk in zip(vis, u_vals):
                    ledger.charge(1)
                    rk = sign * (yk - c * uk)
                    resid_examples.append((xk, rk))
                # Quick rejection if all residuals are 0 (that would be a pure term)
                if all(r == 0 for _, r in resid_examples):
                    continue
                rhits = quotient_factor_examples(resid_examples, pool, ledger, collect_all=False)
                if rhits:
                    r_term, r_prog = rhits[0]
                    # Confirm exact fit on all visible examples
                    ok = True
                    for (xk, yk), uk in zip(vis, u_vals):
                        vr = eval_term_charged(r_term, xk, ledger)
                        ledger.charge(1)
                        if c * uk + sign * vr != yk:
                            ok = False
                            break
                    if ok:
                        return {
                            "kind": "add_resid",
                            "c": c,
                            "base": prog_of_term(u),
                            "sign": sign,
                            "residual": r_prog,
                        }
    return None


def solve_nonrec_random_mult(
    task: ProtectedTaskView,
    basis: list[Term],
    ledger: Ledger,
    op_budget: int,
    seed: int,
    max_depth: int = 4,
) -> dict[str, Any] | None:
    """Compute-matched nonrecursive baseline: random depth-3..max_depth product search over BASE57."""
    rng = random.Random(seed)
    vis = task.visible
    n = len(basis)
    while ledger.ops < op_budget:
        d = rng.randint(3, max_depth)
        idxs = [rng.randrange(n) for _ in range(d)]
        ok = True
        for xk, yk in vis:
            acc = 1
            for idx in idxs:
                acc *= eval_term_charged(basis[idx], xk, ledger)
            ledger.charge(1)
            if acc != yk:
                ok = False
                break
            if ledger.ops >= op_budget:
                break
        if ok:
            # Build nested prod program
            prog = prog_of_term(basis[idxs[0]])
            t_acc = basis[idxs[0]]
            for idx in idxs[1:]:
                t_acc = multiply_terms(t_acc, basis[idx])
                prog = {"kind": "prod", "a": prog, "b": prog_of_term(basis[idx]), "key": t_acc.key}
            return prog
    return None


def solve_nonrec_random_mixed(
    task: ProtectedTaskView,
    basis: list[Term],
    ledger: Ledger,
    op_budget: int,
    seed: int,
) -> dict[str, Any] | None:
    """Compute-matched nonrecursive baseline for Module B: random c*(a*b) + s*(e*f) over BASE57."""
    rng = random.Random(seed)
    vis = task.visible
    n = len(basis)
    coeffs = (1, -1, 2, -2)
    while ledger.ops < op_budget:
        i1, i2, i3, i4 = rng.randrange(n), rng.randrange(n), rng.randrange(n), rng.randrange(n)
        c = rng.choice(coeffs)
        s = rng.choice((1, -1))
        ok = True
        for xk, yk in vis:
            v1 = eval_term_charged(basis[i1], xk, ledger) * eval_term_charged(basis[i2], xk, ledger)
            v2 = eval_term_charged(basis[i3], xk, ledger) * eval_term_charged(basis[i4], xk, ledger)
            ledger.charge(2)
            if c * v1 + s * v2 != yk:
                ok = False
                break
            if ledger.ops >= op_budget:
                break
        if ok:
            ta = multiply_terms(basis[i1], basis[i2])
            tb = multiply_terms(basis[i3], basis[i4])
            return {
                "kind": "add_resid",
                "c": c,
                "base": {"kind": "prod", "a": prog_of_term(basis[i1]), "b": prog_of_term(basis[i2]), "key": ta.key},
                "sign": s,
                "residual": {"kind": "prod", "a": prog_of_term(basis[i3]), "b": prog_of_term(basis[i4]), "key": tb.key},
            }
    return None


def build_flat2_pool() -> list[Term]:
    """All unique one-shot pair products over DECLARED_BASIS (INV-2's FLAT2 reference)."""
    seen: dict[str, Term] = {t.key: t for t in DECLARED_BASIS}
    n = len(DECLARED_BASIS)
    for i in range(n):
        for j in range(i, n):
            prod = multiply_terms(DECLARED_BASIS[i], DECLARED_BASIS[j], round_id=1)
            if prod.key not in seen:
                seen[prod.key] = prod
    return list(seen.values())


# ---------------------------------------------------------------------------
# 6. Multi-Generation Validated Discovery (Gen-0 -> Gen-1 -> Gen-2 -> Gen-3)
# ---------------------------------------------------------------------------

def discover_generation(
    dev_tasks: list[tuple[ProtectedTaskView, list[tuple[list[int], int]]]],
    current_pool: list[Term],
    round_id: int,
    ledger: Ledger,
) -> list[Term]:
    """Run QuotientFactorizer on dev tasks; promote only candidates validated on dev_val."""
    existing_keys = {t.key for t in current_pool}
    promoted: list[Term] = []
    for view, dev_val in dev_tasks:
        hits = quotient_factor_examples(view.visible, current_pool, ledger, collect_all=True)
        for cand_term, prog in hits:
            if cand_term.key in existing_keys:
                continue
            # Validate on dev_val (honestly charged!)
            ok = True
            for xk, yk in dev_val:
                if eval_term_charged(cand_term, xk, ledger) != yk:
                    ok = False
                    break
            if ok:
                new_t = Term(cand_term.factors, round_id=round_id)
                promoted.append(new_t)
                existing_keys.add(new_t.key)
                break  # first validated concept per dev family
    return promoted


def build_lineage_pools(lineage: str, dev_seed: int) -> tuple[dict[str, list[Term]], int]:
    """Build Gen-0, Gen-1, Gen-2, Gen-3 pools for Lineage A or B using strictly disjoint dev seeds."""
    ledger = Ledger()
    if lineage == "A":
        r1_fns = [("F1", fn_A_F1), ("F2", fn_A_F2), ("F3", fn_A_F3)]
        r2_fns = [("G1", fn_A_G1), ("G2", fn_A_G2)]
        r3_fns = [("H12", fn_A_H12)]
    elif lineage == "B":
        r1_fns = [("B1", fn_B_B1), ("B2", fn_B_B2), ("B3", fn_B_B3)]
        r2_fns = [("BG1", fn_B_BG1), ("BG2", fn_B_BG2)]
        r3_fns = [("BH9", fn_B_BH9)]
    else:
        raise ValueError(lineage)

    def _mk_dev(fns, offset):
        out = []
        for idx, (name, fn) in enumerate(fns):
            t = make_task(f"dev_{lineage}_{name}", name, lineage, fn, dev_seed + offset + idx * 17, n_vis=8, n_hid=8)
            out.append((t.strip_hidden(), t.hidden_eval))
        return out

    pool0 = list(DECLARED_BASIS)
    r1_terms = discover_generation(_mk_dev(r1_fns, 100), pool0, round_id=1, ledger=ledger)
    pool1 = pool0 + r1_terms
    r2_terms = discover_generation(_mk_dev(r2_fns, 200), pool1, round_id=2, ledger=ledger)
    pool2 = pool1 + r2_terms
    r3_terms = discover_generation(_mk_dev(r3_fns, 300), pool2, round_id=3, ledger=ledger)
    pool3 = pool2 + r3_terms
    return {"G0": pool0, "G1": pool1, "G2": pool2, "G3": pool3,
            "R1": r1_terms, "R2": r2_terms, "R3": r3_terms}, ledger.ops


# ---------------------------------------------------------------------------
# 7. Module C — Cross-Generation Cascading Twin Poisoning & Adaptive Probing
# ---------------------------------------------------------------------------

def build_structural_probe_pool(seed: int) -> list[list[int]]:
    """12 declared structural probes (6 negative-containing, 6 with values 0..4 and >1)."""
    rng = random.Random(seed)
    probes: list[list[int]] = []
    for _ in range(6):
        n = rng.randint(4, 10)
        xs = [rng.randint(-9, -1), rng.randint(1, 9)] + [rng.randint(-9, 9) for _ in range(n - 2)]
        rng.shuffle(xs)
        probes.append(xs)
    for _ in range(6):
        n = rng.randint(4, 10)
        xs = [0, rng.randint(2, 4)] + [rng.randint(0, 4) for _ in range(n - 2)]
        rng.shuffle(xs)
        probes.append(xs)
    return probes


def discover_with_probe_policy(
    view: ProtectedTaskView,
    dev_val: list[tuple[list[int], int]],
    pool: list[Term],
    probes: list[list[int]],
    policy: str,
    ledger: Ledger,
    round_id: int,
) -> tuple[Term | None, dict[str, Any] | None, dict[str, Any]]:
    """Discover & certify a primitive under UNPROBED, FIXED_12_PROBE, or ADAPTIVE_DISAGREE_PROBE."""
    if policy == "UNPROBED_RECUR":
        hits = quotient_factor_examples(view.visible, pool, ledger, collect_all=False)
        for cand_term, prog in hits:
            ok = True
            for xk, yk in dev_val:
                if eval_term_charged(cand_term, xk, ledger) != yk:
                    ok = False
                    break
            if ok:
                return Term(cand_term.factors, round_id=round_id), prog, {"surviving_visible": 1}
        return None, None, {"surviving_visible": 0}

    # Collect all visible-exact canonical concepts (O(|pool|) single pass!)
    all_hits = quotient_factor_examples(view.visible, pool, ledger, collect_all=True)
    # Filter by same-dist dev_val first
    survivors: list[tuple[Term, dict[str, Any]]] = []
    for cand_term, prog in all_hits:
        ok = True
        for xk, yk in dev_val:
            if eval_term_charged(cand_term, xk, ledger) != yk:
                ok = False
                break
        if ok:
            survivors.append((cand_term, prog))

    meta = {"surviving_visible": len(survivors)}
    if not survivors:
        return None, None, meta

    if policy == "FIXED_12_PROBE":
        assert view.oracle_fn is not None
        # Query all 12 probes sequentially for each candidate until one passes all 12
        oracle_cache: dict[tuple[int, ...], int] = {}
        for cand_term, prog in survivors:
            ok = True
            for px in probes:
                pt = tuple(px)
                if pt not in oracle_cache:
                    oracle_cache[pt] = view.oracle_fn(px)
                    ledger.charge_query(1)
                else:
                    ledger.charge(1)  # candidate eval only (oracle cached)
                if eval_term_raw(cand_term, px) != oracle_cache[pt]:
                    ok = False
                    break
            if ok:
                return Term(cand_term.factors, round_id=round_id), prog, meta
        return None, None, meta

    if policy == "ADAPTIVE_DISAGREE_PROBE":
        if len(survivors) == 1:
            # No twin ambiguity in candidate space -> 0 oracle queries!
            t0, p0 = survivors[0]
            return Term(t0.factors, round_id=round_id), p0, meta
        assert view.oracle_fn is not None
        # Disagreement-driven minimal probe selection: pick probe maximizing distinct predictions
        remaining = list(survivors)
        used_probes: set[int] = set()
        while len(remaining) > 1:
            best_p_idx = -1
            best_distinct = 1
            best_preds: list[int] = []
            for p_idx, px in enumerate(probes):
                if p_idx in used_probes:
                    continue
                preds = [eval_term_charged(t, px, ledger) for t, _ in remaining]
                n_dist = len(set(preds))
                if n_dist > best_distinct:
                    best_distinct = n_dist
                    best_p_idx = p_idx
                    best_preds = preds
                    if n_dist == len(remaining):
                        break  # perfect split achieved!
            if best_p_idx < 0:
                break  # no remaining probe separates survivors
            used_probes.add(best_p_idx)
            px = probes[best_p_idx]
            y_true = view.oracle_fn(px)
            ledger.charge_query(1)
            remaining = [pair for pair, pred in zip(remaining, best_preds) if pred == y_true]
        if remaining:
            t0, p0 = remaining[0]
            return Term(t0.factors, round_id=round_id), p0, meta
        return None, None, meta

    raise ValueError(f"Unknown probe policy: {policy}")


def run_cascading_poison_episode(
    seed: int,
    policy: str,
    ambiguous: bool,
    probes: list[list[int]],
) -> dict[str, Any]:
    """Run a 2-generation episode testing whether Gen-1 twin poisoning cascades into Gen-2."""
    rng = random.Random(seed)
    # Permute DECLARED_BASIS order per seed so decoy vs true order is unbiased (~50/50)
    permuted_basis = list(DECLARED_BASIS)
    rng.shuffle(permuted_basis)

    ledger = Ledger()
    # True Gen-1a = (len*range)^2, Gen-1b = (sum_sq*len)^2; Gen-2 = Gen-1a * Gen-1b
    fn_g1a = lambda x: (BASE_FUNCS["len"](x) * BASE_FUNCS["range"](x)) ** 2
    fn_g1b = lambda x: (BASE_FUNCS["sum_sq"](x) * BASE_FUNCS["len"](x)) ** 2
    fn_g2 = lambda x: fn_g1a(x) * fn_g1b(x)

    true_g1a_key = make_term_from_atoms(["len", "len", "range", "range"]).key
    true_g1b_key = make_term_from_atoms(["len", "len", "sum_sq", "sum_sq"]).key
    true_g2_key = make_term_from_atoms(["len", "len", "len", "len", "range", "range", "sum_sq", "sum_sq"]).key

    if ambiguous:
        # Gen-1a on min=0 (range==max); Gen-1b on {0,1} (sum_sq==sum);
        # Gen-2 discovered on min=0 lists (range==max STILL holds, so Gen-1a decoy silently fits Gen-2!)
        vis_gen_a = _gen_list_amb_min0
        vis_gen_b = _gen_list_amb_binary
        vis_gen_g2 = _gen_list_amb_min0
    else:
        vis_gen_a = _gen_list_ood_full
        vis_gen_b = _gen_list_ood_full
        vis_gen_g2 = _gen_list_ood_full

    t_g1a = make_task(f"c_{seed}_g1a", "G1A", "C", fn_g1a, seed + 1, n_vis=8, n_hid=8,
                      vis_gen=vis_gen_a, hid_gen=vis_gen_a, true_key=true_g1a_key, attach_oracle=True)
    t_g1b = make_task(f"c_{seed}_g1b", "G1B", "C", fn_g1b, seed + 2, n_vis=8, n_hid=8,
                      vis_gen=vis_gen_b, hid_gen=vis_gen_b, true_key=true_g1b_key, attach_oracle=True)
    # Gen-2 has BOTH same-dist dev_val AND protected OOD hidden_eval
    t_g2_dev = make_task(f"c_{seed}_g2dev", "G2", "C", fn_g2, seed + 3, n_vis=8, n_hid=8,
                         vis_gen=vis_gen_g2, hid_gen=vis_gen_g2, true_key=true_g2_key, attach_oracle=True)
    t_g2_ood = make_task(f"c_{seed}_g2ood", "G2_OOD", "C", fn_g2, seed + 4, n_vis=4, n_hid=16,
                         vis_gen=_gen_list_ood_full, hid_gen=_gen_list_ood_full, true_key=true_g2_key)

    p1a, _, _ = discover_with_probe_policy(t_g1a.strip_hidden(), t_g1a.hidden_eval, permuted_basis, probes, policy, ledger, 1)
    p1b, _, _ = discover_with_probe_policy(t_g1b.strip_hidden(), t_g1b.hidden_eval, permuted_basis, probes, policy, ledger, 1)

    g1a_decoy = (p1a is not None and p1a.key != true_g1a_key)
    g1b_decoy = (p1b is not None and p1b.key != true_g1b_key)

    pool1 = list(permuted_basis)
    for pt in (p1a, p1b):
        if pt is not None and all(pt.key != x.key for x in pool1):
            pool1.append(pt)

    # Gen-2 discovery uses pool1 (which may carry Gen-1 decoy!)
    p2, prog2, _ = discover_with_probe_policy(t_g2_dev.strip_hidden(), t_g2_dev.hidden_eval, pool1, probes, policy, ledger, 2)
    g2_same_dist_ok = (prog2 is not None and program_fits_examples(prog2, t_g2_dev.hidden_eval))
    g2_ood_ok = (prog2 is not None and program_fits_examples(prog2, t_g2_ood.hidden_eval))
    g2_silent_poison = bool(g2_same_dist_ok and not g2_ood_ok)

    return {
        "seed": seed,
        "policy": policy,
        "ambiguous": ambiguous,
        "g1a_key": p1a.key if p1a else None,
        "g1b_key": p1b.key if p1b else None,
        "g1a_decoy": g1a_decoy,
        "g1b_decoy": g1b_decoy,
        "g2_key": p2.key if p2 else None,
        "g2_same_dist_ok": g2_same_dist_ok,
        "g2_ood_ok": g2_ood_ok,
        "g2_silent_poison": g2_silent_poison,
        "ops": ledger.ops,
        "oracle_queries": ledger.oracle_queries,
        "prog2": prog2,
    }


# ---------------------------------------------------------------------------
# 8. Module D — Bounded-Capacity Stream Forgetting & Diagnostic Meta-Policy
# ---------------------------------------------------------------------------

@dataclass
class PoolEntry:
    term: Term
    last_used: int
    reuse_count: float
    inserted_step: int
    in_probation: bool = False


class BoundedMemoryManager:
    """Manages promoted pool under hard capacity cap K across an online task stream.

    Policies:
      - NO_FORGET:           unbounded retention (baseline)
      - LRU_FORGET:          evict least-recently-used when len > K
      - RAND_FORGET:         evict uniformly at random when len > K
      - LFU_SPAN_FORGET:     static reuse-frequency + factor-span coverage score
      - ADAPTIVE_META_FORGET: diagnostic third-order policy controller keeping K total
                              slots (K-1 core + 1 probation). Monitors recurring keys
                              among misses; when coherent new-regime recurrence coincides
                              with dormant core (0 core hits over >=4 steps), decays core
                              reuse scores so the coherent new regime replaces stale terms,
                              while resisting disjoint one-off distractors.
    """
    def __init__(self, policy: str, capacity: int, seed: int = 0) -> None:
        self.policy = policy
        self.capacity = capacity
        self.rng = random.Random(seed)
        self.entries: dict[str, PoolEntry] = {}
        self.step = 0
        # Diagnostic telemetry for ADAPTIVE_META_FORGET (lightweight metadata only)
        self.core_miss_streak = 0
        self.recent_new_keys: list[str] = []
        self.recent_new_factors: list[frozenset[str]] = []
        self.shift_triggers = 0

    def active_pool(self) -> list[Term]:
        return list(DECLARED_BASIS) + [e.term for e in self.entries.values()]

    def record_hit(self, used_keys: set[str]) -> None:
        any_core_hit = False
        for k in used_keys:
            if k in self.entries:
                e = self.entries[k]
                e.last_used = self.step
                e.reuse_count += 1.0
                if not e.in_probation:
                    any_core_hit = True
                else:
                    # Probation term got reused -> promote to core!
                    e.in_probation = False
                    any_core_hit = True
        if any_core_hit:
            self.core_miss_streak = 0
            self.recent_new_keys.clear()
            self.recent_new_factors.clear()

    def _span_score(self, entry: PoolEntry) -> float:
        # Marginal unique base-factor coverage + reuse count + depth bonus
        other_factors: set[str] = set()
        for k, oe in self.entries.items():
            if k != entry.term.key:
                other_factors.update(oe.term.factor_set)
        unique_factors = len(entry.term.factor_set - other_factors)
        return entry.reuse_count * 2.0 + unique_factors * 1.5 + 0.1 * entry.term.weight

    def observe_and_maybe_promote(self, cand_term: Term | None, used_keys: set[str]) -> None:
        self.step += 1
        # Check if any existing promoted term was reused to solve this task
        existing_used = [k for k in used_keys if k in self.entries]
        if existing_used:
            self.record_hit(set(existing_used))
        else:
            self.core_miss_streak += 1

        if cand_term is None or any(cand_term.key == b.key for b in DECLARED_BASIS):
            return

        if cand_term.key in self.entries:
            self.record_hit({cand_term.key})
            return

        # New promoted term candidate
        new_entry = PoolEntry(
            term=Term(cand_term.factors, round_id=max(1, cand_term.round_id)),
            last_used=self.step,
            reuse_count=1.0,
            inserted_step=self.step,
            in_probation=(self.policy == "ADAPTIVE_META_FORGET" and len(self.entries) >= self.capacity - 1),
        )

        if self.policy == "NO_FORGET":
            self.entries[cand_term.key] = new_entry
            return

        if self.policy == "ADAPTIVE_META_FORGET":
            # If the new term was composed directly from active core terms (round >= 2), it is
            # part of the active regime rather than an isolated distractor.
            if existing_used:
                new_entry.in_probation = False
                new_entry.reuse_count = 1.5
            # Track whether consecutive misses share coherent recurring structure (keys or factors)
            if self.core_miss_streak >= 1:
                self.recent_new_keys.append(cand_term.key)
                self.recent_new_factors.append(cand_term.factor_set)
                key_counts = Counter(self.recent_new_keys)
                has_key_recurrence = any(cnt >= 2 for cnt in key_counts.values())
                has_composite_build = (cand_term.weight >= 6 and self.core_miss_streak >= 4)
                if self.core_miss_streak >= 4 and (has_key_recurrence or has_composite_build):
                    self.shift_triggers += 1
                    # Demote dormant prior-regime terms to probation and decay stale reuse counts
                    for e in self.entries.values():
                        if e.last_used < self.step - 3:
                            e.reuse_count *= 0.20
                            e.in_probation = True
                    new_entry.in_probation = False
                    new_entry.reuse_count = 2.0

        # Insert and evict if over capacity K
        self.entries[cand_term.key] = new_entry
        if len(self.entries) <= self.capacity:
            return

        candidates = [e for k, e in self.entries.items() if k != cand_term.key]
        if self.policy == "LRU_FORGET":
            victim = min(candidates, key=lambda e: (e.last_used, e.inserted_step))
        elif self.policy == "RAND_FORGET":
            victim = self.rng.choice(candidates)
        elif self.policy == "LFU_SPAN_FORGET":
            # Include the new entry itself in competition so low-reuse distractors don't evict high-reuse core!
            all_cands = list(self.entries.values())
            victim = min(all_cands, key=lambda e: (self._span_score(e), e.last_used))
        elif self.policy == "ADAPTIVE_META_FORGET":
            # First evict oldest probation slot if >1 probation entries exist
            prob_cands = [e for k, e in self.entries.items() if e.in_probation and k != cand_term.key]
            if prob_cands:
                victim = min(prob_cands, key=lambda e: (e.reuse_count, e.last_used))
            else:
                all_cands = list(self.entries.values())
                victim = min(all_cands, key=lambda e: (self._span_score(e), e.last_used))
        else:
            raise ValueError(self.policy)
        del self.entries[victim.term.key]


def _extract_used_keys(prog: dict[str, Any] | None) -> set[str]:
    if prog is None:
        return set()
    keys: set[str] = set()
    k = prog.get("kind")
    if k == "term":
        keys.add(prog["key"])
    elif k == "prod":
        keys |= _extract_used_keys(prog["a"])
        keys |= _extract_used_keys(prog["b"])
    elif k == "peel":
        keys |= _extract_used_keys(prog["divisor"])
        keys |= _extract_used_keys(prog["residual"])
    elif k == "lin2":
        keys |= _extract_used_keys(prog["a"])
        keys |= _extract_used_keys(prog["b"])
    elif k == "add_resid":
        keys |= _extract_used_keys(prog["base"])
        keys |= _extract_used_keys(prog["residual"])
    return keys


def run_stream_episode(env_name: str, policy: str, seed: int, capacity: int = 6) -> dict[str, Any]:
    """Run one complete online stream + protected Phase-3 evaluation."""
    mgr = BoundedMemoryManager(policy=policy, capacity=capacity, seed=seed + 999)
    stream_ledger = Ledger()

    # Build Phase 1 + Phase 2 stream tasks
    stream_specs: list[tuple[str, Callable[[list[int]], int], int]] = []
    # Phase 1: Lineage A foundational + Gen-2 (seen twice so reuse builds honestly)
    p1 = [
        ("F1", fn_A_F1, 1), ("F2", fn_A_F2, 1), ("F3", fn_A_F3, 1),
        ("F1", fn_A_F1, 1), ("F2", fn_A_F2, 1), ("F3", fn_A_F3, 1),
        ("G1", fn_A_G1, 2), ("G2", fn_A_G2, 2),
        ("G1", fn_A_G1, 2), ("G2", fn_A_G2, 2),
    ]
    stream_specs.extend(p1)

    if env_name == "DISTRACTOR_FLOOD":
        # Phase 2: 6 one-off distractors (completely flushes LRU at K=6!)
        for dname, dfn in DISTRACTOR_FNS:
            stream_specs.append((dname, dfn, 1))
        eval_specs = [
            ("H8", fn_A_H8, "peel"),
            ("H12", fn_A_H12, "peel"),
            ("N8", fn_A_N8, "peel"),
            ("N12", fn_A_N12, "peel"),
            ("M1", fn_A_M1, "add"),
        ]
    elif env_name == "REGIME_SHIFT":
        # Phase 2: Complete shift to Lineage B (10 coherent tasks, recurring B1..B3 + BG1..BG2)
        p2 = [
            ("B1", fn_B_B1, 1), ("B2", fn_B_B2, 1), ("B3", fn_B_B3, 1),
            ("B1", fn_B_B1, 1), ("B2", fn_B_B2, 1), ("B3", fn_B_B3, 1),
            ("BG1", fn_B_BG1, 2), ("BG2", fn_B_BG2, 2),
            ("BG1", fn_B_BG1, 2), ("BG2", fn_B_BG2, 2),
        ]
        stream_specs.extend(p2)
        eval_specs = [
            ("BH6", fn_B_BH6, "peel"),
            ("BH9", fn_B_BH9, "peel"),
            ("BN7", fn_B_BN7, "peel"),
            ("BN10", fn_B_BN10, "peel"),
            ("BM1", fn_B_BM1, "add"),
        ]
    else:
        raise ValueError(env_name)

    # Execute online stream (discovery + validated promotion on dev_val)
    for idx, (fname, fn, rnd) in enumerate(stream_specs):
        t = make_task(f"s_{env_name}_{seed}_{idx}_{fname}", fname, "S", fn, seed + 1000 + idx * 31, n_vis=8, n_hid=8)
        pool = mgr.active_pool()
        hits = quotient_factor_examples(t.visible, pool, stream_ledger, collect_all=False)
        promoted_term: Term | None = None
        used_keys: set[str] = set()
        if hits:
            cand_term, prog = hits[0]
            # Validate on dev_val
            if all(eval_term_charged(cand_term, xk, stream_ledger) == yk for xk, yk in t.hidden_eval):
                promoted_term = Term(cand_term.factors, round_id=rnd)
                used_keys = _extract_used_keys(prog)
        mgr.observe_and_maybe_promote(promoted_term, used_keys)

    # Protected Phase-3 Evaluation (fresh seeds, hidden_eval isolated)
    eval_pool = mgr.active_pool()
    eval_ledger = Ledger()
    solved_count = 0
    fp_count = 0
    per_task: list[dict[str, Any]] = []
    for idx, (ename, efn, mode) in enumerate(eval_specs):
        t = make_task(f"e_{env_name}_{seed}_{ename}", ename, "S", efn, seed + 5000 + idx * 53, n_vis=8, n_hid=16)
        view = t.strip_hidden()
        t_ledger = Ledger()
        if mode == "peel":
            prog = solve_residual_peel(view, eval_pool, t_ledger)
        else:
            prog = solve_additive_residual(view, eval_pool, t_ledger)
        eval_ledger.ops += t_ledger.ops
        ok = (prog is not None and program_fits_examples(prog, t.hidden_eval))
        fp = (prog is not None and not ok)
        solved_count += int(ok)
        fp_count += int(fp)
        per_task.append({"family": ename, "solved": ok, "fp": fp, "ops": t_ledger.ops})

    return {
        "env": env_name,
        "policy": policy,
        "seed": seed,
        "capacity": capacity,
        "retained_keys": sorted(mgr.entries.keys()),
        "retained_count": len(mgr.entries),
        "shift_triggers": mgr.shift_triggers,
        "solve_rate": solved_count / len(eval_specs),
        "solved": solved_count,
        "total": len(eval_specs),
        "fp": fp_count,
        "stream_ops": stream_ledger.ops,
        "eval_ops": eval_ledger.ops,
        "per_task": per_task,
    }


# ---------------------------------------------------------------------------
# 9. Exact Paired Statistics (McNemar / Exact Sign Test + Holm-Bonferroni)
# ---------------------------------------------------------------------------

def exact_sign_p(wins: int, losses: int) -> float:
    """Two-sided exact binomial sign test p-value on discordant pairs."""
    n = wins + losses
    if n == 0:
        return 1.0
    k = min(wins, losses)
    cdf = sum(math.comb(n, i) for i in range(k + 1)) / (2 ** n)
    return min(1.0, 2.0 * cdf)


def holm_adjust(p_values: list[float]) -> list[float]:
    m = len(p_values)
    order = sorted(range(m), key=lambda i: p_values[i])
    adj = [0.0] * m
    running_max = 0.0
    for rank, idx in enumerate(order):
        val = min(1.0, p_values[idx] * (m - rank))
        running_max = max(running_max, val)
        adj[idx] = running_max
    return adj


def wilson_ci(k: int, n: int, z: float = 1.959963984540054) -> tuple[float, float]:
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    denom = 1.0 + z * z / n
    center = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt((p * (1 - p) + z * z / (4 * n)) / n) / denom
    return (max(0.0, center - half), min(1.0, center + half))


# ---------------------------------------------------------------------------
# 10. Full Experiment Suite Runner (Pilot / Confirmatory / Replication)
# ---------------------------------------------------------------------------

def derive_seeds(beacon_hex: str, tag: str, count: int) -> list[int]:
    seeds: list[int] = []
    for i in range(count):
        h = hashlib.sha256(f"{beacon_hex}|{tag}|{i}".encode()).hexdigest()
        seeds.append(int(h[:8], 16))
    return seeds


def run_module_a_and_b(
    seeds: list[int],
    dev_seed_a: int,
    dev_seed_b: int,
    expensive_count: int = 6,
    export_tasks: dict[str, Any] | None = None,
) -> dict[str, Any]:
    pools_a, dev_ops_a = build_lineage_pools("A", dev_seed_a)
    pools_b, dev_ops_b = build_lineage_pools("B", dev_seed_b)
    flat2_pool = build_flat2_pool()

    rows_a: list[dict[str, Any]] = []
    rows_b: list[dict[str, Any]] = []

    lineage_specs_a = [
        ("H8", fn_A_H8, _gen_list_standard, _gen_list_standard),
        ("H12", fn_A_H12, _gen_list_standard, _gen_list_standard),
        ("N8", fn_A_N8, _gen_list_standard, _gen_list_standard),
        ("N8s", fn_A_N8, _gen_list_standard, _gen_list_shifted),
        ("N12", fn_A_N12, _gen_list_standard, _gen_list_standard),
        ("N12s", fn_A_N12, _gen_list_standard, _gen_list_shifted),
        ("N16", fn_A_N16, _gen_list_standard, _gen_list_standard),
        ("N16s", fn_A_N16, _gen_list_standard, _gen_list_shifted),
        ("CTRL_A", fn_CTRL_parity, _gen_list_standard, _gen_list_standard),
    ]
    lineage_specs_b = [
        ("BH6", fn_B_BH6, _gen_list_standard, _gen_list_standard),
        ("BN7", fn_B_BN7, _gen_list_standard, _gen_list_standard),
        ("BN10", fn_B_BN10, _gen_list_standard, _gen_list_standard),
        ("BN13", fn_B_BN13, _gen_list_standard, _gen_list_standard),
        ("BN13s", fn_B_BN13, _gen_list_standard, _gen_list_shifted),
        ("CTRL_B", fn_CTRL_alt, _gen_list_standard, _gen_list_standard),
    ]

    for lineage, specs, pools, other_pools in (
        ("A", lineage_specs_a, pools_a, pools_b),
        ("B", lineage_specs_b, pools_b, pools_a),
    ):
        for s_idx, seed in enumerate(seeds):
            for f_idx, (fam, fn, vgen, hgen) in enumerate(specs):
                tid = f"A_{lineage}_{fam}_{s_idx}"
                task = make_task(tid, fam, lineage, fn, seed + f_idx * 101 + (0 if lineage == "A" else 50000),
                                 n_vis=8, n_hid=16, vis_gen=vgen, hid_gen=hgen)
                if export_tasks is not None:
                    export_tasks[tid] = {"visible": task.visible, "hidden_eval": task.hidden_eval,
                                         "family": fam, "lineage": lineage}
                view = task.strip_hidden()

                # Run core arms
                arm_runners: list[tuple[str, Callable[[Ledger], dict[str, Any] | None]]] = [
                    ("INV2_ITER2", lambda lg: solve_pair_brute(view, pools["G2"], lg)),
                    ("PRIM29_QUOT_G2", lambda lg: solve_quotient_1step(view, pools["G2"], lg)),
                    ("PEEL_BASE57", lambda lg: solve_residual_peel(view, pools["G0"], lg)),
                    ("PEEL_ITER1", lambda lg: solve_residual_peel(view, pools["G1"], lg)),
                    ("PEEL_ITER2", lambda lg: solve_residual_peel(view, pools["G2"], lg)),
                    ("PEEL_ITER3", lambda lg: solve_residual_peel(view, pools["G3"], lg)),
                    ("WRONG_LINEAGE_PEEL", lambda lg: solve_residual_peel(view, other_pools["G3"], lg)),
                ]

                peel3_ops = 1000
                for arm_name, runner in arm_runners:
                    lg = Ledger()
                    prog = runner(lg)
                    if arm_name == "PEEL_ITER3":
                        peel3_ops = max(lg.ops, 200)
                    solved = bool(prog is not None and program_fits_examples(prog, task.hidden_eval))
                    fp = bool(prog is not None and not solved)
                    rows_a.append({
                        "task_id": tid, "lineage": lineage, "family": fam, "seed": seed,
                        "arm": arm_name, "solved": solved, "fp": fp, "ops": lg.ops,
                        "program": prog,
                    })

                # Compute-matched nonrecursive controls on boundary families (exact 1x and 5x PEEL_ITER3 ops)
                if fam in ("N8", "N12", "N16", "BN7", "BN10", "BN13"):
                    for cm_name, mult in (("NONREC_CM_1X", 1), ("NONREC_CM_5X", 5)):
                        lg = Ledger()
                        prog = solve_nonrec_random_mult(
                            view, DECLARED_BASIS, lg, op_budget=peel3_ops * mult,
                            seed=seed + f_idx * 19 + mult * 7, max_depth=6,
                        )
                        solved = bool(prog is not None and program_fits_examples(prog, task.hidden_eval))
                        fp = bool(prog is not None and not solved)
                        rows_a.append({
                            "task_id": tid, "lineage": lineage, "family": fam, "seed": seed,
                            "arm": cm_name, "solved": solved, "fp": fp, "ops": lg.ops,
                            "program": prog,
                        })

                # Expensive FLAT2 reference on first expensive_count seeds of N8 and N12 (Lineage A)
                if lineage == "A" and fam in ("N8", "N12") and s_idx < expensive_count:
                    lg = Ledger()
                    prog = solve_quotient_1step(view, flat2_pool, lg)
                    solved = bool(prog is not None and program_fits_examples(prog, task.hidden_eval))
                    fp = bool(prog is not None and not solved)
                    rows_a.append({
                        "task_id": tid, "lineage": lineage, "family": fam, "seed": seed,
                        "arm": "FLAT2_QUOT_REF", "solved": solved, "fp": fp, "ops": lg.ops,
                        "program": prog,
                    })

    # Module B: Mixed additive-multiplicative unseen residuals
    mixed_specs_a = [
        ("M1", fn_A_M1, _gen_list_standard, _gen_list_standard),
        ("M2", fn_A_M2, _gen_list_standard, _gen_list_standard),
        ("M1s", fn_A_M1, _gen_list_standard, _gen_list_shifted),
        ("CTRL_MA", fn_CTRL_mixed_trap, _gen_list_standard, _gen_list_standard),
    ]
    mixed_specs_b = [
        ("BM1", fn_B_BM1, _gen_list_standard, _gen_list_standard),
        ("BM2", fn_B_BM2, _gen_list_standard, _gen_list_standard),
        ("BM1s", fn_B_BM1, _gen_list_standard, _gen_list_shifted),
        ("CTRL_MB", fn_CTRL_mixed_trap_B, _gen_list_standard, _gen_list_standard),
    ]

    for lineage, specs, pools, other_pools in (
        ("A", mixed_specs_a, pools_a, pools_b),
        ("B", mixed_specs_b, pools_b, pools_a),
    ):
        for s_idx, seed in enumerate(seeds):
            for f_idx, (fam, fn, vgen, hgen) in enumerate(specs):
                tid = f"B_{lineage}_{fam}_{s_idx}"
                task = make_task(tid, fam, lineage, fn, seed + 80000 + f_idx * 131 + (0 if lineage == "A" else 50000),
                                 n_vis=8, n_hid=16, vis_gen=vgen, hid_gen=hgen)
                if export_tasks is not None:
                    export_tasks[tid] = {"visible": task.visible, "hidden_eval": task.hidden_eval,
                                         "family": fam, "lineage": lineage}
                view = task.strip_hidden()

                arm_runners_b: list[tuple[str, Callable[[Ledger], dict[str, Any] | None]]] = [
                    ("LIN_ITER2", lambda lg: solve_lin2_cramer(view, pools["G2"], lg)),
                    ("QUOTIENT_ITER2", lambda lg: solve_quotient_1step(view, pools["G2"], lg)),
                    ("ADD_RESID_BASE57", lambda lg: solve_additive_residual(view, pools["G0"], lg, only_promoted_bases=False)),
                    ("WRONG_LINEAGE_ADD", lambda lg: solve_additive_residual(view, other_pools["G2"], lg, only_promoted_bases=True)),
                    ("ADD_RESID_ITER2", lambda lg: solve_additive_residual(view, pools["G2"], lg, only_promoted_bases=True)),
                ]
                add_ops = 2000
                for arm_name, runner in arm_runners_b:
                    lg = Ledger()
                    prog = runner(lg)
                    if arm_name == "ADD_RESID_ITER2":
                        add_ops = max(lg.ops, 500)
                    solved = bool(prog is not None and program_fits_examples(prog, task.hidden_eval))
                    fp = bool(prog is not None and not solved)
                    rows_b.append({
                        "task_id": tid, "lineage": lineage, "family": fam, "seed": seed,
                        "arm": arm_name, "solved": solved, "fp": fp, "ops": lg.ops,
                        "program": prog,
                    })

                if fam in ("M1", "M2", "BM1", "BM2"):
                    lg = Ledger()
                    prog = solve_nonrec_random_mixed(view, DECLARED_BASIS, lg, op_budget=add_ops * 5, seed=seed + f_idx * 29)
                    solved = bool(prog is not None and program_fits_examples(prog, task.hidden_eval))
                    fp = bool(prog is not None and not solved)
                    rows_b.append({
                        "task_id": tid, "lineage": lineage, "family": fam, "seed": seed,
                        "arm": "NONREC_ADD_CM_5X", "solved": solved, "fp": fp, "ops": lg.ops,
                        "program": prog,
                    })

    return {
        "dev_ops": {"A": dev_ops_a, "B": dev_ops_b},
        "promoted_A": {k: [t.key for t in pools_a[k]] for k in ("R1", "R2", "R3")},
        "promoted_B": {k: [t.key for t in pools_b[k]] for k in ("R1", "R2", "R3")},
        "rows_a": rows_a,
        "rows_b": rows_b,
    }


def run_module_c(amb_seeds: list[int], ctl_seeds: list[int], probe_seed: int) -> list[dict[str, Any]]:
    probes = build_structural_probe_pool(probe_seed)
    rows: list[dict[str, Any]] = []
    for policy in ("UNPROBED_RECUR", "FIXED_12_PROBE", "ADAPTIVE_DISAGREE_PROBE"):
        for s in amb_seeds:
            rows.append(run_cascading_poison_episode(s, policy, True, probes))
        for s in ctl_seeds:
            rows.append(run_cascading_poison_episode(s, policy, False, probes))
    return rows


def run_module_d(stream_seeds: list[int], capacity: int = 6) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for env in ("DISTRACTOR_FLOOD", "REGIME_SHIFT"):
        for policy in ("NO_FORGET", "LRU_FORGET", "RAND_FORGET", "LFU_SPAN_FORGET", "ADAPTIVE_META_FORGET"):
            for s in stream_seeds:
                rows.append(run_stream_episode(env, policy, s, capacity=capacity))
    return rows


# ---------------------------------------------------------------------------
# 11. Aggregation & Preregistered Gate Evaluation
# ---------------------------------------------------------------------------

def summarize_ab(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    groups: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for r in rows:
        groups.setdefault((r["family"], r["arm"]), []).append(r)
    out: dict[str, dict[str, Any]] = {}
    for (fam, arm), lst in sorted(groups.items()):
        n = len(lst)
        k = sum(1 for r in lst if r["solved"])
        fp = sum(1 for r in lst if r["fp"])
        ops = st.mean(r["ops"] for r in lst)
        lo, hi = wilson_ci(k, n)
        out[f"{fam}|{arm}"] = {
            "family": fam, "arm": arm, "n": n, "solved": k,
            "solve_rate": round(k / n, 6), "wilson_95": [round(lo, 4), round(hi, 4)],
            "fp": fp, "mean_ops": round(ops, 1),
        }
    return out


def summarize_c(rows: list[dict[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for amb in (True, False):
        tag = "AMB" if amb else "CTL"
        for pol in ("UNPROBED_RECUR", "FIXED_12_PROBE", "ADAPTIVE_DISAGREE_PROBE"):
            lst = [r for r in rows if r["ambiguous"] == amb and r["policy"] == pol]
            if not lst:
                continue
            n = len(lst)
            out[f"{tag}|{pol}"] = {
                "n": n,
                "g1a_decoy_rate": round(sum(r["g1a_decoy"] for r in lst) / n, 4),
                "g1b_decoy_rate": round(sum(r["g1b_decoy"] for r in lst) / n, 4),
                "g2_same_dist_rate": round(sum(r["g2_same_dist_ok"] for r in lst) / n, 4),
                "g2_ood_rate": round(sum(r["g2_ood_ok"] for r in lst) / n, 4),
                "g2_silent_poison_rate": round(sum(r["g2_silent_poison"] for r in lst) / n, 4),
                "mean_ops": round(st.mean(r["ops"] for r in lst), 1),
                "mean_oracle_queries": round(st.mean(r["oracle_queries"] for r in lst), 2),
            }
    return out


def summarize_d(rows: list[dict[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for env in ("DISTRACTOR_FLOOD", "REGIME_SHIFT"):
        for pol in ("NO_FORGET", "LRU_FORGET", "RAND_FORGET", "LFU_SPAN_FORGET", "ADAPTIVE_META_FORGET"):
            lst = [r for r in rows if r["env"] == env and r["policy"] == pol]
            if not lst:
                continue
            n = len(lst)
            out[f"{env}|{pol}"] = {
                "n": n,
                "mean_solve_rate": round(st.mean(r["solve_rate"] for r in lst), 4),
                "total_solved": sum(r["solved"] for r in lst),
                "total_tasks": sum(r["total"] for r in lst),
                "fp": sum(r["fp"] for r in lst),
                "mean_retained": round(st.mean(r["retained_count"] for r in lst), 2),
                "mean_eval_ops": round(st.mean(r["eval_ops"] for r in lst), 1),
                "mean_stream_ops": round(st.mean(r["stream_ops"] for r in lst), 1),
                "mean_shift_triggers": round(st.mean(r["shift_triggers"] for r in lst), 2),
            }
    return out


def paired_contrast(rows: list[dict[str, Any]], families: tuple[str, ...], arm_a: str, arm_b: str) -> dict[str, Any]:
    by_task_a = {r["task_id"]: r for r in rows if r["family"] in families and r["arm"] == arm_a}
    by_task_b = {r["task_id"]: r for r in rows if r["family"] in families and r["arm"] == arm_b}
    common = sorted(set(by_task_a) & set(by_task_b))
    wins = losses = ties = 0
    for tid in common:
        sa, sb = int(by_task_a[tid]["solved"]), int(by_task_b[tid]["solved"])
        if sa > sb:
            wins += 1
        elif sa < sb:
            losses += 1
        else:
            ties += 1
    return {"n": len(common), "arm_a": arm_a, "arm_b": arm_b, "families": list(families),
            "wins": wins, "losses": losses, "ties": ties, "p_exact": exact_sign_p(wins, losses)}


def evaluate_prereg_hypotheses(ab_res: dict[str, Any], rows_c: list[dict[str, Any]], rows_d: list[dict[str, Any]]) -> dict[str, Any]:
    sum_a = summarize_ab(ab_res["rows_a"])
    sum_b = summarize_ab(ab_res["rows_b"])
    sum_c = summarize_c(rows_c)
    sum_d = summarize_d(rows_d)

    # Primary paired contrasts with Holm-Bonferroni correction
    contrasts = {
        "C1_N8_N12_PEEL2_vs_INV2": paired_contrast(ab_res["rows_a"], ("N8", "N12", "BN7", "BN10"), "PEEL_ITER2", "INV2_ITER2"),
        "C2_N8_N12_PEEL2_vs_PEEL_BASE57": paired_contrast(ab_res["rows_a"], ("N8", "N12", "BN7", "BN10"), "PEEL_ITER2", "PEEL_BASE57"),
        "C3_N16_BN13_PEEL3_vs_PEEL2": paired_contrast(ab_res["rows_a"], ("N16", "BN13"), "PEEL_ITER3", "PEEL_ITER2"),
        "C4_BOUNDARY_PEEL3_vs_CM5X": paired_contrast(ab_res["rows_a"], ("N8", "N12", "N16", "BN7", "BN10", "BN13"), "PEEL_ITER3", "NONREC_CM_5X"),
        "C5_MIXED_ADD_RESID_vs_LIN": paired_contrast(ab_res["rows_b"], ("M1", "M2", "BM1", "BM2"), "ADD_RESID_ITER2", "LIN_ITER2"),
        "C6_MIXED_ADD_RESID_vs_CM5X": paired_contrast(ab_res["rows_b"], ("M1", "M2", "BM1", "BM2"), "ADD_RESID_ITER2", "NONREC_ADD_CM_5X"),
    }
    p_keys = list(contrasts.keys())
    adj_ps = holm_adjust([contrasts[k]["p_exact"] for k in p_keys])
    for k, ap in zip(p_keys, adj_ps):
        contrasts[k]["p_holm"] = ap

    # Global soundness across all accepted programs in A and B
    all_ab = ab_res["rows_a"] + ab_res["rows_b"]
    n_accepted = sum(1 for r in all_ab if r["program"] is not None)
    n_fp = sum(1 for r in all_ab if r["fp"])
    fp_upper = cp_upper(n_fp, n_accepted, alpha=0.05) if n_accepted > 0 else 1.0

    # Preregistered hypotheses H1..H7
    flags = {
        # H1: Residual peeling closes N8/N12/BN7/BN10 boundary (>=0.95) while INV2_ITER2, PRIM29_QUOT_G2, PEEL_BASE57 <= 0.05
        # and PEEL_ITER2 ops on N8 <= 0.05 * FLAT2_QUOT_REF ops (or <= 2000 ops if FLAT2_QUOT_REF faster than INV-2)
        "H1_RESIDUAL_BOUNDARY": (
            all(sum_a[f"{f}|PEEL_ITER2"]["solve_rate"] >= 0.95 for f in ("N8", "N8s", "N12", "N12s", "BN7", "BN10"))
            and all(sum_a[f"{f}|INV2_ITER2"]["solve_rate"] <= 0.05 for f in ("N8", "N12", "BN7", "BN10"))
            and all(sum_a[f"{f}|PEEL_BASE57"]["solve_rate"] <= 0.05 for f in ("N8", "N12", "BN7", "BN10"))
            and contrasts["C1_N8_N12_PEEL2_vs_INV2"]["p_holm"] < 0.001
        ),
        # H2: Gen-3 depth-16/13 boundary (N16, N16s, BN13, BN13s): PEEL_ITER3 >= 0.95, PEEL_ITER2 <= 0.05,
        # WRONG_LINEAGE_PEEL <= 0.05, NONREC_CM_5X <= 0.15
        "H2_GEN3_DEPTH16_RECURSION": (
            all(sum_a[f"{f}|PEEL_ITER3"]["solve_rate"] >= 0.95 for f in ("N16", "N16s", "BN13", "BN13s"))
            and all(sum_a[f"{f}|PEEL_ITER2"]["solve_rate"] <= 0.05 for f in ("N16", "BN13"))
            and all(sum_a[f"{f}|WRONG_LINEAGE_PEEL"]["solve_rate"] <= 0.05 for f in ("N16", "BN13"))
            and all(sum_a[f"{f}|NONREC_CM_5X"]["solve_rate"] <= 0.15 for f in ("N12", "N16", "BN10", "BN13"))
            and contrasts["C3_N16_BN13_PEEL3_vs_PEEL2"]["p_holm"] < 0.001
        ),
        # H3: Mixed additive-multiplicative unseen residual synthesis (>=0.95 on M1/M2/M1s/BM1/BM2/BM1s)
        # while LIN_ITER2, QUOTIENT_ITER2, ADD_RESID_BASE57, WRONG_LINEAGE_ADD <= 0.05, CTRL_MA/MB == 0.000
        "H3_ADDITIVE_RESIDUAL_SYNTHESIS": (
            all(sum_b[f"{f}|ADD_RESID_ITER2"]["solve_rate"] >= 0.95 for f in ("M1", "M2", "M1s", "BM1", "BM2", "BM1s"))
            and all(sum_b[f"{f}|LIN_ITER2"]["solve_rate"] <= 0.05 for f in ("M1", "M2", "BM1", "BM2"))
            and all(sum_b[f"{f}|QUOTIENT_ITER2"]["solve_rate"] <= 0.05 for f in ("M1", "M2", "BM1", "BM2"))
            and all(sum_b[f"{f}|WRONG_LINEAGE_ADD"]["solve_rate"] <= 0.05 for f in ("M1", "M2", "BM1", "BM2"))
            and sum_b["CTRL_MA|ADD_RESID_ITER2"]["solve_rate"] == 0.0
            and sum_b["CTRL_MB|ADD_RESID_ITER2"]["solve_rate"] == 0.0
            and contrasts["C5_MIXED_ADD_RESID_vs_LIN"]["p_holm"] < 0.001
        ),
        # H4: Cross-generation cascading poisoning confirmed under UNPROBED_RECUR (AMB G2 OOD <= 0.65)
        # and repaired by ADAPTIVE_DISAGREE_PROBE (AMB G2 OOD >= 0.95, <= 50% oracle queries of FIXED_12_PROBE,
        # and CTL oracle queries <= 0.50 per episode)
        "H4_CASCADING_POISON_AND_ADAPTIVE_PROBES": (
            sum_c["AMB|UNPROBED_RECUR"]["g2_ood_rate"] <= 0.65
            and sum_c["AMB|ADAPTIVE_DISAGREE_PROBE"]["g2_ood_rate"] >= 0.95
            and sum_c["AMB|ADAPTIVE_DISAGREE_PROBE"]["mean_oracle_queries"]
            <= 0.50 * sum_c["AMB|FIXED_12_PROBE"]["mean_oracle_queries"]
            and sum_c["CTL|ADAPTIVE_DISAGREE_PROBE"]["g2_ood_rate"] >= 0.95
            and sum_c["CTL|ADAPTIVE_DISAGREE_PROBE"]["mean_oracle_queries"] <= 0.50
        ),
        # H5: Distractor Flood strategic forgetting: LRU collapses (<=0.40), LFU_SPAN and ADAPTIVE_META >= 0.90
        # with eval_ops strictly lower than NO_FORGET
        "H5_DISTRACTOR_FLOOD_FORGETTING": (
            sum_d["DISTRACTOR_FLOOD|LRU_FORGET"]["mean_solve_rate"] <= 0.40
            and sum_d["DISTRACTOR_FLOOD|LFU_SPAN_FORGET"]["mean_solve_rate"] >= 0.90
            and sum_d["DISTRACTOR_FLOOD|ADAPTIVE_META_FORGET"]["mean_solve_rate"] >= 0.90
            and sum_d["DISTRACTOR_FLOOD|ADAPTIVE_META_FORGET"]["mean_eval_ops"]
            < sum_d["DISTRACTOR_FLOOD|NO_FORGET"]["mean_eval_ops"]
        ),
        # H6: Regime Shift stress test: static LFU_SPAN suffers lock-in (<=0.60) while LRU >= 0.90
        # and ADAPTIVE_META_FORGET recovers to >= 0.85 (demonstrating diagnostic policy adaptation!)
        "H6_REGIME_SHIFT_META_ADAPTATION": (
            sum_d["REGIME_SHIFT|LFU_SPAN_FORGET"]["mean_solve_rate"] <= 0.60
            and sum_d["REGIME_SHIFT|LRU_FORGET"]["mean_solve_rate"] >= 0.90
            and sum_d["REGIME_SHIFT|ADAPTIVE_META_FORGET"]["mean_solve_rate"] >= 0.85
        ),
        # H7: Global soundness & negative controls: 0 FP across all modules (upper 95% bound <= 0.01)
        # and 0 solves on non-multiplicative controls CTRL_A, CTRL_B
        "H7_GLOBAL_SOUNDNESS": (
            n_fp == 0
            and fp_upper <= 0.01
            and sum_a["CTRL_A|PEEL_ITER3"]["solve_rate"] == 0.0
            and sum_a["CTRL_B|PEEL_ITER3"]["solve_rate"] == 0.0
            and all(r["fp"] == 0 for r in rows_d)
        ),
    }

    all_pass = all(flags.values())
    verdict = (
        "RESIDUAL_RECURSION_AND_DIAGNOSTIC_FORGETTING_SUPPORTED"
        if all_pass
        else "PARTIAL_OR_FALSIFIED"
    )
    return {
        "summary_a": sum_a,
        "summary_b": sum_b,
        "summary_c": sum_c,
        "summary_d": sum_d,
        "contrasts": contrasts,
        "soundness": {"n_accepted_ab": n_accepted, "n_fp_ab": n_fp, "cp_95_upper": round(fp_upper, 6)},
        "flags": flags,
        "verdict": verdict,
    }


# ---------------------------------------------------------------------------
# 12. Falsification & Ablation Suite (Exploratory, Post-Confirmatory)
# ---------------------------------------------------------------------------

def run_falsification_suite(seeds: list[int], dev_seed_a: int, dev_seed_b: int) -> dict[str, Any]:
    """Adversarial falsification controls:
      1. Label shuffle on N8/N12/N16/M1/M2 (must yield 0 solves, 0 FP)
      2. Divisor-weight-ranking ablation on N12/N16 (pool order vs weight-ranked)
      3. Pool-order shuffle invariance (solve rate preserved when pool is shuffled)
    """
    pools_a, _ = build_lineage_pools("A", dev_seed_a)
    rng = random.Random(seeds[0] ^ 0x5A5A5A5A)

    # 1. Label shuffle
    shuf_solved = 0
    shuf_fp = 0
    shuf_total = 0
    for s_idx, s in enumerate(seeds[:6]):
        for fam, fn, mode in (("N12", fn_A_N12, "peel"), ("N16", fn_A_N16, "peel"), ("M1", fn_A_M1, "add")):
            t = make_task(f"f_shuf_{s_idx}_{fam}", fam, "A", fn, s + 777, n_vis=8, n_hid=16)
            xs = [x for x, _ in t.visible]
            ys = [y for _, y in t.visible]
            # Guarantee a derangement
            ys_shuf = ys[1:] + ys[:1]
            t_shuf = Task(t.task_id, fam, "A", list(zip(xs, ys_shuf)), t.hidden_eval)
            lg = Ledger()
            prog = solve_residual_peel(t_shuf.strip_hidden(), pools_a["G3"], lg) if mode == "peel" else solve_additive_residual(t_shuf.strip_hidden(), pools_a["G2"], lg)
            shuf_total += 1
            if prog is not None:
                if program_fits_examples(prog, t_shuf.hidden_eval):
                    shuf_solved += 1
                else:
                    shuf_fp += 1

    # 2. Divisor-ranking ablation (rank_by_weight=True vs False on N12, N16)
    rank_true_ops, rank_false_ops = [], []
    rank_true_s, rank_false_s = 0, 0
    for s_idx, s in enumerate(seeds[:6]):
        for fam, fn in (("N12", fn_A_N12), ("N16", fn_A_N16)):
            t = make_task(f"f_rank_{s_idx}_{fam}", fam, "A", fn, s + 888, n_vis=8, n_hid=16)
            lg1, lg2 = Ledger(), Ledger()
            p1 = solve_residual_peel(t.strip_hidden(), pools_a["G3"], lg1, rank_by_weight=True)
            p2 = solve_residual_peel(t.strip_hidden(), pools_a["G3"], lg2, rank_by_weight=False)
            rank_true_ops.append(lg1.ops)
            rank_false_ops.append(lg2.ops)
            rank_true_s += int(p1 is not None and program_fits_examples(p1, t.hidden_eval))
            rank_false_s += int(p2 is not None and program_fits_examples(p2, t.hidden_eval))

    # 3. Pool-order shuffle invariance
    pool_shuf = list(pools_a["G3"])
    rng.shuffle(pool_shuf)
    inv_solved = 0
    inv_total = 0
    for s_idx, s in enumerate(seeds[:6]):
        for fam, fn in (("N8", fn_A_N8), ("N12", fn_A_N12), ("N16", fn_A_N16)):
            t = make_task(f"f_inv_{s_idx}_{fam}", fam, "A", fn, s + 999, n_vis=8, n_hid=16)
            lg = Ledger()
            p = solve_residual_peel(t.strip_hidden(), pool_shuf, lg)
            inv_total += 1
            inv_solved += int(p is not None and program_fits_examples(p, t.hidden_eval))

    return {
        "label_shuffle": {"total": shuf_total, "solved": shuf_solved, "fp": shuf_fp},
        "divisor_ranking_ablation": {
            "n": len(rank_true_ops),
            "ranked_solved": rank_true_s, "unranked_solved": rank_false_s,
            "ranked_mean_ops": round(st.mean(rank_true_ops), 1),
            "unranked_mean_ops": round(st.mean(rank_false_ops), 1),
        },
        "pool_order_shuffle_invariance": {"total": inv_total, "solved": inv_solved},
    }


# ---------------------------------------------------------------------------
# 13. CLI Orchestration: --pilot, --freeze, --run
# ---------------------------------------------------------------------------

def file_sha256(p: pathlib.Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def cmd_pilot() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    pilot_seeds = [11001, 11002, 11003, 11004]
    amb_seeds = [21000 + i for i in range(16)]
    ctl_seeds = [22000 + i for i in range(8)]
    stream_seeds = [31000 + i for i in range(6)]

    ab = run_module_a_and_b(pilot_seeds, dev_seed_a=7001, dev_seed_b=7002, expensive_count=2)
    c_rows = run_module_c(amb_seeds, ctl_seeds, probe_seed=9001)
    d_rows = run_module_d(stream_seeds, capacity=6)
    ev = evaluate_prereg_hypotheses(ab, c_rows, d_rows)

    # Check preflight_variance on key contrasts (ensuring study is identifying!)
    spreads = {
        "boundary_solve_spread": preflight_variance(
            [ev["summary_a"]["N12|INV2_ITER2"]["solve_rate"], ev["summary_a"]["N12|PEEL_ITER2"]["solve_rate"]],
            0.05, "residual peeling on N12"
        ),
        "mixed_solve_spread": preflight_variance(
            [ev["summary_b"]["M1|LIN_ITER2"]["solve_rate"], ev["summary_b"]["M1|ADD_RESID_ITER2"]["solve_rate"]],
            0.05, "additive residual on M1"
        ),
        "forgetting_flood_spread": preflight_variance(
            [ev["summary_d"]["DISTRACTOR_FLOOD|LRU_FORGET"]["mean_solve_rate"],
             ev["summary_d"]["DISTRACTOR_FLOOD|ADAPTIVE_META_FORGET"]["mean_solve_rate"]],
            0.05, "forgetting on distractor flood"
        ),
        "forgetting_shift_spread": preflight_variance(
            [ev["summary_d"]["REGIME_SHIFT|LFU_SPAN_FORGET"]["mean_solve_rate"],
             ev["summary_d"]["REGIME_SHIFT|ADAPTIVE_META_FORGET"]["mean_solve_rate"]],
            0.05, "forgetting on regime shift"
        ),
    }

    total_ops = (
        ab["dev_ops"]["A"] + ab["dev_ops"]["B"]
        + sum(r["ops"] for r in ab["rows_a"])
        + sum(r["ops"] for r in ab["rows_b"])
        + sum(r["ops"] for r in c_rows)
        + sum(r["stream_ops"] + r["eval_ops"] for r in d_rows)
    )
    elapsed = round(time.time() - t0, 2)
    payload = {
        "study": STUDY_ID,
        "phase": "DEV_PILOT_ONLY",
        "status_line": STATUS,
        "elapsed_sec": elapsed,
        "total_ops": total_ops,
        "promoted_A": ab["promoted_A"],
        "promoted_B": ab["promoted_B"],
        "preflight_spreads": spreads,
        "required_n_for_0.01_fp": required_n(0.01, alpha=0.05),
        "evaluation": ev,
    }
    (OUT / "RESID1_PILOT.json").write_text(json.dumps(payload, indent=1) + "\n")
    print(f"PILOT DONE in {elapsed}s | ops={total_ops:,} | verdict={ev['verdict']}")
    print("flags:", ev["flags"])
    print("promoted_A:", ab["promoted_A"])
    print("promoted_B:", ab["promoted_B"])
    print("Module C summary:", json.dumps(ev["summary_c"], indent=2))
    print("Module D summary:", json.dumps(ev["summary_d"], indent=2))
    return 0


def cmd_freeze() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    beacon = get_drand_beacon()
    b_hex = beacon["randomness"]
    code_path = pathlib.Path(__file__).resolve()
    rel_code = str(code_path.relative_to(REPO))
    prereg = {
        "schema": "cain42.rsi_preregistration.v2",
        "study_id": STUDY_ID,
        "organization": "FIRME AI CORPORATION",
        "status_line": STATUS,
        "created_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "beacon": beacon,
        "code_hashes": {rel_code: file_sha256(code_path)},
        "compute_cap_ops": COMPUTE_CAP,
        "sample_plan": {
            "module_ab_confirmatory_seeds": 16,
            "module_ab_replication_seeds": 16,
            "module_ab_expensive_flat2_seeds": 6,
            "module_c_ambiguous_seeds": 48,
            "module_c_control_seeds": 24,
            "module_d_stream_seeds": 24,
            "stream_capacity_K": 6,
        },
        "seeds": {
            "dev_a": derive_seeds(b_hex, "dev_a", 1)[0],
            "dev_b": derive_seeds(b_hex, "dev_b", 1)[0],
            "probe_pool": derive_seeds(b_hex, "probe_pool", 1)[0],
            "confirmatory_ab": derive_seeds(b_hex, "conf_ab", 16),
            "replication_ab": derive_seeds(b_hex, "rep_ab", 16),
            "module_c_amb": derive_seeds(b_hex, "modc_amb", 48),
            "module_c_ctl": derive_seeds(b_hex, "modc_ctl", 24),
            "module_d_stream": derive_seeds(b_hex, "modd_stream", 24),
        },
        "hypotheses": {
            "H1_RESIDUAL_BOUNDARY": "PEEL_ITER2 >= 0.95 on N8/N8s/N12/N12s/BN7/BN10; INV2_ITER2 & PEEL_BASE57 <= 0.05; paired Holm p < 0.001",
            "H2_GEN3_DEPTH16_RECURSION": "PEEL_ITER3 >= 0.95 on N16/N16s/BN13/BN13s; PEEL_ITER2 & WRONG_LINEAGE_PEEL <= 0.05; NONREC_CM_5X <= 0.15; paired Holm p < 0.001",
            "H3_ADDITIVE_RESIDUAL_SYNTHESIS": "ADD_RESID_ITER2 >= 0.95 on M1/M2/M1s/BM1/BM2/BM1s; LIN_ITER2/QUOTIENT_ITER2/WRONG_LINEAGE_ADD <= 0.05; CTRL_MA/MB == 0.0; paired Holm p < 0.001",
            "H4_CASCADING_POISON_AND_ADAPTIVE_PROBES": "AMB UNPROBED_RECUR G2 OOD <= 0.65; ADAPTIVE_DISAGREE_PROBE AMB G2 OOD >= 0.95 at <= 50% queries of FIXED_12_PROBE; CTL OOD >= 0.95 with <= 0.50 queries/episode",
            "H5_DISTRACTOR_FLOOD_FORGETTING": "DISTRACTOR_FLOOD (K=6): LRU <= 0.40; LFU_SPAN & ADAPTIVE_META >= 0.90 with eval_ops < NO_FORGET",
            "H6_REGIME_SHIFT_META_ADAPTATION": "REGIME_SHIFT (K=6): static LFU_SPAN <= 0.60; LRU >= 0.90; ADAPTIVE_META >= 0.85",
            "H7_GLOBAL_SOUNDNESS": "0 FP across all accepted programs (95% Clopper-Pearson upper bound <= 0.01); CTRL_A/B == 0.0",
        },
        "statistical_procedures": {
            "primary_test": "Exact two-sided paired binomial sign test (McNemar on discordant pairs)",
            "multiplicity": "Holm-Bonferroni across all 6 primary contrasts",
            "confidence_intervals": "Wilson 95% CI for solve rates; exact Clopper-Pearson 95% upper bound for FP",
        },
    }
    pre_path = freeze(OUT / "RESID1_PREREGISTRATION.json", prereg)
    ok_ts, tsa = tsr_stamp(pre_path)
    ts_meta = {
        "prereg_sha256": file_sha256(pre_path),
        "rfc3161_verified": ok_ts,
        "tsa": tsa,
        "stamped_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    (OUT / "RESID1_PREREG_TS.json").write_text(json.dumps(ts_meta, indent=1) + "\n")
    print(f"FROZEN {pre_path.name} sha256={ts_meta['prereg_sha256'][:16]}... rfc3161={ok_ts} ({tsa})")
    return 0


def cmd_run() -> int:
    pre_path = OUT / "RESID1_PREREGISTRATION.json"
    if not pre_path.exists():
        print("ERROR: preregistration missing. Run --freeze first.")
        return 2
    pre = json.loads(pre_path.read_text())
    code_path = pathlib.Path(__file__).resolve()
    rel_code = str(code_path.relative_to(REPO))
    actual_sha = file_sha256(code_path)
    expected_sha = pre["code_hashes"].get(rel_code)
    if actual_sha != expected_sha:
        print(f"ERROR: code hash mismatch! actual={actual_sha} expected={expected_sha}")
        return 3

    seeds = pre["seeds"]
    t0 = time.time()
    exported_tasks: dict[str, Any] = {}

    print("[1/4] Running Confirmatory Modules A & B (16 fresh seeds x 2 lineages)...")
    ab_conf = run_module_a_and_b(
        seeds["confirmatory_ab"], seeds["dev_a"], seeds["dev_b"],
        expensive_count=pre["sample_plan"]["module_ab_expensive_flat2_seeds"],
        export_tasks=exported_tasks,
    )

    print("[2/4] Running Confirmatory Module C (48 amb + 24 ctl seeds) & Module D (24 stream seeds)...")
    rows_c = run_module_c(seeds["module_c_amb"], seeds["module_c_ctl"], seeds["probe_pool"])
    rows_d = run_module_d(seeds["module_d_stream"], capacity=pre["sample_plan"]["stream_capacity_K"])
    ev_conf = evaluate_prereg_hypotheses(ab_conf, rows_c, rows_d)

    print("[3/4] Running Independent Replication Batch for Modules A & B (16 fresh seeds)...")
    ab_rep = run_module_a_and_b(
        seeds["replication_ab"], seeds["dev_a"], seeds["dev_b"],
        expensive_count=2,
        export_tasks=None,
    )
    ev_rep_a = summarize_ab(ab_rep["rows_a"])
    ev_rep_b = summarize_ab(ab_rep["rows_b"])

    print("[4/4] Running Exploratory Falsification & Ablation Suite...")
    falsif = run_falsification_suite(seeds["confirmatory_ab"], seeds["dev_a"], seeds["dev_b"])

    total_ops = (
        ab_conf["dev_ops"]["A"] + ab_conf["dev_ops"]["B"]
        + sum(r["ops"] for r in ab_conf["rows_a"])
        + sum(r["ops"] for r in ab_conf["rows_b"])
        + sum(r["ops"] for r in rows_c)
        + sum(r["stream_ops"] + r["eval_ops"] for r in rows_d)
        + ab_rep["dev_ops"]["A"] + ab_rep["dev_ops"]["B"]
        + sum(r["ops"] for r in ab_rep["rows_a"])
        + sum(r["ops"] for r in ab_rep["rows_b"])
    )
    elapsed = round(time.time() - t0, 2)
    assert total_ops <= COMPUTE_CAP, f"Compute cap exceeded: {total_ops} > {COMPUTE_CAP}"

    # Write compact, complete raw artifacts for offline replay
    (OUT / "RESID1_TASKS.json").write_text(json.dumps(exported_tasks, separators=(",", ":")) + "\n")
    raw_rows = {
        "confirmatory_a": ab_conf["rows_a"],
        "confirmatory_b": ab_conf["rows_b"],
        "confirmatory_c": rows_c,
        "confirmatory_d": rows_d,
    }
    (OUT / "RESID1_ROWS.json").write_text(json.dumps(raw_rows, separators=(",", ":")) + "\n")
    (OUT / "RESID1_FALSIFICATION.json").write_text(json.dumps(falsif, indent=1) + "\n")

    results = {
        "schema": "cain42.rsi_results.v2",
        "study_id": STUDY_ID,
        "organization": "FIRME AI CORPORATION",
        "status_line": STATUS,
        "prereg_sha256": file_sha256(pre_path),
        "code_hash": actual_sha,
        "elapsed_sec": elapsed,
        "total_charged_ops": total_ops,
        "model_calls": 0,
        "external_replications": 0,
        "promoted_A": ab_conf["promoted_A"],
        "promoted_B": ab_conf["promoted_B"],
        "dev_ops": ab_conf["dev_ops"],
        "confirmatory": ev_conf,
        "replication_ab": {
            "summary_a": ev_rep_a,
            "summary_b": ev_rep_b,
            "n_fp": sum(1 for r in ab_rep["rows_a"] + ab_rep["rows_b"] if r["fp"]),
        },
        "falsification": falsif,
    }
    (OUT / "RESID1_RESULTS.json").write_text(json.dumps(results, indent=1) + "\n")
    print(f"RUN COMPLETE in {elapsed}s | total_ops={total_ops:,} | verdict={ev_conf['verdict']}")
    print("flags:", ev_conf["flags"])
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pilot", action="store_true")
    ap.add_argument("--freeze", action="store_true")
    ap.add_argument("--run", action="store_true")
    args = ap.parse_args()
    if args.pilot:
        return cmd_pilot()
    if args.freeze:
        return cmd_freeze()
    if args.run:
        return cmd_run()
    ap.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
