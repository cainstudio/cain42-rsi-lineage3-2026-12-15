"""Non-stationary regime stream and second/third-order controllers.

The regime stream is generated online.  Controllers see only past outcomes and
the current task's visible examples; they never see the regime label or the
hidden evaluation of future tasks.

Second-order process S2(phi): a sliding-window strategy selector.
Third-order process T3: selects/modifies S2's configuration (window,
exploration, allocation cap, enabled strategies, routing prior, acceptance
floor) from development-stream evidence, then freezes it for confirmatory
held-out streams.
"""
from __future__ import annotations

import math
import random

from cain.meta_evo_v10.prim30_core import (
    BASE, Ctx, eval_expr, program_matches, strip_hidden, visible_pairs,
)
from cain.meta_evo_v10.prim30_discovery import (
    discover_brq, discover_exact_quotient, discover_linear2,
    discover_precomp_brute, discover_schema_two, discover_with_primitive,
    induce_schema_two,
)
from cain.meta_evo_v10.prim30_schemas import apply_relation, mine_and_validate
from cain.meta_evo_v10.prim30_compose import discover_operator_sequence
from cain.meta_evo_v10.prim30_core import PRIMITIVES
from cain.meta_evo_v10.prim30_families import build_str_basis, build_str_task, STR_BASE, STR_BASE_NAMES

STRATEGIES = ["EXACT_C0", "EXACT_C1", "EXACT_C2", "BRQ", "BRUTE", "LINEAR",
              "SCHEMA2", "RELATION", "PRIMITIVE", "NESTED"]

REGIME_ORDER_1 = ["EXACT", "SCHEMA", "BREAK", "ADD", "MIX", "NOISE", "UNSEEN",
                  "EXACT", "ADV", "EXACT"]
REGIME_ORDER_2 = ["SCHEMA", "BREAK", "EXACT", "UNSEEN", "ADD", "NOISE", "MIX",
                  "ADV", "EXACT", "SCHEMA"]
REGIME_ORDER_3 = ["BREAK", "MIX", "EXACT", "NOISE", "UNSEEN", "ADD", "SCHEMA",
                  "STATEFUL", "ADV", "EXACT"]

SCHEDULE_TEMPLATES = {
    "S1": REGIME_ORDER_1,
    "S2": REGIME_ORDER_2,
    "S3": REGIME_ORDER_3,
}

_REGIME_PAIRS = [("len", "range"), ("sum", "len"), ("sum_sq", "range"),
                 ("max", "min"), ("len", "max"), ("sum", "range"),
                 ("sum_sq", "min"), ("max", "range")]
_LIB_PAIRS = [("len", "range"), ("sum", "len"), ("sum_sq", "range"), ("max", "min")]


def _b(n):
    return BASE[n]


def _pair(a, b):
    return lambda x: _b(a)(x) * _b(b)(x)


def regime_fn(regime, idx):
    a, b = _REGIME_PAIRS[idx % len(_REGIME_PAIRS)]
    c, d = _REGIME_PAIRS[(idx + 3) % len(_REGIME_PAIRS)]
    la, lb = _LIB_PAIRS[idx % len(_LIB_PAIRS)]
    u = ["sum", "max", "min", "range", "len"][idx % 5]
    ccoef = [1, 2, 3, 4, 5][idx % 5]
    T = _pair(a, b)
    if regime in ("EXACT", "RETURN"):
        return T
    if regime == "SCHEMA":
        # 5-factor target: an inherited square primitive times a base feature
        return lambda x, la=la, lb=lb, u=u: (_b(la)(x) * _b(lb)(x)) ** 2 * _b(u)(x)
    if regime == "BREAK":
        # 6-factor Gen-2 target: (a*b)^2 * u * v, requires C2
        v = ["len", "sum", "min", "range"][(idx + 2) % 4]
        return lambda x, la=la, lb=lb, u=u, v=v: (
            (_b(la)(x) * _b(lb)(x)) ** 2 * _b(u)(x) * _b(v)(x))
    if regime == "ADD":
        return lambda x, a=a, b=b, ccoef=ccoef: ccoef * _b(a)(x) - (ccoef - 1) * _b(b)(x)
    if regime == "MIX":
        return lambda x, la=la, lb=lb, u=u, ccoef=ccoef: (
            (_b(la)(x) * _b(lb)(x)) ** 2 + ccoef * _b(u)(x))
    if regime == "NOISE":
        return lambda x, T=T, ccoef=ccoef: T(x) + ccoef
    if regime == "UNSEEN":
        return lambda x, la=la, lb=lb, u=u: (_b(la)(x) * _b(lb)(x)) ** 2 + _b(u)(x) ** 2
    if regime == "ADV":
        return lambda x, la=la, lb=lb: ((_b(la)(x) * _b(lb)(x)) ** 2
                                        + _b(la)(x) * _b(lb)(x))
    if regime == "STATEFUL":
        return lambda x: PRIMITIVES["prefix_max_sum"](x) * _b("len")(x)
    raise ValueError(regime)


def build_inherited_library(seed=770001):
    """Offline inherited G1/G2 primitives, identical for every controller."""
    from cain.meta_evo_v10.prim30_core import build_basis, build_task
    from cain.meta_evo_v10.prim30_discovery import discover_exact_quotient
    c0 = build_basis()
    ctx = Ctx()
    # G1: (a*b)^2
    p1 = []
    for i, (a, b) in enumerate(_LIB_PAIRS):
        fn = (lambda x, a=a, b=b: (_b(a)(x) * _b(b)(x)) ** 2)
        t = build_task(fn, seed, f"INH1|{i}")
        r = discover_exact_quotient(c0, [t], ctx)
        if r:
            p1.append(r[0])
    extra1 = [(p["expr"], lambda x, _e=p["expr"]: eval_expr(_e, x)) for _k, p in p1]
    c1 = build_basis(extra1)
    # G2: P1 * u
    us = ["sum", "max", "min", "range"]
    p2 = []
    for i, (a, b) in enumerate(_LIB_PAIRS):
        u = us[i % len(us)]
        fn = (lambda x, a=a, b=b, u=u: (_b(a)(x) * _b(b)(x)) ** 2 * _b(u)(x))
        t = build_task(fn, seed, f"INH2|{i}")
        r = discover_exact_quotient(c1, [t], ctx)
        if r:
            p2.append(r[0])
    extra2 = [(p["expr"], lambda x, _e=p["expr"]: eval_expr(_e, x)) for _k, p in p2]
    c2 = build_basis(extra1 + extra2)
    return c0, c1, c2, p1 + p2, ctx.ops.n


def make_schedule(template, seed, n_blocks=10, block_len=10):
    order = SCHEDULE_TEMPLATES[template]
    rng = random.Random(f"schedule|{template}|{seed}")
    # small jitter in block length; first blocks are always >= 6
    blocks = []
    for i, reg in enumerate(order[:n_blocks]):
        L = block_len + (rng.randint(-2, 2) if i else 0)
        blocks.append((reg, max(5, L)))
    return blocks


def make_stationary(regime, seed, n_tasks=60):
    return [(regime, n_tasks)]


def generate_stream(blocks, seed):
    tasks = []
    labels = []
    idx = 0
    for bi, (reg, L) in enumerate(blocks):
        for j in range(L):
            fn = regime_fn(reg, idx + j)
            tag = f"REG|{reg}|{bi}|{j}"
            from cain.meta_evo_v10.prim30_core import build_task
            tasks.append(build_task(fn, seed + bi, tag))
            labels.append(reg)
        idx += L
    return tasks, labels


# ---------------------------------------------------------------------------
# Strategy execution
# ---------------------------------------------------------------------------

def _catalog_schema_solve(task, basis, ctx):
    vis = visible_pairs(strip_hidden(task))
    for schema in ("SELF_DIAG", "FIXED_FACTOR:sum_sq", "FIXED_FACTOR:len",
                   "FIXED_FACTOR:sum", "FIXED_FACTOR:max", "FIXED_FACTOR:min"):
        r = discover_schema_two({"schema": schema}, basis, [task], ctx, fallback=False)
        if r and program_matches(r[0][1], vis):
            return r[0][1], f"SCHEMA:{schema}"
    return None, "SCHEMA_MISS"


def run_strategy(name, task, basis, ctx, relation_corpus=None, nested_depth=3, basis_c1=None, basis_c2=None):
    vis = visible_pairs(strip_hidden(task))
    prog = None
    mode = name
    if name == "EXACT_C0":
        r = discover_exact_quotient(basis, [task], ctx)
        prog = r[0][1] if r else None
        mode = "QUOTIENT_C0"
    elif name == "EXACT_C1":
        r = discover_exact_quotient(basis_c1 or basis, [task], ctx)
        prog = r[0][1] if r else None
        mode = "QUOTIENT_C1"
    elif name == "EXACT_C2":
        r = discover_exact_quotient(basis_c2 or basis_c1 or basis, [task], ctx)
        prog = r[0][1] if r else None
        mode = "QUOTIENT_C2"
    elif name == "BRQ":
        r = discover_brq(basis, [task], ctx, B=64)
        prog = r[0][1] if r else None
        mode = "BRQ"
    elif name == "BRUTE":
        r = discover_precomp_brute(basis, [task], ctx)
        prog = r[0][1] if r else None
        mode = "BRUTE"
    elif name == "LINEAR":
        r = discover_linear2(basis, [task], ctx)
        prog = r[0][1] if r else None
        mode = "LINEAR"
    elif name == "SCHEMA2":
        prog, mode = _catalog_schema_solve(task, basis, ctx)
        if prog is None:
            r = discover_exact_quotient(basis_c1 or basis, [task], ctx)
            prog = r[0][1] if r else None
            mode = "QUOTIENT_FALLBACK"
    elif name == "RELATION":
        if relation_corpus and len(relation_corpus) >= 3:
            rel, fk, p, _info = mine_and_validate(relation_corpus[:-1], relation_corpus[-1],
                                                  basis, ctx)
            if rel is not None:
                prog = p
                mode = f"RELATION:{rel}"
        if prog is None:
            r = discover_exact_quotient(basis, [task], ctx)
            prog = r[0][1] if r else None
            mode = "RELATION_FALLBACK"
    elif name == "PRIMITIVE":
        for op in PRIMITIVES:
            r = discover_with_primitive(op, basis, [task], ctx)
            if r:
                prog = r[0][1]
                mode = f"PRIM:{op}"
                break
    elif name == "NESTED":
        p, _d = discover_operator_sequence(task, basis, ctx, max_depth=nested_depth)
        prog = p
        mode = "NESTED"
    else:
        raise ValueError(name)
    accepted = bool(prog is not None and program_matches(prog, vis))
    solved = bool(accepted and program_matches(prog, task["hidden_eval"]))
    return {
        "strategy": name,
        "accepted": accepted,
        "solved": solved,
        "false_positive": bool(accepted and not solved),
        "ops": ctx.ops.n,
        "program": prog,
        "mode": mode,
    }


class RelationTracker:
    """Cheap online relation reuse: apply the last relation, re-mine after failures."""

    def __init__(self):
        self.rel = None
        self.fk = None
        self.fails = 0
        self.remines = 0

    def solve(self, task, corpus, basis, ctx):
        from cain.meta_evo_v10.prim30_core import program_matches as pm
        from cain.meta_evo_v10.prim30_core import visible_pairs as vp
        from cain.meta_evo_v10.prim30_core import strip_hidden as sh
        if self.rel is not None:
            p = apply_relation(self.rel, self.fk, task, basis, ctx)
            if p and pm(p, vp(sh(task))):
                self.fails = 0
                return p, f"RELATION_REUSE:{self.rel}"
            self.fails += 1
        if self.rel is None or self.fails >= 2:
            if corpus and len(corpus) >= 4:
                rel, fk, p, _info = mine_and_validate(corpus[:-1], corpus[-1], basis, ctx)
                self.remines += 1
                if rel is not None:
                    self.rel, self.fk = rel, fk
                    self.fails = 0
                    return p, f"RELATION_MINE:{rel}"
            self.fails = 0
        return None, "RELATION_MISS"


def precompute_outcomes(tasks, labels, basis, cap=400_000, nested_depth=3,
                        strategies=None, basis_c1=None, basis_c2=None):
    strategies = strategies or STRATEGIES
    out = []
    history = []
    tracker = RelationTracker()
    for i, t in enumerate(tasks):
        row = {}
        for st in strategies:
            ctx = Ctx(cap=cap)
            if st == "RELATION":
                corpus = history[-4:] + [t]
                prog, mode = tracker.solve(t, corpus, basis, ctx)
                if prog is None:
                    from cain.meta_evo_v10.prim30_discovery import discover_exact_quotient
                    r = discover_exact_quotient(basis, [t], ctx)
                    prog = r[0][1] if r else None
                    mode = "RELATION_FALLBACK"
                from cain.meta_evo_v10.prim30_core import program_matches as pm
                from cain.meta_evo_v10.prim30_core import visible_pairs as vp
                from cain.meta_evo_v10.prim30_core import strip_hidden as sh
                accepted = bool(prog is not None and pm(prog, vp(sh(t))))
                solved = bool(accepted and pm(prog, t["hidden_eval"]))
                row[st] = {"strategy": st, "accepted": accepted, "solved": solved,
                           "false_positive": bool(accepted and not solved),
                           "ops": min(ctx.ops.n, cap), "program": prog, "mode": mode}
            else:
                row[st] = run_strategy(st, t, basis, ctx, relation_corpus=None,
                                       nested_depth=nested_depth, basis_c1=basis_c1,
                                       basis_c2=basis_c2)
                row[st]["ops"] = min(row[st]["ops"], cap)
        out.append(row)
        history.append(t)
    return out


# ---------------------------------------------------------------------------
# Controllers
# ---------------------------------------------------------------------------

class Frozen:
    def __init__(self, strategy):
        self.strategy = strategy
        self.name = f"FROZEN_{strategy}"

    def reset(self):
        pass

    def choose(self, t, rows, rng):
        return self.strategy

    def update(self, t, trace):
        pass


class RandomCtrl:
    def __init__(self, strategies, seed=0):
        self.strategies = strategies
        self.rng = random.Random(seed)
        self.name = "RANDOM"

    def reset(self):
        pass

    def choose(self, t, rows, rng):
        return self.rng.choice(self.strategies)

    def update(self, t, trace):
        pass


class NonRecAdaptive:
    def __init__(self, strategies, switch_after=3):
        self.strategies = strategies
        self.switch_after = switch_after
        self.cur = strategies[0]
        self.fails = 0
        self.name = "NONREC_ADAPTIVE"

    def reset(self):
        self.cur = self.strategies[0]
        self.fails = 0

    def choose(self, t, rows, rng):
        return self.cur

    def update(self, t, trace):
        solved = bool(trace and trace[0][2])
        if solved:
            self.fails = 0
        else:
            self.fails += 1
            if self.fails >= self.switch_after:
                i = self.strategies.index(self.cur)
                self.cur = self.strategies[(i + 1) % len(self.strategies)]
                self.fails = 0


DEFAULT_PHI = {
    "window": 16,
    "lambda_cost": 0.000002,
    "explore": 0.08,
    "epsilon": 0.0,
    "alloc_cap": 400_000,
    "max_tries": 9,
    "enable_relation": True,
    "enable_primitive": True,
    "routing": "score",
    "hysteresis": 0.0,
}


class PortfolioController:
    """Second-order process: ordered portfolio with early exit.

    It learns a per-strategy score from recent success and cost, orders the
    enabled strategies, and runs them until one accepts a visible-consistent
    program or the allocation cap is exhausted.  A wrong visible-consistent
    program is a real false positive and is not observable to the controller.
    """

    def __init__(self, strategies, phi=None, seed=0, name="PORTFOLIO"):
        self.strategies = list(strategies)
        self.phi = dict(DEFAULT_PHI)
        if phi:
            self.phi.update(phi)
        self.rng = random.Random(seed)
        self.name = name
        self.reset()

    def reset(self):
        self.hist = []          # (strategy, accepted, solved, ops, first)
        self.first_hist = []
        self.cur = None
        self.switches = []

    def _enabled(self):
        out = []
        for s in self.strategies:
            if s == "RELATION" and not self.phi.get("enable_relation", True):
                continue
            if s == "PRIMITIVE" and not self.phi.get("enable_primitive", True):
                continue
            out.append(s)
        return out or ["EXACT_C0"]

    def _score(self, s):
        W = int(self.phi.get("window", 16))
        rec = [h for h in self.hist[-W:] if h[0] == s and h[4] == 0]
        if not rec:
            # prior: cheap general strategies first
            prior = {"EXACT_C0": 0.55, "EXACT_C1": 0.55, "EXACT_C2": 0.55,
                     "SCHEMA2": 0.50, "BRQ": 0.45, "LINEAR": 0.40,
                     "BRUTE": 0.35, "RELATION": 0.35, "PRIMITIVE": 0.15,
                     "NESTED": 0.20}
            return prior.get(s, 0.2)
        succ = sum(1 for h in rec if h[1]) / len(rec)
        cost = sum(h[3] for h in rec) / len(rec)
        return succ - float(self.phi.get("lambda_cost", 0.00002)) * cost

    def order(self):
        enabled = self._enabled()
        scored = sorted(enabled, key=lambda s: -self._score(s))
        if self.phi.get("routing") == "schema_first":
            scored.sort(key=lambda s: (s != "SCHEMA2", -self._score(s)))
        elif self.phi.get("routing") == "quotient_first":
            scored.sort(key=lambda s: (s != "EXACT_C0", -self._score(s)))
        hyst = float(self.phi.get("hysteresis", 0.0))
        if hyst > 0 and self.cur in scored and scored[0] != self.cur:
            cur_score = self._score(self.cur)
            top_score = self._score(scored[0])
            if top_score - cur_score < hyst:
                scored.remove(self.cur)
                scored.insert(0, self.cur)
        if self.phi.get("epsilon", 0.0) and self.rng.random() < self.phi["epsilon"]:
            self.rng.shuffle(scored)
        return scored

    def choose(self, t, rows, rng):
        order = self.order()
        first = order[0]
        if self.cur is not None and first != self.cur:
            self.switches.append(t)
        self.cur = first
        return order

    def update(self, t, trace):
        for i, (s, accepted, solved, ops) in enumerate(trace):
            self.hist.append((s, accepted, solved, ops, 0 if i == 0 else 1))
        if trace:
            self.first_hist.append(trace[0][0])


class HigherOrderDisabled(PortfolioController):
    """Ablation: the third-order change is removed entirely (default process)."""

    def __init__(self, strategies, phi=None, seed=0):
        super().__init__(strategies, DEFAULT_PHI, seed, name="HIGHER_ORDER_DISABLED")


def simulate(ctrl, outcomes, labels, alloc_cap=None):
    """Simulate any controller.  Portfolio-style controllers return an order."""
    ctrl.reset()
    rows = []
    rng = random.Random(12345)
    for i, (row, lab) in enumerate(zip(outcomes, labels)):
        choice = ctrl.choose(i, row, rng)
        cap = alloc_cap if alloc_cap is not None else getattr(ctrl, "phi", {}).get("alloc_cap", 10**9)
        if isinstance(choice, list):
            order = choice
            max_tries = int(getattr(ctrl, "phi", {}).get("max_tries", len(order)))
            spent = 0
            trace = []
            accepted_prog = None
            solved = False
            accepted_any = False
            fp = False
            mode = "NONE"
            chosen = "ABSTAIN"
            for s in order[:max_tries]:
                if spent >= cap:
                    break
                o = row[s]
                spent += o["ops"]
                trace.append((s, o["accepted"], o["solved"], o["ops"]))
                mode = o["mode"]
                if o["accepted"]:
                    accepted_any = True
                    chosen = s
                    accepted_prog = o["program"]
                    solved = bool(o["solved"])
                    fp = bool(not solved)
                    break
            ctrl.update(i, trace)
            rows.append({"t": i, "regime": lab, "strategy": chosen,
                         "solved": solved, "accepted": accepted_any, "fp": fp,
                         "ops": spent, "mode": mode, "program": accepted_prog,
                         "tried": [t[0] for t in trace]})
        else:
            s = choice
            o = row[s]
            solved = bool(o["solved"] and o["ops"] <= cap)
            fp = bool(o["accepted"] and not solved)
            rows.append({"t": i, "regime": lab, "strategy": s, "solved": solved,
                         "accepted": o["accepted"], "fp": fp, "ops": o["ops"],
                         "mode": o["mode"], "program": o["program"],
                         "tried": [s]})
            ctrl.update(i, [(s, o["accepted"], solved, o["ops"])])
    return rows


def _change_points(labels):
    return [i for i in range(1, len(labels)) if labels[i] != labels[i - 1]]


def metrics(rows, labels, oracle_rows=None):
    n = len(rows)
    solved = sum(r["solved"] for r in rows)
    ops = sum(r["ops"] for r in rows)
    fps = sum(1 for r in rows if r.get("fp"))
    changes = _change_points(labels)
    delays, recovery = [], []
    for cp in changes:
        prior = [r["strategy"] for r in rows[max(0, cp - 3):cp]]
        modal = max(set(prior), key=prior.count) if prior else None
        d = None
        for j in range(cp, min(n, cp + 20)):
            if rows[j]["solved"]:
                d = j - cp
                break
        delays.append(d if d is not None else 20)
        rec = None
        for j in range(cp, max(cp, n - 2)):
            if all(rows[k]["solved"] for k in range(j, min(n, j + 3))):
                rec = j - cp
                break
        recovery.append(rec if rec is not None else n - cp)
    switches, stationary_tasks = 0, 0
    for i in range(1, n):
        if labels[i] == labels[i - 1]:
            stationary_tasks += 1
            if rows[i].get("tried", [rows[i]["strategy"]])[:1] != rows[i - 1].get("tried", [rows[i - 1]["strategy"]])[:1]:
                switches += 1
    returns = [r["solved"] for i, r in enumerate(rows)
               if labels[i] in ("EXACT", "RETURN") and i > 0
               and labels[i - 1] not in ("EXACT", "RETURN")]
    per = {}
    for i, r in enumerate(rows):
        lab = r.get("regime", labels[i])
        per.setdefault(lab, []).append(r["solved"])
    per_rate = {k: sum(v) / len(v) for k, v in per.items()}
    schema_wrong_regimes = {"BREAK", "MIX", "UNSEEN", "ADV", "NOISE"}
    schema_tasks = [r for r in rows if r["regime"] in schema_wrong_regimes]
    schema_wrong_accept = sum(1 for r in schema_tasks
                              if r["strategy"] == "SCHEMA2" and r["fp"])
    schema_rejection = (sum(1 for r in schema_tasks
                            if r["strategy"] != "SCHEMA2" or r["solved"])
                        / max(1, len(schema_tasks)))
    regret = 0
    if oracle_rows:
        for r, o in zip(rows, oracle_rows):
            regret += (1 if o["solved"] else 0) - (1 if r["solved"] else 0)
    return {
        "n": n, "solved": solved, "solve_rate": solved / max(1, n),
        "ops": ops, "ops_per_task": ops / max(1, n),
        "false_positives": fps,
        "mean_detection_delay": sum(delays) / max(1, len(delays)) if delays else 0.0,
        "max_detection_delay": max(delays) if delays else 0,
        "mean_recovery": sum(recovery) / max(1, len(recovery)) if recovery else 0.0,
        "false_alarm_rate": switches / max(1, stationary_tasks),
        "return_solve_rate": sum(returns) / max(1, len(returns)) if returns else None,
        "per_regime_solve": per_rate,
        "schema_wrong_accepts": schema_wrong_accept,
        "schema_rejection_accuracy": schema_rejection,
        "oracle_regret": regret,
        "mean_ops_per_solve": ops / max(1, solved),
    }


def oracle_rows(outcomes):
    out = []
    for row in outcomes:
        best = None
        for s, o in row.items():
            if o["solved"] and (best is None or o["ops"] < best["ops"]):
                best = dict(o)
        if best is None:
            best = {"solved": False, "accepted": False, "fp": False, "ops": 0,
                    "mode": "NONE", "program": None, "strategy": "ORACLE"}
        out.append(best)
    return out


PHI_GRID = []
for w in (8, 16, 32):
    for lam in (0.0, 0.000002, 0.00002, 0.0002):
        for mt in (3, 5, 9):
            PHI_GRID.append({"window": w, "lambda_cost": lam, "explore": 0.08,
                             "epsilon": 0.0, "alloc_cap": 400_000,
                             "max_tries": mt, "enable_relation": True,
                             "enable_primitive": True, "routing": "score",
                             "hysteresis": 0.0})
for hyst in (0.0, 0.02, 0.05, 0.1):
    PHI_GRID.append({"window": 16, "lambda_cost": 0.0, "explore": 0.08,
                     "epsilon": 0.0, "alloc_cap": 400_000, "max_tries": 9,
                     "enable_relation": True, "enable_primitive": True,
                     "routing": "score", "hysteresis": hyst})
for en_rel in (False, True):
    for en_prim in (False, True):
        for routing in ("score", "schema_first", "quotient_first"):
            PHI_GRID.append({"window": 16, "lambda_cost": 0.000002,
                             "explore": 0.08, "epsilon": 0.0,
                             "alloc_cap": 400_000, "max_tries": 9,
                             "enable_relation": en_rel,
                             "enable_primitive": en_prim, "routing": routing,
                             "hysteresis": 0.0})
_seen = set()
_uniq = []
for p in PHI_GRID:
    k = tuple(sorted(p.items()))
    if k not in _seen:
        _seen.add(k)
        _uniq.append(p)
PHI_GRID = _uniq


def dev_objective(sim, labels):
    # solve rate is primary; ops are normalised per 100k operations
    return (sim["solve_rate"]
            - 0.05 * (sim["ops"] / max(1, sim["n"])) / 100000.0
            - 0.5 * (sim["false_positives"] / max(1, sim["n"]))
            - 0.05 * sim["false_alarm_rate"])


def select_phi(dev_data, strategies, start_phi=None):
    """T3: evaluate candidate second-order process configurations on dev streams.

    A candidate is eligible only if its mean dev solve rate is within 0.005 of
    the default process; among eligible candidates, maximise the composite
    objective (solve, ops, false alarms).
    """
    # default process baseline
    base_scores = []
    for outcomes, labels in dev_data:
        ctrl = PortfolioController(strategies, DEFAULT_PHI, seed=7)
        rows = simulate(ctrl, outcomes, labels,
                        alloc_cap=DEFAULT_PHI.get("alloc_cap"))
        base_scores.append(metrics(rows, labels)["solve_rate"])
    base_solve = sum(base_scores) / max(1, len(base_scores))

    best = None
    trials = []
    for phi in PHI_GRID:
        p = dict(start_phi or {})
        p.update(phi)
        scores, solves = [], []
        for outcomes, labels in dev_data:
            ctrl = PortfolioController(strategies, p, seed=7)
            rows = simulate(ctrl, outcomes, labels, alloc_cap=p.get("alloc_cap"))
            m = metrics(rows, labels)
            scores.append(dev_objective(m, labels))
            solves.append(m["solve_rate"])
        sc = sum(scores) / len(scores)
        sv = sum(solves) / len(solves)
        eligible = sv >= base_solve - 0.005
        trials.append({"phi": p, "score": sc, "solve": sv, "eligible": eligible})
        if eligible and (best is None or sc > best[0]):
            best = (sc, p)
    if best is None:
        return dict(DEFAULT_PHI), 0.0, trials
    return best[1], best[0], trials
