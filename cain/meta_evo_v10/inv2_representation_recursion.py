"""RSI-INV-2 — selective, iterated promotion of invented representations.

Question
--------
PRIM-28 showed a *one-shot* composition search can invent a term (a product of two declared
candidates) that solves tasks no declared candidate fits. OOS-10 showed a *learned chain* can be
promoted into a primitive and that promotion iterates. Neither tested whether *invented
representations themselves* can be validated, retained, and used as the candidate pool for the
next invention round — representation-level recursion — and whether such a pool transfers to an
unfamiliar composition operator.

Mechanism
---------
  basis       57 declared candidates (PRIM-28 `basis_invention.CANDS`)
  round 1     invent products of two declared candidates that exactly fit depth-2 dev families;
              keep only validated terms (hidden-eval check) and dedupe by factor multiset
  round 2     pool = declared + round-1 terms; invent products of two pool terms that fit
              depth-3 dev families; keep validated terms
  test        held tasks are unseen pairings (weight 8) and a depth-3 product (weight 12)

Arms (all charged per primitive application, early-exit):
  BASE57      pair search over the declared basis
  QUAD57      depth-4 brute-force search over the declared basis (nonrecursive, deeper)
  FLAT2       pair search over the declared basis + *all* one-shot terms (no selection)
  ITER1       pair search over declared + round-1 selected terms
  ITER2       pair search over declared + round-1 + round-2 selected terms
  TRIPLE1     depth-3 brute-force search over the ITER1 pool (nonrecursive, deeper, same pool)
  FLAT_CM     random pair search over the FLAT2 pool with the same probe budget as ITER2
  RAND2       ITER1 pool + random round-2-sized terms
  LIN_BASE    exact 2-term integer linear fit over declared
  LIN_ITER1   exact 2-term integer linear fit over declared + round-1 terms

Transfer families:
  H8          F1*F3            weight 8, unseen pairing          (ITER1 reachable)
  H8s         F1*F3 shifted    longer lists / wider values
  H12         F1*F2*F3         weight 12, depth 3                (only ITER2 reachable by pair)
  H12s        H12 shifted
  L1          F1 + F2          additive operator (unseen at discovery)
  L2          2*F1 - F3        additive with coefficients
  N8          (len*range*sum*max)^2  weight 8, factors shared with F1/F2 but the exact
                                     weight-4 pairing is not in the promoted pool (boundary)
  CTRL        parity_count, alt_product (non-multiplicative)

Status line is never promoted by this study: AGI NOT ESTABLISHED; RSI EXPERIMENTAL; LEVEL E NOT
ESTABLISHED. External replications 0.
"""
from __future__ import annotations

import hashlib
import itertools
import json
import multiprocessing as mp
import pathlib
import random
import statistics as st
import sys
import time
from collections import Counter

REPO = pathlib.Path("/root/cain-studio-platform")
sys.path.insert(0, str(REPO))

from cain.meta_evo_v3.phase4_rsi_so2 import get_drand_beacon, tsr_stamp  # noqa: E402
from cain.meta_evo_v10.basis_invention import CANDS  # noqa: E402
from cain.meta_evo_v10.prereg_guard import freeze, cp_upper  # noqa: E402

OUT = REPO / "CAIN42_RSI_INV2_REPRESENTATION_RECURSION_2026-12-13"
STATUS = "AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"
STUDY = "RSI-INV-2-REPRESENTATION-RECURSION"
COMPUTE_CAP = 400_000_000  # charged primitive applications, whole study

# ---------------------------------------------------------------------------------------------
# basis features and generator families
# ---------------------------------------------------------------------------------------------
BASE = {
    "len": lambda x: len(x),
    "max": lambda x: max(x) if x else 0,
    "min": lambda x: min(x) if x else 0,
    "range": lambda x: (max(x) - min(x)) if x else 0,
    "sum": lambda x: sum(x),
    "sum_sq": lambda x: sum(v * v for v in x),
}
BN = sorted(BASE)


def _div(a, b):
    return int(a) // int(b) if b else 0


def declared_basis():
    """Exactly the PRIM-28 declared basis: 6 singles + 6 squares + 15 products + 30 ratios."""
    out = []
    for n in BN:
        f = BASE[n]
        out.append((n, f))
        out.append((f"{n}*{n}", lambda x, _f=f: _f(x) * _f(x)))
    for i in range(len(BN)):
        for j in range(i + 1, len(BN)):
            a, b = BN[i], BN[j]
            out.append((f"{a}*{b}", lambda x, _a=BASE[a], _b=BASE[b]: _a(x) * _b(x)))
    for i in range(len(BN)):
        for j in range(len(BN)):
            if i == j:
                continue
            a, b = BN[i], BN[j]
            out.append((f"{a}//{b}", lambda x, _a=BASE[a], _b=BASE[b]: _div(_a(x), _b(x))))
    return out


# depth-2 families (weight 4 in the multiplicative factor space)
def F1(x):
    return (BASE["len"](x) * BASE["range"](x)) ** 2


def F2(x):
    return (BASE["sum"](x) * BASE["len"](x)) ** 2


def F3(x):
    return (BASE["sum_sq"](x) * BASE["min"](x)) ** 2


# depth-3 family used for round-2 dev
def G1(x):
    return F1(x) * F2(x)


def G2(x):
    return F2(x) * F3(x)


# held transfer families
def H8(x):
    return F1(x) * F3(x)


def H12(x):
    return F1(x) * F2(x) * F3(x)


def L1(x):
    return F1(x) + F2(x)


def L2(x):
    return 2 * F1(x) - F3(x)


def N8(x):
    return (BASE["len"](x) * BASE["range"](x) * BASE["sum"](x) * BASE["max"](x)) ** 2


def CTRL_PARITY(x):
    return sum(1 for v in x if v % 2)


def CTRL_ALT(x):
    return (x[0] if x else 0) * (x[-1] if x else 0)


FAMILIES = {
    "F1": F1, "F2": F2, "F3": F3, "G1": G1, "G2": G2, "H8": H8, "H8s": H8,
    "H12": H12, "H12s": H12, "L1": L1, "L2": L2, "N8": N8,
    "CTRL_PARITY": CTRL_PARITY, "CTRL_ALT": CTRL_ALT,
}

# ---------------------------------------------------------------------------------------------
# task construction (deterministic from seed and tag)
# ---------------------------------------------------------------------------------------------
def canon(name):
    """Canonical multiplicative concept: sorted factor multiset of the term name."""
    return tuple(sorted(name.split("*")))


def gen_lists(rng, n, lo=-9, hi=9, lmin=3, lmax=18):
    return [[rng.randint(lo, hi) for _ in range(rng.randint(lmin, lmax))] for _ in range(n)]


def build_task(fn, seed, tag, shift=False):
    rng = random.Random(f"inv2|{tag}|{seed}|{shift}")
    if shift:
        lists = [gen_lists(rng, k, lo=-100, hi=100, lmin=20, lmax=40) for k in (12, 12, 16)]
    else:
        lists = [gen_lists(rng, k) for k in (12, 12, 16)]
    tr, te, hi = lists
    return {"task_id": f"inv2:{seed}:{tag}:{'s' if shift else 'n'}",
            "family": tag, "seed": seed, "shift": bool(shift),
            "train": [(x, fn(x)) for x in tr], "test": [(x, fn(x)) for x in te],
            "hidden_eval": [(x, fn(x)) for x in hi]}


def visible(task):
    return task["train"] + task["test"]


# ---------------------------------------------------------------------------------------------
# charged primitives
# ---------------------------------------------------------------------------------------------
def test_product(fns, examples):
    """Return (ok, ops). Each function application to one input costs 1 op; stop on mismatch."""
    ops = 0
    d = len(fns)
    for x, y in examples:
        v = 1
        ops += d
        try:
            for f in fns:
                v *= f(x)
        except Exception:
            return False, ops
        if v != y:
            return False, ops
    return True, ops


def term_fn_from_name(name, cache=None):
    """Rebuild a term function from its multiplicative factor name (used by the verifier too)."""
    toks = name.split("*")
    fns = []
    for t in toks:
        if t in BASE:
            fns.append(BASE[t])
        elif "//" in t:
            a, b = t.split("//")
            fns.append(lambda x, _a=BASE[a], _b=BASE[b]: _div(_a(x), _b(x)))
        else:
            raise ValueError(f"unknown factor {t!r} in {name!r}")
    def fn(x, _fns=tuple(fns)):
        v = 1
        for f in _fns:
            v *= f(x)
        return v
    return fn


def invent(pool, dev_groups, max_terms=1):
    """Enumerate products of two pool terms; accept a term iff it exactly fits the visible
    examples of every dev task in a family AND validates on the dev hidden set. One accepted
    term per family (first in deterministic pool order), deduped by canonical concept.

    pool: list of (name, fn, concept). dev_groups: list of list-of-tasks.
    Returns (selected, ops, exhausted_flag).
    """
    selected, ops = [], 0
    seen = {c for _, _, c in pool}
    for tasks in dev_groups:
        found = 0
        for i, (n1, f1, c1) in enumerate(pool):
            for j in range(i, len(pool)):
                n2, f2, c2 = pool[j]
                concept = tuple(sorted(c1 + c2))
                if concept in seen:
                    continue
                # one probe on the first visible example rejects almost every pair
                ok, o = test_product([f1, f2], visible(tasks[0])[:1])
                ops += o
                if not ok:
                    continue
                ok = True
                for t in tasks:
                    good, o = test_product([f1, f2], visible(t))
                    ops += o
                    if not good:
                        ok = False
                        break
                if not ok:
                    continue
                # dev hidden validation (prevents noise-fitting terms entering the pool)
                good = True
                for t in tasks:
                    g, o = test_product([f1, f2], t["hidden_eval"])
                    ops += o
                    if not g:
                        good = False
                        break
                if not good:
                    continue
                seen.add(concept)
                selected.append({"name": n1 + "*" + n2, "concept": concept,
                                 "fn": lambda x, _a=f1, _b=f2: _a(x) * _b(x)})
                found += 1
                if found >= max_terms:
                    break
            if found >= max_terms:
                break
    return selected, ops


def product_search(pool, task, depth=2, cap=None):
    """Depth-`depth` product search over pool. Returns a result dict.

    The first candidate tuple that fits all visible examples is checked on hidden_eval. A
    visible fit that fails hidden is a false positive and is recorded (search stops there,
    following prior studies).
    """
    vis = visible(task)
    ops = 0
    if depth == 2:
        keys = itertools.combinations_with_replacement(range(len(pool)), 2)
    elif depth == 3:
        keys = itertools.combinations_with_replacement(range(len(pool)), 3)
    elif depth == 4:
        keys = itertools.combinations_with_replacement(range(len(pool)), 4)
    else:
        raise ValueError(depth)
    for key in keys:
        if cap is not None and ops > cap:
            return {"solved": False, "ops": ops, "term": None, "concept": None,
                    "fp": False, "capped": True}
        fns = [pool[k][1] for k in key]
        ops += depth
        ok = True
        v = 1
        x0, y0 = vis[0]
        try:
            for f in fns:
                v *= f(x0)
        except Exception:
            ok = False
        if not ok or v != y0:
            continue
        # full visible check (first example already charged)
        ok = True
        for x, y in vis[1:]:
            ops += depth
            v = 1
            try:
                for f in fns:
                    v *= f(x)
            except Exception:
                ok = False
                break
            if v != y:
                ok = False
                break
        if not ok:
            continue
        good, o = test_product(fns, task["hidden_eval"])
        ops += o
        return {"solved": bool(good), "ops": ops,
                "term": "*".join(pool[k][0] for k in key),
                "concept": tuple(sorted(sum((list(pool[k][2]) for k in key), []))),
                "fp": (not good), "capped": False}
    return {"solved": False, "ops": ops, "term": None, "concept": None, "fp": False,
            "capped": bool(cap is not None and ops > cap)}


def linear_search(pool, task, max_terms=2, coef_range=3):
    """Exact 2-term integer linear fit. Each candidate application to one input costs 1 op."""
    vis = visible(task)
    ops = 0
    n = len(pool)
    for i in range(n):
        for j in range(i, n):
            if i == j:
                combos = [((i,), (c,)) for c in range(-coef_range, coef_range + 1) if c != 0]
            else:
                combos = [((i, j), (c1, c2)) for c1 in range(-coef_range, coef_range + 1)
                          for c2 in range(-coef_range, coef_range + 1) if not (c1 == 0 and c2 == 0)]
            for idxs, coefs in combos:
                fns = [pool[k][1] for k in idxs]
                # first example
                ops += len(fns)
                x0, y0 = vis[0]
                try:
                    v = sum(c * f(x0) for c, f in zip(coefs, fns))
                except Exception:
                    continue
                if v != y0:
                    continue
                ok = True
                for x, y in vis[1:]:
                    ops += len(fns)
                    try:
                        v = sum(c * f(x) for c, f in zip(coefs, fns))
                    except Exception:
                        ok = False
                        break
                    if v != y:
                        ok = False
                        break
                if not ok:
                    continue
                # hidden check
                good = True
                for x, y in task["hidden_eval"]:
                    ops += len(fns)
                    try:
                        v = sum(c * f(x) for c, f in zip(coefs, fns))
                    except Exception:
                        good = False
                        break
                    if v != y:
                        good = False
                        break
                term = "+".join(f"{c}*{pool[k][0]}" for c, k in zip(coefs, idxs))
                return {"solved": bool(good), "ops": ops, "term": term,
                        "concept": None, "fp": (not good), "capped": False}
    return {"solved": False, "ops": ops, "term": None, "concept": None, "fp": False,
            "capped": False}


def sampled_pair_search(pool, task, n_pairs, rng_seed):
    """Random pair sample from `pool`, same charged accounting as product_search."""
    rng = random.Random(rng_seed)
    vis = visible(task)
    ops = 0
    n = len(pool)
    for _ in range(n_pairs):
        i = rng.randrange(n)
        j = rng.randrange(n)
        if i > j:
            i, j = j, i
        fns = [pool[i][1], pool[j][1]]
        ops += 2
        x0, y0 = vis[0]
        try:
            v = fns[0](x0) * fns[1](x0)
        except Exception:
            continue
        if v != y0:
            continue
        ok = True
        for x, y in vis[1:]:
            ops += 2
            try:
                v = fns[0](x) * fns[1](x)
            except Exception:
                ok = False
                break
            if v != y:
                ok = False
                break
        if not ok:
            continue
        good, o = test_product(fns, task["hidden_eval"])
        ops += o
        return {"solved": bool(good), "ops": ops,
                "term": pool[i][0] + "*" + pool[j][0], "concept": None,
                "fp": (not good), "capped": False}
    return {"solved": False, "ops": ops, "term": None, "concept": None, "fp": False,
            "capped": False}


# ---------------------------------------------------------------------------------------------
# study construction
# ---------------------------------------------------------------------------------------------
def derive_seeds(beacon_hex, tag, n, offset):
    bb = bytes.fromhex(beacon_hex)
    out, i = [], 0
    while len(out) < n:
        s = int.from_bytes(hashlib.sha256(bb + b"|inv2|" + tag.encode() + i.to_bytes(4, "big"))
                           .digest()[:4], "big") % 90000 + offset
        if s not in out:
            out.append(s)
        i += 1
    return out


def pool(entries):
    return [(n, f, canon(n)) for n, f in entries]


def build_study(beacon, dev1, dev2):
    """Deterministic study construction. Returns a dict with pools, selections and ops."""
    dpool = pool(declared_basis())
    g1 = [[build_task(FAMILIES[t], s, t) for s in dev1] for t in ("F1", "F2", "F3")]
    s1, ops1 = invent(dpool, g1)
    p1 = dpool + [(t["name"], t["fn"], t["concept"]) for t in s1]
    g2 = [[build_task(FAMILIES[t], s, t) for s in dev2] for t in ("G1", "G2")]
    s2, ops2 = invent(p1, g2)
    p2 = p1 + [(t["name"], t["fn"], t["concept"]) for t in s2]

    # the full one-shot closure (no selection) used by FLAT2
    flat = {}
    for i, (n1, f1, c1) in enumerate(dpool):
        for j in range(i, len(dpool)):
            n2, f2, c2 = dpool[j]
            c = tuple(sorted(c1 + c2))
            if c not in flat:
                flat[c] = (n1 + "*" + n2, lambda x, _a=f1, _b=f2: _a(x) * _b(x))
    fp = dpool + [(n, f, canon(n)) for n, f in flat.values()]

    # random round-2 control terms (same count as s2), drawn from the flat pool
    rng = random.Random("inv2|rand2|" + beacon["randomness"])
    keys = [c for c in flat if c not in {t["concept"] for t in s2}
            and c not in {t["concept"] for t in s1}]
    rng.shuffle(keys)
    rs = []
    for c in keys[:len(s2)]:
        n, f = flat[c]
        rs.append({"name": n, "concept": c, "fn": f})
    pr = p1 + [(t["name"], t["fn"], t["concept"]) for t in rs]

    return {"dpool": dpool, "p1": p1, "p2": p2, "flat": fp, "rand2": pr,
            "s1": s1, "s2": s2, "rs": rs, "ops1": ops1, "ops2": ops2,
            "n_flat": len(flat)}


# ---------------------------------------------------------------------------------------------
# job execution
# ---------------------------------------------------------------------------------------------
def run_job(job):
    """job = (arm, family, seed, shift, batch). Rebuilds the task deterministically and runs."""
    arm, family, seed, shift, batch = job
    task = build_task(FAMILIES[family], seed, family, shift=shift)
    S = GLOBAL_STUDY
    cap = COMPUTE_CAP
    if arm == "BASE57":
        r = product_search(S["dpool"], task, 2, cap)
    elif arm == "ITER1":
        r = product_search(S["p1"], task, 2, cap)
    elif arm == "ITER2":
        r = product_search(S["p2"], task, 2, cap)
    elif arm == "FLAT2":
        r = product_search(S["flat"], task, 2, cap)
    elif arm == "QUAD57":
        r = product_search(S["dpool"], task, 4, cap)
    elif arm == "TRIPLE1":
        r = product_search(S["p1"], task, 3, cap)
    elif arm == "RAND2":
        r = product_search(S["rand2"], task, 2, cap)
    elif arm == "FLAT_CM":
        r = sampled_pair_search(S["flat"], task, 2000, f"cm|{family}|{seed}|{shift}")
    elif arm == "LIN_BASE":
        r = linear_search(S["dpool"], task, 2, 3)
    elif arm == "LIN_ITER1":
        r = linear_search(S["p1"], task, 2, 3)
    else:
        raise ValueError(arm)
    return {"arm": arm, "family": family, "seed": seed, "shift": bool(shift),
            "batch": batch, **r}


GLOBAL_STUDY = None


def init_globals(S):
    global GLOBAL_STUDY
    GLOBAL_STUDY = S


def run_jobs(jobs, workers=8, checkpoint=None):
    """Run jobs with fork; write a JSONL checkpoint after each chunk and resume from it."""
    done = {}
    if checkpoint and checkpoint.exists():
        for line in checkpoint.read_text().splitlines():
            if line.strip():
                r = json.loads(line)
                done[(r["arm"], r["family"], r["seed"], r["shift"], r["batch"])] = r
    todo = [j for j in jobs if j not in done]
    if todo:
        with mp.get_context("fork").Pool(workers, maxtasksperchild=8) as p:
            for i in range(0, len(todo), 32):
                chunk = todo[i:i + 32]
                for r in p.map(run_job, chunk, chunksize=1):
                    done[(r["arm"], r["family"], r["seed"], r["shift"], r["batch"])] = r
                if checkpoint:
                    with checkpoint.open("w") as fh:
                        for r in done.values():
                            fh.write(json.dumps(r) + "\n")
    return list(done.values())


# ---------------------------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------------------------
def cp_lower(k, n, alpha=0.05):
    """Exact one-sided Clopper-Pearson lower bound for k successes in n trials."""
    if n == 0:
        return 0.0
    if k == 0:
        return 0.0
    import math
    # lower bound solves P(X >= k | p) = alpha; bisection
    lo, hi = 0.0, 1.0
    for _ in range(200):
        mid = (lo + hi) / 2
        cdf = 0.0
        for i in range(k, n + 1):
            cdf += math.exp(math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1)
                            + i * math.log(mid) + (n - i) * math.log(1 - mid))
        if cdf < alpha:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def fisher_one_sided(a, b, c, d):
    """One-sided Fisher exact p for [[a,b],[c,d]] testing a/(a+b) > c/(c+d)."""
    import math
    n = a + b + c + d
    r1, r2, c1 = a + b, c + d, a + c
    p = 0.0
    for x in range(a, min(r1, c1) + 1):
        y = r1 - x
        z = c1 - x
        w = r2 - z
        if min(y, z, w) < 0:
            continue
        p += (math.comb(r1, x) * math.comb(r2, z)) / math.comb(n, c1)
    return p


def main(mode="run"):
    OUT.mkdir(exist_ok=True)
    pre_path = OUT / "INV2_PREREGISTRATION.json"
    beacon_path = OUT / "INV2_BEACON.json"
    if pre_path.exists() and mode == "run":
        pre = json.loads(pre_path.read_text())
        beacon = pre["randomness_beacon"]
        dev1 = pre["seeds"]["dev1"]
        dev2 = pre["seeds"]["dev2"]
        pilot_seeds = pre["seeds"]["pilot"]
        confirm = pre["seeds"]["confirmatory"]
        repl = pre["seeds"]["replication"]
        ts_side = OUT / "INV2_PREREG_TS.json"
        ts_info = json.loads(ts_side.read_text()) if ts_side.exists() else {}
        ts_ok = bool(ts_info.get("rfc3161_verified", False))
    elif beacon_path.exists():
        b = json.loads(beacon_path.read_text())
        beacon = b["beacon"]
        dev1 = b["seeds"]["dev1"]
        dev2 = b["seeds"]["dev2"]
        pilot_seeds = b["seeds"]["pilot"]
        confirm = b["seeds"]["confirmatory"]
        repl = b["seeds"]["replication"]
        ts_ok = False
    else:
        beacon = get_drand_beacon()
        bh = beacon["randomness"]
        dev1 = derive_seeds(bh, "dev1", 4, 200000)
        dev2 = derive_seeds(bh, "dev2", 2, 220000)
        pilot_seeds = derive_seeds(bh, "pilot", 4, 240000)
        confirm = derive_seeds(bh, "confirm", 16, 260000)
        repl = derive_seeds(bh, "repl", 16, 280000)
        ts_ok = False
        beacon_path.write_text(json.dumps(
            {"schema": "cain42.rsi_inv2.beacon.v1", "beacon": beacon,
             "seeds": {"dev1": dev1, "dev2": dev2, "pilot": pilot_seeds,
                       "confirmatory": confirm, "replication": repl}}, indent=1) + "\n")

    S = build_study(beacon, dev1, dev2)
    init_globals(S)
    print("A/B/C", [t["name"] for t in S["s1"]], "D/E", [t["name"] for t in S["s2"]],
          "ops", S["ops1"], S["ops2"], "flat", S["n_flat"], flush=True)

    # ---------------- pilot (calibration; not confirmatory) ----------------
    pj = []
    for s in pilot_seeds:
        for fam, shift in (("H8", False), ("H12", False), ("L1", False),
                           ("CTRL_PARITY", False), ("N8", False)):
            for arm in ("BASE57", "ITER1", "ITER2", "LIN_BASE", "LIN_ITER1"):
                pj.append((arm, fam, s, shift, "pilot"))
    pilot_rows = run_jobs(pj, workers=8)
    def pstat(arm, fam):
        rs = [r for r in pilot_rows if r["arm"] == arm and r["family"] == fam]
        return {"solve": st.fmean(r["solved"] for r in rs), "ops": st.fmean(r["ops"] for r in rs),
                "n": len(rs)}
    pilot = {f"{a}|{f}": pstat(a, f) for a in ("BASE57", "ITER1", "ITER2", "LIN_BASE", "LIN_ITER1")
             for f in ("H8", "H12", "L1", "CTRL_PARITY", "N8")}
    pilot_ok = (pilot["BASE57|H8"]["solve"] <= 0.25
                and pilot["ITER1|H8"]["solve"] >= 0.75
                and pilot["ITER1|H12"]["solve"] <= 0.25
                and pilot["ITER2|H12"]["solve"] >= 0.75
                and pilot["LIN_BASE|L1"]["solve"] <= 0.25
                and pilot["LIN_ITER1|L1"]["solve"] >= 0.75
                and pilot["BASE57|CTRL_PARITY"]["solve"] == 0.0
                and pilot["ITER2|CTRL_PARITY"]["solve"] == 0.0)
    (OUT / "INV2_PILOT.json").write_text(json.dumps(
        {"schema": "cain42.rsi_inv2.pilot.v1", "seeds": pilot_seeds, "stats": pilot,
         "passed": bool(pilot_ok), "note": "calibration only; held seeds untouched"},
        indent=1) + "\n")
    print("pilot passed", pilot_ok, flush=True)
    if not pilot_ok:
        (OUT / "PILOT_FAILED_NOT_REGISTERED.json").write_text(json.dumps(pilot, indent=1) + "\n")
        print("PILOT FAILED -> not registered")
        return
    if mode == "pilot":
        print("pilot-only mode: stopping before preregistration freeze")
        return

    pre_path = OUT / "INV2_PREREGISTRATION.json"
    if pre_path.exists():
        pre = json.loads(pre_path.read_text())
        pre_sha = hashlib.sha256(pre_path.read_bytes()).hexdigest()
        print("prereg already frozen", pre_sha[:16], flush=True)
    else:
        pre = {
            "schema": "cain42.rsi_inv2.preregistration.v1",
            "organization": "FIRME AI CORPORATION", "status_line": STATUS,
            "study_id": STUDY,
            "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "question": "Can invented representations be validated, retained and promoted "
                        "recursively, and does the resulting pool transfer to an unseen "
                        "composition operator and to unseen pairings under distribution shift?",
            "mechanism": "round-1: products of two declared candidates that exactly fit "
                         "depth-2 dev families and validate on dev hidden; round-2: products of "
                         "two round-1/declared terms that fit depth-3 dev families; dedupe by "
                         "factor multiset; test-time pair search over the retained pool.",
            "declared_basis": {"count": len(S["dpool"]),
                               "construction": "6 singles, 6 squares, 15 products, 30 ratios "
                                               "(basis_invention.CANDS)"},
            "selections": {"round1": [{"name": t["name"], "concept": list(t["concept"])}
                                      for t in S["s1"]],
                           "round2": [{"name": t["name"], "concept": list(t["concept"])}
                                      for t in S["s2"]],
                           "random2": [{"name": t["name"], "concept": list(t["concept"])}
                                       for t in S["rs"]],
                           "round1_ops": S["ops1"], "round2_ops": S["ops2"],
                           "flat_pool_concepts": S["n_flat"]},
            "seeds": {"dev1": dev1, "dev2": dev2, "pilot": pilot_seeds,
                      "confirmatory": confirm, "replication": repl},
            "families": {"H8": "F1*F3 (unseen pairing, weight 8)",
                         "H12": "F1*F2*F3 (depth 3, weight 12)",
                         "H8s/H12s": "same with lists 20-40 and values -100..100",
                         "L1": "F1+F2 (additive operator)",
                         "L2": "2*F1-F3 (additive with coefficients)",
                         "N8": "(len*range*sum*max)^2 (factor-share boundary)",
                         "CTRL": "parity_count, alt_product"},
            "arms": ["BASE57", "QUAD57", "FLAT2", "ITER1", "ITER2", "TRIPLE1", "FLAT_CM",
                     "RAND2", "LIN_BASE", "LIN_ITER1"],
            "sample_plan": "confirmatory 16 seeds and replication 16 seeds for BASE57/ITER1/"
                            "ITER2/LIN_*; 6 seeds for the expensive arms FLAT2/QUAD57/TRIPLE1/"
                            "FLAT_CM/RAND2 on H8/H12/H12s/N8 and controls.",
            "hypotheses": {
                "P1": "H8: ITER1>=0.90 and BASE57<=0.10",
                "P2": "H12: ITER2>=0.90 and ITER1<=0.10 and FLAT2<=0.10 and QUAD57<=0.10",
                "P3": "H12: ITER2 mean ops <=0.20*TRIPLE1 mean ops at equal solve (both>=0.90)",
                "P4": "H8: ITER1 mean ops <=0.10*FLAT2 mean ops at equal solve; FLAT_CM solve<=0.10",
                "P5": "L1/L2: LIN_ITER1>=0.90 and LIN_BASE<=0.10",
                "P6": "N8: ITER2<=0.10 and FLAT2>=0.90 (predicted boundary)",
                "P7": "H8s/H12s: ITER1/ITER2>=0.90 under shift",
                "P8": "CTRL: 0 solves in every arm",
                "P9": "accepted-but-hidden-wrong rate <=0.02",
                "P10": "P1,P2,P5,P7 hold on the replication batch",
            },
            "decision": "SELECTIVE_REPRESENTATION_RECURSION_SUPPORTED iff "
                        "P1,P2,P5,P7,P8,P9,P10; PARTIAL iff P1,P2,P5; else NOT_SUPPORTED. "
                        "P3,P4,P6 are mechanism/efficiency analyses.",
            "statistics": "Clopper-Pearson one-sided bounds for solve rates; Fisher exact tests "
                          "for the main contrasts; Holm correction across P1,P2,P5,P7.",
            "compute_cap": COMPUTE_CAP,
            "randomness_beacon": beacon,
            "code_hashes": {f: hashlib.sha256((REPO / f).read_bytes()).hexdigest() for f in (
                "cain/meta_evo_v10/inv2_representation_recursion.py",
                "cain/meta_evo_v10/basis_invention.py",
                "cain/meta_evo_v10/prereg_guard.py")},
            "external_replications": 0,
            "status_claim": "No AGI/RSI/Level-E promotion is claimed by this study.",
        }
        pp = freeze(pre_path, pre)
        ts_ok, tsa = tsr_stamp(pp)
        (OUT / "INV2_PREREG_TS.json").write_text(json.dumps(
            {"schema": "cain42.rsi_inv2.prereg_ts.v1", "rfc3161_verified": bool(ts_ok),
             "tsa": tsa, "prereg_sha256": hashlib.sha256(pp.read_bytes()).hexdigest()},
            indent=1) + "\n")
        pre_sha = hashlib.sha256(pp.read_bytes()).hexdigest()
        print("prereg frozen", pre_sha[:16], "rfc3161", ts_ok, flush=True)

    # ---------------- held run ----------------
    jobs = []
    cheap_arms = ("BASE57", "ITER1", "ITER2")
    for batch, seeds in (("confirm", confirm), ("repl", repl)):
        for s in seeds:
            for fam, shift in (("H8", False), ("H8s", True), ("H12", False), ("H12s", True),
                               ("L1", False), ("L2", False), ("CTRL_PARITY", False),
                               ("CTRL_ALT", False)):
                for arm in cheap_arms:
                    jobs.append((arm, fam, s, shift, batch))
            for fam in ("L1", "L2"):
                for arm in ("LIN_BASE", "LIN_ITER1"):
                    jobs.append((arm, fam, s, False, batch))
    # expensive arms on 6 seeds from the confirmatory batch
    exp_seeds = confirm[:6]
    for s in exp_seeds:
        for fam, shift in (("H8", False), ("H12", False), ("H12s", True), ("N8", False),
                           ("CTRL_PARITY", False)):
            for arm in ("FLAT2", "QUAD57", "TRIPLE1", "RAND2", "FLAT_CM"):
                jobs.append((arm, fam, s, shift, "expensive"))
        for arm in ("BASE57", "ITER1", "ITER2"):
            jobs.append((arm, "N8", s, False, "expensive"))
        for arm in ("LIN_BASE", "LIN_ITER1"):
            jobs.append((arm, "L1", s, False, "expensive"))
            jobs.append((arm, "L2", s, False, "expensive"))
    rows = run_jobs(jobs, workers=8, checkpoint=OUT / "INV2_ROWS.partial.jsonl")

    # ---------------- aggregates ----------------
    def sel(arm, fam, batch=None, shift=None):
        return [r for r in rows if r["arm"] == arm and r["family"] == fam
                and (batch is None or r["batch"] == batch)
                and (shift is None or r["shift"] == shift)]
    def agg(arm, fam, batches=None, shift=None):
        rs = [r for r in rows if r["arm"] == arm and r["family"] == fam
              and (batches is None or r["batch"] in batches)
              and (shift is None or r["shift"] == shift)]
        return {"solve": (sum(1 for r in rs if r["solved"]) / len(rs)) if rs else None,
                "ops": st.fmean([r["ops"] for r in rs]) if rs else None,
                "n": len(rs),
                "fp": sum(1 for r in rs if r["fp"])}
    families = ("H8", "H8s", "H12", "H12s", "L1", "L2", "N8",
                "CTRL_PARITY", "CTRL_ALT")
    arms = ("BASE57", "ITER1", "ITER2", "FLAT2", "QUAD57", "TRIPLE1", "FLAT_CM", "RAND2",
            "LIN_BASE", "LIN_ITER1")
    stats = {a: {f: agg(a, f) for f in families} for a in arms}
    stats_conf = {a: {f: agg(a, f, ("confirm",)) for f in families} for a in arms}
    stats_held = {a: {f: agg(a, f, ("confirm", "expensive")) for f in families} for a in arms}
    stats_repl = {a: {f: agg(a, f, ("repl",)) for f in families} for a in arms}

    def rate(a, f, which=stats_conf):
        v = which[a][f]["solve"]
        return 0.0 if v is None else v
    def ops(a, f, which=stats_conf):
        v = which[a][f]["ops"]
        return float("inf") if v is None else v

    # primary flags (confirmatory)
    P = {}
    P["P1"] = rate("ITER1", "H8") >= 0.90 and rate("BASE57", "H8") <= 0.10
    P["P2"] = (rate("ITER2", "H12") >= 0.90 and rate("ITER1", "H12") <= 0.10
               and rate("FLAT2", "H12", stats_held) <= 0.10
               and rate("QUAD57", "H12", stats_held) <= 0.10)
    P["P3"] = (rate("ITER2", "H12") >= 0.90
               and rate("TRIPLE1", "H12", stats_held) >= 0.90
               and ops("ITER2", "H12") <= 0.20 * ops("TRIPLE1", "H12", stats_held))
    P["P4"] = (rate("ITER1", "H8") >= 0.90
               and rate("FLAT2", "H8", stats_held) >= 0.90
               and ops("ITER1", "H8") <= 0.10 * ops("FLAT2", "H8", stats_held)
               and rate("FLAT_CM", "H8", stats_held) <= 0.10)
    P["P5"] = (rate("LIN_ITER1", "L1") >= 0.90 and rate("LIN_BASE", "L1") <= 0.10
               and rate("LIN_ITER1", "L2") >= 0.90 and rate("LIN_BASE", "L2") <= 0.10)
    P["P6"] = (rate("ITER2", "N8", stats_held) <= 0.10
               and rate("FLAT2", "N8", stats_held) >= 0.90)
    P["P7"] = rate("ITER1", "H8s") >= 0.90 and rate("ITER2", "H12s") >= 0.90
    P["P8"] = all((stats_held[a][f]["n"] == 0) or rate(a, f, stats_held) == 0.0
                  for a in arms for f in ("CTRL_PARITY", "CTRL_ALT")) and all(
        stats_held[a]["CTRL_PARITY"]["n"] > 0 for a in ("BASE57", "ITER1", "ITER2"))
    accepted = sum(1 for r in rows if r["solved"] or r["fp"])
    wrong = sum(1 for r in rows if r["fp"])
    P["P9"] = (wrong / accepted if accepted else 0.0) <= 0.02
    P["P10"] = (rate("ITER1", "H8", stats_repl) >= 0.90
                and rate("ITER2", "H12", stats_repl) >= 0.90
                and rate("LIN_ITER1", "L1", stats_repl) >= 0.90
                and rate("ITER1", "H8s", stats_repl) >= 0.90
                and rate("ITER2", "H12s", stats_repl) >= 0.90)
    verdict = ("SELECTIVE_REPRESENTATION_RECURSION_SUPPORTED"
               if all(P[k] for k in ("P1", "P2", "P5", "P7", "P8", "P9", "P10"))
               else "PARTIAL" if all(P[k] for k in ("P1", "P2", "P5"))
               else "NOT_SUPPORTED")
    def cnt(a, f, batches):
        rs = [r for r in rows if r["arm"] == a and r["family"] == f and r["batch"] in batches]
        return sum(1 for r in rs if r["solved"]), len(rs)

    contrasts = [
        ("P1", "ITER1", "BASE57", "H8", ("confirm",)),
        ("P2", "ITER2", "BASE57", "H12", ("confirm",)),
        ("P5a", "LIN_ITER1", "LIN_BASE", "L1", ("confirm",)),
        ("P5b", "LIN_ITER1", "LIN_BASE", "L2", ("confirm",)),
        ("P7a", "ITER1", "BASE57", "H8s", ("confirm",)),
        ("P7b", "ITER2", "BASE57", "H12s", ("confirm",)),
        ("P10a", "ITER1", "BASE57", "H8", ("repl",)),
        ("P10b", "ITER2", "BASE57", "H12", ("repl",)),
        ("P10c", "LIN_ITER1", "LIN_BASE", "L1", ("repl",)),
        ("P10d", "ITER1", "BASE57", "H8s", ("repl",)),
        ("P10e", "ITER2", "BASE57", "H12s", ("repl",)),
    ]
    tests = []
    for name, a, b, f, batches in contrasts:
        ka, na = cnt(a, f, batches)
        kb, nb = cnt(b, f, batches)
        p = fisher_one_sided(ka, na - ka, kb, nb - kb) if na and nb else 1.0
        tests.append({"id": name, "arm": a, "baseline": b, "family": f,
                      "batches": list(batches), "n_arm": na, "solved_arm": ka,
                      "n_base": nb, "solved_base": kb,
                      "rate_arm": (ka / na if na else None),
                      "rate_base": (kb / nb if nb else None),
                      "cp_lower_arm": cp_lower(ka, na) if na else None,
                      "fisher_p": p})
    # Holm correction over the six confirmatory primary contrasts
    primary = [t for t in tests if t["id"] in ("P1", "P2", "P5a", "P5b", "P7a", "P7b")]
    order = sorted(range(len(primary)), key=lambda i: primary[i]["fisher_p"])
    m = len(primary)
    running = 0.0
    for rank, i in enumerate(order):
        adj = min(1.0, (m - rank) * primary[i]["fisher_p"])
        running = max(running, adj)
        primary[i]["holm_adjusted_p"] = running
    total_ops = S["ops1"] + S["ops2"] + sum(r["ops"] for r in rows)
    res = {
        "schema": "cain42.rsi_inv2.results.v1", "status_line": STATUS, "study_id": STUDY,
        "prereg_sha256": pre_sha, "rfc3161_verified": bool(ts_ok),
        "beacon": beacon, "seeds": {"dev1": dev1, "dev2": dev2, "pilot": pilot_seeds,
                                    "confirmatory": confirm, "replication": repl,
                                    "expensive": exp_seeds},
        "pools": {"declared": [n for n, _, _ in S["dpool"]],
                  "round1": [{"name": t["name"], "concept": list(t["concept"])} for t in S["s1"]],
                  "round2": [{"name": t["name"], "concept": list(t["concept"])} for t in S["s2"]],
                  "random2": [{"name": t["name"], "concept": list(t["concept"])} for t in S["rs"]],
                  "flat_concepts": S["n_flat"],
                  "round1_ops": S["ops1"], "round2_ops": S["ops2"]},
        "stats_all": stats, "stats_confirmatory": stats_conf, "stats_held": stats_held,
        "stats_replication": stats_repl, "tests": tests,
        "flags": P, "verdict": verdict,
        "fp": {"accepted": accepted, "wrong": wrong,
               "rate": (wrong / accepted if accepted else 0.0)},
        "compute": {"charged_ops": int(total_ops), "cap": COMPUTE_CAP,
                    "invention_ops": S["ops1"] + S["ops2"],
                    "search_ops": int(total_ops - S["ops1"] - S["ops2"]),
                    "model_calls": 0},
        "external_replications": 0,
        "raw_rows": rows,
    }
    (OUT / "INV2_RESULTS.json").write_text(json.dumps(res, indent=1) + "\n")
    # task export for independent replay
    tasks_out = {"schema": "cain42.rsi_inv2.tasks.v1", "note": "exported by the run",
                 "dev": {}, "held": {}}
    for s in dev1:
        for t in ("F1", "F2", "F3"):
            tasks_out["dev"][f"{t}:{s}"] = build_task(FAMILIES[t], s, t)
    for s in dev2:
        for t in ("G1", "G2"):
            tasks_out["dev"][f"{t}:{s}"] = build_task(FAMILIES[t], s, t)
    for batch, seeds in (("confirm", confirm), ("repl", repl)):
        for s in seeds:
            for fam, shift in (("H8", False), ("H8s", True), ("H12", False), ("H12s", True),
                               ("L1", False), ("L2", False), ("N8", False),
                               ("CTRL_PARITY", False), ("CTRL_ALT", False)):
                tasks_out["held"][f"{batch}:{fam}:{s}:{int(shift)}"] = build_task(
                    FAMILIES[fam], s, fam, shift=shift)
    (OUT / "INV2_TASKS.json").write_text(json.dumps(tasks_out, indent=0) + "\n")
    print(json.dumps({"flags": P, "verdict": verdict, "fp": res["fp"],
                      "compute": res["compute"]}, indent=1), flush=True)
    print("stats (confirmatory + expensive):")
    for f in families:
        line = f"{f:12s}"
        for a in ("BASE57", "ITER1", "ITER2", "FLAT2", "QUAD57", "TRIPLE1", "FLAT_CM"):
            v = stats_held[a][f]["solve"]
            line += f" {a}={'-' if v is None else round(v, 2)}"
        print(line)


if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] in ("run", "pilot"):
    main(sys.argv[1])
