"""3번: 레버리지 비용과 금리. 계획: docs/lev_cost_plan.md.

    python tools/exp2/lev_cost.py <결과.json>     (GRIDLAB_DATA, GRIDLAB_ASOF 필요)"""
import json, os, sys
import numpy as np, pandas as pd
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); sys.path.insert(0, ROOT)
from gridlab.core import gridlib as gl, config as cf, cycles as cy, big_generic as bg

ER = 0.0095
ETFS = [("SOXL", "SEMI", 3.0), ("TQQQ", "NDX", 3.0), ("QLD", "NDX", 2.0), ("USD", "SEMI", 2.0)]
GRID = np.round(np.arange(-0.02, 0.0501, 0.001), 3)
BUCKETS = [(0.0, 0.01, "0~1%"), (0.01, 0.03, "1~3%"), (0.03, 1.0, "3% 이상")]

def frame(t, U, L, rf):
    e = gl.raw(t)["Adj Close"].pct_change()
    x = pd.DataFrame({"etf": e, "u": U["r"], "rf": rf.reindex(U.index).ffill()}).dropna()
    x = x[x.index > e.dropna().index[0]]
    return x

def annual(x, L, s, mode, rbar=None):
    rr = x["rf"] if mode == "R" else pd.Series(rbar, index=x.index)
    syn = L * x["u"] - (ER + (L - 1) * (rr + s)) / 252
    d = pd.DataFrame({"a": np.log1p(x["etf"]), "s": np.log1p(syn), "rf": x["rf"]})
    g = d.groupby(d.index.year)
    y = pd.DataFrame({"diff": g["a"].sum() - g["s"].sum(), "rf": g["rf"].mean(), "n": g.size()})
    return y[y["n"] >= 150]

def fit_s(x, L, mode, rbar=None):
    best = None
    for s in GRID:
        y = annual(x, L, s, mode, rbar); v = float(np.sqrt((y["diff"] ** 2).mean()))
        if best is None or v < best[1]: best = (float(s), v)
    return best[0]

def bias(ys):
    y = pd.concat(ys); out = {}
    for lo, hi, nm in BUCKETS:
        m = (y["rf"] >= lo) & (y["rf"] < hi)
        out[nm] = dict(n=int(m.sum()), bias=round(float(y.loc[m, "diff"].mean() * 100), 2) if m.any() else None)
    return out

def main(outp):
    U = gl.build_underlyings(); rf = gl.rf_series()
    res = dict(plan="docs/lev_cost_plan.md", asof=str(gl.ASOF.date()), etf={})
    back = {"R": [], "C": [], "R15": []}; front_back = {"R": [], "C": []}; s_fit = []
    for t, un, L in ETFS:
        x = frame(t, U[un], L, rf)
        yrs = sorted(set(x.index.year)); mid = x.index[len(x) // 2]
        A = x.loc[:mid]; B = x.loc[mid + pd.Timedelta(days=1):]
        rbarA = float(A["rf"].mean()); rbarB = float(B["rf"].mean())
        sR = fit_s(A, L, "R"); sC = fit_s(A, L, "C", rbarA); s_fit.append(sR)
        yR = annual(B, L, sR, "R"); yC = annual(B, L, sC, "C", rbarA); y15 = annual(B, L, 0.015, "R")
        back["R"].append(yR); back["C"].append(yC); back["R15"].append(y15)
        # 반대 방향(뒤로 맞추고 앞에서 잼), 참고
        sR2 = fit_s(B, L, "R"); sC2 = fit_s(B, L, "C", rbarB)
        front_back["R"].append(annual(A, L, sR2, "R")); front_back["C"].append(annual(A, L, sC2, "C", rbarB))
        rm = lambda y: round(float(np.sqrt((y["diff"] ** 2).mean()) * 100), 2)
        d = (L * x["u"] - x["etf"]); cost_all = float(d.mean() * 252)
        res["etf"][t] = dict(L=L, under=un, start=str(x.index[0].date()), split=str(mid.date()), years_back=int(len(yR)), rbar_front=round(rbarA * 100, 2),
                             s_R=sR, s_C=sC, rmse_back_R=rm(yR), rmse_back_C=rm(yC), rmse_back_R15=rm(y15), R_better=bool(rm(yR) < rm(yC)),
                             cost_mean_ann=round(cost_all * 100, 2), cost_2020=round(float(d.loc["2020":].mean() * 252) * 100, 2),
                             years=[dict(y=int(k), rf=round(v["rf"] * 100, 2), diff_R=round(v["diff"] * 100, 2), diff_C=round(yC.loc[k, "diff"] * 100, 2)) for k, v in yR.iterrows()])
    res["bias_back"] = dict(R=bias(back["R"]), C=bias(back["C"]), R15=bias(back["R15"]))
    res["bias_front_ref"] = dict(R=bias(front_back["R"]), C=bias(front_back["C"]))
    mx = lambda b: max(abs(v["bias"]) for v in b.values() if v["bias"] is not None)
    nR = sum(v["R_better"] for v in res["etf"].values())
    res["judge"] = dict(n_R_better=nR, maxbias_R=mx(res["bias_back"]["R"]), maxbias_C=mx(res["bias_back"]["C"]))
    res["passed"] = bool(nR >= 3 and res["judge"]["maxbias_R"] < res["judge"]["maxbias_C"])
    s_star = float(np.median(s_fit)); res["s_star"] = s_star
    better = 0
    for (t, un, L), yb in zip(ETFS, back["R15"]):
        x = frame(t, U[un], L, rf); mid = x.index[len(x) // 2]; B = x.loc[mid + pd.Timedelta(days=1):]
        ys = annual(B, L, s_star, "R"); better += float(np.sqrt((ys["diff"] ** 2).mean())) < float(np.sqrt((yb["diff"] ** 2).mean()))
    res["spread_change"] = dict(s_star=s_star, n_better_than_15=int(better), adopt=bool(better >= 3))
    # 계산 B
    now = float(rf.iloc[-1]); res["rf_now"] = round(now * 100, 2)
    avg = {k: float(rf.loc[a:b].mean()) for k, (a, b) in {"1990~": ("1990", None), "2010~2021": ("2010", "2021"), "2007~2026": ("2007", None)}.items()}
    res["drag_vs_avg"] = {k: {"rf_avg": round(v * 100, 2), "3배 연 비용 차이(%p)": round(2 * (now - v) * 100, 2), "2배 연 비용 차이(%p)": round(1 * (now - v) * 100, 2)} for k, v in avg.items()}
    sim = {}
    for t, un, L in ETFS:
        a, b, dy = cf.lev_params(t, cf.CFG[t]["lev"], cf.CFG[t]["U"])
        sim[t] = dict(mode=cf.CFG[t]["lev"], a_ann=round(a * 252 * 100, 2), b=round(b, 3), formula_now=round(-(ER + (L - 1) * (now + 0.015)) * 100, 2))
    res["forward_sim_cost"] = sim
    # 계산 C: SOXL 대단위급 과거 상승 다리를 지금 금리로
    e = cy.extended_etf("SOXL", "SEMI", 3)
    st, bear, bull, cyc, legs, piv = bg.history(e, cf.BIG_D["SOXL"])
    rfa = rf.reindex(e.index).ffill().bfill()
    out = []
    for l in legs:
        if l["days"] >= 1500 or not l["confirmed"]: continue
        seg = rfa.loc[l["bottom_date"]:l["top_date"]].iloc[1:]
        f = float(np.exp(-2.0 * ((now - seg).sum()) / 252))
        out.append(dict(bottom=l["bottom_date"], top=l["top_date"], days=int(l["days"]), mult=round(l["mult"], 2), rf_avg=round(float(seg.mean()) * 100, 2), mult_now_rate=round(l["mult"] * f, 2), change_pct=round((f - 1) * 100, 1)))
    res["soxl_legs"] = out
    res["soxl_legs_median_change"] = float(np.median([abs(x["change_pct"]) for x in out])) if out else None
    json.dump(res, open(outp, "w"), ensure_ascii=False, indent=1)
    print(json.dumps({k: v for k, v in res.items() if k not in ("etf",)}, ensure_ascii=False, indent=1)[:4000])
    for t, v in res["etf"].items(): print(t, {k: v[k] for k in ("start", "split", "s_R", "s_C", "rmse_back_R", "rmse_back_C", "rmse_back_R15", "cost_mean_ann", "cost_2020")})

if __name__ == "__main__":
    main(sys.argv[1])
