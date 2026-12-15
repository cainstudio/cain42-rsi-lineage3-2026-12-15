"""RSI-BOUND-6 — detection-to-solve tier with the parameterized synthesis."""
from __future__ import annotations

from . import label_bound as L
from . import multi_axis_v2 as M2


def evaluate_detect_synth(task, dp_policy, patterns, true_axis=None, ladder_v=M2.LADDER_FULL,
                          bracket=True, edge_test=True, R=4):
    cover = L.evaluate_dp(task, dp_policy, patterns, R=R)
    synth = M2.evaluate(task, arm="MULTI", true_axis=true_axis, ladder_v=ladder_v,
                        bracket=bracket, edge_test=edge_test)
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
