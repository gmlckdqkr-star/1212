
import sys, time
from .. import settings as S
import numpy as np, pandas as pd
from . import gridlib as gl
pd.set_option("display.width", 280); pd.set_option("display.max_columns", 40); pd.set_option("display.max_rows", 500)
U = gl.build_underlyings()
rf = gl.rf_series()

def synth_lev(Udf, L=3.0, er=0.0095, spread=gl.LEV_SPREAD):
    r = Udf["r"]; rfa = rf.reindex(Udf.index).ffill().bfill()
    a = -(er + (L-1)*(rfa + spread))/252.0
    gc = np.maximum(1 + a + L*r, 0.05)
    close = gc.cumprod()
    pc = close.shift(1).fillna(1.0)
    low = pc*np.maximum(1 + a + L*np.expm1(Udf["lo"].fillna(Udf["logr"])), 0.04)
    high = pc*np.maximum(1 + a + L*np.expm1(Udf["hi"].fillna(Udf["logr"])), 0.05)
    low = np.minimum(low, close); high = np.maximum(high, close)
    return pd.DataFrame({"Close": close, "Low": low, "High": high})

def instances(idx, theta, x0):
    vals = idx.values; n = len(vals)
    piv, mode = gl.zigzag(vals, theta)
    k = -np.log(1-theta)
    rows = []
    for j in range(len(piv)-1):
        (i0, t0, c0), (i1, t1, c1) = piv[j], piv[j+1]
        if t0 != "peak": continue
        end = c1 if c1 is not None else n-1
        peak = vals[i0]; L = peak; L_i = i0; fired = False
        for i in range(i0+1, end+1):
            v = vals[i]
            if v < L:
                L = v; L_i = i; fired = False
            else:
                if (1 - L/peak) >= theta and not fired and np.log(v/L)/k >= x0:
                    fired = True
                    rows.append(dict(peak_i=i0, low_i=L_i, t0_i=i, depth=1-L/peak, x=np.log(v/L)/k, held=(L_i == i1 and c1 is not None), final_i=i1, conf_i=c1, leg_complete=c1 is not None))
    return pd.DataFrame(rows), piv

def analyze(Uname, theta, x0):
    Ud = U[Uname]; idx = Ud["idx"]; vals = idx.values; dates = idx.index; n = len(vals)
    S = synth_lev(Ud); sc = S["Close"].values; sl = S["Low"].values; sh = S["High"].values
    inst, piv = instances(idx, theta, x0)
    lr = Ud["logr"].values
    out = []
    for _, r in inst.iterrows():
        i = int(r["t0_i"])
        rec = dict(t0=dates[i].date(), low_date=dates[int(r["low_i"])].date(), depth=round(r["depth"]*100,1), bounce=round((vals[i]/vals[int(r["low_i"])]-1)*100,1), held=r["held"], days_since_low=i-int(r["low_i"]))
        for h in (63, 126, 252, 504):
            if i+h < n:
                rec["U_%d" % h] = round((vals[i+h]/vals[i]-1)*100,1); rec["L3_%d" % h] = round((sc[i+h]/sc[i]-1)*100,1)
            else: rec["U_%d" % h] = np.nan; rec["L3_%d" % h] = np.nan
        for h in (63, 126, 252):
            rec["rv_%d" % h] = round(np.std(lr[i+1:i+1+h])*np.sqrt(252)*100,0) if i+h < n else np.nan
        rec["rv_prev20"] = round(np.std(lr[i-19:i+1])*np.sqrt(252)*100,0)
        # final trough of this leg (underlying) relative to t0 price, and synthetic 3x min (low) from t0 to trough confirmation
        fi = int(r["final_i"]); ci = int(r["conf_i"]) if r["leg_complete"] else n-1
        rec["U_final_vs_t0"] = round((vals[fi]/vals[i]-1)*100,1)
        rec["days_to_final"] = fi - i
        seg_lo = sl[i+1:ci+1]
        prev_min = sl[int(r["peak_i"])+1:i+1].min()
        m = min(prev_min, seg_lo.min()) if len(seg_lo) else prev_min
        rec["L3_bottom_vs_t0"] = round((m/sc[i]-1)*100,1)
        rec["L3_prevlow_vs_t0"] = round((prev_min/sc[i]-1)*100,1)
        # next top: the zigzag peak after final trough
        nxt = [p for p in piv if p[0] > fi and p[1].startswith("peak")]
        if nxt and r["leg_complete"]:
            pi = nxt[0][0]; pc_i = nxt[0][2] if nxt[0][2] is not None else n-1
            rec["U_top_vs_t0"] = round((vals[pi]/vals[i]-1)*100,0); rec["days_to_top"] = pi - i
            bi = int(np.argmin(sl[int(r["peak_i"])+1:ci+1])) + int(r["peak_i"]) + 1
            tmax = sh[bi:pc_i+1].max()
            rec["L3_top_vs_t0"] = round((tmax/sc[i]-1)*100,0); rec["L3_top_mult_bottom"] = round(tmax/m,1)
            rec["top_confirmed"] = nxt[0][2] is not None
        out.append(rec)
    df = pd.DataFrame(out)
    return df

for (Uname, theta, x0) in [("SEMI", 0.25, 0.38), ("NDX", 0.20, 0.32)]:
    df = analyze(Uname, theta, x0)
    print("=====", Uname, "theta", theta, "x0", x0, "instances", len(df))
    print(df.to_string())
    d2 = df.dropna(subset=["U_252"])
    print("\nSummary (n=%d): held %.0f%% | U fwd median: 63d %.1f%% 126d %.1f%% 252d %.1f%% 504d %.1f%% | P(U>0): 126d %.0f%% 252d %.0f%% | 3x fwd median: 63d %.1f%% 126d %.1f%% 252d %.1f%% 504d %.1f%% | P(3x>0): 63d %.0f%% 126d %.0f%% 252d %.0f%% 504d %.0f%%" % (
        len(d2), df["held"].mean()*100, d2["U_63"].median(), d2["U_126"].median(), d2["U_252"].median(), d2["U_504"].median(), (d2["U_126"]>0).mean()*100, (d2["U_252"]>0).mean()*100,
        d2["L3_63"].median(), d2["L3_126"].median(), d2["L3_252"].median(), d2["L3_504"].median(), (d2["L3_63"]>0).mean()*100, (d2["L3_126"]>0).mean()*100, (d2["L3_252"]>0).mean()*100, (d2["L3_504"]>0).mean()*100))
    print("realized vol median: prev20 %.0f%% | next 63d %.0f%% 126d %.0f%% 252d %.0f%%" % (d2["rv_prev20"].median(), d2["rv_63"].median(), d2["rv_126"].median(), d2["rv_252"].median()))
    print("3x bottom vs t0 price: pct[10,25,50,75,90] =", np.round(np.percentile(df["L3_bottom_vs_t0"], [10,25,50,75,90]),1), " | not-held only:", np.round(np.percentile(df.loc[~df["held"], "L3_bottom_vs_t0"], [10,25,50,75,90]),1), "| days_to_final (not held) pct[25,50,75]:", np.percentile(df.loc[~df["held"], "days_to_final"], [25,50,75]))
    d3 = df.dropna(subset=["L3_top_mult_bottom"])
    print("3x top multiple of bottom pct[10,25,50,75,90] =", np.round(np.percentile(d3["L3_top_mult_bottom"], [10,25,50,75,90]),1), "| days_to_top pct[10,25,50,75,90] =", np.percentile(d3["days_to_top"], [10,25,50,75,90]), "| 3x top vs t0 pct =", np.round(np.percentile(d3["L3_top_vs_t0"], [10,25,50,75,90]),0))
    df.to_csv(f"{S.OUT}/analog_instances_{Uname}.csv", index=False)
