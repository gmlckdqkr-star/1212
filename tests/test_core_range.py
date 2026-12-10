"""바닥 핵심 범위(2026-12-10, docs/range_narrow_plan.md) 시험: 가장 짧은 구간, 합격 판정, 발행 전 검사."""
import datetime as dt, importlib, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from gridlab.core import post as po

def test_short_interval_is_shortest_and_holds_mass():
    r = np.random.default_rng(0)
    x = np.exp(np.r_[r.normal(0, 1, 4500), r.normal(3, 0.2, 5500)])     # 오른쪽에 뾰족한 덩어리(55%)
    w = np.ones(len(x))
    lo, hi = po.short_interval(x, w, 0.5)
    mass = ((x >= lo) & (x <= hi)).mean()
    assert mass >= 0.499
    c_lo, c_hi = np.quantile(x, [0.25, 0.75])
    assert np.log(hi / lo) < np.log(c_hi / c_lo)                      # 가운데 50%보다 짧다
    assert lo > np.exp(2.0)                                            # 덩어리 쪽에 잡힌다

def test_core_bottom_is_inside_middle_half():
    r = np.random.default_rng(1)
    x = np.minimum(np.r_[np.full(3000, 24.6), np.exp(r.normal(np.log(12), 0.6, 7000))], 24.6)
    lo, hi = po.core_bottom(x, np.ones(len(x)))
    q25, q75 = np.quantile(x, [0.25, 0.75])
    assert q25 <= lo <= hi <= q75 + 1e-9

def _bj(tmp_path, monkeypatch, core):
    monkeypatch.setenv("GRIDLAB_OUT", str(tmp_path))
    import gridlab.settings as S; importlib.reload(S)
    import gridlab.publish.build_json as bj
    bj = importlib.reload(bj)
    bj._CORE = core
    return bj

GOOD = {"n": 64, "cov": 59, "first": 50, "second": 69, "n_L3": 32, "cov_L3": 59}

def test_gate(tmp_path, monkeypatch):
    bj = _bj(tmp_path, monkeypatch, {"SEMI": {"bottom": GOOD, "newlow": dict(GOOD, cov=47)}, "SPX": {"bottom": GOOD}, "OWN": {"bottom": dict(GOOD, first=35)}})
    assert bj._core_pass("SOXL", "bottom")["hit"] == 59
    assert bj._core_pass("SOXL", "newlow") is None                    # 48% 미만
    assert bj._core_pass("SCHD", "bottom")["fam"] == "SPX"            # borrow_SPX
    assert bj._core_pass("EWY", "bottom") is None                     # 앞 절반 40% 미만
    assert bj._core_pass("TLT", "bottom") is None                     # 검증 없음
    bj._CORE = {"SEMI": {"bottom": dict(GOOD, cov_L3=38)}}
    assert bj._core_pass("SOXL", "bottom") is None                    # 3배만 40% 미만
    assert bj._core_pass("SOXX", "bottom")["hit"] == 59               # 1배는 3배 조건 안 봄

def test_bottom_p50_fallback(tmp_path, monkeypatch):
    bj = _bj(tmp_path, monkeypatch, {"SEMI": {"bottom": GOOD}})
    B = {"core_price": [12.5, 24.6], "all_price_q": {"0.25": 6.9, "0.75": 24.6}, "newlow_price_q": {"0.25": 3.77, "0.75": 17.1}}
    assert bj._bottom_p50("SOXL", B, "core_price", "all_price_q", "bottom") == ([12.5, 24.6], {"hit": 59, "n": 64, "fam": "SEMI"})
    v, h = bj._bottom_p50("SOXL", B, "newlow_core_price", "newlow_price_q", "newlow")
    assert v == [3.77, 17.1] and h is None                            # 핵심 범위 없음 → 가운데 50%

def test_checks_flag_bad_hit():
    from gridlab.publish import checks as ck
    errs = []
    ck._check_ranks(errs, "SOXL.q.bottom", {"rank": [{"rank": None, "prob": 100}], "p50_price": [12.5, 24.6], "p50_hit": {"hit": 40, "n": 64}})
    assert any("합격 기준 미달" in e for e in errs)
    errs = []
    ck._check_ranks(errs, "SOXL.q.bottom", {"rank": [{"rank": None, "prob": 100}], "p50_price": [24.6, 12.5]})
    assert any("구간 순서" in e for e in errs)

def test_own_ticker_gate(tmp_path, monkeypatch):
    # 실제 2026-12-10 결과: 묶음은 합격이지만 중국(MCHI) 새 저점은 45%(예전 64%), 에너지(XLE)는 10건뿐
    own = dict(GOOD, by_ticker={"EWJ": {"n": 38, "cov": 71, "cov_mid50": 61}, "MCHI": {"n": 33, "cov": 45, "cov_mid50": 64},
                                "XLE": {"n": 10, "cov": 30, "cov_mid50": 70}, "VGK": {"n": 26, "cov": 65, "cov_mid50": 58}})
    bj = _bj(tmp_path, monkeypatch, {"OWN": {"newlow": own}})
    assert bj._core_pass("EWJ", "newlow")["hit"] == 71                # 자기 기록으로 적중 표시
    assert bj._core_pass("VGK", "newlow")["hit"] == 65
    assert bj._core_pass("MCHI", "newlow") is None                    # 48% 미만, 예전보다 나쁨
    assert bj._core_pass("XLE", "newlow") is None                     # 15건 미만
    assert bj._core_pass("EWY", "newlow") is None                     # 자기 기록 없음

def test_checks_accept_own_ticker_15():
    # 2026-12-10 실제: 대만(EWT) 새 저점 자기 기록 17건 65% → _core_pass는 합격인데 검사가 20건 기준으로 막아 발행이 멈췄음
    from gridlab.publish import checks as ck
    errs = []
    ck._check_ranks(errs, "EWT.q.bottom", {"rank": [{"rank": None, "prob": 100}], "newlow_p50_price": [72.9, 84.2], "newlow_p50_hit": {"hit": 65, "n": 17, "fam": "EWT"}})
    assert errs == []

def test_own_ticker_bottom_not_compared_to_wide_old(tmp_path, monkeypatch):
    # 실제: 일본 바닥 좁힌 범위 64%, 예전 50%는 83%(지나치게 넓음) → 좁힌 범위를 써야 함
    bj = _bj(tmp_path, monkeypatch, {"OWN": {"bottom": dict(GOOD, by_ticker={"EWJ": {"n": 77, "cov": 64, "cov_mid50": 83}, "VGK": {"n": 39, "cov": 51, "cov_mid50": 77}})}})
    assert bj._core_pass("EWJ", "bottom")["hit"] == 64
    assert bj._core_pass("VGK", "bottom")["hit"] == 51
