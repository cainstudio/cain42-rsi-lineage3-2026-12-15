"""RSI-TIER-1 — cost-aware tier with witness-scaled synthesis.

BOUND-4's tier uses AUDIT-3's fixed-bound synthesis (MAXV=4096). AUDIT-4 showed the magnitude
boundary cost is driven by the search range and cut it 4–7 labels by scaling to the witness.
This module composes the two: the exact 4-label cover first, and AUDIT-4's scaled synthesis only
when the cover is silent. The tier logic and status mapping are identical to `tiered_cover.py`;
only the synthesis call changes.
"""
from __future__ import annotations

from . import label_bound as L
from . import scaled_axis as S


def evaluate_tier(task, dp_policy, patterns, R=4):
    cover = L.evaluate_dp(task, dp_policy, patterns, R=R)
    if cover["detected"]:
        return {"identified": cover["identified"], "correct": cover["correct"],
                "false_commit": cover["false_commit"], "abstained": cover["abstained"],
                "detected": True, "labels": cover["labels"], "ops": cover["ops"],
                "status": "cover", "axis": None, "tier": "cover"}
    synth = S.evaluate(task, arm="SCALED", truth=None)
    labels = cover["labels"] + synth["labels"]
    ops = cover["ops"] + synth["ops"]
    if synth["status"] == "commit_inferred":
        return {"identified": True, "correct": synth["correct"],
                "false_commit": not synth["correct"], "abstained": False,
                "detected": True, "labels": labels, "ops": ops,
                "status": "synthesized", "axis": synth["axis"], "tier": "synthesis",
                "cover_silent": True}
    if synth["status"] in ("axis_ambiguous", "refuse", "base_failed", "no_axis"):
        return {"identified": False, "correct": False, "false_commit": False,
                "abstained": True, "detected": False, "labels": labels, "ops": ops,
                "status": synth["status"], "axis": None, "tier": "abstain",
                "cover_silent": True}
    return {"identified": bool(synth["identified"]), "correct": bool(synth["correct"]),
            "false_commit": bool(synth["false_commit"]), "abstained": not synth["identified"],
            "detected": False, "labels": labels, "ops": ops,
            "status": synth["status"], "axis": None, "tier": "base", "cover_silent": True}
