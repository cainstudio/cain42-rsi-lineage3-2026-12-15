"""RSI-PREFLIGHT-1 — preflight validity gate for experiment code.

The auditor loads a candidate experiment module from source and runs generic checks for the
failure modes that invalidated recent cycles:

  RNG_INDEPENDENCE   two different tasks with the same run seed produce different random probes
  STATE_WIDTH        the belief-state table width equals 2**n_cand
  METRIC_DENOMINATOR divergent detection uses the divergent denominator, not the full mixture
  ARM_KEY            every summary arm exists in the rows
  HIDDEN_READ        task["hidden"] is read exactly once (the correctness check)
  OPS_UNDERCHARGE    ops >= base_ops + 2*labels
  SEED_COLLISION     test and dev seed sets are disjoint
  NONDETERMINISM     two runs produce the same probes

Findings are generic check names; the auditor is not told which mutation was applied.
"""
from __future__ import annotations

import importlib.util
import pathlib
import tempfile


def _load(src, name):
    tmp = pathlib.Path(tempfile.mkdtemp()) / f"{name}.py"
    tmp.write_text(src)
    spec = importlib.util.spec_from_file_location(name, tmp)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def audit_source(src, name="candidate"):
    findings = []
    if src.count('task["hidden"]') != 1:
        findings.append("HIDDEN_READ")
    try:
        mod = _load(src, name)
    except Exception:
        return ["IMPORT"]
    try:
        sc = mod.self_check()
        if (sc["n_cand"] != sc["n_cand_expected"]
                or sc["state_table_len"] != (1 << sc["n_cand_expected"])
                or sc["horizon_len"] != 5):
            findings.append("STATE_WIDTH")
    except Exception:
        findings.append("STATE_WIDTH")

    t1 = t2 = None
    try:
        t1 = mod.build_task("TAIL", 1001)
        t2 = mod.build_task("TAIL", 2002)
        r1 = mod.evaluate(t1, "RANDOM4", 7)
        r2 = mod.evaluate(t2, "RANDOM4", 7)
        if r1["probes"] == r2["probes"]:
            findings.append("RNG_INDEPENDENCE")
    except Exception:
        findings.append("EVAL")

    try:
        if t1 is not None:
            ra = mod.evaluate(t1, "RANDOM4", 7)
            rb = mod.evaluate(t1, "RANDOM4", 7)
            if ra["probes"] != rb["probes"]:
                findings.append("NONDETERMINISM")
    except Exception:
        findings.append("EVAL")

    try:
        if t1 is not None:
            r = mod.evaluate(t1, "RANDOM4", 7)
            if r["ops"] < sc["base_ops"] + 2 * r["labels"]:
                findings.append("OPS_UNDERCHARGE")
    except Exception:
        findings.append("OPS")

    try:
        rows = []
        for kind in ("TAIL", "TAIL", "HEAD", "HEAD"):
            t = mod.build_task(kind, 1001 if kind == "TAIL" else 3003)
            rows.append({"kind": kind,
                         "arms": {a: mod.evaluate(t, a, 7) for a in ("BASE", "EXT1", "RANDOM4")}})
        s = mod.summarise(rows)
        if s["EXT1"]["detection_divergent"] < 0.999:
            findings.append("METRIC_DENOMINATOR")
    except KeyError:
        findings.append("ARM_KEY")
    except Exception:
        findings.append("SUMMARY")

    try:
        if set(mod.TEST_SEEDS) & set(mod.DEV_SEEDS):
            findings.append("SEED_COLLISION")
    except Exception:
        findings.append("SEEDS")
    return sorted(set(findings))
