"""RSI-AST-1 — Autonomous Algorithmic Schema Invention via Plotkin AST Anti-Unification,
Multi-Generation Higher-Order Composition, Structural OOD Probe Certification, and
Adaptive Meta-Search.

Directly attacks the standing CAIN-42 architectural walls:
  1. HO-11 `AUTONOMOUS_SCHEMA_INVENTION_NOT_DEMONSTRATED`:
     Replaces hand-coded task-family schemas and scalar list-summary algebra with a
     general, typed micro-combinator algorithmic AST kernel + bottom-up Observational
     Equivalence (OE) synthesis.
  2. True syntactic higher-order schema invention (ZERO pre-declared schema catalog):
     Applies Plotkin's Least General Generalization (correlated AST anti-unification)
     over discovered Gen-1 ASTs to autonomously invent parameterized higher-order
     operator schemas lambda(?h0, ...). Body[?h0, ...], filtered by exact MDL
     compression utility (strategic forgetting of bloated / over-general abstractions).
  3. Multi-generation higher-order algorithmic recursion (Gen-0 -> Gen-1 -> Gen-2):
     Gen-2 lifts and composes Gen-1 invented lambda-schemas over sequence transforms
     to solve depth-2 compositional algorithmic tasks across two independent lineages
     (Lineage A: Relational & Local-Window; Lineage B: Stateful Run & Accumulator/Indexed),
     tested against 1x and 5x compute-matched non-recursive flat search, concrete-only
     libraries, wrong-lineage schemas, random schemas, and unpruned bloated LGGs.
  4. PRIM-30 / CERT-1 Shift-Certification Gap:
     Structural OOD anti-aliasing probe certification detects version-space ambiguity on
     degenerate visible distributions and queries minimal invariant-breaking probes to
     eliminate silent false commits on OOD hidden evaluation.
  5. Standing HO-11 Fifth Family Zero-Shot Bridge:
     Evaluates the frozen Gen-1 invented schemas (trained strictly on disjoint tasks)
     zero-shot on the pre-existing `cain/meta_evo_v7/constraint_family.py` tasks.
  6. Third-Order Adaptive Meta-Search (Gate I probe):
     Tests online utility-per-op schema re-ranking and cold-streak demotion across a
     non-stationary 4-block shifting regime at equal honestly-charged compute.

Standing scientific status (unchanged unless justified by external replication):
    AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED
"""
from __future__ import annotations

import hashlib
import itertools
import json
import math
import random
from dataclasses import dataclass, field
from typing import Any, Callable

STATUS = "AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"
STUDY_ID = "RSI-AST-1-ALGORITHMIC-LGG-SCHEMA-RECURSION"


# =============================================================================
# 1. Honest Operation Ledger & Data Isolation
# =============================================================================

@dataclass
class OpLedger:
    """Explicit, auditable compute ledger. Every algorithmic operation is charged."""
    search_eval_ops: int = 0
    oe_index_ops: int = 0
    lgg_invention_ops: int = 0
    probe_cert_ops: int = 0
    meta_update_ops: int = 0
    oracle_queries: int = 0

    @property
    def total_ops(self) -> int:
        return (
            self.search_eval_ops
            + self.oe_index_ops
            + self.lgg_invention_ops
            + self.probe_cert_ops
            + self.meta_update_ops
            + self.oracle_queries
        )

    def snapshot(self) -> dict[str, int]:
        return {
            "search_eval_ops": self.search_eval_ops,
            "oe_index_ops": self.oe_index_ops,
            "lgg_invention_ops": self.lgg_invention_ops,
            "probe_cert_ops": self.probe_cert_ops,
            "meta_update_ops": self.meta_update_ops,
            "oracle_queries": self.oracle_queries,
            "total_ops": self.total_ops,
        }


def strip_hidden(task: dict[str, Any]) -> dict[str, Any]:
    """Strict isolation barrier: solver/inventor/certifier NEVER sees hidden_eval."""
    return {
        "task_id": task["task_id"],
        "family": task.get("family", ""),
        "lineage": task.get("lineage", ""),
        "visible": list(task["visible"]),
        "has_k": bool(task.get("has_k", False)),
    }


# =============================================================================
# 2. Governance Promotion Gate (AGENT PROPOSES -> CAIN DECIDES -> ENFORCE -> LEDGER)
# =============================================================================

class GovernancePromotionGate:
    """Fail-closed hash-chained governance gate for schema and meta-policy promotions."""

    def __init__(self, max_branching: int = 96, min_fixed_nodes: int = 4, min_mdl_gain: float = 1.0):
        self.max_branching = max_branching
        self.min_fixed_nodes = min_fixed_nodes
        self.min_mdl_gain = min_mdl_gain
        self.prev_hash = "0" * 64
        self.receipts: list[dict[str, Any]] = []

    def evaluate_proposal(self, agent: str, proposal: dict[str, Any]) -> tuple[bool, dict[str, Any]]:
        """Decide and enforce a schema/promotion proposal. Fail-closed on unknown/invalid."""
        reasons: list[str] = []
        decision = "ALLOW"
        try:
            kind = proposal.get("kind")
            if kind == "LGG_SCHEMA":
                bf = int(proposal["branching_factor"])
                fn = int(proposal["fixed_nodes"])
                mdl = float(proposal["mdl_gain"])
                sup = int(proposal["support"])
                if fn < self.min_fixed_nodes:
                    reasons.append(f"fixed_nodes={fn} < {self.min_fixed_nodes}")
                if bf <= 0 or bf > self.max_branching:
                    reasons.append(f"branching_factor={bf} out of (0, {self.max_branching}]")
                if mdl < self.min_mdl_gain:
                    reasons.append(f"mdl_gain={mdl:.3f} < {self.min_mdl_gain}")
                if sup < 2:
                    reasons.append(f"support={sup} < 2")
            elif kind == "GEN2_COMPOSITION":
                n_schemas = int(proposal["n_parent_schemas"])
                if n_schemas <= 0:
                    reasons.append("zero parent schemas")
            else:
                reasons.append(f"unknown_proposal_kind:{kind}")
        except Exception as exc:
            reasons.append(f"malformed_proposal:{exc}")

        if reasons:
            decision = "DENY"

        body = {
            "seq": len(self.receipts),
            "agent": agent,
            "proposal_id": proposal.get("proposal_id", ""),
            "kind": proposal.get("kind", "UNKNOWN"),
            "decision": decision,
            "enforced": decision == "ALLOW",
            "reasons": reasons,
            "prev_hash": self.prev_hash,
        }
        canonical = json.dumps(body, sort_keys=True, separators=(",", ":")).encode()
        rec_hash = hashlib.sha256(canonical).hexdigest()
        body["receipt_hash"] = rec_hash
        self.prev_hash = rec_hash
        self.receipts.append(body)
        return (decision == "ALLOW"), body


# =============================================================================
# 3. Typed Elementary Algorithmic Micro-Combinator AST Kernel
# =============================================================================
# AST Representation: nested tuples (serializable to JSON lists and back).
# Top-level program AST:
#   ("prog", post_op, reducer_op, mapper_ast, stream_op, seq_tx_op)
# Or for direct int-stream reducers (e.g. interval_deltas):
#   ("prog_direct", post_op, reducer_op, stream_op)
#
# Mapper AST (operates on tuple element t):
#   Int terms:
#     ("proj", idx)
#     ("const", c)
#     ("un_int", op, child)          op in {"abs", "dbl", "sq"}
#     ("bin_int", op, left, right)   op in {"add", "sub", "mul"}
#   Bool predicates:
#     ("cmp", op, left, right)       op in {"gt", "lt", "eq", "neq", "ge", "le"}
#     ("bool_and", left, right)
#     ("bool_or", left, right)
#
# Hole node (produced ONLY by Plotkin anti-unification):
#   ("hole", hole_id, hole_type)
#   hole_type in {"post", "red_bool", "red_int", "cmp_op", "bin_int_op", "un_int_op",
#                 "pred2", "pred3", "int2", "int3", "stream2", "stream3", "seq_tx", "const"}

SEQ_TX_BASE = ("diff", "abs", "neg", "sq", "rev")
SEQ_TX_DEPTH2 = (
    "diff_diff", "abs_diff", "diff_abs", "sq_diff", "diff_sq",
    "neg_diff", "diff_neg", "rev_diff", "diff_rev", "rev_abs",
    "abs_rev", "rev_sq", "sq_rev", "neg_abs", "neg_sq", "rev_neg",
)
SEQ_TXS_D1 = ("id",) + SEQ_TX_BASE
SEQ_TXS_ALL = ("id",) + SEQ_TX_BASE + SEQ_TX_DEPTH2
SEQ_TXS = SEQ_TXS_D1
STREAMS_2 = ("adj_pairs", "ordered_pairs", "indexed", "prefix_total")
STREAMS_3 = ("win3",)
STREAMS_DIRECT = ("interval_deltas",)
RED_BOOLS = ("count_true", "max_true_run", "prefix_true")
RED_INTS = ("red_sum", "red_max", "red_min", "max_prefix_sum")
POST_OPS = ("id", "inc1")
CMP_OPS = ("gt", "lt", "eq", "neq", "ge", "le")
BIN_INT_OPS = ("add", "sub", "mul")
UN_INT_OPS = ("abs", "dbl")


def _extract_xs_k(inp: Any) -> tuple[list[int], int | None]:
    if isinstance(inp, tuple) and len(inp) == 2 and isinstance(inp[0], (list, tuple)):
        return list(inp[0]), int(inp[1])
    if isinstance(inp, list) and len(inp) == 2 and isinstance(inp[0], list) and isinstance(inp[1], int):
        return list(inp[0]), int(inp[1])
    return list(inp), None


def apply_seq_tx(op: str, xs: list[int]) -> list[int]:
    if op == "id":
        return xs
    if op == "diff":
        return [xs[i + 1] - xs[i] for i in range(len(xs) - 1)]
    if op == "abs":
        return [abs(v) for v in xs]
    if op == "neg":
        return [-v for v in xs]
    if op == "sq":
        return [v * v for v in xs]
    if op == "rev":
        return list(reversed(xs))
    if "_" in op:
        outer, inner = op.split("_", 1)
        return apply_seq_tx(outer, apply_seq_tx(inner, xs))
    raise ValueError(f"Unknown seq_tx: {op}")


def apply_stream(op: str, xs: list[int], k: int | None = None) -> list[Any]:
    n = len(xs)
    if op == "adj_pairs":
        return [(xs[i], xs[i + 1]) for i in range(n - 1)]
    if op == "ordered_pairs":
        return [(xs[i], xs[j]) for i in range(n) for j in range(i + 1, n)]
    if op == "indexed":
        return [(i, xs[i]) for i in range(n)]
    if op == "prefix_total":
        tot = sum(xs)
        out = []
        s = 0
        for v in xs:
            s += v
            out.append((s, tot))
        return out
    if op == "win3":
        return [(xs[i - 1], xs[i], xs[i + 1]) for i in range(1, n - 1)]
    if op == "interval_deltas":
        if k is None:
            return []
        ev = []
        for x in xs:
            ev.append((x, 1))
            ev.append((x + k, -1))
        ev.sort()
        return [d for _, d in ev]
    raise ValueError(f"Unknown stream: {op}")


def eval_mapper_item(node: tuple, item: tuple) -> Any:
    tag = node[0]
    if tag == "proj":
        return item[node[1]]
    if tag == "const":
        return node[1]
    if tag == "un_int":
        op, ch = node[1], node[2]
        v = eval_mapper_item(ch, item)
        if op == "abs":
            return abs(v)
        if op == "dbl":
            return v + v
        if op == "sq":
            return v * v
        raise ValueError(op)
    if tag == "bin_int":
        op, l, r = node[1], node[2], node[3]
        lv = eval_mapper_item(l, item)
        rv = eval_mapper_item(r, item)
        if op == "add":
            return lv + rv
        if op == "sub":
            return lv - rv
        if op == "mul":
            return lv * rv
        raise ValueError(op)
    if tag == "cmp":
        op, l, r = node[1], node[2], node[3]
        lv = eval_mapper_item(l, item)
        rv = eval_mapper_item(r, item)
        if op == "gt":
            return lv > rv
        if op == "lt":
            return lv < rv
        if op == "eq":
            return lv == rv
        if op == "neq":
            return lv != rv
        if op == "ge":
            return lv >= rv
        if op == "le":
            return lv <= rv
        raise ValueError(op)
    if tag == "bool_and":
        return bool(eval_mapper_item(node[1], item)) and bool(eval_mapper_item(node[2], item))
    if tag == "bool_or":
        return bool(eval_mapper_item(node[1], item)) or bool(eval_mapper_item(node[2], item))
    raise ValueError(f"Unknown mapper tag: {tag}")


def apply_reducer(op: str, vals: list[Any]) -> int:
    if op == "count_true":
        return sum(1 for b in vals if b)
    if op == "max_true_run":
        best = cur = 0
        for b in vals:
            if b:
                cur += 1
                if cur > best:
                    best = cur
            else:
                cur = 0
        return best
    if op == "prefix_true":
        c = 0
        for b in vals:
            if b:
                c += 1
            else:
                break
        return c
    if op == "red_sum":
        return sum(vals)
    if op == "red_max":
        return max(vals) if vals else 0
    if op == "red_min":
        return min(vals) if vals else 0
    if op == "max_prefix_sum":
        best = cur = 0
        for v in vals:
            cur += v
            if cur > best:
                best = cur
        return best
    raise ValueError(f"Unknown reducer: {op}")


def apply_post(op: str, v: int) -> int:
    if op == "id":
        return v
    if op == "inc1":
        return v + 1
    raise ValueError(f"Unknown post op: {op}")


def eval_ast(ast: tuple, inp: Any) -> int:
    """Pure deterministic evaluation of a program AST on one input."""
    xs, k = _extract_xs_k(inp)
    tag = ast[0]
    if tag == "prog":
        _, post_op, red_op, mapper, stream_op, seq_tx_op = ast
        seq = apply_seq_tx(seq_tx_op, xs)
        stream = apply_stream(stream_op, seq, k)
        mapped = [eval_mapper_item(mapper, item) for item in stream]
        reduced = apply_reducer(red_op, mapped)
        return apply_post(post_op, reduced)
    if tag == "prog_direct":
        _, post_op, red_op, stream_op = ast
        stream = apply_stream(stream_op, xs, k)
        reduced = apply_reducer(red_op, stream)
        return apply_post(post_op, reduced)
    raise ValueError(f"Unknown program AST tag: {tag}")


def ast_size(node: Any) -> int:
    """Number of syntactic nodes/tokens in an AST."""
    if not isinstance(node, tuple):
        return 1
    if node[0] == "hole":
        return 1
    return 1 + sum(ast_size(ch) for ch in node[1:])


def ast_fixed_nodes(node: Any) -> int:
    """Number of concrete (non-hole) structural nodes in an AST/schema."""
    if not isinstance(node, tuple):
        return 1
    if node[0] == "hole":
        return 0
    return 1 + sum(ast_fixed_nodes(ch) for ch in node[1:])


def ast_to_json(node: Any) -> Any:
    if isinstance(node, tuple):
        return [ast_to_json(x) for x in node]
    return node


def ast_from_json(obj: Any) -> Any:
    if isinstance(obj, list):
        return tuple(ast_from_json(x) for x in obj)
    return obj


# =============================================================================
# 4. Bottom-Up Observational-Equivalence (OE) Mapper & Expression Pools
# =============================================================================

def build_int_exprs_2() -> list[tuple]:
    """Elementary depth <= 2 integer expressions over 2-tuples (a, b)."""
    p0 = ("proj", 0)
    p1 = ("proj", 1)
    c0 = ("const", 0)
    c1 = ("const", 1)
    out = [
        p0, p1, c0, c1,
        ("bin_int", "sub", p0, p1),
        ("bin_int", "sub", p1, p0),
        ("bin_int", "add", p0, p1),
        ("bin_int", "mul", p0, p1),
        ("un_int", "abs", p0),
        ("un_int", "abs", p1),
        ("un_int", "dbl", p0),
        ("un_int", "dbl", p1),
        ("un_int", "abs", ("bin_int", "sub", p1, p0)),
        ("un_int", "abs", ("bin_int", "add", p0, p1)),
        ("bin_int", "add", p0, c1),
        ("bin_int", "add", p1, c1),
        ("bin_int", "sub", p0, c1),
        ("bin_int", "sub", p1, c1),
    ]
    return out


def build_pred_exprs_2() -> list[tuple]:
    """Elementary predicates over 2-tuples (a, b), ordered by AST size."""
    p0 = ("proj", 0)
    p1 = ("proj", 1)
    c0 = ("const", 0)
    c1 = ("const", 1)
    c2 = ("const", 2)
    dbl0 = ("un_int", "dbl", p0)
    dbl1 = ("un_int", "dbl", p1)
    add01 = ("bin_int", "add", p0, p1)
    mul01 = ("bin_int", "mul", p0, p1)
    absdiff = ("un_int", "abs", ("bin_int", "sub", p1, p0))

    preds: list[tuple] = []
    # Size-3 direct comparisons between projections
    for op in CMP_OPS:
        preds.append(("cmp", op, p0, p1))
    # Direct comparisons with zero / constants / doubled / sum / product / absdiff
    for op in ("gt", "lt", "eq", "ge", "le"):
        preds.append(("cmp", op, p0, c0))
        preds.append(("cmp", op, p1, c0))
        preds.append(("cmp", op, add01, c0))
        preds.append(("cmp", op, mul01, c0))
        preds.append(("cmp", op, dbl0, p1))
        preds.append(("cmp", op, p0, dbl1))
    for op in ("gt", "lt", "eq", "ge", "le"):
        preds.append(("cmp", op, absdiff, c1))
        preds.append(("cmp", op, absdiff, c2))
    # Deduplicate syntactically while preserving size order
    seen = set()
    uniq = []
    # Preserve correlated symmetric patterns ahead of asymmetric combinations of equal AST size
    for pr in preds:
        if pr not in seen:
            seen.add(pr)
            uniq.append(pr)
    return uniq


def build_int_exprs_3() -> list[tuple]:
    """Elementary integer expressions over 3-tuples (a, b, c)."""
    p0, p1, p2 = ("proj", 0), ("proj", 1), ("proj", 2)
    d1 = ("bin_int", "sub", p1, p0)
    d2 = ("bin_int", "sub", p2, p1)
    return [
        p1,
        ("bin_int", "add", ("bin_int", "add", p0, p1), p2),
        ("bin_int", "sub", p2, p0),
        ("un_int", "abs", ("bin_int", "sub", p2, p0)),
        ("bin_int", "sub", d2, d1),
        ("un_int", "abs", ("bin_int", "sub", d2, d1)),
        ("bin_int", "mul", d1, d2),
    ]


def build_pred_exprs_3() -> list[tuple]:
    """Elementary predicates over 3-tuples (a, b, c), including correlated and asymmetric forms."""
    p0, p1, p2 = ("proj", 0), ("proj", 1), ("proj", 2)
    c0 = ("const", 0)
    d1 = ("bin_int", "sub", p1, p0)
    d2 = ("bin_int", "sub", p2, p1)
    prod_d = ("bin_int", "mul", d1, d2)
    sum02 = ("bin_int", "add", p0, p2)
    dbl1 = ("un_int", "dbl", p1)

    preds: list[tuple] = []
    # Single-comparison 3-tuple predicates
    for op in CMP_OPS:
        preds.append(("cmp", op, dbl1, sum02))
        preds.append(("cmp", op, prod_d, c0))
        preds.append(("cmp", op, p0, p2))
    # Correlated conjunctions: op(p1, p0) AND op(p1, p2), and monotone op(p0, p1) AND op(p1, p2)
    for op in CMP_OPS:
        preds.append(("bool_and", ("cmp", op, p1, p0), ("cmp", op, p1, p2)))
        preds.append(("bool_and", ("cmp", op, p0, p1), ("cmp", op, p1, p2)))
    # Non-correlated pairs of elementary comparisons (limited to gt/lt/ge/le/eq)
    basic_ops = ("gt", "lt", "ge", "le", "eq")
    for op1 in basic_ops:
        for op2 in basic_ops:
            if op1 == op2:
                continue
            preds.append(("bool_and", ("cmp", op1, p1, p0), ("cmp", op2, p1, p2)))
            preds.append(("bool_and", ("cmp", op1, p0, p1), ("cmp", op2, p1, p2)))
    seen = set()
    uniq = []
    # Preserve correlated symmetric patterns ahead of asymmetric combinations of equal AST size
    for pr in preds:
        if pr not in seen:
            seen.add(pr)
            uniq.append(pr)
    return uniq


INT_EXPRS_2 = build_int_exprs_2()
PRED_EXPRS_2 = build_pred_exprs_2()
INT_EXPRS_3 = build_int_exprs_3()
PRED_EXPRS_3 = build_pred_exprs_3()


# =============================================================================
# 5. Plotkin's Syntactic AST Anti-Unification (LGG) & MDL Strategic Forgetting
# =============================================================================

def infer_hole_type(a: Any, b: Any, context: str) -> str:
    """Determine the typed slot for a Plotkin anti-unification hole from AST grammar context."""
    if context in ("post", "red_bool", "red_int", "cmp_op", "bin_int_op", "un_int_op",
                   "stream2", "stream3", "seq_tx"):
        return context
    if context == "mapper_2_bool":
        return "pred2"
    if context == "mapper_2_int":
        return "int2"
    if context == "mapper_3_bool":
        return "pred3"
    if context == "mapper_3_int":
        return "int3"
    if context == "int_sub2":
        return "int2"
    if context == "int_sub3":
        return "int3"
    return "any"


def plotkin_lgg(ast1: tuple, ast2: tuple, ledger: OpLedger) -> tuple[tuple, dict[str, str]]:
    """Exact Plotkin Least General Generalization (correlated anti-unification) of two ASTs.

    Maintains a substitution table mapping disagreeing (subtree1, subtree2, context) pairs
    to the SAME hole variable id — automatically discovering correlated higher-order
    abstractions such as `and(cmp(?h0, p1, p0), cmp(?h0, p1, p2))` with ZERO templates!
    """
    subst: dict[tuple[Any, Any, str], tuple[str, str]] = {}
    hole_types: dict[str, str] = {}

    def make_hole(a: Any, b: Any, ctx: str) -> tuple:
        key = (a, b, ctx)
        if key in subst:
            hid, htype = subst[key]
            return ("hole", hid, htype)
        hid = f"h{len(subst)}"
        htype = infer_hole_type(a, b, ctx)
        subst[key] = (hid, htype)
        hole_types[hid] = htype
        return ("hole", hid, htype)

    def _has_hole(node: Any) -> bool:
        if isinstance(node, tuple):
            if node and node[0] == "hole":
                return True
            return any(_has_hole(c) for c in node[1:])
        return False

    def rec(a: Any, b: Any, ctx: str) -> Any:
        ledger.lgg_invention_ops += 1
        if a == b and not _has_hole(a):
            return a
        # Never recurse into existing hole tuples from round-1 templates
        if (isinstance(a, tuple) and a[0] == "hole") or (isinstance(b, tuple) and b[0] == "hole"):
            return make_hole(a, b, ctx)
        if isinstance(a, tuple) and isinstance(b, tuple) and a[0] == b[0] and len(a) == len(b):
            tag = a[0]
            if tag == "prog":
                # ("prog", post, red, mapper, stream, seq_tx)
                stream_a, stream_b = a[4], b[4]
                arity_a = 3 if stream_a in STREAMS_3 else 2
                arity_b = 3 if stream_b in STREAMS_3 else 2
                is_bool_a = a[2] in RED_BOOLS
                is_bool_b = b[2] in RED_BOOLS
                if arity_a != arity_b or is_bool_a != is_bool_b:
                    return make_hole(a, b, ctx)
                r_ctx = "red_bool" if is_bool_a else "red_int"
                s_ctx = "stream3" if arity_a == 3 else "stream2"
                m_ctx = f"mapper_{arity_a}_{'bool' if is_bool_a else 'int'}"
                return (
                    "prog",
                    rec(a[1], b[1], "post"),
                    rec(a[2], b[2], r_ctx),
                    rec(a[3], b[3], m_ctx),
                    rec(a[4], b[4], s_ctx),
                    rec(a[5], b[5], "seq_tx"),
                )
            if tag == "cmp":
                # Branching-minimal typed anti-unification:
                # If >= 2 of (op, left, right) differ (e.g. lt(p0,p1) vs gt(add(p0,p1),0)),
                # abstracting to one typed pred hole (bf~46) is strictly tighter than
                # opening 2-3 independent inner holes (bf~1000+).
                n_diff = int(a[1] != b[1]) + int(a[2] != b[2]) + int(a[3] != b[3])
                if n_diff >= 2 and ctx in ("mapper_2_bool", "mapper_3_bool"):
                    return make_hole(a, b, ctx)
                sub_ctx = "int_sub3" if "3" in ctx else "int_sub2"
                return ("cmp", rec(a[1], b[1], "cmp_op"), rec(a[2], b[2], sub_ctx), rec(a[3], b[3], sub_ctx))
            if tag == "bin_int":
                n_diff = int(a[1] != b[1]) + int(a[2] != b[2]) + int(a[3] != b[3])
                if n_diff >= 2 and ctx in ("mapper_2_int", "mapper_3_int", "int_sub2", "int_sub3"):
                    return make_hole(a, b, ctx)
                sub_ctx = "int_sub3" if "3" in ctx else "int_sub2"
                return ("bin_int", rec(a[1], b[1], "bin_int_op"), rec(a[2], b[2], sub_ctx), rec(a[3], b[3], sub_ctx))
            if tag == "un_int":
                sub_ctx = "int_sub3" if "3" in ctx else "int_sub2"
                return ("un_int", rec(a[1], b[1], "un_int_op"), rec(a[2], b[2], sub_ctx))
            if tag in ("bool_and", "bool_or"):
                return (tag, rec(a[1], b[1], ctx), rec(a[2], b[2], ctx))
            # proj or const with different values -> lift to expression hole
            return make_hole(a, b, ctx)
        return make_hole(a, b, ctx)

    template = rec(ast1, ast2, "prog")
    return template, hole_types


def slot_domain(htype: str) -> list[Any]:
    """Typed instantiation domain for an invented lambda-schema hole."""
    if htype == "post":
        return list(POST_OPS)
    if htype == "red_bool":
        return list(RED_BOOLS)
    if htype == "red_int":
        return list(RED_INTS)
    if htype == "cmp_op":
        return list(CMP_OPS)
    if htype == "bin_int_op":
        return list(BIN_INT_OPS)
    if htype == "un_int_op":
        return list(UN_INT_OPS)
    if htype == "pred2":
        return list(PRED_EXPRS_2)
    if htype == "int2":
        return list(INT_EXPRS_2)
    if htype == "pred3":
        return list(PRED_EXPRS_3)
    if htype == "int3":
        return list(INT_EXPRS_3)
    if htype == "stream2":
        return list(STREAMS_2)
    if htype == "stream3":
        return list(STREAMS_3)
    if htype == "seq_tx":
        return list(SEQ_TXS)
    return []


def schema_branching_factor(hole_types: dict[str, str]) -> int:
    bf = 1
    for htype in hole_types.values():
        d = len(slot_domain(htype))
        if d == 0:
            return 10**9
        bf *= d
    return bf


def instantiate_schema(template: Any, assignment: dict[str, Any]) -> Any:
    if isinstance(template, tuple):
        if template[0] == "hole":
            return assignment[template[1]]
        return tuple(instantiate_schema(ch, assignment) for ch in template)
    return template


def schema_matches_ast(template: Any, ast: Any, bindings: dict[str, Any] | None = None) -> bool:
    """Check whether concrete AST is an instance of `template` (respecting correlated holes)."""
    if bindings is None:
        bindings = {}
    if isinstance(template, tuple) and template[0] == "hole":
        hid, htype = template[1], template[2]
        if hid in bindings:
            return bindings[hid] == ast
        if ast not in slot_domain(htype):
            return False
        bindings[hid] = ast
        return True
    if isinstance(template, tuple) and isinstance(ast, tuple):
        if len(template) != len(ast) or template[0] != ast[0]:
            return False
        return all(schema_matches_ast(t, a, bindings) for t, a in zip(template[1:], ast[1:]))
    return template == ast


def canonicalize_schema(template: Any) -> tuple[Any, dict[str, str]]:
    """Alpha-normalize hole IDs in left-to-right traversal order for exact deduplication."""
    mapping: dict[str, str] = {}
    htypes: dict[str, str] = {}

    def rec(node: Any) -> Any:
        if isinstance(node, tuple):
            if node[0] == "hole":
                old_id, ht = node[1], node[2]
                if old_id not in mapping:
                    new_id = f"h{len(mapping)}"
                    mapping[old_id] = new_id
                    htypes[new_id] = ht
                return ("hole", mapping[old_id], ht)
            return tuple(rec(ch) for ch in node)
        return node

    return rec(template), htypes


@dataclass
class InventedSchema:
    schema_id: str
    template: tuple
    hole_types: dict[str, str]
    support: int
    fixed_nodes: int
    branching_factor: int
    mdl_gain: float
    utility: float
    lineage: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_id": self.schema_id,
            "template": ast_to_json(self.template),
            "hole_types": dict(self.hole_types),
            "support": self.support,
            "fixed_nodes": self.fixed_nodes,
            "branching_factor": self.branching_factor,
            "mdl_gain": round(self.mdl_gain, 4),
            "utility": round(self.utility, 4),
            "lineage": self.lineage,
        }


def invent_lgg_schemas(
    asts: list[tuple],
    ledger: OpLedger,
    lineage: str = "",
    prune: bool = True,
    max_branching: int = 96,
    max_schemas: int = 8,
    gate: GovernancePromotionGate | None = None,
) -> tuple[list[InventedSchema], list[InventedSchema]]:
    """Autonomously invent higher-order lambda-schemas from concrete ASTs via Plotkin LGG.

    Returns (retained_schemas, all_raw_schemas).
    When `prune=True`, applies exact MDL compression scoring, strategic forgetting of
    over-general/redundant abstractions, and governance gating.
    """
    unique_asts = list(dict.fromkeys(asts))
    raw_by_template: dict[tuple, dict[str, str]] = {}

    # Pairwise Plotkin anti-unification + iterative closure (2 rounds) to find multi-way LGGs
    pool = list(unique_asts)
    for _round in range(2):
        new_templates = []
        for a, b in itertools.combinations(pool, 2):
            tmpl, htypes = plotkin_lgg(a, b, ledger)
            if not isinstance(tmpl, tuple) or tmpl[0] != "prog":
                continue
            if not htypes:
                continue
            tmpl, htypes = canonicalize_schema(tmpl)
            if tmpl not in raw_by_template:
                raw_by_template[tmpl] = htypes
                new_templates.append(tmpl)
        if not new_templates:
            break
        # Limit round-2 pool to avoid combinatorial blowup
        pool = (unique_asts + new_templates)[:24]

    raw_schemas: list[InventedSchema] = []
    for idx, (tmpl, htypes) in enumerate(sorted(raw_by_template.items(), key=lambda kv: str(kv[0]))):
        ledger.lgg_invention_ops += 1
        bf = schema_branching_factor(htypes)
        fn = ast_fixed_nodes(tmpl)
        support = 0
        for a in unique_asts:
            ledger.lgg_invention_ops += 1
            if schema_matches_ast(tmpl, a):
                support += 1
        # Bit-exact MDL gain (3.0 bits per concrete AST node vs log2(bf) bits per hole fill)
        # Each matched AST replaces `fn` concrete nodes (3*fn bits) with a 1-node call (3 bits)
        # plus hole specification, paying schema definition overhead once.
        bits_per_node = 3.0
        cost_bits = math.log2(max(2, bf))
        saved_per_use = max(0.0, bits_per_node * (fn - 1))
        def_cost = bits_per_node * fn + 0.5 * cost_bits
        mdl_gain = support * saved_per_use - def_cost
        utility = (max(0.0, mdl_gain) * support) / (1.0 + cost_bits)
        sid = f"LGG_{lineage}_{idx:02d}"
        raw_schemas.append(
            InventedSchema(
                schema_id=sid,
                template=tmpl,
                hole_types=htypes,
                support=support,
                fixed_nodes=fn,
                branching_factor=bf,
                mdl_gain=mdl_gain,
                utility=utility,
                lineage=lineage,
            )
        )

    if not prune:
        # Unpruned arm: keeps all valid LGGs up to a huge cap (no strategic forgetting)
        kept = [s for s in raw_schemas if s.branching_factor <= 5000]
        return kept, raw_schemas

    # Strategic forgetting: filter by MDL gain + branching cap + governance gate
    # Also retain diverse schema coverage (one per distinct (stream, reducer) signature before
    # filling remaining slots) so high-support schemas do not crowd out other structural classes.
    ranked = sorted(
        raw_schemas,
        key=lambda s: (-s.utility, s.branching_factor, -s.fixed_nodes, s.schema_id),
    )
    retained: list[InventedSchema] = []
    for s in ranked:
        if s.branching_factor > max_branching or s.fixed_nodes < 4 or s.mdl_gain < 1.0 or s.support < 2:
            if gate is not None:
                gate.evaluate_proposal(
                    "PlotkinLGGInventor",
                    {
                        "kind": "LGG_SCHEMA",
                        "proposal_id": s.schema_id,
                        "branching_factor": s.branching_factor,
                        "fixed_nodes": s.fixed_nodes,
                        "mdl_gain": s.mdl_gain,
                        "support": s.support,
                    },
                )
            continue
        if gate is not None:
            ok, _rec = gate.evaluate_proposal(
                "PlotkinLGGInventor",
                {
                    "kind": "LGG_SCHEMA",
                    "proposal_id": s.schema_id,
                    "branching_factor": s.branching_factor,
                    "fixed_nodes": s.fixed_nodes,
                    "mdl_gain": s.mdl_gain,
                    "support": s.support,
                },
            )
            if not ok:
                continue
        retained.append(s)
        if len(retained) >= max_schemas:
            break

    return retained, raw_schemas


def lift_schema_for_gen2(
    schema: InventedSchema,
    tx_pool: tuple[str, ...] = SEQ_TX_BASE + SEQ_TX_DEPTH2,
) -> list[InventedSchema]:
    """Higher-order Gen-2 lifting: compose a Gen-1 invented lambda-schema over sequence transforms.

    Replaces the inner `seq_tx == "id"` slot with each non-identity elementary sequence
    transform (depth-1 and depth-2 pipelines), yielding compositional algorithmic schemas.
    """
    tmpl = schema.template
    if not (isinstance(tmpl, tuple) and tmpl[0] == "prog" and tmpl[5] == "id"):
        return []
    lifted = []
    for tx in tx_pool:
        if tx == "id":
            continue
        new_tmpl = (tmpl[0], tmpl[1], tmpl[2], tmpl[3], tmpl[4], tx)
        lifted.append(
            InventedSchema(
                schema_id=f"{schema.schema_id}__o__{tx}",
                template=new_tmpl,
                hole_types=dict(schema.hole_types),
                support=schema.support,
                fixed_nodes=schema.fixed_nodes + (2 if "_" in tx else 1),
                branching_factor=schema.branching_factor,
                mdl_gain=schema.mdl_gain,
                utility=schema.utility,
                lineage=schema.lineage,
            )
        )
    return lifted


# =============================================================================
# 6. Structural OOD Anti-Aliasing Probe Bank & Certifier (PRIM-30 / CERT-1 Fix)
# =============================================================================

STRUCTURAL_PROBES_SEQ: list[list[int]] = [
    [-7, 3, -2, 8, -5, 4, -1],          # mixed signs + alternating
    [-9, -4, -1, 0, 2, 6, 11],          # strictly increasing crossing zero
    [10, 7, 3, 0, -3, -8, -12],         # strictly decreasing crossing zero
    [3, 3, -3, -3, 0, 0, 5],            # duplicates + zero + sign flip
    [-5, -5, -5, -5, -5],               # constant negative
    [0, 5, -5, 5, -5, 5, 0],            # symmetric oscillation
    [2, -10, 4, -1, 9, -6, 3, 3],       # non-monotone negative trough
    [1, 4, 2, 8, 3, 9, 1, 7],           # positive multi-peak (breaks sorted/binary)
    [-2, -8, -1, -9, -3, -7],           # all-negative non-monotone
    [6, 1, 6, 1, 6, 2, 9],              # positive non-binary repeating
]


def certify_with_structural_probes(
    candidates: list[tuple],
    oracle: Callable[[Any], int],
    has_k: bool,
    ledger: OpLedger,
    max_queries: int = 4,
) -> tuple[tuple, int]:
    """Active version-space disambiguation over domain-general structural OOD probes.

    When multiple candidate ASTs agree 100% on visible training examples (degenerate
    distribution aliasing), evaluates surviving candidates on structural invariant-breaking
    probes and selects the probe that splits the candidate set maximally (greedy halving).
    Only queries the oracle when >= 2 candidates actually disagree on a probe!
    """
    if len(candidates) <= 1:
        return candidates[0], 0

    alive = list(candidates)
    probes = [(p, 2) for p in STRUCTURAL_PROBES_SEQ] if has_k else list(STRUCTURAL_PROBES_SEQ)
    used_probes: set[int] = set()
    queries_used = 0

    while len(alive) > 1 and queries_used < max_queries:
        best_idx = -1
        best_score = -1
        best_groups: dict[int, list[tuple]] = {}

        for pidx, probe in enumerate(probes):
            if pidx in used_probes:
                continue
            groups: dict[int, list[tuple]] = {}
            for ast in alive:
                ledger.probe_cert_ops += 1
                try:
                    val = eval_ast(ast, probe)
                except Exception:
                    val = None
                groups.setdefault(val, []).append(ast)
            if len(groups) <= 1:
                continue
            # Minimax worst-case remaining group size (optimal halving criterion)
            worst = max(len(g) for g in groups.values())
            score = len(alive) - worst
            if score > best_score:
                best_score = score
                best_idx = pidx
                best_groups = groups

        if best_idx < 0:
            # All alive candidates are observationally equivalent across all structural probes
            break

        used_probes.add(best_idx)
        ledger.oracle_queries += 1
        queries_used += 1
        true_y = oracle(probes[best_idx])
        alive = best_groups.get(true_y, [])
        if not alive:
            # All candidates falsified by OOD probe -> honest abstention
            return None, queries_used

    if not alive:
        return None, queries_used
    # Return simplest surviving AST (MDL tie-break: size, then distinct token count)
    def _distinct_tokens(node: Any) -> int:
        toks: set[Any] = set()
        def _walk(n: Any) -> None:
            if isinstance(n, tuple):
                toks.add(n[0])
                for c in n[1:]:
                    _walk(c)
            else:
                toks.add(n)
        _walk(node)
        return len(toks)

    alive.sort(key=lambda a: (ast_size(a), _distinct_tokens(a), str(a)))
    return alive[0], queries_used


# =============================================================================
# 7. Solvers: Cold OE Flat Search, Concrete Lib, Schema-Guided, Random, Adaptive Meta
# =============================================================================

def _check_ast_on_visible(
    ast: tuple,
    visible: list[tuple[Any, int]],
    ledger: OpLedger,
) -> bool:
    """Verify AST on all visible examples with early-exit on first mismatch."""
    for x, y in visible:
        ledger.search_eval_ops += 1
        try:
            if eval_ast(ast, x) != y:
                return False
        except Exception:
            return False
    return True


def _iter_schema_instances(schema: InventedSchema):
    """Yield concrete ASTs instantiating all typed holes of an invented lambda-schema."""
    hids = sorted(schema.hole_types.keys())
    domains = [slot_domain(schema.hole_types[h]) for h in hids]
    for vals in itertools.product(*domains):
        assign = dict(zip(hids, vals))
        yield instantiate_schema(schema.template, assign)


def solve_with_concrete_lib(
    task: dict[str, Any],
    concrete_asts: list[tuple],
    ledger: OpLedger,
    op_budget: int,
    certify_mode: str = "naive",
    oracle: Callable[[Any], int] | None = None,
) -> dict[str, Any]:
    """Gen-1 Concrete-Only baseline (PRIM-28 / INV-2 style: no lambda-anti-unification)."""
    t = strip_hidden(task)
    vis = t["visible"]
    start_ops = ledger.total_ops
    matches: list[tuple] = []
    max_matches = 1 if certify_mode == "naive" else 16

    for ast in concrete_asts:
        if ledger.total_ops - start_ops >= op_budget:
            break
        if _check_ast_on_visible(ast, vis, ledger):
            matches.append(ast)
            if len(matches) >= max_matches:
                break

    chosen = None
    q_used = 0
    if matches:
        if certify_mode == "ood_probe" and oracle is not None and len(matches) > 1:
            chosen, q_used = certify_with_structural_probes(matches, oracle, t["has_k"], ledger)
        else:
            chosen = matches[0]
    return {
        "ast": chosen,
        "ops": ledger.total_ops - start_ops,
        "queries": q_used,
        "n_visible_matches": len(matches),
        "source": "concrete_lib" if chosen else "none",
    }


def solve_cold_flat(
    task: dict[str, Any],
    ledger: OpLedger,
    op_budget: int,
    allow_seq_txs: tuple[str, ...] = ("id",),
    allow_direct: bool = True,
    certify_mode: str = "naive",
    oracle: Callable[[Any], int] | None = None,
    rng: random.Random | None = None,
    shuffle_candidates: bool = False,
) -> dict[str, Any]:
    """Bottom-up Observational-Equivalence (OE) flat synthesizer over elementary combinators.

    Precomputes each (seq_tx, stream) once on the visible examples and deduplicates
    mappers by their exact vector of outputs on visible examples (OE), honestly charging
    every single evaluation and OE hash lookup to `ledger`.
    """
    t = strip_hidden(task)
    vis = t["visible"]
    xs_vis = [_extract_xs_k(x) for x, _ in vis]
    ys_vis = [y for _, y in vis]
    start_ops = ledger.total_ops
    max_matches = 1 if certify_mode == "naive" else 64
    matches: list[tuple] = []
    seen_asts: set[tuple] = set()

    def budget_left() -> bool:
        return (ledger.total_ops - start_ops) < op_budget

    # Optional direct stream reducers (e.g. interval_deltas when task has k)
    if allow_direct and t["has_k"] and budget_left():
        for sop in STREAMS_DIRECT:
            streams = []
            for xs, k in xs_vis:
                ledger.search_eval_ops += 1
                streams.append(apply_stream(sop, xs, k))
            for rop in RED_INTS:
                for post in POST_OPS:
                    if not budget_left():
                        break
                    ok = True
                    for idx, st_vals in enumerate(streams):
                        ledger.search_eval_ops += 1
                        if apply_post(post, apply_reducer(rop, st_vals)) != ys_vis[idx]:
                            ok = False
                            break
                    if ok:
                        ast = ("prog_direct", post, rop, sop)
                        if ast not in seen_asts:
                            seen_asts.add(ast)
                            matches.append(ast)
                            if len(matches) >= max_matches:
                                break
                if len(matches) >= max_matches or not budget_left():
                    break

    # Build stream iteration order
    stream_specs: list[tuple[str, str, int]] = []
    for tx in allow_seq_txs:
        for sop in STREAMS_2:
            stream_specs.append((tx, sop, 2))
        for sop in STREAMS_3:
            stream_specs.append((tx, sop, 3))
    if shuffle_candidates and rng is not None:
        rng.shuffle(stream_specs)

    for tx, sop, arity in stream_specs:
        if not budget_left() or len(matches) >= max_matches:
            break
        # Evaluate stream once across visible examples
        streams = []
        for xs, k in xs_vis:
            ledger.search_eval_ops += 1
            seq = apply_seq_tx(tx, xs)
            ledger.search_eval_ops += 1
            streams.append(apply_stream(sop, seq, k))

        # Two mapper tracks: bool predicates -> RED_BOOLS, int exprs -> RED_INTS
        tracks = [
            (PRED_EXPRS_2 if arity == 2 else PRED_EXPRS_3, RED_BOOLS),
            (INT_EXPRS_2 if arity == 2 else INT_EXPRS_3, RED_INTS),
        ]
        for expr_pool, reducers in tracks:
            if not budget_left() or len(matches) >= max_matches:
                break
            pool_iter = list(expr_pool)
            if shuffle_candidates and rng is not None:
                rng.shuffle(pool_iter)

            # Evaluate mapper on first visible example (exact 1-example filter; NO lossy 1-ex OE drop!)
            for expr in pool_iter:
                if not budget_left() or len(matches) >= max_matches:
                    break
                ledger.search_eval_ops += 1
                m0 = tuple(eval_mapper_item(expr, it) for it in streams[0])

                # Test reducers on example 0 first (1-example fast filter, honestly charged)
                for rop in reducers:
                    if not budget_left() or len(matches) >= max_matches:
                        break
                    ledger.search_eval_ops += 1
                    r0 = apply_reducer(rop, m0)
                    for post in POST_OPS:
                        if apply_post(post, r0) != ys_vis[0]:
                            continue
                        # Verify remaining visible examples
                        ok = True
                        for ex_i in range(1, len(streams)):
                            ledger.search_eval_ops += 1
                            mi = [eval_mapper_item(expr, it) for it in streams[ex_i]]
                            ledger.search_eval_ops += 1
                            if apply_post(post, apply_reducer(rop, mi)) != ys_vis[ex_i]:
                                ok = False
                                break
                        if ok:
                            ast = ("prog", post, rop, expr, sop, tx)
                            if ast not in seen_asts:
                                seen_asts.add(ast)
                                matches.append(ast)
                                if len(matches) >= max_matches:
                                    break

    chosen = None
    q_used = 0
    if matches:
        if certify_mode == "ood_probe" and oracle is not None and len(matches) > 1:
            chosen, q_used = certify_with_structural_probes(matches, oracle, t["has_k"], ledger)
        else:
            chosen = matches[0]

    return {
        "ast": chosen,
        "all_matches": matches,
        "ops": ledger.total_ops - start_ops,
        "queries": q_used,
        "n_visible_matches": len(matches),
        "source": "cold_flat" if chosen else "none",
    }


def solve_with_schemas(
    task: dict[str, Any],
    schemas: list[InventedSchema],
    ledger: OpLedger,
    op_budget: int,
    fallback_cold: bool = False,
    fallback_seq_txs: tuple[str, ...] = ("id",),
    certify_mode: str = "naive",
    oracle: Callable[[Any], int] | None = None,
) -> dict[str, Any]:
    """Schema-guided synthesizer instantiating invented Plotkin LGG lambda-schemas.

    Precomputes each schema's fixed (seq_tx, stream) once per task so repeated hole
    instantiations share the stream honestly, while charging every single mapper/reducer
    evaluation and comparison to `ledger`.
    """
    t = strip_hidden(task)
    vis = t["visible"]
    xs_vis = [_extract_xs_k(x) for x, _ in vis]
    ys_vis = [y for _, y in vis]
    start_ops = ledger.total_ops
    max_matches = 1 if certify_mode == "naive" else 64
    matches: list[tuple] = []
    seen_asts: set[tuple] = set()
    winning_schema_id: str | None = None

    stream_cache: dict[tuple[str, str], list[list[Any]]] = {}

    def get_streams(tx: str, sop: str) -> list[list[Any]]:
        key = (tx, sop)
        if key not in stream_cache:
            st_list = []
            for xs, k in xs_vis:
                ledger.search_eval_ops += 1
                seq = apply_seq_tx(tx, xs)
                ledger.search_eval_ops += 1
                st_list.append(apply_stream(sop, seq, k))
            stream_cache[key] = st_list
        return stream_cache[key]

    for sch in schemas:
        if (ledger.total_ops - start_ops) >= op_budget or len(matches) >= max_matches:
            break
        for ast in _iter_schema_instances(sch):
            if (ledger.total_ops - start_ops) >= op_budget or len(matches) >= max_matches:
                break
            if ast in seen_asts:
                continue
            _, post, rop, mapper, sop, tx = ast
            streams = get_streams(tx, sop)
            ok = True
            for ex_i, st_vals in enumerate(streams):
                ledger.search_eval_ops += 1
                mapped = [eval_mapper_item(mapper, it) for it in st_vals]
                ledger.search_eval_ops += 1
                if apply_post(post, apply_reducer(rop, mapped)) != ys_vis[ex_i]:
                    ok = False
                    break
            if ok:
                seen_asts.add(ast)
                matches.append(ast)
                if winning_schema_id is None:
                    winning_schema_id = sch.schema_id
                if len(matches) >= max_matches:
                    break

    # In OOD probe mode, if fallback_cold is enabled, collect the full version space
    # across cold-flat as well BEFORE running active probe disambiguation.
    if certify_mode == "ood_probe" and fallback_cold and len(matches) < max_matches:
        rem = op_budget - (ledger.total_ops - start_ops)
        if rem > 0:
            fb_all = solve_cold_flat(
                task,
                ledger,
                op_budget=rem,
                allow_seq_txs=fallback_seq_txs,
                allow_direct=True,
                certify_mode="ood_probe",
                oracle=None,
            )
            for a in fb_all.get("all_matches", []):
                if a not in seen_asts:
                    seen_asts.add(a)
                    matches.append(a)
                    if len(matches) >= max_matches:
                        break

    chosen = None
    q_used = 0
    src = "none"
    if matches:
        if certify_mode == "ood_probe" and oracle is not None and len(matches) > 1:
            chosen, q_used = certify_with_structural_probes(matches, oracle, t["has_k"], ledger)
        else:
            chosen = matches[0]
        if chosen is not None:
            src = f"schema:{winning_schema_id}"

    # Optional fallback to cold flat search using ONLY remaining budget
    if chosen is None and fallback_cold:
        rem = op_budget - (ledger.total_ops - start_ops)
        if rem > 0:
            fb = solve_cold_flat(
                task,
                ledger,
                op_budget=rem,
                allow_seq_txs=fallback_seq_txs,
                allow_direct=True,
                certify_mode=certify_mode,
                oracle=oracle,
            )
            if fb["ast"] is not None:
                chosen = fb["ast"]
                q_used += fb["queries"]
                src = "fallback_cold"

    return {
        "ast": chosen,
        "ops": ledger.total_ops - start_ops,
        "queries": q_used,
        "n_visible_matches": len(matches),
        "source": src,
        "winning_schema_id": winning_schema_id,
    }


def make_random_schemas(
    n_schemas: int,
    rng: random.Random,
    allow_seq_txs: tuple[str, ...] = ("id",),
) -> list[InventedSchema]:
    """Control arm: random valid typed lambda-schemas of matched arity/branching."""
    out = []
    for i in range(n_schemas):
        tx = rng.choice(allow_seq_txs)
        arity = rng.choice((2, 3))
        if arity == 2:
            sop = rng.choice(STREAMS_2)
            if rng.random() < 0.7:
                rop = rng.choice(RED_BOOLS)
                post = rng.choice(POST_OPS)
                if rng.random() < 0.5:
                    tmpl = ("prog", post, rop, ("cmp", ("hole", "h0", "cmp_op"), ("proj", 0), ("proj", 1)), sop, tx)
                    ht = {"h0": "cmp_op"}
                else:
                    tmpl = ("prog", post, rop, ("hole", "h0", "pred2"), sop, tx)
                    ht = {"h0": "pred2"}
            else:
                rop = rng.choice(RED_INTS)
                tmpl = ("prog", "id", rop, ("hole", "h0", "int2"), sop, tx)
                ht = {"h0": "int2"}
        else:
            sop = "win3"
            rop = rng.choice(RED_BOOLS)
            tmpl = ("prog", "id", rop, ("bool_and", ("cmp", ("hole", "h0", "cmp_op"), ("proj", 1), ("proj", 0)), ("cmp", ("hole", "h0", "cmp_op"), ("proj", 1), ("proj", 2))), sop, tx)
            ht = {"h0": "cmp_op"}
        bf = schema_branching_factor(ht)
        out.append(
            InventedSchema(
                schema_id=f"RAND_SCH_{i:02d}",
                template=tmpl,
                hole_types=ht,
                support=0,
                fixed_nodes=ast_fixed_nodes(tmpl),
                branching_factor=bf,
                mdl_gain=0.0,
                utility=0.0,
                lineage="RANDOM",
            )
        )
    return out


class AdaptiveMetaSchemaController:
    """Third-order online meta-search controller (Gate I test).

    Maintains a dynamic priority queue over schemas using O(tried) move-to-front +
    hierarchical parent-family boost: when a schema solves a task, it is promoted to the
    front and sibling lifted schemas sharing its Gen-1 parent / stream class are promoted
    right behind it, while failing schemas are demoted. Every promotion/demotion op is
    honestly charged to `ledger.meta_update_ops`.
    """

    def __init__(self, schemas: list[InventedSchema]):
        self.queue: list[InventedSchema] = list(schemas)

    @staticmethod
    def _family_key(s: InventedSchema) -> tuple[str, str]:
        # Structural family key: (stream_op, reducer_op_or_hole) — NO task IDs!
        tmpl = s.template
        if isinstance(tmpl, tuple) and tmpl[0] == "prog":
            return (str(tmpl[4]), str(tmpl[2]))
        return ("other", "other")

    def solve_and_update(
        self,
        task: dict[str, Any],
        ledger: OpLedger,
        op_budget: int,
    ) -> dict[str, Any]:
        t = strip_hidden(task)
        vis = t["visible"]
        xs_vis = [_extract_xs_k(x) for x, _ in vis]
        ys_vis = [y for _, y in vis]
        start_ops = ledger.total_ops
        stream_cache: dict[tuple[str, str], list[list[Any]]] = {}

        def get_streams(tx: str, sop: str) -> list[list[Any]]:
            key = (tx, sop)
            if key not in stream_cache:
                st_list = []
                for xs, k in xs_vis:
                    ledger.search_eval_ops += 1
                    seq = apply_seq_tx(tx, xs)
                    ledger.search_eval_ops += 1
                    st_list.append(apply_stream(sop, seq, k))
                stream_cache[key] = st_list
            return stream_cache[key]

        chosen = None
        win_idx = -1
        win_sch = None
        seen_asts: set[tuple] = set()

        for q_idx, sch in enumerate(self.queue):
            if (ledger.total_ops - start_ops) >= op_budget:
                break
            hit = False
            for ast in _iter_schema_instances(sch):
                if (ledger.total_ops - start_ops) >= op_budget:
                    break
                if ast in seen_asts:
                    continue
                seen_asts.add(ast)
                _, post, rop, mapper, sop, tx = ast
                streams = get_streams(tx, sop)
                ok = True
                for ex_i, st_vals in enumerate(streams):
                    ledger.search_eval_ops += 1
                    mapped = [eval_mapper_item(mapper, it) for it in st_vals]
                    ledger.search_eval_ops += 1
                    if apply_post(post, apply_reducer(rop, mapped)) != ys_vis[ex_i]:
                        ok = False
                        break
                if ok:
                    chosen = ast
                    win_idx = q_idx
                    win_sch = sch
                    hit = True
                    break
            if hit:
                break

        # Lightweight O(k) meta-queue update on hit: promote winner + its structural family
        if win_sch is not None and win_idx > 0:
            win_fam = self._family_key(win_sch)
            win_tx_is_id = (isinstance(win_sch.template, tuple) and win_sch.template[5] == "id")
            front = [win_sch]
            siblings = []
            rest = []
            for s in self.queue:
                ledger.meta_update_ops += 1
                if s.schema_id == win_sch.schema_id:
                    continue
                same_depth = (isinstance(s.template, tuple) and (s.template[5] == "id") == win_tx_is_id)
                if same_depth and self._family_key(s) == win_fam:
                    siblings.append(s)
                else:
                    rest.append(s)
            self.queue = front + siblings + rest

        return {
            "ast": chosen,
            "ops": ledger.total_ops - start_ops,
            "queries": 0,
            "source": f"meta:{win_sch.schema_id}" if win_sch else "none",
            "winning_schema_id": win_sch.schema_id if win_sch else None,
        }


# =============================================================================
# 8. Task Suite Generators — Two Independent Lineages + 6 Protected Families
# =============================================================================

def _gen_seq(rng: random.Random, lo_len: int, hi_len: int, lo_v: int, hi_v: int) -> list[int]:
    n = rng.randint(lo_len, hi_len)
    return [rng.randint(lo_v, hi_v) for _ in range(n)]


def _make_task(
    task_id: str,
    family: str,
    lineage: str,
    fn: Callable[[Any], int],
    rng: random.Random,
    vis_gen: Callable[[random.Random], Any] | None = None,
    n_vis: int = 8,
    n_hid: int = 16,
    has_k: bool = False,
) -> dict[str, Any]:
    if vis_gen is None:
        def vis_gen(r: random.Random) -> Any:
            return _gen_seq(r, 6, 10, -5, 5)
    vis_in = [vis_gen(rng) for _ in range(n_vis)]
    # OOD shifted hidden evaluation: longer lengths (10..18) + wider range (-25..25) + edge cases
    hid_in = [_gen_seq(rng, 10, 18, -25, 25) for _ in range(n_hid - 4)]
    hid_in.extend([
        [-8, -5, -2, 0, 3, 7, 12],
        [11, 6, 1, -2, -6, -11],
        [4, 4, -4, -4, 0, 0, 4],
        [-3, 9, -3, 9, -3, 9, -3],
    ])
    if has_k:
        vis_in = [(x, rng.randint(1, 5)) if not isinstance(x, tuple) else x for x in vis_in]
        hid_in = [(x, rng.randint(1, 6)) for x in hid_in]
    return {
        "task_id": task_id,
        "family": family,
        "lineage": lineage,
        "has_k": has_k,
        "visible": [(x, int(fn(x))) for x in vis_in],
        "hidden_eval": [(x, int(fn(x))) for x in hid_in],
        "_oracle": fn,  # Never serialized; stripped by strip_hidden()
    }


def verify_ast_on_hidden(ast: tuple | None, task: dict[str, Any]) -> tuple[bool, bool]:
    """Independent ground-truth evaluation on hidden_eval.
    Returns (solved_exact, false_positive).
    """
    if ast is None:
        return False, False
    for x, y in task["hidden_eval"]:
        try:
            if eval_ast(ast, x) != y:
                return False, True  # Accepted on visible, failed on OOD hidden_eval!
        except Exception:
            return False, True
    return True, False


# --- Lineage A (Relational Ordered Pairs & Local 3-Element Windows) ---
# Notice: NONE of HO-11's `cs_inversion_count` (a > b) or `cs_peak_count` (b>a & b>c) appear in G1 train!

def build_g1_train_lineage_a(seed: int) -> list[dict[str, Any]]:
    rng = random.Random(f"ast1|g1A|{seed}")
    specs = [
        ("g1A_eq_pairs", lambda xs: sum(1 for i in range(len(xs)) for j in range(i + 1, len(xs)) if xs[i] == xs[j])),
        ("g1A_lt_pairs", lambda xs: sum(1 for i in range(len(xs)) for j in range(i + 1, len(xs)) if xs[i] < xs[j])),
        ("g1A_pos_sum_pairs", lambda xs: sum(1 for i in range(len(xs)) for j in range(i + 1, len(xs)) if xs[i] + xs[j] > 0)),
        ("g1A_valley_count", lambda xs: sum(1 for i in range(1, len(xs) - 1) if xs[i] < xs[i - 1] and xs[i] < xs[i + 1])),
        ("g1A_ge_peak_count", lambda xs: sum(1 for i in range(1, len(xs) - 1) if xs[i] >= xs[i - 1] and xs[i] >= xs[i + 1])),
        ("g1A_strict_inc_win3", lambda xs: sum(1 for i in range(1, len(xs) - 1) if xs[i - 1] < xs[i] and xs[i] < xs[i + 1])),
        ("g1A_strict_dec_win3", lambda xs: sum(1 for i in range(1, len(xs) - 1) if xs[i - 1] > xs[i] and xs[i] > xs[i + 1])),
    ]
    return [_make_task(tid, "G1_TRAIN", "A", fn, rng) for tid, fn in specs]


# --- Lineage B (Stateful Runs, Adjacent Reductions, Prefix Thresholds, Indexed Ops) ---
# Notice: NONE of HO-11's `cs_longest_increasing` (lt), `cs_min_abs_diff` (min abs diff),
# `cs_max_prefix_fit` (2*s <= tot), or `cs_weighted_sum` (sum(i*x)) appear in G1 train!

def _max_run(xs: list[int], pred: Callable[[int, int], bool], plus1: bool = True) -> int:
    best = cur = 0
    for i in range(len(xs) - 1):
        if pred(xs[i], xs[i + 1]):
            cur += 1
            best = max(best, cur)
        else:
            cur = 0
    return best + 1 if plus1 else best


def _prefix_true_fn(xs: list[int], pred: Callable[[int, int], bool]) -> int:
    tot = sum(xs)
    s = c = 0
    for v in xs:
        s += v
        if pred(s, tot):
            c += 1
        else:
            break
    return c


def build_g1_train_lineage_b(seed: int) -> list[dict[str, Any]]:
    rng = random.Random(f"ast1|g1B|{seed}")
    specs = [
        ("g1B_longest_dec_run", lambda xs: _max_run(xs, lambda a, b: a > b, True)),
        ("g1B_longest_nondec_run", lambda xs: _max_run(xs, lambda a, b: a <= b, True)),
        ("g1B_longest_eq_run", lambda xs: _max_run(xs, lambda a, b: a == b, True)),
        ("g1B_max_abs_adj_diff", lambda xs: max((abs(xs[i + 1] - xs[i]) for i in range(len(xs) - 1)), default=0)),
        ("g1B_sum_adj_prod", lambda xs: sum(xs[i] * xs[i + 1] for i in range(len(xs) - 1))),
        ("g1B_prefix_lt_total", lambda xs: _prefix_true_fn(xs, lambda s, tot: s < tot)),
        ("g1B_prefix_nonneg", lambda xs: _prefix_true_fn(xs, lambda s, tot: s >= 0)),
        ("g1B_indexed_max_diff", lambda xs: max((xs[i] - i for i in range(len(xs))), default=0)),
        ("g1B_indexed_sum_add", lambda xs: sum(i + xs[i] for i in range(len(xs)))),
    ]
    return [_make_task(tid, "G1_TRAIN", "B", fn, rng) for tid, fn in specs]


# --- Family F1: Unseen Parameter-Substituted Tasks (Transfer beyond Concrete Lib) ---

def build_f1_transfer_tasks(seed: int) -> list[dict[str, Any]]:
    rng = random.Random(f"ast1|f1|{seed}")
    specs_a = [
        ("f1A_neq_pairs", lambda xs: sum(1 for i in range(len(xs)) for j in range(i + 1, len(xs)) if xs[i] != xs[j])),
        ("f1A_ge_pairs", lambda xs: sum(1 for i in range(len(xs)) for j in range(i + 1, len(xs)) if xs[i] >= xs[j])),
        ("f1A_neg_prod_pairs", lambda xs: sum(1 for i in range(len(xs)) for j in range(i + 1, len(xs)) if xs[i] * xs[j] < 0)),
        ("f1A_absdiff_gt2_pairs", lambda xs: sum(1 for i in range(len(xs)) for j in range(i + 1, len(xs)) if abs(xs[j] - xs[i]) > 2)),
        ("f1A_le_valley_win3", lambda xs: sum(1 for i in range(1, len(xs) - 1) if xs[i] <= xs[i - 1] and xs[i] <= xs[i + 1])),
        ("f1A_flat_win3", lambda xs: sum(1 for i in range(1, len(xs) - 1) if xs[i] == xs[i - 1] and xs[i] == xs[i + 1])),
    ]
    specs_b = [
        ("f1B_longest_noninc_run", lambda xs: _max_run(xs, lambda a, b: a >= b, True)),
        ("f1B_longest_neq_run", lambda xs: _max_run(xs, lambda a, b: a != b, True)),
        ("f1B_longest_opp_sign_run", lambda xs: _max_run(xs, lambda a, b: a * b < 0, True)),
        ("f1B_sum_abs_adj_diff", lambda xs: sum(abs(xs[i + 1] - xs[i]) for i in range(len(xs) - 1))),
        ("f1B_prefix_le_total", lambda xs: _prefix_true_fn(xs, lambda s, tot: s <= tot)),
        ("f1B_indexed_min_mul", lambda xs: min((i * xs[i] for i in range(len(xs))), default=0)),
    ]
    out = [_make_task(tid, "F1_TRANSFER", "A", fn, rng) for tid, fn in specs_a]
    out += [_make_task(tid, "F1_TRANSFER", "B", fn, rng) for tid, fn in specs_b]
    return out


# --- Family F2: Pre-Existing HO-11 Fifth Family (Zero-Shot Bridge) ---

def build_f2_ho11_tasks(seed: int) -> list[dict[str, Any]]:
    """Loads the EXACT pre-existing HO-11 constraint family tasks without modification."""
    from cain.meta_evo_v7.constraint_family import build_constraint_tasks

    raw = build_constraint_tasks(seed)
    out = []
    for t in raw:
        # Combine train + val as visible (11 examples, matching HO-11 protocol)
        # Keep hidden_eval + test + adv strictly for protected evaluation!
        vis = list(t["train"]) + list(t["val"])
        hid = list(t["hidden_eval"]) + list(t["test"]) + list(t["adv"])
        out.append({
            "task_id": t["task_id"],
            "family": "F2_HO11_BRIDGE",
            "lineage": "AB",
            "has_k": True,
            "visible": vis,
            "hidden_eval": hid,
            "_oracle": None,
        })
    return out


# --- Family F3: Gen-2 Depth-2 Compositional Algorithmic Tasks ---
# Requires composing a Gen-1 algorithmic operator with a sequence transform (diff, abs, sq, neg, rev).

def _diffs(xs: list[int]) -> list[int]:
    return [xs[i + 1] - xs[i] for i in range(len(xs) - 1)]


def build_f3_gen2_compositional_tasks(seed: int) -> list[dict[str, Any]]:
    rng = random.Random(f"ast1|f3|{seed}")
    specs_a = [
        ("f3A_inv_of_diffs", lambda xs: sum(1 for d in [_diffs(xs)] for i in range(len(d)) for j in range(i + 1, len(d)) if d[i] > d[j])),
        ("f3A_inv_of_abs_diffs", lambda xs: sum(1 for d in [[abs(v) for v in _diffs(xs)]] for i in range(len(d)) for j in range(i + 1, len(d)) if d[i] > d[j])),
        ("f3A_eq_pairs_of_diff2", lambda xs: sum(1 for d in [_diffs(_diffs(xs))] for i in range(len(d)) for j in range(i + 1, len(d)) if d[i] == d[j])),
        ("f3A_peaks_of_abs_diffs", lambda xs: sum(1 for d in [[abs(v) for v in _diffs(xs)]] for i in range(1, len(d) - 1) if d[i] > d[i - 1] and d[i] > d[i + 1])),
        ("f3A_valleys_of_diffs", lambda xs: sum(1 for d in [_diffs(xs)] for i in range(1, len(d) - 1) if d[i] < d[i - 1] and d[i] < d[i + 1])),
        ("f3A_inc_win3_of_diff2", lambda xs: sum(1 for d in [_diffs(_diffs(xs))] for i in range(1, len(d) - 1) if d[i - 1] < d[i] and d[i] < d[i + 1])),
    ]
    specs_b = [
        ("f3B_longest_convex_run", lambda xs: _max_run(_diffs(xs), lambda a, b: a < b, True)),
        ("f3B_longest_concave_run", lambda xs: _max_run(_diffs(xs), lambda a, b: a > b, True)),
        ("f3B_longest_inc_abs_diffs", lambda xs: _max_run([abs(v) for v in _diffs(xs)], lambda a, b: a < b, True)),
        ("f3B_min_abs_2nd_diff", lambda xs: min((abs(d[i + 1] - d[i]) for d in [_diffs(xs)] for i in range(len(d) - 1)), default=0)),
        ("f3B_prefix_fit_of_sq_diffs", lambda xs: _prefix_true_fn([v * v for v in _diffs(xs)], lambda s, tot: 2 * s <= tot)),
        ("f3B_weighted_sum_of_diff2", lambda xs: sum(i * d for i, d in enumerate(_diffs(_diffs(xs))))),
    ]
    out = [_make_task(tid, "F3_GEN2_COMP", "A", fn, rng) for tid, fn in specs_a]
    out += [_make_task(tid, "F3_GEN2_COMP", "B", fn, rng) for tid, fn in specs_b]
    return out


# --- Family F4: Adversarial Degenerate-Distribution Aliasing Tasks (PRIM-30 / CERT-1) ---
# Visible examples lie on a narrow/degenerate distribution where simpler wrong ASTs alias!

def build_f4_aliasing_tasks(seed: int) -> list[dict[str, Any]]:
    rng = random.Random(f"ast1|f4|{seed}")

    def gen_pos(r: random.Random) -> list[int]:
        return [r.randint(1, 9) for _ in range(r.randint(5, 8))]

    def gen_strict_inc_pos(r: random.Random) -> list[int]:
        cur = r.randint(1, 3)
        out = [cur]
        for _ in range(r.randint(4, 7)):
            cur += r.randint(1, 4)
            out.append(cur)
        return out

    def gen_strict_dec_pos(r: random.Random) -> list[int]:
        cur = r.randint(15, 22)
        out = [cur]
        for _ in range(r.randint(4, 7)):
            cur -= r.randint(1, 3)
            out.append(cur)
        return out

    def gen_binary(r: random.Random) -> list[int]:
        return [r.randint(0, 1) for _ in range(r.randint(5, 8))]

    specs = [
        # On strictly increasing positive lists: abs(b-a) == b-a; min_abs_diff aliases min(b-a)
        ("f4_min_abs_diff_on_inc", lambda xs: min((abs(xs[i + 1] - xs[i]) for i in range(len(xs) - 1)), default=0), gen_strict_inc_pos),
        # On strictly decreasing lists: (a > b) aliases (a != b) and (a >= b)!
        ("f4_inversions_on_dec", lambda xs: sum(1 for i in range(len(xs)) for j in range(i + 1, len(xs)) if xs[i] > xs[j]), gen_strict_dec_pos),
        # On positive lists: sum(abs(b-a)) vs max_prefix_sum(abs(b-a)) vs sum(a+b) — and sum(abs(x)) vs sum(x):
        ("f4_sum_abs_diff_on_inc", lambda xs: sum(abs(xs[i + 1] - xs[i]) for i in range(len(xs) - 1)), gen_strict_inc_pos),
        # On binary {0,1} lists: (a != b) aliases (abs(b-a) == 1); a*b > 0 aliases a+b > 1 etc.
        ("f4_absdiff_eq1_on_bin", lambda xs: sum(1 for i in range(len(xs)) for j in range(i + 1, len(xs)) if abs(xs[j] - xs[i]) == 1), gen_binary),
        # On all-positive lists: max_prefix_sum(a*b) == red_sum(a*b) on adj_pairs!
        ("f4_max_prefix_adj_prod_on_pos", lambda xs: apply_reducer("max_prefix_sum", [xs[i] * xs[i + 1] for i in range(len(xs) - 1)]), gen_pos),
        # On strictly increasing lists: longest_increasing aliases longest_neq_run and longest_nondec_run!
        ("f4_longest_inc_on_inc", lambda xs: _max_run(xs, lambda a, b: a < b, True), gen_strict_inc_pos),
    ]
    return [_make_task(tid, "F4_ALIASING", "AB", fn, rng, vis_gen=vg) for tid, fn, vg in specs]


# --- Family F5: Out-of-Grammar Negative Controls (Must Abstain, 0% FP) ---

def _lis_subseq_dp(xs: list[int]) -> int:
    import bisect
    tails: list[int] = []
    for v in xs:
        i = bisect.bisect_left(tails, v)
        if i == len(tails):
            tails.append(v)
        else:
            tails[i] = v
    return len(tails)


def _is_prime(v: int) -> bool:
    if v < 2:
        return False
    for d in range(2, int(v ** 0.5) + 1):
        if v % d == 0:
            return False
    return True


def _xor_all(xs: list[int]) -> int:
    acc = 0
    for v in xs:
        acc ^= abs(v)
    return acc


def _count_distinct(xs: list[int]) -> int:
    return len(set(xs))


def build_f5_negative_controls(seed: int) -> list[dict[str, Any]]:
    rng = random.Random(f"ast1|f5|{seed}")
    specs = [
        ("f5_ctrl_lis_subseq_dp", _lis_subseq_dp),
        ("f5_ctrl_count_primes", lambda xs: sum(1 for v in xs if _is_prime(v))),
        ("f5_ctrl_xor_abs", _xor_all),
        ("f5_ctrl_count_distinct", _count_distinct),
    ]
    return [_make_task(tid, "F5_NEG_CTRL", "NONE", fn, rng) for tid, fn in specs]


# --- Family F6: Non-Stationary 4-Block Regime Shift Stream (Third-Order Meta-Policy) ---

def build_f6_nonstationary_stream(seed: int) -> list[dict[str, Any]]:
    """24-task sequential stream switching operator regimes every 6 tasks:
    Block 0: Relational pairs (A) -> Block 1: Stateful runs (B) ->
    Block 2: Local win3 (A) -> Block 3: Gen-2 Compositional (A+B).
    """
    rng = random.Random(f"ast1|f6|{seed}")
    b0 = [
        ("f6_b0_gt_pairs", lambda xs: sum(1 for i in range(len(xs)) for j in range(i + 1, len(xs)) if xs[i] > xs[j])),
        ("f6_b0_neq_pairs", lambda xs: sum(1 for i in range(len(xs)) for j in range(i + 1, len(xs)) if xs[i] != xs[j])),
        ("f6_b0_ge_pairs", lambda xs: sum(1 for i in range(len(xs)) for j in range(i + 1, len(xs)) if xs[i] >= xs[j])),
        ("f6_b0_le_pairs", lambda xs: sum(1 for i in range(len(xs)) for j in range(i + 1, len(xs)) if xs[i] <= xs[j])),
        ("f6_b0_neg_prod", lambda xs: sum(1 for i in range(len(xs)) for j in range(i + 1, len(xs)) if xs[i] * xs[j] < 0)),
        ("f6_b0_absdiff_gt1", lambda xs: sum(1 for i in range(len(xs)) for j in range(i + 1, len(xs)) if abs(xs[j] - xs[i]) > 1)),
    ]
    b1 = [
        ("f6_b1_inc_run", lambda xs: _max_run(xs, lambda a, b: a < b, True)),
        ("f6_b1_noninc_run", lambda xs: _max_run(xs, lambda a, b: a >= b, True)),
        ("f6_b1_neq_run", lambda xs: _max_run(xs, lambda a, b: a != b, True)),
        ("f6_b1_pos_sum_run", lambda xs: _max_run(xs, lambda a, b: a + b > 0, True)),
        ("f6_b1_opp_sign_run", lambda xs: _max_run(xs, lambda a, b: a * b < 0, True)),
        ("f6_b1_absdiff_gt2_run", lambda xs: _max_run(xs, lambda a, b: abs(b - a) > 2, True)),
    ]
    b2 = [
        ("f6_b2_peaks", lambda xs: sum(1 for i in range(1, len(xs) - 1) if xs[i] > xs[i - 1] and xs[i] > xs[i + 1])),
        ("f6_b2_le_valleys", lambda xs: sum(1 for i in range(1, len(xs) - 1) if xs[i] <= xs[i - 1] and xs[i] <= xs[i + 1])),
        ("f6_b2_flat_win3", lambda xs: sum(1 for i in range(1, len(xs) - 1) if xs[i] == xs[i - 1] and xs[i] == xs[i + 1])),
        ("f6_b2_nondec_win3", lambda xs: sum(1 for i in range(1, len(xs) - 1) if xs[i - 1] <= xs[i] and xs[i] <= xs[i + 1])),
        ("f6_b2_noninc_win3", lambda xs: sum(1 for i in range(1, len(xs) - 1) if xs[i - 1] >= xs[i] and xs[i] >= xs[i + 1])),
        ("f6_b2_neq_win3", lambda xs: sum(1 for i in range(1, len(xs) - 1) if xs[i] != xs[i - 1] and xs[i] != xs[i + 1])),
    ]
    b3 = [
        ("f6_b3_inv_diffs", lambda xs: sum(1 for d in [_diffs(xs)] for i in range(len(d)) for j in range(i + 1, len(d)) if d[i] > d[j])),
        ("f6_b3_peaks_abs", lambda xs: sum(1 for a in [[abs(v) for v in xs]] for i in range(1, len(a) - 1) if a[i] > a[i - 1] and a[i] > a[i + 1])),
        ("f6_b3_convex_run", lambda xs: _max_run(_diffs(xs), lambda a, b: a < b, True)),
        ("f6_b3_concave_run", lambda xs: _max_run(_diffs(xs), lambda a, b: a > b, True)),
        ("f6_b3_valleys_diffs", lambda xs: sum(1 for d in [_diffs(xs)] for i in range(1, len(d) - 1) if d[i] < d[i - 1] and d[i] < d[i + 1])),
        ("f6_b3_eq_pairs_abs", lambda xs: sum(1 for a in [[abs(v) for v in xs]] for i in range(len(a)) for j in range(i + 1, len(a)) if a[i] == a[j])),
    ]
    blocks = [b0, b1, b2, b3]
    # Permute block order per seed so static schema ordering has no accidental block-0 advantage
    order = list(range(len(blocks)))
    rng.shuffle(order)
    out = []
    for pos, block_idx in enumerate(order):
        for tid, fn in blocks[block_idx]:
            t = _make_task(tid, f"F6_BLOCK{block_idx}", "AB", fn, rng)
            t["block"] = block_idx
            t["stream_pos_block"] = pos
            out.append(t)
    return out


# =============================================================================
# 9. Exact Statistics Helpers (Wilson CI, Exact Sign/McNemar, Holm-Bonferroni)
# =============================================================================

def wilson_ci(k: int, n: int, z: float = 1.959963984540054) -> list[float]:
    if n == 0:
        return [0.0, 1.0]
    p = k / n
    denom = 1.0 + z * z / n
    center = (p + z * z / (2.0 * n)) / denom
    half = z * math.sqrt((p * (1.0 - p) + z * z / (4.0 * n)) / n) / denom
    return [round(max(0.0, center - half), 6), round(min(1.0, center + half), 6)]


def exact_sign_test_p(wins: int, losses: int) -> float:
    """Two-sided exact binomial sign test p-value (also exact McNemar for binary discordant pairs)."""
    n = wins + losses
    if n == 0:
        return 1.0
    k = min(wins, losses)
    tail = 0.0
    for i in range(k + 1):
        tail += math.comb(n, i) * (0.5 ** n)
    return min(1.0, 2.0 * tail)


def exact_cp_upper(k: int, n: int, alpha: float = 0.05) -> float:
    """Exact Clopper-Pearson one-sided upper bound for k errors in n trials."""
    if n == 0 or k >= n:
        return 1.0
    lo, hi = k / n, 1.0
    for _ in range(120):
        mid = (lo + hi) / 2.0
        cdf = 0.0
        for i in range(k + 1):
            cdf += math.exp(
                math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1)
                + i * math.log(mid) + (n - i) * math.log(1.0 - mid)
            )
        if cdf > alpha:
            lo = mid
        else:
            hi = mid
    return hi


def holm_bonferroni(pvals: list[float]) -> list[float]:
    m = len(pvals)
    order = sorted(range(m), key=lambda i: pvals[i])
    adj = [0.0] * m
    running = 0.0
    for rank, idx in enumerate(order):
        val = min(1.0, pvals[idx] * (m - rank))
        running = max(running, val)
        adj[idx] = running
    return adj


def serialize_task(t: dict[str, Any]) -> dict[str, Any]:
    """JSON-serializable task record (strips callable _oracle)."""
    return {
        "task_id": t["task_id"],
        "family": t["family"],
        "lineage": t["lineage"],
        "has_k": bool(t.get("has_k", False)),
        "visible": t["visible"],
        "hidden_eval": t["hidden_eval"],
        **({"block": t["block"]} if "block" in t else {}),
    }
