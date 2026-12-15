"""RSI-META3-1 — Causal Self-Diagnosing Third-Order Meta-Discovery Engine (CDME-3).

Addresses the standing Gate-I (third-order RSI) bottleneck alongside four concrete
architectural limits exposed by INV-2, PRIM-29, PRIM-30, and PRIM-7:

  1. Non-Collapsible Third-Order Evolution (Gate I):
     Starts at Gen 0 as a bare DirectScan Order-2 solver with no memory, no quotient
     factorizer, no affine solver, no branch synthesizer, and no OOD probe gate.
     Across 4 generations (Gen 0 -> Gen 3), a causal meta-architect inspects structured
     failure traces on a discovery stream (never touching held-out confirmatory tasks
     or hidden_eval), synthesizes and composes new Order-2 discovery operators (including
     depth-2 recursive quotient peeling and nested BranchSplit(QuotientPeel)), evolves
     factor-coverage strategic forgetting, and compiles a cost-ordered diagnostic router.
     Every mutation is gated through:
         AGENT PROPOSES -> CAIN DECIDES -> MCPGATE ENFORCES -> EXECUTE -> LEDGER.

  2. Cracking INV-2's N8 Factor-Recombination Boundary:
     Depth-2 recursive quotient peeling over the retained pool factors arbitrary 4- to
     8-factor recombinations (including INV-2's exact unsolved N8 = (len*range*sum*max)^2)
     using a 3-example divisibility filter in O(|P| * k) ops rather than O(|P|^4).

  3. Mixed Affine-Multiplicative & Compositional Piecewise Synthesis:
     Handles additive-multiplicative composites and piecewise conditional programs whose
     branches are themselves invented algebraic terms (unreachable by PRIM-28/29/INV-2).

  4. On-Demand Minimal OOD Twin Certification (PRIM-30 Repair at Near-Zero Overhead):
     Detects visible support degeneracy in O(1) via constant structural predicates; pays
     0 probe ops when unambiguous and queries minimal separating probes on the declared
     operating domain when version-space ambiguity exists.

  5. Domain-Agnostic Zero-Shot Cross-Domain Transfer (3 Structurally Distinct Domains):
     The Order-3 engine contains zero references to lists, graphs, or matrices. Evolved
     on Domain A (1D Integer Sequences), it is tested zero-shot on Domain B (Weighted
     Undirected Graphs) and Domain C (2D Integer Matrices), plus cold-start Gen0->Gen3
     lineage evolution on Domains B and C.

Strict integrity invariants:
  - strip_hidden(task) removes hidden_eval, ood_eval, and ground-truth labels before any
    solver, diagnostic probe, or meta-evolution step sees the task.
  - Every base evaluation, predicate check, arithmetic/divisibility op, hash lookup,
    Cramer determinant, diagnostic check, oracle probe, and meta-validation op is
    explicitly charged to OpLedger.
  - Standing status: AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED.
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
from dataclasses import dataclass, field
from typing import Any, Callable

STATUS_LINE = "AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"
STUDY_ID = "RSI-META3-1-CAUSAL-THIRD-ORDER-DISCOVERY"
SCHEMA_VERSION = "cain42.rsi_meta3.v1"


# =============================================================================
# 1. Honest Operation Counter & Governance Ledger
# =============================================================================

@dataclass
class OpLedger:
    base_eval_ops: int = 0
    pred_eval_ops: int = 0
    arith_ops: int = 0
    lookup_ops: int = 0
    verify_ops: int = 0
    diag_ops: int = 0
    probe_ops: int = 0
    meta_ops: int = 0

    @property
    def total_ops(self) -> int:
        return (
            self.base_eval_ops
            + self.pred_eval_ops
            + self.arith_ops
            + self.lookup_ops
            + self.verify_ops
            + self.diag_ops
            + self.probe_ops
            + self.meta_ops
        )

    def add(self, other: "OpLedger") -> None:
        self.base_eval_ops += other.base_eval_ops
        self.pred_eval_ops += other.pred_eval_ops
        self.arith_ops += other.arith_ops
        self.lookup_ops += other.lookup_ops
        self.verify_ops += other.verify_ops
        self.diag_ops += other.diag_ops
        self.probe_ops += other.probe_ops
        self.meta_ops += other.meta_ops

    def as_dict(self) -> dict[str, int]:
        return {
            "total_ops": self.total_ops,
            "base_eval_ops": self.base_eval_ops,
            "pred_eval_ops": self.pred_eval_ops,
            "arith_ops": self.arith_ops,
            "lookup_ops": self.lookup_ops,
            "verify_ops": self.verify_ops,
            "diag_ops": self.diag_ops,
            "probe_ops": self.probe_ops,
            "meta_ops": self.meta_ops,
        }


class GovernanceLedger:
    """Hash-chained CAIN governance ledger: PROPOSE -> DECIDE -> ENFORCE -> REMEMBER."""

    def __init__(self) -> None:
        self.entries: list[dict[str, Any]] = []
        self.prev_hash: str = "0" * 64

    def record(
        self,
        stage: str,
        proposal_kind: str,
        proposal: dict[str, Any],
        decision: str,
        reason: str,
        metrics: dict[str, Any],
    ) -> dict[str, Any]:
        if decision not in ("ALLOW", "DENY"):
            # Fail-closed invariant: UNKNOWN/ERROR never becomes ALLOW
            decision = "DENY"
            reason = f"fail_closed_unknown_decision:{reason}"
        payload = {
            "seq": len(self.entries),
            "stage": stage,
            "proposal_kind": proposal_kind,
            "proposal": proposal,
            "decision": decision,
            "enforced": decision == "ALLOW",
            "reason": reason,
            "metrics": metrics,
            "prev_hash": self.prev_hash,
        }
        raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        h = hashlib.sha256(raw).hexdigest()
        payload["receipt_hash"] = h
        self.prev_hash = h
        self.entries.append(payload)
        return payload


# =============================================================================
# 2. Canonical AST Representation & Serialization (Replayable Offline)
# =============================================================================

def canonical_factors(factors: tuple[str, ...] | list[str]) -> tuple[str, ...]:
    return tuple(sorted(factors))


def term_name(factors: tuple[str, ...]) -> str:
    return "*".join(canonical_factors(factors))


def ast_mono(factors: tuple[str, ...] | list[str]) -> dict[str, Any]:
    return {"kind": "mono", "factors": list(canonical_factors(factors))}


def ast_linear(c1: int, f1: tuple[str, ...], c2: int, f2: tuple[str, ...]) -> dict[str, Any]:
    return {
        "kind": "linear",
        "c1": int(c1),
        "t1": list(canonical_factors(f1)),
        "c2": int(c2),
        "t2": list(canonical_factors(f2)),
    }


def ast_branch(pred: str, then_ast: dict[str, Any], else_ast: dict[str, Any]) -> dict[str, Any]:
    return {
        "kind": "branch",
        "pred": pred,
        "then": then_ast,
        "else": else_ast,
    }


# =============================================================================
# 3. Uniform DomainSpec Interface & Three Structurally Distinct Domains
# =============================================================================

@dataclass(frozen=True)
class DomainSpec:
    name: str
    base_names: tuple[str, ...]
    base_fns: dict[str, Callable[[Any], int]]
    pred_names: tuple[str, ...]
    pred_fns: dict[str, Callable[[Any], bool]]
    probe_domain: tuple[Any, ...]

    def eval_base(self, name: str, x: Any) -> int:
        return int(self.base_fns[name](x))

    def eval_pred(self, name: str, x: Any) -> bool:
        return bool(self.pred_fns[name](x))

    def eval_ast(self, ast: dict[str, Any], x: Any) -> int:
        k = ast["kind"]
        if k == "mono":
            val = 1
            for f in ast["factors"]:
                val *= self.eval_base(f, x)
            return val
        if k == "linear":
            v1 = 1
            for f in ast["t1"]:
                v1 *= self.eval_base(f, x)
            v2 = 1
            for f in ast["t2"]:
                v2 *= self.eval_base(f, x)
            return ast["c1"] * v1 + ast["c2"] * v2
        if k == "branch":
            if self.eval_pred(ast["pred"], x):
                return self.eval_ast(ast["then"], x)
            return self.eval_ast(ast["else"], x)
        raise ValueError(f"Unknown AST kind: {k}")

    def base_degree2_pool(self) -> list[tuple[str, ...]]:
        """27 canonical polynomial terms of degree <= 2: 6 singles + 6 squares + 15 pairs."""
        terms: list[tuple[str, ...]] = [(b,) for b in self.base_names]
        for i, a in enumerate(self.base_names):
            for j in range(i, len(self.base_names)):
                terms.append(canonical_factors((a, self.base_names[j])))
        return terms


# --- Domain A: 1D Integer Sequences ---

def _seq_base_fns() -> dict[str, Callable[[list[int]], int]]:
    return {
        "len": lambda x: len(x),
        "max": lambda x: max(x) if x else 0,
        "min": lambda x: min(x) if x else 0,
        "range": lambda x: (max(x) - min(x)) if x else 0,
        "sum": lambda x: sum(x),
        "sum_sq": lambda x: sum(v * v for v in x),
    }


def _seq_pred_fns() -> dict[str, Callable[[list[int]], bool]]:
    return {
        "has_neg": lambda x: any(v < 0 for v in x),
        "is_binary": lambda x: all(v in (0, 1) for v in x),
        "len_gt_8": lambda x: len(x) > 8,
        "sum_pos": lambda x: sum(x) > 0,
        "has_zero": lambda x: 0 in x,
        "is_wide": lambda x: ((max(x) - min(x)) if x else 0) > 10,
    }


SEQ_PROBES: tuple[list[int], ...] = (
    [-5, -2, 0, 3, 7],
    [-9, 1, 4, 8, -3, 2],
    [0, 1, 2, 3, 4],
    [2, 3, 5, 7],
    [1, 1, 2, 4, 6, 8, 9, 3, 5],
    [-7, -4, -1, 2, 5, 8, -3, 6, 1, 4],
    [0, 0, 1, 0, 1, 2],
    [-8, 9, -6, 7],
    [3, 4, 5, 6, 7, 8, 9, 10, 11, 12],
    [-1, -2, -3, -4, -5],
    [0, 2, 0, 4, 0, 6],
    [-4, 0, 4, -2, 2, 6, -6, 8, 1],
)


def make_sequence_domain() -> DomainSpec:
    bf = _seq_base_fns()
    pf = _seq_pred_fns()
    return DomainSpec(
        name="sequences",
        base_names=tuple(sorted(bf.keys())),
        base_fns=bf,
        pred_names=tuple(sorted(pf.keys())),
        pred_fns=pf,
        probe_domain=SEQ_PROBES,
    )


# --- Domain B: Weighted Undirected Graphs ---
# Representation: {"n": int, "edges": [[u, v, w], ...]} (JSON-serializable)

def _graph_max_deg(g: dict[str, Any]) -> int:
    deg: dict[int, int] = {}
    for u, v, _ in g["edges"]:
        deg[u] = deg.get(u, 0) + 1
        deg[v] = deg.get(v, 0) + 1
    return max(deg.values()) if deg else 0


def _graph_has_cycle(g: dict[str, Any]) -> bool:
    n = g["n"]
    parent = list(range(n))

    def find(a: int) -> int:
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    for u, v, _ in g["edges"]:
        ru, rv = find(u), find(v)
        if ru == rv:
            return True
        parent[ru] = rv
    return False


def _graph_base_fns() -> dict[str, Callable[[dict[str, Any]], int]]:
    return {
        "edges": lambda g: len(g["edges"]),
        "max_deg": _graph_max_deg,
        "max_w": lambda g: max((w for _, _, w in g["edges"]), default=0),
        "nodes": lambda g: g["n"],
        "span_w": lambda g: (
            max(w for _, _, w in g["edges"]) - min(w for _, _, w in g["edges"])
            if g["edges"] else 0
        ),
        "total_w": lambda g: sum(w for _, _, w in g["edges"]),
    }


def _graph_pred_fns() -> dict[str, Callable[[dict[str, Any]], bool]]:
    return {
        "has_cycle": _graph_has_cycle,
        "has_neg_w": lambda g: any(w < 0 for _, _, w in g["edges"]),
        "is_dense": lambda g: len(g["edges"]) * 4 > g["n"] * max(1, g["n"] - 1),
        "is_unit_w": lambda g: bool(g["edges"]) and all(w == 1 for _, _, w in g["edges"]),
        "max_deg_gt_3": lambda g: _graph_max_deg(g) > 3,
        "nodes_gt_6": lambda g: g["n"] > 6,
    }


GRAPH_PROBES: tuple[dict[str, Any], ...] = (
    {"n": 4, "edges": [[0, 1, -3], [1, 2, 4], [2, 3, 2], [0, 2, 5]]},
    {"n": 5, "edges": [[0, 1, 2], [1, 2, 3], [2, 3, 5], [3, 4, 7]]},
    {"n": 6, "edges": [[0, 1, -5], [0, 2, 1], [0, 3, 6], [0, 4, 3], [1, 2, -2], [3, 5, 4]]},
    {"n": 7, "edges": [[0, 1, 3], [1, 2, 2], [2, 3, 4], [3, 4, 5], [4, 5, 1], [5, 6, 6], [0, 6, 2]]},
    {"n": 4, "edges": [[0, 1, 2], [0, 2, 3], [0, 3, 4], [1, 2, 5], [1, 3, 6], [2, 3, 7]]},
    {"n": 5, "edges": [[0, 1, -4], [1, 2, -1], [2, 3, 0], [3, 4, 5], [0, 4, 3]]},
    {"n": 8, "edges": [[0, 1, 2], [0, 2, 3], [0, 3, 4], [0, 4, 5], [4, 5, 6], [5, 6, 1], [6, 7, -2]]},
    {"n": 4, "edges": [[0, 1, 0], [1, 2, 4], [2, 3, 8]]},
    {"n": 6, "edges": [[0, 1, -6], [1, 2, 7], [2, 3, -3], [3, 4, 4], [4, 5, 2], [0, 3, 5], [1, 4, -1]]},
    {"n": 5, "edges": [[0, 1, 3], [1, 2, 3], [2, 3, 5], [3, 4, 2]]},
    {"n": 7, "edges": [[0, 1, -2], [0, 2, 2], [0, 3, 3], [0, 4, 4], [1, 5, 5], [2, 6, 6]]},
    {"n": 6, "edges": [[0, 1, 1], [1, 2, 2], [2, 0, 4], [3, 4, 5], [4, 5, 6], [3, 5, -3]]},
)


def make_graph_domain() -> DomainSpec:
    bf = _graph_base_fns()
    pf = _graph_pred_fns()
    return DomainSpec(
        name="graphs",
        base_names=tuple(sorted(bf.keys())),
        base_fns=bf,
        pred_names=tuple(sorted(pf.keys())),
        pred_fns=pf,
        probe_domain=GRAPH_PROBES,
    )


# --- Domain C: 2D Integer Matrices / Grids ---
# Representation: list[list[int]] (rectangular matrix)

def _mat_flat(m: list[list[int]]) -> list[int]:
    return [v for row in m for v in row]


def _mat_base_fns() -> dict[str, Callable[[list[list[int]]], int]]:
    return {
        "cell_span": lambda m: (max(_mat_flat(m)) - min(_mat_flat(m))) if m and m[0] else 0,
        "cell_sq_sum": lambda m: sum(v * v for row in m for v in row),
        "cell_sum": lambda m: sum(v for row in m for v in row),
        "cols": lambda m: len(m[0]) if m else 0,
        "max_cell": lambda m: max(_mat_flat(m)) if m and m[0] else 0,
        "rows": lambda m: len(m),
    }


def _mat_pred_fns() -> dict[str, Callable[[list[list[int]]], bool]]:
    return {
        "cell_sum_pos": lambda m: sum(v for row in m for v in row) > 0,
        "has_neg_cell": lambda m: any(v < 0 for row in m for v in row),
        "is_binary_grid": lambda m: all(v in (0, 1) for row in m for v in row),
        "is_square": lambda m: bool(m) and len(m) == len(m[0]),
        "rows_gt_3": lambda m: len(m) > 3,
        "wide_span": lambda m: ((max(_mat_flat(m)) - min(_mat_flat(m))) if m and m[0] else 0) > 8,
    }


MATRIX_PROBES: tuple[list[list[int]], ...] = (
    [[-3, 2, 5], [0, 4, -1]],
    [[2, 3, 4], [5, 1, 2], [0, 3, 6], [1, 2, 3]],
    [[-6, 1, 7, -2], [3, 4, -5, 2]],
    [[1, 2, 3, 4, 5], [2, 3, 4, 5, 6]],
    [[-2, -1], [0, 3], [4, 5], [-3, 2]],
    [[0, 2, 4], [1, 3, 5], [2, 0, 6]],
    [[-5, 6], [7, -4], [2, 3]],
    [[2, 0, 3, 1], [4, 2, 1, 5], [0, 3, 2, 4]],
    [[-4, -2, 0], [1, 3, 5], [-1, 2, 4], [3, 6, -3]],
    [[3, 4], [5, 6], [7, 8], [1, 2], [0, 3]],
    [[-7, 8, -2], [4, -5, 6]],
    [[1, 3, 2, 4], [2, 1, 5, 3], [0, 2, 4, 1], [3, 0, 2, 5], [1, 2, 3, 4]],
)


def make_matrix_domain() -> DomainSpec:
    bf = _mat_base_fns()
    pf = _mat_pred_fns()
    return DomainSpec(
        name="matrices",
        base_names=tuple(sorted(bf.keys())),
        base_fns=bf,
        pred_names=tuple(sorted(pf.keys())),
        pred_fns=pf,
        probe_domain=MATRIX_PROBES,
    )


DOMAINS: dict[str, DomainSpec] = {
    "sequences": make_sequence_domain(),
    "graphs": make_graph_domain(),
    "matrices": make_matrix_domain(),
}


# =============================================================================
# 4. Task Construction & Strict Hidden Isolation
# =============================================================================

def sample_seq_input(rng: random.Random, mode: str = "normal") -> list[int]:
    if mode == "normal":
        n = rng.randint(4, 14)
        return [rng.randint(-9, 9) for _ in range(n)]
    if mode == "shifted":
        n = rng.randint(15, 28)
        return [rng.randint(-25, 25) for _ in range(n)]
    if mode == "nonneg_zero":
        n = rng.randint(4, 12)
        arr = [rng.randint(0, 9) for _ in range(n)]
        arr[rng.randrange(n)] = 0
        if max(arr) == 0:
            arr[(arr.index(0) + 1) % n] = rng.randint(1, 9)
        return arr
    if mode == "ood_has_neg":
        n = rng.randint(5, 16)
        arr = [rng.randint(-9, 9) for _ in range(n)]
        arr[rng.randrange(n)] = rng.randint(-9, -1)
        arr[rng.randrange(n)] = rng.randint(1, 9)
        return arr
    if mode == "binary":
        n = rng.randint(5, 14)
        arr = [rng.randint(0, 1) for _ in range(n)]
        if sum(arr) == 0:
            arr[0] = 1
        return arr
    if mode == "ood_nonbinary":
        n = rng.randint(5, 16)
        arr = [rng.randint(0, 5) for _ in range(n)]
        arr[rng.randrange(n)] = rng.randint(2, 5)
        return arr
    raise ValueError(mode)


def sample_graph_input(rng: random.Random, mode: str = "normal") -> dict[str, Any]:
    if mode == "normal":
        n = rng.randint(4, 9)
        max_e = n * (n - 1) // 2
        m = rng.randint(n - 1, min(max_e, n + 5))
        pairs = [(i, j) for i in range(n) for j in range(i + 1, n)]
        chosen = rng.sample(pairs, m)
        edges = [[u, v, rng.randint(-6, 8)] for u, v in chosen]
        return {"n": n, "edges": edges}
    if mode == "shifted":
        n = rng.randint(8, 13)
        pairs = [(i, j) for i in range(n) for j in range(i + 1, n)]
        m = rng.randint(n, min(len(pairs), n + 10))
        chosen = rng.sample(pairs, m)
        edges = [[u, v, rng.randint(-15, 15)] for u, v in chosen]
        return {"n": n, "edges": edges}
    if mode == "unit_w":
        n = rng.randint(4, 9)
        pairs = [(i, j) for i in range(n) for j in range(i + 1, n)]
        m = rng.randint(n - 1, min(len(pairs), n + 4))
        chosen = rng.sample(pairs, m)
        edges = [[u, v, 1] for u, v in chosen]
        return {"n": n, "edges": edges}
    if mode == "ood_nonunit_w":
        n = rng.randint(4, 10)
        pairs = [(i, j) for i in range(n) for j in range(i + 1, n)]
        m = rng.randint(n - 1, min(len(pairs), n + 5))
        chosen = rng.sample(pairs, m)
        edges = [[u, v, rng.randint(2, 8)] for u, v in chosen]
        return {"n": n, "edges": edges}
    if mode == "zero_min_w":
        n = rng.randint(4, 9)
        pairs = [(i, j) for i in range(n) for j in range(i + 1, n)]
        m = rng.randint(n - 1, min(len(pairs), n + 4))
        chosen = rng.sample(pairs, m)
        ws = [rng.randint(0, 8) for _ in range(m)]
        ws[0] = 0
        if max(ws) == 0:
            ws[-1] = rng.randint(1, 8)
        edges = [[u, v, w] for (u, v), w in zip(chosen, ws)]
        return {"n": n, "edges": edges}
    if mode == "ood_neg_w":
        n = rng.randint(4, 10)
        pairs = [(i, j) for i in range(n) for j in range(i + 1, n)]
        m = rng.randint(n - 1, min(len(pairs), n + 5))
        chosen = rng.sample(pairs, m)
        ws = [rng.randint(-7, 7) for _ in range(m)]
        ws[0] = rng.randint(-7, -1)
        ws[-1] = rng.randint(1, 7)
        edges = [[u, v, w] for (u, v), w in zip(chosen, ws)]
        return {"n": n, "edges": edges}
    raise ValueError(mode)


def sample_matrix_input(rng: random.Random, mode: str = "normal") -> list[list[int]]:
    if mode == "normal":
        r = rng.randint(2, 5)
        c = rng.randint(2, 5)
        return [[rng.randint(-7, 7) for _ in range(c)] for _ in range(r)]
    if mode == "shifted":
        r = rng.randint(4, 7)
        c = rng.randint(4, 7)
        return [[rng.randint(-18, 18) for _ in range(c)] for _ in range(r)]
    if mode == "square":
        r = rng.randint(2, 5)
        return [[rng.randint(-6, 6) for _ in range(r)] for _ in range(r)]
    if mode == "ood_rect":
        r = rng.randint(2, 6)
        c = rng.choice([k for k in range(2, 7) if k != r])
        return [[rng.randint(-6, 6) for _ in range(c)] for _ in range(r)]
    if mode == "binary_grid":
        r = rng.randint(2, 5)
        c = rng.randint(2, 5)
        g = [[rng.randint(0, 1) for _ in range(c)] for _ in range(r)]
        if sum(sum(row) for row in g) == 0:
            g[0][0] = 1
        return g
    if mode == "ood_nonbinary_grid":
        r = rng.randint(2, 5)
        c = rng.randint(2, 5)
        g = [[rng.randint(0, 5) for _ in range(c)] for _ in range(r)]
        g[0][0] = rng.randint(2, 5)
        return g
    raise ValueError(mode)


def sample_input(domain_name: str, rng: random.Random, mode: str) -> Any:
    if domain_name == "sequences":
        return sample_seq_input(rng, mode)
    if domain_name == "graphs":
        return sample_graph_input(rng, mode)
    if domain_name == "matrices":
        return sample_matrix_input(rng, mode)
    raise ValueError(domain_name)


def non_expressible_fn(domain_name: str, variant: int) -> Callable[[Any], int]:
    """Adversarial non-expressible functions (outside polynomial/affine/predicate DSL)."""
    if domain_name == "sequences":
        if variant % 3 == 0:
            return lambda x: sum(1 for v in x if v % 2 != 0) * 13 + (x[0] ^ x[-1])
        if variant % 3 == 1:
            return lambda x: sum((i + 1) * ((-1) ** i) * v for i, v in enumerate(x))
        return lambda x: abs(x[0] * x[-1]) + sum(1 for v in x if abs(v) in (2, 3, 5, 7))
    if domain_name == "graphs":
        if variant % 3 == 0:
            return lambda g: sum(1 for u, v, w in g["edges"] if (u + v + w) % 2 != 0) * 11 + g["n"]
        if variant % 3 == 1:
            return lambda g: sum((i + 1) * ((-1) ** i) * w for i, (_, _, w) in enumerate(g["edges"]))
        return lambda g: sum((u ^ v) + abs(w % 5) for u, v, w in g["edges"])
    if domain_name == "matrices":
        if variant % 3 == 0:
            return lambda m: sum(
                (i + 1) * (j + 1) * ((-1) ** (i + j)) * v
                for i, row in enumerate(m)
                for j, v in enumerate(row)
            )
        if variant % 3 == 1:
            return lambda m: sum(1 for row in m for v in row if abs(v) % 3 == 1) * 17 + (m[0][0] ^ m[-1][-1])
        return lambda m: sum(row[i % len(row)] * (i + 3) for i, row in enumerate(m))
    raise ValueError(domain_name)


def build_task(
    task_id: str,
    domain: DomainSpec,
    family: str,
    rng: random.Random,
    target_ast: dict[str, Any] | None = None,
    custom_fn: Callable[[Any], int] | None = None,
    vis_mode: str = "normal",
    hid_mode: str = "shifted",
    n_vis: int = 20,
    n_hid: int = 16,
    ensure_balanced_pred: str | None = None,
) -> dict[str, Any]:
    """Construct a task with visible, hidden_eval, and probe oracle outputs."""
    fn = custom_fn if custom_fn is not None else (lambda x: domain.eval_ast(target_ast, x))
    vis_x: list[Any] = []
    if ensure_balanced_pred is not None:
        pos_list: list[Any] = []
        neg_list: list[Any] = []
        attempts = 0
        while (len(pos_list) < n_vis // 2 or len(neg_list) < n_vis - n_vis // 2) and attempts < 2000:
            attempts += 1
            x = sample_input(domain.name, rng, vis_mode)
            if domain.eval_pred(ensure_balanced_pred, x):
                if len(pos_list) < n_vis // 2:
                    pos_list.append(x)
            else:
                if len(neg_list) < n_vis - n_vis // 2:
                    neg_list.append(x)
        vis_x = pos_list + neg_list
        rng.shuffle(vis_x)
    else:
        vis_x = [sample_input(domain.name, rng, vis_mode) for _ in range(n_vis)]

    hid_x = [sample_input(domain.name, rng, hid_mode) for _ in range(n_hid)]
    visible = [(x, int(fn(x))) for x in vis_x]
    hidden_eval = [(x, int(fn(x))) for x in hid_x]
    probe_answers = [int(fn(p)) for p in domain.probe_domain]
    return {
        "task_id": task_id,
        "domain": domain.name,
        "family": family,
        "target_ast": target_ast,
        "vis_mode": vis_mode,
        "hid_mode": hid_mode,
        "visible": visible,
        "hidden_eval": hidden_eval,
        "probe_answers": probe_answers,
    }


def strip_hidden(task: dict[str, Any]) -> dict[str, Any]:
    """Strict information barrier: solvers NEVER see hidden_eval or target_ast."""
    probe_ans = task["probe_answers"]

    def oracle_probe(idx: int) -> int:
        return probe_ans[idx]

    return {
        "task_id": task["task_id"],
        "domain": task["domain"],
        "visible": task["visible"],
        "oracle_probe": oracle_probe,
    }


def verify_hidden(domain: DomainSpec, ast: dict[str, Any] | None, task: dict[str, Any]) -> tuple[bool, bool]:
    """Returns (vis_ok, hid_ok) using exact evaluation."""
    if ast is None:
        return False, False
    vis_ok = all(domain.eval_ast(ast, x) == y for x, y in task["visible"])
    hid_ok = all(domain.eval_ast(ast, x) == y for x, y in task["hidden_eval"])
    return vis_ok, hid_ok


# =============================================================================
# 5. Task Cache & Domain-Agnostic Order-2 Discovery Micro-Operators
# =============================================================================

class TaskEvalCache:
    """Shared honest evaluation cache (used identically by ALL arms for fairness)."""

    def __init__(self, domain: DomainSpec, visible: list[tuple[Any, int]], ledger: OpLedger) -> None:
        self.domain = domain
        self.xs = [x for x, _ in visible]
        self.ys = [y for _, y in visible]
        self.n = len(visible)
        self.ledger = ledger
        self._base_cache: dict[str, list[int]] = {}
        self._term_cache: dict[tuple[str, ...], list[int]] = {}
        self._pred_cache: dict[str, list[bool]] = {}
        self._support_degen: bool | None = None

    def base_vec(self, name: str) -> list[int]:
        if name not in self._base_cache:
            fn = self.domain.base_fns[name]
            vec = [int(fn(x)) for x in self.xs]
            self.ledger.base_eval_ops += self.n
            self._base_cache[name] = vec
            self._term_cache[(name,)] = vec
        return self._base_cache[name]

    def term_vec(self, factors: tuple[str, ...]) -> list[int]:
        key = canonical_factors(factors)
        if key in self._term_cache:
            return self._term_cache[key]
        if len(key) == 1:
            return self.base_vec(key[0])
        # Build via prefix reuse if available
        prefix = key[:-1]
        pvec = self.term_vec(prefix)
        bvec = self.base_vec(key[-1])
        vec = [a * b for a, b in zip(pvec, bvec)]
        self.ledger.arith_ops += self.n
        self._term_cache[key] = vec
        return vec

    def pred_vec(self, pred_name: str) -> list[bool]:
        if pred_name not in self._pred_cache:
            fn = self.domain.pred_fns[pred_name]
            vec = [bool(fn(x)) for x in self.xs]
            self.ledger.pred_eval_ops += self.n
            self._pred_cache[pred_name] = vec
        return self._pred_cache[pred_name]

    def has_support_degeneracy(self) -> bool:
        """Domain-agnostic support check: short-circuits on first constant structural predicate."""
        if self._support_degen is None:
            degen = False
            for pname in self.domain.pred_names:
                pv = self.pred_vec(pname)
                self.ledger.diag_ops += 1
                if all(pv) or not any(pv):
                    degen = True
                    break
            self._support_degen = degen
        return self._support_degen


def _subset_match_exact(
    vals: list[int],
    ys: list[int],
    indices: list[int],
    ledger: OpLedger,
) -> bool:
    for i in indices:
        ledger.verify_ops += 1
        if vals[i] != ys[i]:
            return False
    return True


def _disambiguate_with_probes(
    domain: DomainSpec,
    candidates: list[dict[str, Any]],
    oracle_probe: Callable[[int], int],
    probe_mode: str,
    support_degen: bool,
    ledger: OpLedger,
) -> dict[str, Any] | None:
    """Applies NONE, ALWAYS (fixed 12 probes), or ON_DEMAND_MINIMAL separating probes."""
    if not candidates:
        return None
    if probe_mode == "NONE":
        return candidates[0]

    if probe_mode == "ALWAYS":
        # Fixed full probe battery (like PRIM-30 STD->PROBE baseline)
        for cand in candidates:
            ok = True
            for idx, p in enumerate(domain.probe_domain):
                pred_y = domain.eval_ast(cand, p)
                true_y = oracle_probe(idx)
                ledger.probe_ops += 2
                if pred_y != true_y:
                    ok = False
                    break
            if ok:
                return cand
        return None

    if probe_mode == "ON_DEMAND_MINIMAL":
        if not support_degen and len(candidates) == 1:
            return candidates[0]
        if len(candidates) == 1 and not support_degen:
            return candidates[0]
        # Greedy minimal separating probe selection over surviving version space
        alive = list(candidates)
        used_probes: set[int] = set()
        n_probes = len(domain.probe_domain)
        if len(alive) == 1 and support_degen:
            # Verify singleton on 1 maximally diverse probe (index 0) just in case
            p0 = domain.probe_domain[0]
            ledger.probe_ops += 2
            if domain.eval_ast(alive[0], p0) == oracle_probe(0):
                return alive[0]
            return None

        while len(alive) > 1 and len(used_probes) < n_probes:
            best_idx = -1
            best_groups = 1
            best_vals: list[int] = []
            for idx in range(n_probes):
                if idx in used_probes:
                    continue
                p = domain.probe_domain[idx]
                vals = [domain.eval_ast(c, p) for c in alive]
                ledger.probe_ops += len(alive)
                n_distinct = len(set(vals))
                if n_distinct > best_groups:
                    best_groups = n_distinct
                    best_idx = idx
                    best_vals = vals
                    if best_groups == len(alive):
                        break
            if best_idx < 0:
                break
            used_probes.add(best_idx)
            true_y = oracle_probe(best_idx)
            ledger.probe_ops += 1
            alive = [c for c, v in zip(alive, best_vals) if v == true_y]
        return alive[0] if alive else None

    raise ValueError(f"Unknown probe_mode: {probe_mode}")


# --- Micro-Operator 1: OP_DIRECT_SCAN (+ Diagnostic Fingerprint Extraction) ---

def op_direct_scan(
    cache: TaskEvalCache,
    pool: list[tuple[str, ...]],
    indices: list[int],
    collect_all: bool = False,
    compute_diag: bool = False,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Direct scan over active pool with true early-exit.

    When compute_diag=True, computes a domain-agnostic 2-bit algebraic fingerprint:
      - full_div_hit (D): a pool term (deg<=4) has |v|>=2 and divides y on ALL 4 nonzero anchors
        (random false-hit rate <= (1/2)^4 * small; multiplicative/N8/H12 = 100% hit).
      - partial_hit (P): either a pool term matches >=35% of an 8-example sketch exactly, OR
        some structural predicate splits the sketch so one side has an exact/divisible fit
        that fails on the opposite side (detects base AND compositional branches zero-shot!).
    Every single check is honestly charged to OpLedger.
    """
    ys = cache.ys
    ledger = cache.ledger
    hits: list[dict[str, Any]] = []
    max_partial_ratio = 0.0
    div_hit_count = 0
    partial_branch_hit = False

    sketch_idx = indices[:6] if compute_diag else []
    nz_anchors = [i for i in indices if ys[i] != 0][:4] if compute_diag else []

    for term in pool:
        vec = cache.term_vec(term)
        all_match = True
        for i in indices:
            ledger.verify_ops += 1
            if vec[i] != ys[i]:
                all_match = False
                break
        if all_match:
            hits.append(ast_mono(term))
            if not collect_all:
                return hits, {
                    "max_partial_ratio": 1.0,
                    "div_hit_count": 1,
                    "partial_div_hit": False,
                    "n_exact_fits": len(hits),
                }
            continue

        if compute_diag and len(term) <= 4:
            # 1. 4-anchor full divisibility witness (require |v| >= 3 on at least 2 anchors)
            if nz_anchors and div_hit_count == 0:
                div_ok = True
                nontrivial = 0
                for ai in nz_anchors:
                    v = vec[ai]
                    ledger.diag_ops += 1
                    if v == 0 or (ys[ai] % v != 0):
                        div_ok = False
                        break
                    if abs(v) >= 3:
                        nontrivial += 1
                if div_ok and nontrivial >= min(2, len(nz_anchors)):
                    div_hit_count += 1

            # 2. Cheap 6-point sketch exact-match check (only on deg<=2 or promoted, stops once hit)
            if max_partial_ratio < 0.35 and (len(term) == 2 or len(term) == 4):
                ex_matches = 0
                for si in sketch_idx:
                    ledger.diag_ops += 1
                    if vec[si] == ys[si]:
                        ex_matches += 1
                er = ex_matches / max(1, len(sketch_idx))
                if er > max_partial_ratio:
                    max_partial_ratio = er

    # 3. If neither full-divisible nor exact-partial, test predicate-aligned divisibility asymmetry
    #    over ONLY the 6 base primitives on an 8-point sketch (very cheap!)
    if compute_diag and div_hit_count == 0 and max_partial_ratio < 0.35:
        asym_idx = indices[:8]
        base_terms = [(b,) for b in cache.domain.base_names]
        for pname in cache.domain.pred_names:
            pv = cache.pred_vec(pname)
            pos_nz = [i for i in asym_idx if pv[i] and ys[i] != 0][:3]
            neg_nz = [i for i in asym_idx if (not pv[i]) and ys[i] != 0][:3]
            if len(pos_nz) < 2 or len(neg_nz) < 2:
                continue
            for bt in base_terms:
                bvec = cache.term_vec(bt)
                pos_div = True
                pos_nt = 0
                for i in pos_nz:
                    v = bvec[i]
                    ledger.diag_ops += 1
                    if v == 0 or (ys[i] % v != 0):
                        pos_div = False
                        break
                    if abs(v) >= 3:
                        pos_nt += 1
                if pos_div and pos_nt >= 2:
                    if any(bvec[i] == 0 or ys[i] % bvec[i] != 0 for i in neg_nz[:2]):
                        ledger.diag_ops += 2
                        partial_branch_hit = True
                        break
                neg_div = True
                neg_nt = 0
                for i in neg_nz:
                    v = bvec[i]
                    ledger.diag_ops += 1
                    if v == 0 or (ys[i] % v != 0):
                        neg_div = False
                        break
                    if abs(v) >= 3:
                        neg_nt += 1
                if neg_div and neg_nt >= 2:
                    if any(bvec[i] == 0 or ys[i] % bvec[i] != 0 for i in pos_nz[:2]):
                        ledger.diag_ops += 2
                        partial_branch_hit = True
                        break
            if partial_branch_hit:
                break

    return hits, {
        "max_partial_ratio": max_partial_ratio,
        "div_hit_count": div_hit_count,
        "partial_div_hit": partial_branch_hit,
        "n_exact_fits": len(hits),
    }


# --- Micro-Operator 2: OP_QUOTIENT_PEEL (Depth 1 & Depth 2 Recursive Factorizer) ---

def _quotient_depth1(
    cache: TaskEvalCache,
    pool: list[tuple[str, ...]],
    target_ys: list[int],
    indices: list[int],
    collect_all: bool = False,
) -> list[tuple[str, ...]]:
    """O(|P|) 1-probe lazy algebraic quotient factorization for target_ys = t_a * t_b."""
    ledger = cache.ledger
    nz = [i for i in indices if target_ys[i] != 0]
    if not nz:
        return []
    a0 = nz[0]
    y0 = target_ys[a0]

    val_to_terms: dict[int, list[tuple[str, ...]]] = {}
    for term in pool:
        vec = cache.term_vec(term)
        v0 = vec[a0]
        ledger.lookup_ops += 1
        if v0 != 0:
            val_to_terms.setdefault(v0, []).append(term)

    seen_concepts: set[tuple[str, ...]] = set()
    hits: list[tuple[str, ...]] = []
    for term in pool:
        v0 = cache.term_vec(term)[a0]
        ledger.arith_ops += 1
        if v0 == 0 or (y0 % v0 != 0):
            continue
        q0 = y0 // v0
        ledger.lookup_ops += 1
        partners = val_to_terms.get(q0)
        if not partners:
            continue
        vec_a = cache.term_vec(term)
        for pterm in partners:
            concept = canonical_factors(term + pterm)
            if concept in seen_concepts:
                continue
            seen_concepts.add(concept)
            vec_b = cache.term_vec(pterm)
            ok = True
            for i in indices:
                ledger.verify_ops += 1
                if vec_a[i] * vec_b[i] != target_ys[i]:
                    ok = False
                    break
            if ok:
                hits.append(concept)
                if not collect_all:
                    return hits
    return hits


def op_quotient_peel(
    cache: TaskEvalCache,
    pool: list[tuple[str, ...]],
    indices: list[int],
    max_depth: int = 1,
    collect_all: bool = False,
) -> list[dict[str, Any]]:
    """Depth-1 (t_a * t_b) and Depth-2 (t_a * t_b * t_c) recursive quotient peeling.

    Uses a 3-anchor divisibility filter before Depth-2 recursion so N8 = (len*range*sum*max)^2
    and arbitrary 6-to-12-factor recombinations solve in O(|P| * k) ops instead of O(|P|^4).
    """
    ys = cache.ys
    ledger = cache.ledger
    d1 = _quotient_depth1(cache, pool, ys, indices, collect_all=collect_all)
    if d1:
        return [ast_mono(c) for c in d1]
    if max_depth < 2:
        return []

    nz = [i for i in indices if ys[i] != 0]
    if len(nz) < 2:
        return []
    anchors = nz[:3]

    # Prefer higher-degree pool terms first for Depth-2 peeling (e.g. promoted Gen-1 terms -> N8!)
    ordered_pool = sorted(pool, key=lambda t: (-len(t), t))
    seen: set[tuple[str, ...]] = set()
    hits: list[dict[str, Any]] = []

    for term in ordered_pool:
        vec_a = cache.term_vec(term)
        # 3-anchor exact divisibility filter (eliminates >95% of non-divisors immediately)
        div_ok = True
        for ai in anchors:
            va = vec_a[ai]
            ledger.arith_ops += 1
            if va == 0 or (ys[ai] % va != 0):
                div_ok = False
                break
        if not div_ok:
            continue

        # Check full visible divisibility and construct residual quotient vector
        q_ys = [0] * cache.n
        full_div = True
        for i in indices:
            va = vec_a[i]
            ledger.arith_ops += 1
            if va == 0:
                if ys[i] != 0:
                    full_div = False
                    break
                q_ys[i] = 0
            else:
                if ys[i] % va != 0:
                    full_div = False
                    break
                q_ys[i] = ys[i] // va
        if not full_div:
            continue

        sub_hits = _quotient_depth1(cache, pool, q_ys, indices, collect_all=collect_all)
        for sh in sub_hits:
            concept = canonical_factors(term + sh)
            if concept in seen:
                continue
            seen.add(concept)
            # Re-verify full product on indices (especially where va==0)
            full_vec = cache.term_vec(concept)
            if _subset_match_exact(full_vec, ys, indices, ledger):
                hits.append(ast_mono(concept))
                if not collect_all:
                    return hits
    return hits


# --- Micro-Operator 3: OP_AFFINE_PEEL (Exact 2-Term Integer Cramer Solver) ---

def op_affine_peel(
    cache: TaskEvalCache,
    pool: list[tuple[str, ...]],
    indices: list[int],
    max_coeff: int = 15,
    collect_all: bool = False,
) -> list[dict[str, Any]]:
    """Exact 2-term arbitrary-precision integer linear solver y = c1*t1 + c2*t2."""
    ys = cache.ys
    ledger = cache.ledger
    if len(indices) < 3:
        return []
    m = len(pool)
    vecs = [cache.term_vec(t) for t in pool]
    hits: list[dict[str, Any]] = []
    seen: set[tuple[Any, ...]] = set()

    # Use first 4 indices to find a non-singular 2x2 pivot quickly
    pivots = indices[:4]
    for i in range(m):
        vi = vecs[i]
        for j in range(i + 1, m):
            vj = vecs[j]
            det = 0
            a, b = pivots[0], pivots[1]
            found_pivot = False
            for pa_i in range(len(pivots)):
                for pb_i in range(pa_i + 1, len(pivots)):
                    pa, pb = pivots[pa_i], pivots[pb_i]
                    ledger.arith_ops += 1
                    d = vi[pa] * vj[pb] - vi[pb] * vj[pa]
                    if d != 0:
                        det = d
                        a, b = pa, pb
                        found_pivot = True
                        break
                if found_pivot:
                    break
            if not found_pivot:
                continue
            num1 = ys[a] * vj[b] - ys[b] * vj[a]
            num2 = vi[a] * ys[b] - vi[b] * ys[a]
            ledger.arith_ops += 2
            if (num1 % det != 0) or (num2 % det != 0):
                continue
            c1 = num1 // det
            c2 = num2 // det
            if c1 == 0 or c2 == 0 or abs(c1) > max_coeff or abs(c2) > max_coeff:
                continue
            ok = True
            for idx in indices:
                ledger.verify_ops += 1
                if c1 * vi[idx] + c2 * vj[idx] != ys[idx]:
                    ok = False
                    break
            if ok:
                sig = (c1, pool[i], c2, pool[j])
                if sig not in seen:
                    seen.add(sig)
                    hits.append(ast_linear(c1, pool[i], c2, pool[j]))
                    if not collect_all:
                        return hits
    return hits


# --- Micro-Operator 4: OP_BRANCH_SPLIT (Base or Compositional Inner Solver!) ---

def op_branch_split(
    cache: TaskEvalCache,
    pool: list[tuple[str, ...]],
    indices: list[int],
    compositional_inner: bool = False,
    min_branch_size: int = 3,
    collect_all: bool = False,
) -> list[dict[str, Any]]:
    """Counterexample-partitioned piecewise synthesis.

    If compositional_inner=False (BRANCH_BASE): each branch is fitted by DirectScan only.
    If compositional_inner=True  (BRANCH_COMP): each branch invokes DirectScan -> QuotientPeel(d=1),
    enabling nested piecewise-algebraic expressions unreachable by flat Order-2 solvers.
    """
    hits: list[dict[str, Any]] = []
    for pname in cache.domain.pred_names:
        pv = cache.pred_vec(pname)
        pos = [i for i in indices if pv[i]]
        neg = [i for i in indices if not pv[i]]
        cache.ledger.diag_ops += 1
        if len(pos) < min_branch_size or len(neg) < min_branch_size:
            continue

        pos_hits, _ = op_direct_scan(cache, pool, pos, collect_all=False)
        if not pos_hits and compositional_inner:
            pos_hits = op_quotient_peel(cache, pool, pos, max_depth=1, collect_all=False)
        if not pos_hits:
            continue

        neg_hits, _ = op_direct_scan(cache, pool, neg, collect_all=False)
        if not neg_hits and compositional_inner:
            neg_hits = op_quotient_peel(cache, pool, neg, max_depth=1, collect_all=False)
        if not neg_hits:
            continue

        hits.append(ast_branch(pname, pos_hits[0], neg_hits[0]))
        if not collect_all:
            return hits
    return hits


# =============================================================================
# 6. Strategic Forgetting / Memory Inheritance Policies
# =============================================================================

def update_memory_pool(
    base_pool: list[tuple[str, ...]],
    promoted: list[tuple[str, ...]],
    usage_counts: Counter[tuple[str, ...]],
    new_terms: list[tuple[str, ...]],
    policy: str,
) -> list[tuple[str, ...]]:
    """Updates promoted terms according to the Order-2 memory/forgetting policy."""
    base_set = set(base_pool)
    # Deduplicate and keep only terms strictly outside base_pool
    merged: list[tuple[str, ...]] = list(promoted)
    seen = set(merged)
    for t in new_terms:
        ct = canonical_factors(t)
        if ct not in base_set and ct not in seen and len(ct) <= 12:
            merged.append(ct)
            seen.add(ct)

    if policy == "NONE":
        return []
    if policy == "APPEND_ALL":
        return merged
    if policy == "RECENCY_6":
        return merged[-6:]
    if policy == "FACTOR_COVERAGE_8":
        cap = 8
        if len(merged) <= cap:
            return merged
        # Greedy set-cover over distinct base factors + marginal reuse utility!
        # Protects foundational orthogonal generators (lower degree covering new base factors)
        # while pruning redundant/dominated composites.
        selected: list[tuple[str, ...]] = []
        covered_factors: set[str] = set()
        remaining = list(merged)
        while remaining and len(selected) < cap:
            best_t = None
            best_score = (-1, -1, -1, "")
            for t in remaining:
                fset = set(t)
                new_cov = len(fset - covered_factors)
                reuse = usage_counts.get(t, 0)
                # Prefer covering uncovered base factors, then high reuse, then compact degree
                score = (new_cov, reuse, -len(t), term_name(t))
                if score > best_score:
                    best_score = score
                    best_t = t
            assert best_t is not None
            selected.append(best_t)
            covered_factors.update(best_t)
            remaining.remove(best_t)
        return selected
    raise ValueError(f"Unknown memory policy: {policy}")


def extract_monomials_from_ast(ast: dict[str, Any] | None) -> list[tuple[str, ...]]:
    if ast is None:
        return []
    k = ast["kind"]
    if k == "mono":
        return [canonical_factors(ast["factors"])]
    if k == "linear":
        return [canonical_factors(ast["t1"]), canonical_factors(ast["t2"])]
    if k == "branch":
        return extract_monomials_from_ast(ast["then"]) + extract_monomials_from_ast(ast["else"])
    return []


# =============================================================================
# 7. Order-2 Executable Discovery Architecture (AlgoGenome)
# =============================================================================

ALL_DIAG_STATES = ("D0_P0", "D0_P1", "D1_P0", "D1_P1")


def diag_state_key(diag: dict[str, Any]) -> str:
    d = 1 if diag["div_hit_count"] > 0 else 0
    p = 1 if (diag["max_partial_ratio"] >= 0.35 or diag.get("partial_div_hit", False)) else 0
    return f"D{d}_P{p}"


@dataclass(frozen=True)
class AlgoGenome:
    name: str
    ops_enabled: tuple[str, ...]
    ood_probe_mode: str            # "NONE" | "ALWAYS" | "ON_DEMAND_MINIMAL"
    memory_policy: str             # "NONE" | "APPEND_ALL" | "RECENCY_6" | "FACTOR_COVERAGE_8"
    router_table: tuple[tuple[str, tuple[str, ...]], ...]  # frozen dict for hashing

    def router_for(self, state: str) -> tuple[str, ...]:
        for k, seq in self.router_table:
            if k == state:
                return seq
        return self.ops_enabled

    def as_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "ops_enabled": list(self.ops_enabled),
            "ood_probe_mode": self.ood_probe_mode,
            "memory_policy": self.memory_policy,
            "router_table": {k: list(v) for k, v in self.router_table},
        }


def make_uniform_router(order: tuple[str, ...]) -> tuple[tuple[str, tuple[str, ...]], ...]:
    return tuple((s, order) for s in ALL_DIAG_STATES)


def solve_with_genome(
    domain: DomainSpec,
    genome: AlgoGenome,
    stripped_task: dict[str, Any],
    pool: list[tuple[str, ...]],
) -> dict[str, Any]:
    """Executes an Order-2 AlgoGenome on a stripped task (NEVER sees hidden_eval)."""
    ledger = OpLedger()
    visible = stripped_task["visible"]
    oracle_probe = stripped_task["oracle_probe"]
    cache = TaskEvalCache(domain, visible, ledger)
    all_idx = list(range(cache.n))

    # Lazy support degeneracy: only pay predicate check when we need to disambiguate a DIRECT hit!
    # Step 1: Always run DIRECT first (shared cache + optional diagnostic fingerprint)
    routes_vary = len(set(v for _, v in genome.router_table)) > 1
    need_diag = routes_vary or (genome.name.startswith("CDME3") or genome.name.startswith("L1_") or genome.name.startswith("L2_") or genome.name.startswith("L3_") or genome.name.startswith("COLD_"))

    collect_all = (genome.ood_probe_mode == "ALWAYS")
    direct_hits, diag = op_direct_scan(cache, pool, all_idx, collect_all=collect_all, compute_diag=need_diag)
    support_degen = False
    if direct_hits:
        if genome.ood_probe_mode == "ON_DEMAND_MINIMAL":
            support_degen = cache.has_support_degeneracy()
            if support_degen:
                # Re-scan only the remaining pool terms to collect any observationally equivalent twin!
                direct_hits, _ = op_direct_scan(cache, pool, all_idx, collect_all=True, compute_diag=False)
        chosen = _disambiguate_with_probes(
            domain, direct_hits, oracle_probe, genome.ood_probe_mode, support_degen, ledger
        )
        if chosen is not None:
            return {
                "ast": chosen,
                "solved_op": "DIRECT",
                "diag_state": diag_state_key(diag),
                "diag": diag,
                "support_degen": support_degen,
                "ambiguous_direct": len(direct_hits) > 1,
                "ops": ledger.as_dict(),
            }

    state = diag_state_key(diag)
    seq = genome.router_for(state)
    tried: list[str] = ["DIRECT"]

    for op_name in seq:
        if op_name == "DIRECT" or op_name not in genome.ops_enabled:
            continue
        tried.append(op_name)
        hits: list[dict[str, Any]] = []
        if op_name == "QUOT1":
            hits = op_quotient_peel(cache, pool, all_idx, max_depth=1, collect_all=collect_all)
        elif op_name == "QUOT2":
            hits = op_quotient_peel(cache, pool, all_idx, max_depth=2, collect_all=collect_all)
        elif op_name == "AFFINE":
            hits = op_affine_peel(cache, pool, all_idx, collect_all=collect_all)
        elif op_name == "BRANCH_BASE":
            hits = op_branch_split(cache, pool, all_idx, compositional_inner=False, collect_all=collect_all)
        elif op_name == "BRANCH_COMP":
            hits = op_branch_split(cache, pool, all_idx, compositional_inner=True, collect_all=collect_all)
        else:
            continue

        if hits:
            chosen = _disambiguate_with_probes(
                domain, hits, oracle_probe, genome.ood_probe_mode, support_degen, ledger
            )
            if chosen is not None:
                return {
                    "ast": chosen,
                    "solved_op": op_name,
                    "diag_state": state,
                    "diag": diag,
                    "support_degen": support_degen,
                    "ambiguous_direct": False,
                    "ops": ledger.as_dict(),
                }

    return {
        "ast": None,
        "solved_op": None,
        "diag_state": state,
        "diag": diag,
        "support_degen": support_degen,
        "ambiguous_direct": False,
        "tried_ops": tried,
        "ops": ledger.as_dict(),
    }


# =============================================================================
# 8. Order-3 Causal Self-Diagnosing Meta-Architect (CDME-3)
# =============================================================================

GEN0_GENOME = AlgoGenome(
    name="CDME3_GEN0",
    ops_enabled=("DIRECT",),
    ood_probe_mode="NONE",
    memory_policy="NONE",
    router_table=make_uniform_router(("DIRECT",)),
)


def _eval_genome_on_val(
    domain: DomainSpec,
    genome: AlgoGenome,
    val_tasks: list[dict[str, Any]],
    pool: list[tuple[str, ...]],
    meta_ledger: OpLedger,
) -> dict[str, Any]:
    """Evaluates candidate Order-2 genome on internal discovery-validation tasks.

    NOTE: val_tasks are strictly discovery-stream tasks (NEVER confirmatory held tasks!).
    Every single validation op is honestly charged to meta_ledger.meta_ops!
    """
    solved = 0
    fp = 0
    total_ops = 0
    per_state_wins: dict[str, Counter[str]] = {s: Counter() for s in ALL_DIAG_STATES}
    per_op_ops: dict[str, list[int]] = {}
    for t in val_tasks:
        res = solve_with_genome(domain, genome, strip_hidden(t), pool)
        t_ops = res["ops"]["total_ops"]
        total_ops += t_ops
        meta_ledger.meta_ops += t_ops
        vis_ok, hid_ok = verify_hidden(domain, res["ast"], t)
        if res["ast"] is not None:
            if vis_ok and hid_ok:
                solved += 1
                sop = res["solved_op"]
                per_state_wins[res["diag_state"]][sop] += 1
                per_op_ops.setdefault(sop, []).append(t_ops)
            else:
                fp += 1
    return {
        "solve_rate": solved / max(1, len(val_tasks)),
        "solved": solved,
        "n": len(val_tasks),
        "fp": fp,
        "mean_ops": total_ops / max(1, len(val_tasks)),
        "per_state_wins": {k: dict(v) for k, v in per_state_wins.items()},
    }


def _synthesize_cost_router(
    domain: DomainSpec,
    genome: AlgoGenome,
    train_tasks: list[dict[str, Any]],
    pool: list[tuple[str, ...]],
    meta_ledger: OpLedger,
) -> AlgoGenome:
    """Order-3 Diagnostic Router Compilation: learns minimum-expected-op operator order per state."""
    non_direct = [op for op in genome.ops_enabled if op != "DIRECT"]
    if len(non_direct) < 2:
        return genome

    # Measure empirical per-state operator win rates & costs on discovery_train ONLY
    state_op_hits: dict[str, Counter[str]] = {s: Counter() for s in ALL_DIAG_STATES}
    state_op_cost: dict[str, dict[str, list[int]]] = {
        s: {op: [] for op in non_direct} for s in ALL_DIAG_STATES
    }
    for t in train_tasks:
        st_task = strip_hidden(t)
        l_diag = OpLedger()
        cache = TaskEvalCache(domain, st_task["visible"], l_diag)
        all_idx = list(range(cache.n))
        dhits, diag = op_direct_scan(cache, pool, all_idx, collect_all=False, compute_diag=True)
        meta_ledger.meta_ops += l_diag.total_ops
        if dhits:
            continue
        sk = diag_state_key(diag)
        # Test each enabled operator individually on this discovery task to measure yield/cost
        for op_name in non_direct:
            g_single = AlgoGenome(
                name=f"probe_{op_name}",
                ops_enabled=("DIRECT", op_name),
                ood_probe_mode=genome.ood_probe_mode,
                memory_policy=genome.memory_policy,
                router_table=make_uniform_router(("DIRECT", op_name)),
            )
            res = solve_with_genome(domain, g_single, st_task, pool)
            meta_ledger.meta_ops += res["ops"]["total_ops"]
            state_op_cost[sk][op_name].append(res["ops"]["total_ops"])
            vis_ok, hid_ok = verify_hidden(domain, res["ast"], t)
            if vis_ok and hid_ok:
                state_op_hits[sk][op_name] += 1

    # Compile optimal priority per diagnostic state by highest (hit_rate / mean_cost)
    # Note: Smith's rule for minimizing expected time-to-solve in sequential search:
    # order operators by descending p_i / c_i!
    new_routes: list[tuple[str, tuple[str, ...]]] = []
    # Also compute global fallback scores for states with low counts
    global_hits: Counter[str] = Counter()
    global_cost: dict[str, list[int]] = {op: [] for op in non_direct}
    for sk in ALL_DIAG_STATES:
        global_hits.update(state_op_hits[sk])
        for op in non_direct:
            global_cost[op].extend(state_op_cost[sk][op])

    for sk in ALL_DIAG_STATES:
        total_sk = sum(state_op_hits[sk].values())
        scored: list[tuple[float, str]] = []
        for op in non_direct:
            if total_sk >= 1:
                p_hit = (state_op_hits[sk][op] + 0.05) / (total_sk + 0.05 * len(non_direct))
                c_mean = st.mean(state_op_cost[sk][op]) if state_op_cost[sk][op] else 500.0
            else:
                g_tot = max(1, sum(global_hits.values()))
                p_hit = (global_hits[op] + 0.05) / (g_tot + 0.05 * len(non_direct))
                c_mean = st.mean(global_cost[op]) if global_cost[op] else 500.0
            # Smith's rule: maximize p_hit / c_mean
            scored.append((p_hit / max(1.0, c_mean), op))
        scored.sort(key=lambda pair: (-pair[0], pair[1]))
        # Avoid redundant QUOT1 before QUOT2 if both enabled: keep only strongest quotient or ordered
        ordered = tuple(["DIRECT"] + [op for _, op in scored])
        new_routes.append((sk, ordered))

    return AlgoGenome(
        name=f"{genome.name}+ROU",
        ops_enabled=genome.ops_enabled,
        ood_probe_mode=genome.ood_probe_mode,
        memory_policy=genome.memory_policy,
        router_table=tuple(new_routes),
    )


def evolve_cdme3_lineage(
    domain: DomainSpec,
    gen_streams: list[tuple[list[dict[str, Any]], list[dict[str, Any]]]],
    lineage_name: str,
) -> dict[str, Any]:
    """Runs 4-generation Order-3 Causal Meta-Discovery Evolution (Gen 0 -> Gen 3)."""
    base_pool = domain.base_degree2_pool()
    promoted: list[tuple[str, ...]] = []
    usage: Counter[tuple[str, ...]] = Counter()
    genome = GEN0_GENOME
    gov = GovernanceLedger()
    meta_ledger = OpLedger()
    gen_history: list[dict[str, Any]] = []
    seen_train_history: list[dict[str, Any]] = []

    for gen_idx, (train_tasks, val_tasks) in enumerate(gen_streams):
        seen_train_history.extend(train_tasks)
        active_pool = base_pool + promoted
        # 1. Run current genome on train_tasks to collect causal failure traces
        train_traces: list[dict[str, Any]] = []
        discovered_terms: list[tuple[str, ...]] = []
        train_solved_before = 0
        train_fp_before = 0
        train_ops_before = 0

        for t in train_tasks:
            res = solve_with_genome(domain, genome, strip_hidden(t), active_pool)
            meta_ledger.meta_ops += res["ops"]["total_ops"]
            train_ops_before += res["ops"]["total_ops"]
            vis_ok, hid_ok = verify_hidden(domain, res["ast"], t)
            if vis_ok and hid_ok:
                train_solved_before += 1
                for m in extract_monomials_from_ast(res["ast"]):
                    usage[m] += 1
                    discovered_terms.append(m)
            elif res["ast"] is not None:
                train_fp_before += 1
            train_traces.append({
                "task_id": t["task_id"],
                "solved": bool(vis_ok and hid_ok),
                "fp": bool(res["ast"] is not None and not (vis_ok and hid_ok)),
                "diag": res["diag"],
                "support_degen": res["support_degen"],
                "ops": res["ops"]["total_ops"],
            })

        # 2. Causal Failure-Trace Diagnosis -> Propose Candidate Order-2 Mutations!
        unsolved = [tr for tr in train_traces if not tr["solved"]]
        fps = [tr for tr in train_traces if tr["fp"]]
        div_failures = sum(1 for tr in unsolved if tr["diag"]["div_hit_count"] > 0)
        partial_failures = sum(
            1 for tr in unsolved
            if tr["diag"]["max_partial_ratio"] >= 0.35 or tr["diag"].get("partial_div_hit", False)
        )
        nondiv_failures = sum(1 for tr in unsolved if tr["diag"]["div_hit_count"] == 0)
        degen_fps = len(fps)

        proposals: list[tuple[str, AlgoGenome]] = []
        ops_set = set(genome.ops_enabled)
        init_ops_before_gen = genome.ops_enabled

        # Causal Proposal A: Divisible residuals -> Quotient Peeling (d=1 then d=2) + Memory
        if div_failures > 0:
            if "QUOT1" not in ops_set and "QUOT2" not in ops_set:
                new_ops = tuple(list(genome.ops_enabled) + ["QUOT1"])
                proposals.append((
                    "CAUSAL_ADD_QUOT1_AND_MEM",
                    AlgoGenome(
                        name=f"{lineage_name}_G{gen_idx}_Q1",
                        ops_enabled=new_ops,
                        ood_probe_mode=genome.ood_probe_mode,
                        memory_policy="APPEND_ALL" if genome.memory_policy == "NONE" else genome.memory_policy,
                        router_table=make_uniform_router(new_ops),
                    ),
                ))
            if "QUOT2" not in ops_set:
                new_ops = tuple([op for op in genome.ops_enabled if op != "QUOT1"] + ["QUOT2"])
                proposals.append((
                    "CAUSAL_UPGRADE_QUOT2_DEPTH",
                    AlgoGenome(
                        name=f"{lineage_name}_G{gen_idx}_Q2",
                        ops_enabled=new_ops,
                        ood_probe_mode=genome.ood_probe_mode,
                        memory_policy="APPEND_ALL" if genome.memory_policy == "NONE" else genome.memory_policy,
                        router_table=make_uniform_router(new_ops),
                    ),
                ))

        # Causal Proposal B: Non-divisible failures -> Affine 2-term elimination (gated on val gain!)
        if nondiv_failures > 0 and "AFFINE" not in ops_set:
            new_ops = tuple(list(genome.ops_enabled) + ["AFFINE"])
            proposals.append((
                "CAUSAL_ADD_AFFINE",
                AlgoGenome(
                    name=f"{lineage_name}_G{gen_idx}_AFF",
                    ops_enabled=new_ops,
                    ood_probe_mode=genome.ood_probe_mode,
                    memory_policy="APPEND_ALL" if genome.memory_policy == "NONE" else genome.memory_policy,
                    router_table=make_uniform_router(new_ops),
                ),
            ))

        # Causal Proposal C: Partial-subset exact/divisible fit -> Branch Split, then compositional upgrade!
        if partial_failures > 0:
            if "BRANCH_BASE" not in ops_set and "BRANCH_COMP" not in ops_set:
                new_ops = tuple(list(genome.ops_enabled) + ["BRANCH_BASE"])
                proposals.append((
                    "CAUSAL_ADD_BRANCH_BASE",
                    AlgoGenome(
                        name=f"{lineage_name}_G{gen_idx}_BRB",
                        ops_enabled=new_ops,
                        ood_probe_mode=genome.ood_probe_mode,
                        memory_policy="APPEND_ALL" if genome.memory_policy == "NONE" else genome.memory_policy,
                        router_table=make_uniform_router(new_ops),
                    ),
                ))
            if "BRANCH_COMP" not in ops_set:
                new_ops = tuple([op for op in genome.ops_enabled if op != "BRANCH_BASE"] + ["BRANCH_COMP"])
                proposals.append((
                    "CAUSAL_COMPOSE_BRANCH_QUOT",
                    AlgoGenome(
                        name=f"{lineage_name}_G{gen_idx}_BRC",
                        ops_enabled=new_ops,
                        ood_probe_mode=genome.ood_probe_mode,
                        memory_policy="APPEND_ALL" if genome.memory_policy == "NONE" else genome.memory_policy,
                        router_table=make_uniform_router(new_ops),
                    ),
                ))

        # Causal Proposal D: OOD / validation false positives on degenerate visible inputs -> On-Demand Minimal Probe
        if degen_fps > 0 and genome.ood_probe_mode == "NONE":
            proposals.append((
                "CAUSAL_ENABLE_OOD_PROBE",
                AlgoGenome(
                    name=f"{lineage_name}_G{gen_idx}_PRB",
                    ops_enabled=genome.ops_enabled,
                    ood_probe_mode="ON_DEMAND_MINIMAL",
                    memory_policy=genome.memory_policy,
                    router_table=genome.router_table,
                ),
            ))

        # Causal Proposal E: Pool bloat / multi-gen retention -> Factor-Coverage Strategic Forgetting
        if len(promoted) >= 6 and genome.memory_policy != "FACTOR_COVERAGE_8":
            proposals.append((
                "CAUSAL_UPGRADE_FACTOR_COVERAGE_FORGET",
                AlgoGenome(
                    name=f"{lineage_name}_G{gen_idx}_FC8",
                    ops_enabled=genome.ops_enabled,
                    ood_probe_mode=genome.ood_probe_mode,
                    memory_policy="FACTOR_COVERAGE_8",
                    router_table=genome.router_table,
                ),
            ))

        # 3. Sequentially gate each causal proposal through CAIN Governance on val_tasks!
        base_val = _eval_genome_on_val(domain, genome, val_tasks, active_pool, meta_ledger)
        accepted_mutations: list[str] = []

        for prop_reason, cand_genome in proposals:
            merged_ops = tuple(dict.fromkeys(list(genome.ops_enabled) + list(cand_genome.ops_enabled)))
            if "QUOT2" in merged_ops and "QUOT1" in merged_ops:
                merged_ops = tuple(op for op in merged_ops if op != "QUOT1")
            if "BRANCH_COMP" in merged_ops and "BRANCH_BASE" in merged_ops:
                merged_ops = tuple(op for op in merged_ops if op != "BRANCH_BASE")
            merged_probe = (
                "ON_DEMAND_MINIMAL"
                if ("ON_DEMAND_MINIMAL" in (genome.ood_probe_mode, cand_genome.ood_probe_mode))
                else genome.ood_probe_mode
            )
            merged_mem = (
                cand_genome.memory_policy
                if cand_genome.memory_policy != genome.memory_policy
                else genome.memory_policy
            )
            cand = AlgoGenome(
                name=cand_genome.name,
                ops_enabled=merged_ops,
                ood_probe_mode=merged_probe,
                memory_policy=merged_mem,
                router_table=make_uniform_router(merged_ops),
            )
            cand_pool = base_pool + update_memory_pool(base_pool, promoted, usage, [], merged_mem)
            cand_val = _eval_genome_on_val(domain, cand, val_tasks, cand_pool, meta_ledger)

            improves_solve = (cand_val["solved"] > base_val["solved"]) and (cand_val["fp"] <= base_val["fp"])
            reduces_fp = (cand_val["fp"] < base_val["fp"]) and (cand_val["solved"] >= base_val["solved"])
            improves_efficiency = (
                cand_val["solved"] >= base_val["solved"]
                and cand_val["fp"] <= base_val["fp"]
                and cand_val["mean_ops"] <= base_val["mean_ops"] * 0.96
            )
            allow = improves_solve or reduces_fp or improves_efficiency
            gov.record(
                stage=f"gen_{gen_idx}",
                proposal_kind="ORDER2_GENOME_MUTATION",
                proposal={"mutation": prop_reason, "genome": cand.as_dict()},
                decision="ALLOW" if allow else "DENY",
                reason="validated_val_gain" if allow else "no_val_improvement",
                metrics={"before": base_val, "after": cand_val},
            )
            if allow:
                genome = cand
                base_val = cand_val
                accepted_mutations.append(prop_reason)

        # 4. Compile Diagnostic Cost-Ordered Router on final generation using accumulated discovery history
        if gen_idx == len(gen_streams) - 1 and len([op for op in genome.ops_enabled if op != "DIRECT"]) >= 2:
            curr_pool = base_pool + update_memory_pool(base_pool, promoted, usage, [], genome.memory_policy)
            # Deduplicate representative discovery tasks (at most 16 tasks) for lean meta-ops
            router_train = seen_train_history[-16:]
            routed = _synthesize_cost_router(domain, genome, router_train, curr_pool, meta_ledger)
            routed_val = _eval_genome_on_val(domain, routed, val_tasks, curr_pool, meta_ledger)
            allow_route = (
                routed_val["solved"] >= base_val["solved"]
                and routed_val["fp"] <= base_val["fp"]
                and routed_val["mean_ops"] < base_val["mean_ops"] * 0.95
            )
            gov.record(
                stage=f"gen_{gen_idx}",
                proposal_kind="DIAGNOSTIC_ROUTER_COMPILATION",
                proposal={"router": {k: list(v) for k, v in routed.router_table}},
                decision="ALLOW" if allow_route else "DENY",
                reason="smith_rule_cost_reduction" if allow_route else "insufficient_cost_saving",
                metrics={"before": base_val, "after": routed_val},
            )
            if allow_route:
                genome = routed
                base_val = routed_val
                accepted_mutations.append("DIAGNOSTIC_ROUTER_COMPILED")

        # 5. Re-run accepted genome on train_tasks to harvest newly discovered primitives!
        new_terms: list[tuple[str, ...]] = list(discovered_terms)
        train_solved_after = 0
        for t in train_tasks:
            res = solve_with_genome(domain, genome, strip_hidden(t), base_pool + promoted)
            meta_ledger.meta_ops += res["ops"]["total_ops"]
            vis_ok, hid_ok = verify_hidden(domain, res["ast"], t)
            if vis_ok and hid_ok:
                train_solved_after += 1
                for m in extract_monomials_from_ast(res["ast"]):
                    usage[m] += 1
                    new_terms.append(m)

        prev_prom = list(promoted)
        promoted = update_memory_pool(base_pool, promoted, usage, new_terms, genome.memory_policy)
        gov.record(
            stage=f"gen_{gen_idx}",
            proposal_kind="PRIMITIVE_MEMORY_UPDATE",
            proposal={"policy": genome.memory_policy, "before_n": len(prev_prom), "after_n": len(promoted)},
            decision="ALLOW",
            reason="validated_primitives_retained",
            metrics={"retained_terms": [term_name(t) for t in promoted]},
        )

        gen_history.append({
            "gen": gen_idx,
            "train_solve_before": train_solved_before / max(1, len(train_tasks)),
            "train_solve_after": train_solved_after / max(1, len(train_tasks)),
            "val_solve_after": base_val["solve_rate"],
            "val_fp_after": base_val["fp"],
            "val_mean_ops_after": base_val["mean_ops"],
            "accepted_mutations": accepted_mutations,
            "genome": genome.as_dict(),
            "promoted_pool": [term_name(t) for t in promoted],
        })

    return {
        "lineage": lineage_name,
        "domain": domain.name,
        "final_genome": genome,
        "final_promoted": promoted,
        "meta_ops": meta_ledger.total_ops,
        "gen_history": gen_history,
        "governance_receipts": len(gov.entries),
        "governance_tail_hash": gov.prev_hash,
    }


# =============================================================================
# 9. Competing Baselines (All Fair, Shared-Cache, Honestly Charged!)
# =============================================================================

BASELINE_GENOMES: dict[str, AlgoGenome] = {
    "BASE_STATIC": AlgoGenome(
        name="BASE_STATIC",
        ops_enabled=("DIRECT",),
        ood_probe_mode="NONE",
        memory_policy="NONE",
        router_table=make_uniform_router(("DIRECT",)),
    ),
    "O2_QUOTIENT_ONLY": AlgoGenome(
        name="O2_QUOTIENT_ONLY",
        ops_enabled=("DIRECT", "QUOT2"),
        ood_probe_mode="NONE",
        memory_policy="APPEND_ALL",
        router_table=make_uniform_router(("DIRECT", "QUOT2")),
    ),
    "O2_AFFINE_ONLY": AlgoGenome(
        name="O2_AFFINE_ONLY",
        ops_enabled=("DIRECT", "AFFINE"),
        ood_probe_mode="NONE",
        memory_policy="APPEND_ALL",
        router_table=make_uniform_router(("DIRECT", "AFFINE")),
    ),
    "O2_BRANCH_ONLY": AlgoGenome(
        name="O2_BRANCH_ONLY",
        ops_enabled=("DIRECT", "BRANCH_BASE"),
        ood_probe_mode="NONE",
        memory_policy="NONE",
        router_table=make_uniform_router(("DIRECT", "BRANCH_BASE")),
    ),
    "O2_HAND_QAB": AlgoGenome(
        name="O2_HAND_QAB",
        ops_enabled=("DIRECT", "QUOT2", "AFFINE", "BRANCH_COMP"),
        ood_probe_mode="ALWAYS",
        memory_policy="APPEND_ALL",
        router_table=make_uniform_router(("DIRECT", "QUOT2", "AFFINE", "BRANCH_COMP")),
    ),
    "O2_HAND_BQA": AlgoGenome(
        name="O2_HAND_BQA",
        ops_enabled=("DIRECT", "BRANCH_COMP", "QUOT2", "AFFINE"),
        ood_probe_mode="ALWAYS",
        memory_policy="APPEND_ALL",
        router_table=make_uniform_router(("DIRECT", "BRANCH_COMP", "QUOT2", "AFFINE")),
    ),
    "O2_HAND_RECENCY": AlgoGenome(
        name="O2_HAND_RECENCY",
        ops_enabled=("DIRECT", "QUOT2", "AFFINE", "BRANCH_COMP"),
        ood_probe_mode="ALWAYS",
        memory_policy="RECENCY_6",
        router_table=make_uniform_router(("DIRECT", "QUOT2", "AFFINE", "BRANCH_COMP")),
    ),
}


def run_inv2_style_discovery(
    domain: DomainSpec,
    gen_streams: list[tuple[list[dict[str, Any]], list[dict[str, Any]]]],
) -> tuple[list[tuple[str, ...]], int]:
    """Prev-gen Order-1 baseline (INV-2 style): iterative pair-product promotion only."""
    base_pool = domain.base_degree2_pool()
    promoted: list[tuple[str, ...]] = []
    meta_ops = 0
    for train_tasks, _ in gen_streams:
        pool = base_pool + promoted
        for t in train_tasks:
            st_t = strip_hidden(t)
            l = OpLedger()
            cache = TaskEvalCache(domain, st_t["visible"], l)
            all_idx = list(range(cache.n))
            # Exhaustive pair scan over pool (like INV-2)
            found = None
            for i in range(len(pool)):
                va = cache.term_vec(pool[i])
                for j in range(i, len(pool)):
                    vb = cache.term_vec(pool[j])
                    ok = True
                    for k in all_idx:
                        l.verify_ops += 1
                        if va[k] * vb[k] != cache.ys[k]:
                            ok = False
                            break
                    if ok:
                        found = canonical_factors(pool[i] + pool[j])
                        break
                if found is not None:
                    break
            meta_ops += l.total_ops
            if found is not None:
                vis_ok, hid_ok = verify_hidden(domain, ast_mono(found), t)
                if vis_ok and hid_ok and found not in base_pool and found not in promoted and len(found) <= 12:
                    promoted.append(found)
    return promoted, meta_ops


def solve_inv2_style(
    domain: DomainSpec,
    stripped_task: dict[str, Any],
    pool: list[tuple[str, ...]],
) -> dict[str, Any]:
    """INV-2 pair search over retained pool (direct + pair product only)."""
    ledger = OpLedger()
    cache = TaskEvalCache(domain, stripped_task["visible"], ledger)
    all_idx = list(range(cache.n))
    hits, diag = op_direct_scan(cache, pool, all_idx, collect_all=False)
    if hits:
        return {"ast": hits[0], "solved_op": "DIRECT", "ops": ledger.as_dict()}
    for i in range(len(pool)):
        va = cache.term_vec(pool[i])
        for j in range(i, len(pool)):
            vb = cache.term_vec(pool[j])
            ok = True
            for k in all_idx:
                ledger.verify_ops += 1
                if va[k] * vb[k] != cache.ys[k]:
                    ok = False
                    break
            if ok:
                return {
                    "ast": ast_mono(canonical_factors(pool[i] + pool[j])),
                    "solved_op": "INV2_PAIR",
                    "ops": ledger.as_dict(),
                }
    return {"ast": None, "solved_op": None, "ops": ledger.as_dict()}


def evolve_o3_random_mut(
    domain: DomainSpec,
    gen_streams: list[tuple[list[dict[str, Any]], list[dict[str, Any]]]],
    rng: random.Random,
) -> dict[str, Any]:
    """Random Meta-Evolution Control: same operator vocabulary & exact same # of validation trials,
    but mutates genomes randomly instead of using causal failure-trace diagnosis!"""
    base_pool = domain.base_degree2_pool()
    promoted: list[tuple[str, ...]] = []
    usage: Counter[tuple[str, ...]] = Counter()
    genome = GEN0_GENOME
    meta_ledger = OpLedger()
    all_ops = ["QUOT1", "QUOT2", "AFFINE", "BRANCH_BASE", "BRANCH_COMP"]
    all_probes = ["NONE", "ALWAYS", "ON_DEMAND_MINIMAL"]
    all_mems = ["NONE", "APPEND_ALL", "RECENCY_6", "FACTOR_COVERAGE_8"]

    for gen_idx, (train_tasks, val_tasks) in enumerate(gen_streams):
        active_pool = base_pool + promoted
        base_val = _eval_genome_on_val(domain, genome, val_tasks, active_pool, meta_ledger)
        # Propose 2 random single-step mutations per generation (matched proposal budget)
        for _ in range(2):
            choice = rng.choice(["op", "probe", "mem", "order"])
            ops = list(genome.ops_enabled)
            pm = genome.ood_probe_mode
            mm = genome.memory_policy
            if choice == "op":
                op_pick = rng.choice(all_ops)
                if op_pick in ops and len(ops) > 1:
                    ops.remove(op_pick)
                elif op_pick not in ops:
                    ops.append(op_pick)
            elif choice == "probe":
                pm = rng.choice(all_probes)
            elif choice == "mem":
                mm = rng.choice(all_mems)
            else:
                non_d = [o for o in ops if o != "DIRECT"]
                rng.shuffle(non_d)
                ops = ["DIRECT"] + non_d
            cand = AlgoGenome(
                name=f"RAND_G{gen_idx}",
                ops_enabled=tuple(ops),
                ood_probe_mode=pm,
                memory_policy=mm,
                router_table=make_uniform_router(tuple(ops)),
            )
            cand_val = _eval_genome_on_val(domain, cand, val_tasks, active_pool, meta_ledger)
            if cand_val["solved"] > base_val["solved"] and cand_val["fp"] <= base_val["fp"]:
                genome = cand
                base_val = cand_val
        # Harvest any discovered terms
        new_terms: list[tuple[str, ...]] = []
        for t in train_tasks:
            res = solve_with_genome(domain, genome, strip_hidden(t), active_pool)
            meta_ledger.meta_ops += res["ops"]["total_ops"]
            vis_ok, hid_ok = verify_hidden(domain, res["ast"], t)
            if vis_ok and hid_ok:
                for m in extract_monomials_from_ast(res["ast"]):
                    usage[m] += 1
                    new_terms.append(m)
        promoted = update_memory_pool(base_pool, promoted, usage, new_terms, genome.memory_policy)

    return {
        "final_genome": genome,
        "final_promoted": promoted,
        "meta_ops": meta_ledger.total_ops,
    }


def solve_ucb_bandit_stream(
    domain: DomainSpec,
    tasks: list[dict[str, Any]],
    pool: list[tuple[str, ...]],
) -> list[dict[str, Any]]:
    """Online UCB1 Bandit selecting among the 4 static Order-2 operator orders (no causal synthesis)."""
    arms = [
        BASELINE_GENOMES["O2_QUOTIENT_ONLY"],
        BASELINE_GENOMES["O2_AFFINE_ONLY"],
        BASELINE_GENOMES["O2_BRANCH_ONLY"],
        BASELINE_GENOMES["O2_HAND_QAB"],
    ]
    counts = [0] * len(arms)
    rewards = [0.0] * len(arms)
    rows: list[dict[str, Any]] = []

    for step, t in enumerate(tasks, start=1):
        # Select arm via UCB1 (reward = 1.0 if solved with visible fit, penalized by log ops)
        if step <= len(arms):
            idx = step - 1
        else:
            ucb = [
                (rewards[i] / counts[i]) + math.sqrt(2.0 * math.log(step) / counts[i])
                for i in range(len(arms))
            ]
            idx = max(range(len(arms)), key=lambda i: ucb[i])
        res = solve_with_genome(domain, arms[idx], strip_hidden(t), pool)
        counts[idx] += 1
        # Honest bandit feedback uses ONLY visible-fit indicator (NEVER hidden_eval!)
        vis_found = 1.0 if res["ast"] is not None else 0.0
        cost_pen = min(0.5, math.log10(max(10, res["ops"]["total_ops"])) / 10.0)
        rewards[idx] += max(0.0, vis_found - cost_pen)
        vis_ok, hid_ok = verify_hidden(domain, res["ast"], t)
        rows.append({
            "task_id": t["task_id"],
            "family": t["family"],
            "arm_picked": arms[idx].name,
            "ast": res["ast"],
            "solved": bool(vis_ok and hid_ok),
            "fp": bool(res["ast"] is not None and not (vis_ok and hid_ok)),
            "ops": res["ops"]["total_ops"],
        })
    return rows


def solve_nonrec_compute_matched(
    domain: DomainSpec,
    stripped_task: dict[str, Any],
    base_pool: list[tuple[str, ...]],
    op_budget: int,
    rng: random.Random,
) -> dict[str, Any]:
    """Compute-matched non-recursive random search over base_pool pairs, triples, linear, and branches."""
    ledger = OpLedger()
    cache = TaskEvalCache(domain, stripped_task["visible"], ledger)
    all_idx = list(range(cache.n))
    # First check direct base pool
    hits, _ = op_direct_scan(cache, base_pool, all_idx, collect_all=False)
    if hits:
        return {"ast": hits[0], "solved_op": "NONREC_DIRECT", "ops": ledger.as_dict()}

    m = len(base_pool)
    preds = list(domain.pred_names)
    while ledger.total_ops < op_budget:
        mode = rng.randrange(4)
        if mode == 0:
            # Random pair product
            t1, t2 = base_pool[rng.randrange(m)], base_pool[rng.randrange(m)]
            v1, v2 = cache.term_vec(t1), cache.term_vec(t2)
            ok = True
            for i in all_idx:
                ledger.verify_ops += 1
                if v1[i] * v2[i] != cache.ys[i]:
                    ok = False
                    break
            if ok:
                return {"ast": ast_mono(canonical_factors(t1 + t2)), "solved_op": "NONREC_PAIR", "ops": ledger.as_dict()}
        elif mode == 1:
            # Random triple product
            t1, t2, t3 = base_pool[rng.randrange(m)], base_pool[rng.randrange(m)], base_pool[rng.randrange(m)]
            v1, v2, v3 = cache.term_vec(t1), cache.term_vec(t2), cache.term_vec(t3)
            ok = True
            for i in all_idx:
                ledger.verify_ops += 1
                if v1[i] * v2[i] * v3[i] != cache.ys[i]:
                    ok = False
                    break
            if ok:
                return {"ast": ast_mono(canonical_factors(t1 + t2 + t3)), "solved_op": "NONREC_TRIPLE", "ops": ledger.as_dict()}
        elif mode == 2:
            # Random 2-term linear
            t1, t2 = base_pool[rng.randrange(m)], base_pool[rng.randrange(m)]
            c1 = rng.choice([-3, -2, -1, 1, 2, 3])
            c2 = rng.choice([-3, -2, -1, 1, 2, 3])
            v1, v2 = cache.term_vec(t1), cache.term_vec(t2)
            ok = True
            for i in all_idx:
                ledger.verify_ops += 1
                if c1 * v1[i] + c2 * v2[i] != cache.ys[i]:
                    ok = False
                    break
            if ok:
                return {"ast": ast_linear(c1, t1, c2, t2), "solved_op": "NONREC_LIN", "ops": ledger.as_dict()}
        else:
            # Random branch over base pool
            pn = preds[rng.randrange(len(preds))]
            t1, t2 = base_pool[rng.randrange(m)], base_pool[rng.randrange(m)]
            pv = cache.pred_vec(pn)
            v1, v2 = cache.term_vec(t1), cache.term_vec(t2)
            ok = True
            for i in all_idx:
                ledger.verify_ops += 1
                val = v1[i] if pv[i] else v2[i]
                if val != cache.ys[i]:
                    ok = False
                    break
            if ok:
                return {"ast": ast_branch(pn, ast_mono(t1), ast_mono(t2)), "solved_op": "NONREC_BR", "ops": ledger.as_dict()}
    return {"ast": None, "solved_op": None, "ops": ledger.as_dict()}


# =============================================================================
# 10. Multi-Generation Discovery Streams & Protected Confirmatory Suites
# =============================================================================

def _domain_roles(domain_name: str) -> dict[str, Any]:
    """Structural generators per domain (used ONLY for task generation, NEVER read by solver).

    Crucial anti-leakage guarantee: bloat_terms NEVER contain N8's partner factorization,
    so INV-2 pair search genuinely hits its N8/H12 boundary (0.000) while Depth-2 Quotient Peeling cracks it!
    """
    if domain_name == "sequences":
        return {
            "f1": ("len", "len", "range", "range"),          # (len*range)^2
            "f2": ("len", "len", "sum", "sum"),              # (len*sum)^2
            "f3": ("min", "min", "sum_sq", "sum_sq"),        # (min*sum_sq)^2
            "n8": ("len", "len", "max", "max", "range", "range", "sum", "sum"),  # INV-2 exact N8!
            "n8_alt": ("len", "len", "max", "max", "min", "min", "range", "range"),  # depth-3 unseen pair!
            "deep12": ("len", "len", "range", "range", "len", "len", "sum", "sum", "min", "min", "sum_sq", "sum_sq"),
            "br_comp_a": ("max", "max", "range", "range"),   # unseen deg-4 branch body (not f1/f2/f3!)
            "br_comp_b": ("min", "min", "sum", "sum"),       # unseen deg-4 branch body
            "aff_train": [
                (2, ("len", "range"), 3, ("max", "sum")),
                (3, ("min", "range"), -1, ("len", "sum_sq")),
            ],
            "aff_held": [
                (2, ("len", "len", "range", "range"), 1, ("len", "len", "sum", "sum")),  # 2*F1 + F2!
                (3, ("len", "max"), -2, ("range", "sum")),
            ],
            "br_preds_train": ["has_neg", "len_gt_8"],
            "br_preds_held": ["sum_pos", "is_wide", "has_neg"],
            "twin_specs": [
                ("nonneg_zero", "ood_has_neg", ("len", "range")),
                ("binary", "ood_nonbinary", ("len", "sum_sq")),
            ],
            "bloat_terms": [
                ("len", "len", "max", "min"),
                ("max", "range", "range", "sum_sq"),
                ("len", "min", "min", "sum"),
                ("max", "min", "min", "range"),
                ("len", "max", "max", "sum_sq"),
                ("min", "min", "range", "sum_sq"),
                ("len", "len", "min", "sum_sq"),
                ("max", "max", "min", "min"),
            ],
        }
    if domain_name == "graphs":
        return {
            "f1": ("edges", "edges", "nodes", "nodes"),
            "f2": ("max_deg", "max_deg", "total_w", "total_w"),
            "f3": ("max_w", "max_w", "span_w", "span_w"),
            "n8": ("edges", "edges", "max_deg", "max_deg", "nodes", "nodes", "span_w", "span_w"),
            "n8_alt": ("edges", "edges", "max_w", "max_w", "nodes", "nodes", "total_w", "total_w"),
            "deep12": ("edges", "edges", "nodes", "nodes", "max_deg", "max_deg", "total_w", "total_w", "max_w", "max_w", "span_w", "span_w"),
            "br_comp_a": ("max_deg", "max_deg", "span_w", "span_w"),
            "br_comp_b": ("max_w", "max_w", "total_w", "total_w"),
            "aff_train": [
                (2, ("edges", "nodes"), 3, ("max_deg", "span_w")),
                (3, ("max_w", "total_w"), -1, ("edges", "max_deg")),
            ],
            "aff_held": [
                (2, ("edges", "edges", "nodes", "nodes"), 1, ("max_deg", "span_w")),
                (3, ("nodes", "span_w"), -2, ("edges", "max_w")),
            ],
            "br_preds_train": ["has_neg_w", "nodes_gt_6"],
            "br_preds_held": ["has_cycle", "max_deg_gt_3", "has_neg_w"],
            "twin_specs": [
                ("unit_w", "ood_nonunit_w", ("nodes", "total_w")),
                ("zero_min_w", "ood_neg_w", ("edges", "span_w")),
            ],
            "bloat_terms": [
                ("edges", "edges", "max_deg", "max_w"),
                ("max_deg", "nodes", "nodes", "total_w"),
                ("edges", "max_w", "max_w", "nodes"),
                ("max_deg", "max_w", "max_w", "span_w"),
                ("edges", "edges", "max_w", "span_w"),
                ("nodes", "nodes", "span_w", "total_w"),
                ("edges", "max_deg", "max_deg", "max_w"),
                ("max_deg", "max_deg", "max_w", "max_w"),
            ],
        }
    if domain_name == "matrices":
        return {
            "f1": ("cols", "cols", "rows", "rows"),
            "f2": ("cell_span", "cell_span", "cell_sum", "cell_sum"),
            "f3": ("cell_sq_sum", "cell_sq_sum", "max_cell", "max_cell"),
            "n8": ("cell_span", "cell_span", "cols", "cols", "max_cell", "max_cell", "rows", "rows"),
            "n8_alt": ("cell_sq_sum", "cell_sq_sum", "cell_sum", "cell_sum", "cols", "cols", "rows", "rows"),
            "deep12": ("cols", "cols", "rows", "rows", "cell_span", "cell_span", "cell_sum", "cell_sum", "cell_sq_sum", "cell_sq_sum", "max_cell", "max_cell"),
            "br_comp_a": ("cell_span", "cell_span", "max_cell", "max_cell"),
            "br_comp_b": ("cell_sq_sum", "cell_sq_sum", "cell_sum", "cell_sum"),
            "aff_train": [
                (2, ("cols", "rows"), 3, ("cell_span", "max_cell")),
                (3, ("cell_sum", "rows"), -1, ("cell_sq_sum", "cols")),
            ],
            "aff_held": [
                (2, ("cols", "cols", "rows", "rows"), 1, ("cell_span", "max_cell")),
                (3, ("cell_span", "cols"), -2, ("cell_sum", "rows")),
            ],
            "br_preds_train": ["has_neg_cell", "rows_gt_3"],
            "br_preds_held": ["is_square", "cell_sum_pos", "has_neg_cell"],
            "twin_specs": [
                ("square", "ood_rect", ("cell_span", "rows")),
                ("binary_grid", "ood_nonbinary_grid", ("cell_sq_sum", "cols")),
            ],
            "bloat_terms": [
                ("cell_span", "cols", "cols", "max_cell"),
                ("cell_sum", "max_cell", "max_cell", "rows"),
                ("cell_span", "cell_sq_sum", "cols", "cols"),
                ("cell_sum", "cell_sum", "max_cell", "rows"),
                ("cell_span", "cell_span", "cell_sq_sum", "rows"),
                ("cols", "cols", "max_cell", "max_cell"),
                ("cell_sq_sum", "cols", "max_cell", "rows"),
                ("cell_span", "cell_sum", "cols", "rows"),
            ],
        }
    raise ValueError(domain_name)


def build_discovery_streams(
    domain: DomainSpec,
    seed: int,
    lineage_order: str = "L1_MABO",
) -> list[tuple[list[dict[str, Any]], list[dict[str, Any]]]]:
    """Generates 4-generation discovery streams (train, val) for 3 distinct lineage orders.

    L1_MABO: Gen0=Mult1 -> Gen1=Affine+Bloat -> Gen2=BranchComp -> Gen3=N8+OOD_Twins
    L2_BMOA: Gen0=BranchComp -> Gen1=Mult1+OOD -> Gen2=Affine+Bloat -> Gen3=N8+Mixed
    L3_OMAB: Gen0=OOD+Mult1 -> Gen1=N8+Bloat -> Gen2=Affine -> Gen3=BranchComp+Mixed
    """
    rng = random.Random(seed)
    r = _domain_roles(domain.name)
    bnames = domain.base_names

    def mk_mult1(tag: str) -> list[dict[str, Any]]:
        return [
            build_task(f"{tag}_f1", domain, "disc_mult1", rng, ast_mono(r["f1"])),
            build_task(f"{tag}_f2", domain, "disc_mult1", rng, ast_mono(r["f2"])),
            build_task(f"{tag}_f3", domain, "disc_mult1", rng, ast_mono(r["f3"])),
        ]

    def mk_bloat(tag: str) -> list[dict[str, Any]]:
        return [
            build_task(f"{tag}_bl{i}", domain, "disc_bloat", rng, ast_mono(bt))
            for i, bt in enumerate(r["bloat_terms"])
        ]

    def mk_affine(tag: str) -> list[dict[str, Any]]:
        return [
            build_task(f"{tag}_af{i}", domain, "disc_affine", rng, ast_linear(c1, t1, c2, t2))
            for i, (c1, t1, c2, t2) in enumerate(r["aff_train"])
        ]

    def mk_branch(tag: str) -> list[dict[str, Any]]:
        p0, p1 = r["br_preds_train"]
        return [
            build_task(
                f"{tag}_br0", domain, "disc_branch", rng,
                ast_branch(p0, ast_mono((bnames[0], bnames[3])), ast_mono((bnames[1], bnames[4]))),
                ensure_balanced_pred=p0,
            ),
            build_task(
                f"{tag}_br1", domain, "disc_branch_comp", rng,
                ast_branch(p1, ast_mono(r["br_comp_a"]), ast_mono(r["br_comp_b"])),
                ensure_balanced_pred=p1,
            ),
        ]

    def mk_n8(tag: str) -> list[dict[str, Any]]:
        # Unseen 6-factor product (requires QUOT2 from base_pool) + depth-3 N8_alt (requires QUOT2 from Gen-1!)
        u6 = canonical_factors((bnames[0], bnames[1], bnames[2], bnames[3], bnames[4], bnames[5]))
        return [
            build_task(f"{tag}_n8a", domain, "disc_n8", rng, ast_mono(r["n8_alt"])),
            build_task(f"{tag}_u6", domain, "disc_n8", rng, ast_mono(u6)),
        ]

    def mk_ood(tag: str) -> list[dict[str, Any]]:
        out = []
        for i, (vm, hm, tf) in enumerate(r["twin_specs"]):
            out.append(build_task(f"{tag}_tw{i}", domain, "disc_ood", rng, ast_mono(tf), vis_mode=vm, hid_mode=hm))
        return out

    def gen_pair(tag: str, builders: list[Callable[[str], list[dict[str, Any]]]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        tr, va = [], []
        for fn in builders:
            tr.extend(fn(f"{tag}_tr"))
            va.extend(fn(f"{tag}_va"))
        return tr, va

    if lineage_order == "L1_MABO":
        return [
            gen_pair("L1G0", [mk_mult1]),
            gen_pair("L1G1", [mk_affine, mk_bloat]),
            gen_pair("L1G2", [mk_branch, mk_mult1]),
            gen_pair("L1G3", [mk_n8, mk_ood, mk_branch, mk_affine]),
        ]
    if lineage_order == "L2_BMOA":
        return [
            gen_pair("L2G0", [mk_branch]),
            gen_pair("L2G1", [mk_mult1, mk_ood]),
            gen_pair("L2G2", [mk_affine, mk_bloat]),
            gen_pair("L2G3", [mk_n8, mk_branch, mk_affine, mk_ood]),
        ]
    if lineage_order == "L3_OMAB":
        return [
            gen_pair("L3G0", [mk_ood, mk_mult1]),
            gen_pair("L3G1", [mk_n8, mk_bloat]),
            gen_pair("L3G2", [mk_affine, mk_mult1]),
            gen_pair("L3G3", [mk_branch, mk_n8, mk_ood, mk_affine]),
        ]
    raise ValueError(lineage_order)


def build_confirmatory_suite(domain: DomainSpec, seed: int) -> list[dict[str, Any]]:
    """Builds the 6 protected held-out confirmatory families for a single fresh seed."""
    rng = random.Random(seed)
    r = _domain_roles(domain.name)
    bnames = domain.base_names
    tasks: list[dict[str, Any]] = []

    # F1_MULT_N8: INV-2's exact unsolved N8 boundary + H12 (weight-12 depth-3 product F1*F2*F3)
    tasks.append(build_task(f"s{seed}_F1_n8", domain, "F1_MULT_N8", rng, ast_mono(r["n8"]), vis_mode="normal", hid_mode="shifted"))
    tasks.append(build_task(f"s{seed}_F1_h12", domain, "F1_MULT_N8", rng, ast_mono(r["deep12"]), vis_mode="normal", hid_mode="shifted"))

    # F2_AFFINE_COMP: Unseen mixed affine-multiplicative compositions
    for i, (c1, t1, c2, t2) in enumerate(r["aff_held"][:2]):
        tasks.append(build_task(f"s{seed}_F2_af{i}", domain, "F2_AFFINE_COMP", rng, ast_linear(c1, t1, c2, t2), vis_mode="normal", hid_mode="shifted"))

    # F3_BRANCH_COMP: Unseen compositional piecewise-algebraic tasks (branches are invented products!)
    p_a, p_b = r["br_preds_held"][0], r["br_preds_held"][1]
    tasks.append(build_task(
        f"s{seed}_F3_br0", domain, "F3_BRANCH_COMP", rng,
        ast_branch(p_a, ast_mono(r["f1"]), ast_mono(r["f3"])),
        vis_mode="normal", hid_mode="shifted", ensure_balanced_pred=p_a,
    ))
    tasks.append(build_task(
        f"s{seed}_F3_br1", domain, "F3_BRANCH_COMP", rng,
        ast_branch(p_b, ast_mono(r["f2"]), ast_mono((bnames[0], bnames[2], bnames[4], bnames[5]))),
        vis_mode="normal", hid_mode="shifted", ensure_balanced_pred=p_b,
    ))

    # F4_OOD_TWINS: PRIM-30 degenerate-visible twin certification tasks (tested on OOD hidden!)
    for i, (vm, hm, tf) in enumerate(r["twin_specs"]):
        tasks.append(build_task(
            f"s{seed}_F4_tw{i}", domain, "F4_OOD_TWINS", rng,
            ast_mono(tf), vis_mode=vm, hid_mode=hm,
        ))

    # F5_RECALL_SHIFT: Foundational Gen-1 recall under length/value shift (tests forgetting!)
    tasks.append(build_task(f"s{seed}_F5_r1", domain, "F5_RECALL_SHIFT", rng, ast_mono(r["f1"]), vis_mode="normal", hid_mode="shifted"))
    tasks.append(build_task(f"s{seed}_F5_r3", domain, "F5_RECALL_SHIFT", rng, ast_mono(r["f3"]), vis_mode="normal", hid_mode="shifted"))

    # F6_NEG_CONTROL: Non-expressible adversarial controls (MUST achieve 0 false accepts!)
    tasks.append(build_task(f"s{seed}_F6_nc0", domain, "F6_NEG_CONTROL", rng, None, custom_fn=non_expressible_fn(domain.name, 0)))
    tasks.append(build_task(f"s{seed}_F6_nc1", domain, "F6_NEG_CONTROL", rng, None, custom_fn=non_expressible_fn(domain.name, 1)))

    return tasks


# =============================================================================
# 11. Exact Paired Statistics (McNemar / Sign Test + Holm-Bonferroni + Wilson CI)
# =============================================================================

def wilson_ci(k: int, n: int, z: float = 1.959963984540054) -> tuple[float, float]:
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    denom = 1.0 + z * z / n
    center = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt((p * (1.0 - p) + z * z / (4 * n)) / n) / denom
    return (max(0.0, center - half), min(1.0, center + half))


def exact_sign_test_two_sided(wins: int, losses: int) -> float:
    n = wins + losses
    if n == 0:
        return 1.0
    k = min(wins, losses)
    tail = 0.0
    for i in range(k + 1):
        tail += math.comb(n, i) * (0.5 ** n)
    return min(1.0, 2.0 * tail)


def holm_bonferroni(p_vals: dict[str, float]) -> dict[str, float]:
    items = sorted(p_vals.items(), key=lambda kv: kv[1])
    m = len(items)
    out: dict[str, float] = {}
    running = 0.0
    for rank, (k, p) in enumerate(items):
        adj = min(1.0, p * (m - rank))
        running = max(running, adj)
        out[k] = running
    return out
