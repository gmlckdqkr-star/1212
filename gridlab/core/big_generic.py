# big_generic.py — 대단위급(대사이클) 일반판. SOXL은 8방법 통합판(integrate.py)을 쓰고, 나머지 8종목은 이 모듈을 쓴다.
#   대바닥 = ETF 장중 저점에서 1/(1-d)배 이상 오르기 전에 깨지지 않은 저점, 대고점 = 그 뒤 d 이상 떨어지기 전의 최고점 (d: config/tickers.yaml big_d)
#   방법 2개: ① 경로모형(분기급과 같은 GARCH·FHS 엔진으로 10년 경로, 대사이클 상태기계)  ② 과거 대사이클(합성 포함 ETF 가격의 같은 d 지그재그 다리를 조건부로 재표집)
#   결합: '이미 형성' 확률은 ①만으로(과거 다리로는 정의되지 않음), 나머지 가격·시점은 ①과 ②를 반반(검증 근거가 없을 때의 동일가중 원칙).
#   d를 ±5%p 바꾼 결과를 같은 실행에서 함께 계산해 범위로 보여 준다.
# 사용: python -m gridlab.core.big_generic TICKER [TICKER ...]
import sys, json
from .. import settings as S
import numpy as np, pandas as pd
from . import gridlib as gl, config as cf, cycles as cy, post as po

LEVN = cf.LEVN
W_HIST = 0.5
D_SENS = 0.05

def zigzag(lo, hi, up, down):
    """ETF 장중 가격의 대사이클 지그재그. 마지막 원소는 진행 중인 극점('bottom?' 또는 'top?')."""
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

# 짧은 다리 합치기(2026-12 외부 검토 B1). 검증해서 나빠지지 않을 때만 쓰기로 했고, 채택 전까지는 0(끔).
# 비교는 tests/b1_compare.py (결과는 정보 탭 '방법 채택'에 기록).
MIN_LEG_DAYS = 0

def merge_short(piv, min_days):
    """확정된 다리 중 min_days 거래일보다 짧은 '되돌림'을 앞뒤 다리에 합친다.
    X→A→B→Y에서 A→B가 짧고, A가 Y보다 덜 극단적이며 B가 X보다 덜 극단적일 때(큰 흐름 안의 작은 되돌림)만 A·B를 뺀다.
    지금 진행 중인 마지막 극점과 그 앞 극점(현재 상태의 기준)은 건드리지 않는다."""
    if min_days <= 0: return piv
    piv = list(piv)
    while True:
        best = None
        for j in range(1, len(piv) - 3):           # A = piv[j], B = piv[j+1], X = piv[j-1], Y = piv[j+2] (Y는 확정 극점)
            X, A, B, Y = piv[j-1], piv[j], piv[j+1], piv[j+2]
            days = B[0] - A[0]
            if days >= min_days: continue
            up = A[1].startswith("top")           # A가 고점이면 X·B는 바닥, Y는 고점
            inner = (A[2] <= Y[2] and B[2] >= X[2]) if up else (A[2] >= Y[2] and B[2] <= X[2])
            if inner and (best is None or days < best[0]): best = (days, j)
        if best is None: return piv
        j = best[1]; del piv[j:j+2]

def history(e, d, min_days=None):
    lo, hi = e["Low"].values, e["High"].values; n = len(e)
    piv = merge_short(zigzag(lo, hi, 1/(1-d), d), MIN_LEG_DAYS if min_days is None else min_days)
    last, prev = piv[-1], piv[-2]
    phase = 0 if last[1] == "bottom?" else 1
    seg = slice(last[0], n)
    st = dict(d=d, phase=phase, ext=float(last[2]), ext_t=int(last[0] - (n-1)), ext_date=str(e.index[last[0]].date()),
              anchor=float(prev[2]), anchor_t=int(prev[0] - (n-1)), anchor_date=str(e.index[prev[0]].date()),
              opp=float(hi[seg].max() if phase == 0 else lo[seg].min()))
    syn = e["synthetic"].values if "synthetic" in e else np.zeros(n, bool)
    bear, bull, cyc = [], [], []
    done = piv[:-1]
    for a, b in zip(done[:-1], done[1:]):
        if a[1] == "top": bear.append((1 - b[2]/a[2], b[0]-a[0]))
        else: bull.append((b[2]/a[2], b[0]-a[0]))
    for i, p in enumerate(piv):
        if p[1] != "top": continue
        if i+1 >= len(piv): break
        b = piv[i+1]; t2 = piv[i+2] if i+2 < len(piv) else None
        cyc.append(dict(peak_date=str(e.index[p[0]].date()), bottom_date=str(e.index[b[0]].date()), decline=round((b[2]/p[2]-1)*100, 1), bear_days=int(b[0]-p[0]),
                        top_date=str(e.index[t2[0]].date()) if t2 and t2[1] == "top" else None, mult=round(t2[2]/b[2], 2) if t2 and t2[1] == "top" else None,
                        bull_days=int(t2[0]-b[0]) if t2 and t2[1] == "top" else None, bottom_confirmed=b[1] == "bottom", synthetic=bool(syn[b[0]])))
    legs = []
    for a, b in zip(piv[:-1], piv[1:]):
        if a[1] == "bottom":
            legs.append(dict(bottom_date=str(e.index[a[0]].date()), bottom=a[2], top_date=str(e.index[b[0]].date()), top=b[2], mult=b[2]/a[2], days=b[0]-a[0], confirmed=b[1] == "top"))
    return st, np.array(bear).reshape(-1, 2), np.array(bull).reshape(-1, 2), cyc, legs, piv

def simulate(sp, inits, n, H=2520, seed=101, floor=0.05, sig_cap=0.20):
    """대사이클 상태기계 경로모형. inits: d별 초기 상태(history()의 st). 각 d마다 다음 확정 극점 2개를 기록한다."""
    g, pool, P0, lev_a, lev_b, dyv, drift = sp["g"], sp["pool"], sp["st"]["P0"], sp["a"], sp["b"], sp["dy"], sp["drift"]
    rng = np.random.default_rng(seed)
    omega, rho, phi, alpha, gamma, beta, nu = g["omega"], g["rho"], g["phi"], g["alpha"], g["gamma"], g["beta"], g["nu"]
    sig2 = np.full(n, g["sig2_next"]); q = np.full(n, g["q_next"]); P = np.full(n, P0)
    mu_a = drift["m_a"] + drift["s_a"]*rng.standard_normal(n)
    conv = rng.random(n) < drift.get("p_arith", 0.5)
    ub = rng.random(n); bust = ub < drift.get("w_bust", 0.0); boom = ub > 1.0 - drift.get("w_boom", 0.0)
    D = rng.integers(drift.get("bust_min", 250), drift.get("bust_max", 500)+1, n)
    mu_bust = drift.get("mu_bust_log", -0.5)/252.0; mu_boom = drift.get("mu_boom_log", 0.5)/252.0
    lrv = drift["lr_var_ann"]; dy = dyv/252.0
    K = len(inits); cols = np.arange(n)
    phase = np.array([np.full(n, s["phase"], np.int8) for s in inits])
    ext = np.array([np.full(n, s["ext"]) for s in inits]); ext_t = np.array([np.full(n, s["ext_t"], np.int32) for s in inits])
    npv = np.zeros((K, n), np.int8)
    pv_p = np.full((K, 2, n), np.nan, np.float32); pv_t = np.zeros((K, 2, n), np.int32); pv_c = np.full((K, 2, n), -1, np.int32)
    s0 = inits[0]
    pre = np.full(n, s0["opp"])                      # 기본 d: 처음 극점을 깨기 전까지 반대쪽으로 간 최대 거리(확인선 표)
    for t in range(1, H+1):
        j = rng.integers(0, pool["n"], n)
        z = pool["z"][j]; elo = pool["e_lo"][j]; ehi = pool["e_hi"][j]
        sig = np.sqrt(sig2)
        mu_log = np.where(conv, mu_a - 0.5*sig2*252.0, mu_a - 0.5*lrv)/252.0
        if t <= 500:
            inb = (t <= D); mu_log = np.where(bust & inb, mu_bust, np.where(boom & inb, mu_boom, mu_log))
        eps = sig*z; r = mu_log + eps
        l = r - sig*elo; h = r + sig*ehi
        gc = np.maximum(1.0 + lev_a + lev_b*np.expm1(r) - dy, floor)
        glo = np.minimum(np.maximum(1.0 + lev_a + lev_b*np.expm1(l), floor*0.8), gc); ghi = np.maximum(1.0 + lev_a + lev_b*np.expm1(h), gc)
        Plow = P*glo; Phigh = P*ghi; P = P*gc
        z2 = z*z; u = (nu+1.0)*z2/((nu-2.0)+z2)*sig2
        qn = np.maximum(omega + rho*q + phi*(u - sig2), 1e-10)
        sn = np.clip(qn + alpha*(u - q) + gamma*((eps < 0)*u - 0.5*q) + beta*(sig2 - q), 0.05*qn, sig_cap**2)
        q = qn; sig2 = sn
        for k, s in enumerate(inits):
            d = s["d"]; um = 1.0/(1.0-d); act = npv[k] < 2; ph = phase[k].copy()
            if k == 0:
                alive = act & (npv[0] == 0) & (ext_t[0] <= 0)
                if s0["phase"] == 0:
                    a = alive & (Plow >= ext[0]); pre[a] = np.maximum(pre[a], Phigh[a])
                else:
                    a = alive & (Phigh <= ext[0]); pre[a] = np.minimum(pre[a], Plow[a])
            # 바닥 찾는 중
            p0 = act & (ph == 0)
            nl = p0 & (Plow < ext[k]); ext[k][nl] = Plow[nl]; ext_t[k][nl] = t
            cf_ = p0 & ~nl & (Phigh >= um*ext[k])
            if cf_.any():
                ii = cols[cf_]; jj = npv[k][cf_]
                pv_p[k, jj, ii] = ext[k][cf_]; pv_t[k, jj, ii] = ext_t[k][cf_]; pv_c[k, jj, ii] = t
                npv[k][cf_] += 1; phase[k][cf_] = 1; ext[k][cf_] = Phigh[cf_]; ext_t[k][cf_] = t
            # 고점 찾는 중
            p1 = act & (ph == 1)
            nh = p1 & (Phigh > ext[k]); ext[k][nh] = Phigh[nh]; ext_t[k][nh] = t
            ct = p1 & ~nh & (Plow <= (1.0-d)*ext[k])
            if ct.any():
                ii = cols[ct]; jj = npv[k][ct]
                pv_p[k, jj, ii] = ext[k][ct]; pv_t[k, jj, ii] = ext_t[k][ct]; pv_c[k, jj, ii] = t
                npv[k][ct] += 1; phase[k][ct] = 0; ext[k][ct] = Plow[ct]; ext_t[k][ct] = t
    # 10년 안에 첫 극점이 확정되지 않은 경로: 그때까지의 극값을 첫 극점 후보로 둔다(확정 아님)
    for k in range(K):
        m = npv[k] == 0
        pv_p[k, 0, m] = ext[k][m]; pv_t[k, 0, m] = ext_t[k][m]
    return dict(pv_p=pv_p, pv_t=pv_t, pv_c=pv_c, pre=pre, n=n)

def _kernel(rng, x, m):
    """과거 다리 표본 x에서 m개 재표집 + 로그 공간 커널 흔들기(integrate.py와 같은 폭)."""
    lx = np.log(x); c0 = 0.5*len(lx)**(-0.2)
    return np.exp(lx[rng.integers(0, len(lx), m)] + c0*(lx.std() if len(lx) > 1 else 0.1)*rng.standard_normal(m))

def combine(st, sim, k, bear, bull, rng):
    """첫 극점(지금 사이클의 극점)과 둘째 극점(그다음 반대 극점)의 가중 표본."""
    n = sim["n"]; ph = st["phase"]
    p1 = sim["pv_p"][k, 0].astype(float); t1 = sim["pv_t"][k, 0].astype(np.int64)
    p2 = sim["pv_p"][k, 1].astype(float); t2 = sim["pv_t"][k, 1].astype(np.int64); c2 = sim["pv_c"][k, 1] > 0
    held = t1 <= 0; ph_ = held.mean(); c1 = sim["pv_c"][k, 0] > 0
    # ② 과거 다리: 지금 사이클이 이미 지나온 깊이·기간보다 더 간 다리만 조건부로 사용
    if ph == 0:
        depth0 = 1 - st["ext"]/st["anchor"]; el0 = -st["anchor_t"]
        ok = (bear[:, 0] > depth0) & (bear[:, 1] > el0) if len(bear) else np.zeros(0, bool)
        legs = bear[ok]
    else:
        mult0 = st["ext"]/st["anchor"]; el0 = -st["anchor_t"]
        ok = (bull[:, 0] > mult0) & (bull[:, 1] > el0) if len(bull) else np.zeros(0, bool)
        legs = bull[ok]
    nh = int(n*0.5)
    if len(legs) >= 2:
        mag = _kernel(rng, legs[:, 0] if ph == 1 else 1 - legs[:, 0], nh); days = _kernel(rng, legs[:, 1], nh)
        if ph == 0:
            hp = np.minimum(st["anchor"]*np.minimum(mag, 1 - 1e-6), st["ext"]*(1 - 1e-9))
        else:
            hp = np.maximum(st["anchor"]*mag, st["ext"]*(1 + 1e-9))
        ht = np.maximum(st["anchor_t"] + np.round(days).astype(np.int64), 1)
        w_hist = W_HIST
    else:
        hp = np.zeros(0); ht = np.zeros(0, np.int64); w_hist = 0.0
    wp = np.where(held, ph_/max(held.sum(), 1), (1 - ph_)*(1 - w_hist)/max((~held).sum(), 1))
    wh = np.full(len(hp), (1 - ph_)*w_hist/max(len(hp), 1))
    P1 = np.concatenate([p1, hp]); T1 = np.concatenate([t1, ht]); W1 = np.concatenate([wp, wh]); H1 = np.concatenate([held, np.zeros(len(hp), bool)])
    C1 = np.concatenate([c1, np.ones(len(hp), bool)])          # 10년 안에 확정된 첫 극점(과거 다리 표본은 확정으로 본다)
    W1 = W1/W1.sum()
    # 둘째 극점: ① 경로모형의 다음 극점(확정된 경로) 50% + ② 첫 극점 표본 × 과거 반대 방향 다리 50%
    opp = bull if ph == 0 else bear
    w2p = np.where(c2, wp, 0.0); w2p = w2p/max(w2p.sum(), 1e-12)
    if len(opp) >= 2:
        m = len(P1); mag = _kernel(rng, opp[:, 0] if ph == 0 else 1 - opp[:, 0], m); days = _kernel(rng, opp[:, 1], m)
        q2 = P1*mag if ph == 0 else P1*np.minimum(mag, 1 - 1e-6); u2 = np.maximum(T1, 0) + np.round(days).astype(np.int64)
        wb = W1*C1; wb = wb/wb.sum()
        P2 = np.concatenate([p2[c2], q2[C1]]); T2 = np.concatenate([t2[c2], u2[C1]]); W2 = np.concatenate([(1 - W_HIST)*w2p[c2], W_HIST*wb[C1]])
    else:
        P2 = p2[c2]; T2 = t2[c2]; W2 = w2p[c2]
    W2 = W2/W2.sum()
    return dict(P1=P1, T1=T1, W1=W1, H1=H1, C1=C1, P2=P2, T2=T2, W2=W2, p_hold=float(W1[H1].sum()), p_hold_path=float(ph_),
                n_hist_legs=int(len(legs)), n_opp_legs=int(len(opp)), path_p1_med=float(po.wquant(p1[~held], np.ones((~held).sum()), 0.5)) if (~held).any() else None,
                hist_p1_med=float(np.median(hp)) if len(hp) else None, path_p2_med=float(po.wquant(p2[c2], w2p[c2], 0.5)) if c2.any() else None,
                hist_p2_med=float(po.wquant(q2[C1], wb[C1], 0.5)) if len(opp) >= 2 else None)

def d_(t): return po.date_of(t).strftime("%Y-%m-%d")

def year_windows():
    a = gl.ASOF
    return [("이미 형성(과거)", None, a), ("%d년 %d월" % (a.year, a.month), a, pd.Timestamp(year=a.year, month=12, day=31))] + \
           [("%d년" % y, pd.Timestamp("%d-12-31" % (y-1)), pd.Timestamp("%d-12-31" % y)) for y in range(a.year+1, a.year+7)] + \
           [("%d년 이후" % (a.year+7), pd.Timestamp("%d-12-31" % (a.year+6)), pd.Timestamp("2200-01-01"))]

def fmt_p(x): return ("$%.2f" % x) if x < 100 else ("$%.1f" % x) if x < 1000 else ("$%.0f" % x)

def cells_c(price, t, w, conf, edges, labels, wins, kind):
    """확정된 표본으로 셀표를 만들고, 10년 안에 확정되지 않은 몫은 따로 한 줄로 둔다."""
    mass = float(w[conf].sum()/w.sum())
    df, _, _ = po.cells(price[conf], t[conf], w[conf], edges, labels, wins, kind=kind)
    df["prob"] = df["prob"]*mass
    rows = df.to_dict("records")
    if mass < 0.9999:
        u = ~conf
        rows.append(dict(zone=-1, win=-1, zone_label="10년 안에 확정 안 됨", win_label="10년 뒤에도 진행 중", prob=1 - mass,
                         p_med=float(po.wquant(price[u], w[u], 0.5)), p_lo=float(po.wquant(price[u], w[u], 0.1)), p_hi=float(po.wquant(price[u], w[u], 0.9)),
                         t_med=2520.0, t_lo=2520.0, t_hi=2520.0, unconfirmed=True))
    return sorted(rows, key=lambda r: -r["prob"]), mass

def run(ticker):
    c = cf.CFG[ticker]; d0 = cf.BIG_D[ticker]; L = LEVN.get(ticker, 1)
    e = cy.extended_etf(ticker, c["U"], L, tr_basis=c.get("tr_basis", False))
    ds = [d0, round(d0 - D_SENS, 3), round(d0 + D_SENS, 3)]
    H = [history(e, d) for d in ds]
    inits = [h[0] for h in H]; st, bear, bull, cyc, legs, piv = H[0]
    sp = cf.build_spec(ticker)
    sim = simulate(sp, inits, n=S.PATHS)
    rng = np.random.default_rng(7)
    R = [combine(inits[k], sim, k, H[k][1], H[k][2], rng) for k in range(len(ds))]
    r = R[0]; ph = st["phase"]; P_NOW = float(sp["st"]["P0"])
    ATH = float(e["High"].max())
    n_bottoms_1990 = sum(1 for p in piv if p[1].startswith("bottom") and e.index[p[0]].year >= 1990 and not p[1].endswith("?"))
    # ---- 순위 셀
    ratio_b = (1 - d0)**(1/3); ratio_t = (1/(1 - d0))**0.5
    if ph == 0:
        L0 = st["ext"]
        bedge = [L0*ratio_b**i for i in range(0, 9)]
        bl = ["%s (유지)" % fmt_p(L0)] + ["%s~%s" % (fmt_p(bedge[i]), fmt_p(bedge[i-1])) for i in range(1, len(bedge))] + ["%s 미만" % fmt_p(bedge[-1])]
        bp = np.where(r["H1"], L0, np.minimum(r["P1"], L0*(1 - 1e-9)))
        cb, m1 = cells_c(bp, r["T1"], r["W1"], r["C1"], bedge, bl, po.half_windows(n_h=7, n_years=2), "bottom")
        tedge = ATH*ratio_t**np.arange(-10, 6).astype(float)
        tl = ["%s 미만" % fmt_p(tedge[0])] + ["%s~%s" % (fmt_p(tedge[i]), fmt_p(tedge[i+1])) for i in range(len(tedge)-1)] + ["%s 이상" % fmt_p(tedge[-1])]
        ct = po.cells(r["P2"], r["T2"], r["W2"], tedge, tl, year_windows(), kind="top")[0].to_dict("records")
        BP, BT, BW, TP, TT, TW = bp[r["C1"]], r["T1"][r["C1"]], r["W1"][r["C1"]], r["P2"], r["T2"], r["W2"]
    else:
        T0 = st["ext"]
        tedge = [T0*(1 + 1e-6)] + [T0*ratio_t**i for i in range(1, 9)]
        tl = ["%s (유지)" % fmt_p(T0)] + ["%s~%s" % (fmt_p(tedge[i-1] if i > 1 else T0), fmt_p(tedge[i])) for i in range(1, len(tedge))] + ["%s 이상" % fmt_p(tedge[-1])]
        tp = np.where(r["H1"], T0, np.maximum(r["P1"], T0*(1 + 1e-5)))
        ct, m1 = cells_c(tp, r["T1"], r["W1"], r["C1"], tedge, tl, po.half_windows(n_h=7, n_years=2), "top")
        bedge = [P_NOW*ratio_b**i for i in range(-4, 12)]
        bl = ["%s 이상" % fmt_p(bedge[0])] + ["%s~%s" % (fmt_p(bedge[i]), fmt_p(bedge[i-1])) for i in range(1, len(bedge))] + ["%s 미만" % fmt_p(bedge[-1])]
        cb = po.cells(r["P2"], r["T2"], r["W2"], bedge, bl, year_windows(), kind="bottom")[0].to_dict("records")
        BP, BT, BW, TP, TT, TW = r["P2"], r["T2"], r["W2"], tp[r["C1"]], r["T1"][r["C1"]], r["W1"][r["C1"]]
    Q = [0.1, 0.25, 0.5, 0.75, 0.9]
    q = lambda x, w: po.wquant(x, w, Q)
    qb, qbt, qt, qtt = q(BP, BW), q(BT, BW), q(TP, TW), q(TT, TW)
    res = dict(ticker=ticker, generic=True, d=d0, phase=ph, state=st, p_hold=r["p_hold"]*100, p_hold_path=r["p_hold_path"]*100, now=P_NOW, ath=ATH,
               n_bottoms_since_1990=n_bottoms_1990, n_hist_legs=r["n_hist_legs"], n_opp_legs=r["n_opp_legs"],
               bottom_cells=cb[:12], top_cells=ct[:12], p_first_unconfirmed=(1 - m1)*100,
               bottom_q=dict(zip(["10", "25", "50", "75", "90"], np.round(qb, 4).tolist())), bottom_date_q=dict(zip(["10", "25", "50", "75", "90"], [d_(x) for x in qbt])),
               top_q=dict(zip(["10", "25", "50", "75", "90"], np.round(qt, 4).tolist())), top_date_q=dict(zip(["10", "25", "50", "75", "90"], [d_(x) for x in qtt])),
               p_top_ge_ath=float(TW[TP >= ATH].sum()/TW.sum()*100), p_top_lt_now=float(TW[TP < P_NOW].sum()/TW.sum()*100), cycles=cyc)
    first_P, first_T, first_W = (BP, BT, BW) if ph == 0 else (TP, TT, TW)
    res["first_by_date"] = [dict(date=x, p=round(float(first_W[first_T <= po.t_of(x)].sum()*100), 1)) for x in
                            [gl.ASOF.strftime("%Y-%m-%d")] + [(gl.ASOF + pd.DateOffset(months=m)).strftime("%Y-%m-%d") for m in (3, 6, 9, 12, 18, 24, 36, 60)]]
    # 확인선: 처음 극점을 깨기 전에 이 가격에 닿으면 그 극점이 확정될 확률 (경로모형)
    pre = sim["pre"]; held = sim["pv_t"][0, 0] <= 0
    if ph == 0:
        lv = np.geomspace(max(P_NOW, st["opp"])*1.0001, st["ext"]/(1 - d0), 7)
        res["confirm"] = [dict(level=float(K), p_reach=float((pre >= K).mean()*100), p_hold_given=float(held[pre >= K].mean()*100) if (pre >= K).any() else None) for K in lv]
        res["touch"] = [dict(level=float(x), p=float(r["W1"][bp <= x].sum()*100)) for x in st["ext"]*ratio_b**np.arange(0, 9)]
    else:
        lv = np.geomspace(min(P_NOW, st["opp"])*0.9999, st["ext"]*(1 - d0), 7)
        res["confirm"] = [dict(level=float(K), p_reach=float((pre <= K).mean()*100), p_hold_given=float(held[pre <= K].mean()*100) if (pre <= K).any() else None) for K in lv]
        res["touch"] = [dict(level=float(x), p=float(BW[BP <= x].sum()*100)) for x in st["ext"]*(1 - d0)*ratio_b**np.arange(0, 9)]
    f1, f2 = ("다음 대바닥 중앙", "다음 대고점 중앙") if ph == 0 else ("대고점 중앙", "다음 대바닥 중앙")
    res["methods"] = [
        {"method": "① 경로모형", "이미 형성 %": round(r["p_hold_path"]*100, 1), f1 + "(새로 생길 때)": r["path_p1_med"], f2: r["path_p2_med"]},
        {"method": "② 과거 대사이클(조건부 %d·%d개 다리)" % (r["n_hist_legs"], r["n_opp_legs"]), "이미 형성 %": None, f1 + "(새로 생길 때)": r["hist_p1_med"], f2: r["hist_p2_med"]},
        {"method": "결합(반반)", "이미 형성 %": round(r["p_hold"]*100, 1), f1 + "(새로 생길 때)": float(po.wquant(r["P1"][~r["H1"]], r["W1"][~r["H1"]], 0.5)) if (~r["H1"]).any() else None,
         f2: float(po.wquant(TP, TW, 0.5)) if ph == 0 else float(po.wquant(BP, BW, 0.5))},
    ]
    sens = []
    for k, dd in enumerate(ds):
        rk = R[k]; s = inits[k]
        sp2 = po.wquant(rk["P2"], rk["W2"], 0.5) if len(rk["P2"]) else None
        sens.append(dict(variant=("기준 " if k == 0 else "") + "d=%.0f%%" % (dd*100), state=("하락 중(대바닥 대기)" if s["phase"] == 0 else "상승 중(대고점 대기)"),
                         extreme=s["ext"], extreme_date=s["ext_date"], p_hold=rk["p_hold"]*100, next_med=float(sp2) if sp2 is not None else None,
                         n_bottoms_since_1990=sum(1 for p in H[k][5] if p[1] == "bottom" and e.index[p[0]].year >= 1990)))
    res["sensitivity"] = sens
    json.dump(res, open(f"{S.OUT}/integrated_{ticker}.json", "w"), ensure_ascii=False, indent=1, default=float)
    pd.DataFrame(legs).to_csv(f"{S.OUT}/big_legs_{ticker}.csv", index=False)
    print(ticker, "phase", ph, "ext", st["ext"], st["ext_date"], "p_hold %.1f (path %.1f)" % (res["p_hold"], res["p_hold_path"]),
          "| bottom q", res["bottom_q"], res["bottom_date_q"]["50"], "| top q", res["top_q"], res["top_date_q"]["50"], "| big bottoms since 1990:", n_bottoms_1990,
          "| sens", [(x["variant"], x["state"], round(x["p_hold"], 1)) for x in sens], flush=True)
    return res

if __name__ == "__main__":
    for t in sys.argv[1:]: run(t)
