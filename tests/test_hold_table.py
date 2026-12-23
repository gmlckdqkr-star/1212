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


def test_hold_now_lookup(tmp_path, monkeypatch):
    """매일 쓰는 조회: 상태 고르기(C / F / 깊이 칸), 표시 상한 90%, 깊이로 못 나눈 묶음의 '참고만' 구역, 통과 못 한 묶음은 None."""
    import json
    from gridlab import settings as S
    from gridlab.calib import hold_now as hn
    cur = lambda a: dict(curve=[a + 0.08 * k for k in range(11)], const=0.5, n_fam=50, n_pool=900)
    H = dict(asof=str(S.ASOF.date()), tickers={
        "AAA": dict(group="T1", passed=True, split=True, q={"C": cur(0.15), "F0": cur(0.15), "F4": cur(0.05)}, top=cur(0.0)),
        "BBB": dict(group="T4", passed=True, split=False, q={"C": cur(0.1), "F": cur(0.2)}, top=None),
        "CCC": dict(group="T5", passed=False, split=False, q={"C": cur(0.1)}, top=None)})
    monkeypatch.setattr(S, "OUT", str(tmp_path)); json.dump(H, open(tmp_path / "hold_table.json", "w")); hn._H.clear()
    a = hn.lookup_bottom("AAA", False, 0.25, 1.4); assert a["state"] == "C" and abs(a["p"] - 0.39) < 1e-9 and not a["ref_only"]
    assert hn.lookup_bottom("AAA", True, 0.0, 0.05)["state"] == "F0" and hn.lookup_bottom("AAA", True, 0.0, 0.80)["state"] == "F4"
    assert hn.lookup_bottom("AAA", True, 0.5, 0.30) is None                    # 그 깊이 칸 표가 없으면 쓰지 않는다
    top = hn.lookup_bottom("AAA", False, 1.0, 1.2); assert top["p"] == hn.CAP and top["raw"] > hn.CAP
    b = hn.lookup_bottom("BBB", True, 0.10, 0.70); assert b["state"] == "F" and b["ref_only"]
    assert not hn.lookup_bottom("BBB", True, 0.30, 0.70)["ref_only"] and not hn.lookup_bottom("BBB", True, 0.10, 0.30)["ref_only"]
    assert hn.lookup_bottom("CCC", False, 0.5, 1.2) is None and hn.lookup_bottom("ZZZ", False, 0.5, 1.2) is None
    assert abs(hn.lookup_top("AAA", 0.45)["p"] - 0.40) < 1e-9 and hn.lookup_top("BBB", 0.4) is None
    assert hn.group_of("SEMI", 3) == "T2" and hn.group_of("USDU", 2) == "T3" and hn.group_of("XLE", 1) == "T5" and hn.group_of("TLT", 1) == "T7" and hn.group_of("NEWFAM", 1) is None
    hn._H.clear()


def test_table_check_label_and_verdict_file():
    from gridlab.publish import build_json as B
    from gridlab.calib import hold_now as hn
    assert B._check(dict(kind="own", skill=dict(status="table"))) == "좋음"
    V = hn.verdict(); assert all(V["groups"][g]["passed"] for g in ("T1", "T2", "T3", "T4", "T5", "T6", "T7"))
    assert [g for g, v in V["groups"].items() if not v["split"]] == ["T4", "T5"] and V["top"]["passed"] and V["big_bottom"]["passed"] and V["big_top"]["passed"]
    b = dict(generic=True, phase="up", extreme=dict(date="2026-10-30"), p_top_in=dict(value=38), p_bottom_in=None)
    assert B._bigp(b, "p_top_in") == 38 and B._bigp(b, "p_bottom_in") is None
    b["p_top_in"].update(table=dict(used=True), base=11); assert B._bigp(b, "p_top_in") == 11


def test_steady_mix_restarts_at_new_low_and_uses_only_same_low():
    """docs/steady_plan.md 7절: 같은 저점 안에서 오늘 값 절반 + 어제까지의 값 절반. 새 저점을 찍은 날은 그날 값 그대로."""
    from gridlab.calib import hold_now as hn
    curve = [0.05 + 0.09 * k for k in range(11)]; tabs = {"C": dict(curve=curve), "F": dict(curve=curve)}
    seen = fresh = 0
    for seed in (1, 4, 9):
        U = synth(1500, seed, vol=0.02)
        for n in range(700, 1500, 7):
            u = U.iloc[:n]; run = hn.recent_run("X", u, 0.15, 1, None, tabs, False)
            e = ht.frame_for(u, 1); m, f, pk, tr, xi, X, x, z = ht.track_q(u["idx"].values, e["Low"].values, 0.15)
            if run is None: assert m[-1] != 0; continue
            raw = float(np.interp(x[-1], ht.CENTERS, curve)); got, days = hn.steady(run, float(x[-1]), raw)
            same = [i for i in range(n) if m[i] == 0 and pk[i] == pk[-1] and xi[i] == xi[-1]][-hn.RUN_DAYS:]
            s = None
            for i in same:
                p = float(np.interp(x[i], ht.CENTERS, curve)); s = p if s is None else 0.5 * p + 0.5 * s
            assert abs(got - s) < 1e-4 and days == len(same); seen += 1
            if xi[-1] == n - 1: assert abs(got - raw) < 1e-4; fresh += 1        # 새 저점을 찍은 날은 섞지 않는다
    assert seen > 100 and fresh > 5
    run = [["2026-12-18", 0.2, 0.2], ["2026-12-21", 0.8, 0.8], ["2026-12-22", 0.7, 0.7]]
    assert abs(hn.steady(run, 0.7, 0.7)[0] - 0.6) < 1e-9 and hn.steady(run, 0.7, 0.7, "2026-12-22") == (0.7, 1)
    assert hn.steady(run, 0.4, 0.33) == (0.33, 1) and hn.steady(None, 0.4, 0.33) == (0.33, 1)      # 상태가 다르거나 없으면 오늘 값 그대로


def test_steady_is_shown_only_with_a_passed_verdict(tmp_path, monkeypatch):
    import json
    from gridlab import settings as S
    from gridlab.calib import hold_now as hn
    q = {"C": dict(curve=[0.1 * k for k in range(11)], const=0.5, n_fam=50, n_pool=900)}; lo = float(ht.CENTERS[2])
    H = dict(asof=str(S.ASOF.date()), tickers={"AAA": dict(group="T1", passed=True, split=False, q=q, run=[["2026-12-21", 0.95, 1.0], ["2026-12-22", lo, 0.2]])})
    monkeypatch.setattr(S, "OUT", str(tmp_path)); json.dump(H, open(tmp_path / "hold_table.json", "w")); hn._H.clear()
    monkeypatch.setitem(hn._V, "v", {"steady": {"passed": True, "alpha": 0.5}})
    a = hn.lookup_bottom("AAA", False, lo, 1.2); assert abs(a["p"] - 0.6) < 1e-6 and abs(a["day"] - 0.2) < 1e-6 and a["days"] == 2 and a["steady"]
    monkeypatch.setitem(hn._V, "v", {}); b = hn.lookup_bottom("AAA", False, lo, 1.2); assert abs(b["p"] - 0.2) < 1e-6 and not b["steady"]
    hn._H.clear(); hn._V.clear()
