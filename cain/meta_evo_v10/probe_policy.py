"""RSI-POL-1 — probe policy under unidentifiable alignment.

Motivation
----------
RSI-OBS-1 measured the observability law: random probing detects a support-mass f error with
probability 1-(1-f)^r; an extremal probe catches an aligned tail in one label; a misaligned
interior band defeats it; f=0 defeats every observable probe.

The open policy question is: can a controller choose the *right* probe design per task?  This
module makes the identifiability condition explicit.  For a fixed seed, every family shares the
same visible inputs, query pool and check set; only the hidden truth's divergence set differs.
Therefore any **label-free** score is identical across families, and unlabelled adaptivity
cannot choose tail vs band.  The only available adaptivity is **label-dependent stopping**: an
extremal probe first, then random probes with a Bayesian stop rule that uses the absence of
detection.

Policies:
  BASE        no gate
  EXT1        1 extremal probe
  R4/R8/R16   r uniform random probes
  EXT4/8/16   extremal + (r-1) random probes
  SEQ4/8/16   extremal + random probes with a stop rule (max r-1 random)
  ADAPT_RIVAL label-free rival-disagreement score chooses EXT1 or R8 (expected unidentifiable)
  ORACLE1     one probe from the divergence band (diagnostic upper bound)

Every fit, certificate check, probe evaluation and label is charged.
"""
from __future__ import annotations

import math
import random

from . import observability_limit as O
from . import query_or_invent as D
from . import separating_certificate as S

BASE = O.BASE
UNION = O.UNION
STATUS = "AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"

# Declared prior over support mass for the sequential stop rule.  Frozen before test seeds.
F_PRIOR = ((0.0, 0.25), (0.01, 0.15), (0.03, 0.15), (0.1, 0.20), (0.2, 0.15), (0.5, 0.10))
STOP_TAU = 0.10
F_MIN = 0.05

POLICIES = ("BASE", "EXT1", "R4", "R8", "R16", "EXT4", "EXT8", "EXT16",
            "SEQ4T25", "SEQ8T25", "SEQ16T25", "ADAPT_RIVAL", "ORACLE_POLICY", "ORACLE1")


def build_task(fam, seed):
    """Observable data are family-independent; only the hidden truth differs."""
    rng_obs = random.Random(f"pol1|{seed}")
    vis = D.gen(rng_obs, 8, 12, 16)
    pool = [[rng_obs.randint(-3, 3) for _ in range(rng_obs.randint(1, 8))] for _ in range(20)]
    check = [[rng_obs.randint(-3, 3) for _ in range(rng_obs.randint(1, 8))] for _ in range(20)]
    rng_hid = random.Random(f"pol1|{fam.name}|{seed}")
    hid = fam.hidden_gen(rng_hid)
    if fam.name == "COINCIDENT":
        obs = set(O.domain_set()) | {tuple(x) for x in vis + pool + check}

        def fn(x, obs=obs):
            return sum(x) + (1 if tuple(x) not in obs else 0)
    else:
        pred = fam.predicate

        def fn(x, pred=pred):
            return sum(x) + (1 if pred(x) else 0)
    return {"kind": fam.name, "axis": fam.axis, "f": fam.f, "name": "sum+1[divergent]",
            "task_seed": seed, "fn": fn,
            "visible": [(x, fn(x)) for x in vis], "hidden": [(x, fn(x)) for x in hid],
            "pool": pool, "check": check, "oracle_probe": fam.oracle_probe}


def alignment_score(task, base=None):
    """Label-free score: fraction of consistent rivals that disagree with the commit at the
    extremal input.  Identical across families because the observable data are identical."""
    if base is None:
        base = O.identify(task)
    if not base["identified"]:
        return 0.5
    committed = base["space"][base["members"][0]]
    rm = D.fit(UNION, base["data"])
    ext = O.extremal_probe()
    rivals = [m for m in rm if UNION[m][0] != committed[0]]
    if not rivals:
        return 0.5
    d = sum(1 for m in rivals
            if D.safe(UNION[m][1], ext) != D.safe(committed[1], ext))
    return d / len(rivals)


def _random_probes(task, policy, n):
    rng = random.Random(f"pol1|{policy}|{task['task_seed']}")
    dom = O.build_domain()
    out, seen = [], set()
    while len(out) < n:
        x = dom[rng.randrange(len(dom))]
        if tuple(x) not in seen:
            seen.add(tuple(x))
            out.append(list(x))
    return out


def _post_detectable(k, tau=STOP_TAU):
    """Posterior probability that f >= F_MIN after k random non-detections."""
    N = len(O.build_domain())
    ws = []
    for f, w in F_PRIOR:
        K = int(round(f * N))
        if K <= 0:
            lik = 1.0
        elif N - K < k:
            lik = 0.0
        else:
            lik = math.comb(N - K, k) / math.comb(N, k)
        ws.append((f, w * lik))
    tot = sum(w for _, w in ws)
    if tot <= 0:
        return 0.0
    return sum(w for f, w in ws if f >= F_MIN) / tot


def _probes(task, policy, seed):
    ext = O.extremal_probe()
    if policy == "BASE":
        return []
    if policy == "EXT1":
        return [ext]
    if policy in ("R4", "R8", "R16"):
        return _random_probes(task, policy, int(policy[1:]))
    if policy in ("EXT4", "EXT8", "EXT16"):
        return [ext] + _random_probes(task, policy, int(policy[3:]) - 1)
    if policy in ("SEQ4T25", "SEQ8T25", "SEQ16T25"):
        cap_s, tau_s = policy[3:].split("T")
        cap = int(cap_s) - 1
        tau = float(tau_s) / 100.0
        out = [ext]
        rng = random.Random(f"pol1|{policy}|{task['task_seed']}")
        dom = O.build_domain()
        seen = {tuple(ext)}
        for k in range(1, cap + 1):
            if k > 1 and _post_detectable(k - 1, tau) < tau:
                break
            x = dom[rng.randrange(len(dom))]
            while tuple(x) in seen:
                x = dom[rng.randrange(len(dom))]
            seen.add(tuple(x))
            out.append(list(x))
        return out
    if policy == "ADAPT_RIVAL":
        sc = alignment_score(task)
        return [ext] if sc >= 0.5 else _random_probes(task, policy, 8)
    if policy == "ORACLE_POLICY":
        # Family-aware diagnostic upper bound: tail -> extremal; band -> 16 random;
        # no-error -> no probe.
        if task["axis"] in ("len", "mag"):
            return [ext]
        if task["axis"] == "band":
            return _random_probes(task, policy, 16)
        return []
    if policy == "ORACLE1":
        return [list(task["oracle_probe"])] if task["oracle_probe"] is not None else []
    raise ValueError(policy)


def evaluate(task, policy, seed, base=None):
    if base is None:
        base = O.identify(task)
    space = list(base["space"])
    members = list(base["members"])
    data = list(base["data"])
    labels = base["labels"]
    ops = base["ops"]
    identified = base["identified"]
    detected = False
    planned = _probes(task, policy, seed) if identified else []
    used = 0
    if identified:
        committed = space[members[0]]
        for x in planned:
            y = task["fn"](x)
            ops += 2
            labels += 1
            used += 1
            data.append((x, y))
            if D.safe(committed[1], x) != y:
                detected = True
                break
        if detected:
            space = list(UNION)
            members = D.fit(space, data)
            ops += len(space) * len(data)
            check = S.certificate_inputs(space, O.build_domain())
            n = D.n_classes(space, members, check)
            ops += len(members) * len(check)
            identified = bool(members) and n == 1
    correct = bool(identified and all(
        D.safe(space[members[0]][1], x) == y for x, y in task["hidden"]))
    return {
        "identified": bool(identified),
        "correct": bool(correct),
        "false_commit": bool(identified and not correct),
        "abstained": bool(not identified),
        "detected": bool(detected),
        "labels": labels,
        "ops": ops,
        "probes_used": used,
        "probes_planned": len(planned),
        "score": (round(alignment_score(task, base), 6) if policy == "ADAPT_RIVAL" else None),
        "committed": space[members[0]][0] if identified else None,
    }
