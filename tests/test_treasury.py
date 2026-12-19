from datetime import date
import unittest

import pandas as pd
from gridlab.data.treasury import append_confirmed, month_urls, parse_month

TODAY = date(2026, 12, 18)
HISTORY = pd.DataFrame({"date": ["2026-12-11", "2026-12-14", "2026-12-15", "2026-12-16", "2026-12-17"],
                        "value": [4.9, 4.9, 4.9, 4.9, 4.99]})


def payload(*rows):
    return ("<feed>" + "".join("<entry><properties>" +
        "".join(f"<{k}>{v}</{k}>" for k, v in zip(
            ("NEW_DATE", "BC_2YEAR", "BC_10YEAR", "BC_3MONTH"), row)) +
        "</properties></entry>" for row in rows) + "</feed>").encode()


class TreasuryTests(unittest.TestCase):
    def test_same_day_spreads_and_missing_legs(self):
        rates = parse_month(payload(("2026-12-18", "4.81", "4.98", "4.42"),
                                    ("2026-12-17", "", "4.99", "4.43"),
                                    ("2026-12-21", "4", "4", "4"),
                                    ("2026-12-12", "4", "4", "4")), "202612", TODAY)
        self.assertEqual(rates["T10Y2Y"], {"2026-12-18": .17})
        self.assertEqual(rates["T10Y3M"], {"2026-12-18": .56, "2026-12-17": .56})
        self.assertEqual(rates["DGS2"], {"2026-12-18": 4.81})

    def test_reject_wrong_month_duplicate_and_malformed_xml(self):
        row = ("2026-12-18", "4.81", "4.98", "4.42")
        for body, month in ((payload(row, row), "202612"), (payload(row), "202611")):
            with self.assertRaises(ValueError):
                parse_month(body, month, TODAY)

    def test_anchor_no_rewrite_and_no_stale_append(self):
        common = {"2026-12-16": 4.9, "2026-12-17": 4.99, "2026-12-18": 4.98}
        result = append_confirmed(HISTORY, common, TODAY)
        pd.testing.assert_frame_equal(result.iloc[:-1], HISTORY)
        self.assertEqual(result.iloc[-1].tolist(), ["2026-12-18", 4.98])
        self.assertIsNone(append_confirmed(HISTORY, {**common, "2026-12-16": 4.8}, TODAY))
        self.assertIsNone(append_confirmed(HISTORY, {"2026-12-18": 4.98}, TODAY))
        self.assertIsNone(append_confirmed(HISTORY, common, date(2027, 1, 5)))

    def test_year_boundary(self):
        self.assertEqual([url[-6:] for url in month_urls(date(2027, 1, 1))], ["202612", "202701"])
