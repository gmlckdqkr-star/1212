"""5번 판정: 바닥 확인 신호 5개. 계획: docs/bottom_confirm_plan.md.

    python tools/exp2/an_confirm.py <exp2_out> <기존 work 폴더> <결과.json>"""
import json, os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C
from an_lev import load_events
from gridlab import settings as S

def fred(sid):
    x = pd.read_csv(os.path.join(S.DATA, f"fred_{sid}.csv"))
    return pd.Series(pd.to_numeric(x["value"], errors="coerce").values, index=pd.to_datetime(x["date"])).dropna().loc[:S.ASOF]

def sig_vix(t0s):
    r = (fred("VIXCLS") / fred("VXVCLS")).dropna(); out = []
    for t in t0s:
        w = r.loc[:t]
        if len(w) < 21 or w.index[-21] < r.index[0] or (t - w.index[-1]).days > 7: out.append(np.nan); continue
        w = w.iloc[-21:]; out.append(float((w > 1.0).any() and w.iloc[-1] < 1.0))
    return out

def sig_credit(t0s):
    d = fred("BAA10Y"); m = (fred("BAA") - fred("GS10")).dropna(); m.index = m.index + pd.offsets.MonthEnd(0); out = []
    for t in t0s:
        if t >= d.index[0] + pd.Timedelta(days=200):
            w = d.loc[:t].iloc[-126:]; out.append(float(w.iloc[-1] <= 0.85 * w.max()))
        else:
            last = pd.Timestamp(t.year, t.month, 1) - pd.offsets.MonthEnd(1)   # 한 달 늦춤: t0 달의 앞 달까지
            w = m.loc[:last]
            if len(w) < 7: out.append(np.nan); continue
            w = w.iloc[-7:]; out.append(float(w.iloc[-1] <= 0.85 * w.iloc[:-1].max()))
    return out

def sig_breadth(t0s):
    ff = C.ff_parse("ff49_daily.zip")
    up = (ff > 0).sum(axis=1) / ff.notna().sum(axis=1); A = up.rolling(10).mean().dropna(); out = []
    for t in t0s:
        if t > A.index[-1] or t < A.index[0] + pd.Timedelta(days=60): out.append(np.nan); continue
        ix = A.index.searchsorted(t, side="right") - 1
        ok = False
        for j in range(max(ix - 20, 10), ix + 1):
            if A.iloc[j] >= 0.615 and (A.iloc[j - 10:j] <= 0.40).any(): ok = True; break
        out.append(float(ok))
    return out

def sig_fed(t0s):
    a = fred("DFEDTAR"); b = fred("DFEDTARU"); s = pd.concat([a, b[b.index > a.index[-1]]]).sort_index()
    days = pd.bdate_range(s.index[0], S.ASOF); s = s.reindex(days).ffill()
    hike = s.diff() > 1e-9; out = []
    for t in t0s:
        ix = days.searchsorted(t, side="right") - 1
        if ix - 504 < 0 or t > days[-1]: out.append(np.nan); continue
        h63 = hike.iloc[ix - 62:ix + 1].any(); h504 = hike.iloc[ix - 503:ix + 1].any()
        out.append(float((not h63) and h504))
    return out

def sig_wsts(t0s, fams):
    from gridlab.macro.load import wsts_monthly
    from gridlab.macro.sentiment import _yoy3
    y = _yoy3(wsts_monthly()); out = []
    for t, f in zip(t0s, fams):
        if f != "SEMI": out.append(np.nan); continue
        last = pd.Timestamp(t.year, t.month, 1) - pd.offsets.MonthEnd(2)      # 발표 시차 2개월
        w = y.loc[:last]
        if len(w) < 13 or w.index[-1] != last: out.append(np.nan); continue
        mn = w.iloc[-13:-1].min(); out.append(float(mn < 0 and w.iloc[-1] >= mn + 5))
    return out

def test(d, reps=2000, seed=11):
    d = d.dropna(subset=["on"]).sort_values("t0").reset_index(drop=True)
    on = d["on"].values > 0.5; y = d["y"].values; cl = np.array([C.quarter(t) for t in d["t0"]])
    n_on, n_off = int(on.sum()), int((~on).sum()); q_on = int(len(np.unique(cl[on])))
    if n_on == 0 or n_off == 0:
        return dict(n=int(len(d)), n_on=n_on, n_off=n_off, q_on=q_on, passed14=False, p=1.0)
    diff = y[on].mean() - y[~on].mean()
    rng = np.random.default_rng(seed); u = np.unique(cl); ix = [np.where(cl == c)[0] for c in u]; bad = 0
    for _ in range(reps):
        j = np.concatenate([ix[k] for k in rng.integers(0, len(u), len(u))]); o = on[j]
        bad += (not o.any() or o.all()) or (y[j][o].mean() - y[j][~o].mean() <= 0)
    p = (bad + 1) / (reps + 1)
    med = d["t0"].median(); a = (d["t0"] <= med).values
    hv = []
    for m in (a, ~a):
        hv.append(float(y[m & on].mean() - y[m & ~on].mean()) if (m & on).any() and (m & ~on).any() else float("nan"))
    ok = bool(n_on >= 30 and n_off >= 30 and q_on >= 8 and diff >= 0.10 and p < 0.05 and all(h > 0 for h in hv))
    return dict(n=int(len(d)), n_on=n_on, n_off=n_off, q_on=q_on, hold_on=round(100 * y[on].mean(), 1), hold_off=round(100 * y[~on].mean(), 1),
                diff=round(100 * diff, 1), p=round(p, 4), halves=[round(100 * h, 1) for h in hv], first=str(d["t0"].min().date()), last=str(d["t0"].max().date()), passed14=ok)

def placebo(d, n=200, seed=5):
    d = d.dropna(subset=["on"]).reset_index(drop=True); share = float((d["on"] > 0.5).mean())
    cl = np.array([C.quarter(t) for t in d["t0"]]); u = np.unique(cl); rng = np.random.default_rng(seed); ok = 0
    for k in range(n):
        m = dict(zip(u, rng.random(len(u)) < share))
        ok += test(d.assign(on=[float(m[c]) for c in cl]), reps=300, seed=k)["passed14"]
    return round(100 * ok / n, 1)

def bh(ps, q=0.10):
    o = np.argsort(ps); m = len(ps); k = 0
    for r, i in enumerate(o, 1):
        if ps[i] <= q * r / m: k = r
    keep = np.zeros(m, bool); keep[o[:k]] = True; return keep

if __name__ == "__main__":
    out, work, res_f = sys.argv[1:4]
    C.setup()
    D = load_events(out, work); D = D[D["lev"] == "L1"].sort_values("t0").reset_index(drop=True)
    t0s = list(D["t0"]); sigs = {"vix": sig_vix(t0s), "credit": sig_credit(t0s), "breadth": sig_breadth(t0s), "fed": sig_fed(t0s), "wsts": sig_wsts(t0s, list(D["fam"]))}
    names = {"vix": "가 VIX 기간구조 정상 복귀", "credit": "나 신용 스프레드 고점에서 축소", "breadth": "다 상승 업종 비율 급증", "fed": "라 연준 마지막 인상 뒤 동결·인하", "wsts": "마 반도체 매출 증가율 반등"}
    res = dict(n_events=int(len(D)), base_hold=round(100 * D["y"].mean(), 1), signals={})
    for k, v in sigs.items():
        d = D.assign(on=v); r = test(d); r["name"] = names[k]; r["placebo_false_pass"] = placebo(d)
        res["signals"][k] = r; print(k, r, flush=True)
    keys = list(sigs); keep = bh(np.array([res["signals"][k]["p"] for k in keys]))
    for k, kp in zip(keys, keep):
        res["signals"][k]["bh"] = bool(kp); res["signals"][k]["passed"] = bool(kp and res["signals"][k]["passed14"])
    print({k: res["signals"][k]["passed"] for k in keys})
    json.dump(res, open(res_f, "w"), ensure_ascii=False, indent=1)
