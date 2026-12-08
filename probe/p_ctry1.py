"""나라별 ETF의 더 긴 과거 자료가 실제로 받아지는지, ETF와 얼마나 비슷한지만 본다(검증 결과는 계산하지 않음)."""
import io, json, time
import numpy as np, pandas as pd, requests, yfinance as yf

IDX = ["^N225", "^KS11", "^BSESN", "^TWII", "^HSCE", "^HSI", "^NSEI", "^STOXX", "^STOXX50E"]
FUNDS = ["VEURX", "IEV", "EZU", "FXI", "GXC", "EPI", "PIN", "INDY"]
OWN = ["EWJ", "EWY", "EWT", "MCHI", "INDA", "VGK"]
PANEL = ["EWA", "EWO", "EWK", "EWC", "EWQ", "EWG", "EWH", "EWI", "EWM", "EWW", "EWN", "EWS", "EWP", "EWD", "EWL", "EWU", "EWZ"]
FX = ["DEXJPUS", "DEXKOUS", "DEXINUS", "DEXTAUS", "DEXHKUS"]
out = dict(pandas=pd.__version__, yfinance=yf.__version__, yahoo={}, fred={}, overlap={})
D = {}
for t in IDX + FUNDS + OWN + PANEL:
    df = None
    for k in range(3):
        try:
            df = yf.Ticker(t).history(period="max", auto_adjust=False, actions=True)
            if len(df): break
        except Exception as e:
            err = repr(e)[:80]
        time.sleep(2 * (k + 1))
    if df is None or not len(df): out["yahoo"][t] = dict(ok=False); continue
    df.index = pd.to_datetime([str(x)[:10] for x in df.index])
    df = df[~df.index.duplicated(keep="last")].sort_index()
    c = df["Close"]; nn = c.dropna(); r = nn.pct_change().dropna()
    big = r[r.abs() > 0.2]
    yrs = nn.groupby(nn.index.year).size()
    out["yahoo"][t] = dict(ok=True, first=str(nn.index[0].date()), last=str(nn.index[-1].date()), rows=int(len(df)), nan_close=int(c.isna().sum()), zero_close=int((c <= 0).sum()),
                           n_big=int(len(big)), big=[[str(i.date()), round(float(v), 3)] for i, v in big.items()][:8],
                           flat_ohlc_until=str(df.index[(df["High"] > df["Low"]).values.argmax()].date()) if (df["High"] > df["Low"]).any() else None,
                           thin_years=[[int(y), int(n)] for y, n in yrs.items() if n < 200][:8],
                           longest_gap_days=int(pd.Series(nn.index).diff().dt.days.max()), adj_differs=bool((df["Adj Close"] / df["Close"]).std() > 1e-6) if "Adj Close" in df else None)
    D[t] = df
    time.sleep(0.4)
F = {}
for s in FX:
    try:
        r = requests.get(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={s}", headers={"User-Agent": "python-requests/2.32 gridlab"}, timeout=(8, 30))
        x = pd.read_csv(io.StringIO(r.text)); x.columns = ["date", "value"]; x["value"] = pd.to_numeric(x["value"], errors="coerce"); x = x.dropna()
        F[s] = pd.Series(x["value"].values, index=pd.to_datetime(x["date"]))
        out["fred"][s] = dict(ok=True, first=str(F[s].index[0].date()), last=str(F[s].index[-1].date()), rows=int(len(x)))
    except Exception as e:
        out["fred"][s] = dict(ok=False, err=repr(e)[:80])

def tr(t): return D[t]["Adj Close"].dropna().pct_change().dropna()
def usd(t, fx):                      # 지수(현지 통화) ÷ 환율(달러당 현지 통화) = 달러 기준 가격 수익률
    c = D[t]["Close"].dropna(); c = c[c > 0]
    f = F[fx].reindex(c.index.union(F[fx].index)).ffill().reindex(c.index)
    return (c / f).dropna().pct_change().dropna()
def ov(a, b):
    o = pd.DataFrame({"a": a, "b": b}).dropna()
    if len(o) < 250: return dict(n=int(len(o)))
    wk = (1 + o).resample("W-FRI").prod() - 1; yrs = len(o) / 252
    ca, cb = float((1 + o["a"]).prod()), float((1 + o["b"]).prod())
    half = len(wk) // 2
    return dict(start=str(o.index[0].date()), n_days=int(len(o)), corr_w=round(float(wk["a"].corr(wk["b"])), 3), corr_w_1st=round(float(wk["a"][:half].corr(wk["b"][:half])), 3),
                corr_w_2nd=round(float(wk["a"][half:].corr(wk["b"][half:])), 3), te_ann=round(float((o["a"] - o["b"]).std() * np.sqrt(252) * 100), 1),
                cum_etf=round((ca - 1) * 100, 1), cum_proxy=round((cb - 1) * 100, 1), ann_gap=round((np.log(ca) - np.log(cb)) / yrs * 100, 2),
                vol_etf=round(float(o["a"].std() * np.sqrt(252) * 100), 1), vol_proxy=round(float(o["b"].std() * np.sqrt(252) * 100), 1))
PAIRS = [("EWJ", "^N225", "DEXJPUS"), ("EWY", "^KS11", "DEXKOUS"), ("EWT", "^TWII", "DEXTAUS"), ("INDA", "^BSESN", "DEXINUS"), ("INDA", "EPI", None), ("INDA", "PIN", None), ("INDA", "INDY", None),
         ("EPI", "^BSESN", "DEXINUS"), ("MCHI", "FXI", None), ("MCHI", "GXC", None), ("MCHI", "^HSCE", "DEXHKUS"), ("FXI", "^HSCE", "DEXHKUS"), ("MCHI", "^HSI", "DEXHKUS"), ("FXI", "^HSI", "DEXHKUS"),
         ("VGK", "VEURX", None), ("VGK", "IEV", None), ("VGK", "EZU", None), ("IEV", "VEURX", None)]
for a, b, fx in PAIRS:
    try:
        out["overlap"][f"{a}~{b}"] = ov(tr(a), usd(b, fx) if fx else tr(b))
    except Exception as e:
        out["overlap"][f"{a}~{b}"] = dict(err=repr(e)[:100])
json.dump(out, open("probe/res_ctry1.json", "w"), indent=1)
print(json.dumps(out, indent=1)[:6000])
