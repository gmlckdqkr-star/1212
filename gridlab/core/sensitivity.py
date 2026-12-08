
# sensitivity.py — SOXL sensitivity of headline numbers to definitional/model assumptions
import sys, json, time
from .. import settings as S
import numpy as np, pandas as pd, copy
from . import gridlib as gl, config as cf, engine as en, post as po, cycles as cy, cycle_state as cs_

def run_variant(ticker, name, theta=None, w_bust=None, w_boom=None, p_arith=None, m_a=None, q_scale=None, n=100000, H=2520, seed=31):
    sp = cf.build_spec(ticker, w_bust=w_bust, theta=theta, w_boom=w_boom, p_arith=p_arith)
    g = dict(sp["g"]); dr = dict(sp["drift"])
    if m_a is not None: dr["m_a"] = m_a
    if q_scale is not None:
        # faster normalisation of the long-run variance component: move q part-way toward its long-run level (log scale)
        q0 = g["q_next"]; lr = g["lr_var"]; qn = float(np.exp(np.log(lr) + q_scale*(np.log(q0) - np.log(lr))))
        g["sig2_next"] = g["sig2_next"] - q0 + qn; g["q_next"] = qn
    out = en.simulate(g, sp["pool"], sp["st"], sp["a"], sp["b"], sp["dy"], dr, n=n, H=H, seed=seed)
    piv = out["piv"]; st = sp["st"]; P0 = st["P0"]
    bp = piv["i"][0]; bt = piv["i_t"][0]; hold = bt <= 0
    rng = np.random.default_rng(5)
    c = cf.CFG[ticker]; L = cf.LEVN.get(ticker, 1)
    U = gl.build_underlyings()
    legs = cy.cycle_table(U[c["U"]]["idx"], cy.extended_etf(ticker, c["U"], L, tr_basis=c.get("tr_basis", False)), st["theta"])
    tp4, tt4, nleg = po.m4_sample(bp, bt, legs, rng)
    ok = np.isfinite(piv["i"][1])
    TP = np.concatenate([piv["i"][1][ok], tp4]); TT = np.concatenate([piv["i_t"][1][ok], tt4]); TW = np.concatenate([np.full(ok.sum(), 0.5/ok.sum()), np.full(n, 0.5/n)])
    ci = out["cps"].index(252); ci3 = out["cps"].index(756)
    ATH = cs_.get()["top"] if ticker == "SOXL" else float(sp["etf"]["High"].max())     # 직전 대고점(사이클 상태)
    rec = dict(variant=name, p_hold_intraday=hold.mean(), p_hold_close=(piv["c_t"][0] <= 0).mean(), newlow_med=np.median(bp[~hold]), newlow_q25=np.quantile(bp[~hold], 0.25), newlow_q75=np.quantile(bp[~hold], 0.75),
               newlow_date_med=po.date_of(np.median(bt[~hold])).strftime("%Y-%m-%d"),
               top_med=float(po.wquant(TP, TW, 0.5)), top_q25=float(po.wquant(TP, TW, 0.25)), top_q75=float(po.wquant(TP, TW, 0.75)), top_date_med=po.date_of(po.wquant(TT, TW, 0.5)).strftime("%Y-%m-%d"),
               top_M1_med=float(np.median(piv["i"][1][ok])), top_M1_date=po.date_of(np.median(piv["i_t"][1][ok])).strftime("%Y-%m-%d"), n_legs=nleg,
               p_top_ge_ATH=float(TW[TP >= ATH].sum()), close_1y_med=float(np.median(out["cp"]["P"][ci])), p_up_1y=float((out["cp"]["P"][ci] > P0).mean()),
               max3y_med=float(np.median(out["cp"]["mx"][ci3])), p_touch_100_3y=float((out["cp"]["mx"][ci3] >= 100).mean()), p_touch_302_3y=float((out["cp"]["mx"][ci3] >= ATH).mean()),
               p_below_10_1y=float((out["cp"]["mn"][ci] <= 10).mean()))
    return rec

if __name__ == "__main__":
    tk = "SOXL"
    variants = [("기준(θ25%, 붕괴15/급반등15, 혼합드리프트)", {}),
                ("θ=30%", dict(theta=0.30)), ("θ=35%", dict(theta=0.35)),
                ("분기 없음(0/0)", dict(w_bust=0.0, w_boom=0.0)), ("비관(붕괴30/급반등15)", dict(w_bust=0.30, w_boom=0.15)), ("낙관(붕괴15/급반등30)", dict(w_bust=0.15, w_boom=0.30)),
                ("로그드리프트 고정", dict(p_arith=0.0)), ("산술드리프트 고정", dict(p_arith=1.0)),
                ("드리프트=과거평균(21.4%)", dict(m_a=0.214)), ("드리프트=CAPM형(11.5%)", dict(m_a=0.115)),
                ("변동성 빠른 정상화(q 절반)", dict(q_scale=0.5)), ("변동성 즉시 정상화(q=장기)", dict(q_scale=0.0))]
    rows = []
    for name, kw in variants:
        t0 = time.time(); rec = run_variant(tk, name, **kw); rows.append(rec)
        print("%-34s hold(i) %.1f%% hold(c) %.1f%% | newlow med $%.2f (%.2f~%.2f) @%s | top mix med $%.1f (%.1f~%.1f) @%s [M1 $%.1f @%s] P(>=ATH) %.0f%% | 1y med $%.1f P(up) %.0f%% | max3y med $%.0f P(>=100) %.0f%% P(>=ATH) %.0f%% | P(<=10 in 1y) %.0f%%  (%.0fs)" % (
            name, rec["p_hold_intraday"]*100, rec["p_hold_close"]*100, rec["newlow_med"], rec["newlow_q25"], rec["newlow_q75"], rec["newlow_date_med"], rec["top_med"], rec["top_q25"], rec["top_q75"], rec["top_date_med"],
            rec["top_M1_med"], rec["top_M1_date"], rec["p_top_ge_ATH"]*100, rec["close_1y_med"], rec["p_up_1y"]*100, rec["max3y_med"], rec["p_touch_100_3y"]*100, rec["p_touch_302_3y"]*100, rec["p_below_10_1y"]*100, time.time()-t0), flush=True)
    pd.DataFrame(rows).to_csv(S.OUT + "/sensitivity_SOXL.csv", index=False)
