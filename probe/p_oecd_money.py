"""One-off source check + runner benchmark (run on GitHub Actions). section oecd_money."""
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

oe = {}
for c in ["USA","EA20","JPN","CHN","KOR","GBR"]:
    info, r = get(f"https://sdmx.oecd.org/public/rest/data/OECD.SDD.STES,DSD_STES@DF_MONAGG,/{c}.M.MABM.XDC._Z.N._Z?startPeriod=2024-01&format=csvfile")
    if r is not None and r.status_code == 200:
        try:
            df = pd.read_csv(io.StringIO(r.text)); info.update(rows=len(df), last=str(df["TIME_PERIOD"].max()), cols=list(df.columns)[:12])
        except Exception as e: info["parse"] = repr(e)[:120]
    oe[c] = info; time.sleep(1.5)
R["oecd_money"] = oe
json.dump(R, open(os.path.join(os.path.dirname(__file__), "res_oecd_money.json"), "w"), indent=1, default=str)
print("done oecd_money")
