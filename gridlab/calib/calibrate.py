"""8번 보정 + 7번 채택 원칙. 순차 백테스트(각 시점에서 그때까지 자료로만 만든 예측)의 성적으로 정한다.

1) 분기급 고점: 경로 시뮬레이션(M1)과 과거 사이클 통계(M4)의 혼합 가중치 = 로그 점수 최대값을 동일가중(0.5) 쪽으로 절반 수축.
   기초지수 계열(반도체·나스닥100·S&P500)별로만 따로 둔다.
2) 저점 유지 확률: 후보(경로모형 그대로 / 이전 분석의 과거빈도 혼합 / 편향 보정 / 혼합+편향 보정)를
   한 건씩 빼고 맞추는 방식(leave-one-out)의 로그 점수로 비교해, 이긴 것만 쓴다. 비기면 단순한 쪽.
3) 80% 구간: 과거 순차 예측의 PIT(실제값이 예측분포의 몇 분위였나)로 실제 80%가 들어오는 폭을 찾고, 절반만 반영.
결과: work/calibration.json"""
import glob, json, os, pickle
import numpy as np, pandas as pd
from .. import settings as S
from ..core import bt_analysis as ba

FAMS = ["SEMI", "NDX", "SPX"]
X0 = {"SEMI": 0.38, "NDX": 0.32, "SPX": 0.33}
EPS = 0.002

def _ls(p, y):
    p = np.clip(np.asarray(p, float), 0.02, 0.98); y = np.asarray(y, float)
    return float(np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))

def _brier(p, y): return float(np.mean((np.asarray(p, float) - np.asarray(y, float)) ** 2))

def top_weights(fam, min_legs=3):
    fs = sorted(glob.glob(f"{S.OUT}/btarr_{fam}_F_part*.pkl"))
    A = []
    for f in fs: A += pickle.load(open(f, "rb"))
    rng = np.random.default_rng(11); grid = np.round(np.arange(0, 1.0001, 0.05), 2); L = []
    for a in A:
        if not (a["rtconf"] and a["rbconf"]) or len(a["leg_mult"]) < min_legs: continue
        key = (fam, a["lev"]); n = len(a["sb"])
        sb = a["sb"].astype(float); sbt = a["sbt"].astype(float)
        c = a["stc"]; stp = a["stp"][c].astype(float); stt = a["stt"][c].astype(float)
        lm = np.log(a["leg_mult"]); ld = np.log(np.maximum(a["leg_days"], 3)); nl = len(lm); cc = 0.5 * nl ** (-0.2)
        j = rng.integers(0, nl, n)
        m4p = sb * np.exp(lm[j] + cc * lm.std() * rng.standard_normal(n)); m4t = sbt + np.maximum(np.round(np.exp(ld[j] + cc * ld.std() * rng.standard_normal(n))), 1)
        prev_top = a["prev_top"] / a["P0"]; tr = ba.TRAT[key]
        def cells(p, t): return (np.floor(np.log(p / prev_top) / np.log(tr)).astype(int) + 50) * 100 + np.searchsorted(ba.TW, t, side="left")
        rk = (int(np.floor(np.log(a["rt"] / prev_top) / np.log(tr))) + 50) * 100 + int(np.searchsorted(ba.TW, a["rtt"], side="left"))
        p1 = float((cells(stp, stt) == rk).mean()) if len(stp) else 0.0; p4 = float((cells(m4p, m4t) == rk).mean())
        L.append([np.log(max((1 - w) * p1 + w * p4, EPS)) for w in grid])
    if len(L) < 5: return dict(n=len(L), w_raw=None, w=0.5 if fam != "SPX" else 0.0, note="표본 부족 → 기존값")
    sc = np.mean(np.array(L), axis=0); k = int(np.argmax(sc))
    return dict(n=len(L), w_raw=float(grid[k]), w=round(0.5 * float(grid[k]) + 0.5 * 0.5, 3), logscore_by_w={str(g): round(float(s), 3) for g, s in zip(grid, sc)},
                logscore_M1=round(float(sc[0]), 3), logscore_M4=round(float(sc[-1]), 3), logscore_half=round(float(sc[10]), 3))

def hold_candidates(fam, lev):
    fs = sorted(glob.glob(f"{S.OUT}/bt_{fam}_F_part*.csv"))
    d = pd.concat([pd.read_csv(f) for f in fs]); d = d[(d["lev"] == lev) & (d["r_bot_conf"])].sort_values("t0").reset_index(drop=True)
    y = d["r_hold_i"].astype(float).values; m1 = d["p_hold_i"].values; x = d["x"].values; n = len(d)
    if n < 8: return None
    C = {"경로모형 그대로": [], "경로모형+과거빈도 반반(이전 분석)": [], "경로모형 편향 보정": [], "반반+편향 보정": []}
    for i in range(n):
        o = np.arange(n) != i
        delta = y[o].mean() - X0[fam]; emp = np.clip(x[i] + delta, 0.02, 0.98); blend = 0.5 * m1[i] + 0.5 * emp
        bias = y[o].mean() - m1[o].mean(); sh = (n - 1) / (n - 1 + 20)
        bias_b = y[o].mean() - (0.5 * m1[o] + 0.5 * np.clip(x[o] + delta, 0.02, 0.98)).mean()
        C["경로모형 그대로"].append(m1[i]); C["경로모형+과거빈도 반반(이전 분석)"].append(blend)
        C["경로모형 편향 보정"].append(np.clip(m1[i] + sh * bias, 0.02, 0.98)); C["반반+편향 보정"].append(np.clip(blend + sh * bias_b, 0.02, 0.98))
    res = {k: dict(logscore=round(_ls(v, y), 4), brier=round(_brier(v, y), 4), mean_pred=round(float(np.mean(v)) * 100, 1)) for k, v in C.items()}
    order = ["경로모형 그대로", "경로모형+과거빈도 반반(이전 분석)", "경로모형 편향 보정", "반반+편향 보정"]   # 단순한 순서
    best = order[0]
    for k in order[1:]:
        if res[k]["logscore"] > res[best]["logscore"] + 0.005: best = k
    delta = float(y.mean() - X0[fam]); bias = float(y.mean() - m1.mean()); sh = n / (n + 20)
    bias_b = float(y.mean() - (0.5 * m1 + 0.5 * np.clip(x + delta, 0.02, 0.98)).mean())
    return dict(n=n, real=round(float(y.mean()) * 100, 1), pred_M1=round(float(m1.mean()) * 100, 1), candidates=res, chosen=best,
                params=dict(delta=delta, x0=X0[fam], bias=bias, bias_blend=bias_b, shrink=sh))

def apply_hold(cal, fam, lev, p_m1, x_now):
    """선택된 후보 공식으로 오늘의 저점 유지 확률 계산."""
    c = (cal.get("hold") or {}).get(f"{fam}_{lev}")
    if not c: return None, "검증 표본 없음"
    p = c["params"]; emp = float(np.clip(x_now + p["delta"], 0.02, 0.98)); blend = 0.5 * p_m1 + 0.5 * emp
    v = {"경로모형 그대로": p_m1, "경로모형+과거빈도 반반(이전 분석)": blend, "경로모형 편향 보정": p_m1 + p["shrink"] * p["bias"],
         "반반+편향 보정": blend + p["shrink"] * p["bias_blend"]}[c["chosen"]]
    return float(np.clip(v, 0.02, 0.98)), c["chosen"]

def intervals(fam):
    fs = sorted(glob.glob(f"{S.OUT}/bt_{fam}_F_part*.csv")); d = pd.concat([pd.read_csv(f) for f in fs])
    cells = pd.read_csv(f"{S.OUT}/bt_cells_{fam}.csv") if os.path.exists(f"{S.OUT}/bt_cells_{fam}.csv") else None
    out = {}
    for nm, s in (("bottom_price", d["pit_bot"]), ("top_price_M1", d["pit_top"]), ("top_time_M1", d["pit_topt"]),
                  ("top_price_mix", None if cells is None else cells.get("pit_top_MIX")), ("top_time_mix", None if cells is None else cells.get("pit_topt_MIX"))):
        if s is None: continue
        v = pd.Series(s).dropna().values
        if len(v) < 8: continue
        cov = float(((v >= 0.1) & (v <= 0.9)).mean()); c_star = float(np.quantile(np.abs(v - 0.5), 0.8))
        c = float(np.clip(0.5 * c_star + 0.5 * 0.4, 0.25, 0.49))
        out[nm] = dict(n=int(len(v)), coverage_raw80=round(cov * 100), half_width_needed=round(c_star, 3), half_width_used=round(c, 3),
                       levels=[round(0.5 - c, 3), round(0.5 + c, 3)])
    return out

OWN_BT = ("EWJ", "EWY", "EWT", "INDA", "MCHI", "VGK", "XLE", "XLF", "XLV")     # 나라·업종 자체 백테스트(1배)

def core_ranges():
    """바닥 '핵심 범위'(post.CORE_*)가 순차 백테스트에서 실제 바닥을 몇 % 담았는지(docs/range_narrow_plan.md).
    묶음: SEMI·NDX·SPX(3배·1배 합침, 3배만 따로도), OWN(나라·업종 9개). 결과는 화면 합격 판정에 쓴다."""
    from ..core import post as po
    out = {}
    for fam in FAMS + ["OWN"]:
        A = []
        for g in (OWN_BT if fam == "OWN" else (fam,)):
            for f in sorted(glob.glob(f"{S.OUT}/btarr_{g}_F_part*.pkl")): A += pickle.load(open(f, "rb"))
        if not A: continue
        res = {}
        for kind in ("bottom", "newlow"):
            R = []
            for a in A:
                if not a["rbconf"]: continue
                sb = a["sb"].astype(float); sbt = a["sbt"].astype(float); r = float(a["rb"])
                if kind == "bottom":
                    lo, hi = po.core_bottom(sb, np.ones(len(sb))); l5, h5 = np.quantile(sb, [0.25, 0.75])
                else:
                    nl = sbt > 0
                    if a["rbt"] <= 0 or nl.sum() < 100: continue
                    lo, hi = po.short_interval(sb[nl], np.ones(int(nl.sum())), po.CORE_NEWLOW_M); l5, h5 = np.quantile(sb[nl], [0.25, 0.75])
                hit = bool(lo * (1 - 1e-4) <= r <= hi * (1 + 1e-4)); hit50 = bool(l5 * (1 - 1e-4) <= r <= h5 * (1 + 1e-4))
                R.append((str(a["t0"])[:10], a["lev"], hit, float(np.log(hi / lo) / np.log(h5 / l5)) if h5 > l5 else 1.0, hit50, a.get("U", "")))
            if len(R) < 8: continue
            R.sort(); h = len(R) // 2; L3 = [x[2] for x in R if x[1] == "L3"]
            res[kind] = dict(n=len(R), cov=round(100 * np.mean([x[2] for x in R])), first=round(100 * np.mean([x[2] for x in R[:h]])),
                             second=round(100 * np.mean([x[2] for x in R[h:]])), n_L3=len(L3), cov_L3=round(100 * np.mean(L3)) if L3 else None,
                             width_vs_50=round(float(np.median([x[3] for x in R])), 2), cov_mid50=round(100 * np.mean([x[4] for x in R])))
            if fam == "OWN":                                  # 나라·업종은 종목마다 따로도(2026-12-10: 중국·에너지 새 저점은 묶음과 달리 미달)
                res[kind]["by_ticker"] = {u: dict(n=len(G), cov=round(100 * np.mean([x[2] for x in G])), cov_mid50=round(100 * np.mean([x[4] for x in G])))
                                          for u in sorted(set(x[5] for x in R)) for G in [[x for x in R if x[5] == u]]}
        out[fam] = res
    return out

def run():
    res = dict(top_weight={}, hold={}, intervals={})
    for fam in FAMS:
        try: res["top_weight"][fam] = top_weights(fam)
        except Exception as e: res["top_weight"][fam] = dict(error=repr(e)[:120], w=0.5 if fam != "SPX" else 0.0)
        for lev in ("L3", "L1"):
            try:
                h = hold_candidates(fam, lev)
                if h: res["hold"][f"{fam}_{lev}"] = h
            except Exception as e:
                res["hold"][f"{fam}_{lev}"] = None
        try: res["intervals"][fam] = intervals(fam)
        except Exception: pass
    try: res["core"] = core_ranges()
    except Exception as e: res["core"] = dict(error=repr(e)[:120])
    json.dump(res, open(os.path.join(S.OUT, "calibration.json"), "w"), ensure_ascii=False, indent=1)
    return res

if __name__ == "__main__":
    r = run()
    print(json.dumps({k: {kk: (vv if not isinstance(vv, dict) else {a: b for a, b in vv.items() if a != "logscore_by_w"}) for kk, vv in v.items()} for k, v in r.items()}, ensure_ascii=False, indent=1)[:6000])
