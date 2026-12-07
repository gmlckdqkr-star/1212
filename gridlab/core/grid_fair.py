
# grid_fair.py — (1) ultra-fine log price grid statistics (dwell/touch/vol by level), (2) fair-value ensemble (low/mid/high)
import sys, json
from .. import settings as S
import numpy as np, pandas as pd
from . import gridlib as gl, config as cf

STEP = np.log(1.0025)     # 0.25% log spacing

def grid_stats(e, asof=gl.ASOF):
    e = e.loc[:asof].dropna(subset=["Close","Low","High"])
    lo_all = e["Low"].min()*0.8; hi_all = e["High"].max()*1.25
    k0 = int(np.floor(np.log(lo_all)/STEP)); k1 = int(np.ceil(np.log(hi_all)/STEP))
    ks = np.arange(k0, k1+1); levels = np.exp(ks*STEP)
    out = pd.DataFrame({"level": levels})
    lc = np.log(e["Close"].values); ll = np.log(e["Low"].values); lh = np.log(e["High"].values)
    absr = np.abs(np.diff(lc, prepend=lc[0]))
    kbin = np.floor(lc/STEP).astype(int) - k0
    wins = {"all": 0, "5y": len(e)-1260, "3y": len(e)-756, "1y": len(e)-252}
    summ = {}
    for name, start in wins.items():
        s = max(start, 0)
        dwell = np.bincount(kbin[s:], minlength=len(ks)).astype(float)
        # touches: for each day add +1 to levels in [low, high]
        a = np.clip(np.ceil(ll[s:]/STEP).astype(int) - k0, 0, len(ks)-1); b = np.clip(np.floor(lh[s:]/STEP).astype(int) - k0, 0, len(ks)-1)
        diff = np.zeros(len(ks)+1); np.add.at(diff, a, 1); np.add.at(diff, b+1, -1)
        touch = np.cumsum(diff)[:len(ks)]
        out["dwell_"+name] = dwell; out["touch_"+name] = touch
        cw = np.cumsum(dwell)/dwell.sum()
        med = float(np.exp((ks[np.searchsorted(cw, 0.5)]+0.5)*STEP))
        va_lo = float(np.exp(ks[np.searchsorted(cw, 0.15)]*STEP)); va_hi = float(np.exp((ks[np.searchsorted(cw, 0.85)]+1)*STEP))
        # mode with smoothing (window ~5% in log space = 20 bins)
        sm = np.convolve(dwell, np.ones(21)/21, mode="same")
        mode = float(np.exp((ks[int(np.argmax(sm))]+0.5)*STEP))
        tsm = np.convolve(touch, np.ones(21)/21, mode="same")
        tmode = float(np.exp(ks[int(np.argmax(tsm))]*STEP))
        summ[name] = dict(dwell_median=med, dwell_mode=mode, value_area_70=(va_lo, va_hi), touch_mode=tmode, days=int(len(e)-s))
    # realized vol by level (all history): annualized mean abs return *sqrt(pi/2)
    vsum = np.bincount(kbin, weights=absr, minlength=len(ks)); cnt = np.bincount(kbin, minlength=len(ks))
    with np.errstate(invalid="ignore", divide="ignore"):
        out["vol_in_bin"] = np.where(cnt > 0, vsum/cnt*np.sqrt(np.pi/2)*np.sqrt(252), np.nan)
    return out, summ, len(ks)

def trend_fair(idx, years=None):
    s = idx if years is None else idx.iloc[-int(252*years):]
    t = np.arange(len(s))/252.0; y = np.log(s.values)
    b, a = np.polyfit(t, y, 1)
    res = y - (a + b*t); sd = float(res.std())
    return dict(growth=float(b), ratio_fair_to_now=float(np.exp(-res[-1])), z=float(res[-1]/sd), sd=sd)

def fair_values(ticker):
    c = cf.CFG[ticker]; U = gl.build_underlyings()[c["U"]]
    e = cf.etf_frame(ticker, c.get("tr_basis", False))
    P = float(e["Close"].iloc[-1])
    a, b, dy = cf.lev_params(ticker, c["lev"], c["U"])
    idx = U["idx"]
    comp = {}
    # (1) trend regressions on the underlying (TR)
    tf = trend_fair(idx); t15 = trend_fair(idx, 15)
    comp["추세회귀(전체기간)"] = P*tf["ratio_fair_to_now"]**b
    comp["추세회귀(최근15년)"] = P*t15["ratio_fair_to_now"]**b
    # (2) underlying dwell median (1y, 3y) and (3) 200-day mean of log underlying -> mapped by leverage exponent
    lu = np.log(idx.values)
    for nm, w in (("체류중앙값(1년)", 252), ("체류중앙값(3년)", 756)):
        comp[nm] = P*float(np.exp(np.median(lu[-w:]) - lu[-1]))**b
    comp["200일 로그평균"] = P*float(np.exp(lu[-200:].mean() - lu[-1]))**b
    hi52 = idx.iloc[-252:].max(); lo52 = idx.iloc[-252:].min()
    comp["52주 기하중간"] = P*float(np.sqrt(hi52*lo52)/idx.iloc[-1])**b
    vals = np.array(list(comp.values()))
    fair_mid = float(np.median(vals)); fair_lo = float(np.quantile(vals, 0.25)); fair_hi = float(np.quantile(vals, 0.75))
    # volatility band on the underlying: 200d log-mean +- 1 sd of 200d log deviations, mapped
    dev = lu[-200:] - lu[-200:].mean(); sd200 = float(dev.std())
    band = (P*float(np.exp(lu[-200:].mean() - sd200 - lu[-1]))**b, P*float(np.exp(lu[-200:].mean() + sd200 - lu[-1]))**b)
    # ETF own-price references
    own = dict(sma200=float(e["Close"].iloc[-200:].mean()), sma50=float(e["Close"].iloc[-50:].mean()), hi52=float(e["High"].iloc[-252:].max()), lo52=float(e["Low"].iloc[-252:].min()))
    return dict(price=P, lev_b=b, comp=comp, fair_lo=fair_lo, fair_mid=fair_mid, fair_hi=fair_hi, gap_pct=(P/fair_mid-1)*100, vol_band=band,
                trend_full=tf, trend_15y=t15, own=own, min_method=float(vals.min()), max_method=float(vals.max()))

if __name__ == "__main__":
    res = {}
    import os as _os
    for tk in cf.CFG:
        if not _os.path.exists(f"{S.DATA}/yf_{tk}.csv"): continue
        c = cf.CFG[tk]
        e = cf.etf_frame(tk, c.get("tr_basis", False))
        g, summ, nlev = grid_stats(e)
        g.to_csv(f"{S.OUT}/grid_{tk}.csv", index=False, float_format="%.6g")
        fv = fair_values(tk)
        res[tk] = dict(grid_levels=nlev, grid_summary=summ, fair=fv)
        print("=== %s: grid levels %d (0.25%% log step) | price %.2f" % (tk, nlev, fv["price"]))
        for nm, s in summ.items():
            print("   dwell[%s] median %.2f mode %.2f value-area70 %.2f~%.2f | touch-mode %.2f" % (nm, s["dwell_median"], s["dwell_mode"], s["value_area_70"][0], s["value_area_70"][1], s["touch_mode"]))
        print("   fair comps:", {k: round(v, 2) for k, v in fv["comp"].items()})
        print("   FAIR low/mid/high = %.2f / %.2f / %.2f | gap vs mid %+.1f%% | vol band(200d±1sd) %.2f~%.2f | trend z full %.2f (growth %.1f%%/yr, sd %.2f), z 15y %.2f (growth %.1f%%/yr) | own: SMA200 %.2f SMA50 %.2f 52w %.2f~%.2f" % (
            fv["fair_lo"], fv["fair_mid"], fv["fair_hi"], fv["gap_pct"], fv["vol_band"][0], fv["vol_band"][1], fv["trend_full"]["z"], fv["trend_full"]["growth"]*100, fv["trend_full"]["sd"], fv["trend_15y"]["z"], fv["trend_15y"]["growth"]*100,
            fv["own"]["sma200"], fv["own"]["sma50"], fv["own"]["lo52"], fv["own"]["hi52"]))
    json.dump(res, open(S.OUT + "/grid_fair.json", "w"), default=float, ensure_ascii=False, indent=1)
