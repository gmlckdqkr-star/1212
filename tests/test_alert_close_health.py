import datetime as dt
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from gridlab.publish import alerts

DAY = "2026-12-18"

class CloseHealth(unittest.TestCase):
    def test_unchecked_labels_do_not_emit_repeats(self):
        asof = [DAY]
        meta = {"asof": DAY, "close_verification": {"tickers": {}}}
        tickers = {"asof": DAY, "tickers": [{"ticker": "SHLD"}]}
        previous = {}
        def load(name):
            return {"meta.json": meta, "tickers.json": tickers, "alerts.json": previous}.get(name)
        def conditions(tk, *_):
            return ({ "bot:SHLD": {"kind":"bot","title":"SHLD 바닥 징후","text":"sample"} }
                    if tk["tickers"] else {}), set()
        with tempfile.TemporaryDirectory() as folder, patch.object(alerts, "SITE_DATA", folder), \
                patch.object(alerts, "_load", side_effect=load), patch.object(alerts, "conditions", side_effect=conditions):
            def run():
                out = alerts.build(dt.datetime(2026,12,19,tzinfo=dt.timezone.utc))
                self.assertEqual(out, json.loads(Path(folder,"alerts.json").read_text()))
                return out
            result = run()
            self.assertEqual(result["active"][0]["title"], "SHLD 바닥 징후")
            self.assertIn("야후 한 곳의 종가 기준", result["active"][0]["text"])
            self.assertEqual(result["new"], ["bot:SHLD"])
            previous.update(result)
            health = meta["close_verification"]["tickers"]
            health["SHLD"] = dict(status="matched", primary_date=DAY, secondary_date=DAY)
            result = run()
            self.assertNotIn("야후 한 곳", result["active"][0]["text"])
            self.assertEqual(result["active"][0]["since"], DAY)
            self.assertEqual(result["new"], [])
            health["SHLD"]["status"] = "mismatch"
            self.assertEqual(run()["active"], [])
            meta["asof"] = "2026-12-17"
            self.assertIn("야후 한 곳", run()["active"][0]["text"])
