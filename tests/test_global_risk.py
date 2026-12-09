"""세계 위험 신호 검증 함수의 기본 동작(합성 자료)."""
import numpy as np, pandas as pd
from gridlab.macro import global_risk as gr

def test_uninv_rule():
    s = pd.Series([0.5] * 12 + [-0.1, -0.2, -0.3, -0.1, 0.2, 0.3], index=pd.date_range("2000-01-31", periods=18, freq="ME"))
    sig = gr._uninv(s)
    assert sig.iloc[16] == 1.0          # 직전 12개월에 역전 4개월, 지금 0 이상
    assert sig.iloc[14] == 0.0          # 아직 역전 중

def test_evaluate_strong_and_random():
    rng = np.random.default_rng(0); n = 800
    on = np.zeros(n, bool)
    for st in range(50, n, 120): on[st:st + 12] = True
    y = np.where(on, rng.random(n) < 0.6, rng.random(n) < 0.08).astype(float)
    r = gr.evaluate(on, y)
    assert r["passed"] and r["p"] < 0.05
    y2 = (rng.random(n) < 0.1).astype(float)
    assert not gr.evaluate(on, y2)["passed"]

if __name__ == "__main__":
    test_uninv_rule(); test_evaluate_strong_and_random(); print("ok")
