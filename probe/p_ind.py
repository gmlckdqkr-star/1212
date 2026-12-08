import json, io, requests, pandas as pd
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Safari/537.36",
      "Accept": "application/json, text/plain, */*", "Accept-Language": "en-US,en;q=0.9"}
out = {}
for st in ["", "/2005-01-01", "/2011-01-01", "/2018-01-01", "/2020-01-01", "/2021-01-01"]:
    try:
        r = requests.get("https://production.dataviz.cnn.io/index/fearandgreed/graphdata" + st, headers=UA, timeout=30)
        j = r.json(); d = j.get("fear_and_greed_historical", {}).get("data", [])
        ts = [pd.Timestamp(x["x"], unit="ms").strftime("%Y-%m-%d") for x in d]
        out["cnn" + st] = dict(code=r.status_code, n=len(d), first=ts[0] if ts else None, last=ts[-1] if ts else None, keys=list(j.keys()))
    except Exception as e:
        out["cnn" + st] = repr(e)[:200]
for s in ["HOUST", "PERMIT", "WTISPLC", "MCOILWTICO", "DFEDTAR", "FEDFUNDS", "GACDFSA066MSFRBPHI", "NOCDFSA066MSFRBPHI", "GACDINA066MSFRBNY",
          "BSCICP03USM665S", "BSCICP02USM460S", "NEWORDER", "AMTMNO", "TWEXB", "TWEXMMTH", "VXOCLS", "IC4WSA", "RETAIL", "RSXFS", "CUMFNS", "T5YIE", "EXHOSLUSM495S", "HSN1F", "CSUSHPINSA", "TOTALSA", "DCOILBRENTEU"]:
    try:
        r = requests.get(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={s}", headers={"User-Agent": "python-requests/2.31"}, timeout=40)
        x = pd.read_csv(io.StringIO(r.text)); x.columns = ["d", "v"]; x["v"] = pd.to_numeric(x["v"], errors="coerce"); x = x.dropna()
        out[s] = dict(n=len(x), first=x["d"].iloc[0], last=x["d"].iloc[-1], lastv=float(x["v"].iloc[-1]))
    except Exception as e:
        out[s] = repr(e)[:200]
# 필라델피아 연준 원본(1968~)
for nm, url in [("philly_csv", "https://www.philadelphiafed.org/-/media/frbp/assets/surveys-and-data/mbos/historical-data/bos_history.csv")]:
    try:
        r = requests.get(url, headers=UA, timeout=40); out[nm] = dict(code=r.status_code, head=r.text[:300])
    except Exception as e:
        out[nm] = repr(e)[:200]
json.dump(out, open("probe/res_ind.json", "w"), indent=1)
print(json.dumps(out, indent=1))
