"""세계 위험 신호 '켜진 지 몇 달째'별 검증(docs/signal_age_plan.md, 결과 전에 정함). 한 번 돌리는 도구.
사용: python tools/signal_age.py probe/res_age.json   (GRIDLAB_DATA=data_raw)"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np, pandas as pd
from gridlab.macro import global_risk as gr

IDS = ["oil_jump", "grain_jump"]
BUCKETS = [("0-2", 0, 2), ("3-5", 3, 5), ("6-11", 6, 11), ("12+", 12, 10 ** 6)]
EARLY = (0, 5); LATE = (6, 10 ** 6)


def mask(L, lo, hi): return (L >= lo) & (L <= hi)


def stat(L, y, lo, hi):
    m = mask(L, lo, hi); off = L == -1
    if m.sum() == 0 or off.sum() == 0: return np.nan
    return y[m].mean() - y[off].mean()


def group(L, y, f, ep, dates, lo, hi):
    n = len(y); m = mask(L, lo, hi); off = L == -1
    r = dict(n_on=int(m.sum()), episodes=int(len(set(ep[m]))) if m.any() else 0,
             rate=float(y[m].mean()) if m.any() else None, fwd=float(np.nanmean(f[m])) if m.any() else None)
    st = stat(L, y, lo, hi); r["diff"] = None if not np.isfinite(st) else float(st)
    p = None
    if np.isfinite(st):
        rng = np.random.default_rng(gr.NULL_SEED); ks = rng.integers(gr.NULL_GAP, n - gr.NULL_GAP, gr.NULL_N)
        nul = np.array([stat(np.roll(L, k), y, lo, hi) for k in ks]); nul = nul[np.isfinite(nul)]
        p = float((nul >= st).mean()) if len(nul) else None
    r["p"] = p
    half = n // 2; hv = []
    for a, b in ((0, half), (half, n)):
        mm, oo, yy = m[a:b], off[a:b], y[a:b]
        hv.append(dict(since=str(dates[a].year), until=str(dates[b - 1].year), n_on=int(mm.sum()),
                       rate=float(yy[mm].mean()) if mm.any() else None, rate_off=float(yy[oo].mean()) if oo.any() else None))
    r["halves"] = hv
    return r


def passes(g, base):
    """원래 통과 기준 넷(표본은 묶음 기준: 켜진 달 24·구간 3)."""
    c1 = g["n_on"] >= 24 and g["episodes"] >= 3
    c2 = g["p"] is not None and g["p"] < 0.05
    c3 = all(h["n_on"] >= 6 and h["rate"] is not None and h["rate_off"] is not None and h["rate"] > h["rate_off"] for h in g["halves"])
    c4 = g["rate"] is not None and g["rate"] >= 1.5 * base
    return dict(sample=bool(c1), null=bool(c2), halves=bool(c3), size=bool(c4), all=bool(c1 and c2 and c3 and c4))


def run_one(d, tg):
    raw = d["sig"]
    full = raw.asfreq("ME")                                    # 빈 달이 있으면 NaN(꺼짐 아님)으로 드러남
    gaps = int(full.isna().sum())
    on_raw = full.fillna(0).values > 0.5
    a_raw = gr.ages(on_raw)
    lag = full.shift(1, freq="ME")
    a_lag = pd.Series(gr.ages(lag.fillna(0).values > 0.5), index=lag.index)
    # 구간 번호: 나이 0인 달마다 하나씩 늘림
    ep_lag = pd.Series(np.cumsum(a_lag.values == 0), index=lag.index)
    j = pd.DataFrame({"on": lag, "age": a_lag, "ep": ep_lag}).join(tg, how="inner").dropna(subset=["on", "crash"])
    L = j["age"].values.astype(int); y = j["crash"].values; f = j["fwd"].values; ep = j["ep"].values; dates = list(j.index)
    base = float(y.mean()); off = L == -1
    chk = gr.evaluate(L >= 0, y, f, dates)                     # 원래 검증 숫자와 같은지 확인용
    out = dict(name=d["name"], since=str(dates[0].year), until=dates[-1].strftime("%Y-%m"), n=len(y), gaps_in_signal=gaps,
               base=base, rate_off=float(y[off].mean()), fwd_off=float(np.nanmean(f[off])),
               check_original=dict(rate_on=chk["rate_on"], p=chk["p"], n_on=chk["n_on"], episodes=chk["episodes"]))
    out["buckets"] = {lab: group(L, y, f, ep, dates, lo, hi) for lab, lo, hi in BUCKETS}
    E = group(L, y, f, ep, dates, *EARLY); Lt = group(L, y, f, ep, dates, *LATE)
    E["criteria"] = passes(E, base); Lt["criteria"] = passes(Lt, base)
    out["early"] = E; out["late"] = Lt
    # 판정
    A = Lt["criteria"]["all"]
    h4 = all(he["n_on"] >= 6 and hl["n_on"] >= 6 and hl["rate"] < he["rate"] for he, hl in zip(E["halves"], Lt["halves"]))
    B = E["criteria"]["all"] and (Lt["p"] is None or Lt["p"] >= 0.05) and (Lt["rate"] is None or Lt["rate"] < 1.5 * base) and h4
    out["verdict"] = "A" if A else ("B" if B else "C")
    out["verdict_parts"] = dict(A=bool(A), B_early_pass=E["criteria"]["all"], B_late_p=(Lt["p"] is None or Lt["p"] >= 0.05),
                                B_late_small=(Lt["rate"] is None or Lt["rate"] < 1.5 * base), B_halves_late_lt_early=bool(h4))
    # 구간별 비교(알리기만)
    per = []
    for e in sorted(set(ep[L >= 0])):
        me = (ep == e) & mask(L, *EARLY); ml = (ep == e) & mask(L, *LATE)
        row = dict(start=dates[int(np.nonzero((ep == e) & (L == 0))[0][0])].strftime("%Y-%m") if ((ep == e) & (L == 0)).any() else None,
                   months=int(((ep == e) & (L >= 0)).sum()), early=float(y[me].mean()) if me.any() else None,
                   late=float(y[ml].mean()) if ml.any() else None)
        per.append(row)
    both = [r for r in per if r["early"] is not None and r["late"] is not None]
    out["episodes_list"] = per
    out["episode_compare"] = dict(with_both=len(both), early_gt_late=sum(r["early"] > r["late"] for r in both),
                                  late_gt_early=sum(r["late"] > r["early"] for r in both), equal=sum(r["late"] == r["early"] for r in both))
    # 지금
    now = dict(asof=full.index[-1].strftime("%Y-%m"), on=bool(on_raw[-1]))
    if on_raw[-1]:
        st = full.index[len(full) - 1 - int(a_raw[-1])]
        now.update(on_since=st.strftime("%Y-%m"), age_m=int(a_raw[-1]))
        e = gr.yf("^GSPC")
        if e is not None:
            c = e["Close"].dropna(); p0 = c[c.index <= st]
            if len(p0): now["spx_since"] = float(c.iloc[-1] / p0.iloc[-1] - 1)
    else:
        last_on = np.nonzero(on_raw)[0]
        if len(last_on): now["last_on"] = full.index[last_on[-1]].strftime("%Y-%m")
    out["now"] = now
    return out


def main():
    dst = sys.argv[1] if len(sys.argv) > 1 else "res_age.json"
    sigs = gr.signals(); tg = gr.target(); res = {}
    for sid in IDS:
        d = sigs.get(sid)
        if d is None or d.get("sig") is None: res[sid] = dict(missing=True); continue
        res[sid] = run_one(d, tg)
    json.dump(dict(plan="docs/signal_age_plan.md", results=res), open(dst, "w"), ensure_ascii=False, indent=1, default=float)
    for sid, r in res.items():
        if r.get("missing"): print(sid, "missing"); continue
        print(sid, "verdict", r["verdict"], r["verdict_parts"], "base %.2f off %.2f" % (r["base"], r["rate_off"]), "orig", r["check_original"])
        for lab, g in list(r["buckets"].items()) + [("EARLY", r["early"]), ("LATE", r["late"])]:
            print("  %-6s n=%3d ep=%2d rate=%s p=%s fwd=%s halves=%s" % (lab, g["n_on"], g["episodes"], g["rate"] and round(g["rate"], 3), g["p"],
                  g["fwd"] and round(g["fwd"], 3), [(h["n_on"], h["rate"] and round(h["rate"], 2), h["rate_off"] and round(h["rate_off"], 2)) for h in g["halves"]]))
        print("  episodes", r["episode_compare"], "now", r["now"])


if __name__ == "__main__":
    main()
