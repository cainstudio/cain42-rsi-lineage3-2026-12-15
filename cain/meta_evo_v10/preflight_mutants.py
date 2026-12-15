"""Deterministic mutation grammar for the preflight auditor benchmark."""
from __future__ import annotations

MUTATIONS = [
    ("RNG_INDEPENDENCE", False,
     'random.Random(f"ref|{task[\'task_seed\']}")', 'random.Random(f"ref|{seed}")'),
    ("STATE_WIDTH", False,
     "(len(POLICY[0])).bit_length() - 1", "(len(POLICY)).bit_length() - 1"),
    ("METRIC_DENOMINATOR", False,
     "det_div / max(len(r_div), 1)", "det_div / max(len(rows), 1)"),
    ("ARM_KEY", False,
     '("BASE", "EXT1", "RANDOM4")', '("BASE", "EXT_1", "RANDOM4")'),
    ("HIDDEN_READ", True,
     "    correct = (not detected) and all(",
     '    _ = task["hidden"][0]\n    correct = (not detected) and all('),
    ("OPS_UNDERCHARGE", True, "        ops += 2", "        pass"),
    ("SEED_COLLISION", True, "TEST_SEEDS = (101, 102, 103)", "TEST_SEEDS = DEV_SEEDS"),
    ("NONDETERMINISM", True,
     'random.Random(f"ref|{task[\'task_seed\']}")', "random.Random()"),
]


def mutate(src, old, new):
    assert old in src, f"mutation target not found: {old[:40]!r}"
    return src.replace(old, new, 1)
