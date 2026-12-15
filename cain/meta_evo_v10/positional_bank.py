"""Family B — an independent positional/combinatorial program bank.

Structurally different from the threshold-gate family in `query_or_invent.py`: programs are
defined by index position, prefix structure, order statistics and nonlinear terms rather than
by a length gate times a reducer.  Used only to test whether the *certificate soundness
property* transfers to an unfamiliar program structure (RSI-CERT-1 secondary endpoint S2).

The audit is deliberately mechanism-level: for random survivor sets induced by visible data,
compare the number of behaviour classes on (a) a 3-probe random sample, (b) the separating
certificate, and (c) a large held-out probe domain.  An "unsound singleton" is a survivor set
that looks like one behaviour on a probe set but contains more than one behaviour on the large
domain.
"""
from __future__ import annotations

import random

from . import query_or_invent as D
from . import separating_certificate as SC


def _sum(x):
    return sum(x)


def _sum_even(x):
    return sum(x[0::2])


def _sum_odd(x):
    return sum(x[1::2])


def _alt_sum(x):
    return sum((1 if i % 2 == 0 else -1) * v for i, v in enumerate(x))


def _max_prefix(x):
    best = cur = 0
    for v in x:
        cur = max(0, cur + v)
        best = max(best, cur)
    return best


def _last_minus_first(x):
    return (x[-1] - x[0]) if x else 0


def _range(x):
    return (max(x) - min(x)) if x else 0


def _sum_sq(x):
    return sum(v * v for v in x)


def _count_pos(x):
    return sum(1 for v in x if v > 0)


def _abs_diff(x):
    return sum(abs(x[i + 1] - x[i]) for i in range(len(x) - 1))


def _first_half(x):
    return sum(x[: len(x) // 2]) if x else 0


def _second_half(x):
    return sum(x[(len(x) + 1) // 2:]) if x else 0


def _parity_sq(x):
    return sum((1 if i % 2 == 0 else -1) * v * v for i, v in enumerate(x))


def _max_adjacent(x):
    return max((x[i] + x[i + 1] for i in range(len(x) - 1)), default=0)


def _min_pos(x):
    ps = [v for v in x if v > 0]
    return min(ps) if ps else 0


BASE_B = [
    ("sum_all", _sum), ("sum_even", _sum_even), ("sum_odd", _sum_odd),
    ("alt_sum", _alt_sum), ("max_prefix", _max_prefix), ("last_minus_first", _last_minus_first),
    ("range", _range), ("sum_sq", _sum_sq), ("count_pos", _count_pos), ("abs_diff", _abs_diff),
    ("first_half", _first_half), ("second_half", _second_half), ("parity_sq", _parity_sq),
    ("max_adjacent", _max_adjacent), ("min_pos", _min_pos),
]

# Outsider bank: out-of-class truths used to induce genuinely wrong survivors.
OUTSIDER_B = [
    ("count_gt:-2", lambda x: sum(1 for v in x if v > -2)),
    ("count_gt:0", lambda x: sum(1 for v in x if v > 0)),
    ("sum_pos", lambda x: sum(v for v in x if v > 0)),
    ("num_local_max", lambda x: sum(1 for i in range(len(x))
                                   if (i == 0 or x[i] >= x[i - 1]) and
                                      (i == len(x) - 1 or x[i] >= x[i + 1]))),
]


def large_domain(n=600, seed=424242):
    rng = random.Random(seed)
    out = []
    for _ in range(n):
        out.append([rng.randint(-9, 9) for _ in range(rng.randint(1, 14))])
    for _ in range(n // 6):
        a = rng.randint(1, 4)
        out.append([a, -a])
    return out


def _classes(space, members, probes):
    return len({tuple(str(D.safe(space[m][1], x)) for x in probes) for m in members})


def audit(n_trials=400, seed=31337):
    """Return counts of unsound singletons for a 3-probe random set vs the certificate."""
    rng = random.Random(f"bankb|{seed}")
    domain = SC.declared_domain()
    big = large_domain()
    cert = [domain[j] for j in SC.separating_certificate(BASE_B, domain)]
    truth_space = BASE_B + OUTSIDER_B
    stats = {"trials": 0, "survivor_sets": 0, "unsound_random3": 0, "unsound_cert": 0,
             "cert_size": len(cert), "cert_class_mismatch": 0, "singleton_random3": 0,
             "singleton_cert": 0}
    # property (a): certificate classes == large-domain classes for the whole bank
    full_cert_classes = _classes(BASE_B, list(range(len(BASE_B))), cert)
    full_big_classes = _classes(BASE_B, list(range(len(BASE_B))), big)
    if full_cert_classes != full_big_classes:
        stats["cert_class_mismatch"] = 1
    for _ in range(n_trials):
        tn, tf = truth_space[rng.randrange(len(truth_space))]
        vis = []
        for _ in range(6):
            if rng.random() < 0.4:                       # degenerate, masquerade-like
                a = rng.randint(1, 4)
                vis.append([a, -a])
            else:
                vis.append([rng.randint(-9, 9) for _ in range(rng.randint(1, 12))])
        survivors = [i for i, (_n, f) in enumerate(BASE_B)
                     if all(D.safe(f, x) == tf(x) for x in vis)]
        if not survivors:
            continue
        stats["trials"] += 1
        stats["survivor_sets"] += 1
        big_classes = _classes(BASE_B, survivors, big)
        if big_classes <= 1:
            continue
        r3 = [domain[rng.randrange(len(domain))] for _ in range(3)]
        if _classes(BASE_B, survivors, r3) == 1:
            stats["singleton_random3"] += 1
            stats["unsound_random3"] += 1
        if _classes(BASE_B, survivors, cert) == 1:
            stats["singleton_cert"] += 1
            stats["unsound_cert"] += 1
    return stats


def pair_separation(n_draws=2000, seed=2718):
    """Fraction of random probe sets that fail to separate the bank's behaviour class pairs.

    A probe set is *sound* for this bank iff every pair of behaviourally-distinct programs
    differs on at least one of its inputs.  The certificate is sound by construction; random
    sets are sound only probabilistically.
    """
    rng = random.Random(f"pairs|{seed}")
    domain = SC.declared_domain()
    big = large_domain()
    reps = list({tuple(str(D.safe(f, x)) for x in big): i
                 for i, (_n, f) in enumerate(BASE_B)}.values())
    pairs = [(a, b) for ai, a in enumerate(reps) for b in reps[ai + 1:]]

    def separates(probes):
        return all(any(D.safe(BASE_B[a][1], x) != D.safe(BASE_B[b][1], x) for x in probes)
                   for a, b in pairs)

    cert = [domain[j] for j in SC.separating_certificate(BASE_B, domain)]
    out = {"n_class_pairs": len(pairs), "cert_size": len(cert),
           "cert_separates": separates(cert)}
    for k in (2, 3, 4, 6, 10):
        fails = 0
        for _ in range(n_draws):
            probes = [domain[rng.randrange(len(domain))] for _ in range(k)]
            if not separates(probes):
                fails += 1
        out[f"random{k}_fail_rate"] = round(fails / n_draws, 6)
    return out


if __name__ == "__main__":
    import json
    print(json.dumps(audit(), indent=1))
    print(json.dumps(pair_separation(), indent=1))
