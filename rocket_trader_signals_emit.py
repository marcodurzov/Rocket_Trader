#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Emit Rocket Trader sleeve state as `mdv-signal-v1` signals (shared MDV contract).

Mapping (Handoff 2026-12-03): the allocation sleeve is a PAPER candidate whose
benefit is not validated forward, so it publishes evidence.status=DESCRIPTIVE
(deterministic rule output) with action=INFO — never BUY/SELL — until a
pre-registered forward gate passes. Not investment advice; signals are not for
sale (CNBV registration would be required, LMV art. 225).
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict

import mdv_signal

ENGINE = "rocket-trader"
EVIDENCE_REF = ("ROCKET_TRADER_HANDOFF.md §9 (T05-HIST run 45819942795: drawdown-control pass 2005-2016; "
                "forward shadow pending); RESEARCH_T05_FORWARD_SHADOW_PREREGISTRATION_v0_1.md")


def sleeve_signal(summary: Dict[str, Any], *, now: datetime) -> Dict[str, Any]:
    session = summary.get("signal_session_utc")
    if not session:
        raise ValueError("summary has no signal_session_utc")
    session_dt = datetime.fromisoformat(str(session).replace("Z", "+00:00"))
    month = session_dt.astimezone(timezone.utc).strftime("%Y-%m")
    planned = summary.get("planned") or []
    invested = sum(float(o.get("notional_usd") or 0) for o in planned if o.get("side") == "buy")
    equity = float(summary.get("sleeve_equity_usd") or 0) or None
    return mdv_signal.make_signal(
        engine=ENGINE, domain="bolsa", market="etf_trend_inverse_vol_sleeve",
        event={"id": f"sleeve-{summary.get('strategy')}-{month}", "name": f"Monthly ETF trend sleeve, signal {month}",
               "starts_at": session_dt.isoformat()},
        action="INFO",
        selection={"strategy": summary.get("strategy"),
                   "planned_orders": [{k: o.get(k) for k in ("symbol", "side", "notional_usd", "qty")} for o in planned]},
        metrics={"sleeve_equity_usd": equity,
                 "planned_buy_usd": round(invested, 2),
                 "cash_share_after_plan": (round(1 - invested / equity, 4) if equity else None),
                 "mode": summary.get("mode"), "submitted": summary.get("submitted", 0)},
        evidence={"status": "DESCRIPTIVE", "method": "deterministic T05 rule output; drawdown overlay, no return edge",
                  "ref": EVIDENCE_REF},
        risk={"level": "medio", "notes": "Paper only; trend filters lag at turning points and can underperform "
                                         "buy-and-hold for years; not investment advice."},
        expires_at=(session_dt + timedelta(days=35)).isoformat(),
        summary="Estado mensual del sleeve de tendencia (Paper). Informativo, no es recomendación.",
        created_at=now.isoformat(timespec="seconds"),
    )


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--summary-log", required=True, help="Executor log containing ROCKET_TRADER_ALLOCATION_EXECUTOR")
    ap.add_argument("--root", required=True, help="Checkout of the forward-evidence branch")
    a = ap.parse_args()
    line = next(l for l in Path(a.summary_log).read_text().splitlines() if l.startswith("ROCKET_TRADER_ALLOCATION_EXECUTOR "))
    summary = json.loads(line.split(" ", 1)[1])
    sig = sleeve_signal(summary, now=datetime.now(timezone.utc))
    root = Path(a.root) / "results" / "signals"
    new = mdv_signal.write_signals([sig], root / "latest.json", root / "ledger.jsonl")
    print(f"ROCKET_TRADER_SIGNALS new={new} signal_id={sig['signal_id']} status={sig['evidence']['status']} action={sig['action']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
