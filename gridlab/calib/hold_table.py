"""지금 위치를 반영한 과거 비율(표). 계획: docs/state_table_plan.md, 결과: docs/state_table_result.md.

분기급: 그날까지의 자료로 본 상태(engine.initial_state와 같은 정의)마다
  · 하락·조정 상태(mode 0)면  x = 저점에서 확정선까지 온 비율(로그 기준, 0~1)  →  '이 저점이 끝내 지켜졌나'(backtest.realized_pivots의 r_hold_i와 같은 정의)
  · 고점 대비 조정 상태(forced)면 z = 고점에서 분기급 하락 확정선까지 내려온 비율  →  '이 조정이 분기급 하락으로 확정됐나'
대단위급: big_generic.zigzag와 같은 정의(ETF 장중 가격, 하락폭 d)로 하락 중이면 x, 상승 중이면 z.

표 = 과거에 같은 구간(x 또는 z)에 있었던 날들 가운데 결과가 1이었던 비율(그 날짜 수로 가중),
     계열 값은 여러 계열을 모은 값 쪽으로 M_PRIOR건만큼 당기고, 구간이 올라갈수록 줄지 않게(단조) 고른 뒤, 구간 가운데 사이를 직선으로 잇는다.
쓸 수 있는 과거 = 극점 날짜가 기준일보다 GAP_DAYS일 이상 앞서고, 결과가 기준일 전에 확정된 것만.
"""
import numpy as np, pandas as pd
from numba import njit

EDGES = np.array([0.0, 0.02, 0.10, 0.20, 0.30, 0.40, 0.50, 0.60, 0.70, 0.80, 0.90, 1.0000001])
CENTERS = np.array([0.0, 0.06, 0.15, 0.25, 0.35, 0.45, 0.55, 0.65, 0.75, 0.85, 0.95])
NB = len(CENTERS)
M_PRIOR = 40          # 계열 값을 모음 값 쪽으로 당기는 무게(극점 수)
GAP_DAYS = 365        # 극점 날짜가 기준일보다 이만큼 앞선 것만 씀(빨리 깨진 것만 먼저 들어오는 치우침을 막음)
MIN_POOL = 30         # 모음의 극점이 이보다 적으면 예측하지 않음
MIN_HIST = 900        # 계열 시작 뒤 이만큼 지난 날부터(backtest.run_instances와 같음)
DEPTH_EDGES = np.array([0.0, 0.10, 0.25, 0.50, 0.75])   # 조정(F) 상태를 나누는 조정 깊이 칸(고점→조정 저점 로그 하락폭 ÷ k). 계획서 7절


def depth_class(dep):
    return np.clip(np.searchsorted(DEPTH_EDGES, dep, side="left") - 1, 0, len(DEPTH_EDGES) - 1)


# ---------------------------------------------------------------- 상태 추적 (분기급)
@njit(cache=True)
def track_q(v, eL, theta):
    """v: 기초지수 종가 수준, eL: ETF 장중 저가. 날마다 engine.initial_state(force_down=True)와 같은 상태를 낸다.
    반환: m(-1 없음/0 하락·조정/1 상승 최고가), forced, peak_i, trough_i(종가 저점), xi(ETF 장중 저점 날), X(그 값), x(0~1), z(조정이면 0~1, 아니면 nan)"""
    n = len(v); k = -np.log(1.0 - theta)
    m = np.full(n, -1, np.int8); forced = np.zeros(n, np.bool_)
    peak_i = np.full(n, -1, np.int64); trough_i = np.full(n, -1, np.int64); xi = np.full(n, -1, np.int64)
    X = np.full(n, np.nan); x = np.full(n, np.nan); z = np.full(n, np.nan)
    mode = 0                                  # 0 없음, 1 down, 2 up
    hi = v[0]; lo = v[0]; hi_i = 0; lo_i = 0; last_peak = -1
    runL = np.inf; runL_i = -1                # hi_i 다음 날부터의 ETF 장중 저가 최저
    runC = v[0]; runC_i = 0                   # hi_i(포함)부터의 종가 최저(첫 번째)
    for i in range(n):
        val = v[i]; new_hi = False
        if mode == 0:
            if val > hi: hi = val; hi_i = i; new_hi = True
            if val < lo: lo = val; lo_i = i
            if val <= hi * (1 - theta): mode = 1; last_peak = hi_i; lo = val; lo_i = i
            elif val >= lo / (1 - theta): mode = 2; hi = val; hi_i = i; new_hi = True
        elif mode == 1:
            if val < lo: lo = val; lo_i = i
            elif val >= lo / (1 - theta): mode = 2; hi = val; hi_i = i; new_hi = True
        else:
            if val > hi: hi = val; hi_i = i; new_hi = True
            elif val <= hi * (1 - theta): mode = 1; last_peak = hi_i; lo = val; lo_i = i
        if new_hi:
            runL = np.inf; runL_i = -1; runC = val; runC_i = i
        else:
            if eL[i] < runL: runL = eL[i]; runL_i = i
            if val < runC: runC = val; runC_i = i
        if mode == 1:
            pk = last_peak; tr = lo_i; fz = False
        elif mode == 2 and val < v[hi_i] * (1 - 1e-9):
            pk = hi_i; tr = runC_i; fz = True
        elif mode == 2:
            m[i] = 1; peak_i[i] = hi_i; continue
        else:
            continue
        if runL_i < 0: continue
        m[i] = 0; forced[i] = fz; peak_i[i] = pk; trough_i[i] = tr; xi[i] = runL_i; X[i] = runL
        Uext = np.log(v[tr] / val); Upeak = np.log(v[pk] / val)
        conf = min(Uext + k, Upeak)
        den = conf - Uext
        x[i] = min(max(-Uext / den, 0.0), 1.0) if den > 0 else 0.0
        if fz: z[i] = min(max(Upeak / k, 0.0), 1.0)
    return m, forced, peak_i, trough_i, xi, X, x, z


@njit(cache=True)
def resolve_q(v, eL, theta, m, peak_i, trough_i, X):
    """날마다 '이 저점이 지켜졌나'(1/0, 미확정 -1)와 확정된 날. backtest.realized_pivots의 첫 꼭짓점 판정과 같다:
    ETF 장중 저가가 X 아래로 가면 0, 그 전에 기초지수 종가가 min(종가 저점 + k, 직전 고점) 이상이면 1."""
    n = len(v); k = -np.log(1.0 - theta)
    y = np.full(n, -1, np.int8); res = np.full(n, -1, np.int64)
    for i in range(n):
        if m[i] != 0: continue
        Uext = np.log(v[trough_i[i]] / v[i]); Upeak = np.log(v[peak_i[i]] / v[i]); Xi = X[i]
        for t in range(i + 1, n):
            if eL[t] < Xi:
                y[i] = 0; res[i] = t; break
            lu = np.log(v[t] / v[i])
            if lu < Uext: Uext = lu
            elif lu >= min(Uext + k, Upeak):
                y[i] = 1; res[i] = t; break
    return y, res


@njit(cache=True)
def resolve_top(v, theta, m, forced, peak_i):
    """고점 대비 조정 상태의 날마다 '이 조정이 분기급 하락으로 확정됐나'(1/0, 미확정 -1)와 확정된 날.
    종가가 고점×(1-θ) 이하로 먼저 가면 1, 고점을 먼저 넘으면 0 (gridlib.zigzag와 같은 규칙)."""
    n = len(v); y = np.full(n, -1, np.int8); res = np.full(n, -1, np.int64)
    for i in range(n):
        if m[i] != 0 or not forced[i]: continue
        pk = v[peak_i[i]]
        for t in range(i + 1, n):
            if v[t] > pk:
                y[i] = 0; res[i] = t; break
            if v[t] <= pk * (1 - theta):
                y[i] = 1; res[i] = t; break
    return y, res


# ---------------------------------------------------------------- 상태 추적 (대단위급)
@njit(cache=True)
def track_big(lo, hi, cl, d):
    """big_generic.zigzag와 같은 규칙(ETF 장중 저가·고가, 하락폭 d, 상승 배수 1/(1-d))의 날마다 상태.
    반환: ph(-1 없음/0 하락 중/1 상승 중), ext_i(진행 중인 극점 날), x(하락 중: 저점에서 확정선까지 온 비율), z(상승 중: 고점에서 확정선까지 내려온 비율)"""
    n = len(lo); up = 1.0 / (1.0 - d); ku = np.log(up)
    ph = np.full(n, -1, np.int8); ext_i = np.full(n, -1, np.int64); x = np.full(n, np.nan); z = np.full(n, np.nan)
    mode = 0; mn = lo[0]; mn_i = 0; mx = hi[0]; mx_i = 0
    for i in range(n):
        if mode == 0:
            if hi[i] > mx: mx = hi[i]; mx_i = i
            if lo[i] < mn: mn = lo[i]; mn_i = i
            if lo[i] <= (1 - d) * mx and mx_i < i: mode = 1; mn = lo[i]; mn_i = i
            elif hi[i] >= up * mn and mn_i < i: mode = 2; mx = hi[i]; mx_i = i
        elif mode == 1:
            if lo[i] < mn: mn = lo[i]; mn_i = i
            elif hi[i] >= up * mn: mode = 2; mx = hi[i]; mx_i = i
        else:
            if hi[i] > mx: mx = hi[i]; mx_i = i
            elif lo[i] <= (1 - d) * mx: mode = 1; mn = lo[i]; mn_i = i
        if mode == 1:
            ph[i] = 0; ext_i[i] = mn_i; x[i] = min(max(np.log(cl[i] / mn) / ku, 0.0), 1.0)
        elif mode == 2:
            ph[i] = 1; ext_i[i] = mx_i; z[i] = min(max(np.log(mx / cl[i]) / ku, 0.0), 1.0)
    return ph, ext_i, x, z


@njit(cache=True)
def resolve_big(lo, hi, d, ph, ext_i):
    """하락 중인 날: 지금 저점이 깨지기 전에 1/(1-d)배 오르면 1(대바닥 확정), 먼저 깨지면 0.
    상승 중인 날: 지금 고점을 넘기 전에 d만큼 떨어지면 1(대고점 확정), 먼저 넘으면 0. 같은 날이면 big_generic.zigzag의 순서(극점 갱신 먼저)."""
    n = len(lo); up = 1.0 / (1.0 - d)
    y = np.full(n, -1, np.int8); res = np.full(n, -1, np.int64)
    for i in range(n):
        if ph[i] == 0:
            mn = lo[ext_i[i]]
            for t in range(i + 1, n):
                if lo[t] < mn:
                    y[i] = 0; res[i] = t; break
                if hi[t] >= up * mn:
                    y[i] = 1; res[i] = t; break
        elif ph[i] == 1:
            mx = hi[ext_i[i]]
            for t in range(i + 1, n):
                if hi[t] > mx:
                    y[i] = 0; res[i] = t; break
                if lo[t] <= (1 - d) * mx:
                    y[i] = 1; res[i] = t; break
    return y, res


# ---------------------------------------------------------------- 날짜별 기록 만들기
def etf_frame_1x(U):
    """backtest.run_instances의 1배 틀과 같다(기초지수 수준 + 그 지수의 장중 폭)."""
    idx = U["idx"]
    lo = idx * np.exp(U["lo"].where(U["valid"], np.minimum(U["logr"], 0)) - U["logr"])
    hi = idx * np.exp(U["hi"].where(U["valid"], np.maximum(U["logr"], 0)) - U["logr"])
    return pd.DataFrame({"Close": idx, "Low": np.minimum(lo, idx), "High": np.maximum(hi, idx)})


def frame_for(U, L, rf=None):
    if L == 1: return etf_frame_1x(U)
    from ..core import backtest as bt
    return bt.synth_lev(U, rf, L=float(L))[["Close", "Low", "High"]]


def _bucket(x):
    return np.clip(np.searchsorted(EDGES, x, side="right") - 1, 0, NB - 1)


def days_q(name, U, theta, L=1, rf=None, min_hist=MIN_HIST, split_f=False):
    """한 계열의 분기급 날짜별 기록. kind 'B'(바닥: 하락·조정 상태의 모든 날), 'T'(조정이 하락으로 확정되나: 조정 상태의 날)."""
    e = frame_for(U, L, rf); v = U["idx"].values.astype(np.float64); eL = e["Low"].values.astype(np.float64)
    m, forced, peak_i, trough_i, xi, X, x, z = track_q(v, eL, theta)
    y, res = resolve_q(v, eL, theta, m, peak_i, trough_i, X)
    yT, resT = resolve_top(v, theta, m, forced, peak_i)
    dates = U.index.values.astype("datetime64[D]"); n = len(v); ii = np.arange(n)
    wk = pd.DatetimeIndex(U.index).to_period("W").asi8; snap = np.r_[wk[1:] != wk[:-1], True]
    ok = (m == 0) & (ii >= min_hist); k = -np.log(1.0 - theta)
    dep = np.log(v[np.maximum(peak_i, 0)] / v[np.maximum(trough_i, 0)]) / k
    md = np.where(forced, "F", "C").astype(object)
    if split_f: md = np.where(forced, np.char.add("F", depth_class(dep).astype(str)), "C").astype(object)
    B = pd.DataFrame({"fam": name, "i": ii[ok], "date": dates[ok], "mode": md[ok], "dep": dep[ok], "s": x[ok], "b": _bucket(x[ok]),
                      "y": y[ok], "ext": dates[xi[ok]], "eid": peak_i[ok] * 100000 + xi[ok], "snap": snap[ok],
                      "res": np.where(res[ok] >= 0, dates[np.maximum(res[ok], 0)], np.datetime64("NaT", "D"))})
    ok = (m == 0) & forced & (ii >= min_hist)
    T = pd.DataFrame({"fam": name, "i": ii[ok], "date": dates[ok], "mode": "F", "s": z[ok], "b": _bucket(z[ok]),
                      "y": yT[ok], "ext": dates[peak_i[ok]], "eid": peak_i[ok].astype(np.int64), "snap": snap[ok],
                      "res": np.where(resT[ok] >= 0, dates[np.maximum(resT[ok], 0)], np.datetime64("NaT", "D"))})
    return B, T


def days_big(name, e, d, min_hist=MIN_HIST):
    """한 계열의 대단위급 날짜별 기록. e: Close/Low/High. 'B' 하락 중인 날(대바닥), 'T' 상승 중인 날(대고점)."""
    lo = e["Low"].values.astype(np.float64); hi = e["High"].values.astype(np.float64); cl = e["Close"].values.astype(np.float64)
    ph, ext_i, x, z = track_big(lo, hi, cl, d); y, res = resolve_big(lo, hi, d, ph, ext_i)
    dates = e.index.values.astype("datetime64[D]"); n = len(lo); ii = np.arange(n)
    wk = pd.DatetimeIndex(e.index).to_period("W").asi8; snap = np.r_[wk[1:] != wk[:-1], True]
    out = []
    for code, s in ((0, x), (1, z)):
        ok = (ph == code) & (ii >= min_hist)
        out.append(pd.DataFrame({"fam": name, "i": ii[ok], "date": dates[ok], "mode": "C", "s": s[ok], "b": _bucket(s[ok]), "y": y[ok],
                                 "ext": dates[ext_i[ok]], "eid": ext_i[ok].astype(np.int64), "snap": snap[ok],
                                 "res": np.where(res[ok] >= 0, dates[np.maximum(res[ok], 0)], np.datetime64("NaT", "D"))}))
    return out[0], out[1]


# ---------------------------------------------------------------- 표
def pav(vals, w):
    """줄지 않게 고르기(가중 isotonic). nan은 건너뛰고 나중에 이웃 값으로 채운다."""
    v = np.asarray(vals, float).copy(); w = np.asarray(w, float).copy(); ok = np.isfinite(v) & (w > 0)
    if ok.sum() == 0: return np.full(len(v), np.nan)
    idx = np.where(ok)[0]; bv = list(v[idx]); bw = list(w[idx]); bn = [1] * len(idx); j = 0
    while j < len(bv) - 1:
        if bv[j] > bv[j + 1] + 1e-12:
            tw = bw[j] + bw[j + 1]; bv[j] = (bv[j] * bw[j] + bv[j + 1] * bw[j + 1]) / tw; bw[j] = tw; bn[j] += bn[j + 1]
            del bv[j + 1], bw[j + 1], bn[j + 1]
            if j > 0: j -= 1
        else: j += 1
    out = np.full(len(v), np.nan); p = 0
    for val, cnt in zip(bv, bn):
        out[idx[p:p + cnt]] = val; p += cnt
    if (~ok).any(): out[~ok] = np.interp(np.where(~ok)[0], idx, out[idx])
    return out


class Agg:
    """극점 단위 합계를 쓸 수 있게 되는 날짜 순으로 쌓아 가는 누적기. 줄 = (계열, 극점, 상태, 구간)의 날짜 수 d와 결과 합 ys."""
    def __init__(self, days):
        d = days[days["y"] >= 0]
        g = d.groupby(["fam", "eid", "mode", "b"], sort=False).agg(d=("y", "size"), ys=("y", "sum"), ext=("ext", "first"), res=("res", "max")).reset_index()
        ev = g.groupby(["fam", "eid"], sort=False).agg(ext=("ext", "min"), res=("res", "max")).reset_index()
        ev["avail"] = np.maximum(ev["ext"].values.astype("datetime64[D]") + np.timedelta64(GAP_DAYS, "D"), ev["res"].values.astype("datetime64[D]") + np.timedelta64(1, "D"))
        g = g.merge(ev[["fam", "eid", "avail"]], on=["fam", "eid"]).sort_values(["avail", "fam", "eid"]).reset_index(drop=True)
        self.fams = sorted(g["fam"].unique()); self.fi = {f: k for k, f in enumerate(self.fams)}
        self.avail = g["avail"].values.astype("datetime64[D]")
        self.modes = sorted(g["mode"].unique()); self.mi = {m: k for k, m in enumerate(self.modes)}
        self._f = g["fam"].map(self.fi).values.astype(np.int64); self._m = g["mode"].map(self.mi).values.astype(np.int64); self._b = g["b"].values.astype(np.int64)
        self._d = g["d"].values.astype(float); self._ys = g["ys"].values.astype(float)
        self._first = (~g.duplicated(["fam", "eid", "mode"])).values           # 그 극점·상태의 첫 줄(극점 수 세기)
        nf = len(self.fams); nm = max(len(self.modes), 1)
        self.D = np.zeros((nf, nm, NB)); self.Y = np.zeros((nf, nm, NB)); self.N = np.zeros((nf, nm, NB)); self.NE = np.zeros((nf, nm))
        self.pos = 0

    def reset(self):
        self.D[:] = 0; self.Y[:] = 0; self.N[:] = 0; self.NE[:] = 0; self.pos = 0

    def advance(self, t):
        """기준일 t에 쓸 수 있는 줄(극점 날짜 + GAP ≤ t, 결과 확정 < t)까지 더한다. t는 늘어나는 순서로만."""
        end = int(np.searchsorted(self.avail, np.datetime64(t, "D"), side="right"))
        if end > self.pos:
            sl = slice(self.pos, end); f, m, b = self._f[sl], self._m[sl], self._b[sl]
            np.add.at(self.D, (f, m, b), self._d[sl]); np.add.at(self.Y, (f, m, b), self._ys[sl]); np.add.at(self.N, (f, m, b), 1.0)
            fst = self._first[sl]; np.add.at(self.NE, (f[fst], m[fst]), 1.0)
            self.pos = end
        return self

    def table(self, fam, mode, pool_idx=None, m_prior=M_PRIOR):
        """지금까지 더한 줄로 만든 표. pool_idx: 모음에 넣을 계열 번호들(기본 전체).
        반환 dict(curve 구간별 값(단조), const 상수, n_pool 모음 극점 수, n_fam, nb_fam·nb_pool 구간별 극점 수, pool_curve) 또는 None."""
        mi = self.mi.get(mode)
        if mi is None: return None
        sel = slice(None) if pool_idx is None else pool_idx
        dP = self.D[sel, mi].sum(axis=0); yP = self.Y[sel, mi].sum(axis=0); nP = self.N[sel, mi].sum(axis=0); NP_ = float(self.NE[sel, mi].sum())
        if NP_ < MIN_POOL: return None
        k = self.fi.get(fam)
        if k is None: dF = yF = nF = np.zeros(NB); NF = 0.0
        else: dF = self.D[k, mi]; yF = self.Y[k, mi]; nF = self.N[k, mi]; NF = float(self.NE[k, mi])
        rP = np.where(dP > 0, yP / np.maximum(dP, 1e-12), np.nan); rF = np.where(dF > 0, yF / np.maximum(dF, 1e-12), np.nan)
        s = np.where(np.isfinite(rF), (nF * np.nan_to_num(rF) + m_prior * rP) / (nF + m_prior), rP)
        s = np.where(np.isfinite(rP), s, rF)
        curve = pav(s, nF + m_prior)
        cP = yP.sum() / dP.sum(); cF = yF.sum() / dF.sum() if dF.sum() > 0 else np.nan
        const = (NF * cF + m_prior * cP) / (NF + m_prior) if NF > 0 else cP
        return dict(curve=curve, const=float(const), n_pool=int(NP_), n_fam=int(NF), nb_fam=nF.astype(int), nb_pool=nP.astype(int), pool_curve=pav(rP, nP))


def lookup(tab, s):
    return float(np.interp(s, CENTERS, tab["curve"]))


def walk(days, fams=None, pool_fams=None, m_prior=M_PRIOR):
    """걸어가며 예측: 주간 표본(snap)마다 그날 쓸 수 있는 과거만으로 표 값(p)과 상수(base)를 붙인다.
    days: 여러 계열의 날짜별 기록. pool_fams: 모음에 넣을 계열(기본 전체). fams: 예측할 계열(기본 전체)."""
    A = Agg(days)
    pool_idx = None if pool_fams is None else np.array([A.fi[f] for f in pool_fams if f in A.fi], dtype=np.int64)
    S = days[days["snap"] & (days["y"] >= 0)]
    if fams is not None: S = S[S["fam"].isin(fams)]
    S = S.sort_values(["date", "fam"]).reset_index(drop=True)
    p = np.full(len(S), np.nan); base = np.full(len(S), np.nan); npool = np.zeros(len(S), int)
    dts = S["date"].values.astype("datetime64[D]"); fam = S["fam"].values; mode = S["mode"].values; s = S["s"].values
    start = 0; n = len(S)
    while start < n:
        t = dts[start]; end = start
        while end < n and dts[end] == t: end += 1
        A.advance(t); cache = {}
        for i in range(start, end):
            key = (fam[i], mode[i])
            if key not in cache: cache[key] = A.table(fam[i], mode[i], pool_idx, m_prior)
            tab = cache[key]
            if tab is None: continue
            p[i] = np.interp(s[i], CENTERS, tab["curve"]); base[i] = tab["const"]; npool[i] = tab["n_pool"]
        start = end
    return S.assign(p=p, base=base, n_pool=npool).dropna(subset=["p"]).reset_index(drop=True)


def now_table(days, fam, mode, asof, pool_fams=None, m_prior=M_PRIOR):
    """오늘(asof) 쓸 표. 매일 계산용."""
    A = Agg(days).advance(asof)
    pool_idx = None if pool_fams is None else np.array([A.fi[f] for f in pool_fams if f in A.fi], dtype=np.int64)
    return A.table(fam, mode, pool_idx, m_prior)
