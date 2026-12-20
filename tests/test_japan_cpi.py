from datetime import date
import os
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase, mock

import pandas as pd

from gridlab.data import fetch, japan_cpi as j
from gridlab.macro import intl


def listing(id="000040482953"):
    return (f'<a href="/stat-search/files?tclass4=000001243886&amp;stat_infid={id}">'
            f'{j.TABLE}</a>')


def payload(rows):
    return "\n".join([
        "類・品目,総合,生鮮食品を除く総合",
        "Group/Item,All items,\"All items, less fresh food\"",
        "類・品目符号(Group/Item code),0001,0161",
        "serial,001,740", "weight,10000,8600", "per-10000,10000,8600",
        *rows,
    ]).encode("cp932")


class JapanCpi(TestCase):
    TODAY = date(2026, 12, 20)

    def test_discovery_selects_exact_title_only(self):
        self.assertTrue(j.csv_url(listing()).endswith("statInfId=000040482953"))
        self.assertTrue(j.csv_url(listing("000040582953")).endswith("statInfId=000040582953"))
        bad = (listing().replace("前年同月比", "前月比"),
               listing().replace("000001243886", "000001243887"),
               listing().replace('"/stat', '"https://evil.invalid/stat'),
               listing() + listing("000040582953"))
        for entry in bad:
            with self.assertRaises(ValueError):
                j.csv_url(entry)

    def test_parses_headline_never_core_or_latest_blank(self):
        self.assertEqual(j.parse_rates(payload(["202610,2.3,2.4", "202611,2.5,2.6"]), self.TODAY),
                         (date(2026, 11, 1), Decimal("2.5")))
        self.assertEqual(j.parse_rates(payload(["202610,2.3,2.4", "202611,,2.6"]), self.TODAY),
                         (date(2026, 10, 1), Decimal("2.3")))

    def test_rejects_wrong_unit_or_date_or_duplicate(self):
        for rows in [("202611,103.6,2.6",), ("202612,2.5,2.6",), ("202611,NaN,2.6",),
                     ("202611,2.5,2.6", "202611,2.7,2.8"), ("202611,2.5",)]:
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                j.parse_rates(payload(rows), self.TODAY)

    def test_cache_atomic_and_availability_gated(self):
        with TemporaryDirectory() as d:
            st = fetch.Status(d)
            path = Path(d) / j.CACHE
            def download(rows):
                def reply(url, **kwargs):
                    return SimpleNamespace(url=url, content=listing().encode() if url == j.LISTING else payload(rows))
                with mock.patch.object(fetch, "_get", side_effect=reply):
                    fetch.fetch_japan_cpi(d, st, self.TODAY)
            download(["202611,2.5,2.6"])
            original = path.read_bytes()
            self.assertTrue(st.s["estat:cpi:JPN"]["ok"])
            download(["202611,2.7,2.8"])
            self.assertFalse(st.s["estat:cpi:JPN"]["ok"])
            self.assertEqual(original, path.read_bytes())
            download(["202609,2.3,2.4"])
            self.assertFalse(st.s["estat:cpi:JPN"]["ok"])
            self.assertEqual(original, path.read_bytes())
            with mock.patch.object(intl.S, "DATA", d):
                for stamp, visible in [("2026-12-19", False), ("2026-12-20", True), ("2027-02-01", False)]:
                    with mock.patch.object(intl.S, "ASOF", pd.Timestamp(stamp)):
                        self.assertEqual(intl._japan_official_cpi() is not None, visible)

    def test_live_weekend_display_does_not_move_market_clock(self):
        with TemporaryDirectory() as d, mock.patch.object(intl.S, "DATA", d), \
                mock.patch.object(intl.S, "ASOF", pd.Timestamp("2026-12-18")):
            (Path(d) / j.CACHE).write_text("month,yoy,observed\n2026-11-01,2.5,2026-12-20\n", encoding="utf-8")
            self.assertIsNone(intl._japan_official_cpi())
            with mock.patch.dict(os.environ, {"GRIDLAB_JAPAN_DISPLAY_ASOF": "2026-12-20"}):
                self.assertEqual(intl._japan_official_cpi().iloc[-1], 2.5)
                self.assertEqual(intl.S.ASOF, pd.Timestamp("2026-12-18"))

    def test_current_screen_changes_only_japan(self):
        with TemporaryDirectory() as d, mock.patch.object(intl.S, "DATA", d), mock.patch.object(intl.S, "OUT", d), \
                mock.patch.object(intl.S, "ASOF", pd.Timestamp("2026-12-20")), mock.patch.object(intl, "fred", return_value=None), \
                mock.patch.object(intl, "_ecb", return_value=None), mock.patch.object(intl, "_oecd", return_value=None):
            before = intl.build()["cpi"]
            (Path(d) / j.CACHE).write_text("month,yoy,observed\n2026-11-01,2.5,2026-12-20\n", encoding="utf-8")
            after = intl.build()["cpi"]
            self.assertEqual([r for r in before if r["area"] != "일본"], [r for r in after if r["area"] != "일본"])
            self.assertEqual(after[2], dict(area="일본", yoy=2.5, ref="2026-11", source=j.SOURCE))
