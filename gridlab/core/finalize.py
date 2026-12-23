
# finalize.py — per-ticker final results: blended bottom probabilities, M1+M4 top mixture, ranked scenario cells, horizon stats, grid touch probabilities
import sys, pickle, json, glob
from .. import settings as S
import numpy as np, pandas as pd
from . import gridlib as gl, config as cf, cycles as cy, post as po

LEV = {k: "L%d" % v for k, v in cf.LEVN.items()}
BTU = {"SEMI": "SEMI", "USDU": "SEMI", "NDX": "NDX", "SPX": None, "SCHDU": None, "GDEU": None}
# weight of the historical-cycle model (M4) in the top mixture: used where the walk-forward test supports it (semis, Nasdaq-100); M1 only for the S&P-type family
M4W = {k: (0.5 if cf.CFG[k]["U"] in ("SEMI", "USDU", "NDX") else 0.0) for k in cf.ORDER}

def empirical_hold():
    """realized frequency that the ETF intraday low held, from walk-forward analog instances (per underlying family and leverage)"""
    res = {}
    for Uname in ("SEMI", "NDX", "SPX"):
        fs = sorted(glob.glob(f"{S.OUT}/bt_{Uname}_F_part*.csv"))
        if not fs: continue
        df = pd.concat([pd.read_csv(f) for f in fs])
        for lev in ("L3", "L1"):
            d = df[(df["lev"] == lev) & (df["r_bot_conf"])]
            res[(Uname, lev)] = dict(n=int(len(d)), real=float(d["r_hold_i"].mean()), pred=float(d["p_hold_i"].mean()), realU=float(d["r_hold_U"].mean()), predU=float(d["p_hold_U"].mean()))
        res[(Uname, "L2")] = dict(n=res[(Uname, "L3")]["n"], real=0.5*(res[(Uname, "L3")]["real"] + res[(Uname, "L1")]["real"]), pred=0.5*(res[(Uname, "L3")]["pred"] + res[(Uname, "L1")]["pred"]))
    return res

def _calib():
    import os
    if os.environ.get("GRIDLAB_CALIB", "1") == "0": return None
    f = f"{S.OUT}/calibration.json"
    return json.load(open(f)) if os.path.exists(f) else None

def fmt_date(t): return po.date_of(t).strftime("%Y-%m-%d")

def process(ticker, tag="", emp=None, seed=77, verbose=True):
    out = po.load_sim(ticker, tag); sp = out["spec"]; st = sp["st"]; c = sp["cfg"]; n = out["n"]; piv = out["piv"]
    if st["mode0"] == 1:                                      # 상승 파동 진행 중(기준일이 파동 최고 종가) → 거울 대칭 결과
        from . import finalize_up
        return finalize_up.process(ticker, out, tag=tag, verbose=verbose)
    rng = np.random.default_rng(seed)
    P0 = st["P0"]
    bp = piv["i"][0].astype(float); bt = piv["i_t"][0].astype(np.int64); bpc = piv["c"][0].astype(float); btc = piv["c_t"][0].astype(np.int64)
    hold = bt <= 0; holdc = btc <= 0
    pM1 = float(hold.mean()); fam = BTU.get(sp["Uname"]); lev = LEV[ticker]
    p_emp = None
    conf_lvl = min(st["Uext"] - np.log(1-st["theta"]), st["Upeak"])
    x_now = float(-st["Uext"]/(conf_lvl - st["Uext"]))          # fraction of the way from the trough to the confirmation level (log scale)
    if emp is not None and fam is not None and (fam, lev) in emp:
        x0 = {"SEMI": 0.38, "NDX": 0.32}[fam]
        delta = emp[(fam, lev)]["real"] - x0                   # empirical excess over the random-walk benchmark at the tested bounce level
        p_emp = float(np.clip(x_now + delta, 0.02, 0.98))
    pF = pM1 if p_emp is None else 0.5*pM1 + 0.5*p_emp
    pF_ref = pF; calib_note = None
    CAL = _calib() if cf.CALIB.get(ticker, "none") != "none" else None      # calib: none → 보정 없이 경로모형 그대로
    famc = cf.CALIB.get(ticker, "none").replace("borrow_", "")
    if CAL is not None:                                       # 8번 보정: 순차 백테스트에서 이긴 후보 공식만 사용
        from ..calib.calibrate import apply_hold
        levs = ("L3", "L1") if lev == "L2" else (lev,)
        vals = [apply_hold(CAL, famc, lv, pM1, x_now) for lv in levs]
        if all(v[0] is not None for v in vals):
            pF = float(np.mean([v[0] for v in vals])); calib_note = " / ".join(sorted(set(v[1] for v in vals)))
    # 신뢰도 높이기 3차(docs/state_table_plan.md): 통과한 묶음은 '지금 위치의 과거 비율'(표)을 최종 확률로 쓴다. 후보·범위 가중도 같은 값.
    tab = top_tab = None
    if tag == "":
        try:
            from ..calib import hold_now
            kq = -np.log(1 - st["theta"]); dep = float((st["Upeak"] - st["Uext"])/kq)
            tab = hold_now.lookup_bottom(ticker, bool(st["forced"]), x_now, dep, str(st["X_i_date"].date()))
            top_tab = hold_now.lookup_top(ticker, float(st["Upeak"]/kq)) if st["forced"] else None
        except Exception as ex:
            print(f"  hold table {ticker}: {ex!r}", flush=True)
    if tab is not None and not tab["ref_only"]:
        pF = float(np.clip(tab["p"], 0.01, 0.99)); calib_note = "table"
    pm = min(max(pM1, 1e-9), 1 - 1e-9)
    w = np.where(hold, pF/pm, (1-pF)/(1-pm)); w = w/w.sum()
    Q = [0.05, 0.10, 0.25, 0.50, 0.75, 0.90, 0.95]
    res = dict(ticker=ticker, asof=str(gl.ASOF.date()), price=P0, underlying=sp["Uname"], theta=st["theta"], forced=bool(st["forced"]), a_daily=sp["a"], b=sp["b"], div_yield=sp["dy"],
               drift={k: (float(v) if isinstance(v, (int, float, np.floating)) else v) for k, v in sp["drift"].items()},
               x_now=x_now, vol_now=float(np.sqrt(sp["g"]["sig2_next"]*252)), vol_q=float(np.sqrt(sp["g"]["q_next"]*252)), vol_lr=float(sp["g"]["lr_vol"]),
               state=dict(U_peak_date=str(st["peak_date"].date()), U_trough_date=str(st["trough_date"].date()), U_depth=st["U_trough"]/st["U_peak"]-1, U_now_vs_trough=st["U_now"]/st["U_trough"]-1,
                          prior_low=st["X_i"], prior_low_date=str(st["X_i_date"].date()), prior_low_close=st["X_c"], prior_low_close_date=str(st["X_c_date"].date()),
                          rebound_high=st["Y_i"], rebound_high_date=str(st["Y_i_date"].date()),
                          confirm_U_pct=float(np.exp(min(st["Uext"] - np.log(1-st["theta"]), st["Upeak"]))-1)))
    # ---------- bottom
    nl = ~hold
    B = dict(p_hold_M1=pM1, p_hold_emp=p_emp, p_hold=pF, p_hold_ref_method=pF_ref, calib_method=calib_note, table=tab, down_confirm_table=top_tab, p_hold_close_M1=float(holdc.mean()), p_hold_U_M1=float((piv["U_t"][0] <= 0).mean()),
             newlow_price_q=dict(zip(map(str, Q), po.wquant(bp[nl], w[nl], Q).tolist())), newlow_t_q=dict(zip(map(str, Q), [fmt_date(x) for x in po.wquant(bt[nl], w[nl], Q)])),
             all_price_q=dict(zip(map(str, Q), po.wquant(bp, w, Q).tolist())),
             core_price=po.core_bottom(bp, w), newlow_core_price=po.short_interval(bp[nl], w[nl], po.CORE_NEWLOW_M) if nl.sum() > 100 else None,
             close_newlow_price_q=dict(zip(map(str, Q), po.wquant(bpc[~holdc], w[~holdc], Q).tolist())),
             conf_t_q=dict(zip(map(str, Q), [fmt_date(x) for x in po.wquant(piv["conf_t"][0][piv["conf_t"][0] > 0], w[piv["conf_t"][0] > 0], Q)])),
             U_at_bottom_q=dict(zip(map(str, Q), (np.exp(po.wquant(piv["U"][0], w, Q))-1).tolist())))
    mp, mt = po.kde_mode_2d(np.log(bp[nl]), bt[nl], w[nl])
    B["newlow_mode_price"] = mp; B["newlow_mode_date"] = fmt_date(mt)
    L0 = st["X_i"]; r = (1-c["step"])**2
    edges = L0*r**np.arange(0, 7)                       # descending
    zlabels = ["$%.2f (직전 저점 유지)" % L0] + ["$%.2f~%.2f" % (edges[k], edges[k-1]) for k in range(1, 7)] + ["$%.2f 미만" % edges[6]]
    winsB = po.quarter_windows()
    bp_adj = np.where(hold, L0, np.minimum(bp, L0*(1-1e-9)))
    cb, zi, wi = po.cells(bp_adj, bt, w, edges, zlabels, winsB, kind="bottom")
    B["cells"] = cb.to_dict("records")
    B["zone_marg"] = po.marg(zi, w, zlabels).to_dict("records"); B["win_marg"] = po.marg(wi, w, [x[0] for x in winsB]).to_dict("records")
    res["bottom"] = B
    # ---------- top: M1 and M4 mixture
    tp1 = piv["i"][1].astype(float); tt1 = piv["i_t"][1].astype(np.int64); ok1 = np.isfinite(tp1)
    conf1 = piv["conf_t"][1] > 0
    legs = po.legs_for(ticker)
    tp4, tt4, nleg = po.m4_sample(bp, bt, legs, rng)
    w4 = M4W.get(ticker, 0.5)
    if CAL is not None:                                       # 7번 채택 원칙: 로그 점수로 정한 M1/M4 혼합 가중치(동일가중 쪽 절반 수축)
        w4 = float(CAL["top_weight"].get(famc, {}).get("w", w4))
    TP = np.concatenate([tp1[ok1], tp4]); TT = np.concatenate([tt1[ok1], tt4]); TW = np.concatenate([(1-w4)*w[ok1]/w[ok1].sum(), w4*w])
    keep = TW > 0; TP = TP[keep]; TT = TT[keep]; TW = TW[keep]
    ef = cf.etf_frame(ticker, c.get("tr_basis", False))
    A = float(ef["High"].iloc[-504:].max()); A_date = str(ef["High"].iloc[-504:].idxmax().date())
    R = c["ratio"]**(np.log(2.0)/np.log(1.5))
    ks = np.arange(-14, 25); tedges = A*R**ks.astype(float)
    tlabels = ["$%.2f 미만" % tedges[0]] + ["$%.2f~%.2f" % (tedges[k], tedges[k+1]) for k in range(len(tedges)-1)] + ["$%.2f 이상" % tedges[-1]]
    winsT = po.half_windows(n_h=7, n_years=7)
    ct, zti, wti = po.cells(TP, TT, TW, tedges, tlabels, winsT, kind="top")
    T = dict(n_legs=int(nleg), w_M4=w4, prior_top=A, prior_top_date=A_date, zone_ratio=float(R), censored_M1=float(1 - (w[conf1].sum())),
             price_q=dict(zip(map(str, Q), po.wquant(TP, TW, Q).tolist())), t_q=dict(zip(map(str, Q), [fmt_date(x) for x in po.wquant(TT, TW, Q)])),
             M1_price_q=dict(zip(map(str, Q), po.wquant(tp1[ok1], w[ok1], Q).tolist())), M1_t_q=dict(zip(map(str, Q), [fmt_date(x) for x in po.wquant(tt1[ok1], w[ok1], Q)])),
             M4_price_q=dict(zip(map(str, Q), po.wquant(tp4, w, Q).tolist())), M4_t_q=dict(zip(map(str, Q), [fmt_date(x) for x in po.wquant(tt4, w, Q)])),
             p_above_prior_top=float(TW[TP >= A].sum()), p_above_2x_now=float(TW[TP >= 2*P0].sum()), p_below_now=float(TW[TP < P0].sum()),
             mult_q=dict(zip(map(str, Q), po.wquant(np.concatenate([tp1[ok1]/bp[ok1], tp4/bp])[keep], TW, Q).tolist())))
    mp, mt = po.kde_mode_2d(np.log(TP), TT, TW)
    T["mode_price"] = mp; T["mode_date"] = fmt_date(mt)
    # conditional on the bottom scenario
    hold_all = np.concatenate([hold[ok1], hold])[keep]
    for nm, msk in (("hold", hold_all), ("newlow", ~hold_all)):
        if TW[msk].sum() > 0:
            T["cond_"+nm] = dict(price_q=dict(zip(map(str, Q), po.wquant(TP[msk], TW[msk], Q).tolist())), t_q=dict(zip(map(str, Q), [fmt_date(x) for x in po.wquant(TT[msk], TW[msk], Q)])))
    # fixed 3-year window (756 trading days): highest/lowest traded price and its date (M1 paths, blended weights)
    ci3 = out["cps"].index(756)
    mx3 = out["cp"]["mx"][ci3].astype(float); mx3t = out["cp"]["mx_t"][ci3].astype(np.int64); mn3 = out["cp"]["mn"][ci3].astype(float); mn3t = out["cp"]["mn_t"][ci3].astype(np.int64)
    c3, _, _ = po.cells(mx3, mx3t, w, tedges, tlabels, po.half_windows(n_h=7, n_years=0), kind="top")
    res["max3y"] = dict(price_q=dict(zip(map(str, Q), po.wquant(mx3, w, Q).tolist())), t_q=dict(zip(map(str, Q), [fmt_date(x) for x in po.wquant(mx3t, w, Q)])), cells=c3.head(12).to_dict("records"),
                        p_first_month=float(w[mx3t <= 21].sum()), p_ge_prior_top=float(w[mx3 >= A].sum()))
    res["min3y"] = dict(price_q=dict(zip(map(str, Q), po.wquant(mn3, w, Q).tolist())), t_q=dict(zip(map(str, Q), [fmt_date(x) for x in po.wquant(mn3t, w, Q)])), p_below_prior_low=float(w[mn3 < st["X_i"]].sum()))
    T["cells"] = ct.to_dict("records"); T["zone_marg"] = po.marg(zti, TW, tlabels).to_dict("records"); T["win_marg"] = po.marg(wti, TW, [x[0] for x in winsT]).to_dict("records")
    res["top"] = T
    # ---------- fixed horizons (M1 paths, blended weights)
    Hs = {}
    for ci, h in enumerate(out["cps"]):
        cl = out["cp"]["P"][ci].astype(float); mn = out["cp"]["mn"][ci].astype(float); mx = out["cp"]["mx"][ci].astype(float)
        Hs[str(h)] = dict(date=fmt_date(h), close_q=po.wquant(cl, w, Q).tolist(), min_q=po.wquant(mn, w, Q).tolist(), max_q=po.wquant(mx, w, Q).tolist(), p_up=float(w[cl > P0].sum()),
                          min_t_q=[fmt_date(x) for x in po.wquant(out["cp"]["mn_t"][ci], w, [0.1, 0.5, 0.9])], max_t_q=[fmt_date(x) for x in po.wquant(out["cp"]["mx_t"][ci], w, [0.1, 0.5, 0.9])])
    res["horizon"] = Hs; res["Q"] = Q
    # short-term (63d) extremes: weekly mode of timing
    ci = out["cps"].index(63)
    for nm, arr_t in (("min", out["cp"]["mn_t"][ci]), ("max", out["cp"]["mx_t"][ci])):
        wk = (np.asarray(arr_t)-1)//5
        pw = np.bincount(wk, weights=w, minlength=13); k = int(np.argmax(pw))
        res["horizon"]["63"][nm+"_mode_week"] = dict(start=fmt_date(k*5+1), end=fmt_date(k*5+5), prob=float(pw[k]))
    # ---------- grid touch probabilities appended to grid csv
    try:
        g = pd.read_csv(f"{S.OUT}/grid_{ticker}.csv")
        lv = g["level"].values
        for h in (63, 126, 252, 504, 756, 1260):
            ci = out["cps"].index(h); mn = np.sort(out["cp"]["mn"][ci].astype(float)); mx = np.sort(out["cp"]["mx"][ci].astype(float))
            # unweighted (M1) touch probability: below current -> P(min<=level), above -> P(max>=level)
            pt = np.where(lv <= P0, np.searchsorted(mn, lv, side="right")/n, 1 - np.searchsorted(mx, lv, side="left")/n)
            g["p_touch_%dd" % h] = np.round(pt, 4)
        g.to_csv(f"{S.OUT}/grid_{ticker}.csv", index=False, float_format="%.6g")
        res["grid_levels"] = int(len(g))
    except Exception as ex:
        res["grid_err"] = repr(ex)
    json.dump(res, open(f"{S.OUT}/result_{ticker}{tag}.json", "w"), ensure_ascii=False, indent=1, default=float)
    if verbose:
        print("=== %s%s price %.2f | P(bottom already in): M1 %.1f%% emp %s -> final %.1f%% | close-basis M1 %.1f%%" % (ticker, tag, P0, pM1*100, ("%.0f%%" % (p_emp*100)) if p_emp is not None else "n/a", pF*100, B["p_hold_close_M1"]*100))
        print("   new-low: price q10/25/50/75/90 = %s | date q10/50/90 = %s %s %s | mode $%.2f @ %s" % ([round(B["newlow_price_q"][k], 2) for k in ("0.1","0.25","0.5","0.75","0.9")], B["newlow_t_q"]["0.1"], B["newlow_t_q"]["0.5"], B["newlow_t_q"]["0.9"], B["newlow_mode_price"], B["newlow_mode_date"]))
        for i, rr in cb.head(4).iterrows():
            print("   BOT rank %d: %-22s x %-14s p=%.1f%% | med $%.2f (%.2f~%.2f) @ %s (%s~%s)" % (i+1, rr["zone_label"], rr["win_label"], rr["prob"]*100, rr["p_med"], rr["p_lo"], rr["p_hi"], fmt_date(rr["t_med"]), fmt_date(rr["t_lo"]), fmt_date(rr["t_hi"])))
        print("   BOT others: %.1f%%" % ((1-cb.head(3)["prob"].sum())*100))
        print("   TOP mix: price q10/25/50/75/90 = %s | date q10/50/90 = %s %s %s | mode $%.1f @ %s | M1 med $%.1f @ %s ; M4 med $%.1f @ %s | P(top>=prior top %.1f)=%.0f%%" % ([round(T["price_q"][k], 1) for k in ("0.1","0.25","0.5","0.75","0.9")], T["t_q"]["0.1"], T["t_q"]["0.5"], T["t_q"]["0.9"], T["mode_price"], T["mode_date"], T["M1_price_q"]["0.5"], T["M1_t_q"]["0.5"], T["M4_price_q"]["0.5"], T["M4_t_q"]["0.5"], A, T["p_above_prior_top"]*100))
        for i, rr in ct.head(4).iterrows():
            print("   TOP rank %d: %-20s x %-14s p=%.1f%% | med $%.2f @ %s" % (i+1, rr["zone_label"], rr["win_label"], rr["prob"]*100, rr["p_med"], fmt_date(rr["t_med"])))
        print("   TOP others: %.1f%%" % ((1-ct.head(3)["prob"].sum())*100))
    return res

if __name__ == "__main__":
    emp = empirical_hold()
    print({k: {kk: round(vv, 3) for kk, vv in v.items()} for k, v in emp.items()})
    tks = sys.argv[1:] if len(sys.argv) > 1 else list(cf.CFG.keys())
    import os, traceback
    for tk in tks:
        f = f"{S.OUT}/result_{tk}.json"
        if os.path.exists(f): os.remove(f)                 # 오늘 계산이 실패하면 어제 결과가 남지 않게 한다
        try:
            process(tk, emp=emp)
        except Exception as e:                              # 한 종목 실패가 다른 종목을 막지 않게
            traceback.print_exc()
            with open(f"{S.OUT}/ticker_failed.txt", "a") as fh: fh.write(f"{tk}: {type(e).__name__} {e}\n")
