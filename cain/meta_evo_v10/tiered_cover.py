"""RSI-BOUND-4 — cost-aware tier: exact cover first, witness synthesis only on cover silence.

BOUND-1/2/3 give a 4-label cover of the declared ontology (and prove 4 is minimal for no-error).
AUDIT-2/3 show the audit witness can construct length/magnitude bands at 19-35 labels and refuse
out-of-class unions.  This module combines them:

  1. run the exact 4-label DP cover on the declared ontology;
  2. if the cover detects, use its refit/abstain result (declared families);
  3. if the cover is silent, invoke `multi_axis.MULTI` synthesis:
       - commit_inferred -> commit the synthesized band;
       - axis_ambiguous / refuse -> abstain (out-of-class union);
       - no_witness -> commit the base program (head-only; coincident remains false).

The tier pays the cover cost on every task and the synthesis cost only when the cover is silent.
Both are charged; nothing is hidden behind a nominal label count.
"""
from __future__ import annotations

from . import label_bound as L
from . import multi_axis as M
from . import observability_limit as O


def evaluate_tier(task, dp_policy, patterns, true_axis=None, R=4):
    cover = L.evaluate_dp(task, dp_policy, patterns, R=R)
    if cover["detected"]:
        return {"identified": cover["identified"], "correct": cover["correct"],
                "false_commit": cover["false_commit"], "abstained": cover["abstained"],
                "detected": True, "labels": cover["labels"], "ops": cover["ops"],
                "status": "cover", "axis": None, "tier": "cover"}
    synth = M.evaluate(task, arm="MULTI", true_axis=true_axis)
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
    # no witness: commit base (head-only); coincident remains false, as always
    return {"identified": bool(synth["identified"]), "correct": bool(synth["correct"]),
            "false_commit": bool(synth["false_commit"]), "abstained": not synth["identified"],
            "detected": False, "labels": labels, "ops": ops,
            "status": synth["status"], "axis": None, "tier": "base",
            "cover_silent": True}


def evaluate_detect_synth(task, dp_policy, patterns, true_axis=None, R=4):
    """BOUND-5: after cover detection, try witness synthesis before falling back.

    The cover detects a declared divergence but refits/abstains on these OBS tasks.  Here a
    detection triggers MULTI synthesis: a constructed band is committed; otherwise the cover
    result is the safe fallback.  On a declared *tail* the band synthesis may be wrong, which is
    exactly what the study measures.
    """
    cover = L.evaluate_dp(task, dp_policy, patterns, R=R)
    synth = M.evaluate(task, arm="MULTI", true_axis=true_axis)
    labels = cover["labels"] + synth["labels"]
    ops = cover["ops"] + synth["ops"]
    if cover["detected"]:
        if synth["status"] == "commit_inferred":
            return {"identified": True, "correct": synth["correct"],
                    "false_commit": not synth["correct"], "abstained": False,
                    "detected": True, "labels": labels, "ops": ops,
                    "status": "detect_synth", "axis": synth["axis"], "tier": "detect_synth"}
        return {"identified": cover["identified"], "correct": cover["correct"],
                "false_commit": cover["false_commit"], "abstained": cover["abstained"],
                "detected": True, "labels": labels, "ops": ops,
                "status": "cover_fallback", "axis": None, "tier": "cover"}
    if synth["status"] == "commit_inferred":
        return {"identified": True, "correct": synth["correct"],
                "false_commit": not synth["correct"], "abstained": False,
                "detected": True, "labels": labels, "ops": ops,
                "status": "silence_synth", "axis": synth["axis"], "tier": "synthesized"}
    if synth["status"] in ("axis_ambiguous", "refuse", "base_failed", "no_axis"):
        return {"identified": False, "correct": False, "false_commit": False,
                "abstained": True, "detected": False, "labels": labels, "ops": ops,
                "status": synth["status"], "axis": None, "tier": "abstain"}
    return {"identified": bool(synth["identified"]), "correct": bool(synth["correct"]),
            "false_commit": bool(synth["false_commit"]), "abstained": not synth["identified"],
            "detected": False, "labels": labels, "ops": ops,
            "status": synth["status"], "axis": None, "tier": "base"}
