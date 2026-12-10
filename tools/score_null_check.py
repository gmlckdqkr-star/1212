"""가격 위치 점수 검증이 '아무 관계 없는 가짜 가격'을 얼마나 자주 통과시키는지(틀린 통과), 진짜 효과가 있을 때 얼마나 잡아내는지 재는 도구.

    python tools/score_null_check.py null 26 300 200 1     # 관계 없음, 26년, 가짜 300개, 경로 대조 200번, 씨앗 1
    python tools/score_null_check.py alt 26 300 200 1      # 평균 회귀를 심은 가짜(반감기 2.5년, 크기 20%)
    python tools/score_null_check.py pool 26 60 150 1 12   # 같이 움직이는 12종목 묶음, 관계 없음

출력: 현행 기준(짝 부트스트랩 p<0.10) 통과 비율과 경로 대조(p<0.10) 통과 비율."""
import os, sys, time
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from gridlab.core import score as sc, score_null as sn

def fake(n, rng, mu=0.07, vol=0.22, mr=False, common=None, rho=0.0):
    """일별 로그 수익률 n개. 변동성 뭉침(GARCH)과 두꺼운 꼬리. mr=True면 반감기 2.5년·크기 20%의 평균 회귀 성분을 섞는다(전체 변동성은 같게)."""
    v = vol ** 2 / 252; s_tr = 0.20; phi = 0.5 ** (1 / (252 * 2.5)); q = s_tr ** 2 * (1 - phi ** 2)
    vp = v - q if mr else v
    z = rng.standard_t(6, n) / np.sqrt(1.5)
    if common is not None: z = np.sqrt(rho) * common + np.sqrt(1 - rho) * z
    r = np.empty(n); hv = vp
    for i in range(n):
        e = np.sqrt(hv) * z[i]; r[i] = e + mu / 252 - 0.5 * hv; hv = vp * 0.02 + 0.90 * hv + 0.08 * e * e
    if mr:
        x = np.empty(n); x0 = rng.normal(0, s_tr); u = rng.normal(0, np.sqrt(q), n)
        for i in range(n): x0 = phi * x0 + u[i]; x[i] = x0
        r = r + np.diff(np.concatenate([[0.0], x]))
    return r

def old_and_new(lu, idx, reps, seed):
    pos = sc._positions(idx); s, f1 = sn.table_fast(lu, lu, pos)
    ok = np.isfinite(s) & np.isfinite(f1)
    if ok.sum() < 120: return None
    d, p = sc._boot_p(s[ok], f1[ok]); rho = pd.Series(s[ok]).corr(pd.Series(f1[ok]), method="spearman")
    old = bool(d is not None and d > 0 and p is not None and p < 0.10 and rho < 0)
    r = sn.path_null(lu, lu, pos, reps=reps, seed=seed)
    new = bool(r["diff"] is not None and r["diff"] > 0 and r["p"] < 0.10 and rho < 0)
    return old, new, d

if __name__ == "__main__":
    mode, yrs, N, reps, seed = sys.argv[1], float(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5])
    K = int(sys.argv[6]) if len(sys.argv) > 6 else 12
    rng = np.random.default_rng(seed); n = int(yrs * 252); idx = pd.bdate_range("1960-01-01", periods=n + 1); t = time.time()
    if mode in ("null", "alt"):
        res = [x for x in (old_and_new(np.concatenate([[0.0], np.cumsum(fake(n, rng, mr=mode == "alt"))]), idx, reps, 100 + k) for k in range(N)) if x]
        print(f"{mode} {yrs:g}y N {len(res)}: old pass {np.mean([x[0] for x in res]):.3f}  path-null pass {np.mean([x[1] for x in res]):.3f}  mean diff {np.mean([x[2] for x in res if x[2] is not None])*100:+.1f}%p  ({time.time()-t:.0f}s)", flush=True)
    else:
        pos = sc._positions(idx); hit = 0; tot = 0
        for k in range(N):
            common = rng.standard_t(6, n) / np.sqrt(1.5)
            LU = np.column_stack([np.concatenate([[0.0], np.cumsum(fake(n, rng, mr=mode == "poolalt", common=common, rho=0.6))]) for _ in range(K)])
            r = sn.pooled_null(LU, pos, reps=reps, seed=200 + k)
            if r["stat"] is None: continue
            tot += 1; hit += bool(r["stat"] > 0 and r["p"] < 0.10)
        print(f"{mode} {yrs:g}y K {K} N {tot}: pooled pass {hit/max(tot,1):.3f}  ({time.time()-t:.0f}s)", flush=True)
