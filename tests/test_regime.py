"""regime.py 계산이 지금 점수 계산(score_null.table_fast = score.table)과 같고, 새 점수·5년 큰 흐름·가짜 가격이 뜻대로인지 확인."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np, pandas as pd
from gridlab.core import score as sc, score_null as sn, regime as rg

def _walk(n=6000, seed=3):
    r = np.random.default_rng(seed).normal(0.0003, 0.012, n); return np.concatenate([[0.0], np.cumsum(r)])

def _pos(n):
    idx = pd.bdate_range("1990-01-01", periods=n); return idx, sc._positions(idx)

def test_old_score_matches_table_fast():
    lu = _walk(); idx, pos = _pos(len(lu))
    old, new, f1 = rg.scores(lu, lu, pos); s0, f0 = sn.table_fast(lu, lu, pos)
    assert np.array_equal(np.nan_to_num(old, nan=-1), np.nan_to_num(s0, nan=-1)); assert np.allclose(np.nan_to_num(f1), np.nan_to_num(f0))

def test_new_score_slow():
    lu = _walk(seed=5); idx, pos = _pos(len(lu)); old, new, f1 = rg.scores(lu, lu, pos)
    pg = sc._exp_pct(np.array([sc._gap(lu[:i + 1]) for i in pos])); pd_ = sc._exp_pct(np.array([lu[i] - lu[i - 755:i + 1].max() for i in pos]))
    pm = sc._exp_pct(np.array([lu[i - 21] - lu[i - 252] for i in pos]))
    want = np.clip(np.ceil(sc._exp_pct((pg + pd_ + 1 - pm) / 3, sc.MIN_OBS2) * 10 - 1e-9), 1, 10)
    assert np.array_equal(np.nan_to_num(new, nan=-1), np.nan_to_num(want, nan=-1))
    assert np.isfinite(new).sum() == np.isfinite(old).sum() > 100

def test_trend_labels():
    lu = _walk(seed=7); idx, pos = _pos(len(lu)); p = pd.Series(np.exp(lu))
    want = (p > p.shift(1260)).values[pos].astype(float)
    assert pos.min() >= 1260 and np.array_equal(rg.trend_labels(lu, pos), want)

def test_delta_and_shuffle():
    s = np.array([1] * 20 + [9] * 20 + [1] * 20 + [9] * 20, float); f = np.array([0.2] * 20 + [0.0] * 20 + [0.0] * 20 + [0.1] * 20)
    lab = np.array([0] * 40 + [1] * 40, float)
    assert abs(rg.delta(s, f, lab, a=0.0) - (0.2 - (-0.1))) < 1e-12
    u = np.random.default_rng(1).random(200); ii = rg.shuffle_from_u(1000, u)
    assert len(ii) == 1000 and ii.min() >= 0 and ii.max() < 1000 and np.array_equal(ii[:63], (int(u[0] * 1000) + np.arange(63)) % 1000)

if __name__ == "__main__":
    for k, v in list(globals().items()):
        if k.startswith("test_"): v(); print("ok", k)
