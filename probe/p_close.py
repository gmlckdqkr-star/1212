"""2026-12-18 업데이트 속도 점검: 마감 뒤 몇 시간이 지나도 야후 period=max 일봉에 그날 종가가 비는데,
짧은 범위(5d)·차트 API meta·나스닥에는 언제 들어오는지 비교한다. 결과: probe/res_close.json"""
import json, time, datetime as dt, requests, pandas as pd, yfinance as yf
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Safari/537.36",
      "Accept": "application/json, text/plain, */*", "Accept-Language": "en-US,en;q=0.9"}
T = ["SPY", "SOXL", "SCHD", "EWY", "GLDM", "DBMF", "^GSPC", "TLT"]
out = dict(at=dt.datetime.utcnow().isoformat(timespec="minutes"), rows={})
def tail(df, n=3):
    return [[str(i)[:16], None if pd.isna(r["Close"]) else round(float(r["Close"]), 4), None if "Adj Close" not in r or pd.isna(r["Adj Close"]) else round(float(r["Adj Close"]), 4)] for i, r in df.tail(n).iterrows()]
for t in T:
    o = {}
    try:
        s = time.time(); df = yf.Ticker(t).history(period="max", auto_adjust=False, actions=True); o["max"] = tail(df); o["max_s"] = round(time.time() - s, 1)
    except Exception as e: o["max_err"] = repr(e)[:120]
    for p in ("5d", "1mo"):
        try: o[p] = tail(yf.Ticker(t).history(period=p, auto_adjust=False, actions=True))
        except Exception as e: o[p + "_err"] = repr(e)[:120]
    try:
        j = requests.get(f"https://query2.finance.yahoo.com/v8/finance/chart/{t}?range=5d&interval=1d", headers=UA, timeout=20).json()["chart"]["result"][0]
        m = j["meta"]; q = j["indicators"]["quote"][0]
        o["chart_meta"] = dict(price=m.get("regularMarketPrice"), time=str(dt.datetime.utcfromtimestamp(m.get("regularMarketTime", 0))), prev=m.get("chartPreviousClose"),
                               tz=m.get("exchangeTimezoneName"), period=m.get("currentTradingPeriod", {}).get("regular"))
        o["chart_bars"] = [[str(dt.datetime.utcfromtimestamp(a))[:16], c] for a, c in zip(j["timestamp"], q["close"])][-3:]
    except Exception as e: o["chart_err"] = repr(e)[:120]
    if not t.startswith("^"):
        try:
            s = time.time()
            j = requests.get(f"https://api.nasdaq.com/api/quote/{t}/historical?assetclass=etf&fromdate=2026-12-10&limit=10&todate=2026-12-31", headers=UA, timeout=(8, 20)).json()
            o["nasdaq_hist"] = (j["data"]["tradesTable"]["rows"] or [])[:2]; o["nasdaq_s"] = round(time.time() - s, 1)
        except Exception as e: o["nasdaq_err"] = repr(e)[:120]
    out["rows"][t] = o
# FRED: 한 계열 받는 데 걸리는 시간(12-16엔 64계열에 622초)
fr = {}
for s in ["DGS10", "T10Y2Y", "BAMLH0A0HYM2", "UNRATE", "M2SL"]:
    a = time.time()
    try: r = requests.get(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={s}", headers={"User-Agent": "python-requests/2.32 gridlab"}, timeout=(8, 60)); fr[s] = [r.status_code, round(time.time() - a, 1), len(r.text)]
    except Exception as e: fr[s] = [repr(e)[:80], round(time.time() - a, 1)]
out["fred"] = fr
json.dump(out, open("probe/res_close.json", "w"), indent=1, default=str)
print(json.dumps(out, indent=1, default=str)[:6000])
