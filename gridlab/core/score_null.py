"""가격 위치 점수 검증을 '구조 없는 가짜 가격'과 견주는 방법(경로 대조 검증)과, 여러 종목을 묶어 보는 검증.

왜: score.validate의 부트스트랩 p는 (점수, 1년 뒤 수익률) 짝을 12개월 묶음으로 다시 뽑는데, 1년 수익률이 서로 11개월씩 겹치고
점수도 몇 해씩 이어져서 흔들림을 작게 잡는다. 아무 관계 없는 가짜 가격에서도 'p<0.10'이 약 20% 나온다(2026-12-08, tools/score_null_check.py).

방법: 그 종목의 일별 수익률을 63거래일 묶음으로 순서만 섞어 가짜 가격을 만든다(하루하루의 크기·분포·석 달 안의 뭉침은 그대로,
그보다 긴 '쌀 때 사면 오른다'는 구조만 없어짐). 가짜 가격마다 점수와 1년 뒤 수익률을 똑같이 다시 계산해
낮은 점수(1~3) − 높은 점수(8~10) 평균 수익률 차이를 구하고, 실제 차이 이상인 가짜의 비율을 p로 쓴다.
계산은 score.table과 같은 값을 내는 빠른 식을 쓴다(tests/test_score_null.py에서 같음을 확인)."""
import numpy as np
from . import score as sc

BLOCK = 63

def gaps(lu, pos):
    """score._gap(lu[:i+1])을 pos의 모든 i에 대해 한 번에. pos의 모든 i는 756 이상이어야 한다."""
    n = len(lu); k = np.arange(n, dtype=float)
    Sy = np.concatenate([[0.0], np.cumsum(lu)]); Sky = np.concatenate([[0.0], np.cumsum(k * lu)])
    out = np.empty(len(pos))
    for j, i in enumerate(pos):
        f = []
        for w in (i + 1, min(i + 1, 3780)):
            a = i + 1 - w
            sy = Sy[i + 1] - Sy[a]; sky = (Sky[i + 1] - Sky[a]) - a * sy            # 창 안에서 0부터 센 날짜 번호 기준
            sk = w * (w - 1) / 2.0; skk = (w - 1) * w * (2 * w - 1) / 6.0
            b = (sky - sk * sy / w) / (skk - sk * sk / w)
            f.append(sy / w + b * ((w - 1) - sk / w))
        y1 = lu[i - 251:i + 1]
        f.append(np.median(y1)); f.append(np.median(lu[i - 755:i + 1])); f.append(lu[i - 199:i + 1].mean()); f.append(0.5 * (y1.max() + y1.min()))
        out[j] = lu[i] - np.median(f)
    return out

def exp_pct(x, min_obs):
    """score._exp_pct와 같은 값(벡터 계산)."""
    x = np.asarray(x, float); ok = np.isfinite(x); m = len(x)
    le = (x[None, :] <= x[:, None]) & ok[None, :] & np.tri(m, dtype=bool)
    cnt = np.cumsum(ok); out = np.full(m, np.nan)
    good = ok & (cnt >= min_obs)
    out[good] = le.sum(1)[good] / cnt[good]
    return out

def table_fast(lu, ls, pos):
    """월말 위치 pos에서의 점수와 1년 뒤 수익률(score.table과 같은 값)."""
    n = len(lu)
    gap = gaps(lu, pos)
    dd = np.array([ls[i] - ls[i - sc.H3 + 1:i + 1].max() for i in pos])
    pc = exp_pct((exp_pct(gap, sc.MIN_OBS) + exp_pct(dd, sc.MIN_OBS)) / 2.0, sc.MIN_OBS2)
    score = np.clip(np.ceil(pc * 10 - 1e-9), 1, 10)
    f1 = np.full(len(pos), np.nan); m = pos + sc.H1 < n
    f1[m] = np.exp(ls[pos[m] + sc.H1] - ls[pos[m]]) - 1
    return score, f1

def diff_stat(score, f1):
    """낮은 점수(1~3) − 높은 점수(8~10) 1년 뒤 평균 수익률 차이. 어느 한쪽이 12개월 미만이면 None(현행과 같은 조건)."""
    ok = np.isfinite(score) & np.isfinite(f1); s = score[ok]; f = f1[ok]
    lo = s <= 3; hi = s >= 8
    if lo.sum() < 12 or hi.sum() < 12: return None
    return float(f[lo].mean() - f[hi].mean())

def _shuffle_index(n, rng, block=BLOCK):
    """길이 n의 날짜 번호를 block일 묶음으로 다시 뽑는다(끝은 처음으로 이어 붙임)."""
    st = rng.integers(0, n, int(np.ceil(n / block)))
    return ((st[:, None] + np.arange(block)[None, :]).ravel()[:n]) % n

def path_null(lu, ls, pos, reps=1000, seed=11, block=BLOCK):
    """한 종목. 반환: dict(diff, p, reps_ok). diff가 None이면(표본 부족) p도 None."""
    lu = np.asarray(lu, float); ls = np.asarray(ls, float)
    d0 = diff_stat(*table_fast(lu, ls, pos))
    if d0 is None: return dict(diff=None, p=None, reps_ok=0)
    du = np.diff(lu); ds = np.diff(ls); rng = np.random.default_rng(seed); ge = 0; ok = 0
    for _ in range(reps):
        ii = _shuffle_index(len(du), rng, block)
        d = diff_stat(*table_fast(np.concatenate([[0.0], np.cumsum(du[ii])]), np.concatenate([[0.0], np.cumsum(ds[ii])]), pos))
        if d is None: continue
        ok += 1; ge += d >= d0
    return dict(diff=d0, p=(1 + ge) / (1 + ok), reps_ok=ok)

def pooled_null(LU, pos, reps=1000, seed=11, block=BLOCK):
    """여러 종목을 같은 날짜 줄에 맞춘 로그 가격 행렬 LU(날짜 × 종목)로 묶음 검증.
    통계량 = 종목별 차이의 평균. 가짜 가격은 모든 종목에 같은 날짜 묶음을 써서(같은 날 같이 움직이는 성질을 지킴) 만든다."""
    LU = np.asarray(LU, float); K = LU.shape[1]
    def stat(M):
        d = [diff_stat(*table_fast(M[:, c], M[:, c], pos)) for c in range(K)]
        d = [x for x in d if x is not None]
        return (float(np.mean(d)) if d else None), d
    s0, each = stat(LU)
    if s0 is None: return dict(stat=None, p=None, each=[], reps_ok=0)
    dU = np.diff(LU, axis=0); rng = np.random.default_rng(seed); ge = 0; ok = 0
    for _ in range(reps):
        ii = _shuffle_index(len(dU), rng, block)
        s, _ = stat(np.vstack([np.zeros((1, K)), np.cumsum(dU[ii], axis=0)]))
        if s is None: continue
        ok += 1; ge += s >= s0
    return dict(stat=s0, p=(1 + ge) / (1 + ok), each=each, n_used=len(each), reps_ok=ok)
