"""One-off source check + runner benchmark (run on GitHub Actions). section pages."""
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

pages = {"fomc": "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm", "bea": "https://www.bea.gov/news/schedule",
         "bls_ics": "https://www.bls.gov/schedule/news_release/bls.ics", "bls_html": "https://www.bls.gov/schedule/2026/home.htm",
         "cnn_fg": "https://production.dataviz.cnn.io/index/fearandgreed/graphdata", "wsts": "https://www.wsts.org/67/Historical-Billings-Report",
         "nasdaq": "https://api.nasdaq.com/api/quote/SOXL/historical?assetclass=etf&fromdate=2026-11-01&limit=10", "stooq": "https://stooq.com/q/d/l/?s=soxl.us&i=d"}
pg = {}
for k, u in pages.items():
    info, r = get(u)
    if r is not None: info["head"] = r.text[:100].replace("\n", " ")
    if k == "wsts" and r is not None:
        import re; info["xlsx_links"] = re.findall(r'href="([^"]+\.xlsx?[^"]*)"', r.text)[:5] + re.findall(r'href="(/DocumentCenter/View/[^"]+)"', r.text)[:5]
    pg[k] = info
R["pages"] = pg

json.dump(R, open(os.path.join(os.path.dirname(__file__), "res_pages.json"), "w"), indent=1, default=str)
print("done pages")
