
# cycles.py — historical cycle (zigzag) tables on the underlying with ETF extremes; extended ETF frames (synthetic before inception)
import numpy as np, pandas as pd
from . import gridlib as gl

def synth_etf(Udf, rf, L, er=0.0095, spread=gl.LEV_SPREAD):
    r = Udf["r"]; rfa = rf.reindex(Udf.index).ffill().bfill()
    a = -(er + (L-1)*(rfa + spread))/252.0 if L != 1 else 0.0*rfa
    gc = np.maximum(1 + a + L*r, 0.05)
    close = gc.cumprod()
    pc = close.shift(1).fillna(1.0)
    lo = Udf["lo"].where(Udf["valid"], np.minimum(Udf["logr"], 0))
    hi = Udf["hi"].where(Udf["valid"], np.maximum(Udf["logr"], 0))
    low = pc*np.maximum(1 + a + L*np.expm1(lo), 0.04)
    high = pc*np.maximum(1 + a + L*np.expm1(hi), 0.05)
    low = np.minimum(low, close); high = np.maximum(high, close)
    return pd.DataFrame({"Close": close, "Low": low, "High": high, "a": a})

def extended_etf(ticker, Uname, L, tr_basis=False):
    """actual ETF OHLC (split-adjusted price) extended backwards with synthetic series from the underlying"""
    U = gl.build_underlyings()[Uname]; rf = gl.rf_series()
    e = gl.raw(ticker)[["Close","Low","High","Adj Close"]].copy()
    if tr_basis:
        f = e["Adj Close"]/e["Close"]
        for c in ["Close","Low","High"]: e[c] = e[c]*f
    e = e[["Close","Low","High"]]
    s = synth_etf(U, rf, L)[["Close","Low","High"]]
    t0 = e.index[0]
    if t0 > s.index[0]:
        k = e["Close"].iloc[0]/s["Close"].loc[:t0].iloc[-1]      # 상장 첫날이 이은 자료(현지 지수)의 휴일이면 그 직전 거래일 값
        pre = s.loc[:t0 - pd.Timedelta(days=1)]*k
        out = pd.concat([pre, e])
    else: out = e
    out["synthetic"] = out.index < t0
    return out.loc[:gl.ASOF]

def cycle_table(idx, etf, theta):
    vals = idx.values; dates = idx.index; n = len(vals)
    piv, mode = gl.zigzag(vals, theta)
    e = etf.reindex(dates).ffill()
    lo = e["Low"].values; hi = e["High"].values; cl = e["Close"].values
    rows = []
    for j in range(len(piv)):
        i_ext, typ, i_conf = piv[j]
        if not typ.startswith("trough"): continue
        prev = piv[j-1] if j >= 1 else None
        if prev is None: continue
        p_i = prev[0]
        end_b = i_conf if i_conf is not None else n-1
        seg = lo[p_i+1:end_b+1]
        if len(seg) == 0: continue
        b_i = p_i + 1 + int(np.argmin(seg)); b_low = lo[b_i]
        bc_i = p_i + 1 + int(np.argmin(cl[p_i+1:end_b+1])); b_close = cl[bc_i]
        # previous ETF top (max high between previous bottom and this bottom) -> use max High in [prev trough ext .. b_i]
        pp = piv[j-2] if j >= 2 else None
        start_top = pp[0] if pp is not None else 0
        t_prev_i = start_top + int(np.argmax(hi[start_top:b_i+1])); t_prev = hi[t_prev_i]
        rec = dict(U_peak_date=dates[p_i].date(), U_trough_date=dates[i_ext].date(), U_depth=round((vals[i_ext]/vals[p_i]-1)*100,1), bear_days=i_ext-p_i,
                   etf_prev_top_date=dates[t_prev_i].date(), etf_prev_top=t_prev, etf_bottom_date=dates[b_i].date(), etf_bottom=b_low, etf_bottom_close=b_close,
                   etf_decline=round((b_low/t_prev-1)*100,1), etf_bear_days=b_i-t_prev_i, trough_confirmed=i_conf is not None, synthetic=bool(e["synthetic"].iloc[b_i]) if "synthetic" in e else False)
        nxt = piv[j+1] if j+1 < len(piv) else None
        if nxt is not None and i_conf is not None:
            q_i, qtyp, q_conf = nxt
            end_t = q_conf if q_conf is not None else n-1
            t_i = b_i + int(np.argmax(hi[b_i:end_t+1])); t_high = hi[t_i]
            rec.update(U_next_peak_date=dates[q_i].date(), U_gain=round((vals[q_i]/vals[i_ext]-1)*100,1), bull_days=q_i-i_ext, etf_top_date=dates[t_i].date(), etf_top=t_high,
                       etf_mult=round(t_high/b_low,2), etf_bull_days=t_i-b_i, peak_confirmed=q_conf is not None)
        rows.append(rec)
    return pd.DataFrame(rows)
