import json, os, sys
import pandas as pd
D = "work/site_new"
for t in ["EWJ", "MCHI", "INDA", "VGK", "EWY", "EWT"]:
    raw = f"data_raw/yf_{t}.csv"
    if os.path.exists(raw):
        e = pd.read_csv(raw, index_col=0)
        print(t, "raw rows", len(e), "first", str(e.index[0])[:10], "last", str(e.index[-1])[:10], "close", e["Close"].iloc[-1])
    else:
        print(t, "NO RAW FILE")
summ = json.load(open(f"{D}/tickers.json"))
for x in summ.get("tickers", []):
    if x.get("ticker") in ("EWJ", "MCHI", "INDA", "VGK", "EWY", "EWT", "VEA", "XLE"):
        print(json.dumps(x, ensure_ascii=False)[:1500])
for t in ["EWJ", "MCHI", "INDA", "VGK", "EWY", "EWT"]:
    fp = f"{D}/t_{t}.json"
    if not os.path.exists(fp): print(t, "NO t_ FILE"); continue
    d = json.load(open(fp))
    print("==", t, "keys", sorted(d.keys()))
    for k in ("history", "score", "scorecard"):
        print("  ", k, json.dumps(d.get(k), ensure_ascii=False)[:600])
