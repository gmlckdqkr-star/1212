"""거인들의 판정 실제 자료 시험: 야후 가격만 받아 legends를 돌리고 결과를 남긴다."""
import os, subprocess, sys, shutil, pandas as pd
d = "/tmp/d"; o = "/tmp/o"; os.makedirs(o, exist_ok=True)
subprocess.run([sys.executable, "-m", "gridlab.data.fetch", d, "yahoo"], check=False)
asof = str(pd.read_csv(f"{d}/yf_SPY.csv", index_col=0).index[-1])[:10]
env = dict(os.environ, GRIDLAB_DATA=d, GRIDLAB_OUT=o, GRIDLAB_ASOF=asof)
r = subprocess.run([sys.executable, "-m", "gridlab.core.legends"], env=env, capture_output=True, text=True)
open("probe/res_legends.txt", "w").write(f"asof {asof}\n" + r.stdout + "\nSTDERR\n" + r.stderr[-3000:])
if os.path.exists(f"{o}/legends.json"): shutil.copy(f"{o}/legends.json", "probe/res_legends.json")
