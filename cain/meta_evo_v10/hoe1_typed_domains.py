"""RSI-HOE-1 typed domains, universal non-algebraic AST engine, and honest compute ledger.

Four structurally distinct, non-isomorphic computational domains:
  1. SEQ      — 1D integer sequences (stateful/conditional/diff features)
  2. GRAPH    — Weighted directed graphs (in/out weights, net degree, max neighbor)
  3. GRID     — 2D numeric grids (4-neighbor Laplacian stencil, row deviation, border mask)
  4. INTERVAL — Weighted event/interval schedules (duration, weight, overlap degree, slack)

Every domain projects raw objects into typed vectors (INPUT -> VEC) and shares a
domain-agnostic non-algebraic combinator algebra (VEC->VEC, VECxVEC->VEC, VEC->SCALAR,
SCALARxSCALAR->SCALAR). Concrete domain ASTs cannot cross domain boundaries, whereas
pure HOLE:VEC abstract combinators discovered via AST anti-unification (LGG) are
representation-independent and transfer zero-shot across incompatible data types.

Integrity invariants:
  - Every primitive evaluation, OE hash lookup, LGG node step, probe-envelope inspection,
    and oracle query is explicitly charged to ComputeLedger.
  - Task.strip_hidden() returns a ProtectedTaskView containing ONLY visible examples,
    unlabeled probe_pool inputs, and a strictly budgeted oracle callback. hidden_eval
    is physically absent from ProtectedTaskView.

Status: AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED
"""
from __future__ import annotations

import hashlib
import json
import random
from dataclasses import dataclass, field
from typing import Any, Callable

STATUS = "AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"
STUDY_ID = "RSI-HOE-1-CROSS-TYPE-THIRD-ORDER-EVOLUTION"
MAX_INT = 10**12


# ---------------------------------------------------------------------------
# 1. Honest Compute Ledger
# ---------------------------------------------------------------------------

@dataclass
class ComputeLedger:
    eval_ops: int = 0
    oe_ops: int = 0
    lgg_ops: int = 0
    residual_ops: int = 0
    probe_select_ops: int = 0
    oracle_queries: int = 0
    meta_ops: int = 0

    @property
    def task_ops(self) -> int:
        # Oracle queries are tracked explicitly AND charged 10 ops equivalent in total_ops
        return (
            self.eval_ops
            + self.oe_ops
            + self.lgg_ops
            + self.residual_ops
            + self.probe_select_ops
            + 10 * self.oracle_queries
        )

    @property
    def full_ops(self) -> int:
        return self.task_ops + self.meta_ops

    def merge(self, other: "ComputeLedger") -> None:
        self.eval_ops += other.eval_ops
        self.oe_ops += other.oe_ops
        self.lgg_ops += other.lgg_ops
        self.residual_ops += other.residual_ops
        self.probe_select_ops += other.probe_select_ops
        self.oracle_queries += other.oracle_queries
        self.meta_ops += other.meta_ops

    def to_dict(self) -> dict[str, int]:
        return {
            "eval_ops": self.eval_ops,
            "oe_ops": self.oe_ops,
            "lgg_ops": self.lgg_ops,
            "residual_ops": self.residual_ops,
            "probe_select_ops": self.probe_select_ops,
            "oracle_queries": self.oracle_queries,
            "meta_ops": self.meta_ops,
            "task_ops": self.task_ops,
            "full_ops": self.full_ops,
        }


class BudgetExhausted(Exception):
    pass


# ---------------------------------------------------------------------------
# 2. Universal Non-Algebraic Combinators & AST Nodes
# ---------------------------------------------------------------------------
# AST is represented as immutable nested tuples for exact hashing, serialization,
# canonicalization, and zero-CAIN offline verification:
#   ("ext", domain, name)           -> VEC
#   ("hole", idx)                   -> VEC (parameter slot in abstract combinator)
#   ("u", op_name, child)           -> VEC
#   ("b", op_name, left, right)     -> VEC
#   ("r", op_name, child)           -> SCALAR
#   ("s", op_name, left, right)     -> SCALAR

U_OPS = ("sq", "abs", "pos", "neg_clip", "gt1")
B_OPS = ("gate", "mul", "sub", "max2")
R_OPS = ("sum", "max", "count_pos", "span")
S_OPS = ("s_add", "s_sub", "s_mul")
COMMUTATIVE_B = {"mul", "max2"}
COMMUTATIVE_S = {"s_add", "s_mul"}


def ast_size(node: tuple) -> int:
    tag = node[0]
    if tag in ("ext", "hole"):
        return 1
    if tag in ("u", "r"):
        return 1 + ast_size(node[2])
    if tag in ("b", "s"):
        return 1 + ast_size(node[2]) + ast_size(node[3])
    raise ValueError(f"Unknown AST tag: {tag}")


def ast_type(node: tuple) -> str:
    tag = node[0]
    if tag in ("ext", "hole", "u", "b"):
        return "VEC"
    if tag in ("r", "s"):
        return "SCALAR"
    raise ValueError(f"Unknown AST tag: {tag}")


def ast_canonical(node: tuple) -> tuple:
    """Syntactic canonicalization for commutative binary ops."""
    tag = node[0]
    if tag in ("ext", "hole"):
        return node
    if tag in ("u", "r"):
        return (tag, node[1], ast_canonical(node[2]))
    if tag == "b":
        op = node[1]
        a, b = ast_canonical(node[2]), ast_canonical(node[3])
        if op in COMMUTATIVE_B and str(b) < str(a):
            a, b = b, a
        return ("b", op, a, b)
    if tag == "s":
        op = node[1]
        a, b = ast_canonical(node[2]), ast_canonical(node[3])
        if op in COMMUTATIVE_S and str(b) < str(a):
            a, b = b, a
        return ("s", op, a, b)
    raise ValueError(f"Unknown AST tag: {tag}")


def ast_domains(node: tuple) -> set[str]:
    tag = node[0]
    if tag == "ext":
        return {node[1]}
    if tag == "hole":
        return set()
    if tag in ("u", "r"):
        return ast_domains(node[2])
    if tag in ("b", "s"):
        return ast_domains(node[2]) | ast_domains(node[3])
    return set()


def ast_holes(node: tuple) -> set[int]:
    tag = node[0]
    if tag == "hole":
        return {node[1]}
    if tag == "ext":
        return set()
    if tag in ("u", "r"):
        return ast_holes(node[2])
    if tag in ("b", "s"):
        return ast_holes(node[2]) | ast_holes(node[3])
    return set()


def ast_instantiate(schema: tuple, bindings: dict[int, tuple]) -> tuple:
    tag = schema[0]
    if tag == "hole":
        return bindings[schema[1]]
    if tag == "ext":
        return schema
    if tag in ("u", "r"):
        return (tag, schema[1], ast_instantiate(schema[2], bindings))
    if tag in ("b", "s"):
        return (
            tag,
            schema[1],
            ast_instantiate(schema[2], bindings),
            ast_instantiate(schema[3], bindings),
        )
    raise ValueError(f"Unknown AST tag: {tag}")


def ast_to_str(node: tuple) -> str:
    tag = node[0]
    if tag == "ext":
        return f"{node[1]}.{node[2]}"
    if tag == "hole":
        return f"?{node[1]}"
    if tag in ("u", "r"):
        return f"{node[1]}({ast_to_str(node[2])})"
    if tag in ("b", "s"):
        return f"{node[1]}({ast_to_str(node[2])},{ast_to_str(node[3])})"
    raise ValueError(f"Unknown AST tag: {tag}")


def ast_to_jsonable(node: tuple) -> list:
    return [ast_to_jsonable(x) if isinstance(x, tuple) else x for x in node]


def ast_from_jsonable(obj: Any) -> tuple:
    if isinstance(obj, list):
        return tuple(ast_from_jsonable(x) for x in obj)
    return obj


# ---------------------------------------------------------------------------
# 3. Four Structurally Distinct Domains (Extractors + Data Generators)
# ---------------------------------------------------------------------------

def _clamp(v: int) -> int:
    if v > MAX_INT:
        return MAX_INT
    if v < -MAX_INT:
        return -MAX_INT
    return v


def _extract_seq(x: list[int], name: str) -> tuple[int, ...]:
    n = len(x)
    if n == 0:
        return (0,)
    if name == "raw":
        return tuple(x)
    if name == "diff1":
        return tuple([0] + [x[i] - x[i - 1] for i in range(1, n)])
    if name == "run_max_gap":
        out = []
        rm = x[0]
        for v in x:
            if v > rm:
                rm = v
            out.append(rm - v)
        return tuple(out)
    if name == "idx_wt":
        return tuple(i + 1 for i in range(n))
    raise KeyError(f"Unknown SEQ extractor: {name}")


def _extract_graph(x: dict[str, Any], name: str) -> tuple[int, ...]:
    n = int(x["n"])
    edges = x["edges"]
    if n <= 0:
        return (0,)
    if name == "out_w":
        arr = [0] * n
        for u, _v, w in edges:
            arr[u] += w
        return tuple(arr)
    if name == "in_w":
        arr = [0] * n
        for _u, v, w in edges:
            arr[v] += w
        return tuple(arr)
    if name == "net_deg":
        arr = [0] * n
        for u, v, _w in edges:
            arr[u] += 1
            arr[v] -= 1
        return tuple(arr)
    if name == "nbr_max":
        arr = [None] * n
        for u, _v, w in edges:
            if arr[u] is None or w > arr[u]:
                arr[u] = w
        return tuple(0 if a is None else a for a in arr)
    raise KeyError(f"Unknown GRAPH extractor: {name}")


def _extract_grid(x: list[list[int]], name: str) -> tuple[int, ...]:
    rows = len(x)
    cols = len(x[0]) if rows > 0 else 0
    if rows == 0 or cols == 0:
        return (0,)
    if name == "cell":
        return tuple(x[r][c] for r in range(rows) for c in range(cols))
    if name == "nbr4_diff":
        out = []
        for r in range(rows):
            for c in range(cols):
                ns = []
                if r > 0:
                    ns.append(x[r - 1][c])
                if r + 1 < rows:
                    ns.append(x[r + 1][c])
                if c > 0:
                    ns.append(x[r][c - 1])
                if c + 1 < cols:
                    ns.append(x[r][c + 1])
                avg = sum(ns) // len(ns) if ns else 0
                out.append(x[r][c] - avg)
        return tuple(out)
    if name == "row_dev":
        out = []
        for r in range(rows):
            mn = min(x[r])
            for c in range(cols):
                out.append(x[r][c] - mn)
        return tuple(out)
    if name == "is_border":
        out = []
        for r in range(rows):
            for c in range(cols):
                b = 1 if (r == 0 or r == rows - 1 or c == 0 or c == cols - 1) else -1
                out.append(b)
        return tuple(out)
    raise KeyError(f"Unknown GRID extractor: {name}")


def _extract_interval(x: list[list[int]], name: str) -> tuple[int, ...]:
    # Each event is [start, end, weight]
    m = len(x)
    if m == 0:
        return (0,)
    if name == "dur":
        return tuple(ev[1] - ev[0] for ev in x)
    if name == "wt":
        return tuple(ev[2] for ev in x)
    if name == "ov_deg":
        out = []
        for i in range(m):
            si, ei = x[i][0], x[i][1]
            cnt = 0
            for j in range(m):
                if i == j:
                    continue
                if max(si, x[j][0]) < min(ei, x[j][1]):
                    cnt += 1
            out.append(cnt)
        return tuple(out)
    if name == "slack":
        out = [0]
        for i in range(1, m):
            out.append(x[i][0] - x[i - 1][1])
        return tuple(out)
    raise KeyError(f"Unknown INTERVAL extractor: {name}")


DOMAIN_EXTRACTORS: dict[str, tuple[str, ...]] = {
    "SEQ": ("raw", "diff1", "run_max_gap", "idx_wt"),
    "GRAPH": ("out_w", "in_w", "net_deg", "nbr_max"),
    "GRID": ("cell", "nbr4_diff", "row_dev", "is_border"),
    "INTERVAL": ("dur", "wt", "ov_deg", "slack"),
}

_EXTRACTOR_FN: dict[str, Callable[[Any, str], tuple[int, ...]]] = {
    "SEQ": _extract_seq,
    "GRAPH": _extract_graph,
    "GRID": _extract_grid,
    "INTERVAL": _extract_interval,
}


def eval_u_vec(op: str, v: tuple[int, ...]) -> tuple[int, ...]:
    if op == "sq":
        return tuple(_clamp(a * a) for a in v)
    if op == "abs":
        return tuple(abs(a) for a in v)
    if op == "pos":
        return tuple(a if a > 0 else 0 for a in v)
    if op == "neg_clip":
        return tuple(-a if a < 0 else 0 for a in v)
    if op == "gt1":
        return tuple(1 if a > 1 else 0 for a in v)
    raise KeyError(op)


def eval_b_vec(op: str, a: tuple[int, ...], b: tuple[int, ...]) -> tuple[int, ...]:
    if op == "gate":
        return tuple(x if y > 0 else 0 for x, y in zip(a, b))
    if op == "mul":
        return tuple(_clamp(x * y) for x, y in zip(a, b))
    if op == "sub":
        return tuple(_clamp(x - y) for x, y in zip(a, b))
    if op == "max2":
        return tuple(x if x >= y else y for x, y in zip(a, b))
    raise KeyError(op)


def eval_r_vec(op: str, v: tuple[int, ...]) -> int:
    if not v:
        return 0
    if op == "sum":
        return _clamp(sum(v))
    if op == "max":
        return max(v)
    if op == "count_pos":
        return sum(1 for a in v if a > 0)
    if op == "span":
        return _clamp(max(v) - min(v))
    raise KeyError(op)


def eval_s(op: str, a: int, b: int) -> int:
    if op == "s_add":
        return _clamp(a + b)
    if op == "s_sub":
        return _clamp(a - b)
    if op == "s_mul":
        return _clamp(a * b)
    raise KeyError(op)


def eval_ast(
    node: tuple,
    domain: str,
    x: Any,
    ledger: ComputeLedger | None = None,
    budget_cap: int | None = None,
) -> Any:
    """Evaluate an AST on a single domain input x, charging every AST node strictly."""
    if ledger is not None:
        ledger.eval_ops += 1
        if budget_cap is not None and ledger.task_ops > budget_cap:
            raise BudgetExhausted()
    tag = node[0]
    if tag == "ext":
        if node[1] != domain:
            raise TypeError(f"Domain mismatch: node {node[1]} on {domain}")
        return _EXTRACTOR_FN[domain](x, node[2])
    if tag == "u":
        return eval_u_vec(node[1], eval_ast(node[2], domain, x, ledger, budget_cap))
    if tag == "b":
        va = eval_ast(node[2], domain, x, ledger, budget_cap)
        vb = eval_ast(node[3], domain, x, ledger, budget_cap)
        return eval_b_vec(node[1], va, vb)
    if tag == "r":
        return eval_r_vec(node[1], eval_ast(node[2], domain, x, ledger, budget_cap))
    if tag == "s":
        sa = eval_ast(node[2], domain, x, ledger, budget_cap)
        sb = eval_ast(node[3], domain, x, ledger, budget_cap)
        return eval_s(node[1], sa, sb)
    raise ValueError(f"Cannot evaluate AST node: {node}")


# ---------------------------------------------------------------------------
# 4. Input Generators (Normal, Degenerate-Masquerade, and OOD Shifted)
# ---------------------------------------------------------------------------

def sample_input(domain: str, rng: random.Random, mode: str = "normal") -> Any:
    """Sample a raw input object for `domain` in `mode` in {'normal', 'degen', 'ood'}."""
    if domain == "SEQ":
        if mode == "degen":
            # Strictly increasing positive sequence -> diff1>=0, run_max_gap==0, raw>0!
            n = rng.randint(4, 7)
            cur = rng.randint(2, 5)
            seq = [cur]
            for _ in range(n - 1):
                cur += rng.randint(1, 3)
                seq.append(cur)
            return seq
        if mode == "ood":
            n = rng.randint(10, 16)
            return [rng.randint(-15, 15) for _ in range(n)]
        # normal
        n = rng.randint(4, 8)
        return [rng.randint(-6, 8) for _ in range(n)]

    if domain == "GRAPH":
        if mode == "degen":
            # Positive-weight DAG with out_deg>=in_deg bias? Even cleaner: all weights positive [2..6]
            # and every node has out_w > 0, in_w > 0 (directed cycle + positive edges)
            n = rng.randint(4, 6)
            edges = []
            for i in range(n):
                edges.append([i, (i + 1) % n, rng.randint(2, 6)])
            # Add 1-2 extra positive edges
            for _ in range(rng.randint(1, 2)):
                u = rng.randrange(n)
                v = (u + rng.randint(1, n - 1)) % n
                edges.append([u, v, rng.randint(2, 5)])
            return {"n": n, "edges": edges}
        if mode == "ood":
            n = rng.randint(7, 11)
            m = rng.randint(n, 2 * n + 2)
            edges = [
                [rng.randrange(n), rng.randrange(n), rng.randint(-12, 12)]
                for _ in range(m)
            ]
            return {"n": n, "edges": edges}
        n = rng.randint(4, 6)
        m = rng.randint(n, 2 * n)
        edges = [
            [rng.randrange(n), rng.randrange(n), rng.randint(-6, 7)]
            for _ in range(m)
        ]
        return {"n": n, "edges": edges}

    if domain == "GRID":
        if mode == "degen":
            # Strictly positive 3x3 or 3x4 grid where every cell > 1 and monotone
            r = rng.randint(3, 4)
            c = rng.randint(3, 4)
            base = rng.randint(3, 6)
            return [
                [base + i * 2 + j + rng.randint(0, 2) for j in range(c)]
                for i in range(r)
            ]
        if mode == "ood":
            r = rng.randint(5, 7)
            c = rng.randint(5, 7)
            return [[rng.randint(-12, 12) for _ in range(c)] for _ in range(r)]
        r = rng.randint(3, 4)
        c = rng.randint(3, 4)
        return [[rng.randint(-6, 7) for _ in range(c)] for _ in range(r)]

    if domain == "INTERVAL":
        if mode == "degen":
            # Strictly disjoint positive-weight intervals (ov_deg == 0, slack >= 1, wt >= 2!)
            m = rng.randint(4, 6)
            t = rng.randint(1, 4)
            ivs = []
            for _ in range(m):
                d = rng.randint(2, 5)
                w = rng.randint(2, 7)
                ivs.append([t, t + d, w])
                t += d + rng.randint(1, 3)
            return ivs
        if mode == "ood":
            m = rng.randint(8, 13)
            ivs = []
            t = 0
            for _ in range(m):
                s = max(0, t + rng.randint(-5, 4))
                d = rng.randint(1, 9)
                w = rng.randint(-12, 12)
                ivs.append([s, s + d, w])
                t = s + rng.randint(0, 4)
            return ivs
        m = rng.randint(4, 7)
        ivs = []
        t = 0
        for _ in range(m):
            s = max(0, t + rng.randint(-3, 3))
            d = rng.randint(1, 6)
            w = rng.randint(-6, 8)
            ivs.append([s, s + d, w])
            t = s + rng.randint(0, 3)
        return ivs

    raise KeyError(domain)


# ---------------------------------------------------------------------------
# 5. Task Specification & Strict Hidden-Eval Isolation
# ---------------------------------------------------------------------------

def _unsolvable_fn(domain: str, variant: int, x: Any) -> int:
    """Out-of-grammar deterministic hash/parity function impossible in the DSL."""
    blob = json.dumps(x, separators=(",", ":"), sort_keys=True).encode()
    h = hashlib.sha256(f"{domain}:{variant}:".encode() + blob).digest()
    val = int.from_bytes(h[:4], "big") % 997
    return (val - 498) * (1 if (h[4] & 1) else -1)


@dataclass
class Task:
    task_id: str
    domain: str
    tier: str  # D2, DEEP, MASQ, SHIFT, UNSOLVABLE
    target_ast: tuple | None  # None for UNSOLVABLE
    unsolvable_variant: int | None
    visible: list[tuple[Any, int]]
    probe_pool: list[tuple[Any, int]]  # full (x, y); stripped view hides y behind oracle!
    hidden_eval: list[tuple[Any, int]]
    is_solvable: bool

    def eval_truth(self, x: Any) -> int:
        if self.target_ast is not None:
            return int(eval_ast(self.target_ast, self.domain, x))
        assert self.unsolvable_variant is not None
        return _unsolvable_fn(self.domain, self.unsolvable_variant, x)

    def strip_hidden(self, max_queries: int = 2) -> "ProtectedTaskView":
        """Create an isolated task view with NO access to hidden_eval or target_ast."""
        pool_xs = [x for x, _y in self.probe_pool]
        pool_ys = [y for _x, y in self.probe_pool]
        return ProtectedTaskView(
            task_id=self.task_id,
            domain=self.domain,
            extractors=DOMAIN_EXTRACTORS[self.domain],
            visible=list(self.visible),
            probe_pool_xs=pool_xs,
            _oracle_ys=pool_ys,
            max_queries=max_queries,
        )

    def to_record(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "domain": self.domain,
            "tier": self.tier,
            "target_ast": ast_to_jsonable(self.target_ast) if self.target_ast else None,
            "unsolvable_variant": self.unsolvable_variant,
            "visible": self.visible,
            "probe_pool": self.probe_pool,
            "hidden_eval": self.hidden_eval,
            "is_solvable": self.is_solvable,
        }


class ProtectedTaskView:
    """What every solver, inventor, and meta-scientist sees.

    Physically omits `hidden_eval`, `target_ast`, and `tier`.
    Provides a strictly budgeted oracle over `probe_pool_xs`.
    """

    def __init__(
        self,
        task_id: str,
        domain: str,
        extractors: tuple[str, ...],
        visible: list[tuple[Any, int]],
        probe_pool_xs: list[Any],
        _oracle_ys: list[int],
        max_queries: int = 2,
    ) -> None:
        self.task_id = task_id
        self.domain = domain
        self.extractors = extractors
        self.visible = visible
        self.probe_pool_xs = probe_pool_xs
        self.__oracle_ys = _oracle_ys
        self.max_queries = max_queries
        self._queried: dict[int, int] = {}

    @property
    def queries_used(self) -> int:
        return len(self._queried)

    def query_oracle(self, pool_idx: int, ledger: ComputeLedger) -> int:
        if pool_idx in self._queried:
            return self._queried[pool_idx]
        if len(self._queried) >= self.max_queries:
            raise RuntimeError(f"Oracle query budget {self.max_queries} exceeded")
        ledger.oracle_queries += 1
        y = int(self.__oracle_ys[pool_idx])
        self._queried[pool_idx] = y
        return y


# ---------------------------------------------------------------------------
# 6. Task Suite Generator Across All 4 Domains
# ---------------------------------------------------------------------------
# Notice:
# - Pure cross-type combinator structures appear across domains (so anti-unified
#   abstract schemas learned on SEQ/GRAPH can genuinely transfer to GRID/INTERVAL),
#   WHILE SHIFT also includes unseen combinator compositions and unseen extractor pairings!
# - MASQ tasks use degenerate visible inputs + 18-of-24 degenerate probe_pool + 6-of-24
#   OOD stress inputs in probe_pool, so naive visible-only or random-2 probing gets fooled!

def _domain_templates(domain: str) -> dict[str, list[tuple]]:
    e0, e1, e2, e3 = [("ext", domain, name) for name in DOMAIN_EXTRACTORS[domain]]

    # D2: clean depth-2 compositional targets (used for bootstrapping & efficiency)
    d2 = [
        ("r", "sum", ("b", "gate", ("u", "sq", e0), e1)),
        ("r", "sum", ("b", "gate", ("u", "abs", e1), e0)),
        ("r", "max", ("b", "sub", ("u", "pos", e0), e2)),
        ("r", "count_pos", ("b", "sub", e0, e1)),
        ("r", "sum", ("b", "mul", ("u", "pos", e0), e3)),
        ("r", "span", ("b", "max2", e0, e1)),
        ("r", "sum", ("b", "gate", ("u", "sq", e2), e0)),
        ("r", "sum", ("b", "mul", ("u", "gt1", e0), e1)),
    ]

    # DEEP: depth-3/4 targets combining nested unary->binary->reduction vector pipelines
    #       (uses signed extractor e1 on INTERVAL too so pos/abs/neg_clip never collapse!)
    es = e1 if domain == "INTERVAL" else e0
    eo = e0 if domain == "INTERVAL" else e1
    deep = [
        ("r", "sum", ("b", "gate", ("u", "sq", ("u", "pos", es)), eo)),
        ("r", "sum", ("b", "gate", ("u", "sq", ("u", "abs", es)), e3)),
        ("r", "sum", ("b", "mul", ("u", "sq", ("u", "neg_clip", es)), eo)),
        ("s", "s_add", ("r", "sum", ("b", "gate", ("u", "sq", e0), e1)), ("r", "count_pos", e2)),
        ("s", "s_sub", ("r", "sum", ("b", "gate", ("u", "sq", e1), e0)), ("r", "max", e3)),
        ("s", "s_add", ("r", "sum", ("b", "gate", ("u", "sq", ("u", "pos", es)), eo)), ("r", "max", e2)),
    ]

    # MASQ: targets that EXACTLY coincide with a simpler shortcut on degenerate inputs!
    # Check each domain's degenerate invariant:
    #   SEQ degen:      raw >= 2, diff1 >= 0 (first=0, rest>=1), run_max_gap == 0, idx_wt >= 1
    #   GRAPH degen:    out_w >= 2, in_w >= 2, nbr_max >= 2 (all positive!)
    #   GRID degen:     cell >= 3, row_dev >= 0 (every cell > 1, positive!)
    #   INTERVAL degen: dur >= 2, wt >= 2, ov_deg == 0, slack >= 0 (first=0, rest>=1)
    if domain == "SEQ":
        masq = [
            # On degen: raw > 0 so pos(raw) == raw, abs(raw) == raw, gate(sq(raw), raw) == sq(raw),
            # neg_clip(raw) == 0, run_max_gap == 0!
            ("r", "sum", ("b", "gate", ("u", "sq", e0), e0)),      # shortcut: sum(sq(raw))
            ("r", "sum", ("b", "gate", ("u", "sq", e3), e0)),      # shortcut: sum(sq(idx_wt))
            ("r", "sum", ("u", "pos", e0)),                         # shortcut: sum(raw)
            ("r", "sum", ("b", "mul", ("u", "pos", e0), e3)),      # shortcut: sum(mul(raw, idx_wt))
            ("s", "s_add", ("r", "sum", ("u", "pos", e0)), ("r", "sum", ("u", "neg_clip", e1))),
            ("r", "sum", ("b", "gate", ("u", "abs", e1), e0)),     # shortcut: sum(diff1)
        ]
    elif domain == "GRAPH":
        masq = [
            # On degen: out_w >= 2, in_w >= 2, nbr_max >= 2 -> pos(x)==x, abs(x)==x, gate(sq(a), b)==sq(a)!
            ("r", "sum", ("b", "gate", ("u", "sq", e0), e1)),      # shortcut: sum(sq(out_w))
            ("r", "sum", ("b", "gate", ("u", "sq", e3), e0)),      # shortcut: sum(sq(nbr_max))
            ("r", "sum", ("u", "pos", e0)),                         # shortcut: sum(out_w)
            ("r", "sum", ("b", "mul", ("u", "pos", e1), e3)),      # shortcut: sum(mul(in_w, nbr_max))
            ("s", "s_add", ("r", "sum", ("u", "pos", e0)), ("r", "sum", ("u", "neg_clip", e1))),
            ("r", "sum", ("b", "gate", ("u", "abs", e0), e3)),     # shortcut: sum(out_w)
        ]
    elif domain == "GRID":
        masq = [
            # On degen: cell >= 3 -> pos(cell)==cell, abs(cell)==cell, gate(sq(row_dev), cell)==sq(row_dev)!
            ("r", "sum", ("b", "gate", ("u", "sq", e2), e0)),      # shortcut: sum(sq(row_dev))
            ("r", "sum", ("b", "gate", ("u", "sq", e0), e0)),      # shortcut: sum(sq(cell))
            ("r", "sum", ("u", "pos", e0)),                         # shortcut: sum(cell)
            ("r", "sum", ("b", "mul", ("u", "pos", e0), e2)),      # shortcut: sum(mul(cell, row_dev))
            ("s", "s_add", ("r", "sum", ("u", "pos", e0)), ("r", "sum", ("u", "neg_clip", e0))),
            ("r", "sum", ("b", "gate", ("u", "abs", e0), e0)),     # shortcut: sum(cell)
        ]
    elif domain == "INTERVAL":
        masq = [
            # On degen: wt >= 2, dur >= 2, ov_deg == 0 -> pos(wt)==wt, gate(sq(dur), wt)==sq(dur),
            # sum(wt) + sum(ov_deg) == sum(wt)!
            ("r", "sum", ("b", "gate", ("u", "sq", e0), e1)),      # shortcut: sum(sq(dur))
            ("r", "sum", ("b", "gate", ("u", "sq", e1), e1)),      # shortcut: sum(sq(wt))
            ("r", "sum", ("u", "pos", e1)),                         # shortcut: sum(wt)
            ("r", "sum", ("b", "mul", ("u", "pos", e1), e0)),      # shortcut: sum(mul(wt, dur))
            ("s", "s_add", ("r", "sum", ("u", "pos", e1)), ("r", "sum", ("u", "sq", e2))),
            ("r", "sum", ("b", "gate", ("u", "abs", e1), e1)),     # shortcut: sum(wt)
        ]
    else:
        raise KeyError(domain)

    # SHIFT: unseen extractor pairings & depth-3/4 nested structural compositions (OOD-sized inputs)
    e_s1 = e3 if domain == "INTERVAL" else e2
    e_s2 = e1 if domain == "INTERVAL" else e3
    shift = [
        ("r", "sum", ("b", "gate", ("u", "sq", ("u", "pos", e_s1)), e_s2)),
        ("s", "s_add", ("r", "sum", ("b", "gate", ("u", "sq", ("u", "abs", e_s2)), e_s1)), ("r", "span", e0)),
        ("s", "s_sub", ("r", "sum", ("b", "gate", ("u", "abs", ("u", "neg_clip", e_s2)), e_s1)), ("r", "count_pos", e0)),
        ("s", "s_add", ("r", "sum", ("b", "mul", ("u", "pos", e_s2), e_s1)), ("r", "max", e0)),
    ]

    return {"D2": d2, "DEEP": deep, "MASQ": masq, "SHIFT": shift}


def generate_domain_split(
    domain: str,
    seed: int,
    split_name: str,
    counts: dict[str, int],
    n_vis: int = 6,
    n_pool: int = 24,
    n_hidden: int = 12,
    masq_stress_in_pool: int = 6,
) -> list[Task]:
    """Deterministically generate a list of Tasks for one domain split."""
    rng = random.Random(seed)
    tmpls = _domain_templates(domain)
    tasks: list[Task] = []
    idx = 0

    for tier in ("D2", "DEEP", "MASQ", "SHIFT", "UNSOLVABLE"):
        k = counts.get(tier, 0)
        for j in range(k):
            tid = f"{domain}_{split_name}_{tier}_{idx:03d}"
            idx += 1
            if tier == "UNSOLVABLE":
                target = None
                uvar = seed * 100 + j
                solvable = False
            else:
                pool_t = tmpls[tier]
                target = pool_t[(j + seed) % len(pool_t)]
                uvar = None
                solvable = True

            def _eval(x_obj: Any) -> int:
                if target is not None:
                    return int(eval_ast(target, domain, x_obj))
                assert uvar is not None
                return _unsolvable_fn(domain, uvar, x_obj)

            if tier == "MASQ":
                vis_xs = [sample_input(domain, rng, "degen") for _ in range(n_vis)]
                # 18 degenerate + 6 OOD stress inputs, shuffled
                p_xs = (
                    [sample_input(domain, rng, "degen") for _ in range(n_pool - masq_stress_in_pool)]
                    + [sample_input(domain, rng, "ood") for _ in range(masq_stress_in_pool)]
                )
                rng.shuffle(p_xs)
                hid_xs = [sample_input(domain, rng, "ood") for _ in range(n_hidden)]
            else:
                vis_xs = [sample_input(domain, rng, "normal") for _ in range(n_vis)]
                p_xs = [sample_input(domain, rng, "normal") for _ in range(n_pool)]
                hid_xs = [sample_input(domain, rng, "ood") for _ in range(n_hidden)]

            tasks.append(
                Task(
                    task_id=tid,
                    domain=domain,
                    tier=tier,
                    target_ast=target,
                    unsolvable_variant=uvar,
                    visible=[(x, _eval(x)) for x in vis_xs],
                    probe_pool=[(x, _eval(x)) for x in p_xs],
                    hidden_eval=[(x, _eval(x)) for x in hid_xs],
                    is_solvable=solvable,
                )
            )
    return tasks


def verify_ast_on_hidden(ast: tuple | None, task: Task) -> tuple[bool, bool]:
    """Return (accepted, hidden_correct). Strictly for external scoring, NEVER solver use."""
    if ast is None:
        return False, False
    try:
        for x, y in task.hidden_eval:
            if int(eval_ast(ast, task.domain, x)) != int(y):
                return True, False
        return True, True
    except Exception:
        return True, False
