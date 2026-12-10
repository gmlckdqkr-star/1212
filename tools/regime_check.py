"""시장 국면·큰 흐름 반영 시험을 실제 자료로 한 번 돌리는 도구(docs/regime_plan.md). 결과는 docs/regime_result.md에 옮겨 적는다.

    python -m gridlab.data.fetch data_raw yahoo,fred && python tools/fetch_french.py && python tools/regime_check.py [결과.json]

결과를 보고 설정을 바꿔 다시 돌려 좋은 쪽을 고르지 말 것."""
import json, os, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
os.environ.setdefault("GRIDLAB_DATA", os.path.join(ROOT, "data_raw"))
import numpy as np, pandas as pd
if "GRIDLAB_ASOF" not in os.environ:
    os.environ["GRIDLAB_ASOF"] = str(pd.read_csv(os.path.join(os.environ["GRIDLAB_DATA"], "yf_SPY.csv"), index_col=0).index[-1])[:10]
from gridlab.core import score as sc, regime as rg

TARGETS = ["SOXX", "QQQM", "VOO", "SCHD", "IWM", "VEA", "EWJ", "MCHI", "INDA", "VGK", "EWY", "EWT", "XLE", "XLV", "XLF", "TLT", "GLDM"]
REPS, SEED = 1000, 11
DECADES = [(1960, 1969), (1970, 1979), (1980, 1989), (1990, 1999), (2000, 2009), (2010, 2019), (2020, 2029)]

def _mean(xs):
    xs = [x for x in xs if x is not None and np.isfinite(x)]
    return (float(np.mean(xs)) if xs else None), len(xs)

def _r(x, k=4): return None if x is None else round(float(x), k)

def main(path):
    t0 = time.time(); data = []; per = {}
    for t in TARGETS:
        idx, s = sc.series_for(t)
        lu = np.log(idx.values.astype(float)); ls = np.log(s.values.astype(float)); pos = sc._positions(idx.index)
        dates = idx.index[pos]; rate = rg.rate_labels(dates)
        old, new, f1 = rg.scores(lu, ls, pos)
        ok = np.isfinite(old) & np.isfinite(f1)
        if ok.sum() < 120:
            per[t] = dict(skip="표본 부족", n=int(ok.sum())); continue
        mid = dates[ok][len(dates[ok]) // 2]; half = np.asarray(dates < mid)
        st, (old, new, f1, tr) = rg.stats(lu, ls, pos, rate, half)
        data.append((lu, ls, pos, rate, half))
        def sp(x):
            m = np.isfinite(x) & np.isfinite(f1); return float(pd.Series(x[m]).corr(pd.Series(f1[m]), method="spearman"))
        dec = {}
        for a, b in DECADES:
            m = np.asarray((dates.year >= a) & (dates.year <= b))
            dec[f"{a}s"] = dict(hit=_r(rg.hit(old, f1, m), 1), n=int((m & ok).sum()))
        cur = dict(date=str(dates[-1].date()), score_old=int(old[-1]), score_new=int(new[-1]),
                   rate=None if not np.isfinite(rate[-1]) else ("오르는 때" if rate[-1] == 1 else "내리는 때"),
                   trend="5년 오름" if tr[-1] == 1 else "5년 내림")
        cond = {}
        for key, lab in (("rate", rate), ("trend", tr)):
            for v in (0.0, 1.0):
                m = lab == v
                cond[f"{key}{int(v)}"] = dict(hit=_r(rg.hit(old, f1, m), 1), n=int((m & ok).sum()), lo=int((m & ok & (old <= 3)).sum()), hi=int((m & ok & (old >= 8)).sum()),
                                              diff=_r(rg.diff(old, f1, m, rg.MIN_REG)))
        per[t] = dict(n=int(ok.sum()), first=str(dates[ok][0])[:7], last=str(dates[ok][-1])[:7], mid=str(mid)[:7],
                      stats={k: _r(v) for k, v in st.items()},
                      hit_old=_r(rg.hit(old, f1), 1), hit_new=_r(rg.hit(new, f1), 1),
                      hit_old_h1=_r(rg.hit(old, f1, half, 6), 1), hit_new_h1=_r(rg.hit(new, f1, half, 6), 1),
                      hit_old_h2=_r(rg.hit(old, f1, ~half, 6), 1), hit_new_h2=_r(rg.hit(new, f1, ~half, 6), 1),
                      rho_old=_r(sp(old), 3), rho_new=_r(sp(new), 3), decades=dec, now=cur, cond=cond)
        print(t, per[t]["n"], per[t]["stats"], flush=True)
    names = [t for t in TARGETS if "stats" in per[t]]
    t1 = time.time()
    M = rg.null_matrix(data, reps=REPS, seed=SEED)
    null_seconds = round(time.time() - t1)
    K = {k: i for i, k in enumerate(rg.KEYS)}
    # 종목별 p(지금 점수·새 점수, 한쪽)
    for j, t in enumerate(names):
        for key in ("d_old", "d_new"):
            real = per[t]["stats"][key]; col = M[:, j, K[key]]; okc = np.isfinite(col)
            p = None if real is None else (1 + int((col[okc] >= real).sum())) / (1 + int(okc.sum()))
            per[t]["p_" + key[2:]] = _r(p)
        for v in ("old", "new"):
            d, p, rho = per[t]["stats"]["d_" + v], per[t]["p_" + v], per[t]["rho_" + v]
            per[t]["pass_" + v] = bool(d is not None and d > 0 and p is not None and p < 0.10 and rho < 0 and per[t]["n"] >= 120)
    res = dict(asof=os.environ["GRIDLAB_ASOF"], targets=names, reps=REPS, seed=SEED, per=per)
    # 가·나: 국면으로 나누기
    for key in ("rate", "trend"):
        vals = [per[t]["stats"][key] for t in names]; real, n_used = _mean(vals)
        h1, n1 = _mean([per[t]["stats"][key + "_h1"] for t in names]); h2, n2 = _mean([per[t]["stats"][key + "_h2"] for t in names])
        nm = np.nanmean(M[:, :, K[key]], axis=1); okn = np.isfinite(nm)
        p = None if real is None else (1 + int((np.abs(nm[okn]) >= abs(real)).sum())) / (1 + int(okn.sum()))
        used = [v for v in vals if v is not None]
        same = None if real is None or not used else sum(1 for v in used if np.sign(v) == np.sign(real)) / len(used)
        c1 = p is not None and p < 0.05; c2 = real is not None and h1 is not None and h2 is not None and np.sign(h1) == np.sign(real) == np.sign(h2)
        c3 = same is not None and same >= 2 / 3
        res[key] = dict(delta=_r(real), n_tickers=n_used, p=_r(p), h1=_r(h1), h1_n=n1, h2=_r(h2), h2_n=n2, same_sign=_r(same, 3),
                        c1=bool(c1), c2=bool(c2), c3=bool(c3), passed=bool(c1 and c2 and c3),
                        good=None if real is None else (("내리는 때" if real > 0 else "오르는 때") if key == "rate" else ("5년 오름" if real > 0 else "5년 내림")))
    # 다: 새 점수
    real, nn = _mean([per[t]["stats"]["d_new"] for t in names]); real_o, _ = _mean([per[t]["stats"]["d_old"] for t in names])
    nm = np.nanmean(M[:, :, K["d_new"]], axis=1); okn = np.isfinite(nm)
    nmo = np.nanmean(M[:, :, K["d_old"]], axis=1); okno = np.isfinite(nmo)
    p_new = None if real is None else (1 + int((nm[okn] >= real).sum())) / (1 + int(okn.sum()))
    p_old = None if real_o is None else (1 + int((nmo[okno] >= real_o).sum())) / (1 + int(okno.sum()))
    def hm(a, b):
        both = [t for t in names if per[t][a] is not None and per[t][b] is not None]
        return _r(np.mean([per[t][a] for t in both]) if both else None, 2), _r(np.mean([per[t][b] for t in both]) if both else None, 2), len(both)
    ho, hn, hc = hm("hit_old", "hit_new"); ho1, hn1, hc1 = hm("hit_old_h1", "hit_new_h1"); ho2, hn2, hc2 = hm("hit_old_h2", "hit_new_h2")
    po = sum(per[t]["pass_old"] for t in names); pn = sum(per[t]["pass_new"] for t in names)
    c1 = p_new is not None and p_new < 0.05
    c2 = all(x is not None and y is not None and y > x for x, y in ((ho, hn), (ho1, hn1), (ho2, hn2)))
    c3 = pn >= po
    res["new"] = dict(diff_new=_r(real), diff_old=_r(real_o), p_new=_r(p_new), p_old=_r(p_old), n_tickers=nn,
                      hit_old=ho, hit_new=hn, hit_n=hc, hit_old_h1=ho1, hit_new_h1=hn1, hit_old_h2=ho2, hit_new_h2=hn2,
                      pass_old=int(po), pass_new=int(pn), c1=bool(c1), c2=bool(c2), c3=bool(c3), passed=bool(c1 and c2 and c3))
    # 10년 단위(설명용)
    res["decades"] = {f"{a}s": dict(zip(("hit", "n_tickers"), _mean([per[t]["decades"][f"{a}s"]["hit"] for t in names]))) for a, b in DECADES}
    res["null_seconds"] = null_seconds; res["seconds"] = round(time.time() - t0)
    json.dump(res, open(path, "w"), ensure_ascii=False, indent=1, default=float)
    for k in ("rate", "trend", "new"): print(k, res[k], flush=True)
    print("decades", res["decades"]); print("done", res["seconds"], "s")

if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "work", "regime.json"))
