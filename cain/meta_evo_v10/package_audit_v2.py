"""RSI-GATE-1 — two-layer preflight gate: package provenance/semantics + code checks.

Package layer (this module):
  NO_PUBLICATION_LOG          the package is unsealed (no sealed publication log)
  PREREG_LOG_HASH_MISMATCH    the prereg code hash disagrees with the package's sealed log
  CODE_HASH_DRIFT             (unsealed only) the recorded hash differs from the current module
  SEED_OVERLAP                test and dev seed sets intersect
  IMPOSSIBLE_FLOOR            full-mixture detection floor > 1 - no-error mass
  NO_NEGATIVE_CONTROL         a task study has no coincident/head control

The code layer is `preflight_audit.audit_source` from RSI-PREFLIGHT-1.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import re

REPO = pathlib.Path("/root/cain-studio-platform")


def sha(p):
    return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()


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
    test = set(d.get("test_seeds", []))
    if dev & test:
        findings.append("SEED_OVERLAP")
    mixtures = d.get("mixtures", {})
    for key in ("test_A", "test-A", "A"):
        if key in mixtures:
            noerr = mixtures[key].get("coincident", 0) + mixtures[key].get("head", 0)
            maxdet = 1.0 - noerr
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
