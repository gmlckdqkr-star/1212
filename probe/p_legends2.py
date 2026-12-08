"""거인들의 판정 2차 검증(쉬어 가기)을 실제 자료로 한 번 돌린다. 기준은 docs/legends_validation_v2.md 에 먼저 적어 두었다."""
import os, subprocess, sys, shutil, json, pandas as pd
d = "/tmp/d"; o = "/tmp/o"; os.makedirs(o, exist_ok=True)
subprocess.run([sys.executable, "-m", "gridlab.data.fetch", d, "yahoo"], check=False)
asof = str(pd.read_csv(f"{d}/yf_SPY.csv", index_col=0).index[-1])[:10]
env = dict(os.environ, GRIDLAB_DATA=d, GRIDLAB_OUT=o, GRIDLAB_ASOF=asof)
r = subprocess.run([sys.executable, "-m", "gridlab.core.legends"], env=env, capture_output=True, text=True)
head = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
st = {}
try: st = {k: v.get("ok") for k, v in json.load(open(f"{d}/_status.json")).items() if not v.get("ok")}
except Exception: pass
open("probe/res_legends2.txt", "w").write(f"asof {asof}\ncode {head}\nrun {pd.Timestamp.utcnow().isoformat(timespec='seconds')}\nfailed sources {st}\n" + r.stdout + "\nSTDERR\n" + r.stderr[-3000:])
if os.path.exists(f"{o}/legends.json"): shutil.copy(f"{o}/legends.json", "probe/res_legends2.json")
