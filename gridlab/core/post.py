
# post.py — post-processing: blended hold probability, M4 (historical-cycle) top model, scenario cells & rankings
import sys, pickle, json
from .. import settings as S
import numpy as np, pandas as pd
from . import gridlib as gl, config as cf, cycles as cy

_FD = None
def fdays():
    global _FD
    if _FD is None: _FD = gl.future_trading_days(gl.ASOF, 9000)
    return _FD
_HIST = None
def date_of(t, Uname="SPX"):
    """trading-day offset -> Timestamp (t<=0 past; t>=1 future)"""
    global _HIST
    if _HIST is None: _HIST = gl.build_underlyings()["SPX"].index
    t = int(round(float(t)))
    if t >= 1: return fdays()[min(t, len(fdays()))-1]
    return _HIST[len(_HIST)-1+t]
def t_of(date):
    """Timestamp -> trading-day offset (future)"""
    fd = fdays(); return int(np.searchsorted(fd.values, np.datetime64(pd.Timestamp(date)), side="right"))   # number of trading days <= date

def wquant(x, w, qs):
    x = np.asarray(x, dtype=float); w = np.asarray(w, dtype=float)
    o = np.argsort(x); x = x[o]; w = w[o]; cw = np.cumsum(w); cw = cw/cw[-1]
    return np.interp(qs, cw, x)

# 바닥 '핵심 범위'(2026-12-10 Hee "범위가 너무 넓어", docs/range_narrow_plan.md).
# 순차 백테스트에서 가운데 50%(분위수 0.25~0.75)는 실제 바닥을 74~78%나 담아 쓸데없이 넓었다.
# 바닥 전체: 가운데 0.35~0.65가 실제 57~62%를 담음(4개 묶음 모두 합격). 새 저점이 나온다면: 확률 50%를 담는 가장 짧은 구간이 실제 50~63%.
CORE_BOTTOM_C = 0.15          # 바닥 전체: 분위수 0.5±0.15
CORE_NEWLOW_M = 0.50          # 새 저점이 나온다면: 확률 0.50을 담는 가장 짧은 구간(로그 가격)

def short_interval(x, w, m):
    """가중 표본에서 확률 m을 담는 가장 짧은 구간(로그 가격 기준) [lo, hi]."""
    x = np.asarray(x, dtype=float); w = np.asarray(w, dtype=float)
    o = np.argsort(x); lx = np.log(np.maximum(x[o], 1e-12)); c = np.cumsum(w[o]); c = c/c[-1]
    c0 = np.concatenate([[0.0], c[:-1]])
    j = np.searchsorted(c, c0 + m - 1e-12, side="left"); ok = j < len(lx)
    i = np.nonzero(ok)[0]; j = j[ok]
    k = int(np.argmin(lx[j] - lx[i]))
    return [float(np.exp(lx[i[k]])), float(np.exp(lx[j[k]]))]

def core_bottom(x, w):
    return [float(v) for v in wquant(x, w, [0.5 - CORE_BOTTOM_C, 0.5 + CORE_BOTTOM_C])]

def load_sim(ticker, tag=""):
    return pickle.load(open(f"{S.OUT}/sim_{ticker}{tag}.pkl", "rb"))

def legs_for(ticker):
    c = cf.CFG[ticker]; L = cf.LEVN.get(ticker, 1)
    U = gl.build_underlyings()
    e = cy.extended_etf(ticker, c["U"], L, tr_basis=c.get("tr_basis", False))
    tab = cy.cycle_table(U[c["U"]]["idx"], e, c["theta"])
    return tab

def m4_sample(bottom_price, bottom_t, legs, rng, min_days=3):
    d = legs.dropna(subset=["etf_mult"])
    d = d[d["peak_confirmed"] == True]
    lm = np.log(d["etf_mult"].values.astype(float)); ld = np.log(np.maximum(d["etf_bull_days"].values.astype(float), min_days))
    n = len(lm); c = 0.5*n**(-0.2)
    j = rng.integers(0, n, len(bottom_price))
    e1 = rng.standard_normal(len(bottom_price)); e2 = rng.standard_normal(len(bottom_price))
    m = np.exp(lm[j] + c*lm.std()*e1); dd = np.exp(ld[j] + c*ld.std()*e2)
    m = np.maximum(m, 1.0/(1-0.0))  # multiple >= 1
    return bottom_price*m, bottom_t + np.maximum(np.round(dd), 1).astype(np.int64), n

def quarter_windows(first_label_rest=True, n_q=5, halves_after=2, asof=gl.ASOF):
    """calendar windows for bottom: rest of current quarter, next n_q-1 quarters, then half-years, then open-ended"""
    wins = [("이미 형성(과거)", None, pd.Timestamp(asof))]
    q_end = (pd.Timestamp(asof) + pd.offsets.QuarterEnd(0))
    start = pd.Timestamp(asof)
    lab = "%d년 %d월(잔여)" % (asof.year, asof.month) if (q_end - asof).days < 45 else "%dQ%d(잔여)" % (asof.year, asof.quarter)
    wins.append((lab, start, q_end)); start = q_end
    for i in range(n_q-1):
        e = start + pd.offsets.QuarterEnd(1)
        wins.append(("%d년 %d분기" % (e.year, e.quarter), start, e)); start = e
    for i in range(halves_after):
        e = start + pd.offsets.QuarterEnd(2)
        wins.append(("%d년 %s반기" % (e.year, "상" if e.month == 6 else "하"), start, e)); start = e
    wins.append(("%d년 이후" % (start.year+1 if start.month == 12 else start.year), start, pd.Timestamp("2200-01-01")))
    return wins

def half_windows(n_h=7, n_years=0, asof=gl.ASOF):
    wins = [("이미 형성(과거)", None, pd.Timestamp(asof))]
    start = pd.Timestamp(asof)
    h_end = pd.Timestamp(year=asof.year, month=6, day=30) if asof.month <= 6 else pd.Timestamp(year=asof.year, month=12, day=31)
    if (h_end - asof).days < 60:
        lab = "%d년 %d월(잔여)" % (asof.year, asof.month)
    else: lab = "%d년 %s반기(잔여)" % (asof.year, "상" if h_end.month == 6 else "하")
    wins.append((lab, start, h_end)); start = h_end
    for i in range(n_h-1):
        e = start + pd.offsets.QuarterEnd(2)
        wins.append(("%d년 %s반기" % (e.year, "상" if e.month == 6 else "하"), start, e)); start = e
    for i in range(n_years):
        e = pd.Timestamp(year=start.year+1, month=12, day=31)
        wins.append(("%d년" % e.year, start, e)); start = e
    wins.append(("%d년 이후" % (start.year+1), start, pd.Timestamp("2200-01-01")))
    return wins

def window_index(t, wins):
    """t: array of trading-day offsets. returns window index per element"""
    t = np.asarray(t)
    edges = [0]  # t<=0 -> window 0
    for (lab, s, e) in wins[1:]:
        edges.append(t_of(e))
    edges = np.array(edges)
    return np.searchsorted(edges, t, side="left").clip(0, len(wins)-1)   # t<=edges[0]=0 ->0 ; (0, t_of(e1)] ->1 ...

def cells(price, t, w, zone_edges_desc, zone_labels, wins, kind="bottom"):
    """joint probability table of (price zone x date window). zone_edges_desc: descending edges for bottom (zone k: edges[k] <= p < edges[k-1]) or ascending for top."""
    price = np.asarray(price, dtype=float); w = np.asarray(w, dtype=float); w = w/w.sum()
    wi = window_index(t, wins)
    if kind == "bottom":
        ed = np.asarray(zone_edges_desc)            # descending: e0 > e1 > ...
        zi = np.searchsorted(-ed, -price, side="left")   # p >= e0 -> 0 ; e1 <= p < e0 -> 1 ...
    else:
        ed = np.asarray(zone_edges_desc)            # ascending edges
        zi = np.searchsorted(ed, price, side="right")    # p < e0 -> 0 ; e0 <= p < e1 -> 1 ...
    rows = []
    nz = len(zone_labels); nw = len(wins)
    for a in range(nz):
        for b in range(nw):
            m = (zi == a) & (wi == b)
            pr = w[m].sum()
            if pr <= 0: continue
            rows.append(dict(zone=a, win=b, zone_label=zone_labels[a], win_label=wins[b][0], prob=pr,
                             p_med=float(wquant(price[m], w[m], 0.5)), p_lo=float(wquant(price[m], w[m], 0.1)), p_hi=float(wquant(price[m], w[m], 0.9)),
                             t_med=float(wquant(np.asarray(t)[m], w[m], 0.5)), t_lo=float(wquant(np.asarray(t)[m], w[m], 0.1)), t_hi=float(wquant(np.asarray(t)[m], w[m], 0.9))))
    df = pd.DataFrame(rows).sort_values("prob", ascending=False).reset_index(drop=True)
    return df, zi, wi

def marg(idx, w, labels):
    w = np.asarray(w)/np.sum(w)
    return pd.DataFrame({"label": labels, "prob": [w[idx == k].sum() for k in range(len(labels))]})

def kde_mode_2d(logp, t, w, nb=(80, 80), t_max=None, smooth=2.0):
    """joint mode of (log price, t) for the continuous part via smoothed 2D histogram"""
    from scipy.ndimage import gaussian_filter
    logp = np.asarray(logp); t = np.asarray(t, dtype=float); w = np.asarray(w)
    if t_max is None: t_max = np.quantile(t, 0.98)
    m = t <= t_max
    H, xe, ye = np.histogram2d(logp[m], t[m], bins=nb, weights=w[m])
    Hs = gaussian_filter(H, smooth)
    i, j = np.unravel_index(np.argmax(Hs), Hs.shape)
    return float(np.exp(0.5*(xe[i]+xe[i+1]))), float(0.5*(ye[j]+ye[j+1]))
