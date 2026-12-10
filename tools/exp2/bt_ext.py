"""2번(늘린 사건 표본)·1번(재확인) 순차 백테스트를 한 계열씩. 계획: docs/lev_power_plan.md, docs/multitest_plan.md.

    python tools/exp2/bt_ext.py <계열 이름> <출력 폴더> [프로세스 수]

계열 이름: SEMI·NDX·SPX(2배만 새로 계산), I_<지수>(예: I_GDAXI, 1·2·3배), FF_<업종>(1배만).
엔진·설정은 run_all.py의 매일 백테스트와 같다(w_bust 0.15, p_arith 0.5, w_boom 0.15, 경로 20,000, 10년)."""
import os, sys, time
import multiprocessing as mp
import pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C

def work(args):
    fam, part, nparts = args
    info = C.setup()[fam]
    from gridlab.core import backtest as bt
    out = []
    jobs = []
    if info["kind"] == "old":
        jobs = [(2.0, ("L3",), "L2")]
    elif info["kind"] == "ff6":
        jobs = [(3.0, ("L1",), None)]
    else:
        jobs = [(3.0, ("L3", "L1"), None), (2.0, ("L3",), "L2")]
    for L, levs, rename in jobs:
        df, _ = bt.run_instances(fam, info["theta"], info["x0"], info["bust"], part=part, nparts=nparts, w_bust=0.15, p_arith=0.5, w_boom=0.15, L=L, levs=levs)
        if rename and len(df): df["lev"] = df["lev"].replace({"L3": rename})
        out.append(df)
    return pd.concat(out) if out else pd.DataFrame()

if __name__ == "__main__":
    fam, outdir = sys.argv[1], sys.argv[2]; k = int(sys.argv[3]) if len(sys.argv) > 3 else 4
    os.makedirs(outdir, exist_ok=True); t = time.time()
    with mp.get_context("fork").Pool(k) as pool:
        parts = pool.map(work, [(fam, p, k) for p in range(k)])
    df = pd.concat(parts)
    df.to_csv(os.path.join(outdir, f"bt_{fam}.csv"), index=False)
    print(fam, "rows", len(df), "%.0fs" % (time.time() - t))
