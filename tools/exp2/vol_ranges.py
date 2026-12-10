"""4번(변동성 상태로 범위 폭 조정) 시점별 시뮬레이션 분위수. 계획: docs/vol_range_plan.md.

    python tools/exp2/vol_ranges.py <SEMI|NDX|SPX> <출력 폴더> [프로세스 수]

내재 변동성이 있는 첫 달부터 21거래일마다, 그날까지 자료로 cgarch를 맞추고 매일 백테스트와 같은 엔진으로 경로 4,000개·126거래일.
21·63·126거래일 뒤 로그 가격 분위수(5%~95%, 19개)와 실제 값, 그날 내재·실현 변동성을 저장한다."""
import os, sys, time
import multiprocessing as mp
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C
ADJ = None   # 넣은 판 재시험: (c, w). docs/vol_range_plan.md '넣은 판 시험 방식'
H = (21, 63, 126); QS = np.round(np.arange(0.05, 0.951, 0.05), 2); NPATH = 4000; STEP = 21
IVSRC = {"SPX": "VIXCLS", "NDX": "VXNCLS", "SEMI": "VXNCLS"}

def fred(sid):
    from gridlab import settings as S
    x = pd.read_csv(os.path.join(S.DATA, f"fred_{sid}.csv"))
    return pd.Series(pd.to_numeric(x["value"], errors="coerce").values, index=pd.to_datetime(x["date"])).dropna().loc[:S.ASOF]

def points(fam):
    C.setup()
    from gridlab.core import gridlib as gl
    U = gl.build_underlyings()[fam]; iv = fred(IVSRC[fam])
    d = U.index; start = d.searchsorted(iv.index[0] + pd.Timedelta(days=30))
    start = max(start, 900)
    return [i for i in range(start, len(d) - 21, STEP)]

def one(args):
    fam, q, i = args
    C.setup()
    from gridlab.core import gridlib as gl, cgarch as cg, config as cf, engine as en
    info = C.setup()[fam]; U = gl.build_underlyings()[fam]; idx = U["idx"]; dates = idx.index
    Ud = U.iloc[:i + 1]
    g = cg.fit_cgarch(Ud["logr"], variant="beta-t", rho_max=0.9975); pool = gl.build_pool(Ud, g)
    e = pd.DataFrame({"Close": idx, "Low": idx * np.exp(U["lo"].where(U["valid"], np.minimum(U["logr"], 0)) - U["logr"]),
                      "High": idx * np.exp(U["hi"].where(U["valid"], np.maximum(U["logr"], 0)) - U["logr"])})
    st = en.initial_state(idx.iloc[:i + 1], e.iloc[:i + 1], info["theta"])
    dr = cf.drift_spec(fam, asof=dates[i], w_bust=0.15, mu_bust=info["bust"], w_boom=0.15, p_arith=0.5)
    iv = fred(IVSRC[fam]).reindex(dates[:i + 1]).ffill().iloc[-1] / 100
    rv = float(U["logr"].iloc[i - 20:i + 1].std() * np.sqrt(252))
    beta = None
    if fam == "SEMI":
        x = pd.DataFrame({"s": U["r"], "n": gl.build_underlyings()["NDX"]["r"]}).dropna().loc[:dates[i]].iloc[-252:]
        beta = float(np.polyfit(x["n"], x["s"], 1)[0])
    kk = None
    if ADJ is not None:
        from gridlab.core import voladj
        kk = voladj.k_factor(g, pool, st, dr, float(iv) * (beta if fam == "SEMI" else 1.0), rv, ADJ[0], ADJ[1], seed=5000 + q)
        g = voladj.scaled(g, kk)
    out = en.simulate(g, pool, st, 0.0, 1.0, 0.0, dr, n=NPATH, H=max(H), seed=5000 + q)
    P0 = st["P0"]; rows = []
    for h in H:
        if i + h >= len(idx): continue
        ci = out["cps"].index(h)
        lq = np.quantile(np.log(out["cp"]["P"][ci] / P0), QS)
        real = float(np.log(idx.iloc[i + h] / idx.iloc[i]))
        rows.append(dict(fam=fam, t0=str(dates[i].date()), h=h, real=real, iv=float(iv), rv21=rv, beta=beta, vol_now=float(np.sqrt(g["sig2_next"] * 252)), k=kk,
                         **{"q%02d" % int(round(a * 100)): float(v) for a, v in zip(QS, lq)}))
    return rows

if __name__ == "__main__":
    fam, outdir = sys.argv[1], sys.argv[2]; k = int(sys.argv[3]) if len(sys.argv) > 3 else 4
    if len(sys.argv) > 5: ADJ = (float(sys.argv[4]), float(sys.argv[5]))
    os.makedirs(outdir, exist_ok=True); t = time.time()
    P = points(fam)
    with mp.get_context("fork").Pool(k) as pool:
        res = pool.map(one, [(fam, q, i) for q, i in enumerate(P)], chunksize=2)
    df = pd.DataFrame([r for rr in res for r in rr])
    df.to_csv(os.path.join(outdir, f"vr_{fam}{'_adj' if ADJ else ''}.csv"), index=False)
    print(fam, "points", len(P), "rows", len(df), "%.0fs" % (time.time() - t))
