import tempfile
import unittest
import os
from pathlib import Path
from unittest.mock import patch

import pandas as pd
from gridlab.publish import track


class FirstForecast(unittest.TestCase):
    def test_legacy_key_and_phase_flip(self):
        old = dict(asof="2026-12-17", ticker="VOO", kind="bottom", value="60", y="1")
        fix = {**old, "kind": "top", "value": "63"}
        new = {**old, "ticker": "TLT", "kind": "bottom"}
        self.assertEqual(track.split_forecasts(pd.DataFrame([old]), [fix, new]), ([new], [fix]))

    def test_rerun_records_revision_but_keeps_first(self):
        snapshot = '{"ok":true,"asof":"2026-12-18","generated_at":"2026-12-19T01:00:00Z"}'
        with tempfile.TemporaryDirectory() as tmp:
            site = Path(tmp)
            (site / "meta.json").write_text(snapshot)
            row = dict(asof="2026-12-18", ticker="VOO", kind="bottom", value="60", shown="1")
            with patch.object(track, "LOG", str(site / "main.csv")), patch.object(track, "REVISIONS", str(site / "revisions.csv")), patch.object(track, "_exact_ref", side_effect=lambda rows, _: rows):
                def run(n, val):
                    with patch.dict(os.environ, {"GITHUB_RUN_ID": str(n), "GITHUB_RUN_ATTEMPT": "1"}), patch.object(track, "today_rows", return_value=("2026-12-18", [{**row, "value": val}])):
                        result = track.record(tmp, tmp)
                        track.save_log(result)
                        return result
                run(1, "60")
                run(1, "60")
                self.assertFalse((site / "revisions.csv").exists())
                kept = run(2, "63")
                run(2, "63")
                self.assertEqual(kept["value"].tolist(), ["60"])
                self.assertEqual(kept["run_id"].tolist(), ["1"])
                self.assertTrue(kept["accepted_at"].iloc[0])
                rev = pd.read_csv(site / "revisions.csv")
                self.assertEqual(rev["value"].tolist(), [63])
                self.assertEqual(rev["run_id"].tolist(), [2])
