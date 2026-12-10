"""시장 국면·큰 흐름을 반영하면 가격 위치 점수가 더 믿을 만해지는지 시험하는 계산(docs/regime_plan.md, 결과 보기 전에 적은 방법 그대로).

가. 금리 국면(미국 10년 금리 월평균의 12개월 변화)으로 나눠, 낮은 점수 − 높은 점수 1년 뒤 수익률 차이가 국면마다 다른가.
나. 그 종목 자신의 큰 흐름(5년 전보다 오른 상태인가)으로 나눠 같은 것을 본다(처음 적은 200일선은 시험 자료에서 표본이 구조적으로 안 생겨 결과 전 바꿈).
다. 큰 흐름(12-1개월 모멘텀)을 셋째 재료로 넣은 새 점수가 지금 점수보다 나은가.
가짜 가격은 score_null과 같은 63거래일 묶음 섞기. 여러 종목을 함께 볼 때는 반복마다 같은 0~1 난수로 묶음 시작점을 정해
기간이 같은 종목끼리는 같은 날짜 묶음을 쓰게 한다(종목끼리 같이 움직이는 성질을 남김)."""
import os
import numpy as np, pandas as pd
from .. import settings as S
from . import score as sc, score_null as sn

BLOCK = 63
MOM_FAR, MOM_NEAR = 252, 21          # 12-1개월 모멘텀
BIG = 1260                           # 큰 흐름: 5년(1260거래일) 전 가격과 견줌
MIN_REG, MIN_HALF = 12, 6            # 국면마다 낮은·높은 점수 달 최소 개수(전체 / 절반)

# ---------------- 국면 표시 ----------------
def rate_labels(dates):
    """각 날짜(월말)의 금리 국면: 1 = 금리 오르는 때(10년 금리 월평균 > 12개월 전 월평균), 0 = 내리는 때(같거나 낮음), NaN = 자료 없음."""
    f = os.path.join(S.DATA, "fred_DGS10.csv")
    x = pd.read_csv(f); s = pd.Series(pd.to_numeric(x["value"], errors="coerce").values, index=pd.to_datetime(x["date"])).dropna()
    s = s.loc[:S.ASOF]
    m = s.groupby([s.index.year, s.index.month]).mean()
    out = np.full(len(dates), np.nan)
    for j, d in enumerate(pd.DatetimeIndex(dates)):
        k, k0 = (d.year, d.month), (d.year - 1, d.month)
        if k in m.index and k0 in m.index: out[j] = 1.0 if m[k] > m[k0] else 0.0
    return out

def trend_labels(lu, pos):
    """1 = 그날 가격이 5년(1260거래일) 전보다 높음(큰 흐름 오름), 0 = 같거나 낮음(큰 흐름 내림). pos의 모든 i는 1260 이상(score._positions)."""
    return (lu[pos] - lu[pos - BIG] > 0).astype(float)

# ---------------- 점수(지금 / 새) ----------------
def scores(lu, ls, pos):
    """지금 점수(score.table과 같은 값)와 새 점수(셋째 재료 = 1 − 12-1개월 모멘텀 확장 백분위), 1년 뒤 수익률."""
    n = len(lu)
    pg = sn.exp_pct(sn.gaps(lu, pos), sc.MIN_OBS)
    pd_ = sn.exp_pct(np.array([ls[i] - ls[i - sc.H3 + 1:i + 1].max() for i in pos]), sc.MIN_OBS)
    pm = sn.exp_pct(lu[pos - MOM_NEAR] - lu[pos - MOM_FAR], sc.MIN_OBS)
    old = np.clip(np.ceil(sn.exp_pct((pg + pd_) / 2.0, sc.MIN_OBS2) * 10 - 1e-9), 1, 10)
    new = np.clip(np.ceil(sn.exp_pct((pg + pd_ + (1.0 - pm)) / 3.0, sc.MIN_OBS2) * 10 - 1e-9), 1, 10)
    f1 = np.full(len(pos), np.nan); m = pos + sc.H1 < n
    f1[m] = np.exp(ls[pos[m] + sc.H1] - ls[pos[m]]) - 1
    return old, new, f1

# ---------------- 통계 ----------------
def diff(score, f1, mask=None, k=12):
    ok = np.isfinite(score) & np.isfinite(f1)
    if mask is not None: ok &= np.asarray(mask, bool)
    s = score[ok]; f = f1[ok]; lo = s <= 3; hi = s >= 8
    if lo.sum() < k or hi.sum() < k: return None
    return float(f[lo].mean() - f[hi].mean())

def delta(score, f1, lab, mask=None, k=MIN_REG, a=1.0):
    """Δ = 차이(lab == a) − 차이(lab == 1 − a). 표본이 모자라면 None."""
    base = np.ones(len(score), bool) if mask is None else np.asarray(mask, bool)
    dA = diff(score, f1, base & (lab == a), k); dB = diff(score, f1, base & (lab == 1 - a), k)
    return None if dA is None or dB is None else dA - dB

def stats(lu, ls, pos, rate, half):
    """한 종목(실제든 가짜든)의 시험 통계. rate: 금리 국면(날짜에 고정), half: 앞 절반 표시(True = 앞)."""
    old, new, f1 = scores(lu, ls, pos); tr = trend_labels(lu, pos)
    out = dict(d_old=diff(old, f1), d_new=diff(new, f1))
    # 가: 내리는 때(0) − 오르는 때(1) / 나: 오르는 흐름(1) − 내리는 흐름(0)
    for key, lab, a in (("rate", rate, 0.0), ("trend", tr, 1.0)):
        out[key] = delta(old, f1, lab, None, MIN_REG, a)
        out[key + "_h1"] = delta(old, f1, lab, half, MIN_HALF, a)
        out[key + "_h2"] = delta(old, f1, lab, ~half, MIN_HALF, a)
    return out, (old, new, f1, tr)

def hit(score, f1, mask=None, k=12):
    ok = np.isfinite(score) & np.isfinite(f1)
    if mask is not None: ok &= np.asarray(mask, bool)
    return sc.hit_rate(score[ok], f1[ok]) if ok.sum() and (score[ok] <= 3).sum() >= k and (score[ok] >= 8).sum() >= k else None

# ---------------- 가짜 가격 ----------------
def shuffle_from_u(n, u, block=BLOCK):
    nb = int(np.ceil(n / block)); st = np.floor(u[:nb] * n).astype(int)
    return ((st[:, None] + np.arange(block)[None, :]).ravel()[:n]) % n

def fake(lu, ls, u):
    du = np.diff(lu); ds = np.diff(ls); ii = shuffle_from_u(len(du), u)
    return np.concatenate([[0.0], np.cumsum(du[ii])]), np.concatenate([[0.0], np.cumsum(ds[ii])])

KEYS = ["d_old", "d_new", "rate", "rate_h1", "rate_h2", "trend", "trend_h1", "trend_h2"]

def _rep_job(args):
    """반복 몇 개를 한 번에. 돌려주는 것: 반복 × 종목 × 통계 배열(NaN = 표본 부족)."""
    reps, data, umax = args
    out = np.full((len(reps), len(data), len(KEYS)), np.nan)
    for r_i, (r, u) in enumerate(reps):
        for k, (lu, ls, pos, rate, half) in enumerate(data):
            st, _ = stats(*fake(lu, ls, u), pos, rate, half)
            out[r_i, k] = [np.nan if st[x] is None else st[x] for x in KEYS]
    return out

def null_matrix(data, reps=1000, seed=11, jobs=None):
    """data: [(lu, ls, pos, rate, half)]. 반복마다 같은 u를 모든 종목에 쓴다."""
    nmax = max(len(d[0]) for d in data); nb = int(np.ceil(nmax / BLOCK))
    rng = np.random.default_rng(seed); U = [(r, rng.random(nb)) for r in range(reps)]
    n = max(1, jobs or min(4, os.cpu_count() or 1)); chunks = [U[i::n] for i in range(n)]
    args = [(c, data, nb) for c in chunks]
    try:
        if n == 1: raise RuntimeError("single")
        import multiprocessing as mp
        with mp.get_context("fork").Pool(n) as pool: res = pool.map(_rep_job, args)
    except Exception:
        res = [_rep_job(a) for a in args]
    M = np.full((reps, len(data), len(KEYS)), np.nan)
    for c, rr in zip(chunks, res):
        for (r, _), row in zip(c, rr): M[r] = row
    return M
