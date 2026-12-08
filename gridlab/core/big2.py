
import sys, pickle
from .. import settings as S
import numpy as np, pandas as pd
from . import gridlib as gl, cycles as cy, post as po
pd.set_option("display.width", 260); pd.set_option("display.max_columns", 40)
out = pickle.load(open(S.OUT + "/simbig_SOXL.pkl", "rb"))
def d(t): return po.date_of(t).strftime("%Y-%m-%d")
k = 0
bm = out["bmin"][k]; bt = out["bmin_t"][k]; conf = out["bconf_t"][k] > 0; tc = out["tconf_t"][k] > 0
tm = out["tmax"][k]; tt = out["tmax_t"][k]
Ub = 137.6*np.exp(out["Umin_bear"]); Ubt = out["Umin_bear_t"]
hold = (bt <= 0)
classes = [("H 유지(24.61)", hold), ("N1 SOXX>=118", ~hold & (Ub >= 118)), ("N2 105-118", ~hold & (Ub >= 105) & (Ub < 118)), ("N3 92-105", ~hold & (Ub >= 92) & (Ub < 105)),
           ("N4 80-92", ~hold & (Ub >= 80) & (Ub < 92)), ("N5 65-80", ~hold & (Ub >= 65) & (Ub < 80)), ("N6 <65", ~hold & (Ub < 65))]
print("M1 big-frame (x5/-80%%) class table. confirmed bottoms overall %.1f%%" % (conf.mean()*100))
rows = []
for lab, m in classes:
    mc = m & conf; mt = mc & tc
    q = lambda x, qs=(0.1, 0.25, 0.5, 0.75, 0.9): np.quantile(x, qs)
    rec = dict(cls=lab, freq=m.mean()*100, conf_share=(mc.sum()/max(m.sum(), 1))*100)
    if mc.sum() > 50:
        qb = q(bm[mc]); qd = q(bt[mc]); 
        rec.update(bot_q10=qb[0], bot_q25=qb[1], bot_q50=qb[2], bot_q75=qb[3], bot_q90=qb[4], date_q10=d(qd[0]), date_q25=d(qd[1]), date_q50=d(qd[2]), date_q75=d(qd[3]), date_q90=d(qd[4]), soxx_low_date_q50=d(np.median(Ubt[mc])))
    if mt.sum() > 50:
        qt = q(tm[mt]); qtd = q(tt[mt]); qm = q(tm[mt]/bm[mt]); qdur = q((tt[mt]-bt[mt])/21.0)
        rec.update(top_q10=qt[0], top_q25=qt[1], top_q50=qt[2], top_q75=qt[3], top_q90=qt[4], topd_q25=d(qtd[1]), topd_q50=d(qtd[2]), topd_q75=d(qtd[3]), mult_q25=qm[1], mult_q50=qm[2], mult_q75=qm[3], dur_q25=qdur[1], dur_q50=qdur[2], dur_q75=qdur[3],
                   p_top_ge302=(tm[mt] >= 302).mean()*100, soxx_top_q50=137.6*np.exp(np.median(out["tU"][k][mt])))
    rows.append(rec)
T = pd.DataFrame(rows); print(T.round(2).to_string(index=False))
T.to_csv(S.OUT + "/big_class_table_M1.csv", index=False)
# historical big-frame legs (SOXL actual+synthetic): x5 / -80% zigzag on intraday price
e = cy.extended_etf("SOXL", "SEMI", 3)
lo = e["Low"].values; hi = e["High"].values; dates = e.index
def big_zigzag(lo, hi, up=5.0, down=0.8):
    piv = []; mode = None; mn = lo[0]; mn_i = 0; mx = hi[0]; mx_i = 0
    for i in range(len(lo)):
        if mode is None:
            if hi[i] > mx: mx, mx_i = hi[i], i
            if lo[i] < mn: mn, mn_i = lo[i], i
            if lo[i] <= (1-down)*mx and mx_i < i: mode = "down"; piv.append((mx_i, "top", mx)); mn, mn_i = lo[i], i
            elif hi[i] >= up*mn and mn_i < i: mode = "up"; piv.append((mn_i, "bottom", mn)); mx, mx_i = hi[i], i
        elif mode == "down":
            if lo[i] < mn: mn, mn_i = lo[i], i
            elif hi[i] >= up*mn: piv.append((mn_i, "bottom", mn)); mode = "up"; mx, mx_i = hi[i], i
        else:
            if hi[i] > mx: mx, mx_i = hi[i], i
            elif lo[i] <= (1-down)*mx: piv.append((mx_i, "top", mx)); mode = "down"; mn, mn_i = lo[i], i
    piv.append((mn_i, "bottom?", mn) if mode == "down" else (mx_i, "top?", mx))
    return piv
U = gl.build_underlyings()["SEMI"]["idx"]; px = U*137.60/U.iloc[-1]
for up, down in ((5.0, 0.8), (4.0, 0.75)):
    piv = big_zigzag(lo, hi, up, down)
    print("\nBig-frame zigzag x%.1f / -%.0f%% on SOXL (synthetic before 2010-03):" % (up, down*100))
    prev = None; legs = []
    for (i, typ, v) in piv:
        s = "%s %-8s %10.3f  SOXX-eq %.1f" % (dates[i].date(), typ, v, px.reindex(dates).ffill().iloc[i])
        if prev is not None:
            pi, pt, pv = prev
            if typ.startswith("top"):
                s += " | x%.1f in %d trading days (%.1f mo) ; SOXX ratio %.2f ; SOXX top vs prior SOXX top: " % (v/pv, i-pi, (i-pi)/21.0, px.reindex(dates).ffill().iloc[i]/px.reindex(dates).ffill().iloc[pi])
                legs.append(dict(bottom_date=dates[pi].date(), bottom=pv, top_date=dates[i].date(), top=v, mult=v/pv, days=i-pi, soxx_ratio=px.reindex(dates).ffill().iloc[i]/px.reindex(dates).ffill().iloc[pi], confirmed=not typ.endswith("?")))
            else:
                s += " | %.1f%% in %d trading days (%.1f mo)" % ((v/pv-1)*100, i-pi, (i-pi)/21.0)
        print("  " + s); prev = (i, typ, v)
    if up == 5.0:
        Lg = pd.DataFrame(legs); Lg.to_csv(S.OUT + "/big_legs_SOXL.csv", index=False)
        print(Lg.round(2).to_string(index=False))
