import datetime as dt
import json, os, tempfile, unittest
from unittest.mock import patch
from pathlib import Path
from gridlab.publish import checks

class Publication(unittest.TestCase):
    def test_date_and_missing_are_not_healthy(self):
        with tempfile.TemporaryDirectory() as root:
            d=Path(root)
            (d/'meta.json').write_text(json.dumps(dict(asof='2026-12-17',generated_at='2026-12-17T22:00:00Z')))
            (d/'tickers.json').write_text(json.dumps(dict(asof='2026-12-17',tickers=[dict(ticker='SOXL')])))
            ticker=dict(ticker='SOXL',price=45,quarterly=dict(p_bottom_in=dict(value=40)))
            for day in (None,'2026-12-16'):
                (d/'t_SOXL.json').write_text(json.dumps(dict(ticker,asof=day)))
                errors=checks.check_all(root,root,dt.datetime(2026,12,18,tzinfo=dt.timezone.utc))
                self.assertTrue(any('기준일' in e for e in errors), errors)
            (d/'t_SOXL.json').write_text(json.dumps(dict(ticker,asof='2026-12-17')))
            self.assertEqual(checks.check_all(root,root,dt.datetime(2026,12,18,tzinfo=dt.timezone.utc)), [])

    def test_rejected_candidate_preserves_old_day_and_gates_notifications(self):
        with tempfile.TemporaryDirectory() as root:
            r=Path(root)
            live, candidate, output = r/'live',r/'candidate',r/'output'
            live.mkdir();candidate.mkdir()
            (live/'meta.json').write_text(json.dumps(dict(asof='2026-12-17',ok=True)))
            (live/'t_SOXL.json').write_text('old price')
            cwd=os.getcwd()
            try:
                os.chdir(r)
                with patch.dict(os.environ, {'GITHUB_OUTPUT':str(output)}):
                    self.assertEqual(checks.main(['checks',str(candidate),str(live)]), 0)
            finally:
                os.chdir(cwd)
            self.assertEqual(output.read_text().strip(), 'accepted=false')
            self.assertEqual((live/'t_SOXL.json').read_text(), 'old price')
            meta=json.loads((live/'meta.json').read_text())
            self.assertFalse(meta['ok'])
            self.assertTrue(meta['warnings'][0]['check'])
