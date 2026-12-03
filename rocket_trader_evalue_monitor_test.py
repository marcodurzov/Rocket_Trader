#!/usr/bin/env python3
"""Tests for the anytime-valid e-value monitor."""

import random
import unittest

import rocket_trader_evalue_monitor as m


def rec(month, close, w_rule):
    return {"signal_month": month, "month_end_close": close,
            "target_weights": {"equal_weight_monthly": {"A": 0.5, "B": 0.5}, "r1": w_rule}}


class EValueTests(unittest.TestCase):
    def test_excess_return_and_cost(self):
        recs = [rec("2026-10", {"A": 100, "B": 100}, {"A": 1.0, "B": 0.0}),
                rec("2026-11", {"A": 110, "B": 100}, {"A": 1.0, "B": 0.0})]
        xs = m.excess_series(recs)["r1"]
        # rule +10%, bench +5%; first-month turnover 1.0 each -> costs cancel
        self.assertAlmostEqual(xs[0], 0.05, places=9)

    def test_e_value_stays_small_under_null(self):
        random.seed(5)
        big = 0
        for _ in range(400):
            xs = [random.gauss(-0.001, 0.02) for _ in range(60)]
            big += m.e_process(xs) >= 20
        self.assertLessEqual(big / 400, 0.05)  # Ville: P(E>=20) <= 5%

    def test_grows_with_persistent_edge(self):
        self.assertGreater(m.e_process([0.04] * 120), 100)

    def test_monitor_shape_and_threshold(self):
        recs = [rec("2026-10", {"A": 100, "B": 100}, {"A": 1, "B": 0}),
                rec("2026-11", {"A": 101, "B": 100}, {"A": 1, "B": 0})]
        out = m.monitor(recs)
        self.assertEqual(out["threshold_e"], 20.0)
        self.assertEqual(out["rules"]["r1"]["months"], 1)
        self.assertFalse(out["rules"]["r1"]["reject_h0"])

    def test_bound_violation_fails_closed(self):
        recs = [rec("2026-10", {"A": 100, "B": 100}, {"A": 1, "B": 0}),
                rec("2026-11", {"A": 20, "B": 300}, {"A": 1, "B": 0})]
        with self.assertRaises(ValueError):
            m.excess_series(recs)


if __name__ == "__main__":
    unittest.main(verbosity=2)
