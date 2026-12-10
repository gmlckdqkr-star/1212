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

def test_ages():
    on = [0, 1, 1, 0, 0, 1, 1, 0, 0, 0, 0, 0, 0, 1, 1]
    a = gr.ages(on)
    assert list(a[:7]) == [-1, 0, 1, -1, -1, 4, 5]      # 1~5개월 꺼짐은 같은 구간으로 이어 봄
    assert list(a[13:]) == [0, 1]                        # 6개월 이상 꺼진 뒤면 새 구간

def test_on_since():
    idx = pd.date_range("2020-01-31", periods=12, freq="ME")
    sig = pd.Series([0, 0, 0, 1, 1, 0, 1, 1, 1, 1, 1, 1], index=idx, dtype=float)
    assert gr._on_since(sig) == dict(on_since="2020-04", age_m=8)
    assert gr._on_since(sig.iloc[:6]) is None

if __name__ == "__main__":
    test_uninv_rule(); test_evaluate_strong_and_random(); test_ages(); test_on_since(); print("ok")
