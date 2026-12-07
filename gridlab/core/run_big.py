
import sys, time, pickle
from .. import settings as S
import numpy as np, pandas as pd
from . import gridlib as gl, config as cf, engine as en, engine_big as eb, post as po
sp = cf.build_spec("SOXL"); st = sp["st"]
init = dict(bmin=st["X_i"], bmin_t=st["X_i_t"], U_trough=st["Uext"], U_trough_t=st["Uext_t"], U_peak=st["Upeak"], run_high=st["Y_i"], run_high_t=st["Y_i_t"], U_at_bmin=float(np.log(gl.build_underlyings()["SEMI"]["idx"].iloc[-7]/gl.build_underlyings()["SEMI"]["idx"].iloc[-1])))
print("init", init, "U at 11/25 close rel now:", np.exp(init["U_at_bmin"])-1)
t0 = time.time()
out = eb.simulate_big(sp["g"], sp["pool"], st["P0"], sp["a"], sp["b"], sp["dy"], sp["drift"], init, n=S.PATHS, H=2520, seed=101)
print("simulated in %.0fs" % (time.time()-t0))
out["init"] = init; out["st"] = {k: v for k, v in st.items() if not isinstance(v, pd.Timestamp)}; out["U_now_price"] = 137.60
pickle.dump(out, open(S.OUT + "/simbig_SOXL.pkl", "wb"), protocol=4)
def d(t): return po.date_of(t).strftime("%Y-%m-%d")
Q = [0.05, 0.1, 0.25, 0.5, 0.75, 0.9, 0.95]
for k, (um, dth) in enumerate(out["cfgs"]):
    ph = out["phase"][k]; bm = out["bmin"][k]; bt = out["bmin_t"][k]; conf = out["bconf_t"][k] > 0
    hold = bt <= 0
    print("=== big frame x%.2f / -%.0f%%: P(major bottom already in @24.61) = %.1f%% | bottom confirmed within 10y %.1f%% | top confirmed %.1f%%" % (um, dth*100, (hold & conf).mean()*100, conf.mean()*100, (out["tconf_t"][k] > 0).mean()*100))
    c = conf & ~hold
    print("   new major low (confirmed): price q %s | date q %s" % (np.round(np.quantile(bm[c], Q), 2), [d(x) for x in np.quantile(bt[c], Q)]))
    print("   all confirmed bottoms: price q %s | date q %s | SOXX at bottom (price) q %s" % (np.round(np.quantile(bm[conf], Q), 2), [d(x) for x in np.quantile(bt[conf], Q)], np.round(137.6*np.exp(np.quantile(out["bU"][k][conf], Q)), 1)))
    print("   bottom confirm date q %s" % [d(x) for x in np.quantile(out["bconf_t"][k][conf], Q)])
    tc = out["tconf_t"][k] > 0
    tm = out["tmax"][k][tc]; tt = out["tmax_t"][k][tc]
    print("   major top (confirmed): price q %s | date q %s | multiple of bottom q %s | months bottom->top q %s" % (np.round(np.quantile(tm, Q), 1), [d(x) for x in np.quantile(tt, Q)], np.round(np.quantile(tm/out["bmin"][k][tc], Q), 1), np.round(np.quantile((tt - out["bmin_t"][k][tc])/21.0, Q), 1)))
    print("   P(top >= 302) = %.1f%% ; SOXX at top (price) q %s ; SOXX top/bottom ratio q %s" % ((tm >= 302).mean()*100, np.round(137.6*np.exp(np.quantile(out["tU"][k][tc], Q)), 0), np.round(np.exp(np.quantile(out["tU"][k][tc] - out["bU"][k][tc], Q)), 2)))
# class frequencies by SOXX bear-market low (min close until primary major-bottom confirmation)
Ub = 137.6*np.exp(out["Umin_bear"])
for lab, lo, hi in (("A: >=110", 110, 1e9), ("B1: 95-110", 95, 110), ("B2: 75-95", 75, 95), ("C: <75", 0, 75)):
    m = (Ub >= lo) & (Ub < hi)
    conf = out["bconf_t"][0] > 0
    mm = m & conf
    print("class %-10s M1 freq %.1f%% | SOXL major bottom q25/50/75 = %s | date q25/50/75 = %s | SOXX-low date q50 %s | top q25/50/75 = %s | top date q50 %s" % (lab, m.mean()*100, np.round(np.quantile(out["bmin"][0][mm], [0.25, 0.5, 0.75]), 2), [d(x) for x in np.quantile(out["bmin_t"][0][mm], [0.25, 0.5, 0.75])], d(np.quantile(out["Umin_bear_t"][mm], 0.5)),
          np.round(np.quantile(out["tmax"][0][mm & (out["tconf_t"][0] > 0)], [0.25, 0.5, 0.75]), 1), d(np.quantile(out["tmax_t"][0][mm & (out["tconf_t"][0] > 0)], 0.5))))
