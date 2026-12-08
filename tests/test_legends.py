"""거인들의 판정: 규칙을 손으로 만든 가격으로 확인하고, 검증이 결과와 무관하게 정해진 기준으로만 통과시키는지 본다."""
import json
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


# ---------------- 2차 검증(쉬어 가기)과 종합 판정 ----------------
def _monthly_world(seed, good_mu=0.0008, bad_mu=-0.0012, n_years=30, sig_from_future=True):
    """달마다 좋음/나쁨이 바뀌는 가짜 가격. sig_from_future=True면 판정이 그다음 달의 수익과 실제로 이어져 있다."""
    d = pd.bdate_range("1990-01-01", periods=252 * n_years)
    rng = np.random.default_rng(seed)
    pos = lg.month_ends(d)
    state = rng.random(len(pos)) < 0.3                       # 달마다 30%가 나쁜 달
    lr = rng.normal(0.0004, 0.01, len(d))
    sig = np.ones(len(d))
    for b in range(len(pos) - 1):
        if not state[b]: continue
        sig[pos[b - 1] + 1 if b else 0:pos[b] + 1] = -1      # 그 달 말일(판정일)까지 '나쁨'
        if sig_from_future: lr[pos[b] + 2:pos[b + 1] + 2] += bad_mu - 0.0004      # 판정 이틀 뒤부터 한 달이 실제로 나쁨
    return d, sig, np.cumsum(lr), np.full(len(d), 0.03)


def test_aside_detects_real_link_and_ignores_none():
    d, sig, logp, rf = _monthly_world(3)
    a = lg.aside(sig, logp, rf, d)
    assert a["p_raw"] < 0.01 and a["halves_ok"] and a["hold_ok"]
    assert a["rule"]["sharpe"] > a["hold"]["sharpe"] > a["random_sharpe"]
    assert a["rule"]["mdd"] < a["hold"]["mdd"] and 20 <= a["out_share"] <= 40
    assert a["shifts"] == a["n"] - 2 * lg.ASIDE_GAP + 1
    ps = []
    for seed in range(40):                                   # 판정과 수익이 무관하면 p가 고르게 퍼진다(작은 값에 몰리지 않는다)
        d, sig, logp, rf = _monthly_world(100 + seed, sig_from_future=False)
        ps.append(lg.aside(sig, logp, rf, d)["p_raw"])
    assert 0.3 < np.mean(ps) < 0.7 and np.mean(np.array(ps) < 0.10) <= 0.25


def test_aside_trades_one_day_late_and_charges_cost():
    d = pd.bdate_range("2000-01-03", periods=252 * 12)
    pos = lg.month_ends(d); n = len(d)
    sig = np.ones(n); rf = np.zeros(n)
    k = 30; sig[pos[k - 1] + 1:pos[k + 2] + 1] = -1           # k, k+1, k+2번째 월말 판정이 나쁨
    for extra in range(40, 40 + 30): sig[pos[extra * 2 - 1] + 1:pos[extra * 2] + 1] = -1      # 표본 조건(나쁨 24개월)을 채우려는 나쁨 달
    lr = np.zeros(n)
    lr[pos[k] + 1] = np.log(0.90)                            # 판정 다음 날의 하락: 아직 갈아타기 전이라 그대로 맞는다
    lr[pos[k] + 2] = np.log(0.80)                            # 그다음 날의 하락: 이미 쉬고 있어 피한다
    a = lg.aside(sig, np.cumsum(lr), rf, d)
    assert abs(a["hold"]["mdd"] - 28.0) < 0.01                # 0.9 × 0.8 = 0.72
    cost = lg.ASIDE_COST
    e = sig[pos[:len(pos) - 2]] != -1                        # 달마다 들고 있음 여부(마지막 덜 찬 달은 빼고)
    sw = int((e[1:] != e[:-1]).sum())
    assert sw >= 2 and a["n"] == len(e)
    # 쉬어 간 쪽: −10%만 맞고, 갈아탈 때마다 0.2%씩 빠진다
    assert abs((1 - a["rule"]["mdd"] / 100) - 0.9 * (1 - cost) ** sw) < 1e-4
    assert a["rule"]["mdd"] < 28.0


def test_aside_needs_enough_months():
    d = pd.bdate_range("2015-01-01", "2020-12-31")
    a = lg.aside(np.ones(len(d)), np.zeros(len(d)), np.full(len(d), 0.02), d)
    assert a["p_raw"] is None and "표본 부족" in a["reason"]
    d2 = pd.bdate_range("1990-01-01", "2020-12-31")          # 달 수는 충분하지만 '나쁨'인 달이 없음
    a2 = lg.aside(np.ones(len(d2)), np.zeros(len(d2)), np.full(len(d2), 0.02), d2)
    assert a2["p_raw"] is None and a2["out_share"] == 0
    nanrf = np.full(len(d2), 0.02); nanrf[:2000] = np.nan      # 이자율이 없는 앞부분은 검증 구간에서 빠진다
    a3 = lg.aside(np.where(np.arange(len(d2)) // 300 % 2 == 0, 1.0, -1.0), np.cumsum(np.full(len(d2), 0.0002)), nanrf, d2)
    assert a3["first"] >= "1997-08"


def test_bh_correction():
    ps = [0.001, 0.008, 0.039, 0.041, 0.042, 0.06, 0.074, 0.205, 0.212, 0.216, None]
    assert lg.bh(ps, 0.05) == [True, True] + [False] * 9      # 벤자미니-호크버그(1995) 논문의 예: 5% 기준에서 앞의 둘만 통과
    assert lg.bh(ps, 0.10) == [True] * 6 + [False] * 5        # 10% 기준: 6번째(0.06 ≤ 6×0.01)까지. 3·4번째는 혼자서는 못 넘지만 함께 통과한다
    assert lg.bh([0.02, 0.03, 0.03, 0.04, None], 0.10) == [True, True, True, True, False]
    assert lg.bh([None, None], 0.10) == [False, False]


def test_consensus_majority():
    a = np.array([1, 1, 1, 0, -1, -1, np.nan, 1])
    b = np.array([1, 1, 0, 0, -1, 0, 1, -1])
    c = np.array([1, 0, 0, 0, -1, 0, 1, -1])
    e = np.array([1, -1, -1, 1, 0, -1, 1, 0])
    v, net = lg.consensus([a, b, c, e])
    assert list(v[:6]) == [1, 0, 0, 0, -1, -1] and np.isnan(v[6]) and v[7] == 0
    v3, _ = lg.consensus([b, c, e])
    assert v3[0] == 1 and v3[4] == -1 and v3[2] == 0


def test_finalize_marks_only_cells_passing_all_three():
    mk = lambda p, h=True, s=True: dict(aside=dict(p_raw=p, halves_ok=h, hold_ok=s), validation=None)
    out = {"A": dict(items=[mk(0.001), mk(0.002, h=False), mk(0.003, s=False), mk(0.5), dict(aside=dict(p_raw=None, reason="표본 부족"), validation=None)]),
           "B": dict(items=[dict(aside=None, validation=dict(passed=True, p_adj=0.0005)), dict(aside=None, validation=dict(passed=True, p_adj=0.09))]
                           + [dict(aside=None, validation=dict(passed=False, p_adj=0.5)) for _ in range(8)]),
           "_market": {}}
    lg.finalize(out)
    it = out["A"]["items"]
    assert [x["validated"] for x in it] == [True, False, False, False, False]
    assert it[1]["aside"]["bh"] and it[1]["aside"]["reason"] == lg.WHY_HALF and it[2]["aside"]["reason"] == lg.WHY_HOLD
    assert it[3]["aside"]["bh"] is False and it[3]["aside"]["reason"] == lg.WHY_BH
    assert [x["ret_ok"] for x in out["B"]["items"]][:2] == [True, False]     # 0.09는 예전 기준(10%)은 넘지만 10칸을 함께 보는 보정은 못 넘음


# ---------------- 화면용 변환(build_json.legends_of) ----------------
def _cell(p, halves=(0.1, 0.2), bh=False, hold_ok=True, passed=False, rule_sharpe=0.6):
    return dict(n=300, first="2000-01", last="2026-12", out_share=30.0, p=p, p_raw=p, shifts=272, better=int(round(p * 273)) - 1,
                switches_per_year=1.2, rule=dict(sharpe=rule_sharpe, mdd=40.0, cagr=9.0), hold=dict(sharpe=0.5, mdd=55.0, cagr=10.0),
                random_sharpe=0.4, half_p=list(halves), halves_ok=max(halves) < 0.5, hold_ok=hold_ok, bh=bh, passed=passed, reason=None)


def _item(i, verdict, aside, validated=False):
    return dict(id=i, name=i, who=i, verdict=verdict, text="", validated=validated, ret_ok=False, validation=None, aside=aside)


def test_screen_view_says_why_each_cell_is_reference_only(tmp_path, monkeypatch):
    import importlib
    monkeypatch.setenv("GRIDLAB_SITE_DATA", str(tmp_path))
    import gridlab.publish.build_json as bj
    bj = importlib.reload(bj)
    monkeypatch.setattr(bj.S, "OUT", str(tmp_path))
    short = dict(n=40, p=None, p_raw=None, reason="표본 부족")
    doc = dict(
        _summary=dict(aside=dict(tested=7, passed=1, bh=1, raw10=3)),
        AAA=dict(asof="2026-12-07", synthetic=False, leverage=1, items=[
            _item("oneil", -1, _cell(0.40, halves=(0.6, 0.7), hold_ok=False, rule_sharpe=0.4)),
            _item("faber", 1, _cell(0.03, halves=(0.245, 0.6))),
            _item("dual", 0, _cell(0.004, bh=True, passed=True), validated=True),
            _item("turtle", 1, short),
            _item("all", 1, _cell(0.05))]),
        BBB=dict(asof="2026-12-07", synthetic=True, leverage=3, items=[
            _item("faber", 1, _cell(1 / 273, halves=(0.004, 0.005))), _item("dual", 1, _cell(0.30)), _item("turtle", None, short)]),
        CCC=dict(items=None, reason="자료 없음"))
    json.dump(doc, open(tmp_path / "legends.json", "w"))
    v = bj.legends_of("AAA")
    by = {i["id"]: i for i in v["items"]}
    assert set(by) == {"oneil", "faber", "dual", "turtle"} and v["all"]["id"] == "all"          # 종합 판정은 따로
    assert (v["good"], v["bad"], v["neutral"], v["validated"]) == (2, 1, 1, 1) and v["cells"] == dict(tested=7, passed=1)
    o = by["oneil"]["aside"]                                                                 # 세 까닭이 모두 적힌다
    assert o["tested"] and not o["passed"] and len(o["why"]) == 3 and "앞 절반과 뒤 절반 모두" in o["why"][1]
    f = by["faber"]["aside"]                                                                 # 따로 보면 낮지만 여러 칸 기준은 못 넘음 + 뒤 절반
    assert "7칸" in f["why"][0] and "뒤 절반에서" in f["why"][1] and len(f["why"]) == 2 and f["chance_pct"] == 3.0
    assert f["half_pct"] == [25, 60] and (f["first"], f["last"]) == ("2000-02", "2027-01")    # 반올림은 사사오입, 기간은 실제로 들고 있던 달
    assert f["mixed"] and not o["mixed"]        # 연 수익률은 낮은데 위험 대비 수익은 높음 → 화면에서 한 줄로 풀어 줌
    d = by["dual"]["aside"]
    assert d["passed"] and d["why"] is None and by["dual"]["validated"]
    assert by["turtle"]["aside"] == dict(tested=False, passed=False, n=40, why=["과거 기록이 짧거나, '나쁨'인 달이나 그렇지 않은 달이 너무 적어 시험하지 못했습니다."])
    rows = {r["label"]: r for r in f["rows"]}                                                # 하락은 음수로, 그대로 옮김
    assert rows["가장 깊은 하락"]["hold"] == -55.0 and rows["가장 깊은 하락"]["rule"] == -40.0 and rows["연 수익률"]["rule"] == 9.0
    assert by["faber"]["across"] == dict(tested=2, low=2, passed=0) and by["dual"]["across"] == dict(tested=2, low=1, passed=1)
    assert by["turtle"]["across"] is None                                                    # 시험한 종목이 없으면 비움
    b = bj.legends_of("BBB")
    assert b["all"] is None and b["synthetic"] and [i["verdict"] for i in b["items"]] == [1, 1, None] and b["good"] == 2
    bf = b["items"][0]["aside"]                 # 더 좋은 경우가 하나도 없었는데도 여러 칸 기준은 못 넘은 칸: 그 사정을 그대로 적는다
    assert bf["better"] == 0 and "한 칸만 뛰어나서는 넘을 수 없고" in bf["why"][0] and len(bf["why"]) == 1 and bf["half_pct"] == [0, 1]
    assert bj.legends_of("CCC") == dict(items=None, reason="자료 없음") and bj.legends_of("ZZZ") is None
    monkeypatch.setattr(bj, "legends_of", lambda t: 1 / 0)                                     # 이 칸이 잘못돼도 발행은 멈추지 않는다
    assert bj._legends_safe("AAA") is None
