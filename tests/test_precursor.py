"""큰 하락 전조 신호 계산 확인(합성 S&P 자료). GRIDLAB_DATA에 yf__GSPC.csv가 있어야 한다(없으면 만든다)."""
import os, sys, tempfile
D = os.environ.get("GRIDLAB_DATA") or tempfile.mkdtemp(); os.environ["GRIDLAB_DATA"] = D; os.environ.setdefault("GRIDLAB_OUT", tempfile.mkdtemp())
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np, pandas as pd

def _make():
    rng = np.random.default_rng(1); n = 15000; r = rng.normal(3e-4, 0.01, n); r[9000:9005] = -0.012
    idx = pd.bdate_range("1960-01-01", periods=n); c = 100 * np.exp(np.cumsum(r))
    os.environ["GRIDLAB_ASOF"] = str(idx[-1].date())
    pd.DataFrame({"Close": c, "Adj Close": c}, index=idx.tz_localize("America/New_York")).to_csv(os.path.join(D, "yf__GSPC.csv"))
    return idx, c, r

idx, c, r = _make()
from gridlab.macro import precursor as pc

def test_signals():
    s = pc.signals(); cs = pd.Series(c, index=idx)
    x1 = s["pre_small"]["x"]; m = x1.index[200]
    want = int((cs.pct_change() <= -0.015).loc[:m].iloc[-63:].sum()); assert x1.loc[m] == want
    t = s["pre_small"]["thr"]; assert len(t) and np.isfinite(t).all()
    shock = idx[9004] + pd.offsets.MonthEnd(0)
    near = cs.loc[:shock].iloc[-1] >= 0.95 * cs.loc[:shock].iloc[-252:].max()
    assert s["pre_mid"]["sig"].loc[shock] == float(near)
    assert s["pre_credit"]["sig"] is None                       # 신용 자료가 없으면 빠짐
    st = s["pre_stack"]["sig"]; assert set(np.unique(st.values)) <= {0.0, 1.0}
    v = pc.validate(s); assert set(v) == {k for k, _ in pc.SPEC}

if __name__ == "__main__":
    test_signals(); print("ok")
