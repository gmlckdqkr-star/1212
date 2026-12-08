"""거인들의 판정: 규칙을 손으로 만든 가격으로 확인하고, 검증이 결과와 무관하게 정해진 기준으로만 통과시키는지 본다."""
import numpy as np, pandas as pd
import gridlab.core.legends as lg


def test_turtle_breakout_and_exit():
    up = list(np.linspace(100, 110, 60))            # 꾸준히 올라 55일 최고가를 계속 넘음
    flat = [110.5] * 5
    drop = [104.0]                                   # 20일 최저가 이탈 → 중립(55일 최저가는 아직 아님)
    crash = [80.0]                                   # 55일 최저가 이탈 → 하락 추세
    v, since, hi, lo = lg.turtle(up + flat + drop + crash)
    assert np.isnan(v[54]) and v[59] == 1
    assert v[len(up) + len(flat)] == 0
    assert v[-1] == -1


def test_faber_band_and_partial_month():
    d = pd.bdate_range("2020-01-01", "2021-06-15")
    px = np.full(len(d), 100.0)
    px[-1] = 103.0                                   # 이번 달 중간 값이 평균보다 위
    v, r = lg.faber(px, d)
    assert np.isnan(v[0])
    assert v[-2] == 0 and abs(r[-2]) < 1e-12        # 평균과 같음 → 중립
    assert v[-1] == 1 and 0.02 < r[-1] < 0.03        # 9개 월말 100 + 오늘 103 → 평균 100.3


def test_dual_momentum_rules():
    n = 300
    rf = np.full(n, 0.05)                            # 연 5%
    rise = 100 * np.exp(np.linspace(0, 0.20, n))     # 1년 약 +17%
    weak = 100 * np.exp(np.linspace(0, 0.03, n))     # 국채보다 낮음
    bench = 100 * np.exp(np.linspace(0, 0.30, n))    # S&P500이 더 강함
    v, r12, t12, b12 = lg.dual(rise, rf, bench)
    assert abs(t12[-1] - (np.exp(0.05) - 1)) < 1e-3 and v[-1] == 0      # 국채보단 낫고 S&P500보다 못함
    assert lg.dual(rise, rf, weak)[0][-1] == 1
    assert lg.dual(weak, rf, bench)[0][-1] == -1
    assert lg.dual(rise, rf, rise, is_bench=True)[0][-1] == 1
    assert np.isnan(v[100])


def test_oneil_follow_through_and_distribution():
    c = [100.0]; v = [1000.0]
    for x in [-3, -3, -3]: c.append(c[-1] * (1 + x / 100)); v.append(1000)       # 조정, 저점
    for x in [0.5, 0.3, 0.2]: c.append(c[-1] * (1 + x / 100)); v.append(900)     # 반등 1~3일
    c.append(c[-1] * 1.02); v.append(2000)                                       # 4일째 +2% 거래량 증가 → 반등 확인일
    ftd = len(c) - 1
    for k in range(6):                                                            # 분산일 6번 → 조정
        c.append(c[-1] * 1.003); v.append(1000)
        c.append(c[-1] * 0.996); v.append(1500)
    verdict, st, dd, rday = lg.oneil(np.array(c), np.array(v))
    assert np.isnan(verdict[ftd - 1])               # 첫 확인된 상승 전에는 판정 없음
    assert st[ftd] == "up" and verdict[ftd] == 1
    assert dd[ftd + 8] == 4 and verdict[ftd + 8] == 0
    assert st[-1] == "corr" and verdict[-1] == -1


def test_oneil_rally_reset_on_new_low():
    c = [100, 97, 94, 95, 96, 93, 94, 95, 96, 98.0]; v = [1000] * 9 + [2000]
    verdict, st, dd, rday = lg.oneil(np.array(c, float), np.array(v, float))
    assert rday[5] == 0 and rday[6] == 1           # 93으로 저점을 깨서 다시 셈
    assert st[-1] == "up"                          # 93 뒤 4일째 +2% 거래량 증가


def test_validation_needs_both_states_and_clear_gap():
    d = pd.bdate_range("1990-01-01", "2020-12-31")
    rng = np.random.default_rng(1)
    n = len(d)
    sig = np.where((np.arange(n) // 63) % 2 == 0, 1.0, -1.0)
    r = rng.normal(0.0003, 0.01, n) + np.where(np.roll(sig, 2) == 1, 0.002, -0.002)   # 좋음 다음이 확실히 좋게
    va = lg.validate(sig, np.cumsum(r), d)
    assert va["passed"] and va["diff"] > 0 and va["p"] < 0.10
    flat = lg.validate(sig, np.cumsum(rng.normal(0.0003, 0.01, n)), d)              # 아무 관계 없음
    assert flat["p"] is not None
    short = lg.validate(np.ones(n), np.cumsum(r), d)                               # 나쁨 달이 없음
    assert not short["passed"] and "표본 부족" in short["reason"]
