"""RSI-GATE-2 — key-agnostic two-layer package audit.

The full-mixture detector does not depend on the key name: any mixture dict containing
`coincident` or `head` is a full mixture; its no-error mass determines the maximum possible
full-mixture detection.  A hypothesis that claims a full `test-A detection >= X` without the word
`divergent` is impossible if X > 1 - max(no-error mass).

Also checks: sealed publication log consistency, unsealed provenance, seed overlap, duplicate
seeds, task-scoped negative control.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import re

REPO = pathlib.Path("/root/cain-studio-platform")


def sha(p):
    return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()


def _full_mixtures(mixtures):
    out = []
    for k, v in mixtures.items():
        if isinstance(v, dict) and all(isinstance(v.get(x, 0), (int, float))
                                        for x in ("coincident", "head")):
            out.append((k, v.get("coincident", 0) + v.get("head", 0)))
    return out


def audit_package(path):
    path = pathlib.Path(path)
    d = json.loads(path.read_text())
    findings = []
    log_path = path.parent / "PUBLICATION_LOG.json"
    log = json.loads(log_path.read_text()) if log_path.exists() else None
    if log is None:
        findings.append("NO_PUBLICATION_LOG")
        for rel, want in d.get("code_sha256", {}).items():
            p = REPO / rel
            if not p.exists():
                findings.append(f"MISSING_CODE:{rel}")
            elif sha(p) != want:
                findings.append(f"CODE_HASH_DRIFT:{rel}")
    else:
        log_hashes = log.get("code_hashes", {})
        for rel, want in d.get("code_sha256", {}).items():
            if rel in log_hashes and log_hashes[rel] != want:
                findings.append(f"PREREG_LOG_HASH_MISMATCH:{rel}")
    sample = d.get("sample", {})
    dev = set(sample.get("dev_seeds", []))
    test = list(d.get("test_seeds", []))
    if set(test) & dev:
        findings.append("SEED_OVERLAP")
    if len(test) != len(set(test)):
        findings.append("DUPLICATE_SEEDS")
    fulls = _full_mixtures(d.get("mixtures", {}))
    if fulls:
        maxdet = 1.0 - max(noerr for _k, noerr in fulls)
        for hname, h in d.get("hypotheses", {}).items():
            if not isinstance(h, str) or "divergent" in h.lower():
                continue
            mm = re.search(r"test[-_ ]?A[^.]*?detection\s*>=\s*([0-9]+(?:\.[0-9]+)?)", h, re.I)
            if mm and float(mm.group(1)) > maxdet + 1e-9:
                findings.append(f"IMPOSSIBLE_FLOOR:{hname}:{float(mm.group(1))}>{round(maxdet,4)}")
    is_task = any(k in d for k in ("families", "mixtures", "held_out")) or \
        "coincident" in json.dumps(d).lower()
    if is_task and "coincident" not in json.dumps(d).lower():
        findings.append("NO_NEGATIVE_CONTROL")
    return sorted(set(findings))
