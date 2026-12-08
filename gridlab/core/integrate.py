
# integrate.py (v2) — SOXL 큰 격자틀(대사이클) 통합: 8개 수준 방법 + 7개 시점 시계(경로·과거·구조·펀더멘털·심리·거시) 앙상블 -> M1 경로 재가중(raking) -> 시나리오·순위·도달확률·트리거표
import sys, pickle, json
from .. import settings as S
import numpy as np, pandas as pd
from . import gridlib as gl, post as po, cycle_state as cs_
OUT = S.OUT
def d(t): return po.date_of(t).strftime("%Y-%m-%d")
# 사이클 상태(기준일 자료에서 한 번 만든 것): 저점·현재가·SOXX 종가·직전 대고점·반등 고가·구간 경계. 2026-12 검토 A2 전에는 12-04 값이 박혀 있었다.
CS = cs_.get()
L0 = CS["low"]; P_NOW = CS["soxl_close"]; U_NOW = CS["soxx_close"]; TOP = CS["top"]; RH = CS["rebound_high"]
ASOF_S = CS["asof"]; LOW_MD = "%d/%d" % (pd.Timestamp(CS["low_date"]).month, pd.Timestamp(CS["low_date"]).day)
BINS = cs_.bin_labels(CS)
EDGES = CS["soxx_edges"]                       # SOXX 가격: 첫 경계는 현재 종가 저점 대비 비율, 나머지는 직전 대고점 종가 대비 비율
DATE_BINS = cs_.date_labels()
DATE_EDGES = [str(x.date()) for x in cs_.date_edges()]
def ME(k): return str(cs_.month_end(gl.ASOF, k).date())      # 기준일이 속한 달 + k달의 말일
import os as _os, yaml as _yaml
_PRESET = _yaml.safe_load(open(_os.path.join(S.ROOT, "config", "assumptions.yaml"), encoding="utf-8"))["presets"]["neutral"]
F_BASE = tuple(_PRESET["F"])            # 펀더멘털 깊이 시나리오: F1 고원(매출 고점 대비 -10% 이내) / F2 통상(-10~-30%) / F3 심각(-30~-45%) / F4 붕괴(-45% 초과)
P_REC = _PRESET["p_rec"]               # 거시: 약세장 기간 중 경기침체·신용사건 확률(판단값, config/assumptions.yaml)

_S = None
def load():
    global _S
    if _S is not None: return _S
    out = pickle.load(open(f"{OUT}/simbig_SOXL.pkl", "rb")); n = out["n"]; k = 0
    sc = out.get("cycle_state") or {}
    if sc.get("asof") != CS["asof"] or abs(float(out.get("U_now_price", 0)) - U_NOW) > 1e-6 or abs(float(sc.get("low", 0)) - L0) > 1e-6:
        raise SystemExit("simbig_SOXL.pkl의 사이클 상태가 지금 기준일 자료와 다름 → run_big 다시 실행 필요")
    bm = out["bmin"][k].astype(float); bt = out["bmin_t"][k].astype(np.int64); conf = out["bconf_t"][k] > 0
    tm = out["tmax"][k].astype(float); tt = out["tmax_t"][k].astype(np.int64)
    Ub = U_NOW*np.exp(out["Umin_bear"]); hold = bt <= 0
    cls = np.full(n, 6, dtype=int); cls[hold] = 0; nh = ~hold
    E = EDGES; cls[nh & (Ub >= E[0])] = 1
    for c in range(1, 5): cls[nh & (Ub < E[c-1]) & (Ub >= E[c])] = c + 1
    cls[nh & (Ub < E[4])] = 6
    te = [po.t_of(x) for x in DATE_EDGES]; db = np.searchsorted(te, bt, side="left")
    _S = dict(out=out, n=n, bm=bm, bt=bt, conf=conf, tm=tm, tt=tt, Ub=Ub, hold=hold, cls=cls, db=db, premax=out["premax"].astype(float))
    return _S

def level_components(F=F_BASE, p_rec=P_REC):
    S = load(); cls = S["cls"]
    F1, F2, F3, F4 = F
    m1 = [float(((cls == 0) | (cls == 1)).mean()*100)] + [float((cls == c).mean()*100) for c in range(2, 7)]
    sent = json.load(open(f"{OUT}/sentiment_component.json"))["level"]
    C = json.load(open(f"{OUT}/components.json"))["level"]       # components.py가 데이터에서 계산
    q = 1 - p_rec
    comp = {
      "① 경로모형(M1 대사이클 시뮬레이션)":          m1,
      "② 과거 반도체 대약세장 깊이(5회)":           C["2"]["vec"],
      "③ 3배 ETF 유사국면(25회)":                C["3"]["vec"],
      "④ 구조: 10년 추세채널(과거 대바닥 z값)":      C["4"]["vec"],
      "⑤ 펀더멘털: 밸류에이션(이익감소×바닥 PER)":   [100*(F1*0.70 + F2*0.15), 100*(F1*0.30 + F2*0.50), 100*(F2*0.35 + F3*0.45), 100*(F3*0.50 + F4*0.40), 100*(F3*0.05 + F4*0.55), 100*(F4*0.05)],
      "⑥ 펀더멘털: 매출사이클 회귀(낙폭=30+1.05×매출감소)": [100*(F1*0.85 + F2*0.10), 100*(F1*0.12 + F2*0.30), 100*(F1*0.03 + F2*0.35), 100*(F2*0.20 + F3*0.08), 100*(F2*0.05 + F3*0.42), 100*(F3*0.50 + F4*1.0)],
      "⑦ 심리: 공포 급등 후 반등 사건(부분 항복 보정)": sent,
      "⑧ 거시: 금리인상기 약세장(침체확률 %.0f%%)" % (p_rec*100): [q*30, q*35, q*25 + p_rec*10, q*10 + p_rec*20, p_rec*30, p_rec*40],
    }
    return comp
def date_components():
    S = load(); nh = ~S["hold"]; db = S["db"]
    m1 = [float((db[nh] == b).mean()*100) for b in range(6)]
    sent = json.load(open(f"{OUT}/sentiment_component.json"))["date"]
    C = json.load(open(f"{OUT}/components.json"))["date"]        # components.py가 데이터에서 계산
    return {
      "① 경로모형(M1)":                                 m1,
      "② 대약세장 지속기간(고점 후 9~14개월 등)":          C["2"]["vec"],
      "③ 3배 ETF 유사국면(최종 저점까지 개월)":           C["3"]["vec"],
      "④ 펀더멘털: 매출 증가율 정점 후 시차(3~26개월)":    C["4"]["vec"],
      "⑤ 심리: 공포 급등 후 최종 저점까지 기간":           sent,
      "⑥ 거시: 금리인상 사이클(첫 인상 후 2~7개월·인상 종료 무렵)": [30, 35, 20, 8, 5, 2],     # 판단 입력(거시 조사 요약 기반)
      "⑦ 정치 사이클: 중간선거 이후 계절성":               C["7"]["vec"],
    }
def ensemble(comp, drop=None):
    keys = [k for k in comp if not (drop and any(s in k for s in drop))]
    M = np.array([comp[k] for k in keys], dtype=float); M = M/M.sum(axis=1, keepdims=True)*100
    return M.mean(axis=0), M, keys

def run(F=F_BASE, p_rec=P_REC, p_hold=None, hold_share_of_top_bin=0.75, w_m4=0.75, seed=5, tag="", verbose=True, drop=None, save=True, light=False):
    S = load(); n = S["n"]; rng = np.random.default_rng(seed)
    bm, bt, conf, tm, tt, Ub, hold, cls, db = S["bm"], S["bt"], S["conf"], S["tm"], S["tt"], S["Ub"], S["hold"], S["cls"], S["db"]
    lvl, Ml, lkeys = ensemble(level_components(F, p_rec), drop); dte, Md, dkeys = ensemble(date_components(), drop)
    pH = lvl[0]*hold_share_of_top_bin if p_hold is None else p_hold*100
    pN = np.array([lvl[0] - pH, lvl[1], lvl[2], lvl[3], lvl[4], lvl[5]])
    target_cls = np.concatenate([[pH], pN])/100.0
    J = np.zeros((6, 6))
    for c in range(1, 7):
        for b in range(6): J[c-1, b] = ((cls == c) & (db == b)).mean()
    J0 = J.copy(); J = np.maximum(J, 1e-12)
    r_t = pN/100.0; c_t = dte/100.0*(1 - pH/100.0)
    for it in range(500):
        J *= (r_t/J.sum(axis=1))[:, None]
        J *= (c_t/J.sum(axis=0))[None, :]
    w = np.zeros(n)
    w[cls == 0] = (pH/100.0)/max((cls == 0).mean(), 1e-12)
    for c in range(1, 7):
        for b in range(6):
            m = (cls == c) & (db == b)
            if m.any(): w[m] = J[c-1, b]/J0[c-1, b]
    w = w/w.sum()
    # ---------- 다음 대고점: M1 경로(25%) + 과거 대사이클 상승 다리 7개(75%, 커널)
    legs = pd.read_csv(f"{OUT}/big_legs_SOXL.csv"); legs = legs[legs["days"] < 1500]
    lm = np.log(legs["mult"].values); ld = np.log(legs["days"].values); c0 = 0.5*len(lm)**(-0.2)
    j = rng.integers(0, len(lm), n)
    m4 = np.exp(lm[j] + c0*lm.std()*rng.standard_normal(n)); d4 = np.exp(ld[j] + c0*ld.std()*rng.standard_normal(n))
    tp4 = bm*m4; tt4 = bt + np.round(d4).astype(np.int64)
    ok1 = conf
    TP = np.concatenate([tm[ok1], tp4]); TT = np.concatenate([tt[ok1], tt4]); TW = np.concatenate([(1-w_m4)*w[ok1]/w[ok1].sum(), w_m4*w]); TC = np.concatenate([cls[ok1], cls])
    res = dict(F=list(F), p_rec=p_rec, hold_share_of_top_bin=hold_share_of_top_bin, w_m4=w_m4,
               level_ensemble=dict(zip(BINS, lvl.round(1).tolist())), level_components={k: np.round(v, 1).tolist() for k, v in zip(lkeys, Ml)},
               date_ensemble=dict(zip(DATE_BINS, dte.round(1).tolist())), date_components={k: np.round(v, 1).tolist() for k, v in zip(dkeys, Md)},
               target_cls=dict(zip(["H","N1","N2","N3","N4","N5","N6"], (target_cls*100).round(1).tolist())), M1_cls=[float((cls == c).mean()*100) for c in range(7)])
    res["cycle_state"] = {k: v for k, v in CS.items() if k != "data"}        # 화면·발행 전 점검이 같은 상태를 보게 함 (valid=false면 '재계산 필요')
    # 방법별 시나리오 투표표 (S1=상단 구간, S2=2·3구간, S3=4·5구간, S4=6구간)
    res["method_votes"] = [dict(method=k, S1=round(float(v[0]), 1), S2=round(float(v[1]+v[2]), 1), S3=round(float(v[3]+v[4]), 1), S4=round(float(v[5]), 1)) for k, v in zip(lkeys, Ml)]
    res["method_votes"].append(dict(method="앙상블(동일가중)", S1=round(float(lvl[0]), 1), S2=round(float(lvl[1]+lvl[2]), 1), S3=round(float(lvl[3]+lvl[4]), 1), S4=round(float(lvl[5]), 1)))
    Q = [0.1, 0.25, 0.5, 0.75, 0.9]
    def q(x, ww, qs=Q): return po.wquant(x, ww, qs)
    scen = [("S1 저점 유지·근접", [0, 1]), ("S2 통상적 약세장 마무리", [2, 3]), ("S3 깊은 침체", [4, 5]), ("S4 붕괴", [6]),
            ("H 유지", [0]), ("N1", [1]), ("N2", [2]), ("N3", [3]), ("N4", [4]), ("N5", [5])]
    rows = []
    for nm, cs in scen:
        m = np.isin(cls, cs); mt = np.isin(TC, cs)
        if w[m].sum() <= 0: continue
        qb = q(bm[m], w[m]); qd = q(bt[m], w[m]); qt = q(TP[mt], TW[mt]); qtd = q(TT[mt], TW[mt]); qs_ = q(Ub[m], w[m])
        b50 = float(qb[2])
        rows.append(dict(scenario=nm, prob=round(w[m].sum()*100, 1), soxx_low_q25=round(qs_[1], 0), soxx_low_q50=round(qs_[2], 0), soxx_low_q75=round(qs_[3], 0),
                         bot_q10=round(qb[0], 2), bot_q25=round(qb[1], 2), bot_q50=round(qb[2], 2), bot_q75=round(qb[3], 2), bot_q90=round(qb[4], 2),
                         bot_date_q10=d(qd[0]), bot_date_q25=d(qd[1]), bot_date_q50=d(qd[2]), bot_date_q75=d(qd[3]), bot_date_q90=d(qd[4]),
                         top_q10=round(qt[0], 1), top_q25=round(qt[1], 1), top_q50=round(qt[2], 1), top_q75=round(qt[3], 1), top_q90=round(qt[4], 1),
                         top_date_q25=d(qtd[1]), top_date_q50=d(qtd[2]), top_date_q75=d(qtd[3]),
                         rule_top_lo=round(b50*8.5, 1), rule_top_mid=round(b50*14.7, 1), rule_top_hi=round(b50*21.0, 1), rule_date_lo=d(qd[2] + 279), rule_date_hi=d(qd[2] + 454),
                         p_top_ge302=round(TW[mt & (TP >= TOP)].sum()/TW[mt].sum()*100, 0), p_top_lt_now=round(TW[mt & (TP < P_NOW)].sum()/TW[mt].sum()*100, 0)))
    Sc = pd.DataFrame(rows); res["scenarios"] = Sc.to_dict("records")
    qb = q(bm, w, [0.1, 0.25, 0.4, 0.5, 0.6, 0.75, 0.9]); qd = q(bt, w, [0.1, 0.25, 0.5, 0.75, 0.9]); qt = q(TP, TW, [0.1, 0.25, 0.4, 0.5, 0.6, 0.75, 0.9]); qtd = q(TT, TW, [0.1, 0.25, 0.5, 0.75, 0.9])
    res["bottom_all_q"] = dict(zip(["10","25","40","50","60","75","90"], np.round(qb, 2).tolist())); res["bottom_date_q"] = dict(zip(["10","25","50","75","90"], [d(x) for x in qd]))
    res["top_all_q"] = dict(zip(["10","25","40","50","60","75","90"], np.round(qt, 1).tolist())); res["top_date_q"] = dict(zip(["10","25","50","75","90"], [d(x) for x in qtd]))
    res["newlow_q"] = dict(zip(["10","25","50","75","90"], np.round(q(bm[~hold], w[~hold]), 2).tolist())); res["newlow_date_q"] = dict(zip(["10","25","50","75","90"], [d(x) for x in q(bt[~hold], w[~hold])]))
    res["p_hold"] = float(w[hold].sum()*100); res["p_top_ge302"] = float(TW[TP >= TOP].sum()*100); res["p_top_ge150"] = float(TW[TP >= 150].sum()*100); res["p_top_ge100"] = float(TW[TP >= 100].sum()*100); res["p_top_lt_now"] = float(TW[TP < P_NOW].sum()*100)
    if light: return res
    # ---------- 도달확률표(대바닥이 해당 가격 이하일 확률 = 그 가격을 건드릴 확률) / 대고점 초과확률
    res["touch_bottom"] = [dict(level=float(x), p_le=round(float(w[bm <= x].sum()*100) if x < L0 else float(w[~hold].sum()*100), 1)) for x in (L0,) + tuple(x for x in (22, 20, 18, 16, 14, 12, 10, 8, 7, 6, 5, 4, 3, 2, 1.5, 1.0, 0.5) if x < L0)]
    res["exceed_top"] = [dict(level=float(x), p_ge=round(float(TW[TP >= x].sum()*100), 1)) for x in sorted({P_NOW, TOP} | {x for x in (50, 75, 100, 125, 150, 200, 250, 400, 500, 750, 1000) if x > P_NOW})]
    # 대바닥 시점 누적분포 (이미 형성 포함)
    res["bottom_by_date"] = [dict(date=x, p=round(float(w[bt <= po.t_of(x)].sum()*100), 1)) for x in [ASOF_S, ME(0)] + DATE_EDGES + [ME(24), ME(36)]]
    res["top_by_date"] = [dict(date=x, p=round(float(TW[TT <= po.t_of(x)].sum()*100), 1)) for x in [ME(k) for k in (6, 12, 15, 18, 21, 24, 27, 30, 36, 48)]]
    # ---------- 상방 트리거표: 현재 저점(L0)을 깨기 전에 K에 도달하면 대바닥 확정(=H) 확률. 첫 줄 = 지금까지의 반등 고가, 끝 줄 = 대바닥 확정선(저점×5)
    pm = S["premax"]
    res["trigger_up"] = [dict(level=float(K), p_reach=round(float(w[pm >= K - 0.011].sum()*100), 1), p_hold_given=round(float(w[hold].sum()/max(w[pm >= K - 0.011].sum(), 1e-12)*100), 1)) for K in (RH,) + tuple(K for K in (50, 55, 60, 65, 70, 75, 80, 90, 100, 110) if RH < K < CS["confirm_level"]) + (CS["confirm_level"],)]
    # ---------- 하방 조건부: 신저가(<L0) 발생 시 시나리오 분포, 그리고 가격대별 '여기서 30% 이내에 대바닥' 확률
    nlw = w[~hold].sum()
    res["given_newlow"] = dict(N1=round(float(w[cls == 1].sum()/nlw*100), 1), S2=round(float(w[np.isin(cls, [2, 3])].sum()/nlw*100), 1), S3=round(float(w[np.isin(cls, [4, 5])].sum()/nlw*100), 1), S4=round(float(w[cls == 6].sum()/nlw*100), 1))
    cond = []
    for x in (L0,) + tuple(x for x in (20, 16, 12, 10, 8, 6, 4, 3, 2) if x < L0):
        below = w[(bm < x) | ((x >= L0) & ~hold)].sum() if x >= L0 else w[bm < x].sum()
        within = w[(bm < x) & (bm >= 0.7*x)].sum() if x < L0 else w[(~hold) & (bm >= 0.7*x)].sum()
        half = w[(bm < x) & (bm >= 0.5*x)].sum() if x < L0 else w[(~hold) & (bm >= 0.5*x)].sum()
        cond.append(dict(level=float(x), p_touch=round(float(below*100), 1), p_bottom_within30=round(float(within/below*100), 1), p_bottom_within50=round(float(half/below*100), 1)))
    res["given_touch"] = cond
    # ---------- 고정 기간: 신저가 발생 확률 및 가격 분포 (체크포인트)
    cp = S["out"]["cp"]; cps = S["out"]["cps"]; fx = []
    for ci, t in enumerate(cps):
        if t > 756: break
        P = cp["P"][ci].astype(float); mn = cp["mn"][ci].astype(float); mx = cp["mx"][ci].astype(float)
        qq = q(P, w, [0.1, 0.25, 0.5, 0.75, 0.9])
        fx.append(dict(t=int(t), date=d(t), p_undercut=round(float(w[(~hold) & (mn < L0)].sum()*100), 1), p_above_now=round(float(w[P > P_NOW].sum()*100), 1), P_q10=round(qq[0], 2), P_q25=round(qq[1], 2), P_q50=round(qq[2], 2), P_q75=round(qq[3], 2), P_q90=round(qq[4], 2),
                       p_touch_60=round(float(w[mx >= 60].sum()*100), 1), p_touch_100=round(float(w[mx >= 100].sum()*100), 1)))
    res["fixed_horizon"] = fx
    # ---------- 순위 셀 (가격대×시기)
    zedge = [L0*0.8**i for i in range(0, 13)]
    zl = ["$%.2f (%s 저점 유지)" % (L0, LOW_MD)] + ["$%.2f~%.2f" % (zedge[i], zedge[i-1]) for i in range(1, len(zedge))] + ["$%.2f 미만" % zedge[-1]]
    wins = po.quarter_windows(n_q=5, halves_after=2)
    bp_adj = np.where(hold, L0, np.minimum(bm, L0*(1-1e-9)))
    cb, zi, wi = po.cells(bp_adj, bt, w, zedge, zl, wins, kind="bottom")
    res["bottom_cells"] = cb.head(15).to_dict("records"); res["bottom_zone_marg"] = po.marg(zi, w, zl).to_dict("records"); res["bottom_win_marg"] = po.marg(wi, w, [x[0] for x in wins]).to_dict("records")
    bedge = [L0*0.64**i for i in range(0, 7)]; bl = ["$%.2f (유지)" % L0] + ["$%.2f~%.2f" % (bedge[i], bedge[i-1]) for i in range(1, len(bedge))] + ["$%.2f 미만" % bedge[-1]]
    cb2, zi2, wi2 = po.cells(bp_adj, bt, w, bedge, bl, po.half_windows(n_h=5, n_years=0), kind="bottom")
    res["bottom_cells_coarse"] = cb2.head(12).to_dict("records"); res["bottom_band_marg"] = po.marg(zi2, w, bl).to_dict("records")
    ks = np.arange(-12, 8); tedge = TOP*1.5**ks.astype(float)
    tl = ["$%.1f 미만" % tedge[0]] + ["$%.1f~%.1f" % (tedge[i], tedge[i+1]) for i in range(len(tedge)-1)] + ["$%.0f 이상" % tedge[-1]]
    winsT = po.half_windows(n_h=9, n_years=3)
    ct, zti, wti = po.cells(TP, TT, TW, tedge, tl, winsT, kind="top")
    res["top_cells"] = ct.head(15).to_dict("records"); res["top_zone_marg"] = po.marg(zti, TW, tl).to_dict("records"); res["top_win_marg"] = po.marg(wti, TW, [x[0] for x in winsT]).to_dict("records")
    Y0 = gl.ASOF.year; rest = ("%d년 12월" % Y0) if gl.ASOF.month == 12 else ("%d년 %d~12월" % (Y0, gl.ASOF.month))
    yw = [("이미 형성(과거)", None, gl.ASOF), (rest, gl.ASOF, pd.Timestamp("%d-12-31" % Y0))] + [("%d년" % y, pd.Timestamp("%d-12-31" % (y-1)), pd.Timestamp("%d-12-31" % y)) for y in range(Y0+1, Y0+7)] + [("%d년 이후" % (Y0+7), pd.Timestamp("%d-12-31" % (Y0+6)), pd.Timestamp("2200-01-01"))]
    t2 = TOP*2.25**np.arange(-6, 4).astype(float); tl2 = ["$%.1f 미만" % t2[0]] + ["$%.1f~%.1f" % (t2[i], t2[i+1]) for i in range(len(t2)-1)] + ["$%.0f 이상" % t2[-1]]
    ct2, _, wy = po.cells(TP, TT, TW, t2, tl2, yw, kind="top")
    res["top_cells_coarse"] = ct2.head(12).to_dict("records"); res["top_year_marg"] = po.marg(wy, TW, [x[0] for x in yw]).to_dict("records")
    if save: json.dump(res, open(f"{OUT}/integrated_SOXL{tag}.json", "w"), ensure_ascii=False, indent=1, default=float)
    if verbose:
        pd.set_option("display.width", 300); pd.set_option("display.max_columns", 50)
        print("level ensemble:", res["level_ensemble"]); print("date ensemble:", res["date_ensemble"]); print("target classes:", res["target_cls"], "| M1 classes:", np.round(res["M1_cls"], 1))
        print(pd.DataFrame(res["method_votes"]).to_string(index=False))
        print(pd.DataFrame({k: v for k, v in res["date_components"].items()}, index=DATE_BINS).T.to_string())
        print(Sc.to_string(index=False))
        print("bottom all q:", res["bottom_all_q"], res["bottom_date_q"], "| new-low q:", res["newlow_q"], res["newlow_date_q"], "| P(hold) %.1f" % res["p_hold"])
        print("top all q:", res["top_all_q"], res["top_date_q"], "| P(>=prior top) %.1f P(>=150) %.1f P(>=100) %.1f P(<now) %.1f" % (res["p_top_ge302"], res["p_top_ge150"], res["p_top_ge100"], res["p_top_lt_now"]))
        print("touch_bottom:", [(r["level"], r["p_le"]) for r in res["touch_bottom"]])
        print("exceed_top:", [(r["level"], r["p_ge"]) for r in res["exceed_top"]])
        print("bottom_by_date:", [(r["date"], r["p"]) for r in res["bottom_by_date"]])
        print("top_by_date:", [(r["date"], r["p"]) for r in res["top_by_date"]])
        print("trigger_up:", [(r["level"], r["p_reach"], r["p_hold_given"]) for r in res["trigger_up"]])
        print("given_newlow:", res["given_newlow"]); print("given_touch:", [(r["level"], r["p_touch"], r["p_bottom_within30"], r["p_bottom_within50"]) for r in res["given_touch"]])
        print(pd.DataFrame(res["fixed_horizon"]).to_string(index=False))
        for nm, tab in (("bottom cells (fine)", cb), ("bottom cells (coarse)", cb2), ("top cells (fine)", ct), ("top cells (coarse)", ct2)):
            x = tab.head(8).copy(); x["t_med"] = x["t_med"].map(d); x["t_lo"] = x["t_lo"].map(d); x["t_hi"] = x["t_hi"].map(d)
            print("---", nm); print(x[["zone_label","win_label","prob","p_med","p_lo","p_hi","t_med","t_lo","t_hi"]].round(3).to_string(index=False))
        print("bottom band marg:", [(r["label"], round(r["prob"]*100, 1)) for r in res["bottom_band_marg"]])
        print("bottom window marg:", [(r["label"], round(r["prob"]*100, 1)) for r in res["bottom_win_marg"]])
        print("top zone marg:", [(r["label"], round(r["prob"]*100, 1)) for r in res["top_zone_marg"] if r["prob"] > 0.02])
        print("top window marg:", [(r["label"], round(r["prob"]*100, 1)) for r in res["top_win_marg"] if r["prob"] > 0.015])
        print("top year marg:", [(r["label"], round(r["prob"]*100, 1)) for r in res["top_year_marg"]])
    return res

def sensitivity():
    base = run(verbose=False, save=False, light=True)
    variants = [("기준", {}),
                ("펀더멘털 낙관 F=(40,40,15,5)", dict(F=(0.40, 0.40, 0.15, 0.05))),
                ("펀더멘털 비관 F=(10,30,35,25)", dict(F=(0.10, 0.30, 0.35, 0.25))),
                ("침체확률 15%", dict(p_rec=0.15)), ("침체확률 45%", dict(p_rec=0.45)),
                ("심리·거시 성분 제외(6방법)", dict(drop=["심리", "거시"])),
                ("펀더멘털 성분 제외", dict(drop=["펀더멘털"])),
                ("과거·경로 3성분만(①②③)", dict(drop=["구조", "펀더멘털", "심리", "거시", "정치"])),
                ("경로모형(①) 제외", dict(drop=["경로모형"])),
                ("저점유지 비중 0.64(M1 자체 비율)", dict(hold_share_of_top_bin=0.64)), ("저점유지 비중 0.85", dict(hold_share_of_top_bin=0.85)),
                ("대고점: 과거 다리 100%", dict(w_m4=1.0)), ("대고점: 과거 다리 50%/M1 50%", dict(w_m4=0.5))]
    rows = []
    for nm, kw in variants:
        r = run(verbose=False, save=False, light=True, **kw)
        sc = {x["scenario"][:2]: x for x in r["scenarios"]}
        rows.append(dict(variant=nm, p_hold=round(r["p_hold"], 1), S1=sc["S1"]["prob"], S2=sc["S2"]["prob"], S3=sc["S3"]["prob"], S4=sc["S4"]["prob"], bottom_med=r["bottom_all_q"]["50"], newlow_med=r["newlow_q"]["50"], S2_bot_med=sc["S2"]["bot_q50"], S2_date_med=sc["S2"]["bot_date_q50"],
                         top_med=r["top_all_q"]["50"], top_date_med=r["top_date_q"]["50"], p_top_ge302=round(r["p_top_ge302"], 1), p_top_ge100=round(r["p_top_ge100"], 1), p_top_lt_now=round(r["p_top_lt_now"], 1)))
    T = pd.DataFrame(rows); T.to_csv(f"{OUT}/sensitivity_bigframe_SOXL.csv", index=False)
    pd.set_option("display.width", 300); pd.set_option("display.max_columns", 50); print(T.to_string(index=False))
    return T
if __name__ == "__main__":
    res = run()
    pd.DataFrame(res["scenarios"]).to_csv(f"{OUT}/scenarios_bigframe_SOXL.csv", index=False)
    pd.DataFrame(res["method_votes"]).to_csv(f"{OUT}/method_votes_SOXL.csv", index=False)
    print("\n=== sensitivity ==="); sensitivity()
