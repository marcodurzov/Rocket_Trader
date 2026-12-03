#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Anytime-valid e-value monitor for T05 forward-shadow evidence (MDV PS finding F2).

Supplementary to RESEARCH_T05_FORWARD_SHADOW_PREREGISTRATION_v0_1.md (it does not
replace F1/F2 there).  For each rule, x_m = rule return − equal-weight benchmark
return over month m (month-end close to month-end close, target weights, minus
2x cost on target turnover).  H0: E[x_m | past] <= 0.  Test martingale: equal
mixture over lambda in {0.5, 1, 1.5} of prod(1 + lambda·x_m); a valid
nonnegative supermartingale under H0 while x_m >= -0.66 (asserted, fail closed).
By Ville's inequality P(sup E >= 1/a) <= a at any stopping time, so the record
can be checked every month without peeking penalties.  Five rules → Bonferroni
threshold E >= 5/0.05 = 100.  Monthly data have little power; this is designed
to accumulate for years.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List

LAMBDAS = (0.5, 1.0, 1.5)
COST_BPS_SIDE = 5.0
STRESS = 2.0
ALPHA = 0.05
BENCH = "equal_weight_monthly"
MIN_X = -0.66


def month_return(weights: Dict[str, float], c0: Dict[str, float], c1: Dict[str, float]) -> float:
    return sum(w * (c1[s] / c0[s] - 1.0) for s, w in weights.items() if w)


def turnover(w_prev: Dict[str, float] | None, w: Dict[str, float]) -> float:
    if w_prev is None:
        return sum(abs(v) for v in w.values())
    keys = set(w) | set(w_prev)
    return sum(abs(w.get(k, 0.0) - w_prev.get(k, 0.0)) for k in keys)


def excess_series(records: List[Dict[str, Any]]) -> Dict[str, List[float]]:
    recs = sorted(records, key=lambda r: r["signal_month"])
    rules = [r for r in recs[0]["target_weights"] if r != BENCH]
    cost = STRESS * COST_BPS_SIDE / 1e4
    out: Dict[str, List[float]] = {r: [] for r in rules}
    for i in range(1, len(recs)):
        a, b = recs[i - 1], recs[i]
        prev_w = recs[i - 2]["target_weights"] if i >= 2 else None
        rb = month_return(a["target_weights"][BENCH], a["month_end_close"], b["month_end_close"])
        rb -= cost * turnover(prev_w[BENCH] if prev_w else None, a["target_weights"][BENCH])
        for r in rules:
            rr = month_return(a["target_weights"][r], a["month_end_close"], b["month_end_close"])
            rr -= cost * turnover(prev_w[r] if prev_w else None, a["target_weights"][r])
            x = rr - rb
            if x < MIN_X:
                raise ValueError(f"excess return {x} below martingale bound; monitor invalid")
            out[r].append(x)
    return out


def e_process(xs: List[float]) -> float:
    total = 0.0
    for lam in LAMBDAS:
        w = 1.0
        for x in xs:
            w *= 1.0 + lam * x
        total += w
    return total / len(LAMBDAS)


def monitor(records: List[Dict[str, Any]]) -> Dict[str, Any]:
    series = excess_series(records)
    threshold = len(series) / ALPHA
    rules = {r: {"months": len(xs), "e_value": round(e_process(xs), 4),
                 "mean_excess_bps": round(1e4 * sum(xs) / len(xs), 1) if xs else None,
                 "reject_h0": e_process(xs) >= threshold}
             for r, xs in series.items()}
    return {"monitor": "t05-forward-evalue-v0.1", "h0": "rule excess return over equal weight <= 0 (net 2x cost)",
            "threshold_e": threshold, "records": len(records), "rules": rules,
            "interpretation": "e-value = evidence multiplier against H0; 1 = no evidence; >= threshold = significant at 5% (family of 5), valid at any stopping time"}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", required=True, help="forward-evidence checkout")
    a = ap.parse_args()
    root = Path(a.root)
    recs = [json.loads(p.read_text()) for p in sorted((root / "forward" / "t05").glob("*.json"))]
    res = monitor(recs)
    out = root / "results" / "evalues" / "t05_forward.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(res, indent=2, sort_keys=True) + "\n")
    print("ROCKET_TRADER_EVALUE " + json.dumps(res, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
