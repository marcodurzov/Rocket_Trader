#!/usr/bin/env python3
"""Offline tests for the T07 news event study."""

import unittest

import numpy as np
import pandas as pd

import rocket_trader_news_event_study_t07_v0_1 as t07


def panel(n=700, k=10, seed=1, vol_boost=0.0):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2023-01-02", periods=n)
    syms = [f"S{i}" for i in range(k)]
    counts = pd.DataFrame(rng.poisson(1.0, (n, k)).astype(float), index=idx, columns=syms)
    ev = rng.random((n, k)) < 0.03
    counts = counts + 8 * ev
    mret = rng.normal(0, 0.01, n)
    ar = rng.normal(0, 0.015, (n, k))
    nxt = np.roll(ev, 1, axis=0)  # day after event
    ar[nxt] *= (1 + vol_boost)
    rets = ar + mret[:, None]
    close = pd.DataFrame(100 * np.cumprod(1 + rets, axis=0), index=idx, columns=syms)
    market = pd.Series(100 * np.cumprod(1 + mret), index=idx)
    return close, market, counts


class T07Tests(unittest.TestCase):
    def test_detects_planted_volatility_effect(self):
        res = t07.run_study(*panel(vol_boost=1.0), reps=199)
        self.assertLess(res["p_raw"]["h1"], 0.02)
        self.assertGreater(res["observed"]["h1_ratio"], 1.5)

    def test_null_panel_is_not_significant(self):
        res = t07.run_study(*panel(seed=3, vol_boost=0.0), reps=199)
        self.assertGreater(res["p_holm"]["h1"], 0.05)
        self.assertFalse(res["decision"]["H2_drift_pass"])

    def test_flags_need_baseline_and_min_count(self):
        idx = pd.bdate_range("2024-01-01", periods=80)
        c = pd.DataFrame({"A": [0.0] * 80}, index=idx)
        c.iloc[30, 0] = 9  # inside warmup -> ignored
        c.iloc[70, 0] = 2  # below MIN_COUNT
        c.iloc[75, 0] = 5
        f = t07.event_flags(c)["A"]
        self.assertFalse(f.iloc[30]); self.assertFalse(f.iloc[70]); self.assertTrue(f.iloc[75])

    def test_counts_assign_by_cutoff_and_dedupe(self):
        sessions = pd.DatetimeIndex(["2025-03-03", "2025-03-04"])
        cut = t07.session_cutoffs(sessions)
        news = [
            {"created_at": "2025-03-03T20:29:00Z", "symbols": ["AAPL"], "headline": "Apple X"},  # 15:29 ET -> day1
            {"created_at": "2025-03-03T20:31:00Z", "symbols": ["AAPL", "MSFT"], "headline": "Late"},  # -> day2
            {"created_at": "2025-03-03T20:32:00Z", "symbols": ["AAPL"], "headline": "late!"},  # dup -> skip
            {"created_at": "2025-03-05T15:00:00Z", "symbols": ["AAPL"], "headline": "after window"},
        ]
        c = t07.daily_counts(news, ["AAPL", "MSFT"], cut)
        self.assertEqual(c["AAPL"].tolist(), [1.0, 1.0])
        self.assertEqual(c["MSFT"].tolist(), [0.0, 1.0])

    def test_fetch_news_paginates_and_retries(self):
        class R:
            def __init__(self, code, body): self.status_code, self._b = code, body
            def json(self): return self._b
        pages = [R(429, {}), R(200, {"news": [{"created_at": "t", "symbols": ["A"], "headline": "h"}], "next_page_token": "x"}),
                 R(200, {"news": [{"created_at": "u", "symbols": ["A"], "headline": "i"}], "next_page_token": None})]
        seen = []
        def get(p):
            seen.append(p.get("page_token")); return pages.pop(0)
        from datetime import datetime, timezone
        out = t07.fetch_news(["A"], datetime(2025, 1, 1, tzinfo=timezone.utc), datetime(2025, 2, 1, tzinfo=timezone.utc),
                             get=get, sleep=lambda s: None)
        self.assertEqual(len(out), 2)
        self.assertEqual(seen, [None, None, "x"])

    def test_holm(self):
        self.assertEqual(t07.holm({"a": 0.01, "b": 0.04, "c": 0.03}), {"a": 0.03, "c": 0.06, "b": 0.06})


if __name__ == "__main__":
    unittest.main(verbosity=2)
