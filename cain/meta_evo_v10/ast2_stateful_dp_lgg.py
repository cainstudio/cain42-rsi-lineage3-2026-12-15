"""RSI-AST-2 — Synthesized Stateful Two-Register Folds, Topological DP Recurrence ASTs,
Plotkin LGG Cross-Type Transfer (1D Sequences -> Weighted DAGs & 2D Grids),
Gen-2 Recursive Compounding, and Triggered Schema-Scoped OOD Probe Certification.

Directly attacks the open boundaries left by RSI-AST-1 (864e0d19b):
  1. Replaces hand-coded reducers (`max_true_run`, `max_prefix_sum`, `lis_length`) with
     two general, elementary, inspectable algorithmic AST kernels:
       - `Scan2`: 2-register stateful transition folds `(init, step0, step1, finish, seq_tx)`
         synthesizing Kadane's max subarray, min subarray, buy-sell stock profit, max drawdown,
         running-max/min leader counts, prefix extrema, and predicate-reset runs from scratch.
       - `DPFold`: generalized topological dynamic-programming recurrences
         `(base, edge_pred, combine, agg, readout, seq_tx)` unifying 1D subsequence DP
         (rescuing `lis_subseq_dp` which failed 0/48 in RSI-AST-1, plus MSIS, path counting),
         Weighted Directed Acyclic Graphs (DAGs), and 2D Integer Grids with ZERO domain-specific
         code in the inventor or schemas.
  2. True template-free Plotkin correlated AST anti-unification (LGG) + bit-exact MDL
     strategic forgetting + fail-closed SHA-256 GovernancePromotionGate across two
     structurally disjoint Gen-1 lineages (Lineage S: Scan2; Lineage D: Topological DP)
     trained EXCLUSIVELY on 1D integer sequences.
  3. Genuine 3-domain cross-type zero-shot transfer: 1D-sequence-invented DP lambda-schemas
     transfer zero-shot to unfamiliar Weighted DAGs (F2) and 2D Integer Grids (F3), verified
     against concrete memorization, wrong-lineage (Scan2) controls, random schemas, and cold search.
  4. Gen-2 higher-order recursive compounding (F4): lifts MDL-pruned Gen-1 schemas over
     depth-<=2 sequence pipelines, competing against 1x & 5x compute flat Gen-0, unpruned bloat,
     random schemas, and wrong-lineage controls.
  5. Triggered Schema-Scoped OOD Probe Certification (F5): fixes RSI-AST-1's 8.3% naive Gen-2
     aliasing residual AND its 12x full-cold probe cost by collecting the version space ONLY
     within matching MDL-pruned schemas and triggering greedy-halving OOD probes ONLY on
     ambiguity (`|V_schema| >= 2`).
  6. Out-of-grammar negative controls + leakage-free f=0 coincident boundary audit (F6).

Standing scientific status (unchanged):
    AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED
"""
from __future__ import annotations

import bisect
import hashlib
import itertools
import json
import math
import random
from dataclasses import dataclass
from typing import Any, Callable

STATUS = "AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"
STUDY_ID = "RSI-AST-2-STATEFUL-DP-LGG-CROSS-DOMAIN"


# =============================================================================
# 1. Honest Operation Ledger & Strict Isolation
# =============================================================================

@dataclass
class OpLedger:
    search_eval_ops: int = 0
    lgg_invention_ops: int = 0
    probe_cert_ops: int = 0
    oracle_queries: int = 0

    @property
    def total_ops(self) -> int:
        return (
            self.search_eval_ops
            + self.lgg_invention_ops
            + self.probe_cert_ops
            + self.oracle_queries
        )

    def snapshot(self) -> dict[str, int]:
        return {
            "search_eval_ops": self.search_eval_ops,
            "lgg_invention_ops": self.lgg_invention_ops,
            "probe_cert_ops": self.probe_cert_ops,
            "oracle_queries": self.oracle_queries,
            "total_ops": self.total_ops,
        }


def strip_hidden(task: dict[str, Any]) -> dict[str, Any]:
    """Strict isolation barrier: solver/inventor/certifier NEVER accesses hidden_eval."""
    return {
        "task_id": task["task_id"],
        "family": task.get("family", ""),
        "lineage": task.get("lineage", ""),
        "domain": task.get("domain", "seq"),
        "visible": list(task["visible"]),
    }


# =============================================================================
# 2. Fail-Closed Governance Promotion Gate (SHA-256 Hash-Chained Receipts)
# =============================================================================

class GovernancePromotionGate:
    """AGENT PROPOSES -> CAIN DECIDES -> MCPGATE ENFORCES -> EVIDENCE REMEMBERS."""

    def __init__(self, max_branching: int = 96, min_fixed_nodes: int = 4, min_mdl_gain: float = 1.0):
        self.max_branching = max_branching
        self.min_fixed_nodes = min_fixed_nodes
        self.min_mdl_gain = min_mdl_gain
        self.prev_hash = "0" * 64
        self.receipts: list[dict[str, Any]] = []

    def evaluate_proposal(self, agent: str, proposal: dict[str, Any]) -> tuple[bool, dict[str, Any]]:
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
        rec_hash = hashlib.sha256(
            json.dumps(body, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
        body["receipt_hash"] = rec_hash
        self.prev_hash = rec_hash
        self.receipts.append(body)
        return (decision == "ALLOW"), body


# =============================================================================
# 3. Elementary Stateful Scan2 & Topological DPFold AST Kernel
# =============================================================================

SEQ_TX_BASE = ("diff", "abs", "neg", "sq", "rev", "psum")
SEQ_TX_DEPTH2 = (
    "diff_diff", "abs_diff", "diff_abs", "sq_diff", "diff_sq",
    "neg_diff", "diff_neg", "rev_diff", "diff_rev", "psum_abs",
    "psum_diff", "diff_psum", "rev_abs", "abs_rev", "rev_sq",
    "sq_rev", "neg_abs", "neg_sq", "rev_neg", "psum_sq",
)
SEQ_TXS_D1 = ("id",) + SEQ_TX_BASE
SEQ_TXS_ALL = ("id",) + SEQ_TX_BASE + SEQ_TX_DEPTH2

# --- Scan2 Elementary Vocabulary ---
SCAN_INITS = ("zero_zero", "first_zero", "first_one")
AGG2_OPS = ("max", "min")
DIFF_DIRS = ("x_minus_s0", "s0_minus_x")
CMP2_OPS = ("gt", "lt", "ge", "le", "eq", "neq")
PRED1_OPS = ("gt0", "lt0", "ge0", "le0", "eq0", "neq0", "even", "odd", "abs_gt2", "abs_le2")
SCAN_FINISH = ("s1", "s0")

# --- DPFold Elementary Vocabulary (Uniform across 1D Sequences, Weighted DAGs, 2D Grids) ---
DP_BASES = ("const1", "val_i")
DP_EDGE_PREDS = (
    "true", "lt", "gt", "le", "ge", "eq", "neq",
    "opp_sign", "same_sign", "absdiff_le2", "absdiff_ge3", "sum_gt0",
)
DP_COMBINES = ("dp_plus1", "dp_plus_v", "dp_only")
DP_AGGS = ("max_or_base", "min_or_base", "max_ext", "min_ext", "sum_plus_base")
DP_READOUTS = ("max", "min", "sum", "last")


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
    if op == "psum":
        out, s = [], 0
        for v in xs:
            s += v
            out.append(s)
        return out
    if "_" in op:
        outer, inner = op.split("_", 1)
        return apply_seq_tx(outer, apply_seq_tx(inner, xs))
    raise ValueError(f"Unknown seq_tx: {op}")


def _eval_pred1(op: str, x: int) -> bool:
    if op == "gt0":
        return x > 0
    if op == "lt0":
        return x < 0
    if op == "ge0":
        return x >= 0
    if op == "le0":
        return x <= 0
    if op == "eq0":
        return x == 0
    if op == "neq0":
        return x != 0
    if op == "even":
        return (x % 2) == 0
    if op == "odd":
        return (x % 2) != 0
    if op == "abs_gt2":
        return abs(x) > 2
    if op == "abs_le2":
        return abs(x) <= 2
    raise ValueError(op)


def _eval_cmp2(op: str, a: int, b: int) -> bool:
    if op == "gt":
        return a > b
    if op == "lt":
        return a < b
    if op == "ge":
        return a >= b
    if op == "le":
        return a <= b
    if op == "eq":
        return a == b
    if op == "neq":
        return a != b
    raise ValueError(op)


def _eval_edge_pred(op: str, u_val: int, v_val: int) -> bool:
    if op == "true":
        return True
    if op == "lt":
        return u_val < v_val
    if op == "gt":
        return u_val > v_val
    if op == "le":
        return u_val <= v_val
    if op == "ge":
        return u_val >= v_val
    if op == "eq":
        return u_val == v_val
    if op == "neq":
        return u_val != v_val
    if op == "opp_sign":
        return u_val * v_val < 0
    if op == "same_sign":
        return u_val * v_val > 0
    if op == "absdiff_le2":
        return abs(v_val - u_val) <= 2
    if op == "absdiff_ge3":
        return abs(v_val - u_val) >= 3
    if op == "sum_gt0":
        return (u_val + v_val) > 0
    raise ValueError(op)


def eval_scan2_ast(ast: tuple, inp: Any) -> int:
    """Execute a 2-register stateful fold AST on a 1D sequence."""
    if not isinstance(inp, (list, tuple)):
        raise TypeError("scan2 expects 1D sequence")
    _, init_spec, step0, step1, finish_op, seq_tx = ast
    seq = apply_seq_tx(seq_tx, list(inp))
    if not seq:
        return 0
    if init_spec == "zero_zero":
        s0, s1 = 0, 0
        it = seq
    elif init_spec == "first_zero":
        s0, s1 = seq[0], 0
        it = seq[1:]
    elif init_spec == "first_one":
        s0, s1 = seq[0], 1
        it = seq[1:]
    else:
        raise ValueError(init_spec)

    t0 = step0[0]
    t1 = step1[0]
    for x in it:
        s0_old = s0
        if t0 == "s0_add":
            s0 = s0 + x
        elif t0 == "s0_clamp_add":
            s0 = max(0, s0 + x) if step0[1] == "max" else min(0, s0 + x)
        elif t0 == "s0_agg_x":
            s0 = max(s0, x) if step0[1] == "max" else min(s0, x)
        elif t0 == "s0_reset_inc":
            s0 = (s0 + 1) if _eval_pred1(step0[1], x) else 0
        else:
            raise ValueError(t0)

        if t1 == "s1_agg_s0":
            s1 = max(s1, s0) if step1[1] == "max" else min(s1, s0)
        elif t1 == "s1_agg_diff":
            d = (x - s0) if step1[2] == "x_minus_s0" else (s0 - x)
            s1 = max(s1, d) if step1[1] == "max" else min(s1, d)
        elif t1 == "s1_cnt_cmp":
            if _eval_cmp2(step1[1], x, s0_old):
                s1 += 1
        else:
            raise ValueError(t1)

    return s1 if finish_op == "s1" else s0


def to_topological_dag(inp: Any, seq_tx: str = "id") -> tuple[list[int], list[list[int]]]:
    """Uniform topological DAG adapter across 3 structurally distinct data types:
      - 1D sequence `[x0, x1, ...]`  -> complete transitive order DAG `j < i`
      - Weighted DAG `{"kind": "dag", "vals": [...], "preds": [[...], ...]}`
      - 2D Grid `{"kind": "grid", "rows": [[...], ...]}` -> monotone right/down DAG
    """
    if isinstance(inp, dict):
        kind = inp.get("kind")
        if kind == "dag":
            if seq_tx != "id":
                raise ValueError("seq_tx != id unsupported on DAG")
            return list(inp["vals"]), [list(p) for p in inp["preds"]]
        if kind == "grid":
            if seq_tx != "id":
                raise ValueError("seq_tx != id unsupported on Grid")
            rows = inp["rows"]
            r_n = len(rows)
            c_n = len(rows[0]) if r_n else 0
            vals = []
            preds = []
            for r in range(r_n):
                for c in range(c_n):
                    vals.append(rows[r][c])
                    pr = []
                    if r > 0:
                        pr.append((r - 1) * c_n + c)
                    if c > 0:
                        pr.append(r * c_n + (c - 1))
                    preds.append(pr)
            return vals, preds
        raise ValueError(f"Unknown structured input kind: {kind}")
    seq = apply_seq_tx(seq_tx, list(inp))
    preds = [list(range(i)) for i in range(len(seq))]
    return seq, preds


def eval_dp_fold_ast(ast: tuple, inp: Any) -> int:
    """Execute a generalized topological DP recurrence AST uniformly on seq / DAG / 2D grid."""
    _, base_op, edge_pred, combine_op, agg_op, readout_op, seq_tx = ast
    vals, preds_of = to_topological_dag(inp, seq_tx)
    if not vals:
        return 0
    dp: list[int] = []
    for i, vi in enumerate(vals):
        b = 1 if base_op == "const1" else vi
        cands: list[int] = []
        for j in preds_of[i]:
            if _eval_edge_pred(edge_pred, vals[j], vi):
                if combine_op == "dp_plus1":
                    cands.append(dp[j] + 1)
                elif combine_op == "dp_plus_v":
                    cands.append(dp[j] + vi)
                elif combine_op == "dp_only":
                    cands.append(dp[j])
                else:
                    raise ValueError(combine_op)
        if not cands:
            dp.append(b)
        elif agg_op == "max_or_base":
            m = max(cands)
            dp.append(m if m > b else b)
        elif agg_op == "min_or_base":
            m = min(cands)
            dp.append(m if m < b else b)
        elif agg_op == "max_ext":
            dp.append(max(cands))
        elif agg_op == "min_ext":
            dp.append(min(cands))
        elif agg_op == "sum_plus_base":
            dp.append(b + sum(cands))
        else:
            raise ValueError(agg_op)

    if readout_op == "max":
        return max(dp)
    if readout_op == "min":
        return min(dp)
    if readout_op == "sum":
        return sum(dp)
    if readout_op == "last":
        return dp[-1]
    raise ValueError(readout_op)


def eval_ast(ast: tuple, inp: Any) -> int:
    tag = ast[0]
    if tag == "scan2":
        return eval_scan2_ast(ast, inp)
    if tag == "dp_fold":
        return eval_dp_fold_ast(ast, inp)
    raise ValueError(f"Unknown AST tag: {tag}")


def ast_size(node: Any) -> int:
    if not isinstance(node, tuple):
        return 1
    if node[0] == "hole":
        return 1
    return 1 + sum(ast_size(c) for c in node[1:])


def ast_fixed_nodes(node: Any) -> int:
    if not isinstance(node, tuple):
        return 1
    if node[0] == "hole":
        return 0
    return 1 + sum(ast_fixed_nodes(c) for c in node[1:])


def ast_to_json(node: Any) -> Any:
    return [ast_to_json(x) for x in node] if isinstance(node, tuple) else node


def ast_from_json(obj: Any) -> Any:
    return tuple(ast_from_json(x) for x in obj) if isinstance(obj, list) else obj


# =============================================================================
# 4. Elementary Typed Component Pools for Scan2 & DPFold
# =============================================================================

def build_step0_pool() -> list[tuple]:
    out: list[tuple] = [("s0_add",)]
    for a in AGG2_OPS:
        out.append(("s0_clamp_add", a))
        out.append(("s0_agg_x", a))
    for p in PRED1_OPS:
        out.append(("s0_reset_inc", p))
    return out


def build_step1_pool() -> list[tuple]:
    out: list[tuple] = []
    for a in AGG2_OPS:
        out.append(("s1_agg_s0", a))
    for a in AGG2_OPS:
        for d in DIFF_DIRS:
            out.append(("s1_agg_diff", a, d))
    for c in CMP2_OPS:
        out.append(("s1_cnt_cmp", c))
    return out


STEP0_POOL = build_step0_pool()
STEP1_POOL = build_step1_pool()


def iter_all_scan2_asts(seq_txs: tuple[str, ...]) -> list[tuple]:
    out = []
    for tx in seq_txs:
        for init_s in SCAN_INITS:
            for s0 in STEP0_POOL:
                for s1 in STEP1_POOL:
                    # Finish is almost always s1; include s0 only when s1 is redundant
                    out.append(("scan2", init_s, s0, s1, "s1", tx))
    return out


def iter_all_dp_asts(seq_txs: tuple[str, ...]) -> list[tuple]:
    out = []
    for tx in seq_txs:
        for base in DP_BASES:
            for comb in DP_COMBINES:
                for agg in DP_AGGS:
                    for ro in DP_READOUTS:
                        for ep in DP_EDGE_PREDS:
                            out.append(("dp_fold", base, ep, comb, agg, ro, tx))
    return out


# =============================================================================
# 5. Template-Free Plotkin AST Anti-Unification (LGG) & MDL Strategic Forgetting
# =============================================================================

def slot_domain(htype: str) -> list[Any]:
    if htype == "scan_init":
        return list(SCAN_INITS)
    if htype == "agg2":
        return list(AGG2_OPS)
    if htype == "diff_dir":
        return list(DIFF_DIRS)
    if htype == "cmp2":
        return list(CMP2_OPS)
    if htype == "pred1":
        return list(PRED1_OPS)
    if htype == "step0":
        return list(STEP0_POOL)
    if htype == "step1":
        return list(STEP1_POOL)
    if htype == "scan_finish":
        return list(SCAN_FINISH)
    if htype == "dp_base":
        return list(DP_BASES)
    if htype == "dp_edge_pred":
        return list(DP_EDGE_PREDS)
    if htype == "dp_combine":
        return list(DP_COMBINES)
    if htype == "dp_agg":
        return list(DP_AGGS)
    if htype == "dp_readout":
        return list(DP_READOUTS)
    if htype == "seq_tx":
        return list(SEQ_TXS_D1)
    return []


def plotkin_lgg(ast1: tuple, ast2: tuple, ledger: OpLedger) -> tuple[Any, dict[str, str]]:
    """Exact Plotkin Least General Generalization (correlated AST anti-unification).

    Works uniformly over BOTH `scan2` and `dp_fold` ASTs with ZERO hardcoded templates.
    Shared substitution keys `(a, b, ctx)` automatically discover correlated holes
    (e.g. `s0_clamp_add(?h0)` + `s1_agg_s0(?h0)` sharing the SAME `agg2` hole!).
    """
    subst: dict[tuple[Any, Any, str], tuple[str, str]] = {}
    hole_types: dict[str, str] = {}

    def _has_hole(node: Any) -> bool:
        if isinstance(node, tuple):
            if node and node[0] == "hole":
                return True
            return any(_has_hole(c) for c in node[1:])
        return False

    def make_hole(a: Any, b: Any, ctx: str) -> tuple:
        key = (a, b, ctx)
        if key in subst:
            hid, ht = subst[key]
            return ("hole", hid, ht)
        hid = f"h{len(subst)}"
        subst[key] = (hid, ctx)
        hole_types[hid] = ctx
        return ("hole", hid, ctx)

    def rec(a: Any, b: Any, ctx: str) -> Any:
        ledger.lgg_invention_ops += 1
        if a == b and not _has_hole(a):
            return a
        if (isinstance(a, tuple) and a[0] == "hole") or (isinstance(b, tuple) and b[0] == "hole"):
            return make_hole(a, b, ctx)
        if isinstance(a, tuple) and isinstance(b, tuple) and a[0] == b[0] and len(a) == len(b):
            tag = a[0]
            if tag == "scan2":
                return (
                    "scan2",
                    rec(a[1], b[1], "scan_init"),
                    rec(a[2], b[2], "step0"),
                    rec(a[3], b[3], "step1"),
                    rec(a[4], b[4], "scan_finish"),
                    rec(a[5], b[5], "seq_tx"),
                )
            if tag == "dp_fold":
                return (
                    "dp_fold",
                    rec(a[1], b[1], "dp_base"),
                    rec(a[2], b[2], "dp_edge_pred"),
                    rec(a[3], b[3], "dp_combine"),
                    rec(a[4], b[4], "dp_agg"),
                    rec(a[5], b[5], "dp_readout"),
                    rec(a[6], b[6], "seq_tx"),
                )
            if tag in ("s0_clamp_add", "s0_agg_x", "s1_agg_s0"):
                return (tag, rec(a[1], b[1], "agg2"))
            if tag == "s0_reset_inc":
                return (tag, rec(a[1], b[1], "pred1"))
            if tag == "s1_agg_diff":
                return (tag, rec(a[1], b[1], "agg2"), rec(a[2], b[2], "diff_dir"))
            if tag == "s1_cnt_cmp":
                return (tag, rec(a[1], b[1], "cmp2"))
            return make_hole(a, b, ctx)
        return make_hole(a, b, ctx)

    return rec(ast1, ast2, "root"), hole_types


def canonicalize_schema(template: Any) -> tuple[Any, dict[str, str]]:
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
            return tuple(rec(c) for c in node)
        return node

    return rec(template), htypes


def schema_branching_factor(hole_types: dict[str, str]) -> int:
    bf = 1
    for ht in hole_types.values():
        d = len(slot_domain(ht))
        if d == 0:
            return 10**9
        bf *= d
    return bf


def instantiate_schema(template: Any, assign: dict[str, Any]) -> Any:
    if isinstance(template, tuple):
        if template[0] == "hole":
            return assign[template[1]]
        return tuple(instantiate_schema(c, assign) for c in template)
    return template


def schema_matches_ast(template: Any, ast: Any, bindings: dict[str, Any] | None = None) -> bool:
    if bindings is None:
        bindings = {}
    if isinstance(template, tuple) and template[0] == "hole":
        hid, ht = template[1], template[2]
        if hid in bindings:
            return bindings[hid] == ast
        if ast not in slot_domain(ht):
            return False
        bindings[hid] = ast
        return True
    if isinstance(template, tuple) and isinstance(ast, tuple):
        if len(template) != len(ast) or template[0] != ast[0]:
            return False
        return all(schema_matches_ast(t, a, bindings) for t, a in zip(template[1:], ast[1:]))
    return template == ast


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
    """Autonomously invent higher-order lambda-schemas via Plotkin LGG + bit-exact MDL pruning."""
    unique_asts = list(dict.fromkeys(asts))
    raw_by_tmpl: dict[tuple, dict[str, str]] = {}

    pool = list(unique_asts)
    for _round in range(2):
        added = []
        for a, b in itertools.combinations(pool, 2):
            tmpl, htypes = plotkin_lgg(a, b, ledger)
            if not isinstance(tmpl, tuple) or tmpl[0] not in ("scan2", "dp_fold"):
                continue
            if not htypes:
                continue
            tmpl, htypes = canonicalize_schema(tmpl)
            if tmpl not in raw_by_tmpl:
                raw_by_tmpl[tmpl] = htypes
                added.append(tmpl)
        if not added:
            break
        pool = (unique_asts + added)[:24]

    raw_schemas: list[InventedSchema] = []
    bits_per_node = 3.0
    for idx, (tmpl, htypes) in enumerate(sorted(raw_by_tmpl.items(), key=lambda kv: str(kv[0]))):
        ledger.lgg_invention_ops += 1
        bf = schema_branching_factor(htypes)
        fn = ast_fixed_nodes(tmpl)
        support = 0
        for a in unique_asts:
            ledger.lgg_invention_ops += 1
            if schema_matches_ast(tmpl, a):
                support += 1
        cost_bits = math.log2(max(2, bf))
        mdl_gain = support * max(0.0, bits_per_node * (fn - 1)) - (bits_per_node * fn + 0.5 * cost_bits)
        utility = (max(0.0, mdl_gain) * support) / (1.0 + cost_bits)
        raw_schemas.append(
            InventedSchema(
                schema_id=f"LGG_{lineage}_{idx:02d}",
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
        return [s for s in raw_schemas if s.branching_factor <= 5000], raw_schemas

    ranked = sorted(
        raw_schemas,
        key=lambda s: (-s.utility, s.branching_factor, -s.fixed_nodes, s.schema_id),
    )
    # First evaluate all candidates through the fail-closed governance gate
    eligible: list[InventedSchema] = []
    for s in ranked:
        prop = {
            "kind": "LGG_SCHEMA",
            "proposal_id": s.schema_id,
            "branching_factor": s.branching_factor,
            "fixed_nodes": s.fixed_nodes,
            "mdl_gain": s.mdl_gain,
            "support": s.support,
        }
        if gate is not None:
            ok, _ = gate.evaluate_proposal("PlotkinLGGInventor", prop)
            if not ok:
                continue
        elif s.branching_factor > max_branching or s.fixed_nodes < 4 or s.mdl_gain < 1.0 or s.support < 2:
            continue
        eligible.append(s)

    # Greedy coverage-first MDL selection (prevents redundant specializations from crowding
    # out uncovered training AST classes under a fixed `max_schemas` cap).
    retained: list[InventedSchema] = []
    covered: set[int] = set()
    cov_map = {
        s.schema_id: {i for i, a in enumerate(unique_asts) if schema_matches_ast(s.template, a)}
        for s in eligible
    }
    remaining = list(eligible)
    while remaining and len(retained) < max_schemas:
        # Prefer schemas that cover >= 1 currently uncovered AST; tie-break by MDL utility
        best = max(
            remaining,
            key=lambda s: (len(cov_map[s.schema_id] - covered) > 0, s.utility, -s.branching_factor),
        )
        retained.append(best)
        covered |= cov_map[best.schema_id]
        remaining.remove(best)

    return retained, raw_schemas


def lift_schema_for_gen2(
    schema: InventedSchema,
    tx_pool: tuple[str, ...] = SEQ_TX_BASE + SEQ_TX_DEPTH2,
) -> list[InventedSchema]:
    """Compose a Gen-1 invented Scan2 or DPFold lambda-schema over sequence transforms."""
    tmpl = schema.template
    if not isinstance(tmpl, tuple):
        return []
    if tmpl[0] == "scan2" and tmpl[5] == "id":
        pos = 5
    elif tmpl[0] == "dp_fold" and tmpl[6] == "id":
        pos = 6
    else:
        return []
    out = []
    for tx in tx_pool:
        if tx == "id":
            continue
        new_tmpl = tmpl[:pos] + (tx,)
        out.append(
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
    return out


# =============================================================================
# 6. Structural OOD Anti-Aliasing Probe Bank & Triggered Schema-Scoped Certifier
# =============================================================================

# Strictly bounded to length <= 8 and |v| <= 12 so f=0 coincident controls (len > 12)
# are 100% disjoint from BOTH visible inputs AND all structural probes!
STRUCTURAL_PROBES_SEQ: list[list[int]] = [
    [-7, 3, -2, 8, -5, 4, -1],
    [-9, -4, -1, 0, 2, 6, 11],
    [10, 7, 3, 0, -3, -8, -11],
    [3, 3, -3, -3, 0, 0, 5],
    [-5, -5, -5, -5, -5],
    [2, -10, 4, -1, 9, -6, 3, 3],
    [1, 4, 2, 8, 3, 9, 1, 7],
    [-2, -8, -1, -9, -3, -7],
    [6, -4, 5, -3, 7, -8, 2],
    [0, 5, -5, 5, -5, 5, 0],
]


def _distinct_tokens(node: Any) -> int:
    toks: set[Any] = set()
    def walk(n: Any) -> None:
        if isinstance(n, tuple):
            toks.add(n[0])
            for c in n[1:]:
                walk(c)
        else:
            toks.add(n)
    walk(node)
    return len(toks)


def certify_with_structural_probes(
    candidates: list[tuple],
    oracle: Callable[[Any], int],
    ledger: OpLedger,
    probes: list[Any] | None = None,
    max_queries: int = 4,
) -> tuple[tuple | None, int]:
    """Greedy minimax-halving OOD structural probe certifier.

    Spends 0 queries if len(candidates) <= 1 or all candidates agree on every probe.
    """
    if not candidates:
        return None, 0
    if len(candidates) == 1:
        return candidates[0], 0

    probe_bank = probes if probes is not None else STRUCTURAL_PROBES_SEQ
    alive = list(candidates)
    used: set[int] = set()
    queries = 0

    while len(alive) > 1 and queries < max_queries:
        best_idx = -1
        best_score = -1
        best_groups: dict[int | None, list[tuple]] = {}
        for pidx, pr in enumerate(probe_bank):
            if pidx in used:
                continue
            groups: dict[int | None, list[tuple]] = {}
            for ast in alive:
                ledger.probe_cert_ops += 1
                try:
                    val = eval_ast(ast, pr)
                except Exception:
                    val = None
                groups.setdefault(val, []).append(ast)
            if len(groups) <= 1:
                continue
            worst = max(len(g) for g in groups.values())
            score = len(alive) - worst
            if score > best_score:
                best_score = score
                best_idx = pidx
                best_groups = groups
        if best_idx < 0:
            break
        used.add(best_idx)
        ledger.oracle_queries += 1
        queries += 1
        true_y = oracle(probe_bank[best_idx])
        alive = best_groups.get(true_y, [])
        if not alive:
            return None, queries

    if not alive:
        return None, queries
    alive.sort(key=lambda a: (ast_size(a), _distinct_tokens(a)))
    return alive[0], queries


# =============================================================================
# 7. Solvers: Cold Flat, Concrete Lib, Schema-Guided (Naive / Triggered OOD / Full OOD)
# =============================================================================

def _check_ast_visible(ast: tuple, visible: list[tuple[Any, int]], ledger: OpLedger) -> bool:
    for x, y in visible:
        ledger.search_eval_ops += 1
        try:
            if eval_ast(ast, x) != y:
                return False
        except Exception:
            return False
    return True


def _iter_schema_instances(schema: InventedSchema):
    hids = sorted(schema.hole_types.keys())
    doms = [slot_domain(schema.hole_types[h]) for h in hids]
    for vals in itertools.product(*doms):
        yield instantiate_schema(schema.template, dict(zip(hids, vals)))


def solve_with_concrete_lib(
    task: dict[str, Any],
    concrete_asts: list[tuple],
    ledger: OpLedger,
    op_budget: int,
) -> dict[str, Any]:
    t = strip_hidden(task)
    vis = t["visible"]
    start_ops = ledger.total_ops
    chosen = None
    for ast in concrete_asts:
        if (ledger.total_ops - start_ops) >= op_budget:
            break
        if t["domain"] != "seq" and ast[0] != "dp_fold":
            continue
        if _check_ast_visible(ast, vis, ledger):
            chosen = ast
            break
    return {
        "ast": chosen,
        "ops": ledger.total_ops - start_ops,
        "queries": 0,
        "n_visible_matches": 1 if chosen else 0,
        "source": "concrete_lib" if chosen else "none",
    }


def solve_cold_flat(
    task: dict[str, Any],
    ledger: OpLedger,
    op_budget: int,
    allow_seq_txs: tuple[str, ...] = ("id",),
    allow_kinds: tuple[str, ...] = ("scan2", "dp_fold"),
    certify_mode: str = "naive",
    oracle: Callable[[Any], int] | None = None,
    rng: random.Random | None = None,
    shuffle_candidates: bool = False,
) -> dict[str, Any]:
    t = strip_hidden(task)
    vis = t["visible"]
    dom = t["domain"]
    start_ops = ledger.total_ops
    max_matches = 1 if certify_mode == "naive" else 64

    cands: list[tuple] = []
    if dom == "seq":
        if "scan2" in allow_kinds:
            cands.extend(iter_all_scan2_asts(allow_seq_txs))
        if "dp_fold" in allow_kinds:
            cands.extend(iter_all_dp_asts(allow_seq_txs))
    else:
        # Structured DAG or 2D Grid: only topological DP applies (tx == "id")
        if "dp_fold" in allow_kinds:
            cands.extend(iter_all_dp_asts(("id",)))

    if shuffle_candidates and rng is not None:
        rng.shuffle(cands)

    matches: list[tuple] = []
    for ast in cands:
        if (ledger.total_ops - start_ops) >= op_budget or len(matches) >= max_matches:
            break
        if _check_ast_visible(ast, vis, ledger):
            matches.append(ast)

    chosen = None
    q_used = 0
    if matches:
        if certify_mode == "ood_probe" and oracle is not None and len(matches) > 1:
            chosen, q_used = certify_with_structural_probes(matches, oracle, ledger)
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
    certify_mode: str = "naive",
    oracle: Callable[[Any], int] | None = None,
    fallback_cold: bool = False,
    fallback_seq_txs: tuple[str, ...] = ("id",),
) -> dict[str, Any]:
    """Schema-guided synthesizer supporting three explicit certification modes:
      - `naive`: accept first visible match (0 queries).
      - `triggered_schema_ood`: collect ALL visible matches ONLY across the schema list
        (zero full cold enumeration!), then trigger greedy-halving OOD probes ONLY when
        `|matches| >= 2` (0 queries when unambiguous!).
      - `full_cold_ood`: collect schema + full cold version space before probing (RSI-AST-1 style).
    """
    t = strip_hidden(task)
    vis = t["visible"]
    dom = t["domain"]
    start_ops = ledger.total_ops
    max_matches = 1 if certify_mode == "naive" else 48
    matches: list[tuple] = []
    seen: set[tuple] = set()
    win_sid: str | None = None

    for sch in schemas:
        if (ledger.total_ops - start_ops) >= op_budget or len(matches) >= max_matches:
            break
        if dom != "seq" and sch.template[0] != "dp_fold":
            continue
        # For triggered_schema_ood: once we have matched inside a schema, also finish scanning
        # the remaining schemas of the same AST kind (and same seq_tx if lifted) so aliases
        # within the schema family are caught WITHOUT scanning unrelated transforms!
        if certify_mode == "triggered_schema_ood" and matches:
            first_match = matches[0]
            first_tx = first_match[5] if first_match[0] == "scan2" else first_match[6]
            sch_tx = sch.template[5] if sch.template[0] == "scan2" else sch.template[6]
            if sch_tx != first_tx:
                continue

        for ast in _iter_schema_instances(sch):
            if (ledger.total_ops - start_ops) >= op_budget or len(matches) >= max_matches:
                break
            if ast in seen:
                continue
            if _check_ast_visible(ast, vis, ledger):
                seen.add(ast)
                matches.append(ast)
                if win_sid is None:
                    win_sid = sch.schema_id
                if len(matches) >= max_matches:
                    break

    if certify_mode == "full_cold_ood" and len(matches) < max_matches:
        rem = op_budget - (ledger.total_ops - start_ops)
        if rem > 0:
            fb_all = solve_cold_flat(
                task, ledger, rem, allow_seq_txs=fallback_seq_txs, certify_mode="ood_probe", oracle=None
            )
            for a in fb_all.get("all_matches", []):
                if a not in seen:
                    seen.add(a)
                    matches.append(a)
                    if len(matches) >= max_matches:
                        break

    chosen = None
    q_used = 0
    src = "none"
    if matches:
        if certify_mode in ("triggered_schema_ood", "full_cold_ood") and oracle is not None and len(matches) > 1:
            chosen, q_used = certify_with_structural_probes(matches, oracle, ledger)
        else:
            chosen = matches[0]
        if chosen is not None:
            src = f"schema:{win_sid}" if win_sid else "cold_flat"

    if chosen is None and fallback_cold and certify_mode != "full_cold_ood":
        rem = op_budget - (ledger.total_ops - start_ops)
        if rem > 0:
            fb = solve_cold_flat(
                task, ledger, rem, allow_seq_txs=fallback_seq_txs,
                certify_mode="ood_probe" if certify_mode == "triggered_schema_ood" else "naive",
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
        "winning_schema_id": win_sid,
    }


def make_random_schemas(
    n_schemas: int,
    rng: random.Random,
    tx_pool: tuple[str, ...] = ("id",),
    kinds: tuple[str, ...] = ("scan2", "dp_fold"),
) -> list[InventedSchema]:
    out = []
    for i in range(n_schemas):
        tx = rng.choice(tx_pool)
        kind = rng.choice(kinds)
        if kind == "scan2":
            init_s = rng.choice(SCAN_INITS)
            if rng.random() < 0.5:
                tmpl = ("scan2", init_s, ("s0_reset_inc", ("hole", "h0", "pred1")), ("s1_agg_s0", rng.choice(AGG2_OPS)), "s1", tx)
                ht = {"h0": "pred1"}
            else:
                tmpl = ("scan2", init_s, ("s0_agg_x", ("hole", "h0", "agg2")), ("s1_cnt_cmp", ("hole", "h1", "cmp2")), "s1", tx)
                ht = {"h0": "agg2", "h1": "cmp2"}
        else:
            tmpl = (
                "dp_fold",
                rng.choice(DP_BASES),
                ("hole", "h0", "dp_edge_pred"),
                rng.choice(DP_COMBINES),
                rng.choice(DP_AGGS),
                rng.choice(DP_READOUTS),
                tx,
            )
            ht = {"h0": "dp_edge_pred"}
        out.append(
            InventedSchema(
                schema_id=f"RAND_{i:02d}",
                template=tmpl,
                hole_types=ht,
                support=0,
                fixed_nodes=ast_fixed_nodes(tmpl),
                branching_factor=schema_branching_factor(ht),
                mdl_gain=0.0,
                utility=0.0,
                lineage="RANDOM",
            )
        )
    return out


# =============================================================================
# 8. Ground-Truth Algorithmic Reference Functions & 3-Domain Task Generators
# =============================================================================

def _kadane_max(xs: list[int]) -> int:
    cur = best = 0
    for x in xs:
        cur = max(0, cur + x)
        best = max(best, cur)
    return best


def _kadane_min(xs: list[int]) -> int:
    cur = best = 0
    for x in xs:
        cur = min(0, cur + x)
        best = min(best, cur)
    return best


def _max_prefix(xs: list[int]) -> int:
    s = best = 0
    for x in xs:
        s += x
        best = max(best, s)
    return best


def _min_prefix(xs: list[int]) -> int:
    s = best = 0
    for x in xs:
        s += x
        best = min(best, s)
    return best


def _stock_profit(xs: list[int]) -> int:
    if not xs:
        return 0
    lo, best = xs[0], 0
    for x in xs[1:]:
        lo = min(lo, x)
        best = max(best, x - lo)
    return best


def _max_drawdown(xs: list[int]) -> int:
    if not xs:
        return 0
    hi, best = xs[0], 0
    for x in xs[1:]:
        hi = max(hi, x)
        best = max(best, hi - x)
    return best


def _leaders(xs: list[int], mode: str) -> int:
    if not xs:
        return 0
    cur, cnt = xs[0], 1
    for x in xs[1:]:
        if mode == "gt" and x > cur:
            cnt += 1
        elif mode == "lt" and x < cur:
            cnt += 1
        cur = max(cur, x) if mode == "gt" else min(cur, x)
    return cnt


def _longest_pred_run(xs: list[int], pred: Callable[[int], bool]) -> int:
    cur = best = 0
    for x in xs:
        if pred(x):
            cur += 1
            best = max(best, cur)
        else:
            cur = 0
    return best


def _dp_ref(
    inp: Any,
    base: str,
    pred: Callable[[int, int], bool],
    comb: str,
    agg: str,
    readout: str,
    seq_tx: str = "id",
) -> int:
    vals, preds_of = to_topological_dag(inp, seq_tx)
    if not vals:
        return 0
    dp: list[int] = []
    for i, vi in enumerate(vals):
        b = 1 if base == "const1" else vi
        cands = []
        for j in preds_of[i]:
            if pred(vals[j], vi):
                cands.append(dp[j] + 1 if comb == "dp_plus1" else (dp[j] + vi if comb == "dp_plus_v" else dp[j]))
        if not cands:
            dp.append(b)
        elif agg == "max_or_base":
            dp.append(max(b, max(cands)))
        elif agg == "min_or_base":
            dp.append(min(b, min(cands)))
        elif agg == "max_ext":
            dp.append(max(cands))
        elif agg == "min_ext":
            dp.append(min(cands))
        elif agg == "sum_plus_base":
            dp.append(b + sum(cands))
    if readout == "max":
        return max(dp)
    if readout == "min":
        return min(dp)
    if readout == "sum":
        return sum(dp)
    return dp[-1]


def _gen_seq(rng: random.Random, lo_l: int, hi_l: int, lo_v: int, hi_v: int) -> list[int]:
    return [rng.randint(lo_v, hi_v) for _ in range(rng.randint(lo_l, hi_l))]


def _gen_dag(rng: random.Random, lo_n: int, hi_n: int, lo_v: int, hi_v: int, p_edge: float = 0.42) -> dict[str, Any]:
    n = rng.randint(lo_n, hi_n)
    vals = [rng.randint(lo_v, hi_v) for _ in range(n)]
    preds = []
    for i in range(n):
        pr = [j for j in range(i) if rng.random() < p_edge]
        if i > 0 and not pr and rng.random() < 0.7:
            pr.append(rng.randint(0, i - 1))
        preds.append(pr)
    return {"kind": "dag", "vals": vals, "preds": preds}


def _gen_grid(rng: random.Random, lo_r: int, hi_r: int, lo_v: int, hi_v: int) -> dict[str, Any]:
    r = rng.randint(lo_r, hi_r)
    c = rng.randint(lo_r, hi_r)
    return {"kind": "grid", "rows": [[rng.randint(lo_v, hi_v) for _ in range(c)] for _ in range(r)]}


def _make_seq_task(
    tid: str, family: str, lineage: str, fn: Callable[[Any], int], rng: random.Random,
    vis_gen: Callable[[random.Random], list[int]] | None = None,
    n_vis: int = 8, n_hid: int = 16,
) -> dict[str, Any]:
    if vis_gen is None:
        vis_gen = lambda r: _gen_seq(r, 6, 9, -7, 7)
    vis_in = [vis_gen(rng) for _ in range(n_vis)]
    # OOD shifted hidden evaluation: longer sequences (10..15) + wider values (-20..20) + edge cases
    hid_in = [_gen_seq(rng, 10, 15, -20, 20) for _ in range(n_hid - 4)]
    hid_in.extend([
        [-9, -5, -2, 0, 3, 7, 12, 16, 18, 20],
        [15, 11, 7, 3, -1, -5, -9, -14, -18, -20],
        [4, 4, -4, -4, 0, 0, 4, -4, 4, 0],
        [-3, 9, -3, 9, -3, 9, -3, 9, -3, 9],
    ])
    return {
        "task_id": tid, "family": family, "lineage": lineage, "domain": "seq",
        "visible": [(x, int(fn(x))) for x in vis_in],
        "hidden_eval": [(x, int(fn(x))) for x in hid_in],
        "_oracle": fn,
    }


def verify_ast_on_hidden(ast: tuple | None, task: dict[str, Any]) -> tuple[bool, bool]:
    if ast is None:
        return False, False
    for x, y in task["hidden_eval"]:
        try:
            if eval_ast(ast, x) != y:
                return False, True
        except Exception:
            return False, True
    return True, False


# --- Gen-1 Lineage S (1D Sequences ONLY: Stateful Scan2) ---

def build_g1_train_lineage_s(seed: int) -> list[dict[str, Any]]:
    rng = random.Random(f"ast2|g1S|{seed}")
    specs = [
        ("g1S_kadane_max", _kadane_max),
        ("g1S_kadane_min", _kadane_min),
        ("g1S_stock_profit", _stock_profit),
        ("g1S_max_drawdown", _max_drawdown),
        ("g1S_max_leaders", lambda xs: _leaders(xs, "gt")),
        ("g1S_min_lows", lambda xs: _leaders(xs, "lt")),
        ("g1S_longest_pos_run", lambda xs: _longest_pred_run(xs, lambda x: x > 0)),
        ("g1S_longest_neg_run", lambda xs: _longest_pred_run(xs, lambda x: x < 0)),
    ]
    return [_make_seq_task(tid, "G1_TRAIN", "S", fn, rng) for tid, fn in specs]


# --- Gen-1 Lineage D (1D Sequences ONLY: Topological DP — LIS, MSIS, DAGs, Grids HELD OUT!) ---

def build_g1_train_lineage_d(seed: int) -> list[dict[str, Any]]:
    rng = random.Random(f"ast2|g1D|{seed}")
    specs = [
        ("g1D_lds_len", lambda xs: _dp_ref(xs, "const1", lambda a, b: a > b, "dp_plus1", "max_or_base", "max")),
        ("g1D_lnds_len", lambda xs: _dp_ref(xs, "const1", lambda a, b: a <= b, "dp_plus1", "max_or_base", "max")),
        ("g1D_msds_sum", lambda xs: _dp_ref(xs, "val_i", lambda a, b: a > b, "dp_plus_v", "max_or_base", "max")),
        ("g1D_ms_nondec_sum", lambda xs: _dp_ref(xs, "val_i", lambda a, b: a <= b, "dp_plus_v", "max_or_base", "max")),
        ("g1D_min_sum_dec", lambda xs: _dp_ref(xs, "val_i", lambda a, b: a > b, "dp_plus_v", "min_or_base", "min")),
        ("g1D_min_sum_noninc", lambda xs: _dp_ref(xs, "val_i", lambda a, b: a >= b, "dp_plus_v", "min_or_base", "min")),
        ("g1D_count_dec_subseqs", lambda xs: _dp_ref(xs, "const1", lambda a, b: a > b, "dp_only", "sum_plus_base", "sum")),
        ("g1D_count_noninc_subseqs", lambda xs: _dp_ref(xs, "const1", lambda a, b: a >= b, "dp_only", "sum_plus_base", "sum")),
        ("g1D_end_max_ext_le", lambda xs: _dp_ref(xs, "val_i", lambda a, b: a <= b, "dp_plus_v", "max_ext", "last")),
        ("g1D_end_min_ext_ge", lambda xs: _dp_ref(xs, "val_i", lambda a, b: a >= b, "dp_plus_v", "min_ext", "last")),
    ]
    return [_make_seq_task(tid, "G1_TRAIN", "D", fn, rng) for tid, fn in specs]


# --- F1: Unseen 1D Stateful & DP Generalization (including RSI-AST-1's failed `lis_subseq_dp`!) ---

def build_f1_1d_transfer_tasks(seed: int) -> list[dict[str, Any]]:
    rng = random.Random(f"ast2|f1|{seed}")
    specs_s = [
        ("f1S_longest_even_run", lambda xs: _longest_pred_run(xs, lambda x: x % 2 == 0)),
        ("f1S_longest_odd_run", lambda xs: _longest_pred_run(xs, lambda x: x % 2 != 0)),
        ("f1S_longest_ge0_run", lambda xs: _longest_pred_run(xs, lambda x: x >= 0)),
        ("f1S_longest_abs_gt2_run", lambda xs: _longest_pred_run(xs, lambda x: abs(x) > 2)),
        ("f1S_nondec_leaders", lambda xs: _leaders_cmp(xs, "max", "ge")),
        ("f1S_noninc_lows", lambda xs: _leaders_cmp(xs, "min", "le")),
    ]
    specs_d = [
        # `lis_subseq_dp` scored 0/48 in RSI-AST-1!
        ("f1D_lis_subseq_dp", lambda xs: _dp_ref(xs, "const1", lambda a, b: a < b, "dp_plus1", "max_or_base", "max")),
        ("f1D_msis_sum", lambda xs: _dp_ref(xs, "val_i", lambda a, b: a < b, "dp_plus_v", "max_or_base", "max")),
        ("f1D_count_inc_subseqs", lambda xs: _dp_ref(xs, "const1", lambda a, b: a < b, "dp_only", "sum_plus_base", "sum")),
        ("f1D_longest_opp_sign_dp", lambda xs: _dp_ref(xs, "const1", lambda a, b: a * b < 0, "dp_plus1", "max_or_base", "max")),
        ("f1D_longest_absdiff_ge3", lambda xs: _dp_ref(xs, "const1", lambda a, b: abs(b - a) >= 3, "dp_plus1", "max_or_base", "max")),
        ("f1D_min_sum_inc_subseq", lambda xs: _dp_ref(xs, "val_i", lambda a, b: a < b, "dp_plus_v", "min_or_base", "min")),
    ]
    out = [_make_seq_task(tid, "F1_1D_TRANSFER", "S", fn, rng) for tid, fn in specs_s]
    out += [_make_seq_task(tid, "F1_1D_TRANSFER", "D", fn, rng) for tid, fn in specs_d]
    return out


def _leaders_cmp(xs: list[int], agg: str, cmp_op: str) -> int:
    if not xs:
        return 0
    cur, cnt = xs[0], 1
    for x in xs[1:]:
        if _eval_cmp2(cmp_op, x, cur):
            cnt += 1
        cur = max(cur, x) if agg == "max" else min(cur, x)
    return cnt


# --- F2: Cross-Type Zero-Shot Transfer to Weighted Directed Acyclic Graphs (DAGs) ---

def build_f2_dag_transfer_tasks(seed: int) -> list[dict[str, Any]]:
    rng = random.Random(f"ast2|f2_dag|{seed}")
    specs = [
        ("f2_dag_longest_path", lambda g: _dp_ref(g, "const1", lambda a, b: True, "dp_plus1", "max_or_base", "max")),
        ("f2_dag_max_weight_path", lambda g: _dp_ref(g, "val_i", lambda a, b: True, "dp_plus_v", "max_or_base", "max")),
        ("f2_dag_min_weight_path", lambda g: _dp_ref(g, "val_i", lambda a, b: True, "dp_plus_v", "min_or_base", "min")),
        ("f2_dag_count_paths", lambda g: _dp_ref(g, "const1", lambda a, b: True, "dp_only", "sum_plus_base", "sum")),
        ("f2_dag_longest_inc_path", lambda g: _dp_ref(g, "const1", lambda a, b: a < b, "dp_plus1", "max_or_base", "max")),
        ("f2_dag_max_sum_inc_path", lambda g: _dp_ref(g, "val_i", lambda a, b: a < b, "dp_plus_v", "max_or_base", "max")),
    ]
    out = []
    for tid, fn in specs:
        vis_in = [_gen_dag(rng, 5, 8, -7, 7) for _ in range(8)]
        # OOD shifted larger DAGs (9..13 nodes, wider weights -18..18)
        hid_in = [_gen_dag(rng, 9, 13, -18, 18) for _ in range(14)]
        out.append({
            "task_id": tid, "family": "F2_DAG_XFER", "lineage": "D", "domain": "dag",
            "visible": [(g, int(fn(g))) for g in vis_in],
            "hidden_eval": [(g, int(fn(g))) for g in hid_in],
            "_oracle": fn,
        })
    return out


# --- F3: Cross-Type Zero-Shot Transfer to 2D Integer Grids ---

def build_f3_grid_transfer_tasks(seed: int) -> list[dict[str, Any]]:
    rng = random.Random(f"ast2|f3_grid|{seed}")
    specs = [
        ("f3_grid_max_path_sum", lambda g: _dp_ref(g, "val_i", lambda a, b: True, "dp_plus_v", "max_ext", "last")),
        ("f3_grid_min_path_sum", lambda g: _dp_ref(g, "val_i", lambda a, b: True, "dp_plus_v", "min_ext", "last")),
        ("f3_grid_longest_inc_path", lambda g: _dp_ref(g, "const1", lambda a, b: a < b, "dp_plus1", "max_or_base", "max")),
        ("f3_grid_longest_opp_sign_path", lambda g: _dp_ref(g, "const1", lambda a, b: a * b < 0, "dp_plus1", "max_or_base", "max")),
        ("f3_grid_count_inc_paths", lambda g: _dp_ref(g, "const1", lambda a, b: a < b, "dp_only", "sum_plus_base", "sum")),
        ("f3_grid_max_sum_inc_path", lambda g: _dp_ref(g, "val_i", lambda a, b: a < b, "dp_plus_v", "max_or_base", "max")),
    ]
    out = []
    for tid, fn in specs:
        vis_in = [_gen_grid(rng, 3, 4, -7, 7) for _ in range(8)]
        # OOD shifted larger grids (4..6 x 4..6, wider values -18..18)
        hid_in = [_gen_grid(rng, 4, 6, -18, 18) for _ in range(14)]
        out.append({
            "task_id": tid, "family": "F3_GRID_XFER", "lineage": "D", "domain": "grid",
            "visible": [(g, int(fn(g))) for g in vis_in],
            "hidden_eval": [(g, int(fn(g))) for g in hid_in],
            "_oracle": fn,
        })
    return out


# --- F4: Gen-2 Higher-Order Recursive Compositional Stateful & DP Tasks ---

def build_f4_gen2_compositional_tasks(seed: int) -> list[dict[str, Any]]:
    rng = random.Random(f"ast2|f4_g2|{seed}")
    specs_s = [
        ("f4S_longest_inc_run_diff", lambda xs: _longest_pred_run(apply_seq_tx("diff", xs), lambda x: x > 0)),
        ("f4S_longest_convex_run_diff2", lambda xs: _longest_pred_run(apply_seq_tx("diff_diff", xs), lambda x: x > 0)),
        ("f4S_kadane_of_diff_abs", lambda xs: _kadane_max(apply_seq_tx("diff_abs", xs))),
        ("f4S_drawdown_of_sq", lambda xs: _max_drawdown(apply_seq_tx("sq", xs))),
        ("f4S_leaders_of_abs_diff", lambda xs: _leaders(apply_seq_tx("abs_diff", xs), "gt")),
        ("f4S_stock_profit_of_psum", lambda xs: _stock_profit(apply_seq_tx("psum", xs))),
    ]
    specs_d = [
        ("f4D_lis_of_abs", lambda xs: _dp_ref(xs, "const1", lambda a, b: a < b, "dp_plus1", "max_or_base", "max", "abs")),
        ("f4D_lis_of_diff", lambda xs: _dp_ref(xs, "const1", lambda a, b: a < b, "dp_plus1", "max_or_base", "max", "diff")),
        ("f4D_msis_of_diff", lambda xs: _dp_ref(xs, "val_i", lambda a, b: a < b, "dp_plus_v", "max_or_base", "max", "diff")),
        ("f4D_lds_of_abs_diff", lambda xs: _dp_ref(xs, "const1", lambda a, b: a > b, "dp_plus1", "max_or_base", "max", "abs_diff")),
        ("f4D_count_inc_of_abs", lambda xs: _dp_ref(xs, "const1", lambda a, b: a < b, "dp_only", "sum_plus_base", "sum", "abs")),
        ("f4D_msis_of_diff_abs", lambda xs: _dp_ref(xs, "val_i", lambda a, b: a < b, "dp_plus_v", "max_or_base", "max", "diff_abs")),
    ]
    out = [_make_seq_task(tid, "F4_GEN2_COMP", "S", fn, rng) for tid, fn in specs_s]
    out += [_make_seq_task(tid, "F4_GEN2_COMP", "D", fn, rng) for tid, fn in specs_d]
    return out


# --- F5: Triggered Schema-Scoped OOD Probe Certification (Degenerate Aliasing) ---

def build_f5_aliasing_tasks(seed: int) -> list[dict[str, Any]]:
    rng = random.Random(f"ast2|f5_alias|{seed}")

    def gen_pos(r: random.Random) -> list[int]:
        return [r.randint(1, 8) for _ in range(r.randint(5, 8))]

    def gen_strict_inc_pos(r: random.Random) -> list[int]:
        cur = r.randint(1, 3)
        out = [cur]
        for _ in range(r.randint(4, 7)):
            cur += r.randint(1, 3)
            out.append(cur)
        return out

    def gen_strict_dec_pos(r: random.Random) -> list[int]:
        cur = r.randint(16, 22)
        out = [cur]
        for _ in range(r.randint(4, 7)):
            cur -= r.randint(1, 3)
            out.append(cur)
        return out

    def gen_even_pos(r: random.Random) -> list[int]:
        return [2 * r.randint(1, 5) for _ in range(r.randint(5, 8))]

    specs = [
        # On strictly increasing positive lists: LIS == LNDS == len == count_leaders!
        ("f5_lis_on_inc", "D", lambda xs: _dp_ref(xs, "const1", lambda a, b: a < b, "dp_plus1", "max_or_base", "max"), gen_strict_inc_pos),
        # On strictly increasing positive lists: MSIS == sum == Kadane!
        ("f5_msis_on_inc", "D", lambda xs: _dp_ref(xs, "val_i", lambda a, b: a < b, "dp_plus_v", "max_or_base", "max"), gen_strict_inc_pos),
        # On strictly decreasing lists: LDS == LNDS_dec == max_leaders_min!
        ("f5_lds_on_dec", "D", lambda xs: _dp_ref(xs, "const1", lambda a, b: a > b, "dp_plus1", "max_or_base", "max"), gen_strict_dec_pos),
        # On all-even positive lists: longest_even_run == longest_pos_run == longest_ge0_run!
        ("f5_even_run_on_even_pos", "S", lambda xs: _longest_pred_run(xs, lambda x: x % 2 == 0), gen_even_pos),
        # On strictly increasing positive lists: running_max_leaders == running_nondec_leaders!
        ("f5_max_leaders_on_inc", "S", lambda xs: _leaders(xs, "gt"), gen_strict_inc_pos),
        # On all-positive lists: kadane_max == max_prefix_sum == sum!
        ("f5_kadane_on_pos", "S", _kadane_max, gen_pos),
    ]
    return [_make_seq_task(tid, "F5_ALIASING", lin, fn, rng, vis_gen=vg) for tid, lin, fn, vg in specs]


# --- F6: Out-of-Grammar Negative Controls + Leakage-Free f=0 Coincident Boundary ---

def _is_prime(v: int) -> bool:
    if v < 2:
        return False
    for d in range(2, int(v ** 0.5) + 1):
        if v % d == 0:
            return False
    return True


def _xor_abs(xs: list[int]) -> int:
    acc = 0
    for v in xs:
        acc ^= abs(v)
    return acc


def build_f6_controls(seed: int) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Returns (out_of_grammar_controls, f0_coincident_controls).

    The f=0 coincident control equals `_kadane_max(xs)` on ALL lists of length <= 10
    (covering 100% of visible inputs AND 100% of STRUCTURAL_PROBES_SEQ!) and adds +1
    ONLY when len(xs) > 10 (strictly inside hidden_eval), auditing the exact
    observability boundary with ZERO query-channel leakage.
    """
    rng = random.Random(f"ast2|f6_ctrl|{seed}")
    oog_specs = [
        ("f6_oog_count_primes", lambda xs: sum(1 for v in xs if _is_prime(v))),
        ("f6_oog_xor_abs", _xor_abs),
        ("f6_oog_sum_mod7", lambda xs: sum(xs) % 7),
        ("f6_oog_count_distinct", lambda xs: len(set(xs))),
    ]
    oog = [_make_seq_task(tid, "F6_NEG_CTRL", "NONE", fn, rng) for tid, fn in oog_specs]

    # Leakage-free f=0 coincident boundary task: visible len 6..9, probes len <= 8, hidden len 11..15!
    def _coincident_fn(xs: list[int]) -> int:
        base = _kadane_max(xs)
        return base + 1 if len(xs) > 10 else base

    vis_in = [_gen_seq(rng, 6, 9, -7, 7) for _ in range(8)]
    hid_in = [_gen_seq(rng, 11, 15, -18, 18) for _ in range(12)]
    coinc = [{
        "task_id": "f6_coincident_len_gt10",
        "family": "F6_COINCIDENT_F0",
        "lineage": "S",
        "domain": "seq",
        "visible": [(x, int(_coincident_fn(x))) for x in vis_in],
        "hidden_eval": [(x, int(_coincident_fn(x))) for x in hid_in],
        "_oracle": _coincident_fn,
    }]
    return oog, coinc


# =============================================================================
# 9. Exact Statistics Helpers
# =============================================================================

def wilson_ci(k: int, n: int, z: float = 1.959963984540054) -> list[float]:
    if n == 0:
        return [0.0, 1.0]
    p = k / n
    d = 1.0 + z * z / n
    c = (p + z * z / (2.0 * n)) / d
    h = z * math.sqrt((p * (1.0 - p) + z * z / (4.0 * n)) / n) / d
    return [round(max(0.0, c - h), 6), round(min(1.0, c + h), 6)]


def exact_sign_test_p(w: int, l: int) -> float:
    n = w + l
    if n == 0:
        return 1.0
    k = min(w, l)
    return min(1.0, 2.0 * sum(math.comb(n, i) * (0.5 ** n) for i in range(k + 1)))


def exact_cp_upper(k: int, n: int, alpha: float = 0.05) -> float:
    if n == 0 or k >= n:
        return 1.0
    lo, hi = k / n, 1.0
    for _ in range(120):
        mid = (lo + hi) / 2.0
        cdf = sum(
            math.exp(
                math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1)
                + i * math.log(mid) + (n - i) * math.log(1.0 - mid)
            )
            for i in range(k + 1)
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
    run = 0.0
    for rank, idx in enumerate(order):
        run = max(run, min(1.0, pvals[idx] * (m - rank)))
        adj[idx] = run
    return adj


def serialize_task(t: dict[str, Any]) -> dict[str, Any]:
    return {
        "task_id": t["task_id"],
        "family": t["family"],
        "lineage": t["lineage"],
        "domain": t["domain"],
        "visible": t["visible"],
        "hidden_eval": t["hidden_eval"],
    }
