"""침체·신용사건 확률: FRED 금리차(10년-3개월), Baa-10년 스프레드, 실업률 6개월 변화, 금융여건지수(NFCI)를
NBER 침체 지표(USREC)의 '앞으로 12개월 안 침체 시작/진행'에 맞춘 프로빗. 표본외(순차) 검증을 함께 계산한다."""
import numpy as np, pandas as pd
from .load import fred

H = 12

def input_coverage(raw, period, asof):
    """Dates of observations actually used; not release dates or a freshness verdict."""
    limits = {}
    for sid, series in raw.items():
        used_month = period.to_period("M") - (1 if sid == "UNRATE" else 0)
        values = series[series.index.to_period("M") == used_month].dropna()
        if not values.empty:
            limits[sid] = values.index.max().strftime("%Y-%m-%d")
    previous_u = raw["UNRATE"]
    baseline = previous_u[previous_u.index.to_period("M") == period.to_period("M") - 7].dropna()
    if not baseline.empty:
        limits["UNRATE_BASE"] = baseline.index.max().strftime("%Y-%m-%d")
    return dict(month=period.strftime("%Y-%m"), partial_month=bool(period.date() > asof.date()),
                observation_through=limits, validation_basis="chronological_latest_revision")


def features(asof=None, *, with_coverage=False):
    from .. import settings as S
    asof = pd.Timestamp(asof or S.ASOF)
    raw = {}
    def m(sid, how="mean"):
        s = fred(sid, asof)
        raw[sid] = s
        return None if s is None else (s.resample("ME").mean() if how == "mean" else s.resample("ME").last())
    t = m("T10Y3M"); b = m("BAA10Y"); u = m("UNRATE", "last"); n = m("NFCI")
    if any(x is None for x in (t, b, u, n)): return None
    X = pd.DataFrame({"spread_10y3m": t, "baa10y": b, "unrate_chg6": u - u.shift(6), "nfci": n})
    X["unrate_chg6"] = X["unrate_chg6"].shift(1)          # 실업률은 다음 달 초 발표 → 한 달 늦춰 사용
    X = X.dropna()
    if with_coverage:
        return X, input_coverage(raw, X.index[-1], asof) if len(X) else None
    return X

def target(asof=None):
    r = fred("USREC", asof)
    if r is None: return None
    r = r.resample("ME").last()
    fwd = pd.concat([r.shift(-k) for k in range(1, H + 1)], axis=1)
    y = fwd.max(axis=1)
    y[fwd.isna().any(axis=1)] = np.nan                     # 12개월 뒤가 아직 안 온 달은 정답 미정
    return y

def _fit(X, y):
    import statsmodels.api as sm
    m = sm.Probit(y, sm.add_constant(X)).fit(disp=0)
    return m

def run(asof=None):
    data = features(asof, with_coverage=True); y = target(asof)
    if data is None or y is None: return None
    X, coverage = data
    d = X.join(y.rename("y"), how="left")
    train = d.dropna()
    if len(train) < 120: return None
    m = _fit(train[X.columns], train["y"])
    import statsmodels.api as sm
    x_now = sm.add_constant(X, has_constant="add").iloc[[-1]]
    p_now = float(np.asarray(m.predict(x_now))[0])
    # 표본외: 1995년부터, 매년 1월에 그때까지 '정답이 확정된' 자료로 다시 맞추고 그 해 12개월을 예측
    preds = []
    for yr in range(1995, X.index[-1].year + 1):
        cut = pd.Timestamp(f"{yr}-01-01")
        tr = d.loc[: cut - pd.DateOffset(months=H + 1)].dropna()
        te = d.loc[cut: cut + pd.offsets.YearEnd(0)]
        if len(tr) < 120 or len(te) == 0: continue
        try:
            mm = _fit(tr[X.columns], tr["y"])
            p = mm.predict(sm.add_constant(te[X.columns], has_constant="add"))
            base = float(tr["y"].mean())
            for dt, pv in p.items(): preds.append((dt, float(pv), base, te.loc[dt, "y"]))
        except Exception:
            continue
    P = pd.DataFrame(preds, columns=["date", "p", "base", "y"]).dropna()
    brier = float(((P["p"] - P["y"]) ** 2).mean()) if len(P) else None
    brier_base = float(((P["base"] - P["y"]) ** 2).mean()) if len(P) else None
    adopted = brier is not None and brier < brier_base
    # 보정표(10%p 구간별 예측 대 실제)
    cal = []
    if len(P):
        bins = pd.cut(P["p"], [0, 0.1, 0.2, 0.4, 0.6, 1.0], include_lowest=True)
        for k, g in P.groupby(bins, observed=True):
            cal.append(dict(bin=str(k), n=int(len(g)), pred=round(float(g["p"].mean()) * 100), real=round(float(g["y"].mean()) * 100)))
    hist = pd.Series(m.predict(sm.add_constant(X, has_constant="add")), index=X.index)
    return dict(p_now=p_now, asof_month=X.index[-1].strftime("%Y-%m"), coef={k: round(float(v), 3) for k, v in m.params.items()},
                inputs={k: round(float(v), 2) for k, v in X.iloc[-1].items()}, oos_n=int(len(P)), brier=brier, brier_base=brier_base,
                adopted=bool(adopted), calibration=cal, history=hist, input_coverage=coverage)
