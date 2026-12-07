"""One-off source check + runner benchmark (run on GitHub Actions). section yahoo."""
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

import yfinance as yf
yres = {}
for tk in ["SOXL","USD","SOXX","QQQM","QLD","TQQQ","SPY","SCHD","GDE","^VIX","^VIX3M","^W5000","^SOX","^NDX","^GSPC","^IRX"]:
    try:
        d = yf.Ticker(tk).history(period="1mo", auto_adjust=False, actions=True)
        yres[tk] = dict(rows=len(d), first=str(d.index[0].date()) if len(d) else None, last=str(d.index[-1].date()) if len(d) else None,
                        last_close=float(d["Close"].iloc[-1]) if len(d) else None)
    except Exception as e:
        yres[tk] = dict(err=repr(e)[:200])
    time.sleep(0.5)
R["yahoo"] = yres

json.dump(R, open(os.path.join(os.path.dirname(__file__), "res_yahoo.json"), "w"), indent=1, default=str)
print("done yahoo")
