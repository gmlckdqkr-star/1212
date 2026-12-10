"""변동성 상태로 출발 분산 조정(외부 검토 2차 4번, docs/vol_range_plan.md · docs/vol_range_result.md).

k = c × (σ목표 ÷ σ모형)^w, σ목표 = 0.5 × 내재 변동성 + 0.5 × 최근 21거래일 실현 변동성(연율),
σ모형 = 조정 전 경로모형(경로 4,000개, 21거래일)의 10~90% 폭에서 낸 연율 변동성. 출발 분산(sig2_next)에 k²를 곱한다."""
import numpy as np
from gridlab.core import engine as en

C_FIT, W_FIT = 0.85, 0.6          # 앞 절반(2012-01-10까지)에서 정한 값. 바꾸지 않음
FAMS = {"SPX": "VIXCLS", "NDX": "VXNCLS", "SEMI": "VXNCLS"}   # 시험한 세 묶음만(반도체 = VXN × 베타)

def sigma_model(g, pool, st, dr, seed=1, n=4000, h=21):
    out = en.simulate(g, pool, st, 0.0, 1.0, 0.0, dr, n=n, H=h, seed=seed)
    ci = out["cps"].index(h); lq = np.quantile(np.log(out["cp"]["P"][ci] / st["P0"]), [0.1, 0.9])
    return float((lq[1] - lq[0]) / 2.563 / np.sqrt(h / 252))

def k_factor(g, pool, st, dr, iv, rv21, c=C_FIT, w=W_FIT, seed=1):
    sm = sigma_model(g, pool, st, dr, seed=seed)
    return float(c * ((0.5 * iv + 0.5 * rv21) / sm) ** w)

def scaled(g, k):
    g2 = dict(g); g2["sig2_next"] = float(g["sig2_next"]) * k * k
    return g2
