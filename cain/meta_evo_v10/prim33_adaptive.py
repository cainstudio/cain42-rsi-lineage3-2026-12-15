"""RSI-PRIM-33: adaptive-window portfolio with a CUSUM change detector.

PRIM-32's global window=128 preserved S1/S2/S3 reliability but lost the S4 ADD
regime (0.43 vs 0.92) because stale strategy weights were never shortened.
This controller keeps a long window in stationary stretches and switches to a
short window for a recovery horizon after a CUSUM-detected drop.
"""
from __future__ import annotations

import math
import random

from cain.meta_evo_v10.prim30_regime import (
    DEFAULT_PHI, STRATEGIES, PortfolioController, metrics, simulate,
)
from cain.meta_evo_v10.prim31_coverage import enabled

PRIOR = {"EXACT_C0": 0.55, "EXACT_C1": 0.55, "EXACT_C2": 0.55, "SCHEMA2": 0.50,
         "BRQ": 0.45, "LINEAR": 0.40, "BRUTE": 0.35, "RELATION": 0.35,
         "PRIMITIVE": 0.15, "NESTED": 0.20}


class AdaptiveWindowController:
    """Portfolio with a long window and a CUSUM-triggered short recovery window."""

    def __init__(self, phi=None, seed=0, w_short=8, w_long=128,
                 drift=0.05, threshold=2.5, recovery_len=12):
        self.phi = dict(DEFAULT_PHI)
        if phi:
            self.phi.update(phi)
        self.phi["window"] = w_long
        self.phi["max_tries"] = max(int(self.phi.get("max_tries", 9)), 10)
        self.w_short = int(w_short)
        self.w_long = int(w_long)
        self.drift = float(drift)
        self.threshold = float(threshold)
        self.recovery_len = int(recovery_len)
        self.rng = random.Random(seed)
        self.name = "AW"
        self.reset()

    def reset(self):
        self.hist = []
        self.rewards = []
        self.g = 0.0
        self.recovery_until = -1
        self.cur = None
        self.switches = []
        self.detections = []

    def _window(self, t):
        return self.w_short if t <= self.recovery_until else self.w_long

    def _score(self, s, W):
        def est(window):
            rec = [h for h in self.hist[-window:] if h[0] == s and h[4] == 0]
            if not rec:
                return PRIOR.get(s, 0.2)
            succ = sum(1 for h in rec if h[1]) / len(rec)
            cost = sum(h[3] for h in rec) / len(rec)
            return succ - float(self.phi.get("lambda_cost", 0.0)) * cost
        short = est(W)
        long = est(self.w_long)
        # two-timescale: adapt quickly, retain long-window capability
        return 0.7 * short + 0.3 * long

    def _order(self, t):
        W = self._window(t)
        en = enabled(self.phi)
        scored = sorted(en, key=lambda s: -self._score(s, W))
        routing = self.phi.get("routing", "score")
        if routing == "schema_first":
            scored.sort(key=lambda s: (s != "SCHEMA2", -self._score(s, W)))
        elif routing == "quotient_first":
            scored.sort(key=lambda s: (s != "EXACT_C0", -self._score(s, W)))
        hyst = float(self.phi.get("hysteresis", 0.0))
        if hyst > 0 and self.cur in scored and scored[0] != self.cur:
            if self._score(scored[0], W) - self._score(self.cur, W) < hyst:
                scored.remove(self.cur)
                scored.insert(0, self.cur)
        return scored

    def choose(self, t, rows, rng):
        order = self._order(t)
        if self.cur is not None and order[0] != self.cur:
            self.switches.append(t)
        self.cur = order[0]
        return order

    def update(self, t, trace):
        solved = bool(trace and trace[0][2])
        self.rewards.append(1.0 if solved else 0.0)
        base = (sum(self.rewards[-self.w_long:]) / max(1, len(self.rewards[-self.w_long:])))
        self.g = max(0.0, self.g + (base - (1.0 if solved else 0.0)) - self.drift)
        if self.g > self.threshold and t > 3:
            self.recovery_until = t + self.recovery_len
            self.detections.append(t)
            self.g = 0.0
        for k, (s, accepted, sol, ops) in enumerate(trace):
            self.hist.append((s, accepted, sol, ops, 0 if k == 0 else 1))


def simulate_aw(ctrl, outcomes, labels):
    ctrl.reset()
    rows = []
    rng = random.Random(12345)
    for i, (row, lab) in enumerate(zip(outcomes, labels)):
        order = ctrl.choose(i, row, rng)
        spent = 0
        solved = accepted_any = fp = False
        chosen = "ABSTAIN"
        tried = []
        for s in order[:int(ctrl.phi.get("max_tries", 9))]:
            o = row[s]
            spent += o["ops"]
            tried.append(s)
            if o["accepted"]:
                accepted_any = True
                chosen = s
                solved = bool(o["solved"])
                fp = bool(not solved)
                break
        trace = [(s, row[s]["accepted"], row[s]["solved"], row[s]["ops"])
                 for s in tried]
        ctrl.update(i, trace)
        rows.append({"regime": lab, "strategy": chosen, "solved": solved,
                     "accepted": accepted_any, "fp": fp, "ops": spent,
                     "tried": tried})
    return rows


def per_regime(rows):
    d = {}
    for r in rows:
        d.setdefault(r["regime"], []).append(r["solved"])
    return {k: sum(v) / len(v) for k, v in d.items()}
