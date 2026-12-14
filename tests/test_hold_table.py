"""지금 위치를 반영한 과거 비율(gridlab/calib/hold_table.py): 날마다의 상태·결과가 기존 계산과 같은지, 표가 앞날 자료를 쓰지 않는지."""
import numpy as np, pandas as pd
from gridlab.calib import hold_table as ht
from gridlab.core import engine as en, backtest as bt, big_generic as bg


def synth(n, seed, vol=0.012, drift=0.0003):
    rng = np.random.default_rng(seed); h = vol ** 2; r = np.empty(n)
    for i in range(n):
        r[i] = drift + np.sqrt(h) * rng.standard_t(5) / np.sqrt(5 / 3); h = 0.05 * vol ** 2 + 0.85 * h + 0.10 * (r[i] - drift) ** 2
    idx = pd.bdate_range(end="2026-12-09", periods=n); logr = pd.Series(r, index=idx); g = np.random.default_rng(seed + 1)
    lo = np.minimum(logr, 0) - np.abs(g.normal(0, vol * 0.6, n)); hi = np.maximum(logr, 0) + np.abs(g.normal(0, vol * 0.6, n))
    U = pd.DataFrame({"r": np.expm1(logr), "lo": lo, "hi": hi, "rc": logr, "valid": g.random(n) > 0.2, "logr": logr}, index=idx)
    U["idx"] = np.exp(U["logr"].cumsum()); return U


def _check_q(seed, theta, L, n=4000, nsamp=120):
    U = synth(n, seed); rf = pd.Series(0.03, index=U.index); e = ht.frame_for(U, L, rf)
    v = U["idx"].values; eL = e["Low"].values; k = -np.log(1 - theta)
    m, forced, peak_i, trough_i, xi, X, x, z = ht.track_q(v, eL, theta)
    y, _ = ht.resolve_q(v, eL, theta, m, peak_i, trough_i, X); yT, _ = ht.resolve_top(v, theta, m, forced, peak_i)
    seen = 0
    for i in np.random.default_rng(seed).choice(np.arange(300, n - 1), nsamp, replace=False):
        if m[i] == -1: continue
        st = en.initial_state(U["idx"].iloc[:i + 1], e.iloc[:i + 1], theta)
        assert st["mode0"] == m[i]
        if m[i] == 1: continue
        seen += 1
        conf = min(st["Uext"] + k, st["Upeak"]); xx = -st["Uext"] / (conf - st["Uext"])
        assert st["forced"] == forced[i] and abs(st["X_i"] - X[i]) < 1e-9 * abs(X[i]) and abs(xx - x[i]) < 1e-9 and st["X_i_t"] == xi[i] - i
        rp = bt.realized_pivots(st, U["logr"].values[i + 1:], e["Close"].values[i + 1:], e["Low"].values[i + 1:], e["High"].values[i + 1:], theta)[0]
        yy = int(rp["i_t"] <= 0) if rp["conf_t"] > 0 else (0 if rp["i_t"] > 0 else -1)
        assert yy == y[i]
        if forced[i]:
            pk = v[peak_i[i]]; yt = -1
            for t in range(i + 1, n):
                if v[t] > pk: yt = 0; break
                if v[t] <= pk * (1 - theta): yt = 1; break
            assert yt == yT[i]
    assert seen > 50


def test_quarterly_state_matches_engine():
    for seed, theta, L in [(1, 0.15, 1), (3, 0.20, 3), (6, 0.20, 2)]:
        _check_q(seed, theta, L)


def test_big_state_matches_big_generic():
    for seed, d, L in [(11, 0.2, 1), (13, 0.8, 3)]:
        n = 6000; U = synth(n, seed, vol=0.014); e = ht.frame_for(U, L, pd.Series(0.03, index=U.index))
        lo, hi, cl = e["Low"].values, e["High"].values, e["Close"].values
        ph, ext_i, x, z = ht.track_big(lo, hi, cl, d); y, _ = ht.resolve_big(lo, hi, d, ph, ext_i); full = bg.zigzag(lo, hi, 1 / (1 - d), d)
        conf = {(p[0], p[1]) for p in full[:-1]}
        for i in np.random.default_rng(seed).choice(np.arange(500, n - 1), 60, replace=False):
            piv = bg.zigzag(lo[:i + 1], hi[:i + 1], 1 / (1 - d), d); last = piv[-1]; phase = 0 if last[1] == "bottom?" else 1
            if len(piv) == 1 and ph[i] == -1: continue
            assert ph[i] == phase and ext_i[i] == last[0]
            if (last[0], "bottom" if phase == 0 else "top") in conf: yy = 1
            else: yy = 0 if ((lo[i + 1:] < lo[last[0]]).any() if phase == 0 else (hi[i + 1:] > hi[last[0]]).any()) else -1
            assert yy == y[i]


def test_pav_monotone_and_fills():
    out = ht.pav([0.5, 0.2, np.nan, 0.9, 0.7], [1, 3, 0, 1, 1])
    assert np.all(np.diff(out) >= -1e-12) and np.isfinite(out).all()
    assert abs(out[0] - 0.275) < 1e-9 and abs(out[3] - 0.8) < 1e-9


def test_table_uses_only_past():
    """기준일을 당기면 그 뒤에 확정된 극점은 표에 들어가지 않고, 최근 365일 안의 극점도 빠진다."""
    B = pd.concat([ht.days_q(f"S{k}", synth(5000, 40 + k), 0.15)[0] for k in range(3)], ignore_index=True)
    t = np.datetime64("2020-01-02"); A = ht.Agg(B).advance(t)
    d = B[B["y"] >= 0]; ok = (d["ext"].values.astype("datetime64[D]") + np.timedelta64(ht.GAP_DAYS, "D") <= t)
    ev = d.groupby(["fam", "eid"]).agg(ext=("ext", "min"), res=("res", "max")).reset_index()
    use = ev[(ev["ext"].values.astype("datetime64[D]") + np.timedelta64(ht.GAP_DAYS, "D") <= t) & (ev["res"].values.astype("datetime64[D]") < t)]
    want = d.merge(use[["fam", "eid"]], on=["fam", "eid"])
    assert ok.any() and abs(A.D.sum() - len(want)) < 1e-6 and abs(A.Y.sum() - want["y"].sum()) < 1e-6
    W = ht.walk(B); assert len(W) > 500 and W["p"].between(0, 1).all()
    tab = ht.now_table(B, "S0", "C", t); assert tab is not None and np.all(np.diff(tab["curve"]) >= -1e-12)
