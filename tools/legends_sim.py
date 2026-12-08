"""거인들의 판정 2차 검증(쉬어 가기)이 시험으로서 공정한지 가짜 가격으로 확인한다. 실제 자료는 쓰지 않는다.

    python tools/legends_sim.py [가짜 가격 개수=400] [세계 목록] [배수 목록]
    python tools/legends_sim.py 1000 iid,iid_t,garch_m 1

세계(가짜 가격을 만드는 방식):
  iid          날마다 독립인 수익률(아무 구조 없음)            → 통과하면 틀린 통과
  iid_t        위와 같지만 꼬리가 두꺼움(큰 등락이 잦음)       → 통과하면 틀린 통과
  garch        변동성이 뭉침, 평균 수익은 늘 같음(대칭)
  garch_m      변동성이 뭉치지만 위험 한 단위당 수익은 늘 같음 → 쉬어 가도 이득이 없는 세계. 통과하면 틀린 통과
  gjr          내릴 때 변동성이 더 커짐(실제 주식과 비슷), 평균 수익은 늘 같음 → 쉬어 가면 조금 이득
  regime       뚜렷한 하락장이 가끔 옴(평균 12개월, 연 −25%)   → 쉬어 가면 실제로 이득. 잡아내야 함
  regime_mild  약한 하락장(연 −10%)
한 줄의 뜻: p<.10 등은 한 칸만 볼 때 그 기준을 넘은 비율. 구조가 없는 세계에서는 기준과 같은 비율(10%·5%·1%)이 나와야 공정하다.
결과(2026-12-08, 실제 자료를 보기 전)는 docs/legends_validation_v2.md 에 적어 두었다."""
import os, sys, time
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import gridlab.core.legends as lg
from multiprocessing import Pool

YEARS = 40; N = YEARS * 252
DATES = pd.bdate_range("1986-01-01", periods=N)

def gen(kind, rng):
    if kind == "iid": return rng.normal(0.08 / 252, 0.18 / np.sqrt(252), N)
    if kind == "iid_t": return 0.08 / 252 + 0.18 / np.sqrt(252) * rng.standard_t(4, N) / np.sqrt(2.0)
    r = np.empty(N)
    if kind in ("garch", "garch_m", "gjr"):
        h = (0.18 ** 2) / 252; lam = (0.08 - 0.03) / 0.18 / np.sqrt(252)
        a, g = (0.02, 0.10) if kind == "gjr" else (0.08, 0.0); om = h * (1 - a - g / 2 - 0.90)
        for i in range(N):
            sg = np.sqrt(h); e = sg * rng.standard_normal()
            r[i] = (0.03 / 252 + lam * sg if kind == "garch_m" else 0.08 / 252) + e
            h = om + (a + g * (e < 0)) * e * e + 0.90 * h
        return r
    mu_b, sd_b, mu_u, sd_u = (-0.25, 0.30, 0.16, 0.14) if kind == "regime" else (-0.10, 0.22, 0.13, 0.15)
    bear = False
    for i in range(N):
        bear = (rng.random() > 1 / 252.0) if bear else (rng.random() < 1 / (4 * 252.0))
        r[i] = rng.normal(mu_b / 252, sd_b / np.sqrt(252)) if bear else rng.normal(mu_u / 252, sd_u / np.sqrt(252))
    return r

def one(args):
    kind, seed, lev = args
    rng = np.random.default_rng(seed)
    r = gen(kind, rng); px = np.exp(np.cumsum(r)); rf = np.full(N, 0.03)
    bench = np.exp(np.cumsum(gen("iid", rng)))
    out_px = px if lev == 1 else np.cumprod(np.maximum(1 + lev * np.expm1(r) - (0.0095 + (lev - 1) * 0.045) / 252, 0.05))
    vs = {"faber": lg.faber(px, DATES)[0], "dual": lg.dual(px, rf, bench)[0], "turtle": lg.turtle(px)[0]}
    vs["all"] = lg.consensus(list(vs.values()))[0]
    res = {}
    for k, v in vs.items():
        d = lg.aside(v, np.log(out_px), rf, DATES)
        res[k] = (d.get("p_raw"), d.get("halves_ok"), d.get("hold_ok"), (d.get("rule") or {}).get("sharpe"), (d.get("hold") or {}).get("sharpe"), d.get("random_sharpe"))
    return kind, lev, res

if __name__ == "__main__":
    nsim = int(sys.argv[1]) if len(sys.argv) > 1 else 400
    kinds = sys.argv[2].split(",") if len(sys.argv) > 2 else ["iid", "iid_t", "garch", "garch_m", "gjr", "regime", "regime_mild"]
    levs = [int(x) for x in sys.argv[3].split(",")] if len(sys.argv) > 3 else [1]
    jobs = [(k, 1000 + i, L) for k in kinds for L in levs for i in range(nsim)]
    t0 = time.time()
    with Pool(os.cpu_count() or 2) as pool: rows = pool.map(one, jobs, chunksize=4)
    print(f"{len(jobs)}개 계산 {time.time() - t0:.0f}초")
    for k in kinds:
        for L in levs:
            sel = [r[2] for r in rows if r[0] == k and r[1] == L]
            for rule in ("faber", "dual", "turtle", "all"):
                x = [s[rule] for s in sel]; ps = np.array([a[0] if a[0] is not None else np.nan for a in x]); ok = np.isfinite(ps)
                hv = np.array([bool(a[1]) for a in x]); sh = np.array([bool(a[2]) for a in x]); f = lambda m: 100 * np.mean(m[ok])
                print("%-11s %d배 %-6s %4d개 | p<.10 %5.1f%%  p<.05 %5.1f%%  p<.01 %5.1f%% | 세 조건 모두(p<.10) %5.1f%%  (p<.01) %5.1f%% | 샤프: 보유 %.2f 아무 때나 %.2f 규칙 %.2f" % (
                    k, L, rule, ok.sum(), f(ps < 0.10), f(ps < 0.05), f(ps < 0.01), f((ps < 0.10) & hv & sh), f((ps < 0.01) & hv & sh),
                    np.mean([a[4] for a in x if a[4] is not None]), np.mean([a[5] for a in x if a[5] is not None]), np.mean([a[3] for a in x if a[3] is not None])))
