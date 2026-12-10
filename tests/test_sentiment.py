"""심리 쏠림·반도체 신호 검증 함수의 기본 동작(합성 자료)."""
import numpy as np, pandas as pd
from gridlab.macro import sentiment as se

def test_rule_fixed_and_prior():
    x = pd.Series(np.r_[np.full(70, 50.0), 75.0, 25.0, 50.0], index=pd.date_range("2000-01-31", periods=73, freq="ME"))
    hi, _ = se._rule(x, ("fix", "hi")); lo, _ = se._rule(x, ("fix", "lo"))
    assert hi.iloc[70] == 1 and lo.iloc[71] == 1 and hi.iloc[72] == 0
    q, thr = se._rule(x, ("q10", "hi"))
    assert np.isnan(q.iloc[10]) and q.iloc[70] == 1          # 이전 60개월 미만이면 신호 없음, 그 뒤는 이전 자료만으로 문턱

def test_evaluate_contrarian_and_random():
    rng = np.random.default_rng(0); n = 600
    on = np.zeros(n, bool)
    for st in range(30, n, 90): on[st:st + 8] = True
    y = np.where(on, 0.12, 0.03) + rng.normal(0, 0.05, n)
    r = se.evaluate(on, y, +1, se.SENT_RULE)            # 비관 쏠림 뒤 높았다
    assert r["passed"] and r["p"] < 0.05
    assert not se.evaluate(on, y, -1, se.SENT_RULE)["passed"]      # 낙관 쏠림 방향으로 보면 반대
    y2 = rng.normal(0.03, 0.05, n)
    assert not se.evaluate(on, y2, +1, se.SENT_RULE)["passed"]
    r2 = se.evaluate(on, -y, +1, se.SEMI_RULE, two_sided=True)       # 양쪽 검정은 방향이 반대여도 잡는다
    assert r2["checks"]["null"]
