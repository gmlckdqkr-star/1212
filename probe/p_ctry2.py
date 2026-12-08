"""나라별 ETF 검증, 실제 자료로 한 번(docs/country_validation_plan.md의 A·B·C). 결과: probe/res_ctry2.json"""
import json, os, sys, time
import numpy as np, pandas as pd
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
DATA = os.path.join(ROOT, "data_raw")
PANEL = ["EWA", "EWO", "EWK", "EWC", "EWQ", "EWG", "EWH", "EWI", "EWJ", "EWM", "EWW", "EWN", "EWS", "EWP", "EWD", "EWL", "EWU", "EWY", "EWT", "EWZ"]
SIX = ["EWJ", "MCHI", "INDA", "VGK", "EWY", "EWT"]
REPS = int(os.environ.get("NULL_REPS", "1000"))

def fetch_panel():
    import yfinance as yf
    for t in PANEL:
        f = os.path.join(DATA, f"yf_{t}.csv")
        if os.path.exists(f): continue
        for k in range(3):
            try:
                df = yf.Ticker(t).history(period="max", auto_adjust=False, actions=True)
                if len(df) > 50: df.index.name = "Date"; df.to_csv(f); break
            except Exception: pass
            time.sleep(3 * (k + 1))
        time.sleep(0.4)

def one(t):
    from gridlab.core import score as sc, score_null as sn
    try:
        idx, s = sc.series_for(t); lu = np.log(idx.values); ls = np.log(s.values); pos = sc._positions(idx.index)
        if len(pos) < sc.MIN_OBS + sc.MIN_OBS2 + 12: return t, dict(reason="과거 기록이 짧음")
        score, f1 = sn.table_fast(lu, ls, pos); ok = np.isfinite(score) & np.isfinite(f1)
        ref = sc.table(t).dropna(subset=["score", "fwd1"])           # 빠른 계산이 원래 계산과 같은 점수를 내는지
        same = bool(len(ref) == ok.sum() and np.array_equal(ref["score"].values, score[ok]))
        if ok.sum() < 120: return t, dict(n=int(ok.sum()), reason="표본 부족", same_as_table=same)
        rho = float(pd.Series(score[ok]).corr(pd.Series(f1[ok]), method="spearman"))
        r = sn.path_null(lu, ls, pos, reps=REPS, seed=11)
        if r["diff"] is None: return t, dict(n=int(ok.sum()), reason="낮은 점수나 높은 점수가 12개월 미만", same_as_table=same)
        return t, dict(n=int(ok.sum()), diff=round(r["diff"] * 100, 1), p=round(r["p"], 4), reps_ok=r["reps_ok"], spearman=round(rho, 3),
                       passed=bool(r["diff"] > 0 and r["p"] < 0.10 and rho < 0), same_as_table=same)
    except Exception as e:
        return t, dict(error=repr(e)[:200])

def pooled():
    from gridlab.core import gridlib as gl, score as sc, score_null as sn
    R = pd.DataFrame({t: gl.load(t)["Adj Close"].pct_change() for t in PANEL}).loc["2000-07-14":].dropna()
    LU = np.log1p(R).cumsum().values; pos = sc._positions(R.index)
    r = sn.pooled_null(LU, pos, reps=REPS, seed=11)
    each = {}
    for c, t in enumerate(PANEL):
        d = sn.diff_stat(*sn.table_fast(LU[:, c], LU[:, c], pos)); each[t] = None if d is None else round(d * 100, 1)
    return dict(start=str(R.index[0].date()), end=str(R.index[-1].date()), n_days=int(len(R)), n_month_ends=int(len(pos)), stat=None if r["stat"] is None else round(r["stat"] * 100, 2),
                p=None if r["p"] is None else round(r["p"], 4), n_used=r.get("n_used"), reps_ok=r["reps_ok"], passed=bool(r["stat"] is not None and r["stat"] > 0 and r["p"] < 0.10), each=each)

if __name__ == "__main__":
    t0 = time.time(); fetch_panel()
    asof = str(pd.read_csv(os.path.join(DATA, "yf_SPY.csv"), index_col=0).index[-1])[:10]
    os.environ.update(GRIDLAB_ASOF=asof, GRIDLAB_DATA=DATA, GRIDLAB_OUT=os.path.join(ROOT, "work"))
    from gridlab.core import gridlib as gl, score as sc, config as cf
    U = gl.build_underlyings()
    out = dict(asof=asof, reps=REPS, pre_info={t: v for t, v in json.load(open(os.path.join(ROOT, "work", "pre_info.json"))).items() if t in SIX},
               spans={t: [str(U[cf.CFG[t]["U"]].index[0].date()), int(len(U[cf.CFG[t]["U"]]))] for t in SIX})
    sco = sc.run()                                                        # B. 지금 기준 그대로
    out["current"] = {t: dict(score=v.get("score"), reason=v.get("reason"), **{k: (v.get("validation") or {}).get(k) for k in ("passed", "n", "first", "last", "diff_low_high", "p", "spearman", "groups")})
                      for t, v in sco.items()}
    from multiprocessing import Pool
    tickers = [t for t in cf.ORDER if os.path.exists(os.path.join(DATA, f"yf_{t}.csv"))]
    with Pool(4) as pool:
        pj = pool.apply_async(pooled)                                    # C2
        out["pathnull"] = dict(pool.map(one, tickers, chunksize=1))      # C1
        try: out["pooled"] = pj.get()
        except Exception as e: out["pooled"] = dict(error=repr(e)[:200])
    out["seconds"] = round(time.time() - t0)
    json.dump(out, open(os.path.join(ROOT, "probe", "res_ctry2.json"), "w"), ensure_ascii=False, indent=1, default=float)
    print("done", out["seconds"], "s")
