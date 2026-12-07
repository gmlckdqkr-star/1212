"""One-off source check + runner benchmark (run on GitHub Actions). section ecb."""
import json, time, io, platform, os, sys, traceback
import requests, numpy as np, pandas as pd
UA = {"User-Agent": "Mozilla/5.0 (compatible; dashboard-probe/1.0)"}
R = {"when": pd.Timestamp.utcnow().isoformat(), "python": sys.version, "cpu": os.cpu_count(), "platform": platform.platform()}
def get(url, **kw):
    t = time.time()
    try:
        r = requests.get(url, headers=UA, timeout=(8,15), **kw)
        return dict(status=r.status_code, bytes=len(r.content), ctype=r.headers.get("content-type",""), sec=round(time.time()-t,1)), r
    except Exception as e:
        return dict(status="ERR", err=repr(e)[:200], sec=round(time.time()-t,1)), None

ec = {}
for nm, key in {"M3": "M.U2.Y.V.M30.X.1.U2.2300.Z01.E", "M2": "M.U2.Y.V.M20.X.1.U2.2300.Z01.E"}.items():
    info, r = get(f"https://data-api.ecb.europa.eu/service/data/BSI/{key}?lastNObservations=3&format=csvdata")
    if r is not None and r.status_code == 200:
        try:
            df = pd.read_csv(io.StringIO(r.text)); info.update(last=str(df["TIME_PERIOD"].max()), val=float(df["OBS_VALUE"].iloc[-1]))
        except Exception as e: info["parse"] = repr(e)[:120]
    ec[nm] = info
R["ecb"] = ec
json.dump(R, open(os.path.join(os.path.dirname(__file__), "res_ecb.json"), "w"), indent=1, default=str)
print("done ecb")
