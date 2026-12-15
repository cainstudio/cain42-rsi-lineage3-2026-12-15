"""RSI-XFER-2 — graph-domain axis selection with disagreement-targeted validation.

XFER-1 transferred the GRAM-1 selector to strings but exposed two measurement defects:
pooled predecessor failure (diluted by all-normal hidden sets) and axis-identity recovery
(ignores behavioural equivalence). XFER-2 corrects both and tests the corrected protocol
prospectively on a genuinely different structure: labelled undirected graphs.

Task: truth = m(G) if phi(G) <= theta else 0, where m is the edge count (the declared normal
branch). Declared axes: n, maxdeg, components, iso. Held-out axes: triangles, spread
(maxdeg - mindeg). Validation probes are chosen from a support set to maximise disagreement
among live candidates (SCHEMA-3's idea), not sampled at random.

Honest scope: graph features and the battery are domain-specific declarations; what transfers is
the selection/refusal protocol. Zero-edge graphs are avoided in the battery because m=0 makes the
normal and abnormal branches coincide.
"""
from __future__ import annotations

import itertools
import random


def G(n, edges):
    es = sorted({tuple(sorted(e)) for e in edges if e[0] != e[1] and 0 <= e[0] < n and 0 <= e[1] < n})
    return (n, tuple(es))


def feats(g):
    n, edges = g
    deg = [0] * n
    for u, v in edges:
        deg[u] += 1
        deg[v] += 1
    par = list(range(n))

    def find(a):
        while par[a] != a:
            par[a] = par[par[a]]
            a = par[a]
        return a

    for u, v in edges:
        par[find(u)] = find(v)
    comps = len({find(i) for i in range(n)}) if n else 0
    es = set(edges)
    tri = 0
    for a, b, c in itertools.combinations(range(n), 3):
        if ((a, b) in es or (b, a) in es) and ((a, c) in es or (c, a) in es) \
                and ((b, c) in es or (c, b) in es):
            tri += 1
    return {"n": n, "m": len(edges),
            "maxdeg": max(deg) if deg else 0, "mindeg": min(deg) if deg else 0,
            "components": comps, "iso": sum(1 for d in deg if d == 0),
            "triangles": tri, "spread": (max(deg) - min(deg)) if deg else 0}


AXES = {"n": lambda f: f["n"],
        "maxdeg": lambda f: f["maxdeg"],
        "components": lambda f: f["components"],
        "iso": lambda f: f["iso"]}
HELDOUT = {"triangles": lambda f: f["triangles"],
           "spread": lambda f: f["spread"]}
AXIS_ORDER = ("n", "maxdeg", "components", "iso")


def battery():
    out = []
    for k in range(1, 8):
        out.append(G(2 * k, [(2 * i, 2 * i + 1) for i in range(k)]))          # matching
        out.append(G(k + 1, [(0, i) for i in range(1, k + 1)]))               # star
        out.append(G(k + 1, [(i, i + 1) for i in range(k)]))                  # path
        out.append(G(k, [(i, (i + 1) % k) for i in range(k)]))                # cycle
    for k in range(2, 7):
        out.append(G(k, [(i, j) for i in range(k) for j in range(i + 1, k)]))  # clique
    for k in range(1, 9):
        out.append(G(k + 2, [(0, 1)]))                                        # one edge + isolates
    for k in range(1, 7):                                                     # k triangles on edge 0-1
        out.append(G(k + 2, [(0, 1)] + [(0, i) for i in range(2, k + 2)]
                               + [(1, i) for i in range(2, k + 2)]))
    for k in range(2, 7):                                                     # controlled spread k
        out.append(G(k + 2, [(0, i) for i in range(1, k + 1)]))
    return out


BATTERY = battery()
VALID_N = 6


def interval(axis, obs):
    phi = AXES[axis] if axis in AXES else HELDOUT[axis]
    lo, hi = -10 ** 9, 10 ** 9
    for g, y in obs:
        f = feats(g)
        v = phi(f)
        b = f["m"]
        if y == 0 and b == 0:
            continue
        if y == b:
            lo = max(lo, v)
        elif y == 0:
            hi = min(hi, v - 1)
        else:
            return None
    return (lo, hi) if lo <= hi else None


def _boundary(axis, theta):
    if axis == "n":
        return G(theta, [(0, 1)]) if theta >= 2 else G(2, [(0, 1)])
    if axis == "maxdeg":
        return G(theta + 1, [(0, i) for i in range(1, theta + 1)])
    if axis == "components":
        return G(2 * theta, [(2 * i, 2 * i + 1) for i in range(theta)])
    if axis == "iso":
        return G(theta + 2, [(0, 1)])
    return None


def random_graph(rng):
    for _ in range(200):
        n = rng.randint(2, 9)
        p = rng.choice([0.1, 0.2, 0.3, 0.4, 0.5, 0.7])
        g = G(n, [(i, j) for i in range(n) for j in range(i + 1, n) if rng.random() < p])
        if feats(g)["m"] > 0:
            return g
    return G(2, [(0, 1)])


def build_task(seed, axis, theta, family):
    rng = random.Random(f"xfer2|{family}|{theta}|{seed}")
    phi = AXES.get(axis) or HELDOUT[axis]
    normal = lambda g: phi(feats(g)) <= theta

    def fn(g):
        return feats(g)["m"] if normal(g) else 0

    vis = []
    for _ in range(20000):
        g = random_graph(rng)
        if normal(g):
            vis.append(g)
        if len(vis) >= 8:
            break
    b = _boundary(axis, theta)
    if b is not None and normal(b):
        vis.append(b)
    if not vis:
        vis = [G(2, [(0, 1)])]
    hid = [random_graph(rng) for _ in range(12)]
    support = [random_graph(rng) for _ in range(128)]
    heldout = [random_graph(rng) for _ in range(64)]
    return {"kind": family, "axis": axis, "theta": theta, "name": f"{axis}:{theta}",
            "fn": fn, "visible": [(g, fn(g)) for g in vis],
            "hidden": [(g, fn(g)) for g in hid],
            "support": support, "heldout": heldout,
            "hidden_abnormal": any(fn(g) != feats(g)["m"] for g in hid)}


def build_coincident(seed):
    rng = random.Random(f"xfer2|coincident|{seed}")
    vis = [random_graph(rng) for _ in range(8)]
    support = [random_graph(rng) for _ in range(128)]
    heldout = [random_graph(rng) for _ in range(64)]
    observable = set(vis) | set(support) | set(BATTERY)
    hid = []
    while len(hid) < 12:
        g = random_graph(rng)
        if g not in observable and g not in hid:
            hid.append(g)
    hs = set(hid)

    def fn(g):
        return feats(g)["m"] + (1 if g in hs else 0)

    return {"kind": "COINCIDENT", "axis": "none", "theta": 0, "name": "m_except_hidden",
            "fn": fn, "visible": [(g, fn(g)) for g in vis],
            "hidden": [(g, fn(g)) for g in hid],
            "support": support, "heldout": heldout, "hidden_abnormal": True}


def _cand(axis, theta):
    phi = AXES.get(axis) or HELDOUT[axis]
    return lambda g, _p=phi, _t=theta: feats(g)["m"] if _p(feats(g)) <= _t else 0


def evaluate(task, arm="SELECTOR", seed=0, valid_n=VALID_N):
    obs = list(task["visible"])
    ops = len(task["visible"])
    for g in BATTERY:
        obs.append((g, task["fn"](g)))
        ops += 2
    cands = []
    for axis in AXIS_ORDER:
        iv = interval(axis, obs)
        ops += len(obs)
        if iv is not None:
            cands.append({"axis": axis, "theta": int(iv[0]), "width": iv[1] - iv[0]})
    FIXED_MAP = {"FIXED_N": "n", "FIXED_MAXDEG": "maxdeg",
                 "FIXED_COMPONENTS": "components", "FIXED_ISO": "iso"}
    if arm in FIXED_MAP:
        cands = [c for c in cands if c["axis"] == FIXED_MAP[arm]]
    elif arm == "ORACLE_AXIS":
        cands = [c for c in cands if c["axis"] == task["axis"]]
        if not cands and task["axis"] in HELDOUT:
            iv = interval(task["axis"], obs)
            ops += len(obs)
            if iv is not None:
                cands = [{"axis": task["axis"], "theta": int(iv[0]),
                          "width": iv[1] - iv[0]}]
    elif arm == "NORMAL_BRANCH":
        ok = all(feats(g)["m"] == y for g, y in task["hidden"])
        return {"identified": True, "correct": bool(ok), "abstained": False,
                "false_commit": bool(not ok), "axis": "m", "theta": None,
                "labels": 0, "ops": ops, "status": "normal_branch"}
    if arm in ("ABSTAIN", "REFUSE") or not cands:
        return {"identified": False, "correct": False, "abstained": True,
                "false_commit": False, "axis": None, "theta": None,
                "labels": len(BATTERY), "ops": ops,
                "status": "abstain" if arm in ("ABSTAIN", "REFUSE") else "no_candidate"}

    # disagreement-targeted validation over the observable support
    survivors = list(cands)
    used = set()
    for _ in range(valid_n):
        if len(survivors) <= 1:
            break
        ops += len(task["support"]) * len(survivors)
        sigs = []
        for c in survivors:
            phi = AXES[c["axis"]]
            sigs.append(tuple(feats(g)["m"] if phi(feats(g)) <= c["theta"] else 0
                              for g in task["support"]))
        best = None
        for j in range(len(task["support"])):
            k = len({s[j] for s in sigs})
            if j not in used and (best is None or k > best[0]):
                best = (k, j)
        if best is None or best[0] <= 1:
            break
        j = best[1]
        used.add(j)
        g = task["support"][j]
        y = task["fn"](g)
        ops += 2
        survivors = [c for c, s in zip(survivors, sigs) if s[j] == y]
    if not survivors:
        return {"identified": False, "correct": False, "abstained": True,
                "false_commit": False, "axis": None, "theta": None,
                "labels": len(BATTERY) + len(used), "ops": ops, "status": "rejected"}
    c = min(survivors, key=lambda q: (
        q["width"], AXIS_ORDER.index(q["axis"]) if q["axis"] in AXIS_ORDER
        else len(AXIS_ORDER)))
    fn = _cand(c["axis"], c["theta"])
    ok = all(fn(g) == y for g, y in task["hidden"])
    return {"identified": True, "correct": bool(ok), "abstained": False,
            "false_commit": bool(not ok), "axis": c["axis"], "theta": c["theta"],
            "labels": len(BATTERY) + len(used), "ops": ops, "status": "commit"}
