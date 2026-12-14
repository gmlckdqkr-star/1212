"""신뢰도 높이기 3차 실험. 계획: docs/state_table_plan.md (결과 계산 전에 커밋), 결과: docs/state_table_result.md.
실행: GRIDLAB_DATA=<원자료> GRIDLAB_ASOF=2026-12-09 GRIDLAB_OUT=<임시> python tools/exp3/run.py
"""
import os, sys, json, warnings
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT); sys.path.insert(0, os.path.join(ROOT, "tools", "exp2"))
warnings.filterwarnings("ignore")
import numpy as np, pandas as pd
from gridlab import settings as S
from gridlab.core import gridlib as gl, config as cf, cycles as cyc
from gridlab.calib import hold_table as ht

EQ16 = ["SEMI", "NDX", "SPX", "SCHDU", "IWM", "VEA", "EWJ", "MCHI", "INDA", "VGK", "EWY", "EWT", "XLE", "XLV", "XLF", "SHLD"]
P1 = EQ16 + ["GDEU", "RSSTU", "TLT", "GLDM", "DBMF"]
GROUPS = {"T1": [("SEMI", 1), ("NDX", 1), ("SPX", 1)], "T2": [("SEMI", 3), ("NDX", 3), ("SPX", 3)], "T3": [("USDU", 2), ("NDX", 2), ("SPX", 2)],
          "T4": [(f, 1) for f in ("EWJ", "MCHI", "INDA", "VGK", "EWY", "EWT")], "T5": [(f, 1) for f in ("XLE", "XLV", "XLF")],
          "T6": [(f, 1) for f in ("SCHDU", "IWM", "VEA", "SHLD", "GDEU", "RSSTU")], "T7": [(f, 1) for f in ("TLT", "GLDM", "DBMF")]}
REP_OF = {"T1": "R1", "T2": "R3", "T3": "R2", "T4": "R1", "T5": "R1", "T6": "R1", "T7": "RN", "T8": "RT", "T9": "RBIGB", "T10": "RBIGT"}
N_TOTAL = 296; ALPHA = 0.10 / N_TOTAL; REPS = 50000; SEED = 11
OUT = os.path.join(ROOT, "docs", "exp3_results")


def nm(f, L): return f if L == 1 else f"{f}x{L}"
def fam_theta(): return {c["U"]: c["theta"] for c in cf.CFG.values()}
def fam_bigd(): return {c["U"]: cf.BIG_D[t] for t, c in cf.CFG.items() if cf.LEVN.get(t, 1) == 1}


def build(U, rf, fams, L, theta, split_f=False):
    B, T = [], []
    for f in fams:
        b, t = ht.days_q(nm(f, L), U[f], theta[f], L, rf, split_f=split_f); B.append(b); T.append(t)
    return pd.concat(B, ignore_index=True), pd.concat(T, ignore_index=True)


def S_of(y, p, b):
    den = ((b - y) ** 2).sum()
    return float(1 - ((p - y) ** 2).sum() / den) if den > 0 else float("nan")


def _clusters(W):
    yr = pd.DatetimeIndex(W["ext"]).year.values
    return np.unique(yr, return_inverse=True)


def _counts(nc, reps=REPS, seed=SEED):
    return np.random.default_rng(seed).multinomial(nc, np.full(nc, 1.0 / nc), size=reps).astype(float)


def nlows(W): return int(len(W[["fam", "eid"]].drop_duplicates()))


def evaluate(W):
    """표 가설 하나의 숫자(계획서 4절)."""
    if len(W) == 0: return dict(n=0, lows=0)
    y = W["y"].values.astype(float); p = W["p"].values; b = W["base"].values
    A = (p - y) ** 2; Bq = (b - y) ** 2
    cl, inv = _clusters(W); Ac = np.bincount(inv, A); Bc = np.bincount(inv, Bq)
    cnt = _counts(len(cl)); Sb = 1 - (cnt @ Ac) / np.maximum(cnt @ Bc, 1e-12)
    dts = W["date"].values.astype("datetime64[D]"); med = np.sort(dts)[len(dts) // 2]; h1 = dts <= med
    out = dict(n=int(len(W)), lows=nlows(W), clusters=int(len(cl)), S=S_of(y, p, b), p=float(((Sb <= 0).sum() + 1) / (REPS + 1)),
               S_boot_q=[float(np.quantile(Sb, q)) for q in (0.025, 0.5, 0.975)],
               S_h1=S_of(y[h1], p[h1], b[h1]), S_h2=S_of(y[~h1], p[~h1], b[~h1]), split=str(med),
               mean_p=float(p.mean()), mean_y=float(y.mean()), mean_base=float(b.mean()), bias=float(abs(p.mean() - y.mean())),
               S_rw=S_of(y, p, np.clip(W["s"].values, 0, 1)), first=str(dts.min()), last=str(dts.max()))
    m1 = W["mode"].str[0].values
    for mode in ("F", "C"):
        k = (m1 == mode)
        out["S_" + mode] = S_of(y[k], p[k], b[k]) if k.any() else None; out["lows_" + mode] = nlows(W[k]) if k.any() else 0
    bins = []
    for lo, hi in ((0, 0.3), (0.3, 0.6), (0.6, 1.01)):
        k = (p >= lo) & (p < hi)
        bins.append(dict(lo=lo, hi=min(hi, 1.0), n=int(k.sum()), lows=nlows(W[k]) if k.any() else 0, p=float(p[k].mean()) if k.any() else None, y=float(y[k].mean()) if k.any() else None))
    out["bins"] = bins
    dec = np.clip((p * 10).astype(int), 0, 9)
    out["deciles"] = [dict(bin=int(d), n=int((dec == d).sum()), lows=nlows(W[dec == d]), p=round(float(p[dec == d].mean()), 3), y=round(float(y[dec == d].mean()), 3)) for d in range(10) if (dec == d).any()]
    out["by_fam"] = {f: dict(n=int(len(w)), lows=nlows(w), S=round(S_of(w["y"].values.astype(float), w["p"].values, w["base"].values), 3), p=round(float(w["p"].mean()), 3), y=round(float(w["y"].mean()), 3)) for f, w in W.groupby("fam")}
    return out


def judge_table(m, modes=True, rep=None):
    """계획서 4절 표 가설 기준. 반환 (통과 여부, 기준별 dict)."""
    if not m or m.get("n", 0) == 0: return False, dict(sample=False)
    c = dict(sample=m["lows"] >= 100 and (not modes or (m["lows_F"] >= 30 and m["lows_C"] >= 30)), S=m["S"] > 0, p=m["p"] <= ALPHA,
             halves=m["S_h1"] > 0 and m["S_h2"] > 0, modes=(not modes) or ((m["S_F"] or -1) > 0 and (m["S_C"] or -1) > 0),
             calib=m["bias"] <= 0.05 and all(abs(b["p"] - b["y"]) <= 0.10 for b in m["bins"] if b["lows"] >= 30),
             rep=bool(rep and rep.get("n", 0) > 0 and rep["S"] > 0 and rep["p"] < 0.05 and rep["S_h1"] > 0 and rep["S_h2"] > 0))
    return all(c.values()), c


def ztest(W, on):
    """조건 신호: 표를 뺀 나머지(y - p)의 켜짐 평균 - 꺼짐 평균."""
    on = np.asarray(on, bool); r = W["y"].values.astype(float) - W["p"].values
    if on.sum() == 0 or (~on).sum() == 0: return dict(n_on=int(on.sum()), n_off=int((~on).sum()))
    cl, inv = _clusters(W); nc = len(cl)
    Ron = np.bincount(inv, r * on, nc); Non = np.bincount(inv, on.astype(float), nc); Rof = np.bincount(inv, r * ~on, nc); Nof = np.bincount(inv, (~on).astype(float), nc)
    cnt = _counts(nc); Db = (cnt @ Ron) / np.maximum(cnt @ Non, 1e-12) - (cnt @ Rof) / np.maximum(cnt @ Nof, 1e-12)
    D = r[on].mean() - r[~on].mean()
    pv = 2 * min(((Db <= 0).sum() + 1) / (REPS + 1), ((Db >= 0).sum() + 1) / (REPS + 1))
    dts = W["date"].values.astype("datetime64[D]"); med = np.sort(dts)[len(dts) // 2]; h1 = dts <= med
    def dh(k): return float(r[k & on].mean() - r[k & ~on].mean()) if (k & on).any() and (k & ~on).any() else None
    return dict(n_on=int(on.sum()), n_off=int((~on).sum()), lows_on=nlows(W[on]), lows_off=nlows(W[~on]), D=float(D), p=float(min(pv, 1.0)),
                D_h1=dh(h1), D_h2=dh(~h1), on_resid=float(r[on].mean()), off_resid=float(r[~on].mean()), on_y=float(W["y"].values[on].mean()), off_y=float(W["y"].values[~on].mean()))


def z_signals(U, W, theta, bigd, spx_name="SPX", spx_theta=None):
    """Z1(대단위급 상승 중), Z2(S&P500 확정 하락 중), Z3(깊은 하락, C 상태만). W: P1 전체 걸어가며 예측 줄."""
    z1 = np.zeros(len(W), bool); ok1 = np.zeros(len(W), bool); z3 = np.zeros(len(W), bool)
    spx_on = None
    if spx_name in U:
        v = U[spx_name]["idx"].values.astype(float); e = ht.etf_frame_1x(U[spx_name])
        m, forced = ht.track_q(v, e["Low"].values.astype(float), spx_theta or theta[spx_name])[:2]
        spx_on = pd.Series((m == 0) & ~forced, index=U[spx_name].index)
    for f, idx in W.groupby("fam").groups.items():
        e = ht.etf_frame_1x(U[f]); v = U[f]["idx"].values.astype(float); i = W.loc[idx, "i"].values
        ph = ht.track_big(e["Low"].values.astype(float), e["High"].values.astype(float), e["Close"].values.astype(float), bigd[f])[0]
        z1[idx] = ph[i] == 1; ok1[idx] = ph[i] >= 0
        tq = ht.track_q(v, e["Low"].values.astype(float), theta[f]); pk, tr = tq[2][i], tq[3][i]
        z3[idx] = np.log(v[pk] / v[tr]) >= 1.5 * (-np.log(1 - theta[f]))
    out = dict(Z1=ztest(W[ok1], z1[ok1]))
    if spx_on is not None:
        k = (W["fam"].values != spx_name); on = spx_on.reindex(pd.DatetimeIndex(W["date"].values[k]), method="ffill").fillna(False).values
        out["Z2"] = ztest(W[k], on)
    k = (W["mode"].values == "C"); out["Z3"] = ztest(W[k], z3[k])
    return out


def close_frame(s):
    s = s[s > 0].dropna(); r = s.pct_change(); r = r.where(r.abs() < 0.5).dropna(); nan = np.full(len(r), np.nan)
    fr = gl._frame(r, pd.DataFrame({"lo": nan, "hi": nan, "rc": nan, "valid": False}, index=r.index))
    fr["logr"] = np.log1p(fr["r"]); fr["idx"] = np.exp(fr["logr"].cumsum()); return fr


def theta_rule(fr):
    grid = np.array([0.05, 0.075, 0.10, 0.125, 0.15, 0.175, 0.20, 0.25, 0.30]); th = 1 - np.exp(-12.5 * fr["logr"].std())
    return float(grid[np.abs(grid - th).argmin()])


def noneq_rep():
    U, th = {}, {}
    for name, t in (("R_DXY", "DX-Y.NYB"), ("R_COPPER", "HG=F"), ("R_WTI", "CL=F")):
        try: U[name] = close_frame(gl.load(t)["Close"])
        except Exception as ex: print("skip", t, repr(ex))
    for name, sid in (("R_JPY", "DEXJPUS"), ("R_EUR", "DEXUSEU"), ("R_GBP", "DEXUSUK")):
        try:
            x = pd.read_csv(os.path.join(S.DATA, f"fred_{sid}.csv")); s = pd.Series(pd.to_numeric(x["value"], errors="coerce").values, index=pd.to_datetime(x["date"])).dropna()
            U[name] = close_frame(s)
        except Exception as ex: print("skip", sid, repr(ex))
    for k in U: th[k] = theta_rule(U[k])
    return U, th


def big_days(names, frames, ds):
    B, T = [], []
    for nme in names:
        b, t = ht.days_big(nme, frames[nme], ds[nme]); B.append(b); T.append(t)
    return pd.concat(B, ignore_index=True), pd.concat(T, ignore_index=True)


def main():
    os.makedirs(OUT, exist_ok=True)
    U = gl.build_underlyings(); rf = gl.rf_series(); theta = fam_theta(); bigd = fam_bigd()
    res = dict(asof=str(S.ASOF.date()), alpha=ALPHA, n_total=N_TOTAL, reps=REPS, m_prior=ht.M_PRIOR, tables={}, rep={}, z={}, z_rep={})
    # ---- 본 시험
    B1, T1 = build(U, rf, P1, 1, theta); W1 = ht.walk(B1)
    B3, _ = build(U, rf, EQ16, 3, theta); W3 = ht.walk(B3)
    B2, _ = build(U, rf, EQ16 + ["USDU"], 2, theta); W2 = ht.walk(B2)
    WL = {1: W1, 2: W2, 3: W3}
    for g, mem in GROUPS.items():
        L = mem[0][1]; W = WL[L]; res["tables"][g] = evaluate(W[W["fam"].isin([nm(f, l) for f, l in mem])])
    res["tables"]["T8"] = evaluate(ht.walk(T1))
    tick = [t for t in cf.CFG if os.path.exists(os.path.join(S.DATA, f"yf_{t}.csv"))]
    frames = {t: cyc.extended_etf(t, cf.CFG[t]["U"], cf.LEVN.get(t, 1), tr_basis=cf.CFG[t].get("tr_basis", False)) for t in tick}
    BB, BT = big_days(tick, frames, {t: cf.BIG_D[t] for t in tick})
    res["tables"]["T9"] = evaluate(ht.walk(BB)); res["tables"]["T10"] = evaluate(ht.walk(BT))
    res["z"] = z_signals(U, W1, theta, bigd)
    res["all_P1"] = evaluate(W1)
    # 지금(기준일) 표: 참고
    A = ht.Agg(B1).advance(np.datetime64(S.ASOF.date()))
    res["now_curves"] = {f"{f}_{m}": [round(float(x), 3) for x in A.table(f, m)["curve"]] for f in ("SPX", "SEMI", "XLE", "TLT") for m in ("F", "C") if A.table(f, m)}
    # ---- 다른 자료 재확인
    import common as c2
    info = c2.setup(); U = gl.build_underlyings(); rfl = gl.rf_series()
    F13 = [c2.fam_name(t) for t in c2.FOREIGN13 if c2.fam_name(t) in U]; th13 = {f: info[f]["theta"] for f in F13}
    RB1, RT1 = build(U, rfl, F13, 1, th13); RW1 = ht.walk(RB1)
    res["rep"]["R1"] = evaluate(RW1); res["rep"]["RT"] = evaluate(ht.walk(RT1))
    res["rep"]["R3"] = evaluate(ht.walk(build(U, rfl, F13, 3, th13)[0])); res["rep"]["R2"] = evaluate(ht.walk(build(U, rfl, F13, 2, th13)[0]))
    UN, thN = noneq_rep(); res["rep_noneq_theta"] = thN
    res["rep"]["RN"] = evaluate(ht.walk(build(UN, rfl, list(UN), 1, thN)[0])) if UN else dict(n=0, lows=0)
    d13 = {f: round(round(1.6 * th13[f] / 0.05) * 0.05, 2) for f in F13}
    RBB, RBT = big_days(F13, {f: ht.etf_frame_1x(U[f]) for f in F13}, d13)
    res["rep"]["RBIGB"] = evaluate(ht.walk(RBB)); res["rep"]["RBIGT"] = evaluate(ht.walk(RBT))
    res["z_rep"] = z_signals(U, RW1, th13, d13, spx_name="SPX", spx_theta=theta["SPX"])
    # ---- 판정
    res["verdict"] = {}
    for g in list(GROUPS) + ["T8", "T9", "T10"]:
        ok, c = judge_table(res["tables"][g], modes=g in GROUPS, rep=res["rep"].get(REP_OF[g]))
        res["verdict"][g] = dict(passed=bool(ok), criteria={k: bool(v) for k, v in c.items()})
    for z, m in res["z"].items():
        r = res["z_rep"].get(z) or {}
        c = dict(sample=m.get("lows_on", 0) >= 100 and m.get("lows_off", 0) >= 100, size=abs(m.get("D", 0)) >= 0.10, p=m.get("p", 1) < 0.05,
                 halves=m.get("D_h1") is not None and m.get("D_h2") is not None and np.sign(m["D_h1"]) == np.sign(m["D_h2"]) == np.sign(m["D"]),
                 rep=bool(r.get("D") is not None and np.sign(r["D"]) == np.sign(m.get("D", 0)) and abs(r["D"]) >= 0.05 and r["p"] < 0.10))
        res["verdict"][z] = dict(own=bool(c["sample"] and c["size"] and c["p"] and c["halves"]), criteria={k: bool(v) for k, v in c.items()})
    json.dump(res, open(os.path.join(OUT, "results.json"), "w"), ensure_ascii=False, indent=1, default=float)
    for g, v in res["verdict"].items():
        m = res["tables"].get(g) or res["z"].get(g) or {}
        print(g, "PASS" if v.get("passed", v.get("own")) else "fail", {k: (round(x, 5) if isinstance(x, float) else x) for k, x in m.items() if k in ("n", "lows", "S", "p", "S_h1", "S_h2", "S_F", "S_C", "bias", "S_rw", "D", "D_h1", "D_h2", "lows_on", "lows_off")}, v["criteria"])


if __name__ == "__main__":
    main()
