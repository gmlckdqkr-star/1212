import tempfile, unittest
from pathlib import Path
from gridlab.publish.close_health import compare_close

class CloseHealth(unittest.TestCase):
    def test_outcomes(self):
        day='2026-12-17'
        with tempfile.TemporaryDirectory() as root:
            p=Path(root)/'nasdaq_SOXL.csv'
            def result(*args, **kw):
                return compare_close(p,*args,**kw)['status']
            self.assertEqual(result(day,day,45.10,source_ok=True),'missing')
            p.write_text('date,close\n2026-12-15,45.10\n')
            self.assertEqual(result(day,day,45.10,source_ok=True),'stale')
            p.write_text('date,close\n2026-12-17,45.10\n')
            self.assertEqual(result(day,day,45.11,source_ok=True),'matched')
            self.assertEqual(result(day,day,46.10,source_ok=True),'mismatch')
            self.assertEqual(result(day,day,45.10,source_ok=False),'unavailable')
            self.assertEqual(result(day,'2026-12-16',45.10,source_ok=True),'primary_stale')
            self.assertEqual(result(day,day,float('nan'),source_ok=True),'invalid')
            p.write_text('date,close\n2026-12-17,45.10\n2026-12-17,45.10\n')
            self.assertEqual(result(day,day,45.10,source_ok=True),'invalid')
            p.write_text('date,close\n2026-12-18,45.10\n')
            self.assertEqual(result(day,day,45.10,source_ok=True),'missing')
if __name__ == '__main__':
    unittest.main()
