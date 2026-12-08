"""이을 자료가 바로 뒤 자료와 월간으로 얼마나 비슷한지(받아들이는 조건: 월간 상관 0.90 이상). 검증 결과는 계산하지 않음."""
import io, json, time
import numpy as np, pandas as pd, requests, yfinance as yf
YF = ["EWJ", "EWY", "EWT", "INDA", "MCHI", "VGK", "EPI", "FXI", "VEURX", "^N225", "^KS11", "^TWII", "^BSESN", "^HSCE"]
FX = ["DEXJPUS", "DEXKOUS", "DEXINUS", "DEXTAUS", "DEXHKUS"]
D, F, out = {}, {}, {}
for t in YF:
    for k in range(3):
        try:
            df = yf.Ticker(t).history(period="max", auto_adjust=False, actions=True)
            if len(df): break
        except Exception: pass
        time.sleep(2 * (k + 1))
    df.index = pd.to_datetime([str(x)[:10] for x in df.index]); D[t] = df[~df.index.duplicated(keep="last")].sort_index(); time.sleep(0.4)
for s in FX:
    r = requests.get(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={s}", headers={"User-Agent": "python-requests/2.32 gridlab"}, timeout=(8, 30))
    x = pd.read_csv(io.StringIO(r.text)); x.columns = ["date", "value"]; x["value"] = pd.to_numeric(x["value"], errors="coerce"); x = x.dropna()
    F[s] = pd.Series(x["value"].values, index=pd.to_datetime(x["date"]))
def level(t, fx=None):
    if fx is None: return D[t]["Adj Close"].dropna()
    c = D[t]["Close"].dropna(); c = c[c > 0]
    f = F[fx].reindex(c.index.union(F[fx].index)).ffill().reindex(c.index)
    return (c / f).dropna()
def month_end(s): return s.groupby([s.index.year, s.index.month]).last()
def ov(a, b):
    st = max(a.index[0], b.index[0]); a = a[st:]; b = b[st:]
    m = pd.DataFrame({"a": np.log(month_end(a)), "b": np.log(month_end(b))}).dropna()
    r = m.diff().dropna().iloc[:-1]                       # 마지막(끝나지 않은) 달은 뺌
    h = len(r) // 2; yrs = len(r) / 12
    return dict(start=str(st.date()), n_months=int(len(r)), corr_m=round(float(r["a"].corr(r["b"])), 3), corr_m_1st=round(float(r["a"][:h].corr(r["b"][:h])), 3),
                corr_m_2nd=round(float(r["a"][h:].corr(r["b"][h:])), 3), ann_gap=round(float((r["a"].sum() - r["b"].sum()) / yrs * 100), 2),
                te_m_ann=round(float((r["a"] - r["b"]).std() * np.sqrt(12) * 100), 1), vol_a=round(float(r["a"].std() * np.sqrt(12) * 100), 1), vol_b=round(float(r["b"].std() * np.sqrt(12) * 100), 1))
for a, b, fx in [("EWJ", "^N225", "DEXJPUS"), ("EWY", "^KS11", "DEXKOUS"), ("EWT", "^TWII", "DEXTAUS"), ("INDA", "EPI", None), ("EPI", "^BSESN", "DEXINUS"),
                 ("INDA", "^BSESN", "DEXINUS"), ("MCHI", "FXI", None), ("FXI", "^HSCE", "DEXHKUS"), ("VGK", "VEURX", None)]:
    try: out[f"{a}~{b}"] = ov(level(a), level(b, fx))
    except Exception as e: out[f"{a}~{b}"] = dict(err=repr(e)[:100])
json.dump(out, open("probe/res_ctry1b.json", "w"), indent=1); print(json.dumps(out, indent=1))
