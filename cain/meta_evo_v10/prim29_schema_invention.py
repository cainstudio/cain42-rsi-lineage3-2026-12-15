"""RSI-PRIM-29 — schema-level basis invention: does inferring the class generalize to unseen
generators where term-level invention cannot, and is the capability caused by the inference?

PRIM-28 showed that a pair-product of declared candidates can solve depth-2 product tasks that no
single declared candidate fits. Its own report leaves the decisive question open: is that a reusable
primitive or a per-family table? Its "invention" is a product of declared terms fitted to the
discovery tasks; a generator whose term was not in the discovery set cannot be solved.

This study separates two mechanisms on the same data, same algebra, same op accounting:

  TERM    (previous generation, PRIM-28)  find products of two declared candidates that fit the
          discovery tasks; augment the basis with those exact terms
  SCHEMA  (this study)                    from the discovery tasks, infer the *class parameter*
          (total monomial degree D, from the smallest monomial consistent with each task), then
          enumerate the whole class {monomials of total degree <= D} over the declared features

Causal design. The same SCHEMA code is run under four discovery conditions:
  A1  three degree-3 monomials          -> must infer D=3, solve unseen degree-3 tasks
  A2  one degree-2 + two degree-3       -> must infer D=3, solve both unseen degrees
  A3  two degree-3 + one non-monomial   -> must infer D=3, must not invent a class for the control
  A4  three degree-2 monomials          -> must infer D=2, must FAIL unseen degree-3 tasks
A4 is the causal control: if SCHEMA solves degree-3 after seeing only degree-2, the gain is not
class inference and H2 fails.

Baselines: BASE (declared only), RANDOM (declared + 56 random degree-4 monomials, same candidate
count as the degree-3 class), STATIC_D3 (human-declared degree<=3 basis, an oracle upper bound),
PERTASK (declared + every pair product of declared candidates, searched from scratch on each task:
the compute-matched nonrecursive control).

Preregistered primary hypotheses (frozen after the dev pilot, before held seeds):
  H1 A1/degree-3 tests:  SCHEMA >= 0.90, TERM <= 0.10, BASE <= 0.05
  H2 A4/degree-3 tests:  SCHEMA <= 0.10 and STATIC_D3 >= 0.90   (capability is caused by inference)
  H3 A1/degree-4 tests:  SCHEMA <= 0.10 and PERTASK >= 0.50      (no extrapolation past inferred D)
  H4 specificity:        SCHEMA solves 0 of 16 non-monomial controls under A1; hidden-wrong <= 0.02
  H5 cost:               A1/degree-3: SCHEMA solve >= PERTASK-0.02 and SCHEMA ops <= 0.25*PERTASK ops
Decision: SCHEMA_GENERALIZATION_SUPPORTED iff H1..H5; PARTIAL iff H1 and H4; else NOT_SUPPORTED.
Secondary (exploratory, not in the decision): A2 and A3 generalization; A4 degree-2 recovery.

One op = one candidate application to one example (early exit). Discovery/inference ops are charged
to the arm that incurred them. Hidden examples are charged only after a visible fit is accepted.
"""
from __future__ import annotations

import hashlib
import itertools
import json
import pathlib
import random
import sys
import time

REPO = pathlib.Path("/root/cain-studio-platform")
sys.path.insert(0, str(REPO))

from cain.meta_evo_v3.phase4_rsi_so2 import get_drand_beacon, tsr_stamp  # noqa: E402
from cain.meta_evo_v10.prereg_guard import freeze  # noqa: E402

OUT = REPO / "CAIN42_RSI_PRIM29_SCHEMA_INVENTION_2026-12-13"
STATUS = "AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"
STUDY = "RSI-PRIM-29-SCHEMA-INVENTION"
DMAX = 6                 # deepest class the inference probe may consider
COST_CAP = 50_000_000    # charged primitive applications, whole study
N_VISIBLE = 24
N_HIDDEN = 16

FEATS = {
    "max": lambda x: max(x) if x else 0,
    "len": lambda x: len(x),
    "min": lambda x: min(x) if x else 0,
    "range": lambda x: (max(x) - min(x)) if x else 0,
    "sum": lambda x: sum(x),
    "sum_sq": lambda x: sum(v * v for v in x),
}
FN = sorted(FEATS)
IDX = {n: i for i, n in enumerate(FN)}


def _div(a, b):
    return int(a) // int(b) if b else 0


def declared():
    """PRIM-28's 57-candidate declared basis, reproduced exactly (6 base, 6 squares, 15 products,
    30 guarded ratios). Kept as the common starting basis for every arm."""
    out = []
    for n in FN:
        out.append((n, FEATS[n]))
        out.append((f"{n}*{n}", lambda x, _f=FEATS[n]: _f(x) * _f(x)))
    for i in range(len(FN)):
        for j in range(i + 1, len(FN)):
            a, b = FN[i], FN[j]
            out.append((f"{a}*{b}", lambda x, _a=FEATS[a], _b=FEATS[b]: _a(x) * _b(x)))
    for i in range(len(FN)):
        for j in range(len(FN)):
            if i == j:
                continue
            a, b = FN[i], FN[j]
            out.append((f"{a}//{b}", lambda x, _a=FEATS[a], _b=FEATS[b]: _div(_a(x), _b(x))))
    assert len(out) == 57, len(out)
    return out


DECLARED = declared()


def canon(mono):
    e = [0] * len(FN)
    for i in mono:
        e[i] += 1
    return tuple(e)


def mono_name(m):
    parts = []
    for i, k in enumerate(m):
        if k:
            parts.append(FN[i] if k == 1 else f"{FN[i]}^{k}")
    return "*".join(parts)


def mono_fn(m):
    def f(x):
        v = 1
        for i, k in enumerate(m):
            if k:
                b = FEATS[FN[i]](x)
                v *= b ** k
        return v
    return f


def monomials_upto(d):
    out = []
    for deg in range(1, d + 1):
        seen = set()
        for combo in itertools.combinations_with_replacement(range(len(FN)), deg):
            c = canon(combo)
            if c not in seen:
                seen.add(c)
                out.append(c)
    return sorted(out, key=lambda m: (sum(m), mono_name(m)))


def total_degree(m):
    return sum(m)


def _lists(rng, n, lo=-9, hi=9):
    return [[rng.randint(lo, hi) for _ in range(rng.randint(3, 18))] for _ in range(n)]


def build(mono, seed, tag, n_visible=N_VISIBLE, n_hidden=N_HIDDEN):
    rng = random.Random(f"prim29|{tag}|{seed}")
    fn = mono_fn(mono)
    xs = _lists(rng, n_visible + n_hidden)
    vis = [(x, fn(x)) for x in xs[:n_visible]]
    hid = [(x, fn(x)) for x in xs[n_visible:]]
    return {"mono": mono, "name": mono_name(mono), "degree": total_degree(mono),
            "seed": seed, "visible": vis, "hidden": hid}


def _fits(fn, examples, ops):
    """Exact fit with early exit; returns (ok, ops) with one op per (candidate, example)."""
    for x, y in examples:
        ops += 1
        try:
            if fn(x) != y:
                return False, ops
        except Exception:
            return False, ops
    return True, ops


def _order(cands, key):
    return sorted(cands, key=lambda c: hashlib.sha256(f"{key}|{c[0]}".encode()).hexdigest())


def solve(cands, task, key):
    """Greedy single-term fit in a task-specific permutation. Charges visible fit, then hidden
    validation of the accepted candidate. Returns the first visible fit (the system's decision)."""
    ops = 0
    for name, fn in _order(cands, key):
        ok, ops = _fits(fn, task["visible"], ops)
        if ok:
            hid_ok, ops = _fits(fn, task["hidden"], ops)
            return {"solved": bool(hid_ok), "visible_fit": True, "hidden_wrong": not hid_ok,
                    "ops": ops, "term": name}
    return {"solved": False, "visible_fit": False, "hidden_wrong": False, "ops": ops, "term": None}


# --- discovery mechanisms -------------------------------------------------------------------

def term_invent(discovery, ops=0):
    """PRIM-28's mechanism: pair products of declared candidates that fit a discovery task
    (visible + discovery-held). Union across discovery tasks, deduplicated by name."""
    made, seen = [], set()
    for t in discovery:
        for i, (n1, f1) in enumerate(DECLARED):
            for n2, f2 in DECLARED[i:]:
                fn = lambda x, _a=f1, _b=f2: _a(x) * _b(x)
                ok, ops = _fits(fn, t["visible"], ops)
                if not ok:
                    continue
                ok, ops = _fits(fn, t["discovery_held"], ops)
                if not ok:
                    continue
                nm = f"{n1}*{n2}"
                if nm not in seen:
                    seen.add(nm)
                    made.append((nm, fn))
    return made, ops


def infer_degree(discovery, dmax=DMAX, ops=0):
    """SCHEMA's inference: for each discovery task find the smallest-total-degree monomial that
    fits visible + discovery-held. Non-monomial tasks are recorded as out-of-class and do not
    raise D. D = max degree over in-class tasks (0 if none)."""
    per_task, out_of_class = [], 0
    for t in discovery:
        found = None
        for d in range(1, dmax + 1):
            for m in monomials_upto(d):
                if total_degree(m) != d:
                    continue
                ok, ops = _fits(mono_fn(m), t["visible"], ops)
                if not ok:
                    continue
                ok, ops = _fits(mono_fn(m), t["discovery_held"], ops)
                if ok:
                    found = m
                    break
            if found is not None:
                break
        if found is None:
            out_of_class += 1
            per_task.append({"name": t["name"], "in_class": False, "inferred_degree": None})
        else:
            per_task.append({"name": t["name"], "in_class": True,
                             "inferred_degree": total_degree(found),
                             "inferred_mono": mono_name(found)})
    ds = [r["inferred_degree"] for r in per_task if r["in_class"]]
    D = max(ds) if ds else 0
    return D, per_task, out_of_class, ops


def schema_basis(D):
    return [(mono_name(m), mono_fn(m)) for m in monomials_upto(D)] + DECLARED


def pertask_basis():
    out = list(DECLARED)
    seen = {n for n, _ in DECLARED}
    for i, (n1, f1) in enumerate(DECLARED):
        for n2, f2 in DECLARED[i:]:
            nm = f"{n1}*{n2}"
            if nm in seen:
                continue
            seen.add(nm)
            out.append((nm, lambda x, _a=f1, _b=f2: _a(x) * _b(x)))
    return out


NON_MONO = [
    ("parity_count", lambda x: sum(1 for v in x if v % 2)),
    ("alt_product", lambda x: (x[0] if x else 0) * (x[-1] if x else 0)),
    ("inversion_count", lambda x: sum(1 for i in range(len(x)) for j in range(i + 1, len(x))
                                      if x[i] > x[j])),
    ("max_run", lambda x: max((len(list(g)) for _, g in itertools.groupby(
        [v > 0 for v in x])), default=0)),
]


def build_plain(fn, seed, tag):
    rng = random.Random(f"prim29|{tag}|{seed}")
    xs = _lists(rng, N_VISIBLE + N_HIDDEN)
    return {"mono": None, "name": tag, "degree": None, "seed": seed,
            "visible": [(x, fn(x)) for x in xs[:N_VISIBLE]],
            "hidden": [(x, fn(x)) for x in xs[N_VISIBLE:]]}


def wilson(k, n, z=1.96):
    if n == 0:
        return [0.0, 0.0]
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    s = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5)
    return [round((c - s) / d, 4), round((c + s) / d, 4)]


def rate(rows):
    k, n = sum(1 for r in rows if r["solved"]), len(rows)
    return {"solve": (k / n if n else 0.0), "k": k, "n": n, "ci95": wilson(k, n),
            "hidden_wrong": sum(1 for r in rows if r["hidden_wrong"]),
            "ops_total": sum(r["ops"] for r in rows),
            "ops_mean": (sum(r["ops"] for r in rows) / n if n else 0.0)}


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "pilot"
    OUT.mkdir(exist_ok=True)
    beacon = get_drand_beacon()
    bb = bytes.fromhex(beacon["randomness"])

    def seed(prefix, i):
        return int.from_bytes(hashlib.sha256(bb + f"|prim29|{prefix}|{i}".encode()).digest()[:4],
                              "big") % 90000 + 38000

    # ---- discovery conditions (monomials chosen by beacon, so no hand-picking) ----
    d3 = monomials_upto(3)
    d2 = [m for m in monomials_upto(2) if total_degree(m) == 2]
    d3 = [m for m in d3 if total_degree(m) == 3]
    d4 = [m for m in monomials_upto(4) if total_degree(m) == 4]
    assert (len(d2), len(d3), len(d4)) == (21, 56, 126)
    pick = lambda pool, n, tag: [pool[seed(tag, i) % len(pool)] for i in range(n)]
    # distinct picks
    def distinct(pool, n, tag):
        out, i = [], 0
        while len(out) < n:
            m = pool[seed(tag, i) % len(pool)]
            if m not in out:
                out.append(m)
            i += 1
        return out

    a1 = distinct(d3, 3, "A1")
    a4 = distinct(d2, 3, "A4")
    a2 = distinct(d2, 1, "A2d2") + distinct(d3, 2, "A2d3")
    a3 = distinct(d3, 2, "A3") + [("NONMONO", "parity_count")]

    def discover(conds):
        out = []
        for c in conds:
            if isinstance(c, tuple) and c[0] == "NONMONO":
                fn = dict(NON_MONO)[c[1]]
                rng = random.Random(f"prim29|discovery|{c[1]}|{seed('A3n', 0)}")
                xs = _lists(rng, N_VISIBLE + N_HIDDEN)
                out.append({"mono": None, "name": c[1], "degree": None,
                            "seed": seed("A3n", 0),
                            "visible": [(x, fn(x)) for x in xs[:N_VISIBLE]],
                            "discovery_held": [(x, fn(x)) for x in xs[N_VISIBLE:]]})
            else:
                t = build(c, seed("disc", len(out)), f"disc|{mono_name(c)}")
                t["discovery_held"] = t["hidden"]
                out.append(t)
        return out

    DISC = {"A1": discover(a1), "A2": discover(a2), "A3": discover(a3), "A4": discover(a4)}
    def is_mono(x):
        return isinstance(x, tuple) and bool(x) and not isinstance(x[0], str)

    DISCOVERY_MONOS = {
        "A1": {mono_name(m) for m in a1},
        "A2": {mono_name(m) for m in a2},
        "A3": {mono_name(m) for m in a3 if is_mono(m)},
        "A4": {mono_name(m) for m in a4},
    }

    # ---- inference + term invention (charged) ----
    META = {}
    for cond in ("A1", "A2", "A3", "A4"):
        D, per, ooc, ops = infer_degree(DISC[cond])
        META[cond] = {"inferred_D": D, "per_task": per, "out_of_class": ooc,
                      "inference_ops": ops, "basis_size": len(schema_basis(D))}
    term_terms, term_ops = term_invent(DISC["A1"])
    META["TERM"] = {"invented_terms": [n for n, _ in term_terms], "invention_ops": term_ops,
                    "basis_size": len(DECLARED) + len(term_terms)}
    if mode == "pilot":
        print(json.dumps({k: {kk: vv for kk, vv in v.items() if kk != "per_task"}
                          for k, v in META.items()}, indent=1))
        print("A1 discovery:", [mono_name(m) for m in a1])
        print("A4 discovery:", [mono_name(m) for m in a4])
        print("A2 discovery:", [mono_name(m) if is_mono(m) else m[1] for m in a2])
        print("A3 discovery:", [mono_name(m) if is_mono(m) else m[1] for m in a3])

    # ---- test sets (fresh seeds, disjoint from discovery seeds) ----
    def tests(pool, n_seeds, exclude, tag):
        out = []
        for m in pool:
            if mono_name(m) in exclude:
                continue
            for s in range(n_seeds):
                out.append(build(m, seed(f"{tag}|{mono_name(m)}", s), f"test|{mono_name(m)}"))
        return out

    TESTS = {
        ("A1", "T3"): tests(d3, 4, DISCOVERY_MONOS["A1"], "A1T3"),
        ("A2", "T3"): tests(d3, 4, DISCOVERY_MONOS["A2"], "A2T3"),
        ("A2", "T2"): tests(d2, 4, DISCOVERY_MONOS["A2"], "A2T2"),
        ("A3", "T3"): tests(d3, 4, DISCOVERY_MONOS["A3"], "A3T3"),
        ("A4", "T3"): tests(d3, 4, DISCOVERY_MONOS["A4"], "A4T3"),
        ("A4", "T2"): tests(d2, 4, DISCOVERY_MONOS["A4"], "A4T2"),
        ("A1", "T4"): [build(m, seed(f"A1T4|{mono_name(m)}", s), f"T4|{mono_name(m)}")
                       for m in d4 for s in range(2)],
    }
    CTRL = [build_plain(fn, seed(f"ctrl|{nm}", s), nm) for nm, fn in NON_MONO for s in range(4)]

    PILOT_T3 = tests(d3, 1, DISCOVERY_MONOS["A1"], "pilotT3")[:10]
    # pilot: mechanism sanity only; no confirmatory claim, no prereg
    pb = schema_basis(META["A1"]["inferred_D"])
    ps = [solve(pb, t, f"pilot|{t['name']}|{t['seed']}") for t in PILOT_T3]
    p4 = schema_basis(META["A4"]["inferred_D"])
    p4s = [solve(p4, t, f"pilot4|{t['name']}|{t['seed']}") for t in PILOT_T3]
    pt = [solve([(n, f) for n, f in DECLARED] +
                [(n, f) for n, f in term_terms], t, f"pilott|{t['name']}|{t['seed']}")
          for t in PILOT_T3]
    pilot = {"inferred_D_A1": META["A1"]["inferred_D"],
             "inferred_D_A4": META["A4"]["inferred_D"],
             "A1_schema_solve": rate(ps), "A4_schema_solve": rate(p4s),
             "A1_term_solve": rate(pt),
             "A1_schema_examples": ps[:3], "A4_schema_examples": p4s[:3]}
    (OUT / "PILOT.json").write_text(json.dumps(pilot, indent=1, default=float) + "\n")
    print(json.dumps({k: v for k, v in pilot.items() if "examples" not in k}, indent=1))
    ok = (pilot["inferred_D_A1"] == 3 and pilot["inferred_D_A4"] == 2
          and pilot["A1_schema_solve"]["solve"] >= 0.9
          and pilot["A1_term_solve"]["solve"] <= 0.1
          and pilot["A4_schema_solve"]["solve"] <= 0.1)
    print("PILOT", "PASS" if ok else "FAIL")
    if not ok:
        (OUT / "PILOT_FAILED_NOT_REGISTERED.json").write_text(
            json.dumps(pilot, indent=1, default=float) + "\n")
        return
    if mode == "pilot":
        return

    # RANDOM control: 56 random degree-4 monomials (same added candidate count as the degree-3
    # class). Declared before the prereg is frozen.
    rng = random.Random(f"prim29|random|{beacon['randomness']}")
    rand_terms = []
    while len(rand_terms) < 56:
        m = d4[rng.randrange(len(d4))]
        if m not in [x[0] for x in rand_terms]:
            rand_terms.append((m, mono_fn(m)))
    RANDOM_BASIS = [(mono_name(m), f) for m, f in rand_terms] + DECLARED

    # exact task data (so the offline verifier can replay every row with no RNG)
    TASKS = {"discovery": DISC, "tests": {f"{c}|{s}": v for (c, s), v in TESTS.items()},
             "controls": CTRL}
    (OUT / "PRIM29_TASKS.json").write_text(json.dumps(TASKS, indent=1, default=float) + "\n")

    # ---- confirmatory run ----
    pre = {
        "schema": "cain42.rsi_prim29.preregistration.v1", "organization": "FIRME AI CORPORATION",
        "status_line": STATUS, "study_id": STUDY,
        "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "question": "Does inferring the monomial-degree class from failing discovery tasks solve "
                    "unseen generators where term-level invention cannot, and is the capability "
                    "caused by the inference rather than by the enumeration code?",
        "declared_grammar": {"features": FN, "monomials": "products of features with repetition",
                             "declared_candidates": 57,
                             "class_rule": "all monomials of total degree <= inferred D over all "
                                           "declared features"},
        "discovery_conditions": {k: [t["name"] for t in DISC[k]] for k in DISC},
        "discovery_data": {k: [{"name": t["name"], "seed": t["seed"],
                                "visible": t["visible"], "held": t["discovery_held"]}
                               for t in DISC[k]] for k in DISC},
        "discovery_monomials": {k: sorted(v) for k, v in DISCOVERY_MONOS.items()},
        "inference": {k: {kk: vv for kk, vv in META[k].items() if kk != "per_task"}
                      for k in ("A1", "A2", "A3", "A4", "TERM")},
        "inference_per_task": {k: META[k]["per_task"] for k in ("A1", "A2", "A3", "A4")},
        "test_sets": {"T3": {f"{k[0]}|{k[1]}": len(v) for k, v in TESTS.items() if k[1] == "T3"},
                      "T2": {f"{k[0]}|{k[1]}": len(v) for k, v in TESTS.items() if k[1] == "T2"},
                      "T4": {f"{k[0]}|{k[1]}": len(v) for k, v in TESTS.items() if k[1] == "T4"},
                      "controls": len(CTRL),
                      "note": "all 56 degree-3 and all 21 degree-2 monomials are covered; discovery "
                              "monomials are the only exclusions"},
        "arms": ["BASE", "TERM", "SCHEMA", "RANDOM", "STATIC_D3", "PERTASK"],
        "hypotheses": {
            "H1": "A1/T3: SCHEMA>=0.90, TERM<=0.10, BASE<=0.05",
            "H2": "A4/T3: SCHEMA<=0.10 and STATIC_D3>=0.90",
            "H3": "A1/T4: SCHEMA<=0.10 and PERTASK>=0.50",
            "H4": "A1 controls: SCHEMA solves 0/16; hidden-wrong rate <=0.02",
            "H5": "A1/T3: SCHEMA solve>=PERTASK-0.02 and SCHEMA ops<=0.25*PERTASK ops",
        },
        "predictions": {
            "H1": "supported", "H2": "supported", "H3": "supported", "H4": "supported",
            "H5": "supported",
            "note": "H3 is a predicted failure (no extrapolation past inferred D); H2 is a "
                    "predicted failure under A4. Both are falsifiable in the opposite direction."},
        "decision": "SCHEMA_GENERALIZATION_SUPPORTED iff H1..H5; PARTIAL iff H1 and H4; "
                    "NOT_SUPPORTED otherwise",
        "secondary_exploratory": ["A2/T3 >= 0.85", "A2/T2 >= 0.85", "A3/T3 >= 0.85",
                                  "A3 contaminant 0 solves", "A4/T2 >= 0.85"],
        "random_terms": [mono_name(m) for m, _ in rand_terms],
        "cost_cap": COST_CAP, "external_replications": 0, "model_calls": 0,
        "randomness_beacon": beacon,
        "pilot": json.loads((OUT / "PILOT.json").read_text()),
        "code_hashes": {f: hashlib.sha256((REPO / f).read_bytes()).hexdigest() for f in (
            "cain/meta_evo_v10/prim29_schema_invention.py",
            "cain/meta_evo_v10/prereg_guard.py",
            "cain/meta_evo_v10/basis_invention.py")},
    }
    pp = freeze(OUT / "PRIM29_PREREGISTRATION.json", pre)
    ts_ok, tsa = tsr_stamp(pp)
    sha = hashlib.sha256(pp.read_bytes()).hexdigest()

    ARMS = {
        ("A1", "T3"): ["BASE", "TERM", "SCHEMA", "RANDOM", "STATIC_D3", "PERTASK"],
        ("A1", "T4"): ["SCHEMA", "PERTASK"],
        ("A1", "CTRL"): ["SCHEMA"],
        ("A2", "T3"): ["SCHEMA"], ("A2", "T2"): ["SCHEMA"],
        ("A3", "T3"): ["SCHEMA"],
        ("A4", "T3"): ["SCHEMA", "STATIC_D3", "BASE"],
        ("A4", "T2"): ["SCHEMA"],
    }
    rows = {f"{c}|{s}": {a: [] for a in arms} for (c, s), arms in ARMS.items()}
    ops_total = sum(v["inference_ops"] for k, v in META.items() if k != "TERM") \
        + META["TERM"]["invention_ops"]

    bases = {
        "BASE": [(n, f) for n, f in DECLARED],
        "TERM": [(n, f) for n, f in DECLARED] + [(n, f) for n, f in term_terms],
        "RANDOM": RANDOM_BASIS,
        "PERTASK": None,  # built lazily
        "STATIC_D3": schema_basis(3),
    }
    for (cond, sname), arms in ARMS.items():
        data = CTRL if sname == "CTRL" else TESTS[(cond, sname)]
        for arm in arms:
            if arm == "SCHEMA":
                cands = schema_basis(META[cond]["inferred_D"])
            elif arm == "PERTASK":
                cands = pertask_basis()
            else:
                cands = bases[arm]
            for t in data:
                key = f"{arm}|{cond}|{sname}|{t['name']}|{t['seed']}"
                r = solve(cands, t, key)
                r.update({"arm": arm, "cond": cond, "set": sname, "task": t["name"],
                          "seed": t["seed"], "degree": t["degree"]})
                rows[f"{cond}|{sname}"][arm].append(r)
                ops_total += r["ops"]
                if ops_total > COST_CAP:
                    raise SystemExit(f"COST CAP EXCEEDED at {ops_total}")

    def R(cond, sname, arm):
        out = rate(rows[f"{cond}|{sname}"][arm])
        disc = 0
        if arm == "SCHEMA":
            disc = META[cond]["inference_ops"]
        elif arm == "TERM":
            disc = META["TERM"]["invention_ops"]
        out["discovery_ops"] = disc
        out["ops_total_with_discovery"] = out["ops_total"] + disc
        n = out["n"]
        out["ops_mean_with_discovery"] = ((out["ops_total"] + disc) / n if n else 0.0)
        return out

    results = {}
    for (cond, sname), arms in ARMS.items():
        results[f"{cond}|{sname}"] = {a: R(cond, sname, a) for a in arms}
    h1 = (results["A1|T3"]["SCHEMA"]["solve"] >= 0.90
          and results["A1|T3"]["TERM"]["solve"] <= 0.10
          and results["A1|T3"]["BASE"]["solve"] <= 0.05)
    h2 = (results["A4|T3"]["SCHEMA"]["solve"] <= 0.10
          and results["A4|T3"]["STATIC_D3"]["solve"] >= 0.90)
    h3 = (results["A1|T4"]["SCHEMA"]["solve"] <= 0.10
          and results["A1|T4"]["PERTASK"]["solve"] >= 0.50)
    h4 = (results["A1|CTRL"]["SCHEMA"]["solve"] == 0.0
          and results["A1|CTRL"]["SCHEMA"]["hidden_wrong"] == 0)
    all_rows = [r for cond in rows.values() for arm in cond.values() for r in arm]
    schema_rows = [r for cond in rows.values() for arm, rs in cond.items() if arm == "SCHEMA"
                   for r in rs]
    hw = sum(1 for r in schema_rows if r["hidden_wrong"]) / max(1, len(schema_rows))
    hw_all = sum(1 for r in all_rows if r["hidden_wrong"]) / max(1, len(all_rows))
    h4 = h4 and hw <= 0.02
    pm = results["A1|T3"]["PERTASK"]
    sm = results["A1|T3"]["SCHEMA"]
    h5 = (sm["solve"] >= pm["solve"] - 0.02
          and sm["ops_total_with_discovery"] <= 0.25 * pm["ops_total"])
    flags = {"H1": bool(h1), "H2": bool(h2), "H3": bool(h3), "H4": bool(h4), "H5": bool(h5)}
    verdict = ("SCHEMA_GENERALIZATION_SUPPORTED" if all(flags.values()) else
               "PARTIAL" if (h1 and h4) else "NOT_SUPPORTED")
    sec = {
        "A2_T3": results["A2|T3"]["SCHEMA"]["solve"] >= 0.85,
        "A2_T2": results["A2|T2"]["SCHEMA"]["solve"] >= 0.85,
        "A3_T3": results["A3|T3"]["SCHEMA"]["solve"] >= 0.85,
        "A3_contaminant": (META["A3"]["out_of_class"] == 1
                           and META["A3"]["inferred_D"] == 3),
        "A4_T2": results["A4|T2"]["SCHEMA"]["solve"] >= 0.85,
    }

    res = {"schema": "cain42.rsi_prim29.v1", "status_line": STATUS, "study_id": STUDY,
           "prereg_sha256": sha, "rfc3161_verified": ts_ok, "rfc3161_tsa": tsa,
           "inference": pre["inference"], "results": results, "flags": flags,
           "hidden_wrong_schema": hw, "hidden_wrong_all_arms": hw_all, "verdict": verdict,
           "secondary_exploratory": sec, "ops_total": ops_total, "cost_cap": COST_CAP,
           "external_replications": 0, "model_calls": 0}
    (OUT / "PRIM29_RESULTS.json").write_text(json.dumps(res, indent=1, default=float) + "\n")
    (OUT / "PRIM29_ROWS.json").write_text(json.dumps(
        {"schema": "cain42.rsi_prim29.rows.v1", "rows": rows,
         "beacon": beacon,
         "discovery_conditions": {k: [t["name"] for t in DISC[k]] for k in DISC},
        "discovery_data": {k: [{"name": t["name"], "seed": t["seed"],
                                "visible": t["visible"], "held": t["discovery_held"]}
                               for t in DISC[k]] for k in DISC},
         "inferred": {k: META[k]["inferred_D"] for k in ("A1", "A2", "A3", "A4")},
         "invented_terms": META["TERM"]["invented_terms"],
         "random_terms": [mono_name(m) for m, _ in rand_terms]},
        indent=1, default=float) + "\n")

    print("prereg", sha[:16], "rfc3161", ts_ok)
    for k in ("A1|T3", "A4|T3", "A1|T4", "A1|CTRL", "A2|T3", "A2|T2", "A3|T3", "A4|T2"):
        print(k, {a: (round(v["solve"], 3), int(v["ops_total"]))
                  for a, v in results[k].items()})
    print("inferred_D", {k: META[k]["inferred_D"] for k in ("A1", "A2", "A3", "A4")})
    print("flags", flags, "verdict", verdict, "ops", ops_total)


if __name__ == "__main__" and len(sys.argv) > 1:
    main()
