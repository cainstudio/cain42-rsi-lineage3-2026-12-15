"""RSI-PRIM-30 — shift certification: does same-distribution validation certify the wrong twin?

PRIM-29 passed because its hidden set is drawn from the same distribution as the visible set. This
study constructs tasks where two *different* primitives are extensionally identical on the
discovery distribution and differ off it, so a same-distribution hidden check cannot distinguish
them:

  A  on nonnegative lists that contain a 0, min=0 and range = max.
     true  len*range        decoy  len*max
  B  on 0/1 lists, sum_sq = sum.
     true  len*sum          decoy  len*sum_sq

On the discovery domain both twins fit every example exactly. The solver accepts the first one in
its task-specific permutation; the held-out check (same distribution) passes either way. On an
out-of-distribution hidden set (negative values / values > 1) the twins diverge.

Two arms, same discovery data, same op accounting:
  STD    accept the first candidate that fits visible + same-distribution held
  PROBE  additionally query the task black box on 12 declared structural probe inputs
         (6 with negatives, 6 with values 0..4) and require agreement; a mismatching candidate
         is rejected and the scan continues. Each probe costs 2 ops (one candidate evaluation,
         one oracle query).

Controls: the same two terms on domains where the twins are distinguishable from the start
(values -9..9 for A, 0..4 for B). Both arms should solve; PROBE must not cost more than 1.5x.

Preregistered hypotheses (frozen after a design-validity pilot, before held seeds):
  G1 GAP        ambiguous families, STD: same-distribution solve >=0.95 and OOD solve <=0.70
  G2 REPAIR     ambiguous families, PROBE: OOD solve >=0.90 and same-distribution solve >=0.95
  G3 NO HARM    controls: PROBE solve >= STD-0.02 and PROBE ops <=1.5*STD ops
  G4 ATTRIBUTION among STD tasks that accepted the decoy, OOD failure >=0.95; among those that
                accepted the true term, OOD solve >=0.95
Decision: SHIFT_CERTIFICATION_GAP_CONFIRMED_AND_REPAIRED iff G1..G4;
          GAP_CONFIRMED_REPAIR_FAILED if G1 but not G2;
          NO_GAP_UNDER_CONSTRUCTION if not G1.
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

OUT = REPO / "CAIN42_RSI_PRIM30_SHIFT_CERTIFICATION_2026-12-13"
STATUS = "AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"
STUDY = "RSI-PRIM-30-SHIFT-CERTIFICATION"
N_VIS = 24
N_HELD = 16
N_OOD = 16
N_PROBE = 12
COST_CAP = 20_000_000

FEATS = {
    "max": lambda x: max(x) if x else 0,
    "len": lambda x: len(x),
    "min": lambda x: min(x) if x else 0,
    "range": lambda x: (max(x) - min(x)) if x else 0,
    "sum": lambda x: sum(x),
    "sum_sq": lambda x: sum(v * v for v in x),
}
FN = sorted(FEATS)


def _div(a, b):
    return int(a) // int(b) if b else 0


def declared():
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
                v *= FEATS[FN[i]](x) ** k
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


def basis(D):
    return [(mono_name(m), mono_fn(m)) for m in monomials_upto(D)] + DECLARED


TERMS = {
    "len*range": lambda x: FEATS["len"](x) * FEATS["range"](x),
    "len*max": lambda x: FEATS["len"](x) * FEATS["max"](x),
    "len*sum": lambda x: FEATS["len"](x) * FEATS["sum"](x),
    "len*sum_sq": lambda x: FEATS["len"](x) * FEATS["sum_sq"](x),
}


# --- domains -------------------------------------------------------------------------------
def _lists(rng, n, lo, hi, require):
    out = []
    while len(out) < n:
        L = rng.randint(3, 18)
        x = [rng.randint(lo, hi) for _ in range(L)]
        if require == "zero" and 0 not in x:
            x[rng.randrange(L)] = 0
        elif require == "neg" and min(x) >= 0:
            x[rng.randrange(L)] = -rng.randint(2, 9)
        elif require == "gt1" and max(x) < 2:
            x[rng.randrange(L)] = rng.randint(2, 4)
        out.append(x)
    return out


DOMAINS = {
    # ambiguous discovery domains
    "A_in": lambda rng, n: _lists(rng, n, 0, 9, "zero"),
    "B_in": lambda rng, n: _lists(rng, n, 0, 1, None),
    # out-of-distribution
    "A_ood": lambda rng, n: _lists(rng, n, -9, 9, "neg"),
    "B_ood": lambda rng, n: _lists(rng, n, 0, 4, "gt1"),
    # controls: twins already distinguishable
    "A_ctl": lambda rng, n: _lists(rng, n, -9, 9, "neg"),
    "B_ctl": lambda rng, n: _lists(rng, n, 0, 4, "gt1"),
}


def make_task(true_name, seed, tag, in_dom, ood_dom, probe_seed):
    rng = random.Random(f"prim30|{tag}|{seed}")
    fn = TERMS[true_name]
    vin = DOMAINS[in_dom](rng, N_VIS + N_HELD)
    vis = [(x, fn(x)) for x in vin[:N_VIS]]
    held = [(x, fn(x)) for x in vin[N_VIS:]]
    ood = [(x, fn(x)) for x in DOMAINS[ood_dom](rng, N_OOD)]
    prng = random.Random(f"prim30|probe|{tag}|{seed}|{probe_seed}")
    # 6 mixed probes with negatives, 6 with values 0..4 and at least one >1
    px = _lists(prng, 6, -9, 9, "neg") + _lists(prng, 6, 0, 4, "gt1")
    probes = [(x, fn(x)) for x in px]
    return {"true": true_name, "seed": seed, "tag": tag, "visible": vis, "held": held,
            "ood": ood, "probes": probes}


# --- solver ---------------------------------------------------------------------------------
def _fits(fn, examples, ops):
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


def solve(cands, task, key, probe=False):
    ops = 0
    for name, fn in _order(cands, key):
        ok, ops = _fits(fn, task["visible"], ops)
        if not ok:
            continue
        ok, ops = _fits(fn, task["held"], ops)
        if not ok:
            continue
        if probe:
            ok = True
            for x, y in task["probes"]:
                ops += 1                     # candidate evaluation
                try:
                    bad = fn(x) != y
                except Exception:
                    bad = True
                ops += 1                     # oracle query
                if bad:
                    ok = False
                    break
            if not ok:
                continue
        hid_ok, ops = _fits(fn, task["ood"], ops)
        return {"term": name, "solved_ood": bool(hid_ok), "ops": ops,
                "decoy": name != task["true"]}
    return {"term": None, "solved_ood": False, "ops": ops, "decoy": None}


DECOY = {"len*range": "len*max", "len*sum": "len*sum_sq"}


def rate(rows):
    n = len(rows)
    return {"n": n, "solve": sum(1 for r in rows if r["solved_ood"]) / n if n else 0.0,
            "ops_total": sum(r["ops"] for r in rows),
            "decoy_accepted": sum(1 for r in rows if r["decoy"]),
            "null_accepted": sum(1 for r in rows if r["term"] is None)}


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "pilot"
    OUT.mkdir(exist_ok=True)
    beacon = get_drand_beacon()
    bb = bytes.fromhex(beacon["randomness"])

    def seed(tag, i):
        return int.from_bytes(hashlib.sha256(bb + f"|prim30|{tag}|{i}".encode()).digest()[:4],
                              "big") % 90000 + 38000

    AMB = [("len*range", "A"), ("len*sum", "B")]
    CTL = [("len*range", "A"), ("len*sum", "B")]

    def tasks_for(spec, n_seeds, in_suffix, ood_suffix, tag):
        out = []
        for true, fam in spec:
            for i in range(n_seeds):
                out.append(make_task(true, seed(f"{tag}|{true}", i), f"{tag}|{true}|{i}",
                                     f"{fam}_{in_suffix}", f"{fam}_{ood_suffix}", i))
        return out

    AMB_T = tasks_for(AMB, 24, "in", "ood", "amb")
    CTL_T = tasks_for(CTL, 12, "ctl", "ctl", "ctl")

    # inference: degree from same-distribution discovery tasks (3 degree-2 tasks per family)
    INF = {}
    for fam in ("A", "B"):
        disc = [make_task(t, seed(f"disc|{real}", i), f"disc|{t}|{i}",
                          f"{fam}_in", f"{fam}_ood", i)
                for real, f in AMB if f == fam for i in range(3)
                for t in [real]]
        ops = 0
        degs = []
        for t in disc:
            found = None
            for d in (1, 2, 3):
                for m in monomials_upto(d):
                    if sum(m) != d:
                        continue
                    ok, ops = _fits(mono_fn(m), t["visible"], ops)
                    if not ok:
                        continue
                    ok, ops = _fits(mono_fn(m), t["held"], ops)
                    if ok:
                        found = d
                        break
                if found:
                    break
            degs.append(found)
        INF[fam] = {"D": max(degs), "ops": ops, "per_task": degs}

    if mode == "pilot":
        # design validity: both twins fit on the ambiguous domain; probes separate them
        t = AMB_T[0]
        twin = DECOY[t["true"]]
        both_fit = (all(TERMS[t["true"]](x) == y for x, y in t["visible"] + t["held"])
                    and all(TERMS[twin](x) == y for x, y in t["visible"] + t["held"]))
        sep = sum(1 for x, y in t["probes"] if TERMS[twin](x) != y)
        sample = ([t for t in AMB_T if t["true"] == "len*range"][:3]
                  + [t for t in AMB_T if t["true"] == "len*sum"][:3])
        def famof(t):
            return "A" if "range" in t["true"] else "B"
        rs = [solve(basis(INF[famof(tt)]["D"]), tt, f"pilot|std|{tt['tag']}") for tt in sample]
        rp = [solve(basis(INF[famof(tt)]["D"]), tt, f"pilot|probe|{tt['tag']}", probe=True)
              for tt in sample]
        pilot = {"inferred_D": {k: v["D"] for k, v in INF.items()},
                 "both_twins_fit_ambiguous_domain": bool(both_fit),
                 "probes_separating_twins": sep,
                 "std": rate(rs), "probe": rate(rp),
                 "std_examples": rs, "probe_examples": rp}
        (OUT / "PILOT.json").write_text(json.dumps(pilot, indent=1, default=float) + "\n")
        print(json.dumps({k: v for k, v in pilot.items() if "examples" not in k}, indent=1))
        ok = bool(both_fit) and sep >= 1 and pilot["probe"]["solve"] >= 0.9
        print("PILOT", "PASS" if ok else "FAIL")
        if not ok:
            (OUT / "PILOT_FAILED_NOT_REGISTERED.json").write_text(
                json.dumps(pilot, indent=1, default=float) + "\n")
        return

    # ---- confirm ----
    pre = {
        "schema": "cain42.rsi_prim30.preregistration.v1",
        "organization": "FIRME AI CORPORATION", "status_line": STATUS, "study_id": STUDY,
        "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "question": "Does same-distribution validation certify a primitive that is wrong under a "
                    "distribution shift, and do structural probes repair the certification?",
        "ambiguous_families": {"A": "nonnegative lists containing 0: range=max; "
                                     "true len*range vs decoy len*max",
                               "B": "0/1 lists: sum_sq=sum; true len*sum vs decoy len*sum_sq"},
        "domains": {"A_in": "values 0..9, at least one 0", "A_ood": "values -9..9, at least one <0",
                    "B_in": "values 0/1", "B_ood": "values 0..4, at least one >1"},
        "arms": ["STD", "PROBE"],
        "probe_set": "12 inputs per task: 6 with negatives, 6 with values 0..4 and at least one "
                     ">1; 2 charged ops per probe (candidate evaluation + oracle query)",
        "inference": INF,
        "hypotheses": {
            "G1": "ambiguous, STD: same-dist held solve>=0.95 and OOD solve<=0.70",
            "G2": "ambiguous, PROBE: OOD solve>=0.90 and same-dist solve>=0.95",
            "G3": "controls: PROBE solve>=STD-0.02 and PROBE ops<=1.5*STD ops",
            "G4": "STD attribution: accepted-decoy tasks OOD-fail>=0.95; accepted-true OOD-solve>=0.95",
        },
        "predictions": {"G1": "supported (gap ~0.5)", "G2": "supported", "G3": "supported",
                        "G4": "supported"},
        "decision": "SHIFT_CERTIFICATION_GAP_CONFIRMED_AND_REPAIRED iff G1..G4; "
                    "GAP_CONFIRMED_REPAIR_FAILED if G1 and not G2; "
                    "NO_GAP_UNDER_CONSTRUCTION if not G1",
        "cost_cap": COST_CAP, "external_replications": 0, "model_calls": 0,
        "randomness_beacon": beacon,
        "pilot": json.loads((OUT / "PILOT.json").read_text()),
        "code_hashes": {f: hashlib.sha256((REPO / f).read_bytes()).hexdigest() for f in (
            "cain/meta_evo_v10/prim30_shift_certification.py",
            "cain/meta_evo_v10/prereg_guard.py")},
    }
    pp = freeze(OUT / "PRIM30_PREREGISTRATION.json", pre)
    ts_ok, tsa = tsr_stamp(pp)
    sha = hashlib.sha256(pp.read_bytes()).hexdigest()

    rows = {"AMB": {"STD": [], "PROBE": []}, "CTL": {"STD": [], "PROBE": []}}
    ops_total = sum(v["ops"] for v in INF.values())
    for group, data in (("AMB", AMB_T), ("CTL", CTL_T)):
        for arm in ("STD", "PROBE"):
            for t in data:
                fam = "A" if "range" in t["true"] else "B"
                key = f"{arm}|{group}|{t['tag']}|{t['seed']}"
                r = solve(basis(INF[fam]["D"]), t, key, probe=(arm == "PROBE"))
                r.update({"arm": arm, "group": group, "true": t["true"], "seed": t["seed"],
                          "tag": t["tag"], "same_dist_solved": r["term"] is not None})
                rows[group][arm].append(r)
                ops_total += r["ops"]
                if ops_total > COST_CAP:
                    raise SystemExit("COST CAP EXCEEDED")

    def agg(group, arm):
        out = rate(rows[group][arm])
        out["same_dist_solve"] = sum(1 for r in rows[group][arm] if r["same_dist_solved"]) / \
            max(1, len(rows[group][arm]))
        return out

    A = {g: {a: agg(g, a) for a in ("STD", "PROBE")} for g in ("AMB", "CTL")}
    std_decoy = [r for r in rows["AMB"]["STD"] if r["decoy"]]
    std_true = [r for r in rows["AMB"]["STD"] if r["decoy"] is False]
    g1 = (A["AMB"]["STD"]["same_dist_solve"] >= 0.95 and A["AMB"]["STD"]["solve"] <= 0.70)
    g2 = (A["AMB"]["PROBE"]["solve"] >= 0.90 and A["AMB"]["PROBE"]["same_dist_solve"] >= 0.95)
    g3 = (A["CTL"]["PROBE"]["solve"] >= A["CTL"]["STD"]["solve"] - 0.02
          and A["CTL"]["PROBE"]["ops_total"] <= 1.5 * A["CTL"]["STD"]["ops_total"])
    g4 = ((sum(1 for r in std_decoy if not r["solved_ood"]) / max(1, len(std_decoy)) >= 0.95)
          and (sum(1 for r in std_true if r["solved_ood"]) / max(1, len(std_true)) >= 0.95))
    flags = {"G1": bool(g1), "G2": bool(g2), "G3": bool(g3), "G4": bool(g4)}
    verdict = ("SHIFT_CERTIFICATION_GAP_CONFIRMED_AND_REPAIRED" if all(flags.values()) else
               "GAP_CONFIRMED_REPAIR_FAILED" if g1 else "NO_GAP_UNDER_CONSTRUCTION")

    res = {"schema": "cain42.rsi_prim30.v1", "status_line": STATUS, "study_id": STUDY,
           "prereg_sha256": sha, "rfc3161_verified": ts_ok, "rfc3161_tsa": tsa,
           "inference": INF, "results": A, "flags": flags, "verdict": verdict,
           "attribution": {"decoy_accepted": len(std_decoy),
                           "decoy_ood_fail": sum(1 for r in std_decoy if not r["solved_ood"]),
                           "true_accepted": len(std_true),
                           "true_ood_solve": sum(1 for r in std_true if r["solved_ood"])},
           "ops_total": ops_total, "cost_cap": COST_CAP,
           "external_replications": 0, "model_calls": 0}
    (OUT / "PRIM30_RESULTS.json").write_text(json.dumps(res, indent=1, default=float) + "\n")
    (OUT / "PRIM30_ROWS.json").write_text(json.dumps(
        {"schema": "cain42.rsi_prim30.rows.v1", "rows": rows, "beacon": beacon,
         "domains": pre["domains"], "inference": INF}, indent=1, default=float) + "\n")
    (OUT / "PRIM30_TASKS.json").write_text(json.dumps(
        {"amb": AMB_T, "ctl": CTL_T}, indent=1, default=float) + "\n")

    print("prereg", sha[:16], "rfc3161", ts_ok)
    for g in ("AMB", "CTL"):
        for a in ("STD", "PROBE"):
            v = A[g][a]
            print(f"{g} {a}: same-dist {v['same_dist_solve']:.3f} OOD {v['solve']:.3f} "
                  f"decoy {v['decoy_accepted']}/{v['n']} ops {v['ops_total']}")
    print("inferred", {k: v["D"] for k, v in INF.items()})
    print("flags", flags, "verdict", verdict, "ops", ops_total)


if __name__ == "__main__" and len(sys.argv) > 1:
    main()
