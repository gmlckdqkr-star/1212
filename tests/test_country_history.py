"""나라별 ETF의 상장 전 구간 잇기(달러로 바꾼 현지 지수)와, 점수 검증을 가짜 가격과 견주는 계산이 맞는지 확인."""
import numpy as np, pandas as pd
from gridlab.core import gridlib as gl, score as sc, score_null as sn


def _walk(n, seed, vol=0.012, mu=0.0003):
    return np.cumsum(np.random.default_rng(seed).normal(mu, vol, n))


def test_pre_chain_reads_old_and_new_forms():
    assert gl.pre_chain({"pre": ["^RUT", 0.013]}) == [("^RUT", 0.013, "px", None)]
    assert gl.pre_chain({"pre": [["EFA", 0.0, "tr"]]}) == [("EFA", 0.0, "tr", None)]
    assert gl.pre_chain({"pre": [["EPI", 0.0, "tr"], ["^BSESN", "match", "px", "DEXINUS"]]}) == [("EPI", 0.0, "tr", None), ("^BSESN", "match", "px", "DEXINUS")]
    assert gl.pre_chain({}) == []


def test_pre_level_converts_to_dollars_and_waits_for_fx(tmp_path, monkeypatch):
    monkeypatch.setattr(gl, "DATA", str(tmp_path)); monkeypatch.setattr(gl, "ASOF", pd.Timestamp("2030-01-01"))
    pd.DataFrame({"date": ["2000-01-04", "2000-01-05", "2000-01-07"], "value": [100.0, 200.0, 400.0]}).to_csv(tmp_path / "fred_DEXTEST.csv", index=False)
    idx = pd.to_datetime(["2000-01-03", "2000-01-04", "2000-01-05", "2000-01-06", "2000-01-07"])
    df = pd.DataFrame({"Close": [1000.0, 1000.0, 1000.0, 1000.0, 1000.0], "Adj Close": 1.0}, index=idx)
    lv = gl.pre_level(df, "px", "DEXTEST")
    assert list(lv.index) == list(idx[1:])                       # 환율이 없는 첫날은 빠진다
    assert list(lv.values) == [10.0, 5.0, 5.0, 2.5]              # 환율이 없는 날(01-06)은 직전 고시 환율
    assert gl.pre_level(df, "px", "NOFILE") is None
    assert list(gl.pre_level(df, "px").values) == [1000.0] * 5


def test_match_add_recovers_the_planted_gap_and_is_capped():
    idx = pd.bdate_range("2000-01-03", periods=252 * 12)
    base = pd.Series(np.random.default_rng(1).normal(0.0003, 0.012, len(idx)), index=idx)
    etf = base + 0.02 / 252                                          # 지수보다 연 2% 더 번 ETF(배당)
    assert abs(gl.match_add(etf, base) - 0.02) < 0.002
    assert gl.match_add(base + 0.08 / 252, base) == gl.MATCH_CAP     # 터무니없는 차이는 ±3%p로 자른다
    assert gl.match_add(base - 0.08 / 252, base) == -gl.MATCH_CAP
    assert gl.match_add(etf.iloc[:300], base.iloc[:300]) == 0.0      # 겹침이 3년 미만이면 보정하지 않는다
    other = pd.Series(base.values, index=idx - pd.Timedelta(hours=0)).drop(idx[::17])      # 달력이 다른(쉬는 날이 다른) 자료여도 된다
    o = gl.overlap_monthly(etf, other + 0.02 / 252)
    assert o["corr_m"] > 0.9 and o["n_months"] > 100


def test_fast_table_gives_the_same_scores_as_the_original():
    for n, seed in ((252 * 13, 2), (252 * 27, 3)):
        lu = _walk(n, seed); idx = pd.bdate_range("1980-01-01", periods=n); pos = sc._positions(idx)
        gap0 = np.array([sc._gap(lu[:i + 1]) for i in pos])
        assert np.abs(sn.gaps(lu, pos) - gap0).max() < 1e-9
        dd = np.array([lu[i] - lu[max(0, i - sc.H3 + 1):i + 1].max() for i in pos])
        pg, pdd = sc._exp_pct(gap0), sc._exp_pct(dd)
        assert np.allclose(sn.exp_pct(gap0, sc.MIN_OBS), pg, equal_nan=True)
        ref = np.clip(np.ceil(sc._exp_pct((pg + pdd) / 2.0, sc.MIN_OBS2) * 10 - 1e-9), 1, 10)
        score, f1 = sn.table_fast(lu, lu, pos)
        assert np.array_equal(score, ref, equal_nan=True)
        j = int(np.argmax(pos + sc.H1 < n)); assert abs(f1[j] - (np.exp(lu[pos[j] + sc.H1] - lu[pos[j]]) - 1)) < 1e-12
        assert np.isnan(f1[-1])


def test_path_null_is_repeatable_and_bounded():
    n = 252 * 24; lu = _walk(n, 7); pos = sc._positions(pd.bdate_range("1980-01-01", periods=n))
    a = sn.path_null(lu, lu, pos, reps=15, seed=4); b = sn.path_null(lu, lu, pos, reps=15, seed=4)
    assert a == b and a["diff"] is not None and 0 < a["p"] <= 1 and a["reps_ok"] <= 15
    short = sn.path_null(lu[:252 * 12], lu[:252 * 12], sc._positions(pd.bdate_range("1980-01-01", periods=252 * 12)), reps=5)
    assert short["diff"] is None and short["p"] is None          # 점수가 몇 달 안 되면 판정하지 않는다
    LU = np.column_stack([lu, _walk(n, 8), _walk(n, 9)])
    r = sn.pooled_null(LU, pos, reps=8, seed=4)
    assert r["n_used"] == 3 and abs(r["stat"] - np.mean(r["each"])) < 1e-12 and 0 < r["p"] <= 1


def test_validate_decides_by_the_fake_price_comparison_when_given():
    n = 240; rng = np.random.default_rng(0)
    score = np.tile(np.arange(1, 11), n // 10).astype(float)
    f1 = 0.30 - 0.03 * score + rng.normal(0, 0.02, n)               # 낮은 점수 뒤가 뚜렷하게 좋은 자료
    df = pd.DataFrame({"date": pd.date_range("2000-01-31", periods=n, freq="ME"), "score": score, "fwd1": f1, "fwd3": f1 * 3})
    old = sc.validate(df)
    assert old["passed"] and "null" not in old
    ok = sc.validate(df, dict(p=0.02, reps=1000, seed=11))
    assert ok["passed"] and ok["p"] == 0.02 and ok["p_pairs"] == old["p"] and ok["null"]["reps"] == 1000
    assert not sc.validate(df, dict(p=0.25))["passed"]                # 짝 부트스트랩으로는 통과여도 가짜 가격 대조가 기준
    missing = sc.validate(df, dict(p=None))
    assert not missing["passed"] and missing["reason"] == "검증 계산을 마치지 못함"      # 대조 결과가 없으면 옛 p로 물러서지 않는다
    assert sc.null_sig(old) == [old["n"], old["first"], old["last"], old["diff_low_high"]]
    short = sc.validate(df.iloc[:100], dict(p=0.01))
    assert not short["passed"] and short["reason"] == "표본 부족"


def test_hit_rate():
    """과거 적중률: 낮은 점수 달이 높은 점수 달보다 1년 뒤 수익이 좋았던 짝의 비율. 관계가 없으면 50, 표본이 모자라면 None."""
    s = np.array([1] * 20 + [9] * 20 + [5] * 10, float)
    f = np.concatenate([np.full(20, 0.3), np.full(20, -0.1), np.zeros(10)])
    assert sc.hit_rate(s, f) == 100.0 and sc.hit_rate(s, -f) == 0.0 and sc.hit_rate(s, np.zeros(50)) == 50.0
    assert sc.hit_rate(s[:25], f[:25]) is None                         # 높은 점수 달이 12개월 미만
    rng = np.random.default_rng(3); sr = rng.integers(1, 11, 4000).astype(float); fr = rng.normal(0, 0.2, 4000)
    assert abs(sc.hit_rate(sr, fr) - 50) < 3                           # 아무 관계 없는 자료는 50 근처
    df = pd.DataFrame({"date": pd.date_range("2000-01-31", periods=200, freq="ME"), "score": np.tile(np.arange(1, 11), 20).astype(float),
                       "fwd1": 0.30 - 0.03 * np.tile(np.arange(1, 11), 20) + rng.normal(0, 0.02, 200)})
    df["fwd3"] = df["fwd1"] * 3
    v = sc.validate(df, dict(p=0.02))
    assert isinstance(v["hit"], int) and v["hit"] > 95
    assert "hit" not in sc.validate(df.iloc[:100])                     # 표본 부족이면 값이 없다

