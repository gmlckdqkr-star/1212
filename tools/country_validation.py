"""나라별 ETF 검증을 실제 자료로 돌린 도구(docs/country_validation_plan.md의 A·B·C). 2026-12-08에 GitHub 실행기에서 한 번 돌렸고 결과는 docs/country_validation_result.md.

    python -m gridlab.data.fetch data_raw yahoo,fred && python tools/country_validation.py [결과.json]

결과를 보고 설정을 바꿔 다시 돌려 좋은 쪽을 고르지 말 것. B는 처음 쓰던 짝 부트스트랩 p(지금은 validation.p_pairs), C1은 가짜 가격 대조 p."""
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
    import multiprocessing as mp
    pj = mp.get_context("fork").Pool(1).apply_async(pooled)               # C2: 나라 ETF 묶음(오래 걸려 따로 돌림)
    sco = sc.run()                                                        # 점수와 검증(B의 p는 p_pairs, C1의 p는 null.p)
    def old(v):                                                           # 처음 기준(짝 부트스트랩)으로 본 통과 여부
        va = v.get("validation") or {}; p = va.get("p_pairs", va.get("p")); d = va.get("diff_low_high"); rho = va.get("spearman")
        return dict(score=v.get("score"), reason=v.get("reason"), passed=None if not va else bool(d is not None and d > 0 and p is not None and p < 0.10 and rho is not None and rho < 0),
                    p=p, **{k: va.get(k) for k in ("n", "first", "last", "diff_low_high", "spearman", "groups")})
    out["current"] = {t: old(v) for t, v in sco.items()}
    out["pathnull"] = {}                                                  # C1: 가짜 가격 대조(score.run이 계산해 validation.null에 넣은 값)
    for t, v in sco.items():
        va = v.get("validation") or {}; nu = va.get("null") or {}
        out["pathnull"][t] = dict(n=va.get("n"), diff=va.get("diff_low_high"), p=nu.get("p"), reps_ok=nu.get("reps_ok"), spearman=va.get("spearman"),
                                  passed=va.get("passed") if nu else None, reason=va.get("reason"))
    try: out["pooled"] = pj.get()
    except Exception as e: out["pooled"] = dict(error=repr(e)[:200])
    out["seconds"] = round(time.time() - t0)
    json.dump(out, open(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "work", "country_validation.json"), "w"), ensure_ascii=False, indent=1, default=float)
    print("done", out["seconds"], "s")
