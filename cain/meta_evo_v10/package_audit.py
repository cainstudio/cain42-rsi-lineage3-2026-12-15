"""RSI-PACKAGE-1 — package-level provenance and semantic audit of preregistrations.

Checks a pre-registration package against:
  CODE_HASH_MISMATCH   the recorded code hash differs from the current module (stale/fixed)
  SEED_OVERLAP         test and dev seed sets intersect
  IMPOSSIBLE_FLOOR     a full-mixture detection floor exceeds 1 - no-error mass
  NO_NEGATIVE_CONTROL  no coincident/head control is mentioned in the package

This complements the code-level preflight gate: it audits the preregistration, not the code.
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
    d = json.loads(pathlib.Path(path).read_text())
    findings = []
    for rel, want in d.get("code_sha256", {}).items():
        p = REPO / rel
        if not p.exists():
            findings.append(f"MISSING_CODE:{rel}")
        elif sha(p) != want:
            findings.append(f"CODE_HASH_MISMATCH:{rel}")
    sample = d.get("sample", {})
    dev = set(sample.get("dev_seeds", []))
    test = set(d.get("test_seeds", []))
    if dev & test:
        findings.append("SEED_OVERLAP")
    mixtures = d.get("mixtures", {})
    for key in ("test_A", "test-A", "A"):
        if key in mixtures:
            m = mixtures[key]
            noerr = m.get("coincident", 0) + m.get("head", 0)
            maxdet = 1.0 - noerr
            for hname, h in d.get("hypotheses", {}).items():
                if not isinstance(h, str) or "divergent" in h.lower():
                    continue
                mm = re.search(r"test[-_ ]?A[^.]*?detection\s*>=\s*([0-9]+(?:\.[0-9]+)?)", h, re.I)
                if mm:
                    floor = float(mm.group(1))
                    if floor > maxdet + 1e-9:
                        findings.append(f"IMPOSSIBLE_FLOOR:{hname}:{floor}>{round(maxdet,4)}")
    if "coincident" not in json.dumps(d).lower():
        findings.append("NO_NEGATIVE_CONTROL")
    return sorted(set(findings))
