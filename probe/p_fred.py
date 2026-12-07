"""One-off source check + runner benchmark (run on GitHub Actions). section fred."""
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

FRED = ["GDP","NCBEILQ027S","BAMLH0A0HYM2","BAA10Y","DGS10","T10Y2Y","T10Y3M","DGS2","DFII10","DFEDTARU","MORTGAGE30US","USREC","UNRATE","NFCI",
        "A191RL1Q225SBEA","GDPNOW","INDPRO","RSAFS","CFNAI","UMCSENT","CPIAUCSL","CPILFESL","PCEPI","PCEPILFE","T10YIE","DCOILWTICO",
        "PAYEMS","ICSA","JTSJOL","SAHMREALTIME","M2SL","WM2NS","WALCL","WRESBAL","RRPONTSYD","WTREGEN","STLFSI4","DRTSCILM","DTWEXBGS",
        "DEXUSEU","DEXJPUS","DEXCHUS","DEXKOUS","DEXUSUK","WILL5000IND"]
fr = {}
for s in FRED:
    info, r = None, None
    for k in range(3):
        info, r = get(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={s}")
        if r is not None and r.status_code == 200: break
        time.sleep(2*(k+1))
    if r is not None and r.status_code == 200 and r.text.startswith(("observation_date","DATE")):
        df = pd.read_csv(io.StringIO(r.text)); df = df[pd.to_numeric(df.iloc[:,1], errors="coerce").notna()]
        info.update(first=str(df.iloc[0,0]), last=str(df.iloc[-1,0]), last_val=float(df.iloc[-1,1]), n=len(df))
    fr[s] = info; time.sleep(0.3)
R["fred"] = fr

json.dump(R, open(os.path.join(os.path.dirname(__file__), "res_fred.json"), "w"), indent=1, default=str)
print("done fred")
