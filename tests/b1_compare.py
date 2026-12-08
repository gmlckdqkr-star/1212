"""검토 B1 비교: 대단위급 일반판(big_generic)에서 짧은 다리(기본 126거래일 미만)를 합치기 전·후.

종목마다 같은 경로(같은 시드)를 한 번 만들고, 과거 다리 통계만 바꿔서 결과를 견준다.
    python tests/b1_compare.py --data <원자료> --asof YYYY-MM-DD [--paths 20000] [--min-days 126] [--out b1.md]
"""
import argparse, json, os, sys
import numpy as np, pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def leg_stats(bear, bull, min_days):
    def med(x): return round(float(np.median(x)), 2) if len(x) else None
    return dict(n_bull=len(bull), n_bear=len(bear), short_bull=int((bull[:, 1] < min_days).sum()) if len(bull) else 0,
                short_bear=int((bear[:, 1] < min_days).sum()) if len(bear) else 0,
                bull_days_med=med(bull[:, 1]) if len(bull) else None, bull_mult_med=med(bull[:, 0]) if len(bull) else None,
                bear_days_med=med(bear[:, 1]) if len(bear) else None, bear_depth_med=med(bear[:, 0]*100) if len(bear) else None)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True); ap.add_argument("--asof", required=True)
    ap.add_argument("--paths", type=int, default=20000); ap.add_argument("--min-days", type=int, default=126); ap.add_argument("--out", default=None)
    a = ap.parse_args()
    os.environ.update(GRIDLAB_ASOF=a.asof, GRIDLAB_DATA=os.path.abspath(a.data), GRIDLAB_PATHS=str(a.paths), GRIDLAB_OUT=os.environ.get("GRIDLAB_OUT", "/tmp/b1_work"))
    from gridlab.core import big_generic as bg, config as cf, cycles as cy, post as po
    rows = []; legs_txt = []
    for t in cf.ORDER:
        if t == "SOXL" or not os.path.exists(os.path.join(a.data, f"yf_{t}.csv")): continue
        try:
            c = cf.CFG[t]; d0 = cf.BIG_D[t]; L = cf.LEVN.get(t, 1)
            e = cy.extended_etf(t, c["U"], L, tr_basis=c.get("tr_basis", False))
            st0, bear0, bull0, _, _, piv0 = bg.history(e, d0, 0)
            st1, bear1, bull1, _, _, piv1 = bg.history(e, d0, a.min_days)
            assert st0["ext"] == st1["ext"] and st0["anchor"] == st1["anchor"], "현재 상태가 바뀌면 안 됨"
            sp = cf.build_spec(t); sim = bg.simulate(sp, [st0], n=a.paths)
            out = {}
            for tag, bear, bull in (("전", bear0, bull0), ("후", bear1, bull1)):
                r = bg.combine(st0, sim, 0, bear, bull, np.random.default_rng(7))
                nxt = po.wquant(r["P2"], r["W2"], 0.5) if len(r["P2"]) else None
                first = po.wquant(r["P1"][~r["H1"]], r["W1"][~r["H1"]], 0.5) if (~r["H1"]).any() else None
                out[tag] = dict(p_hold=round(r["p_hold"]*100, 1), first_med=None if first is None else round(float(first), 2), next_med=None if nxt is None else round(float(nxt), 2),
                                n_hist=r["n_hist_legs"], n_opp=r["n_opp_legs"], **leg_stats(bear, bull, a.min_days))
            short = []
            for x, y in zip(piv0[:-1], piv0[1:]):
                if y[0] - x[0] < a.min_days and not y[1].endswith("?"):
                    short.append(f"{e.index[x[0]].date()}→{e.index[y[0]].date()} {y[0]-x[0]}일")
            legs_txt.append(f"- {t} (d={d0:.2f}): 다리 {len(piv0)-1}개 → {len(piv1)-1}개. 126거래일 미만 다리: {', '.join(short) if short else '없음'}")
            rows.append(dict(ticker=t, d=d0, phase="하락" if st0["phase"] == 0 else "상승", **{f"{k}_{tag}": v for tag in ("전", "후") for k, v in out[tag].items()}))
            print(t, "done", flush=True)
        except Exception as ex:
            print(t, "failed", repr(ex), flush=True)
    R = pd.DataFrame(rows)
    cols = ["ticker", "d", "phase", "n_bull_전", "n_bull_후", "n_bear_전", "n_bear_후", "short_bull_전", "short_bear_전",
            "bull_days_med_전", "bull_days_med_후", "bull_mult_med_전", "bull_mult_med_후", "bear_days_med_전", "bear_days_med_후", "bear_depth_med_전", "bear_depth_med_후",
            "p_hold_전", "p_hold_후", "first_med_전", "first_med_후", "next_med_전", "next_med_후"]
    txt = f"# B1 비교: 짧은 다리(<{a.min_days}거래일) 합치기 전·후 (기준일 {a.asof}, 경로 {a.paths})\n\n" + "\n".join(legs_txt) + "\n\n" + R[[c for c in cols if c in R]].to_markdown(index=False) + "\n"
    print(txt)
    if a.out: open(a.out, "w", encoding="utf-8").write(txt)


if __name__ == "__main__":
    main()
