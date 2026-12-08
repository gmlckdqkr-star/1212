
import sys, time, pickle
from .. import settings as S
import numpy as np, pandas as pd
from . import gridlib as gl, config as cf, engine as en, engine_big as eb, post as po, cycle_state as cs_
sp = cf.build_spec("SOXL"); st = sp["st"]
CS = cs_.note_sim(cs_.get(), st)            # 사이클 상태(기준일 자료) + 시뮬레이션 저점이 같은지 점검
if not CS["valid"]: print("!! 사이클 상태 점검 실패(재계산 필요):", "; ".join(CS["reasons"]))
Uidx = gl.build_underlyings()["SEMI"]["idx"]
init = dict(bmin=st["X_i"], bmin_t=st["X_i_t"], U_trough=st["Uext"], U_trough_t=st["Uext_t"], U_peak=st["Upeak"], run_high=st["Y_i"], run_high_t=st["Y_i_t"],
            U_at_bmin=float(np.log(Uidx.loc[:st["X_i_date"]].iloc[-1]/Uidx.iloc[-1])))      # 저점 날 기초지수 종가(현재 대비, 로그)
print("init", init, "U at low-day close rel now:", np.exp(init["U_at_bmin"])-1)
t0 = time.time()
out = eb.simulate_big(sp["g"], sp["pool"], st["P0"], sp["a"], sp["b"], sp["dy"], sp["drift"], init, n=S.PATHS, H=2520, seed=101)
print("simulated in %.0fs" % (time.time()-t0))
U_NOW = CS["soxx_close"]; L0 = CS["low"]; TOP = CS["top"]
out["init"] = init; out["st"] = {k: v for k, v in st.items() if not isinstance(v, pd.Timestamp)}; out["U_now_price"] = U_NOW; out["cycle_state"] = CS
pickle.dump(out, open(S.OUT + "/simbig_SOXL.pkl", "wb"), protocol=4)
def d(t): return po.date_of(t).strftime("%Y-%m-%d")
Q = [0.05, 0.1, 0.25, 0.5, 0.75, 0.9, 0.95]
for k, (um, dth) in enumerate(out["cfgs"]):
    ph = out["phase"][k]; bm = out["bmin"][k]; bt = out["bmin_t"][k]; conf = out["bconf_t"][k] > 0
    hold = bt <= 0
    print("=== big frame x%.2f / -%.0f%%: P(major bottom already in @%.2f) = %.1f%% | bottom confirmed within 10y %.1f%% | top confirmed %.1f%%" % (um, dth*100, L0, (hold & conf).mean()*100, conf.mean()*100, (out["tconf_t"][k] > 0).mean()*100))
    c = conf & ~hold
    print("   new major low (confirmed): price q %s | date q %s" % (np.round(np.quantile(bm[c], Q), 2), [d(x) for x in np.quantile(bt[c], Q)]))
    print("   all confirmed bottoms: price q %s | date q %s | SOXX at bottom (price) q %s" % (np.round(np.quantile(bm[conf], Q), 2), [d(x) for x in np.quantile(bt[conf], Q)], np.round(U_NOW*np.exp(np.quantile(out["bU"][k][conf], Q)), 1)))
    print("   bottom confirm date q %s" % [d(x) for x in np.quantile(out["bconf_t"][k][conf], Q)])
    tc = out["tconf_t"][k] > 0
    tm = out["tmax"][k][tc]; tt = out["tmax_t"][k][tc]
    print("   major top (confirmed): price q %s | date q %s | multiple of bottom q %s | months bottom->top q %s" % (np.round(np.quantile(tm, Q), 1), [d(x) for x in np.quantile(tt, Q)], np.round(np.quantile(tm/out["bmin"][k][tc], Q), 1), np.round(np.quantile((tt - out["bmin_t"][k][tc])/21.0, Q), 1)))
    print("   P(top >= prior top %.0f) = %.1f%% ; SOXX at top (price) q %s ; SOXX top/bottom ratio q %s" % (TOP, (tm >= TOP).mean()*100, np.round(U_NOW*np.exp(np.quantile(out["tU"][k][tc], Q)), 0), np.round(np.exp(np.quantile(out["tU"][k][tc] - out["bU"][k][tc], Q)), 2)))
# class frequencies by SOXX bear-market low (min close until primary major-bottom confirmation)
Ub = U_NOW*np.exp(out["Umin_bear"]); E = CS["soxx_edges"]
for lab, lo, hi in (("S1: >=%.0f" % E[0], E[0], 1e9), ("S2: %.0f-%.0f" % (E[2], E[0]), E[2], E[0]), ("S3: %.0f-%.0f" % (E[4], E[2]), E[4], E[2]), ("S4: <%.0f" % E[4], 0, E[4])):
    m = (Ub >= lo) & (Ub < hi)
    conf = out["bconf_t"][0] > 0
    mm = m & conf
    print("class %-10s M1 freq %.1f%% | SOXL major bottom q25/50/75 = %s | date q25/50/75 = %s | SOXX-low date q50 %s | top q25/50/75 = %s | top date q50 %s" % (lab, m.mean()*100, np.round(np.quantile(out["bmin"][0][mm], [0.25, 0.5, 0.75]), 2), [d(x) for x in np.quantile(out["bmin_t"][0][mm], [0.25, 0.5, 0.75])], d(np.quantile(out["Umin_bear_t"][mm], 0.5)),
          np.round(np.quantile(out["tmax"][0][mm & (out["tconf_t"][0] > 0)], [0.25, 0.5, 0.75]), 1), d(np.quantile(out["tmax_t"][0][mm & (out["tconf_t"][0] > 0)], 0.5))))
