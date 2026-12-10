# finalize_up.py — 분기급 '상승 파동 진행 중' 상태(기초지수가 기준일에 파동 최고 종가)일 때의 결과.
#   하락 파동일 때(finalize.py)와 거울 대칭: 첫 꼭짓점 = 이번 상승의 고점(지금 고점이 그대로 고점일 확률 포함), 둘째 = 그다음 바닥.
#   이 상태는 순차 백테스트(하락 뒤 반등 시점만 검증) 대상이 아니므로 보정 없이 경로모형 그대로 쓰고, 화면에 '자체 검증 없음'으로 표시한다.
import json
from .. import settings as S
import numpy as np, pandas as pd
from . import gridlib as gl, post as po

def fmt_date(t): return po.date_of(t).strftime("%Y-%m-%d")

def process(ticker, out, tag="", verbose=True):
    sp = out["spec"]; st = sp["st"]; c = sp["cfg"]; n = out["n"]; piv = out["piv"]
    P0 = st["P0"]; H0 = st["X_i"]                       # 이번 상승의 장중 최고가(지금까지)
    tp = piv["i"][0].astype(float); tt = piv["i_t"][0].astype(np.int64); conf0 = piv["conf_t"][0] > 0
    bp = piv["i"][1].astype(float); bt = piv["i_t"][1].astype(np.int64); ok1 = np.isfinite(bp) & (piv["conf_t"][1] > 0)
    hold = tt <= 0; pM1 = float(hold.mean()); w = np.full(n, 1.0/n)
    Q = [0.05, 0.10, 0.25, 0.50, 0.75, 0.90, 0.95]
    def qd(x, ww): return dict(zip(map(str, Q), po.wquant(x, ww, Q).tolist()))
    def qt(x, ww): return dict(zip(map(str, Q), [fmt_date(v) for v in po.wquant(x, ww, Q)]))
    res = dict(ticker=ticker, mode="up", asof=str(gl.ASOF.date()), price=P0, underlying=sp["Uname"], theta=st["theta"], forced=False,
               a_daily=sp["a"], b=sp["b"], div_yield=sp["dy"],
               vol_now=float(np.sqrt(sp["g"]["sig2_next"]*252)), vol_lr=float(sp["g"]["lr_vol"]),
               state=dict(U_trough_date=str(st["trough_date"].date()), U_rise=st["U_now"]/st["U_trough"]-1,
                          run_high=H0, run_high_date=str(st["X_i_date"].date()), prior_low=float(st["Y_i"]), prior_low_date=str(st["Y_i_date"].date()),
                          confirm_down_pct=float(-st["theta"])))
    # ---------- 고점(첫 꼭짓점)
    nh = ~hold
    r = c["ratio"]
    edges = np.concatenate([[H0*(1+1e-9)], H0*r**np.arange(1, 7)])
    labels = ["$%.2f (지금 고점 유지)" % H0] + ["$%.2f~%.2f" % (H0 if k == 1 else edges[k-1], edges[k]) for k in range(1, 7)] + ["$%.2f 이상" % edges[6]]
    tp_adj = np.where(hold, H0, np.maximum(tp, H0*(1+1e-8)))
    ct, _, _ = po.cells(tp_adj, tt, w, edges, labels, po.quarter_windows(), kind="top")
    T = dict(p_hold=pM1, p_hold_M1=pM1, prior_top=H0, w_M4=0.0, cells=ct.to_dict("records"),
             price_q=qd(tp_adj, w), t_q=qt(np.maximum(tt, 0), w),
             newhigh_price_q=qd(tp[nh], w[nh]) if nh.any() else None, newhigh_t_q=qt(tt[nh], w[nh]) if nh.any() else None,
             conf_t_q=qt(piv["conf_t"][0][conf0], w[conf0]) if conf0.any() else None, p_confirmed_10y=float(conf0.mean()))
    res["top"] = T
    # ---------- 그다음 바닥(둘째 꼭짓점)
    s = (1 - c["step"])**2
    bedges = P0*s**np.arange(-2, 6).astype(float)
    blabels = ["$%.2f 이상" % bedges[0]] + ["$%.2f~%.2f" % (bedges[k], bedges[k-1]) for k in range(1, len(bedges))] + ["$%.2f 미만" % bedges[-1]]
    wb = w[ok1]/w[ok1].sum()
    cb, _, _ = po.cells(bp[ok1], bt[ok1], wb, bedges, blabels, po.half_windows(n_h=7, n_years=0), kind="bottom")
    res["bottom"] = dict(p_hold=pM1, p_hold_M1=pM1, cells=cb.to_dict("records"), all_price_q=qd(bp[ok1], wb), t_q=qt(bt[ok1], wb),
                         p_below_now=float(wb[bp[ok1] < P0].sum()), depth_q=qd(bp[ok1]/tp_adj[ok1] - 1, wb))
    Hs = {}
    for ci, h in enumerate(out["cps"]):
        cl = out["cp"]["P"][ci].astype(float); mn = out["cp"]["mn"][ci].astype(float); mx = out["cp"]["mx"][ci].astype(float)
        Hs[str(h)] = dict(date=fmt_date(h), close_q=po.wquant(cl, w, Q).tolist(), min_q=po.wquant(mn, w, Q).tolist(), max_q=po.wquant(mx, w, Q).tolist(), p_up=float(w[cl > P0].sum()))
    res["horizon"] = Hs; res["Q"] = Q
    json.dump(res, open(f"{S.OUT}/result_{ticker}{tag}.json", "w"), ensure_ascii=False, indent=1, default=float)
    if verbose:
        print("=== %s%s price %.2f | UP wave: P(top already in @%.2f) = %.1f%% | new-high top q50 %.2f | next bottom q10/50/90 = %s" % (
            ticker, tag, P0, H0, pM1*100, T["newhigh_price_q"]["0.5"] if nh.any() else float("nan"), [round(res["bottom"]["all_price_q"][k], 2) for k in ("0.1", "0.5", "0.9")]))
    return res
