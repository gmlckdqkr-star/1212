"""Run-wide settings, read from environment variables so subprocesses inherit them.
GRIDLAB_ASOF (YYYY-MM-DD), GRIDLAB_DATA (raw csv dir), GRIDLAB_OUT (work/output dir), GRIDLAB_PATHS (Monte Carlo paths)."""
import os
import pandas as pd
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.environ.get("GRIDLAB_DATA", os.path.join(ROOT, "data_raw"))
OUT = os.environ.get("GRIDLAB_OUT", os.path.join(ROOT, "work"))
ASOF = pd.Timestamp(os.environ.get("GRIDLAB_ASOF", pd.Timestamp.today().strftime("%Y-%m-%d")))
PATHS = int(os.environ.get("GRIDLAB_PATHS", "200000"))
os.makedirs(OUT, exist_ok=True)
