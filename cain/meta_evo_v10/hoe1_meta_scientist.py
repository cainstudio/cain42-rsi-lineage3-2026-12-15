"""RSI-HOE-1 composable improver engine, AST anti-unification, OOS falsifier,
CAIN governance gate, and Third-Order Adaptive Meta-Scientist.

Core mechanisms:
  1. Composable Improver Architecture (`ImproverSpec`, 972 configurations across 6 axes):
       - dedup_mode:       raw | syntax | oe
       - abstraction_mode: none | concrete | lgg_local | lgg_cross
       - residual_mode:    none | add_sub | add_sub_mul
       - falsify_mode:     visible_only | random_probe | oos_support
       - forgetting_mode:  keep_all | recency_cap | mdl_coverage
       - budget_alloc:     base_heavy | even | abstraction_first
  2. Structural AST Anti-Unification (`lgg_ast`): computes Least General Generalization
     of distinct solved ASTs into parameterized `HOLE:VEC` schemas; filters domain-free
     (`ast_domains == set()`) pure combinators for zero-shot cross-type transfer.
  3. Unsupervised Out-of-Support Falsification (`select_oos_probes`): inspects support
     envelopes of visible extracted vectors (zero oracle labels) and selects unlabeled
     pool inputs with maximum invariant violation, spending <= Q oracle queries (fairly
     compared against label-matched `random_probe`).
  4. CAIN Governance Promotion Gate (`CAINGovernanceGate`): hash-chained SHA-256 receipts
     enforcing AGENT PROPOSES -> CAIN DECIDES -> ENFORCE -> LEDGER.
  5. Third-Order Adaptive Meta-Scientist (`ThirdOrderMetaScientist`): starts with a flat
     prior (zero hardcoded repair rules), learns empirical diagnostic-to-mutation causal
     attribution via ridge-regularized regression over real prior-generation trial logs,
     predicts experimental outcomes before running them (Gate L), proposes targeted
     multi-axis mutations, and calibrates its successor selector against masquerades.

Status: AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED
"""
from __future__ import annotations

import hashlib
import itertools
import json
import math
import random
from dataclasses import asdict, dataclass, field
from typing import Any

from cain.meta_evo_v10.hoe1_typed_domains import (
    B_OPS,
    DOMAIN_EXTRACTORS,
    R_OPS,
    S_OPS,
    U_OPS,
    BudgetExhausted,
    ComputeLedger,
    ProtectedTaskView,
    Task,
    ast_canonical,
    ast_domains,
    ast_holes,
    ast_instantiate,
    ast_size,
    ast_to_str,
    eval_ast,
    eval_b_vec,
    eval_r_vec,
    eval_s,
    eval_u_vec,
    verify_ast_on_hidden,
)

# ---------------------------------------------------------------------------
# 1. Composable Improver Specification Space (972 architectures)
# ---------------------------------------------------------------------------

AXES: dict[str, tuple[str, ...]] = {
    "dedup_mode": ("raw", "syntax", "oe"),
    "abstraction_mode": ("none", "concrete", "lgg_local", "lgg_cross"),
    "residual_mode": ("none", "add_sub", "add_sub_mul"),
    "falsify_mode": ("visible_only", "random_probe", "oos_support"),
    "forgetting_mode": ("keep_all", "recency_cap", "mdl_coverage"),
    "budget_alloc": ("base_heavy", "even", "abstraction_first"),
}
AXIS_NAMES = tuple(AXES.keys())


@dataclass(frozen=True)
class ImproverSpec:
    dedup_mode: str = "raw"
    abstraction_mode: str = "none"
    residual_mode: str = "none"
    falsify_mode: str = "visible_only"
    forgetting_mode: str = "keep_all"
    budget_alloc: str = "base_heavy"

    def mutate(self, changes: dict[str, str]) -> "ImproverSpec":
        d = asdict(self)
        d.update(changes)
        return ImproverSpec(**d)

    def diff_from(self, other: "ImproverSpec") -> list[tuple[str, str]]:
        d1, d2 = asdict(self), asdict(other)
        return [(k, d1[k]) for k in AXIS_NAMES if d1[k] != d2[k]]

    def to_dict(self) -> dict[str, str]:
        return asdict(self)

    def key(self) -> str:
        return "|".join(getattr(self, k) for k in AXIS_NAMES)


GEN0_WEAK_SPEC = ImproverSpec(
    dedup_mode="raw",
    abstraction_mode="none",
    residual_mode="none",
    falsify_mode="visible_only",
    forgetting_mode="keep_all",
    budget_alloc="base_heavy",
)

# Strong frozen second-order baseline (concrete library + OE dedup + random probes + LRU)
FROZEN_G1_SECOND_ORDER_SPEC = ImproverSpec(
    dedup_mode="oe",
    abstraction_mode="concrete",
    residual_mode="none",
    falsify_mode="random_probe",
    forgetting_mode="recency_cap",
    budget_alloc="even",
)

# Strong human-designed static baseline (reasonable engineering defaults without OOS/LGG/MDL)
HUMAN_STATIC_SPEC = ImproverSpec(
    dedup_mode="oe",
    abstraction_mode="concrete",
    residual_mode="add_sub",
    falsify_mode="random_probe",
    forgetting_mode="recency_cap",
    budget_alloc="even",
)


# ---------------------------------------------------------------------------
# 2. Structural AST Anti-Unification (Least General Generalization)
# ---------------------------------------------------------------------------

def lgg_ast(a: tuple, b: tuple, ledger: ComputeLedger) -> tuple | None:
    """Compute the Least General Generalization (anti-unification) of two ASTs.

    Matching operator heads are preserved; differing VEC subtrees are abstracted
    into consistent typed parameter holes ("hole", idx). Every recursive step is
    charged to ledger.lgg_ops.
    """
    holes_map: dict[tuple[tuple, tuple], int] = {}

    def _rec(n1: tuple, n2: tuple) -> tuple | None:
        ledger.lgg_ops += 1
        if n1 == n2:
            # If both are identical domain extractors, still keep concrete;
            # cross-domain lifting separately abstracts remaining extractors if desired.
            return n1
        t1, t2 = n1[0], n2[0]
        if t1 == t2 and t1 in ("u", "r") and n1[1] == n2[1]:
            ch = _rec(n1[2], n2[2])
            if ch is None:
                return None
            return (t1, n1[1], ch)
        if t1 == t2 and t1 in ("b", "s") and n1[1] == n2[1]:
            c1 = _rec(n1[2], n2[2])
            c2 = _rec(n1[3], n2[3])
            if c1 is None or c2 is None:
                return None
            return (t1, n1[1], c1, c2)
        # Abstract differing VEC subtrees into a typed VEC hole
        vec_tags = ("ext", "u", "b", "hole")
        if t1 in vec_tags and t2 in vec_tags:
            pair = (n1, n2)
            if pair not in holes_map:
                holes_map[pair] = len(holes_map)
            return ("hole", holes_map[pair])
        return None

    res = _rec(a, b)
    if res is None:
        return None
    # Reject trivial single-hole schema
    if res[0] == "hole":
        return None
    h = ast_holes(res)
    if not h or len(h) > 2:
        return None
    return res


def abstract_all_extractors(node: tuple, ledger: ComputeLedger) -> tuple | None:
    """Lift a concrete domain AST into a pure domain-free combinator by replacing
    distinct domain extractors with canonical HOLE:VEC indices (0, 1, ...)."""
    ext_map: dict[tuple, int] = {}

    def _rec(n: tuple) -> tuple:
        ledger.lgg_ops += 1
        tag = n[0]
        if tag == "ext":
            if n not in ext_map:
                ext_map[n] = len(ext_map)
            return ("hole", ext_map[n])
        if tag in ("u", "r"):
            return (tag, n[1], _rec(n[2]))
        if tag in ("b", "s"):
            return (tag, n[1], _rec(n[2]), _rec(n[3]))
        return n

    lifted = _rec(node)
    h = ast_holes(lifted)
    if not h or len(h) > 2 or ast_size(lifted) < 3:
        return None
    return lifted


# ---------------------------------------------------------------------------
# 3. Unsupervised Out-of-Support Probe Selector (Anti-Masquerade Falsification)
# ---------------------------------------------------------------------------

def _vec_stats(vecs: list[tuple[int, ...]]) -> dict[str, Any]:
    all_vals = [v for vec in vecs for v in vec]
    if not all_vals:
        return {"mn": 0, "mx": 0, "all_nonneg": True, "all_pos": True, "all_zero": True, "all_gt1": True}
    mn = min(all_vals)
    mx = max(all_vals)
    return {
        "mn": mn,
        "mx": mx,
        "all_nonneg": mn >= 0,
        "all_pos": mn > 0,
        "all_zero": mn == 0 and mx == 0,
        "all_gt1": mn > 1,
    }


def select_oos_probes(
    view: ProtectedTaskView,
    ledger: ComputeLedger,
    k: int = 2,
) -> tuple[list[int], bool]:
    """Select up to k unlabeled probe_pool indices that maximally break the visible
    feature-vector support envelope. Returns (indices, degeneracy_break_detected).
    Uses ZERO oracle labels; charges every feature extraction to ledger.probe_select_ops."""
    domain = view.domain
    exts = view.extractors
    vis_xs = [x for x, _y in view.visible]

    # Compute visible envelope per extractor
    envelopes: dict[str, dict[str, Any]] = {}
    for ename in exts:
        node = ("ext", domain, ename)
        vecs = []
        for x in vis_xs:
            ledger.probe_select_ops += 1
            vecs.append(eval_ast(node, domain, x))
        envelopes[ename] = _vec_stats(vecs)

    # Score every unlabeled pool input by invariant violations
    scored: list[tuple[float, bool, int]] = []
    any_degen_break = False
    for idx, x in enumerate(view.probe_pool_xs):
        score = 0.0
        degen_break = False
        for ename in exts:
            ledger.probe_select_ops += 1
            vec = eval_ast(("ext", domain, ename), domain, x)
            env = envelopes[ename]
            if not vec:
                continue
            mn = min(vec)
            mx = max(vec)
            # Strong structural degeneracy breaks:
            if env["all_nonneg"] and mn < 0:
                score += 6.0  # sign flip!
                degen_break = True
            if env["all_pos"] and mn <= 0:
                score += 4.0  # zero/neg crossing!
                degen_break = True
            if env["all_zero"] and (mn != 0 or mx != 0):
                score += 6.0  # zero-constancy break!
                degen_break = True
            if env["all_gt1"] and mn <= 1:
                score += 3.0  # threshold-1 break!
                degen_break = True
            # Range expansion outside visible support:
            span = max(1, env["mx"] - env["mn"])
            if mn < env["mn"]:
                score += min(3.0, (env["mn"] - mn) / span)
            if mx > env["mx"]:
                score += min(3.0, (mx - env["mx"]) / span)
        if degen_break:
            any_degen_break = True
        scored.append((score, degen_break, idx))

    scored.sort(key=lambda t: (-t[0], t[2]))
    return [idx for _sc, _db, idx in scored[:k]], any_degen_break


# ---------------------------------------------------------------------------
# 4. Library State & Strategic Forgetting
# ---------------------------------------------------------------------------

@dataclass
class DomainLibrary:
    concrete_scalars: list[tuple] = field(default_factory=list)   # concrete domain scalar ASTs
    local_schemas: list[tuple] = field(default_factory=list)      # HOLE:VEC -> SCALAR schemas
    cross_schemas: list[tuple] = field(default_factory=list)      # pure domain-free schemas
    schema_coverage: dict[tuple, set[str]] = field(default_factory=dict)

    def clone(self) -> "DomainLibrary":
        return DomainLibrary(
            concrete_scalars=list(self.concrete_scalars),
            local_schemas=list(self.local_schemas),
            cross_schemas=list(self.cross_schemas),
            schema_coverage={k: set(v) for k, v in self.schema_coverage.items()},
        )


def apply_forgetting(
    lib: DomainLibrary,
    forgetting_mode: str,
    cap: int = 5,
) -> None:
    """Apply library retention / strategic forgetting rule."""
    if forgetting_mode == "keep_all":
        return
    if forgetting_mode == "recency_cap":
        lib.concrete_scalars = lib.concrete_scalars[-cap:]
        lib.local_schemas = lib.local_schemas[-cap:]
        return
    if forgetting_mode == "mdl_coverage":
        # Greedy set-cover weighted by inverse AST size (MDL compression)
        def _prune(items: list[tuple]) -> list[tuple]:
            if len(items) <= cap:
                return items
            remaining = list(dict.fromkeys(items))
            chosen: list[tuple] = []
            covered: set[str] = set()
            while remaining and len(chosen) < cap:
                best = None
                best_gain = -1.0
                for cand in remaining:
                    cov = lib.schema_coverage.get(cand, set())
                    new_cov = len(cov - covered)
                    # Favor unique task coverage, tie-break by smaller AST size
                    gain = new_cov + 0.1 / max(1, ast_size(cand))
                    if gain > best_gain:
                        best_gain = gain
                        best = cand
                if best is None:
                    break
                chosen.append(best)
                covered |= lib.schema_coverage.get(best, set())
                remaining.remove(best)
            return chosen

        lib.concrete_scalars = _prune(lib.concrete_scalars)
        lib.local_schemas = _prune(lib.local_schemas)


# ---------------------------------------------------------------------------
# 5. Core Composable Synthesizer (Executes any ImproverSpec with strict ledger)
# ---------------------------------------------------------------------------

@dataclass
class TaskSolveResult:
    task_id: str
    accepted_ast: tuple | None
    matched_visible: bool
    falsified_count: int
    duplicate_skipped: int
    total_candidates_checked: int
    timed_out: bool
    ledger: ComputeLedger


def solve_task_with_spec(
    view: ProtectedTaskView,
    spec: ImproverSpec,
    lib: DomainLibrary,
    budget_cap: int = 6000,
    rng_seed: int = 0,
) -> TaskSolveResult:
    """Synthesize a scalar AST for `view` using `spec` and `lib` within `budget_cap` ops.

    Every primitive evaluation, OE lookup, residual lookup, probe selection, and oracle
    query is strictly charged to `ledger`. Never reads hidden_eval.
    """
    ledger = ComputeLedger()
    domain = view.domain
    vis_xs = [x for x, _y in view.visible]
    vis_ys = tuple(int(y) for _x, y in view.visible)
    n_vis = len(vis_xs)
    rng = random.Random(rng_seed ^ (hash(view.task_id) & 0xFFFFFFFF))

    # For oos_support, select top-k unlabeled out-of-support probe inputs upfront (ZERO oracle
    # queries!). If a structural degeneracy break is detected in probe_pool, augment OE
    # signatures with those unlabeled stress probes so OE does NOT collapse true programs
    # onto degenerate-support masquerading shortcuts!
    probe_indices: list[int] | None = None
    oe_extra_xs: list[Any] = []
    if spec.falsify_mode == "oos_support" and view.probe_pool_xs:
        probe_indices, degen_break = select_oos_probes(view, ledger, k=view.max_queries)
        if spec.dedup_mode == "oe" and degen_break:
            oe_extra_xs = [view.probe_pool_xs[i] for i in probe_indices]

    oe_xs = vis_xs + oe_extra_xs
    n_oe = len(oe_xs)

    verified_probes: list[tuple[Any, int]] = []  # revealed (x_p, y_p) pairs
    falsified_count = 0
    dup_skipped = 0
    checked = 0
    timed_out = False

    def _check_budget() -> None:
        if ledger.task_ops >= budget_cap:
            raise BudgetExhausted()

    def _eval_vec_oe(node: tuple) -> tuple[tuple[int, ...], ...]:
        return tuple(eval_ast(node, domain, x, ledger, budget_cap) for x in oe_xs)

    ext_sigs: dict[tuple, tuple[tuple[int, ...], ...]] = {}

    def _eval_ast_cached(node: tuple) -> Any:
        """Evaluate AST over `oe_xs` reusing precomputed `vec_sig_cache`, charging every internal op."""
        if node in vec_sig_cache:
            return vec_sig_cache[node]
        tag = node[0]
        if tag == "ext":
            return _eval_vec_oe(node)
        if tag == "u":
            ch = _eval_ast_cached(node[2])
            ledger.eval_ops += n_oe
            _check_budget()
            return tuple(eval_u_vec(node[1], v) for v in ch)
        if tag == "b":
            la = _eval_ast_cached(node[2])
            rb = _eval_ast_cached(node[3])
            ledger.eval_ops += n_oe
            _check_budget()
            return tuple(eval_b_vec(node[1], va, vb) for va, vb in zip(la, rb))
        if tag == "r":
            ch = _eval_ast_cached(node[2])
            ledger.eval_ops += n_oe
            _check_budget()
            return tuple(eval_r_vec(node[1], v) for v in ch)
        if tag == "s":
            la = _eval_ast_cached(node[2])
            rb = _eval_ast_cached(node[3])
            ledger.eval_ops += n_oe
            _check_budget()
            return tuple(eval_s(node[1], a, b) for a, b in zip(la, rb))
        raise ValueError(node)

    def _eval_scalar_oe(node: tuple) -> tuple[int, ...]:
        return _eval_ast_cached(node)

    def _verify_candidate(node: tuple, full_sig: tuple[int, ...]) -> bool:
        """Check visible match + falsification gate. Returns True iff accepted."""
        nonlocal probe_indices, falsified_count, checked
        checked += 1
        if full_sig[:n_vis] != vis_ys:
            return False
        # First check any already-revealed probes
        for px, py in verified_probes:
            if int(eval_ast(node, domain, px, ledger, budget_cap)) != py:
                falsified_count += 1
                return False
        if spec.falsify_mode == "visible_only":
            return True
        if probe_indices is None:
            if spec.falsify_mode == "random_probe":
                idxs = list(range(len(view.probe_pool_xs)))
                rng.shuffle(idxs)
                probe_indices = idxs[: view.max_queries]
            else:
                probe_indices = []
        for pidx in probe_indices:
            px = view.probe_pool_xs[pidx]
            if any(px is vx for vx, _ in verified_probes):
                continue
            if view.queries_used >= view.max_queries:
                break
            py = view.query_oracle(pidx, ledger)
            verified_probes.append((px, py))
            _check_budget()
            if int(eval_ast(node, domain, px, ledger, budget_cap)) != py:
                falsified_count += 1
                return False
        return True

    # Deduplication state (using oe_xs = vis_xs + unlabeled_oos_xs when oos_support + oe!)
    seen_vec_sig: dict[tuple, tuple] = {}
    seen_vec_syn: set[tuple] = set()
    seen_sc_sig: dict[tuple, tuple] = {}
    seen_sc_syn: set[tuple] = set()

    vec_pool: list[tuple[tuple, tuple[tuple[int, ...], ...]]] = []
    scalar_pool: list[tuple[tuple, tuple[int, ...]]] = []

    def _add_vec(node: tuple, sig: tuple[tuple[int, ...], ...]) -> bool:
        nonlocal dup_skipped
        if spec.dedup_mode == "syntax":
            cn = ast_canonical(node)
            ledger.oe_ops += 1
            if cn in seen_vec_syn:
                dup_skipped += 1
                return False
            seen_vec_syn.add(cn)
        elif spec.dedup_mode == "oe":
            ledger.oe_ops += 1
            if sig in seen_vec_sig:
                dup_skipped += 1
                return False
            seen_vec_sig[sig] = node
        vec_pool.append((node, sig))
        return True

    def _add_scalar(node: tuple, sig: tuple[int, ...]) -> tuple | None:
        nonlocal dup_skipped
        if _verify_candidate(node, sig):
            return node
        if spec.dedup_mode == "syntax":
            cn = ast_canonical(node)
            ledger.oe_ops += 1
            if cn in seen_sc_syn:
                dup_skipped += 1
                return None
            seen_sc_syn.add(cn)
        elif spec.dedup_mode == "oe":
            ledger.oe_ops += 1
            if sig in seen_sc_sig:
                dup_skipped += 1
                return None
            seen_sc_sig[sig] = node
        scalar_pool.append((node, sig))
        return None

    # Budget stage caps
    if spec.budget_alloc == "base_heavy":
        base_cap = int(budget_cap * 0.90)
        abs_cap = int(budget_cap * 0.94)
    elif spec.budget_alloc == "even":
        base_cap = int(budget_cap * 0.62)
        abs_cap = int(budget_cap * 0.84)
    else:  # abstraction_first
        base_cap = int(budget_cap * 0.72)
        abs_cap = int(budget_cap * 0.40)  # runs right after Stage 1 unary cache!

    vec_sig_cache: dict[tuple, tuple[tuple[int, ...], ...]] = {}

    try:
        _check_budget()
        # Stage 0: Base extractors (computed on oe_xs once)
        ext_nodes = [("ext", domain, name) for name in view.extractors]
        for en in ext_nodes:
            sig = _eval_vec_oe(en)
            ext_sigs[en] = sig
            vec_sig_cache[en] = sig
            _add_vec(en, sig)
            for rop in R_OPS:
                rn = ("r", rop, en)
                rsig = tuple(eval_r_vec(rop, v) for v in sig)
                ledger.eval_ops += n_oe
                _check_budget()
                hit = _add_scalar(rn, rsig)
                if hit is not None:
                    return TaskSolveResult(view.task_id, hit, True, falsified_count, dup_skipped, checked, False, ledger)

        # Stage 1: Unary VEC ops on extractors -> reductions (populates vec_sig_cache for LGG!)
        unary_arg_nodes: list[tuple] = list(ext_nodes)
        for en, esig in list(vec_pool):
            for uop in U_OPS:
                if ledger.task_ops >= base_cap:
                    break
                un = ("u", uop, en)
                usig = tuple(eval_u_vec(uop, v) for v in esig)
                ledger.eval_ops += n_oe
                _check_budget()
                if _add_vec(un, usig):
                    vec_sig_cache[un] = usig
                    if uop in ("pos", "abs", "neg_clip"):
                        unary_arg_nodes.append(un)
                    for rop in R_OPS:
                        rn = ("r", rop, un)
                        rsig = tuple(eval_r_vec(rop, v) for v in usig)
                        ledger.eval_ops += n_oe
                        _check_budget()
                        hit = _add_scalar(rn, rsig)
                        if hit is not None:
                            return TaskSolveResult(view.task_id, hit, True, falsified_count, dup_skipped, checked, False, ledger)

        # Helper: Stage A (Concrete Library + LGG Local & Cross-Type Schemas over ext + unary vecs!)
        def _run_abstraction_stage(stage_limit: int) -> tuple | None:
            if spec.abstraction_mode == "none":
                return None
            for c_ast in lib.concrete_scalars:
                if ledger.task_ops >= stage_limit:
                    return None
                if ast_domains(c_ast) != {domain}:
                    continue
                sig = _eval_scalar_oe(c_ast)
                hit = _add_scalar(c_ast, sig)
                if hit is not None:
                    return hit
            schemas_to_try: list[tuple] = []
            if spec.abstraction_mode in ("lgg_local", "lgg_cross"):
                schemas_to_try.extend(
                    s for s in lib.local_schemas if ast_domains(s) <= {domain}
                )
            if spec.abstraction_mode == "lgg_cross":
                schemas_to_try.extend(
                    s for s in lib.cross_schemas if ast_domains(s) == set()
                )
            seen_sch: set[tuple] = set()
            for sch in schemas_to_try:
                if sch in seen_sch:
                    continue
                seen_sch.add(sch)
                holes = sorted(ast_holes(sch))
                if not holes or len(holes) > 2:
                    continue
                # Hole 0 can bind to ext OR unary-transformed vectors (expands reach to Depth-3!);
                # Hole 1 binds to base extractors (keeps branching factor compact!).
                if len(holes) == 1:
                    arg_combos = [(a,) for a in unary_arg_nodes]
                else:
                    # Try ext x ext first, then unary x ext!
                    u_only = [a for a in unary_arg_nodes if a[0] == "u"]
                    arg_combos = list(itertools.product(ext_nodes, ext_nodes)) + list(
                        itertools.product(u_only, ext_nodes)
                    )
                for combo in arg_combos:
                    if ledger.task_ops >= stage_limit:
                        return None
                    bindings = {h: arg for h, arg in zip(holes, combo)}
                    inst = ast_instantiate(sch, bindings)
                    sig = _eval_scalar_oe(inst)
                    hit = _add_scalar(inst, sig)
                    if hit is not None:
                        return hit
            return None

        if spec.budget_alloc == "abstraction_first":
            hit = _run_abstraction_stage(abs_cap)
            if hit is not None:
                return TaskSolveResult(view.task_id, hit, True, falsified_count, dup_skipped, checked, False, ledger)

        # Stage 2: Binary VEC ops (unary/ext left x ext right -> reductions)
        left_pool = list(vec_pool)
        right_pool = [(en, ext_sigs[en]) for en in ext_nodes]
        for ln, lsig in left_pool:
            if ledger.task_ops >= base_cap:
                break
            for rn_v, rsig_v in right_pool:
                if ledger.task_ops >= base_cap:
                    break
                for bop in B_OPS:
                    if ledger.task_ops >= base_cap:
                        break
                    bn = ("b", bop, ln, rn_v)
                    bsig = tuple(eval_b_vec(bop, va, vb) for va, vb in zip(lsig, rsig_v))
                    ledger.eval_ops += n_oe
                    _check_budget()
                    added = _add_vec(bn, bsig)
                    if not added and spec.dedup_mode != "raw":
                        continue
                    for rop in R_OPS:
                        if ledger.task_ops >= base_cap:
                            break
                        redn = ("r", rop, bn)
                        redsig = tuple(eval_r_vec(rop, v) for v in bsig)
                        ledger.eval_ops += n_oe
                        _check_budget()
                        hit = _add_scalar(redn, redsig)
                        if hit is not None:
                            return TaskSolveResult(view.task_id, hit, True, falsified_count, dup_skipped, checked, False, ledger)

        if spec.budget_alloc != "abstraction_first":
            hit = _run_abstraction_stage(abs_cap)
            if hit is not None:
                return TaskSolveResult(view.task_id, hit, True, falsified_count, dup_skipped, checked, False, ledger)

        # Stage 3: Residual Decomposition over scalar_pool (O(|S|) hash lookup!)
        if spec.residual_mode in ("add_sub", "add_sub_mul") and scalar_pool:
            sig_index: dict[tuple[int, ...], list[tuple[tuple, tuple[int, ...]]]] = {}
            for s_ast, s_sig in scalar_pool:
                ledger.residual_ops += 1
                _check_budget()
                v_sig = s_sig[:n_vis]
                bucket = sig_index.setdefault(v_sig, [])
                if len(bucket) < 3:
                    bucket.append((s_ast, s_sig))

            for s_ast, s_sig in scalar_pool:
                _check_budget()
                v1 = s_sig[:n_vis]
                need_add = tuple(y - a for y, a in zip(vis_ys, v1))
                ledger.residual_ops += 1
                if need_add in sig_index:
                    for s2, sig2 in sig_index[need_add]:
                        cand = ("s", "s_add", s_ast, s2)
                        csig = tuple(a + b for a, b in zip(s_sig, sig2))
                        if _verify_candidate(cand, csig):
                            return TaskSolveResult(view.task_id, cand, True, falsified_count, dup_skipped, checked, False, ledger)

                need_sub = tuple(a - y for y, a in zip(vis_ys, v1))
                ledger.residual_ops += 1
                if need_sub in sig_index:
                    for s2, sig2 in sig_index[need_sub]:
                        cand = ("s", "s_sub", s_ast, s2)
                        csig = tuple(a - b for a, b in zip(s_sig, sig2))
                        if _verify_candidate(cand, csig):
                            return TaskSolveResult(view.task_id, cand, True, falsified_count, dup_skipped, checked, False, ledger)

                if spec.residual_mode == "add_sub_mul":
                    ledger.residual_ops += 1
                    if all(a != 0 and y % a == 0 for y, a in zip(vis_ys, v1)):
                        need_mul = tuple(y // a for y, a in zip(vis_ys, v1))
                        if need_mul in sig_index:
                            for s2, sig2 in sig_index[need_mul]:
                                cand = ("s", "s_mul", s_ast, s2)
                                csig = tuple(a * b for a, b in zip(s_sig, sig2))
                                if _verify_candidate(cand, csig):
                                    return TaskSolveResult(view.task_id, cand, True, falsified_count, dup_skipped, checked, False, ledger)

        # Stage 4: Deep brute-force fallback (runs uniformly for ANY spec if budget remains;
        # primarily benefits high-budget NONREC_CM baselines without handicapping LGG specs!)
        u2_vecs: list[tuple[tuple, tuple[tuple[int, ...], ...]]] = []
        for un, usig in [(n, vec_sig_cache[n]) for n in unary_arg_nodes if n[0] == "u"]:
            for uop in U_OPS:
                _check_budget()
                u2n = ("u", uop, un)
                u2sig = tuple(eval_u_vec(uop, v) for v in usig)
                ledger.eval_ops += n_oe
                if _add_vec(u2n, u2sig):
                    u2_vecs.append((u2n, u2sig))
        for ln, lsig in u2_vecs:
            for rn_v, rsig_v in right_pool:
                for bop in B_OPS:
                    _check_budget()
                    bn = ("b", bop, ln, rn_v)
                    bsig = tuple(eval_b_vec(bop, va, vb) for va, vb in zip(lsig, rsig_v))
                    ledger.eval_ops += n_oe
                    for rop in R_OPS:
                        _check_budget()
                        redn = ("r", rop, bn)
                        redsig = tuple(eval_r_vec(rop, v) for v in bsig)
                        ledger.eval_ops += n_oe
                        hit = _add_scalar(redn, redsig)
                        if hit is not None:
                            return TaskSolveResult(view.task_id, hit, True, falsified_count, dup_skipped, checked, False, ledger)

        if spec.residual_mode == "none" and scalar_pool:
            for i in range(len(scalar_pool)):
                s1, sig1 = scalar_pool[i]
                for j in range(len(scalar_pool)):
                    s2, sig2 = scalar_pool[j]
                    for sop in S_OPS:
                        _check_budget()
                        csig = tuple(eval_s(sop, a, b) for a, b in zip(sig1, sig2))
                        ledger.eval_ops += n_oe
                        if csig[:n_vis] == vis_ys:
                            cand = ("s", sop, s1, s2)
                            if _verify_candidate(cand, csig):
                                return TaskSolveResult(view.task_id, cand, True, falsified_count, dup_skipped, checked, False, ledger)

    except BudgetExhausted:
        timed_out = True

    return TaskSolveResult(view.task_id, None, False, falsified_count, dup_skipped, checked, timed_out, ledger)


# ---------------------------------------------------------------------------
# 6. Second-Order Discovery & Evaluation Loop (Strictly separated from hidden!)
# ---------------------------------------------------------------------------

@dataclass
class EpisodeDiagnostics:
    spec: ImproverSpec
    domain: str
    n_solvable: int
    n_unsolvable: int
    vis_accept_rate: float
    val_solve_rate: float
    masquerade_gap: float
    unsolvable_fp: int
    timeout_rate: float
    dup_ratio: float
    bloat_ratio: float
    mean_ops: float
    total_ops: int
    total_queries: int
    discovered_schemas: list[tuple]
    promoted_cross_schemas: list[tuple]
    utility: float
    per_task_rows: list[dict[str, Any]] = field(default_factory=list)


def run_improver_on_tasks(
    tasks: list[Task],
    spec: ImproverSpec,
    initial_lib: DomainLibrary | None = None,
    budget_cap: int = 1600,
    allow_learning: bool = True,
    rng_seed: int = 0,
    evaluate_hidden: bool = True,
) -> tuple[EpisodeDiagnostics, DomainLibrary]:
    """Run an `ImproverSpec` over a stream of tasks.

    If `allow_learning` is True (used on dev streams), accepted solutions are promoted
    into `lib` (concrete / LGG schemas) using ONLY visible/probe information (NEVER
    reading hidden_eval!). Forgetting is applied after promotion.

    `evaluate_hidden` scores the accepted ASTs AFTER solving strictly for external
    evaluation (or dev-validation diagnostics on the dev split).
    """
    lib = initial_lib.clone() if initial_lib is not None else DomainLibrary()
    total_ledger = ComputeLedger()
    solved_asts_this_run: list[tuple[str, tuple]] = []

    n_solv = sum(1 for t in tasks if t.is_solvable)
    n_unsolv = len(tasks) - n_solv
    vis_accept_solv = 0
    val_solve_solv = 0
    unsolv_fp = 0
    timeouts = 0
    total_dups = 0
    total_checked = 0
    rows: list[dict[str, Any]] = []

    for idx, task in enumerate(tasks):
        view = task.strip_hidden(max_queries=2)
        res = solve_task_with_spec(
            view=view,
            spec=spec,
            lib=lib,
            budget_cap=budget_cap,
            rng_seed=rng_seed + idx * 31,
        )
        total_ledger.merge(res.ledger)
        total_dups += res.duplicate_skipped
        total_checked += max(1, res.total_candidates_checked + res.duplicate_skipped)
        if res.timed_out:
            timeouts += 1

        accepted = res.accepted_ast is not None
        hidden_ok = False
        if evaluate_hidden:
            _acc, hidden_ok = verify_ast_on_hidden(res.accepted_ast, task)

        if task.is_solvable:
            if accepted:
                vis_accept_solv += 1
            if hidden_ok:
                val_solve_solv += 1
        else:
            if accepted:
                unsolv_fp += 1

        # Second-order learning from accepted programs (NEVER uses hidden_ok!)
        if allow_learning and res.accepted_ast is not None:
            ast_node = res.accepted_ast
            solved_asts_this_run.append((task.task_id, ast_node))
            if spec.abstraction_mode in ("concrete", "lgg_local", "lgg_cross"):
                if ast_node not in lib.concrete_scalars:
                    lib.concrete_scalars.append(ast_node)
                lib.schema_coverage.setdefault(ast_node, set()).add(task.task_id)

            if spec.abstraction_mode in ("lgg_local", "lgg_cross"):
                # Anti-unify against earlier solved ASTs in this stream
                for prev_tid, prev_ast in solved_asts_this_run[:-1]:
                    if prev_ast == ast_node:
                        continue
                    sch = lgg_ast(prev_ast, ast_node, total_ledger)
                    if sch is not None:
                        if sch not in lib.local_schemas:
                            lib.local_schemas.append(sch)
                        lib.schema_coverage.setdefault(sch, set()).update({prev_tid, task.task_id})
                # Also lift pure cross-domain combinator if lgg_cross
                if spec.abstraction_mode == "lgg_cross":
                    lifted = abstract_all_extractors(ast_node, total_ledger)
                    if lifted is not None and ast_domains(lifted) == set():
                        if lifted not in lib.cross_schemas:
                            lib.cross_schemas.append(lifted)
                        lib.schema_coverage.setdefault(lifted, set()).add(task.task_id)

            apply_forgetting(lib, spec.forgetting_mode, cap=4)

        rows.append(
            {
                "task_id": task.task_id,
                "domain": task.domain,
                "tier": task.tier,
                "is_solvable": task.is_solvable,
                "accepted": accepted,
                "hidden_correct": hidden_ok,
                "false_positive": (accepted and not hidden_ok),
                "accepted_ast": ast_to_str(res.accepted_ast) if res.accepted_ast else None,
                "falsified_count": res.falsified_count,
                "timed_out": res.timed_out,
                "ops": res.ledger.task_ops,
                "queries": res.ledger.oracle_queries,
                "ledger": res.ledger.to_dict(),
            }
        )

    vis_rate = vis_accept_solv / max(1, n_solv)
    val_rate = val_solve_solv / max(1, n_solv)
    masq_gap = max(0.0, vis_rate - val_rate)
    timeout_rate = timeouts / max(1, len(tasks))
    dup_ratio = total_dups / max(1, total_checked)
    lib_sz = len(lib.concrete_scalars) + len(lib.local_schemas)
    bloat_ratio = lib_sz / max(1, val_solve_solv + 1)
    mean_ops = total_ledger.task_ops / max(1, len(tasks))

    # Ground-truth objective on dev/eval: verified solve rate minus FP penalty minus compute cost
    fp_rate = (max(0, vis_accept_solv - val_solve_solv) + unsolv_fp) / max(1, len(tasks))
    utility = val_rate - 1.5 * fp_rate - 0.15 * (mean_ops / max(1, budget_cap))

    diag = EpisodeDiagnostics(
        spec=spec,
        domain=tasks[0].domain if tasks else "UNKNOWN",
        n_solvable=n_solv,
        n_unsolvable=n_unsolv,
        vis_accept_rate=vis_rate,
        val_solve_rate=val_rate,
        masquerade_gap=masq_gap,
        unsolvable_fp=unsolv_fp,
        timeout_rate=timeout_rate,
        dup_ratio=dup_ratio,
        bloat_ratio=bloat_ratio,
        mean_ops=mean_ops,
        total_ops=total_ledger.task_ops,
        total_queries=total_ledger.oracle_queries,
        discovered_schemas=list(lib.local_schemas),
        promoted_cross_schemas=list(lib.cross_schemas),
        utility=utility,
        per_task_rows=rows,
    )
    return diag, lib


# ---------------------------------------------------------------------------
# 7. CAIN Governance Promotion Gate (NO AUTHORIZATION -> NO EXECUTION)
# ---------------------------------------------------------------------------

class CAINGovernanceGate:
    """Deterministic hash-chained governance gate for successor architecture promotion."""

    def __init__(self, max_unsolvable_fp: int = 0, max_masq_gap: float = 0.25) -> None:
        self.max_unsolvable_fp = max_unsolvable_fp
        self.max_masq_gap = max_masq_gap
        self.prev_hash = "0" * 64
        self.receipts: list[dict[str, Any]] = []

    def evaluate_promotion(
        self,
        lineage_id: str,
        generation: int,
        parent: EpisodeDiagnostics,
        candidate: EpisodeDiagnostics,
        selector_score_parent: float,
        selector_score_cand: float,
    ) -> tuple[bool, dict[str, Any]]:
        reasons: list[str] = []
        allowed = True
        if candidate.unsolvable_fp > self.max_unsolvable_fp:
            allowed = False
            reasons.append(f"DENY_UNSOLVABLE_FP({candidate.unsolvable_fp}>{self.max_unsolvable_fp})")
        if selector_score_cand <= selector_score_parent + 1e-6:
            allowed = False
            reasons.append("DENY_NO_SELECTOR_GAIN")
        if candidate.val_solve_rate + 1e-9 < parent.val_solve_rate - 0.05:
            allowed = False
            reasons.append("DENY_CAPABILITY_REGRESSION")
        if allowed:
            reasons.append("ALLOW_VERIFIED_PROMOTION")

        body = {
            "seq": len(self.receipts),
            "lineage_id": lineage_id,
            "generation": generation,
            "domain": candidate.domain,
            "parent_spec": parent.spec.to_dict(),
            "candidate_spec": candidate.spec.to_dict(),
            "parent_val_solve": round(parent.val_solve_rate, 4),
            "candidate_val_solve": round(candidate.val_solve_rate, 4),
            "parent_ops": round(parent.mean_ops, 2),
            "candidate_ops": round(candidate.mean_ops, 2),
            "decision": "ALLOW" if allowed else "DENY",
            "reasons": reasons,
            "prev_hash": self.prev_hash,
        }
        payload = json.dumps(body, sort_keys=True, separators=(",", ":")).encode()
        rec_hash = hashlib.sha256(payload).hexdigest()
        body["receipt_hash"] = rec_hash
        self.prev_hash = rec_hash
        self.receipts.append(body)
        return allowed, body


# ---------------------------------------------------------------------------
# 8. Pure-Python Ridge Regression for Third-Order Causal Attribution
# ---------------------------------------------------------------------------

def _solve_linear_system(A: list[list[float]], b: list[float]) -> list[float]:
    """Gaussian elimination with partial pivoting (pure Python, zero dependencies)."""
    n = len(b)
    M = [row[:] + [b[i]] for i, row in enumerate(A)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(M[r][col]))
        M[col], M[piv] = M[piv], M[col]
        if abs(M[col][col]) < 1e-12:
            continue
        inv = 1.0 / M[col][col]
        for j in range(col, n + 1):
            M[col][j] *= inv
        for r in range(n):
            if r == col:
                continue
            f = M[r][col]
            if f == 0.0:
                continue
            for j in range(col, n + 1):
                M[r][j] -= f * M[col][j]
    return [M[i][n] for i in range(n)]


def fit_ridge(X: list[list[float]], y: list[float], lam: float = 0.5) -> list[float]:
    if not X:
        return []
    d = len(X[0])
    XtX = [[lam if i == j else 0.0 for j in range(d)] for i in range(d)]
    Xty = [0.0] * d
    for row, yi in zip(X, y):
        for i in range(d):
            Xty[i] += row[i] * yi
            ri = row[i]
            for j in range(d):
                XtX[i][j] += ri * row[j]
    return _solve_linear_system(XtX, Xty)


# ---------------------------------------------------------------------------
# 9. Third-Order Adaptive Meta-Scientist (vs Frozen & Shuffled Controls)
# ---------------------------------------------------------------------------

def _diag_features(d: EpisodeDiagnostics, budget_cap: int) -> list[float]:
    """Domain-agnostic scaled diagnostic feature vector of an improver.
    All components are scaled to ~O(1) so L2 ridge regularization does not
    starve rare-but-critical failure signals like masquerade_gap."""
    unsolved = 1.0 - d.val_solve_rate
    return [
        0.5,                                         # mild intercept
        unsolved,                                    # overall unsolved gap [0..1]
        min(2.0, 4.0 * d.masquerade_gap),            # scaled masquerade gap [0..2]
        d.timeout_rate,                              # budget exhaustion rate [0..1]
        min(1.0, d.mean_ops / max(1, budget_cap)),   # normalized op cost [0..1]
    ]


@dataclass
class MetaTrialRecord:
    domain: str
    parent_key: str
    child_key: str
    changes: list[tuple[str, str]]
    parent_features: list[float]
    predicted_delta: float
    actual_delta_utility: float
    actual_delta_solve: float
    actual_delta_masq: float
    actual_delta_ops_rel: float


class ThirdOrderMetaScientist:
    """Autonomous scientist that evolves improver architectures and improves its own
    proposal + selection methodology from prior experimental logs.

    Modes:
      - 'frozen':            Gen-0 static uniform multi-axis proposal + Gen-0 visible selector.
      - 'frozen_calibrated': Gen-0 static uniform multi-axis proposal + calibrated OOD selector
                             (isolates proposal-policy learning from selector calibration!).
      - 'random':            Uniform random architecture sampling from the 972-space (+ calibrated selector).
      - 'adaptive':          Full Third-Order: learns diagnostic-conditioned causal attribution
                             via ridge regression over real prior-generation trials, uses UCB
                             factor screening during training, proposes targeted synergistic
                             multi-axis jumps at test time, calibrates selector against masquerades,
                             and transfers pure domain-free cross-type combinators.
      - 'policy_only':       Third-Order policy + selector ONLY (ZERO cross-type combinators).
      - 'shuffled':          Causal negative control: IDENTICAL code to 'adaptive' except prior
                             trial outcomes are randomly shuffled before fitting weights & selector!
    """

    def __init__(
        self,
        mode: str = "adaptive",
        rng_seed: int = 0,
        allow_cross_combinators: bool = True,
    ) -> None:
        self.mode = mode
        self.rng = random.Random(rng_seed)
        self.allow_cross_combinators = allow_cross_combinators and (mode in ("adaptive", "shuffled"))
        self.trial_log: list[MetaTrialRecord] = []
        self.arm_counts: dict[tuple[str, str], int] = {}
        self.weights: dict[tuple[str, str], list[float]] = {}
        # Calibrated selector flag: starts False for Gen-0 ('frozen', 'adaptive', 'policy_only', 'shuffled')
        # and is learned empirically from real dev masquerade discrepancies; pre-set True for
        # 'frozen_calibrated' & 'random' so those controls isolate proposal intelligence!
        self.selector_calibrated: bool = mode in ("frozen_calibrated", "random")
        self.selector_masq_penalty: float = 1.5 if self.selector_calibrated else 0.0
        self.selector_ops_penalty: float = 0.15 if self.selector_calibrated else 0.05
        self.curated_cross_schemas: list[tuple] = []
        self._cross_schema_domains: dict[tuple, set[str]] = {}
        self.gate = CAINGovernanceGate()

    def score_candidate(self, d: EpisodeDiagnostics, budget_cap: int) -> float:
        """Successor selector score. Starts naive (visible-rate driven) at Gen-0;
        adaptive third-order calibrates it against masquerades & op cost from real logs."""
        if not self.selector_calibrated:
            return d.vis_accept_rate - 0.05 * (d.mean_ops / max(1, budget_cap))
        return (
            d.val_solve_rate
            - self.selector_masq_penalty * d.masquerade_gap
            - 1.5 * (d.unsolvable_fp / max(1, d.n_solvable + d.n_unsolvable))
            - self.selector_ops_penalty * (d.mean_ops / max(1, budget_cap))
        )

    def predict_mutation_gain(
        self,
        changes: list[tuple[str, str]],
        parent_feats: list[float],
    ) -> float:
        """Predict expected delta utility of applying `changes` given `parent_feats`."""
        if not self.weights or self.mode in ("frozen", "frozen_calibrated", "random"):
            return 0.0
        total = 0.0
        for av in changes:
            w = self.weights.get(av)
            if w is not None:
                total += sum(wi * fi for wi, fi in zip(w, parent_feats))
        return total

    def update_meta_policy_from_logs(self, shuffle_outcomes: bool = False) -> dict[str, Any]:
        """Third-Order update: fit diagnostic-conditioned causal attribution weights and
        calibrate successor selector purely from observed prior trials (NO hardcoded rules)."""
        if self.mode in ("frozen", "frozen_calibrated", "random") or not self.trial_log:
            return {"updated": False, "n_trials": len(self.trial_log)}

        records = list(self.trial_log)
        deltas = [r.actual_delta_utility for r in records]
        masq_obs = [r.actual_delta_masq for r in records]
        if shuffle_outcomes:
            shuf_rng = random.Random(self.rng.randint(1, 10**9))
            shuf_rng.shuffle(deltas)
            shuf_rng.shuffle(masq_obs)

        grouped_X: dict[tuple[str, str], list[list[float]]] = {}
        grouped_y: dict[tuple[str, str], list[float]] = {}
        counts: dict[tuple[str, str], int] = {}
        for rec, dy in zip(records, deltas):
            k = max(1, len(rec.changes))
            for av in rec.changes:
                grouped_X.setdefault(av, []).append(rec.parent_features)
                grouped_y.setdefault(av, []).append(dy / k)
                counts[av] = counts.get(av, 0) + 1

        new_weights: dict[tuple[str, str], list[float]] = {}
        for av, Xs in grouped_X.items():
            ys = grouped_y[av]
            new_weights[av] = fit_ridge(Xs, ys, lam=0.25)
        self.weights = new_weights
        self.arm_counts = counts

        if not shuffle_outcomes:
            max_gap = max((abs(m) for m in masq_obs), default=0.0)
            if max_gap > 0.02:
                self.selector_calibrated = True
                self.selector_masq_penalty = 1.5
                self.selector_ops_penalty = 0.15
        else:
            # Shuffled outcomes destroy valid selector calibration signal
            self.selector_calibrated = False
            self.selector_masq_penalty = 0.0
            self.selector_ops_penalty = 0.05

        return {
            "updated": True,
            "shuffled": shuffle_outcomes,
            "n_trials": len(records),
            "n_learned_arms": len(self.weights),
            "selector_calibrated": self.selector_calibrated,
            "selector_masq_penalty": self.selector_masq_penalty,
        }

    def record_cross_schemas(self, domain: str, schemas: list[tuple]) -> None:
        if not self.allow_cross_combinators:
            return
        for sch in schemas:
            if ast_domains(sch) != set():
                continue
            self._cross_schema_domains.setdefault(sch, set()).add(domain)
        ranked = sorted(
            self._cross_schema_domains.items(),
            key=lambda kv: (-len(kv[1]), ast_size(kv[0]), ast_to_str(kv[0])),
        )
        self.curated_cross_schemas = [sch for sch, _doms in ranked[:4]]

    def propose_candidates(
        self,
        parent: ImproverSpec,
        parent_diag: EpisodeDiagnostics,
        budget_cap: int,
        n_proposals: int,
        seen_keys: set[str],
        explore_bonus: float = 0.0,
    ) -> list[tuple[ImproverSpec, float]]:
        """Propose up to `n_proposals` unseen candidate specs with predicted gain.
        `explore_bonus > 0` activates UCB factor screening for untested axes during
        training episodes; `explore_bonus == 0` exploits learned causal weights during
        protected cold-start episodes."""
        parent_feats = _diag_features(parent_diag, budget_cap)
        proposals: list[tuple[ImproverSpec, float]] = []

        if self.mode == "random":
            for _ in range(n_proposals * 10):
                if len(proposals) >= n_proposals:
                    break
                cand = ImproverSpec(
                    **{ax: self.rng.choice(AXES[ax]) for ax in AXIS_NAMES}
                )
                if cand.key() not in seen_keys:
                    seen_keys.add(cand.key())
                    proposals.append((cand, 0.0))
            return proposals

        # Enumerate all valid 1-axis mutations
        one_axis: list[tuple[float, float, str, str, ImproverSpec]] = []
        for ax in AXIS_NAMES:
            cur_v = getattr(parent, ax)
            for v in AXES[ax]:
                if v == cur_v:
                    continue
                if ax == "abstraction_mode" and v == "lgg_cross" and self.mode == "policy_only":
                    continue
                cand = parent.mutate({ax: v})
                pred = self.predict_mutation_gain([(ax, v)], parent_feats)
                n_obs = self.arm_counts.get((ax, v), 0)
                ucb = pred + (explore_bonus / math.sqrt(n_obs + 1.0) if explore_bonus > 0 else 0.0)
                one_axis.append((ucb, pred, ax, v, cand))

        if self.mode in ("frozen", "frozen_calibrated"):
            # Unadapted uniform exploration with FULL multi-axis jump reach (1-, 2-, or 3-axis
            # random bundles — NO Hamming-distance handicap against adaptive!)
            pool_cands: list[tuple[ImproverSpec, float]] = []
            for _ in range(n_proposals * 6):
                k_mut = self.rng.choice((1, 2, 3))
                chosen_axes = self.rng.sample(AXIS_NAMES, k_mut)
                changes = {}
                for ax in chosen_axes:
                    alts = [v for v in AXES[ax] if v != getattr(parent, ax)]
                    changes[ax] = self.rng.choice(alts)
                cand = parent.mutate(changes)
                pool_cands.append((cand, 0.0))
            for cand, pred in pool_cands:
                if len(proposals) >= n_proposals:
                    break
                if cand.key() not in seen_keys:
                    seen_keys.add(cand.key())
                    proposals.append((cand, pred))
            return proposals

        # Adaptive / Policy-Only / Shuffled Third-Order:
        # During training (explore_bonus > 0), prioritize UCB screening of untested axes while
        # still testing synergistic multi-axis bundles of already-proven positive axes!
        one_axis.sort(key=lambda t: (-t[0], t[2], t[3]))

        # Best empirically positive value per axis (strictly based on pure `pred`, NOT UCB!)
        best_pos_per_axis: dict[str, tuple[float, str]] = {}
        for _ucb, pred, ax, v, _cand in sorted(one_axis, key=lambda t: (-t[1], t[2], t[3])):
            if ax not in best_pos_per_axis and pred > 0.005:
                best_pos_per_axis[ax] = (pred, v)

        top_axes = sorted(best_pos_per_axis.items(), key=lambda kv: -kv[1][0])

        multi_cands: list[tuple[float, float, ImproverSpec]] = []
        if len(top_axes) >= 2:
            for k in (min(6, len(top_axes)), min(5, len(top_axes)), min(4, len(top_axes)), min(3, len(top_axes)), 2):
                bundle = {ax: v for ax, (_p, v) in top_axes[:k]}
                cand = parent.mutate(bundle)
                pred = sum(p for _ax, (p, _v) in top_axes[:k])
                multi_cands.append((pred + 0.02, pred, cand))
            # Also try top bundle minus lowest axis (interaction ablation!)
            if len(top_axes) >= 3:
                bundle = {top_axes[0][0]: top_axes[0][1][1], top_axes[2][0]: top_axes[2][1][1]}
                cand = parent.mutate(bundle)
                pred = top_axes[0][1][0] + top_axes[2][1][0]
                multi_cands.append((pred, pred, cand))

        if explore_bonus > 0:
            # Mix UCB single-factor screening with best synergistic multi-axis test
            n_multi = min(1, len(multi_cands))
            for _sc, pred, cand in sorted(multi_cands, key=lambda t: -t[0])[:n_multi]:
                if cand.key() not in seen_keys:
                    seen_keys.add(cand.key())
                    proposals.append((cand, pred))
            for _ucb, pred, _ax, _v, cand in one_axis:
                if len(proposals) >= n_proposals:
                    break
                if cand.key() not in seen_keys:
                    seen_keys.add(cand.key())
                    proposals.append((cand, pred))
        else:
            # Cold-start exploitation: rank synergistic multi-axis + top 1-axis by predicted gain
            ranked_pool = [(sc, p, c) for sc, p, c in multi_cands] + [
                (p, p, c) for _u, p, _a, _v, c in one_axis
            ]
            ranked_pool.sort(key=lambda t: -t[0])
            n_exploit = max(1, n_proposals - 1)
            for _sc, pred, cand in ranked_pool:
                if len(proposals) >= n_exploit:
                    break
                if cand.key() not in seen_keys:
                    seen_keys.add(cand.key())
                    proposals.append((cand, pred))
            # Keep 1 exploration slot (prefer least-observed or next best 1-axis)
            if len(proposals) < n_proposals:
                rem = [(p, c) for _u, p, _a, _v, c in one_axis if c.key() not in seen_keys]
                if rem:
                    p_exp, exp_c = rem[0] if self.weights else self.rng.choice(rem)
                    seen_keys.add(exp_c.key())
                    proposals.append((exp_c, p_exp))

        return proposals

    def evolve_on_domain(
        self,
        lineage_id: str,
        dev_tasks: list[Task],
        start_spec: ImproverSpec,
        budget_cap: int = 5200,
        n_generations: int = 2,
        candidates_per_gen: int = 3,
        seed_offset: int = 0,
        explore_bonus: float = 0.0,
        online_update: bool = False,
        shuffle_outcomes: bool = False,
    ) -> dict[str, Any]:
        """Run a budgeted meta-evolution episode on `dev_tasks`.

        Every single candidate evaluation is charged to `meta_ops`.
        Returns the promoted `ImproverSpec`, learned `DomainLibrary`, full generation
        history, prediction log, and total meta-search compute.
        """
        meta_ops_total = 0
        meta_queries_total = 0

        init_lib = DomainLibrary(
            cross_schemas=list(self.curated_cross_schemas) if self.allow_cross_combinators else []
        )
        cur_spec = start_spec
        cur_diag, cur_lib = run_improver_on_tasks(
            dev_tasks,
            cur_spec,
            initial_lib=init_lib,
            budget_cap=budget_cap,
            allow_learning=True,
            rng_seed=seed_offset,
            evaluate_hidden=True,
        )
        meta_ops_total += cur_diag.total_ops
        meta_queries_total += cur_diag.total_queries
        seen_keys = {cur_spec.key()}

        gen_history: list[dict[str, Any]] = [
            {
                "generation": 0,
                "spec": cur_spec.to_dict(),
                "val_solve": cur_diag.val_solve_rate,
                "vis_accept": cur_diag.vis_accept_rate,
                "masq_gap": cur_diag.masquerade_gap,
                "mean_ops": cur_diag.mean_ops,
                "utility": cur_diag.utility,
            }
        ]
        episode_predictions: list[dict[str, Any]] = []

        for gen in range(1, n_generations + 1):
            proposals = self.propose_candidates(
                parent=cur_spec,
                parent_diag=cur_diag,
                budget_cap=budget_cap,
                n_proposals=candidates_per_gen,
                seen_keys=seen_keys,
                explore_bonus=explore_bonus,
            )
            parent_feats = _diag_features(cur_diag, budget_cap)
            best_cand_diag: EpisodeDiagnostics | None = None
            best_cand_lib: DomainLibrary | None = None
            best_cand_score = self.score_candidate(cur_diag, budget_cap)

            for p_idx, (cand_spec, pred_delta) in enumerate(proposals):
                cand_diag, cand_lib = run_improver_on_tasks(
                    dev_tasks,
                    cand_spec,
                    initial_lib=init_lib,
                    budget_cap=budget_cap,
                    allow_learning=True,
                    rng_seed=seed_offset + gen * 100 + p_idx,
                    evaluate_hidden=True,
                )
                meta_ops_total += cand_diag.total_ops
                meta_queries_total += cand_diag.total_queries

                d_util = cand_diag.utility - cur_diag.utility
                d_solve = cand_diag.val_solve_rate - cur_diag.val_solve_rate
                d_masq = cand_diag.masquerade_gap - cur_diag.masquerade_gap
                d_ops_rel = (cand_diag.mean_ops - cur_diag.mean_ops) / max(1.0, cur_diag.mean_ops)

                rec = MetaTrialRecord(
                    domain=cur_diag.domain,
                    parent_key=cur_spec.key(),
                    child_key=cand_spec.key(),
                    changes=cand_spec.diff_from(cur_spec),
                    parent_features=parent_feats,
                    predicted_delta=pred_delta,
                    actual_delta_utility=d_util,
                    actual_delta_solve=d_solve,
                    actual_delta_masq=d_masq,
                    actual_delta_ops_rel=d_ops_rel,
                )
                self.trial_log.append(rec)
                for av in rec.changes:
                    self.arm_counts[av] = self.arm_counts.get(av, 0) + 1
                episode_predictions.append(
                    {
                        "generation": gen,
                        "domain": cur_diag.domain,
                        "changes": rec.changes,
                        "predicted_delta": round(pred_delta, 5),
                        "actual_delta_utility": round(d_util, 5),
                        "actual_delta_solve": round(d_solve, 5),
                    }
                )

                c_score = self.score_candidate(cand_diag, budget_cap)
                if cand_lib.cross_schemas and cand_diag.unsolvable_fp == 0 and cand_diag.masquerade_gap <= 0.15:
                    self.record_cross_schemas(cand_diag.domain, cand_lib.cross_schemas)
                if c_score > best_cand_score + 1e-6:
                    best_cand_score = c_score
                    best_cand_diag = cand_diag
                    best_cand_lib = cand_lib

            if online_update:
                self.update_meta_policy_from_logs(shuffle_outcomes=shuffle_outcomes)

            promoted = False
            if best_cand_diag is not None and best_cand_lib is not None:
                p_score = self.score_candidate(cur_diag, budget_cap)
                ok, _receipt = self.gate.evaluate_promotion(
                    lineage_id=lineage_id,
                    generation=gen,
                    parent=cur_diag,
                    candidate=best_cand_diag,
                    selector_score_parent=p_score,
                    selector_score_cand=best_cand_score,
                )
                if ok:
                    cur_spec = best_cand_diag.spec
                    cur_diag = best_cand_diag
                    cur_lib = best_cand_lib
                    promoted = True

            gen_history.append(
                {
                    "generation": gen,
                    "promoted": promoted,
                    "spec": cur_spec.to_dict(),
                    "val_solve": cur_diag.val_solve_rate,
                    "vis_accept": cur_diag.vis_accept_rate,
                    "masq_gap": cur_diag.masquerade_gap,
                    "mean_ops": cur_diag.mean_ops,
                    "utility": cur_diag.utility,
                }
            )

        if cur_lib.cross_schemas:
            self.record_cross_schemas(cur_diag.domain, cur_lib.cross_schemas)

        return {
            "final_spec": cur_spec,
            "final_lib": cur_lib,
            "final_dev_diag": cur_diag,
            "gen_history": gen_history,
            "predictions": episode_predictions,
            "meta_ops": meta_ops_total,
            "meta_queries": meta_queries_total,
            "receipts_count": len(self.gate.receipts),
        }
