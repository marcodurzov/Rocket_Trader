#!/usr/bin/env python3
"""Tests for the mdv-signal-v1 emitter."""

import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

import mdv_signal
import rocket_trader_signals_emit as emit

SUMMARY = {"strategy": "sma210_trend_inverse_vol", "mode": "DRY_RUN", "result": "DRY_RUN",
           "signal_session_utc": "2026-11-30T05:00:00+00:00", "sleeve_equity_usd": "54.00",
           "planned": [{"symbol": "DIA", "side": "buy", "notional_usd": "7.73", "qty": None},
                       {"symbol": "SPY", "side": "buy", "notional_usd": "6.66", "qty": None}], "submitted": 0}
NOW = datetime(2026, 12, 3, 13, 0, tzinfo=timezone.utc)


class EmitTests(unittest.TestCase):
    def test_signal_is_valid_sealed_info_descriptive(self):
        s = emit.sleeve_signal(SUMMARY, now=NOW)
        mdv_signal.validate(s)
        self.assertTrue(mdv_signal.verify_seal(s))
        self.assertEqual((s["action"], s["evidence"]["status"]), ("INFO", "DESCRIPTIVE"))
        self.assertAlmostEqual(s["metrics"]["cash_share_after_plan"], 1 - 14.39 / 54, places=4)

    def test_same_month_same_plan_has_same_id_and_ledger_is_append_only(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            a = emit.sleeve_signal(SUMMARY, now=NOW)
            b = emit.sleeve_signal(SUMMARY, now=datetime(2026, 12, 4, tzinfo=timezone.utc))
            self.assertEqual(a["signal_id"], b["signal_id"])
            self.assertEqual(mdv_signal.write_signals([a], root / "latest.json", root / "ledger.jsonl"), 1)
            self.assertEqual(mdv_signal.write_signals([b], root / "latest.json", root / "ledger.jsonl"), 0)
            lines = (root / "ledger.jsonl").read_text().splitlines()
            self.assertEqual(len(lines), 1)
            self.assertEqual(json.loads(lines[0])["sealed_sha256"], a["sealed_sha256"])

    def test_contract_rejects_exploratory_buy(self):
        with self.assertRaises(ValueError):
            mdv_signal.make_signal(engine="rocket-trader", domain="bolsa", market="x", event={"id": "1", "name": "n"},
                                   action="BUY", selection={}, metrics={}, evidence={"status": "EXPLORATORY", "ref": "r"},
                                   risk={"level": "alto"}, expires_at="2027-01-01T00:00:00+00:00")


if __name__ == "__main__":
    unittest.main(verbosity=2)
