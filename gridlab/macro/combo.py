"""여러 지표를 합친 확률(docs/combo_plan.md). 숫자(재료·λ·기간·기준)는 결과를 보기 전에 정했다. 결과를 보고 바꾸지 말 것.
모형 A: 시장 종합 급락 확률(1년 안 S&P500 −20%), 모형 B: 종목 1년 뒤 오를 확률(가격 위치 점수대 비율 + 시장 재료)."""
import numpy as np, pandas as pd
from .. import settings as S
from . import global_risk as gr, sentiment as se
from .load import yf

LAM = 10.0; MIN_PCT = 120; TRAIN_MIN = 240; GAP_M = 13
NULL_GAP = 24; NULL_SEED = 11; NULL_A = 500; NULL_B = 300
FEATS = ["oil", "curve", "credit", "breadth", "vol", "dd3"]
FEAT_NAME = dict(oil="유가 12개월 변화", curve="장단기 금리차(10년−3개월)", credit="신용 스프레드 6개월 변화", breadth="업종 폭(200일선 위 업종 비율)",
                 vol="S&P500 최근 3개월 흔들림", dd3="S&P500 3년 고점 대비 위치")
B_TICKERS = ["SOXX", "QQQM", "VOO", "SCHD", "IWM", "VEA", "EWJ", "MCHI", "INDA", "VGK", "EWY", "EWT", "XLE", "XLV", "XLF", "TLT", "GLDM"]
GROUPS = [(1, 2), (3, 4), (5, 6), (7, 8), (9, 10)]

# ---------------- 재료 ----------------
def exp_pct(s, min_obs=MIN_PCT):
    v = s.values.astype(float); out = np.full(len(v), np.nan); ok = np.isfinite(v)
    for j in range(len(v)):
        if not ok[j]: continue
        past = v[:j + 1][ok[:j + 1]]
        if len(past) >= min_obs: out[j] = float((past <= v[j]).mean())
    return pd.Series(out, index=s.index)

def _lag(s, k): return s if k == 0 else s.shift(k, freq="ME")

def raw_features():
    """재료 원값(늦추기 전) → {이름: (월말 계열, 늦출 개월)}."""
    src = gr._sources(); out = {}
    oil = src["oil"][0]; out["oil"] = (gr._pct_chg(oil, 12).dropna(), 1)
    out["curve"] = (src["curve3m"][0].dropna(), 1)
    cr = src["credit"][0]; out["credit"] = ((cr - cr.shift(6)).dropna(), 1)
    b = se.breadth(); out["breadth"] = (None if b is None else b.resample("ME").last().dropna(), 2)
    e = yf("^GSPC"); c = e["Close"].dropna()
    vol = np.log(c).diff().rolling(63, min_periods=60).std() * np.sqrt(252)
    dd3 = c / c.rolling(756, min_periods=500).max() - 1
    out["vol"] = (vol.resample("ME").last().dropna(), 0); out["dd3"] = (dd3.resample("ME").last().dropna(), 0)
    for k, (s, l) in list(out.items()):
        if s is not None: out[k] = (s[s.index <= S.ASOF + pd.offsets.MonthEnd(0)], l)
    return out

def features(raw=None):
    """월말 × 재료 6개(확장 백분위, 늦춘 뒤). 끝나지 않은 이번 달은 뺀다."""
    raw = raw or raw_features(); cols = {}
    for k in FEATS:
        s, l = raw[k]
        cols[k] = _lag(exp_pct(s), l) if s is not None else pd.Series(dtype=float)
    X = pd.DataFrame(cols).sort_index()
    return X[X.index <= S.ASOF]

# ---------------- 능형 로지스틱 ----------------
def fit(X, y, lam=LAM, iters=60, off=None):
    off = np.zeros(len(X)) if off is None else off
    mu_x = X.mean(0); sd = X.std(0); sd[sd < 1e-9] = 1.0
    Z = np.c_[np.ones(len(X)), (X - mu_x) / sd]; w = np.zeros(Z.shape[1]); pen = np.r_[0.0, np.full(Z.shape[1] - 1, lam)]
    for _ in range(iters):
        p = 1 / (1 + np.exp(-np.clip(off + Z @ w, -30, 30)))
        g = Z.T @ (p - y) + pen * w
        H = (Z * (p * (1 - p))[:, None]).T @ Z + np.diag(pen) + 1e-9 * np.eye(len(w))
        st = np.linalg.solve(H, g); w -= st
        if np.abs(st).max() < 1e-8: break
    return w, mu_x, sd

def predict(m, X, off=None):
    w, mu_x, sd = m; z = w[0] + ((X - mu_x) / sd) @ w[1:] + (0 if off is None else off)
    return 1 / (1 + np.exp(-np.clip(z, -30, 30)))

def brier(p, y): return float(np.mean((p - y) ** 2))
def skill(p, b, y): bb = brier(b, y); return None if bb <= 0 else 1 - brier(p, y) / bb

def _cut(year): return pd.Timestamp(year=year, month=1, day=1) - pd.DateOffset(months=GAP_M) + pd.offsets.MonthEnd(0)

# ---------------- 모형 A ----------------
def frame_a(X=None, tg=None):
    X = X if X is not None else features(); tg = tg if tg is not None else gr.target()
    d = X.join(tg[["crash"]], how="left").dropna(subset=FEATS)
    return d

def walk_a(d, y=None):
    """처음 보는 자료 예측. y를 주면(가짜 대조) 그 계열로 바꿔 계산. 돌려주는 것: DataFrame(date, p, base, y)."""
    yv = d["crash"].values if y is None else y
    Xv = d[FEATS].values; dates = d.index; out = []
    years = sorted(set(dates.year))
    for Y in years:
        cut = _cut(Y); tr = (dates <= cut) & np.isfinite(yv)
        if tr.sum() < TRAIN_MIN: continue
        te = (dates.year == Y) & np.isfinite(yv)
        if not te.any(): continue
        m = fit(Xv[tr], yv[tr]); k = yv[tr].sum(); n = tr.sum()
        out.append(pd.DataFrame(dict(p=predict(m, Xv[te]), base=(k + 1) / (n + 2), y=yv[te]), index=dates[te]))
    return pd.concat(out) if out else None

def eval_a(o):
    p, b, y = o["p"].values, o["base"].values, o["y"].values; n = len(y); h = n // 2
    S_all = skill(p, b, y); hs = [skill(p[:h], b[:h], y[:h]), skill(p[h:], b[h:], y[h:])]
    q = np.quantile(p, 0.8); top = p >= q
    return dict(n=int(n), first=o.index[0].strftime("%Y-%m"), last=o.index[-1].strftime("%Y-%m"), S=S_all, S_halves=hs,
                half_split=o.index[h].strftime("%Y-%m"), brier=brier(p, y), brier_base=brier(b, y),
                rate_all=float(y.mean()), rate_top=float(y[top].mean()), n_top=int(top.sum()), p_top_mean=float(p[top].mean()),
                rate_bottom=float(y[p <= np.quantile(p, 0.2)].mean()))

def null_a(d, real_S, reps=NULL_A, seed=NULL_SEED):
    yv = d["crash"].values; ok = np.isfinite(yv); n = int(ok.sum())
    rng = np.random.default_rng(seed); ks = rng.integers(NULL_GAP, n - NULL_GAP, reps); res = []
    for k in ks:
        y2 = yv.copy(); y2[ok] = np.roll(yv[ok], k)
        o = walk_a(d, y2)
        if o is not None: res.append(skill(o["p"].values, o["base"].values, o["y"].values))
    res = np.array([r for r in res if r is not None])
    return dict(p=float((res >= real_S).mean()), n=int(len(res)), q95=float(np.quantile(res, 0.95)), median=float(np.median(res)))

def now_a(d):
    """지금 값: 결과가 나온 모든 달로 맞춘 모형에 가장 최근 재료를 넣음."""
    tr = np.isfinite(d["crash"].values); m = fit(d[FEATS].values[tr], d["crash"].values[tr])
    last = d.index[-1]; p = float(predict(m, d[FEATS].values[-1:])[0])
    w = m[0]
    return dict(asof=last.strftime("%Y-%m"), p=p, base=float(d["crash"].values[tr].mean()),
                coef={k: float(w[i + 1]) for i, k in enumerate(FEATS)}, x={k: float(d[k].iloc[-1]) for k in FEATS}, n_train=int(tr.sum()))

def full_frame_a(X=None):
    """재료가 있는 모든 달(결과 아직 안 나온 최근 달 포함)."""
    X = X if X is not None else features(); tg = gr.target()
    return X.dropna(subset=FEATS).join(tg[["crash"]], how="left")

# ---------------- 모형 B ----------------
def panel_b(X, tickers=B_TICKERS):
    from ..core import score as sc
    rows = []
    for t in tickers:
        try: tb = sc.table(t)
        except Exception as ex: print("combo B skip", t, repr(ex)[:80], flush=True); continue
        if tb is None: continue
        tb = tb.dropna(subset=["score"]).copy()
        tb["date"] = pd.to_datetime(tb["date"]); tb["me"] = tb["date"] + pd.offsets.MonthEnd(0)
        tb = tb.drop_duplicates("me", keep="first")      # 기준일(월 중간)과 월말이 같은 달이면 월말 것만
        tb["t"] = t; tb["up"] = np.where(np.isfinite(tb["fwd1"]), (tb["fwd1"] > 0).astype(float), np.nan)
        tb["grp"] = np.searchsorted([b for a, b in GROUPS], tb["score"].values)
        rows.append(tb[["t", "me", "date", "score", "grp", "up", "fwd1"]])
    P = pd.concat(rows, ignore_index=True)
    return P

def _base_rates(P, Y):
    """Y년 1월에 쓸 수 있는 종목 평소 비율·점수대 비율(지금 방법 정직하게 따라 하기)."""
    cut = _cut(Y); known = P[(P["me"] <= cut) & P["up"].notna()]
    tb = known.groupby("t")["up"].agg(["sum", "count"])
    base = ((tb["sum"] + 1) / (tb["count"] + 2)).to_dict()
    gb = known.groupby(["t", "grp"])["up"].agg(["sum", "count"])
    return base, gb, known

def _cur_rate(P, idx, base, gb):
    out = np.full(len(idx), np.nan)
    for j, i in enumerate(idx):
        t = P.at[i, "t"]; g = P.at[i, "grp"]; b0 = base.get(t)
        if b0 is None: continue
        if (t, g) in gb.index: s, c = gb.loc[(t, g)]
        else: s, c = 0.0, 0.0
        out[j] = (s + 2 * b0) / (c + 2)
    return out

def _logit(p): p = np.clip(p, 1e-4, 1 - 1e-4); return np.log(p / (1 - p))

def prep_b(P, X):
    """해마다(1월) 기준 확률을 미리 계산해 둔다(가짜 대조에서 시장 재료만 바꿔 다시 쓰려고)."""
    years = sorted(set(P["me"].dt.year)); cur = np.full(len(P), np.nan); bs = np.full(len(P), np.nan)
    for Y in years:
        base, gb, known = _base_rates(P, Y)
        idx = P.index[P["me"].dt.year == Y]
        cur[idx] = _cur_rate(P, idx, base, gb)
        bs[idx] = [base.get(t, np.nan) for t in P.loc[idx, "t"]]
    P = P.copy(); P["cur"] = cur; P["base"] = bs
    return P

def walk_b(P, X, shift=0):
    """shift: 시장 재료를 날짜축으로 원형 이동할 칸(가짜 대조). 0이면 실제."""
    Xs = X.dropna(subset=FEATS)
    if shift:
        Xs = pd.DataFrame(np.roll(Xs.values, shift, axis=0), index=Xs.index, columns=Xs.columns)
    D = P.join(Xs, on="me", how="inner").dropna(subset=FEATS + ["cur"])
    D = D.sort_values("me")
    F = D[FEATS].values; off = _logit(D["cur"].values); y = D["up"].values; me = D["me"].values; out = []
    years = sorted(set(D["me"].dt.year))
    for Y in years:
        cut = np.datetime64(_cut(Y)); tr = (me <= cut) & np.isfinite(y)
        if len(np.unique(me[tr])) < TRAIN_MIN: continue
        te = (D["me"].dt.year.values == Y) & np.isfinite(y)
        if not te.any(): continue
        m = fit(F[tr], y[tr], off=off[tr])
        out.append(pd.DataFrame(dict(t=D["t"].values[te], me=me[te], p=predict(m, F[te], off[te]), cur=D["cur"].values[te], base=D["base"].values[te], y=y[te])))
    return pd.concat(out, ignore_index=True) if out else None

def eval_b(o):
    o = o.sort_values("me"); p, c, y = o["p"].values, o["cur"].values, o["y"].values
    dates = np.sort(o["me"].unique()); mid = dates[len(dates) // 2]; a = o["me"].values < mid
    per = {}
    for t, g in o.groupby("t"):
        gm = g["me"].values < mid
        per[t] = dict(n=int(len(g)), S=skill(g["p"].values, g["cur"].values, g["y"].values),
                      S_cur_vs_base=skill(g["cur"].values, g["base"].values, g["y"].values),       # 진단(기준에는 안 씀, 결과 본 뒤 더함)
                      S_cur_vs_base_halves=[skill(g["cur"].values[gm], g["base"].values[gm], g["y"].values[gm]) if gm.any() else None,
                                            skill(g["cur"].values[~gm], g["base"].values[~gm], g["y"].values[~gm]) if (~gm).any() else None])
    r = dict(n=int(len(o)), months=int(len(dates)), first=str(dates[0])[:7], last=str(dates[-1])[:7], half_split=str(mid)[:7],
             S=skill(p, c, y), S_halves=[skill(p[a], c[a], y[a]), skill(p[~a], c[~a], y[~a])], brier=brier(p, y), brier_cur=brier(c, y),
             per=per, share_pos=float(np.mean([v["S"] is not None and v["S"] > 0 for v in per.values()])))
    b = o["base"].values; r["S_cur_vs_base"] = skill(c, b, y)          # 지금 방법(점수대 비율)이 종목 평소 비율보다 나았는지(같은 행)
    r["S_cur_vs_base_halves"] = [skill(c[a], b[a], y[a]), skill(c[~a], b[~a], y[~a])]
    r["S_combo_vs_base"] = skill(p, b, y)
    return r

def now_b(P, X):
    """종목별 지금 값: 결과가 나온 모든 행으로 맞춘 모형 + 지금 방법 값(결과 나온 모든 과거 달)."""
    Xs = X.dropna(subset=FEATS); last = Xs.index[-1]
    known = P[P["up"].notna()]
    tb = known.groupby("t")["up"].agg(["sum", "count"]); base = ((tb["sum"] + 1) / (tb["count"] + 2)).to_dict()
    gb = known.groupby(["t", "grp"])["up"].agg(["sum", "count"])
    D = P.join(Xs, on="me", how="inner").dropna(subset=FEATS + ["cur"])
    tr = D["up"].notna().values
    off = _logit(D["cur"].values); m = fit(D[FEATS].values[tr], D["up"].values[tr], off=off[tr])
    out = {}
    for t, g in P.groupby("t"):
        row = g.sort_values("date").iloc[-1]
        i = g.sort_values("date").index[-1]
        c = float(_cur_rate(P, [i], base, gb)[0])
        x = Xs.iloc[-1][FEATS].values.astype(float)
        p = float(predict(m, x[None, :], _logit(np.array([c])))[0])
        out[t] = dict(date=str(row["date"])[:10], score=int(row["score"]), cur=c, combo=p, base=base.get(t), x_asof=last.strftime("%Y-%m"))
    return dict(items=out, coef=dict(zip(["intercept"] + FEATS, [float(v) for v in m[0]])), n_train=int(tr.sum()))

def null_b(P, X, real_S, reps=NULL_B, seed=NULL_SEED):
    T = len(X.dropna(subset=FEATS)); rng = np.random.default_rng(seed); ks = rng.integers(NULL_GAP, T - NULL_GAP, reps); res = []
    for k in ks:
        o = walk_b(P, X, shift=int(k))
        if o is not None: res.append(skill(o["p"].values, o["cur"].values, o["y"].values))
    res = np.array([r for r in res if r is not None])
    return dict(p=float((res >= real_S).mean()), n=int(len(res)), q95=float(np.quantile(res, 0.95)), median=float(np.median(res)))
