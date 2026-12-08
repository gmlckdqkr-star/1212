
import sys
from .. import settings as S
import numpy as np, pandas as pd
from . import gridlib as gl, backtest as bt, engine as en
U = gl.build_underlyings(); rf = gl.rf_series()
for Uname, theta, x0 in (("SEMI", 0.25, 0.38), ("NDX", 0.20, 0.32)):
    Ud = U[Uname]; idx = Ud["idx"]; S = bt.synth_lev(Ud, rf, L=3.0)
    inst = bt.instances(idx, theta, x0); inst = inst[inst["t0_i"] >= 900]
    rows = []
    for _, r in inst.iterrows():
        i = int(r["t0_i"])
        st = en.initial_state(idx.iloc[:i+1], S.iloc[:i+1], theta)
        pl = st["X_i"]; P0 = st["P0"]
        rec = dict(t0=idx.index[i].date(), held=bool(r["held"]), prev_low_vs_P0=pl/P0-1)
        for h in (21, 63, 126, 252, 504, 756):
            if i+h < len(idx):
                mn = S["Low"].values[i+1:i+h+1].min(); mx = S["High"].values[i+1:i+h+1].max()
                rec["under_%d" % h] = mn < pl; rec["min_%d" % h] = mn/P0-1; rec["max_%d" % h] = mx/P0-1
        rows.append(rec)
    d = pd.DataFrame(rows)
    print("=== %s 3x analog instances n=%d" % (Uname, len(d)))
    for h in (21, 63, 126, 252, 504, 756):
        c = "under_%d" % h; v = d[c].dropna()
        hh = d.loc[d["held"], c].dropna()
        print("  within %4d d: P(undercut prior intraday low) = %.0f%% (n=%d) | among 'held' instances %.0f%% (n=%d) | realized min vs P0: median %.0f%% (IQR %.0f..%.0f) | realized max vs P0 median %+.0f%% (IQR %+.0f..%+.0f)" % (
            h, v.mean()*100, len(v), hh.mean()*100, len(hh), d["min_%d" % h].median()*100, d["min_%d" % h].quantile(0.25)*100, d["min_%d" % h].quantile(0.75)*100, d["max_%d" % h].median()*100, d["max_%d" % h].quantile(0.25)*100, d["max_%d" % h].quantile(0.75)*100))
    d.to_csv(f"{S.OUT}/analog_undercut_{Uname}.csv", index=False)
