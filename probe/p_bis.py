"""One-off source check + runner benchmark (run on GitHub Actions). section bis."""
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

bi = {}
for c in ["US","XM","JP","CN","KR","GB"]:
    info, r = get(f"https://stats.bis.org/api/v2/data/dataflow/BIS/WS_CBPOL/1.0/M.{c}?lastNObservations=3&format=csv")
    if r is not None and r.status_code == 200:
        try:
            df = pd.read_csv(io.StringIO(r.text)); info.update(last=str(df["TIME_PERIOD"].max()), val=float(df["OBS_VALUE"].iloc[-1]))
        except Exception as e: info["parse"] = repr(e)[:120]; info["head"] = r.text[:150]
    bi[c] = info
R["bis"] = bi
json.dump(R, open(os.path.join(os.path.dirname(__file__), "res_bis.json"), "w"), indent=1, default=str)
print("done bis")
