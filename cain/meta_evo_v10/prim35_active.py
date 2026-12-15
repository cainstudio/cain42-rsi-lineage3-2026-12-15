"""RSI-PRIM-35: active identifiability probes.

When two visible-consistent programs are both accepted, the controller searches
for an input where they disagree, queries the environment once, and keeps the
program that matches.  A passive control queries a random input instead.
"""
from __future__ import annotations

import random

from cain.meta_evo_v10.prim30_core import eval_program
from cain.meta_evo_v10.prim30_core import build_task
from cain.meta_evo_v10.prim30_regime import regime_fn
from cain.meta_evo_v10.prim33_adaptive import AdaptiveWindowController, per_regime

ALT_ORDER = ["LINEAR", "BRQ", "EXACT_C1", "SCHEMA2", "EXACT_C0"]


def gen_with_fns(blocks, seed):
    tasks, labels, fns = [], [], []
    idx = 0
    for bi, (reg, L) in enumerate(blocks):
        for j in range(L):
            fn = regime_fn(reg, idx + j)
            tasks.append(build_task(fn, seed + bi, f"REG|{reg}|{bi}|{j}"))
            labels.append(reg)
            fns.append(fn)
        idx += L
    return tasks, labels, fns


def find_witness(p1, p2, seed, max_tries=300):
    rng = random.Random(f"wit|{seed}")
    for _ in range(max_tries):
        x = [rng.randint(-9, 9) for _ in range(rng.randint(1, 20))]
        try:
            v1, v2 = eval_program(p1, x), eval_program(p2, x)
        except Exception:
            return x, None, None
        if v1 != v2:
            return x, v1, v2
    return None, None, None


def find_alt(row, first, p1):
    for s in ALT_ORDER:
        if s == first:
            continue
        o = row.get(s)
        if o and o.get("accepted") and o.get("program") is not None:
            if o["program"] != p1:
                return s, o["program"]
    return None, None


def simulate_probe(phi, outcomes, labels, fns, mode="active", max_queries=1):
    ctrl = AdaptiveWindowController(phi, seed=11)
    ctrl.reset()
    rows = []
    rng = random.Random(12345)
    queries = 0
    ambiguous = 0
    witnessed = 0
    resolved = 0
    for i, (row, lab) in enumerate(zip(outcomes, labels)):
        order = ctrl.choose(i, row, rng)
        spent = 0
        solved = accepted_any = fp = False
        chosen = "ABSTAIN"
        tried = []
        for s in order[:10]:
            o = row[s]
            spent += o["ops"]
            tried.append(s)
            if not o["accepted"]:
                continue
            p1 = o["program"]
            alt_s, p2 = find_alt(row, s, p1)
            if p2 is None:
                accepted_any = True
                chosen = s
                solved = bool(o["solved"])
                fp = bool(not solved)
                break
            ambiguous += 1
            if mode == "active":
                x, v1, v2 = find_witness(p1, p2, f"a|{i}|{s}")
            else:
                x = [rng.randint(-9, 9) for _ in range(rng.randint(1, 20))]
                v1 = v2 = None
            if x is None:
                accepted_any = True
                chosen = s
                solved = bool(o["solved"])
                fp = bool(not solved)
                break
            witnessed += 1
            try:
                y = fns[i](x)
            except Exception:
                y = None
            queries += 1
            if v1 is None:
                try:
                    v1 = eval_program(p1, x)
                    v2 = eval_program(p2, x)
                except Exception:
                    v1 = v2 = None
            if v1 == y:
                accepted_any = True
                chosen = s
                solved = bool(o["solved"])
                fp = bool(not solved)
                resolved += 1
                break
            if v2 == y:
                accepted_any = True
                chosen = alt_s
                solved = bool(row[alt_s]["solved"])
                fp = bool(not solved)
                # charge the validation cost but keep it out of the routing
                # history: the guard validates, it does not re-route learning
                spent += row[alt_s]["ops"]
                resolved += 1
                break
            # both wrong: reject and continue
        trace = [(t, row[t]["accepted"], row[t]["solved"], row[t]["ops"]) for t in tried]
        ctrl.update(i, trace)
        rows.append({"regime": lab, "strategy": chosen, "solved": solved,
                     "accepted": accepted_any, "fp": fp, "ops": spent,
                     "tried": tried})
    # headline metrics
    n = len(rows)
    sw = stat = 0
    for i in range(1, n):
        if labels[i] == labels[i - 1]:
            stat += 1
            if rows[i]["tried"][:1] != rows[i - 1]["tried"][:1]:
                sw += 1
    return rows, {"n": n, "solve_rate": sum(r["solved"] for r in rows) / max(1, n),
                  "false_positives": sum(1 for r in rows if r["fp"]),
                  "false_alarm_rate": sw / max(1, stat),
                  "ops_per_task": sum(r["ops"] for r in rows) / max(1, n),
                  "queries": queries, "ambiguous": ambiguous,
                  "witnessed": witnessed, "resolved": resolved,
                  "per_regime": per_regime(rows)}


def simulate_posthoc(phi, outcomes, labels, fns, mode="active", max_queries=1):
    """Run the PRIM-33 policy unchanged, then validate the accepted program.

    Routing and false-alarm behavior are exactly the baseline; only the
    accepted program is corrected/rejected using one query.
    """
    from cain.meta_evo_v10.prim33_adaptive import AdaptiveWindowController, simulate_aw
    kw = {k: phi[k] for k in ("w_short", "w_long", "drift", "threshold",
                              "recovery_len") if k in phi}
    rows = simulate_aw(AdaptiveWindowController(phi, seed=11, **kw), outcomes, labels)
    queries = witnessed = resolved = ambiguous = 0
    for i, r in enumerate(rows):
        s = r["strategy"]
        if s == "ABSTAIN":
            continue
        o = outcomes[i].get(s)
        if not o or not o.get("accepted") or o.get("program") is None:
            continue
        p1 = o["program"]
        alt_s, p2 = find_alt(outcomes[i], s, p1)
        if p2 is None:
            continue
        ambiguous += 1
        if mode == "active":
            x, v1, v2 = find_witness(p1, p2, f"p|{i}|{s}")
        else:
            rng = random.Random(f"passive|{i}|{s}")
            x = [rng.randint(-9, 9) for _ in range(rng.randint(1, 20))]
            v1 = v2 = None
        if x is None:
            continue
        witnessed += 1
        queries += 1
        r["ops"] += 2
        try:
            y = fns[i](x)
        except Exception:
            continue
        if v1 is None:
            try:
                v1, v2 = eval_program(p1, x), eval_program(p2, x)
            except Exception:
                continue
        if v1 == y:
            resolved += 1
        elif v2 == y:
            r["solved"] = bool(outcomes[i][alt_s]["solved"])
            r["fp"] = bool(not r["solved"])
            resolved += 1
        # both wrong: leave the original decision; it is a genuine miss
    n = len(rows)
    sw = stat = 0
    for i in range(1, n):
        if labels[i] == labels[i - 1]:
            stat += 1
            if rows[i]["tried"][:1] != rows[i - 1]["tried"][:1]:
                sw += 1
    return rows, {"n": n, "solve_rate": sum(r["solved"] for r in rows) / max(1, n),
                  "false_positives": sum(1 for r in rows if r["fp"]),
                  "false_alarm_rate": sw / max(1, stat),
                  "ops_per_task": sum(r["ops"] for r in rows) / max(1, n),
                  "queries": queries, "ambiguous": ambiguous,
                  "witnessed": witnessed, "resolved": resolved,
                  "per_regime": per_regime(rows)}
