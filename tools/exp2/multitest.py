"""1번 다중검정 점검 중 사건 백테스트가 필요 없는 부분. 계획: docs/multitest_plan.md.

    python tools/exp2/multitest.py <백테스트 work 폴더> <결과.json>

A. 통과 신호 p를 가짜 20,000개로 다시 잼(유가·곡물·업종 폭·업종 바닥 묶음)
B. 유가·곡물·업종 폭 신호를 쓰지 않은 13개 나라 지수에서 재확인(+ 가짜 신호 점검)
C. IWM 가격 위치를 파마·프렌치 소형주(1926~1987)로 재확인
D. 나라 ETF 묶음 가격 위치를 11개 나라 현지 지수(점수 시점 2009-06 이전)로 재확인"""
import json, os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C
from gridlab import settings as S
from gridlab.core import gridlib as gl, score as sc, score_null as sn
from gridlab.macro import global_risk as gr, sentiment as se
from gridlab.calib import bottom_skill as bs

N_BIG = 20000; SEED = 11

def p_plus(nul, st):
    nul = nul[np.isfinite(nul)]; return float(((nul >= st).sum() + 1) / (len(nul) + 1))

def recompute_monthly():
    out = {}
    sigs = gr.signals(); tg = gr.target()
    for sid in ("oil_jump", "grain_jump"):
        d = sigs[sid]; s = d["sig"].shift(1, freq="ME")
        j = pd.DataFrame({"on": s}).join(tg, how="inner").dropna(subset=["on", "crash"])
        on = j["on"].values > 0.5; y = j["crash"].values; n = len(y); st = gr._stat(on, y)
        rng = np.random.default_rng(SEED); ks = rng.integers(gr.NULL_GAP, n - gr.NULL_GAP, N_BIG)
        nul = np.array([gr._stat(np.roll(on, k), y) for k in ks])
        out[sid] = dict(n=n, n_on=int(on.sum()), diff=round(float(st), 4), p_1000=gr.evaluate(on, y)["p"], p_20000=round(p_plus(nul, st), 5))
    ss = se.sent_signals(); tgs = se.target("^GSPC")
    lag = {x[0]: x[3] for x in se.SENT}["breadth"]
    d = ss["breadth_q10_lo"]; j = se._join(d["sig"], lag, tgs)
    on = j["on"].values > 0.5; y = j["f126"].values; n = len(y); st = se._diff(on, y)
    rng = np.random.default_rng(SEED); ks = rng.integers(se.NULL_GAP, n - se.NULL_GAP, N_BIG)
    nul = np.array([se._diff(np.roll(on, k), y) for k in ks])
    out["breadth_q10_lo"] = dict(n=n, n_on=int(on.sum()), diff=round(float(st), 4), p_20000=round(p_plus(nul, st), 5))
    return out, sigs, ss

def recompute_sector(work):
    D = bs.load(work); parts = [bs.walk(D[(D["lev"] == "L1") & (D["fam"] == f)], bs.RAW) for f in bs.SECTOR]
    g = pd.concat(parts).reset_index(drop=True)
    y = g["y"].values; pm = g["model"].values; pb = g["base"].values; S0 = bs._S(y, pm, pb)
    rng = np.random.default_rng(SEED); groups = [np.where(g["fam"].values == f)[0] for f in g["fam"].unique()]; cnt = 0
    for _ in range(N_BIG):
        q = pm.copy()
        for ix in groups: q[ix] = pm[rng.permutation(ix)]
        cnt += bs._S(y, q, pb) >= S0
    return dict(n=int(len(g)), S=round(S0, 4), p_20000=round((cnt + 1) / (N_BIG + 1), 5))

# ---------------- B. 월별 신호 재확인 ----------------
def foreign_targets():
    T = {}
    for t in C.FOREIGN13:
        d = gl.load(t, local_dates=True)
        if t in C.START: d = d.loc[C.START[t]:]
        c = d["Close"]; c = c[c > 0].dropna(); v = c.values; n = len(v)
        me = c.groupby(c.index.to_period("M")).tail(1); pos = c.index.get_indexer(me.index)
        crash = [float(v[i + 1:i + 253].min() / v[i] <= 0.8) if i + 252 < n else np.nan for i in pos]
        f126 = [v[i + 126] / v[i] - 1 if i + 126 < n else np.nan for i in pos]
        idx = me.index.to_period("M").to_timestamp() + pd.offsets.MonthEnd(0)
        T[t] = pd.DataFrame({"crash": crash, "f126": f126}, index=idx)
    return T

def pooled(sig, lag, T, col):
    s = sig.shift(lag, freq="ME")
    rows = []
    for t, tg in T.items():
        j = pd.DataFrame({"on": s}).join(tg[[col]], how="inner").dropna()
        j["t"] = t; rows.append(j)
    return pd.concat(rows)

def block_boot(P, col, stat, reps=2000, seed=SEED, block=12):
    months = np.array(sorted(P.index.unique())); m2i = {m: k for k, m in enumerate(months)}
    mi = np.array([m2i[m] for m in P.index]); on = P["on"].values > 0.5; y = P[col].values
    by = [np.where(mi == k)[0] for k in range(len(months))]
    rng = np.random.default_rng(seed); nb = int(np.ceil(len(months) / block)); bad = 0; ok = 0
    for _ in range(reps):
        st = rng.integers(0, len(months) - block + 1, nb)
        ks = (st[:, None] + np.arange(block)[None, :]).ravel()[:len(months)]
        j = np.concatenate([by[k] for k in ks])
        v = stat(on[j], y[j])
        if not np.isfinite(v): continue
        ok += 1; bad += v <= 0
    return (bad + 1) / (ok + 1)

def rep_monthly(name, sig, lag, T, col, kind):
    P = pooled(sig, lag, T, col)
    on = P["on"].values > 0.5; y = P[col].values
    r_on = float(y[on].mean()); r_off = float(y[~on].mean())
    if kind == "crash":
        st = lambda o, yy: (yy[o].mean() - yy[~o].mean()) if o.any() and (~o).any() else np.nan
        size_ok = r_on >= 1.5 * r_off
    else:
        st = lambda o, yy: (yy[o].mean() - yy[~o].mean()) if o.any() and (~o).any() else np.nan
        size_ok = (r_on - r_off) >= 0.02
    p = block_boot(P, col, st)
    med = P.index.sort_values()[len(P) // 2]; a = P.index <= med
    halves = [round(float(st(on[m], y[m])), 4) for m in (a, ~a)]
    return dict(name=name, n=int(len(P)), n_on=int(on.sum()), months_on=int(P[on].index.nunique()), on=round(r_on, 4), off=round(r_off, 4),
                p=round(p, 4), halves=halves, passed=bool(size_ok and p < 0.10 and r_on > r_off), first=str(P.index.min().date()), last=str(P.index.max().date()),
                each={t: dict(n_on=int((g["on"] > 0.5).sum()), on=round(float(g.loc[g["on"] > 0.5, col].mean()), 3) if (g["on"] > 0.5).any() else None,
                              off=round(float(g.loc[g["on"] <= 0.5, col].mean()), 3)) for t, g in P.groupby("t")})

def placebo_monthly(T, col, kind, share, n=200, seed=5):
    rng = np.random.default_rng(seed); months = pd.date_range("1984-01-31", "2026-11-30", freq="ME"); ok = 0
    for k in range(n):
        on = np.zeros(len(months)); i = 0
        while i < len(months):
            if rng.random() < share / 6.0: on[i:i + 6] = 1; i += 6
            else: i += 1
        r = rep_monthly("fake", pd.Series(on, index=months), 0, T, col, kind)
        ok += r["passed"]
    return round(100 * ok / n, 1)

# ---------------- C. IWM ← 파마·프렌치 소형주 ----------------
def rep_iwm():
    ff = C.ff_parse("ffx_Portfolios_Formed_on_ME_daily_CSV.zip")
    r = ff["Lo 30"].dropna().loc[:"1987-09-09"]
    lu = np.concatenate([[0.0], np.log1p(r.values).cumsum()]); idx = pd.DatetimeIndex([r.index[0] - pd.Timedelta(days=1)]).append(r.index)
    pos = sc._positions(idx)
    res = sn.path_null(lu, lu, pos, reps=1000, seed=11)
    score, f1 = sn.table_fast(lu, lu, pos); ok = np.isfinite(score) & np.isfinite(f1)
    rho = float(pd.Series(score[ok]).corr(pd.Series(f1[ok]), method="spearman"))
    hit = sc.hit_rate(score[ok], f1[ok])
    return dict(src="파마·프렌치 시가총액 하위 30% 일별(배당 포함)", start=str(r.index[0].date()), end=str(r.index[-1].date()), n=int(ok.sum()),
                diff=None if res["diff"] is None else round(res["diff"] * 100, 1), p=res["p"], spearman=round(rho, 3), hit=None if hit is None else round(hit, 1),
                passed=bool(res["diff"] is not None and res["diff"] > 0 and res["p"] < 0.10 and rho < 0))

# ---------------- D. 나라 묶음 ← 11개 현지 지수 ----------------
def rep_country():
    ts = [t for t in C.FOREIGN13 if t not in ("^BVSP", "^NZ50")]
    R = pd.DataFrame({t: gl.load(t, local_dates=True)["Close"] for t in ts})
    R = R.loc["1993-07-12":].ffill().dropna()
    R = np.log(R).diff().fillna(0.0)
    R = R[R.index.dayofweek < 5]
    LU = R.cumsum().values; pos = sc._positions(R.index)
    pos = pos[R.index[pos] <= pd.Timestamp("2009-06-30")]
    r = sn.pooled_null(LU, pos, reps=1000, seed=11)
    return dict(indices=ts, start=str(R.index[0].date()), last_score=str(R.index[pos[-1]].date()), n_month_ends=int(len(pos)),
                stat=None if r["stat"] is None else round(r["stat"] * 100, 2), p=r["p"], n_used=r.get("n_used"),
                each={t: None if d is None else round(d * 100, 1) for t, d in zip(ts, [sn.diff_stat(*sn.table_fast(LU[:, c], LU[:, c], pos)) for c in range(len(ts))])},
                passed=bool(r["stat"] is not None and r["stat"] > 0 and r["p"] < 0.10))

if __name__ == "__main__":
    work, outp = sys.argv[1], sys.argv[2]
    C.setup()
    res = dict(plan="docs/multitest_plan.md", asof=str(S.ASOF.date()))
    A, sigs, ss = recompute_monthly(); A["sector_bottom"] = recompute_sector(work); res["recompute"] = A
    print("A", json.dumps(A, ensure_ascii=False), flush=True)
    T = foreign_targets()
    lagb = {x[0]: x[3] for x in se.SENT}["breadth"]
    res["rep_oil"] = rep_monthly("유가 급등", sigs["oil_jump"]["sig"], 1, T, "crash", "crash")
    res["rep_grain"] = rep_monthly("곡물값 급등", sigs["grain_jump"]["sig"], 1, T, "crash", "crash")
    res["rep_breadth"] = rep_monthly("업종 폭 극단 비관", ss["breadth_q10_lo"]["sig"], lagb, T, "f126", "ret")
    print("B", {k: (res[k]["on"], res[k]["off"], res[k]["p"], res[k]["passed"]) for k in ("rep_oil", "rep_grain", "rep_breadth")}, flush=True)
    res["placebo_crash"] = placebo_monthly(T, "crash", "crash", 0.15)
    res["placebo_ret"] = placebo_monthly(T, "f126", "ret", 0.10)
    print("placebo", res["placebo_crash"], res["placebo_ret"], flush=True)
    res["rep_iwm"] = rep_iwm(); print("C", res["rep_iwm"], flush=True)
    res["rep_country_score"] = rep_country(); print("D", {k: v for k, v in res["rep_country_score"].items() if k != "each"}, flush=True)
    json.dump(res, open(outp, "w"), ensure_ascii=False, indent=1)
