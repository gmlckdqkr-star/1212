import unittest
from gridlab.publish.daily_cash_context import daily_cash_context

DAY = "2026-12-18"
GOOD = {"ok": True, "last_obs": DAY}


class DailyCashTests(unittest.TestCase):
    def run_case(self, prior, close, dividend=0, capital=0, split=0, fetch=GOOD):
        return daily_cash_context(prior, close,
            {"Dividends": dividend, "Capital Gains": capital, "Stock Splits": split}, fetch, DAY)

    def test_observed_cash_cases(self):
        self.assertEqual(self.run_case(65.83, 64.67, 1.2198)["cash_inclusive_pct"], .091)
        self.assertEqual(self.run_case(80.58, 80.34, .325641)["cash_inclusive_pct"], .106)
        self.assertEqual(self.run_case(58.04, 50.76, .098128, 7.379062)["per_share"], 7.47719)

    def test_no_distribution_split_and_provisional(self):
        self.assertIsNone(self.run_case(10, 11))
        self.assertEqual(self.run_case(10, 5, split=2)["status"], "split")
        self.assertEqual(self.run_case(10, 9, fetch={**GOOD, "note": DAY + " 종가는 야후 마감 가격"})["status"], "provisional")
        self.assertEqual(self.run_case(10, 9, fetch={**GOOD, "last_obs": "2026-12-17"})["status"], "unconfirmed")
        self.assertEqual(self.run_case(10, 9, dividend=float("nan"))["status"], "unconfirmed")
