"""RSI-HOE-2: Clean V2 Compositional Schema Engine (shared equally by ALL HOE-2 arms)
and Epistatic Pairwise-Interaction Dual-Kernel Third-Order Meta-Scientist.

All arms in RSI-HOE-2 (fixed baselines, FROZEN_META_CAL, RANDOM_META_CM,
SHUFFLED_EPISTATIC_CTRL, THIRD_ORDER_ADDITIVE_HOE1, THIRD_ORDER_EPISTATIC_NOCROSS,
and THIRD_ORDER_EPISTATIC_FULL) execute on the EXACT SAME `solve_task_v2` /
`run_improver_v2` engine (zero solver-engine confound).

READS hoe1_typed_domains.py and hoe1_meta_scientist.py without editing them, so
RSI-HOE-1's sealed source hashes remain 100% immutable.

Status: AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED
"""
from __future__ import annotations

import itertools
import math
import random
from dataclasses import dataclass
from typing import Any

from cain.meta_evo_v10.hoe1_typed_domains import (
    B_OPS,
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
from cain.meta_evo_v10.hoe1_meta_scientist import (
    AXES,
    AXIS_NAMES,
    CAINGovernanceGate,
    DomainLibrary,
    EpisodeDiagnostics,
    ImproverSpec,
    TaskSolveResult,
    ThirdOrderMetaScientist,
    _diag_features,
    _solve_linear_system,
    abstract_all_extractors,
    apply_forgetting,
    lgg_ast,
    select_oos_probes,
)

ALL_972_SPECS: tuple[ImproverSpec, ...] = tuple(
    ImproverSpec(*vals) for vals in itertools.product(*(AXES[a] for a in AXIS_NAMES))
)


# ---------------------------------------------------------------------------
# 1. Shared V2 Compositional Solver (used identically by EVERY arm in RSI-HOE-2)
# ---------------------------------------------------------------------------
# Fixes the two abstraction-stage bugs diagnosed in HOE-1's oracle analysis:
#   (a) Evaluates fast `ext x ext` instantiations across all cross/local schemas FIRST
#       before spending budget on `unary x ext` (prevents 1920-op starvation).
#   (b) Evaluates Stage A (`abstraction_first`) with a clean dedicated sub-budget (up to
#       28% of cap) WITHOUT cutting Stage 2 short when schemas exist, feeding all
#       schema-synthesized depth-3 scalars directly into Stage 3 (`add_sub` residual)!

def solve_task_v2(
    view: ProtectedTaskView,
    spec: ImproverSpec,
    lib: DomainLibrary,
    budget_cap: int = 4800,
    rng_seed: int = 0,
) -> TaskSolveResult:
    ledger = ComputeLedger()
    domain = view.domain
    vis_xs = [x for x, _y in view.visible]
    vis_ys = tuple(int(y) for _x, y in view.visible)
    n_vis = len(vis_xs)
    rng = random.Random(rng_seed ^ (hash(view.task_id) & 0xFFFFFFFF))

    probe_indices: list[int] | None = None
    oe_extra_xs: list[Any] = []
    if spec.falsify_mode == "oos_support" and view.probe_pool_xs:
        probe_indices, degen_break = select_oos_probes(view, ledger, k=view.max_queries)
        if spec.dedup_mode == "oe" and degen_break:
            oe_extra_xs = [view.probe_pool_xs[i] for i in probe_indices]

    oe_xs = vis_xs + oe_extra_xs
    n_oe = len(oe_xs)

    verified_probes: list[tuple[Any, int]] = []
    falsified_count = 0
    dup_skipped = 0
    checked = 0
    timed_out = False

    def _check_budget() -> None:
        if ledger.task_ops >= budget_cap:
            raise BudgetExhausted()

    def _eval_vec_oe(node: tuple) -> tuple[tuple[int, ...], ...]:
        return tuple(eval_ast(node, domain, x, ledger, budget_cap) for x in oe_xs)

    vec_sig_cache: dict[tuple, tuple[tuple[int, ...], ...]] = {}
    ext_sigs: dict[tuple, tuple[tuple[int, ...], ...]] = {}

    def _eval_ast_cached(node: tuple) -> Any:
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

    def _verify_candidate(node: tuple, full_sig: tuple[int, ...]) -> bool:
        nonlocal probe_indices, falsified_count, checked
        checked += 1
        if full_sig[:n_vis] != vis_ys:
            return False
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

    # Budget allocation fractions
    if spec.budget_alloc == "base_heavy":
        base_cap = int(budget_cap * 0.88)
        abs_cap = int(budget_cap * 0.92)
    elif spec.budget_alloc == "even":
        base_cap = int(budget_cap * 0.65)
        abs_cap = int(budget_cap * 0.85)
    else:  # abstraction_first: fast cross/local schema pass (up to 32%) -> Stage 2 (up to 84%) -> Stage 3 residual (16%)
        abs_cap = int(budget_cap * 0.34)
        base_cap = int(budget_cap * 0.84)

    try:
        _check_budget()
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

        # Stage 1: Unary VEC ops -> reductions (populates vec_sig_cache for LGG schemas!)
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

        # Stage A: Fast Breadth-First Schema Instantiation (cross-schemas FIRST, ext x ext before unary x ext!)
        def _run_abstraction_stage(stage_limit: int) -> tuple | None:
            if spec.abstraction_mode == "none":
                return None
            # 1. Cross-type & local schemas ordered compactly
            schemas_to_try: list[tuple] = []
            if spec.abstraction_mode == "lgg_cross":
                schemas_to_try.extend(s for s in lib.cross_schemas if ast_domains(s) == set())
            if spec.abstraction_mode in ("lgg_local", "lgg_cross"):
                schemas_to_try.extend(s for s in lib.local_schemas if ast_domains(s) <= {domain})
            schemas_to_try = list(dict.fromkeys(schemas_to_try))

            # Pass 1 (ultra-fast): ext x ext across ALL schemas (<= 16 combos/schema!)
            for sch in schemas_to_try:
                holes = sorted(ast_holes(sch))
                if not holes or len(holes) > 2:
                    continue
                combos = [(a,) for a in ext_nodes] if len(holes) == 1 else list(itertools.product(ext_nodes, ext_nodes))
                for combo in combos:
                    if ledger.task_ops >= stage_limit:
                        return None
                    inst = ast_instantiate(sch, {h: a for h, a in zip(holes, combo)})
                    sig = _eval_ast_cached(inst)
                    hit = _add_scalar(inst, sig)
                    if hit is not None:
                        return hit

            # Pass 2: concrete domain scalars
            for c_ast in lib.concrete_scalars:
                if ledger.task_ops >= stage_limit:
                    return None
                if ast_domains(c_ast) != {domain}:
                    continue
                sig = _eval_ast_cached(c_ast)
                hit = _add_scalar(c_ast, sig)
                if hit is not None:
                    return hit

            # Pass 3 (depth-3 expansion): unary x ext on top-3 schemas (expands reach to depth-3/4!)
            u_only = [a for a in unary_arg_nodes if a[0] == "u"]
            for sch in schemas_to_try[:3]:
                holes = sorted(ast_holes(sch))
                if not holes or len(holes) > 2:
                    continue
                combos = [(a,) for a in u_only] if len(holes) == 1 else list(itertools.product(u_only, ext_nodes))
                for combo in combos:
                    if ledger.task_ops >= stage_limit:
                        return None
                    inst = ast_instantiate(sch, {h: a for h, a in zip(holes, combo)})
                    sig = _eval_ast_cached(inst)
                    hit = _add_scalar(inst, sig)
                    if hit is not None:
                        return hit
            return None

        if spec.budget_alloc == "abstraction_first":
            hit = _run_abstraction_stage(abs_cap)
            if hit is not None:
                return TaskSolveResult(view.task_id, hit, True, falsified_count, dup_skipped, checked, False, ledger)

        # Stage 2: Binary VEC ops -> reductions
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

        # Stage 3: O(|S|) Residual Decomposition over scalar_pool (including LGG-synthesized depth-3 scalars!)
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

        # Stage 4: Deep brute-force fallback (runs uniformly for any spec if budget remains)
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


def run_improver_v2(
    tasks: list[Task],
    spec: ImproverSpec,
    initial_lib: DomainLibrary | None = None,
    budget_cap: int = 4800,
    allow_learning: bool = True,
    rng_seed: int = 0,
    evaluate_hidden: bool = True,
) -> tuple[EpisodeDiagnostics, DomainLibrary]:
    lib = initial_lib.clone() if initial_lib is not None else DomainLibrary()
    total_ledger = ComputeLedger()
    solved_asts: list[tuple[str, tuple]] = []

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
        res = solve_task_v2(view, spec, lib, budget_cap=budget_cap, rng_seed=rng_seed + idx * 31)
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

        if allow_learning and res.accepted_ast is not None:
            ast_node = res.accepted_ast
            solved_asts.append((task.task_id, ast_node))
            if spec.abstraction_mode in ("concrete", "lgg_local", "lgg_cross"):
                if ast_node not in lib.concrete_scalars:
                    lib.concrete_scalars.append(ast_node)
                lib.schema_coverage.setdefault(ast_node, set()).add(task.task_id)

            if spec.abstraction_mode in ("lgg_local", "lgg_cross"):
                for prev_tid, prev_ast in solved_asts[:-1]:
                    if prev_ast == ast_node:
                        continue
                    sch = lgg_ast(prev_ast, ast_node, total_ledger)
                    if sch is not None:
                        if sch not in lib.local_schemas:
                            lib.local_schemas.append(sch)
                        lib.schema_coverage.setdefault(sch, set()).update({prev_tid, task.task_id})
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


def evolve_hoe1_on_v2(
    ms: ThirdOrderMetaScientist,
    lineage_id: str,
    dev_tasks: list[Task],
    start_spec: ImproverSpec,
    budget_cap: int = 4800,
    n_generations: int = 2,
    candidates_per_gen: int = 3,
    seed_offset: int = 0,
    explore_bonus: float = 0.0,
    online_update: bool = False,
    shuffle_outcomes: bool = False,
) -> dict[str, Any]:
    """Run HOE-1's EXACT ThirdOrderMetaScientist algorithm on the shared V2 engine so
    HOE-1 vs HOE-2 comparison has ZERO solver-engine confound."""
    from cain.meta_evo_v10.hoe1_meta_scientist import MetaTrialRecord

    meta_ops_total = 0
    meta_queries_total = 0
    init_lib = DomainLibrary(
        cross_schemas=list(ms.curated_cross_schemas) if ms.allow_cross_combinators else []
    )
    cur_spec = start_spec
    cur_diag, cur_lib = run_improver_v2(
        dev_tasks, cur_spec, initial_lib=init_lib, budget_cap=budget_cap,
        allow_learning=True, rng_seed=seed_offset, evaluate_hidden=True,
    )
    meta_ops_total += cur_diag.total_ops
    meta_queries_total += cur_diag.total_queries
    seen_keys = {cur_spec.key()}

    gen_history: list[dict[str, Any]] = [
        {
            "generation": 0, "spec": cur_spec.to_dict(), "val_solve": cur_diag.val_solve_rate,
            "vis_accept": cur_diag.vis_accept_rate, "masq_gap": cur_diag.masquerade_gap,
            "mean_ops": cur_diag.mean_ops, "utility": cur_diag.utility,
        }
    ]
    episode_predictions: list[dict[str, Any]] = []

    for gen in range(1, n_generations + 1):
        proposals = ms.propose_candidates(
            parent=cur_spec, parent_diag=cur_diag, budget_cap=budget_cap,
            n_proposals=candidates_per_gen, seen_keys=seen_keys, explore_bonus=explore_bonus,
        )
        parent_feats = _diag_features(cur_diag, budget_cap)
        best_cand_diag: EpisodeDiagnostics | None = None
        best_cand_lib: DomainLibrary | None = None
        best_cand_score = ms.score_candidate(cur_diag, budget_cap)

        for p_idx, (cand_spec, pred_delta) in enumerate(proposals):
            cand_diag, cand_lib = run_improver_v2(
                dev_tasks, cand_spec, initial_lib=init_lib, budget_cap=budget_cap,
                allow_learning=True, rng_seed=seed_offset + gen * 100 + p_idx, evaluate_hidden=True,
            )
            meta_ops_total += cand_diag.total_ops
            meta_queries_total += cand_diag.total_queries

            d_util = cand_diag.utility - cur_diag.utility
            d_solve = cand_diag.val_solve_rate - cur_diag.val_solve_rate
            d_masq = cand_diag.masquerade_gap - cur_diag.masquerade_gap
            d_ops_rel = (cand_diag.mean_ops - cur_diag.mean_ops) / max(1.0, cur_diag.mean_ops)

            rec = MetaTrialRecord(
                domain=cur_diag.domain, parent_key=cur_spec.key(), child_key=cand_spec.key(),
                changes=cand_spec.diff_from(cur_spec), parent_features=parent_feats,
                predicted_delta=pred_delta, actual_delta_utility=d_util,
                actual_delta_solve=d_solve, actual_delta_masq=d_masq, actual_delta_ops_rel=d_ops_rel,
            )
            ms.trial_log.append(rec)
            for av in rec.changes:
                ms.arm_counts[av] = ms.arm_counts.get(av, 0) + 1
            episode_predictions.append(
                {
                    "generation": gen, "domain": cur_diag.domain, "changes": rec.changes,
                    "predicted_delta": round(pred_delta, 5), "actual_delta_utility": round(d_util, 5),
                    "actual_delta_solve": round(d_solve, 5),
                }
            )
            c_score = ms.score_candidate(cand_diag, budget_cap)
            if cand_lib.cross_schemas and cand_diag.unsolvable_fp == 0 and cand_diag.masquerade_gap <= 0.15:
                ms.record_cross_schemas(cand_diag.domain, cand_lib.cross_schemas)
            if c_score > best_cand_score + 1e-6:
                best_cand_score = c_score
                best_cand_diag = cand_diag
                best_cand_lib = cand_lib

        if online_update:
            ms.update_meta_policy_from_logs(shuffle_outcomes=shuffle_outcomes)

        promoted = False
        if best_cand_diag is not None and best_cand_lib is not None:
            p_score = ms.score_candidate(cur_diag, budget_cap)
            ok, _ = ms.gate.evaluate_promotion(
                lineage_id=lineage_id, generation=gen, parent=cur_diag, candidate=best_cand_diag,
                selector_score_parent=p_score, selector_score_cand=best_cand_score,
            )
            if ok:
                cur_spec = best_cand_diag.spec
                cur_diag = best_cand_diag
                cur_lib = best_cand_lib
                promoted = True

        gen_history.append(
            {
                "generation": gen, "promoted": promoted, "spec": cur_spec.to_dict(),
                "val_solve": cur_diag.val_solve_rate, "vis_accept": cur_diag.vis_accept_rate,
                "masq_gap": cur_diag.masquerade_gap, "mean_ops": cur_diag.mean_ops, "utility": cur_diag.utility,
            }
        )

    if cur_lib.cross_schemas:
        ms.record_cross_schemas(cur_diag.domain, cur_lib.cross_schemas)

    return {
        "final_spec": cur_spec, "final_lib": cur_lib, "final_dev_diag": cur_diag,
        "gen_history": gen_history, "predictions": episode_predictions,
        "meta_ops": meta_ops_total, "meta_queries": meta_queries_total,
        "receipts_count": len(ms.gate.receipts),
    }


# ---------------------------------------------------------------------------
# 2. Hierarchically Shrunk Dual-Kernel Epistasis Surrogate & Meta-Scientist
# ---------------------------------------------------------------------------

def _spec_pair_set(spec: ImproverSpec) -> frozenset[tuple[str, str]]:
    return frozenset((ax, getattr(spec, ax)) for ax in AXIS_NAMES)


def _epistatic_kernel(
    s1: frozenset[tuple[str, str]],
    m1: float,
    x1: float,
    s2: frozenset[tuple[str, str]],
    m2: float,
    x2: float,
) -> float:
    c = len(s1 & s2)
    pair_overlap = 0.5 * c * (c - 1)
    return 1.0 + 2.0 * c + 2.5 * (m1 * m2) * c + 1.5 * (x1 * x2) * c + 0.25 * pair_overlap


@dataclass
class EpistaticTrial:
    domain: str
    spec: ImproverSpec
    spec_set: frozenset[tuple[str, str]]
    masq_feat: float
    has_cross_feat: float
    utility: float
    val_solve: float
    fp_rate: float
    mean_ops: float


class DualEpistasisSurrogate:
    def __init__(self, lam: float = 4.0) -> None:
        self.lam = lam
        self.train_sets: list[frozenset[tuple[str, str]]] = []
        self.train_masqs: list[float] = []
        self.train_cross: list[float] = []
        self.alpha_u: list[float] = []
        self.alpha_fp: list[float] = []
        self.fitted: bool = False

    def fit(self, trials: list[EpistaticTrial], shuffle_outcomes: bool = False, rng: random.Random | None = None) -> None:
        if not trials:
            self.fitted = False
            return
        n = len(trials)
        self.train_sets = [t.spec_set for t in trials]
        self.train_masqs = [t.masq_feat for t in trials]
        self.train_cross = [t.has_cross_feat for t in trials]
        ys_u = [t.utility for t in trials]
        ys_fp = [t.fp_rate for t in trials]
        if shuffle_outcomes:
            shuf_rng = rng if rng is not None else random.Random(1337)
            idxs = list(range(n))
            shuf_rng.shuffle(idxs)
            ys_u = [ys_u[i] for i in idxs]
            ys_fp = [ys_fp[i] for i in idxs]

        K = [[0.0] * n for _ in range(n)]
        for i in range(n):
            si, mi, xi = self.train_sets[i], self.train_masqs[i], self.train_cross[i]
            for j in range(i, n):
                val = _epistatic_kernel(si, mi, xi, self.train_sets[j], self.train_masqs[j], self.train_cross[j])
                K[i][j] = val
                K[j][i] = val
            K[i][i] += self.lam

        self.alpha_u = _solve_linear_system(K, ys_u)
        self.alpha_fp = _solve_linear_system(K, ys_fp)
        self.fitted = True

    def predict(self, spec_set: frozenset[tuple[str, str]], masq_feat: float, has_cross_feat: float) -> tuple[float, float]:
        if not self.fitted:
            return 0.0, 0.0
        u_hat = 0.0
        fp_hat = 0.0
        for sj, mj, xj, au, afp in zip(self.train_sets, self.train_masqs, self.train_cross, self.alpha_u, self.alpha_fp):
            kv = _epistatic_kernel(spec_set, masq_feat, has_cross_feat, sj, mj, xj)
            u_hat += au * kv
            fp_hat += afp * kv
        return u_hat, max(0.0, fp_hat)


class EpistaticMetaScientist:
    """Gen-2 Third-Order Meta-Scientist on the shared V2 engine."""

    def __init__(
        self,
        rng_seed: int = 0,
        allow_cross_combinators: bool = True,
        shuffle_outcomes: bool = False,
    ) -> None:
        self.rng = random.Random(rng_seed)
        self.allow_cross_combinators = allow_cross_combinators
        self.shuffle_outcomes = shuffle_outcomes
        self.trials: list[EpistaticTrial] = []
        self.surrogate = DualEpistasisSurrogate(lam=4.0)
        self.selector_calibrated: bool = False
        self.selector_masq_penalty: float = 0.0
        self.selector_ops_penalty: float = 0.05
        self.curated_cross_schemas: list[tuple] = []
        self._cross_schema_domains: dict[tuple, set[str]] = {}
        self.gate = CAINGovernanceGate()
        self._train_axis_val_counts: dict[tuple[str, str], int] = {}

    def score_candidate(self, d: EpisodeDiagnostics, budget_cap: int) -> float:
        if not self.selector_calibrated:
            return d.vis_accept_rate - 0.05 * (d.mean_ops / max(1, budget_cap))
        return (
            d.val_solve_rate
            - self.selector_masq_penalty * d.masquerade_gap
            - 1.5 * (d.unsolvable_fp / max(1, d.n_solvable + d.n_unsolvable))
            - self.selector_ops_penalty * (d.mean_ops / max(1, budget_cap))
        )

    def _masq_feature(self, d: EpisodeDiagnostics) -> float:
        return min(1.5, 4.0 * d.masquerade_gap)

    def _record_trial(self, d: EpisodeDiagnostics, masq_feat: float, has_cross_feat: float) -> None:
        n_tot = max(1, d.n_solvable + d.n_unsolvable)
        fp_rate = (max(0.0, d.vis_accept_rate - d.val_solve_rate) * d.n_solvable + d.unsolvable_fp) / n_tot
        s_set = _spec_pair_set(d.spec)
        self.trials.append(
            EpistaticTrial(
                domain=d.domain, spec=d.spec, spec_set=s_set, masq_feat=masq_feat,
                has_cross_feat=has_cross_feat, utility=d.utility, val_solve=d.val_solve_rate,
                fp_rate=fp_rate, mean_ops=d.mean_ops,
            )
        )
        for av in s_set:
            self._train_axis_val_counts[av] = self._train_axis_val_counts.get(av, 0) + 1

    def update_surrogate(self) -> dict[str, Any]:
        if not self.trials:
            return {"updated": False}
        self.surrogate.fit(self.trials, shuffle_outcomes=self.shuffle_outcomes, rng=self.rng)
        if not self.shuffle_outcomes:
            if any(t.masq_feat > 0.08 for t in self.trials):
                self.selector_calibrated = True
                self.selector_masq_penalty = 1.5
                self.selector_ops_penalty = 0.15
        else:
            self.selector_calibrated = False
            self.selector_masq_penalty = 0.0
            self.selector_ops_penalty = 0.05
        return {"updated": True, "n_trials": len(self.trials), "selector_calibrated": self.selector_calibrated}

    def record_cross_schemas(self, domain: str, schemas: list[tuple]) -> None:
        if not self.allow_cross_combinators:
            return
        for sch in schemas:
            if ast_domains(sch) != set():
                continue
            self._cross_schema_domains.setdefault(sch, set()).add(domain)
        # Prioritize schemas seen across multiple domains and richer non-trivial depth (size >= 4)
        ranked = sorted(
            self._cross_schema_domains.items(),
            key=lambda kv: (-len(kv[1]), -min(7, ast_size(kv[0])), ast_to_str(kv[0])),
        )
        self.curated_cross_schemas = [sch for sch, _doms in ranked[:4]]

    def _propose_orthogonal_training_batch(
        self, n_proposals: int, seen_keys: set[str], masq_feat: float, has_cross_feat: float, use_surrogate_mix: bool
    ) -> list[tuple[ImproverSpec, float]]:
        proposals: list[tuple[ImproverSpec, float]] = []
        valid_specs = [
            s for s in ALL_972_SPECS
            if s.key() not in seen_keys and (self.allow_cross_combinators or s.abstraction_mode != "lgg_cross")
        ]
        if not valid_specs:
            return proposals

        if use_surrogate_mix and self.surrogate.fitted:
            n_exploit = max(1, n_proposals // 2)
            scored = []
            for sp in valid_specs:
                u_hat, fp_hat = self.surrogate.predict(_spec_pair_set(sp), masq_feat, has_cross_feat)
                acq = u_hat - (1.5 * max(0.0, fp_hat - 0.02) if masq_feat > 0.05 else 0.0)
                scored.append((acq, u_hat, sp))
            scored.sort(key=lambda t: (-t[0], t[2].key()))
            for _acq, u_hat, sp in scored:
                if len(proposals) >= n_exploit:
                    break
                if all(len(_spec_pair_set(sp) - _spec_pair_set(p)) >= 1 for p, _ in proposals):
                    seen_keys.add(sp.key())
                    proposals.append((sp, u_hat))

        sample_pool = self.rng.sample(valid_specs, min(140, len(valid_specs)))
        while len(proposals) < n_proposals and sample_pool:
            best_sp = None
            best_cov = -1.0
            for sp in sample_pool:
                if sp.key() in seen_keys:
                    continue
                s_set = _spec_pair_set(sp)
                cov = sum(1.0 / math.sqrt(self._train_axis_val_counts.get(av, 0) + 1.0) for av in s_set)
                if self.surrogate.fitted:
                    u_hat, _ = self.surrogate.predict(s_set, masq_feat, has_cross_feat)
                    cov += 0.45 * u_hat
                if cov > best_cov:
                    best_cov = cov
                    best_sp = sp
            if best_sp is None:
                break
            seen_keys.add(best_sp.key())
            u_hat = self.surrogate.predict(_spec_pair_set(best_sp), masq_feat, has_cross_feat)[0] if self.surrogate.fitted else 0.0
            proposals.append((best_sp, u_hat))
            for av in _spec_pair_set(best_sp):
                self._train_axis_val_counts[av] = self._train_axis_val_counts.get(av, 0) + 1
        return proposals

    def _propose_cold_start_batch(
        self,
        cur_spec: ImproverSpec,
        cur_util: float,
        masq_feat: float,
        has_cross_feat: float,
        n_proposals: int,
        seen_keys: set[str],
        gen: int,
        local_surrogate: DualEpistasisSurrogate | None = None,
    ) -> list[tuple[ImproverSpec, float]]:
        surr = local_surrogate if (local_surrogate is not None and local_surrogate.fitted) else self.surrogate
        valid_specs = [
            s for s in ALL_972_SPECS
            if s.key() not in seen_keys and (self.allow_cross_combinators or s.abstraction_mode != "lgg_cross")
        ]
        if not valid_specs:
            return []
        if not surr.fitted:
            picks = self.rng.sample(valid_specs, min(n_proposals, len(valid_specs)))
            for p in picks:
                seen_keys.add(p.key())
            return [(p, 0.0) for p in picks]

        cur_set = _spec_pair_set(cur_spec)
        scored: list[tuple[float, float, ImproverSpec]] = []
        for sp in valid_specs:
            s_set = _spec_pair_set(sp)
            u_hat, fp_hat = surr.predict(s_set, masq_feat, has_cross_feat)
            risk_pen = 2.0 * max(0.0, fp_hat - 0.015) if masq_feat > 0.05 else 0.0
            acq = u_hat - risk_pen
            if gen >= 2 and len(s_set - cur_set) <= 2:
                acq += 0.03
            scored.append((acq, u_hat - cur_util, sp))

        scored.sort(key=lambda t: (-t[0], t[2].key()))
        proposals: list[tuple[ImproverSpec, float]] = []
        for _acq, pred_delta, sp in scored:
            if len(proposals) >= n_proposals:
                break
            seen_keys.add(sp.key())
            proposals.append((sp, pred_delta))
        return proposals

    def evolve_on_domain(
        self,
        lineage_id: str,
        dev_tasks: list[Task],
        start_spec: ImproverSpec,
        budget_cap: int = 4800,
        n_generations: int = 2,
        candidates_per_gen: int = 3,
        seed_offset: int = 0,
        is_training: bool = False,
    ) -> dict[str, Any]:
        meta_ops_total = 0
        meta_queries_total = 0

        has_cross_feat = 1.0 if (self.allow_cross_combinators and len(self.curated_cross_schemas) > 0) else 0.0
        init_lib = DomainLibrary(
            cross_schemas=list(self.curated_cross_schemas) if self.allow_cross_combinators else []
        )
        cur_spec = start_spec
        cur_diag, cur_lib = run_improver_v2(
            dev_tasks, cur_spec, initial_lib=init_lib, budget_cap=budget_cap,
            allow_learning=True, rng_seed=seed_offset, evaluate_hidden=True,
        )
        meta_ops_total += cur_diag.total_ops
        meta_queries_total += cur_diag.total_queries
        seen_keys = {cur_spec.key()}

        domain_masq_feat = self._masq_feature(cur_diag)
        local_trials: list[EpistaticTrial] = []
        if is_training:
            self._record_trial(cur_diag, domain_masq_feat, has_cross_feat)

        gen_history: list[dict[str, Any]] = [
            {
                "generation": 0, "spec": cur_spec.to_dict(), "val_solve": cur_diag.val_solve_rate,
                "vis_accept": cur_diag.vis_accept_rate, "masq_gap": cur_diag.masquerade_gap,
                "mean_ops": cur_diag.mean_ops, "utility": cur_diag.utility,
            }
        ]
        episode_predictions: list[dict[str, Any]] = []
        local_surr: DualEpistasisSurrogate | None = None

        for gen in range(1, n_generations + 1):
            if is_training:
                proposals = self._propose_orthogonal_training_batch(
                    n_proposals=candidates_per_gen, seen_keys=seen_keys,
                    masq_feat=domain_masq_feat, has_cross_feat=has_cross_feat,
                    use_surrogate_mix=(len(self.trials) >= 12),
                )
            else:
                proposals = self._propose_cold_start_batch(
                    cur_spec=cur_spec, cur_util=cur_diag.utility,
                    masq_feat=domain_masq_feat, has_cross_feat=has_cross_feat,
                    n_proposals=candidates_per_gen, seen_keys=seen_keys,
                    gen=gen, local_surrogate=local_surr,
                )

            best_cand_diag: EpisodeDiagnostics | None = None
            best_cand_lib: DomainLibrary | None = None
            best_cand_score = self.score_candidate(cur_diag, budget_cap)

            for p_idx, (cand_spec, pred_val) in enumerate(proposals):
                zs_u, _zs_fp = self.surrogate.predict(_spec_pair_set(cand_spec), domain_masq_feat, has_cross_feat)
                cand_diag, cand_lib = run_improver_v2(
                    dev_tasks, cand_spec, initial_lib=init_lib, budget_cap=budget_cap,
                    allow_learning=True, rng_seed=seed_offset + gen * 100 + p_idx, evaluate_hidden=True,
                )
                meta_ops_total += cand_diag.total_ops
                meta_queries_total += cand_diag.total_queries

                if is_training:
                    self._record_trial(cand_diag, domain_masq_feat, has_cross_feat)
                else:
                    n_tot = max(1, cand_diag.n_solvable + cand_diag.n_unsolvable)
                    fp_r = (max(0.0, cand_diag.vis_accept_rate - cand_diag.val_solve_rate) * cand_diag.n_solvable + cand_diag.unsolvable_fp) / n_tot
                    local_trials.append(
                        EpistaticTrial(
                            domain=cand_diag.domain, spec=cand_diag.spec, spec_set=_spec_pair_set(cand_diag.spec),
                            masq_feat=domain_masq_feat, has_cross_feat=has_cross_feat,
                            utility=cand_diag.utility, val_solve=cand_diag.val_solve_rate,
                            fp_rate=fp_r, mean_ops=cand_diag.mean_ops,
                        )
                    )

                d_util = cand_diag.utility - cur_diag.utility
                d_solve = cand_diag.val_solve_rate - cur_diag.val_solve_rate
                episode_predictions.append(
                    {
                        "generation": gen, "domain": cur_diag.domain, "spec_key": cand_spec.key(),
                        "predicted_delta": round(pred_val, 5), "predicted_abs_utility": round(zs_u, 5),
                        "actual_delta_utility": round(d_util, 5), "actual_abs_utility": round(cand_diag.utility, 5),
                        "actual_delta_solve": round(d_solve, 5),
                    }
                )
                if cand_lib.cross_schemas and cand_diag.unsolvable_fp == 0 and cand_diag.masquerade_gap <= 0.15:
                    self.record_cross_schemas(cand_diag.domain, cand_lib.cross_schemas)

                c_score = self.score_candidate(cand_diag, budget_cap)
                if c_score > best_cand_score + 1e-6:
                    best_cand_score = c_score
                    best_cand_diag = cand_diag
                    best_cand_lib = cand_lib

            if is_training:
                self.update_surrogate()
            elif not self.shuffle_outcomes and local_trials:
                local_surr = DualEpistasisSurrogate(lam=4.0)
                local_surr.fit(self.trials + local_trials, shuffle_outcomes=False)

            promoted = False
            if best_cand_diag is not None and best_cand_lib is not None:
                p_score = self.score_candidate(cur_diag, budget_cap)
                ok, _ = self.gate.evaluate_promotion(
                    lineage_id=lineage_id, generation=gen, parent=cur_diag, candidate=best_cand_diag,
                    selector_score_parent=p_score, selector_score_cand=best_cand_score,
                )
                if ok:
                    cur_spec = best_cand_diag.spec
                    cur_diag = best_cand_diag
                    cur_lib = best_cand_lib
                    promoted = True

            gen_history.append(
                {
                    "generation": gen, "promoted": promoted, "spec": cur_spec.to_dict(),
                    "val_solve": cur_diag.val_solve_rate, "vis_accept": cur_diag.vis_accept_rate,
                    "masq_gap": cur_diag.masquerade_gap, "mean_ops": cur_diag.mean_ops, "utility": cur_diag.utility,
                }
            )

        if cur_lib.cross_schemas and cur_diag.unsolvable_fp == 0:
            self.record_cross_schemas(cur_diag.domain, cur_lib.cross_schemas)

        return {
            "final_spec": cur_spec, "final_lib": cur_lib, "final_dev_diag": cur_diag,
            "gen_history": gen_history, "predictions": episode_predictions,
            "meta_ops": meta_ops_total, "meta_queries": meta_queries_total,
            "receipts_count": len(self.gate.receipts),
        }
