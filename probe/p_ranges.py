"""범위 좁히기 검증(2026-12-10 Hee "바닥도 고점도 범위가 너무 넓어").
순차 백테스트(각 시점에서 그때까지 자료로만 만든 예측, work/btarr_*.pkl)로 여러 범위 규칙이 실제 결과를 몇 % 담았는지 잰다.

규칙
  central(c)  : 가운데 구간, 분위수 0.5-c ~ 0.5+c (지금 화면의 50%는 c=0.25)
  short(m)    : 확률 m을 담는 가장 짧은 구간(로그 가격), '가장 가능성 높은 구간'
종류
  bottom      : 바닥 가격(직전 저점 유지 포함). 실제 바닥이 확정된 시점만
  newlow      : 새 저점이 나온다면 바닥 가격. 실제로 새 저점이 나온 시점만
  top_M1      : 다음 고점(경로모형). 실제 고점 확정 시점만
  top_MIX     : 다음 고점(경로모형 + 과거 사이클 혼합, 가중치는 calibration.json)
결과: probe/res_ranges.json"""
import glob, json, pickle, sys, os
import numpy as np

W = sys.argv[1] if len(sys.argv) > 1 else "work"
rng = np.random.default_rng(7)
cal = json.load(open(f"{W}/calibration.json")) if os.path.exists(f"{W}/calibration.json") else {}
CS = [0.10, 0.125, 0.15, 0.175, 0.20, 0.225, 0.25]
MS = [0.25, 0.30, 0.35, 0.40, 0.45, 0.50, 0.55, 0.60]

def wq(x, w, q):
    o = np.argsort(x); x = x[o]; c = np.cumsum(w[o]); c = c / c[-1]
    return np.interp(q, c, x)

def central(x, w, c):
    return wq(x, w, 0.5 - c), wq(x, w, 0.5 + c)

def short(x, w, m):
    """가중 표본에서 확률 m을 담는 가장 짧은 로그 구간."""
    o = np.argsort(x); x = np.log(np.maximum(x[o], 1e-12)); c = np.cumsum(w[o]); c = c / c[-1]
    c0 = np.concatenate([[0.0], c[:-1]])                       # 각 표본 앞까지 누적
    j = np.searchsorted(c, c0 + m - 1e-12, side="left")        # i에서 시작해 m을 채우는 끝
    ok = j < len(x)
    i = np.nonzero(ok)[0]; j = j[ok]
    k = np.argmin(x[j] - x[i])
    return float(np.exp(x[i[k]])), float(np.exp(x[j[k]]))

def inside(r, lo, hi):
    return (r >= lo * (1 - 1e-4)) and (r <= hi * (1 + 1e-4))

OWN = ("EWJ", "EWY", "EWT", "INDA", "MCHI", "VGK", "XLE", "XLF", "XLV")     # 나라·업종 자체 백테스트(1배만)
def load(fam):
    A = []
    for g in (OWN if fam == "OWN" else (fam,)):
        for f in sorted(glob.glob(f"{W}/btarr_{g}_F_part*.pkl")): A += pickle.load(open(f, "rb"))
    return sorted(A, key=lambda a: (a["lev"], a["t0"]))

def samples(a, kind, w4):
    sb = a["sb"].astype(float); sbt = a["sbt"].astype(float); n = len(sb)
    if kind == "bottom":
        if not a["rbconf"]: return None
        return sb, np.ones(n), float(a["rb"])
    if kind == "newlow":
        nl = sbt > 0
        if not a["rbconf"] or a["rbt"] <= 0 or nl.sum() < 100: return None
        return sb[nl], np.ones(nl.sum()), float(a["rb"])
    if not (a["rtconf"] and a["rbconf"]): return None
    c = a["stc"]; stp = a["stp"][c].astype(float)
    if len(stp) < 100: return None
    if kind == "top_M1": return stp, np.ones(len(stp)), float(a["rt"])
    if len(a["leg_mult"]) < 3: return None
    lm = np.log(a["leg_mult"]); nl = len(lm); cc = 0.5 * nl ** (-0.2)
    j = rng.integers(0, nl, n)
    m4p = sb * np.exp(lm[j] + cc * lm.std() * rng.standard_normal(n))
    x = np.concatenate([stp, m4p]); w = np.concatenate([np.full(len(stp), (1 - w4) / len(stp)), np.full(n, w4 / n)])
    return x, w, float(a["rt"])

res = {}
for fam in ("SEMI", "NDX", "SPX", "OWN"):
    A = load(fam)
    if not A: continue
    w4 = float((cal.get("top_weight") or {}).get(fam if fam != "OWN" else "SPX", {}).get("w", 0.5))
    res[fam] = {"w4": w4}
    for kind in ("bottom", "newlow", "top_M1", "top_MIX"):
        recs = []
        for a in A:
            s = samples(a, kind, w4)
            if s is None: continue
            x, w, r = s
            lo50, hi50 = central(x, w, 0.25); base = np.log(hi50 / lo50)
            row = dict(lev=a["lev"], U=a.get("U", ""), t0=str(a["t0"])[:10], base_w=float(base))
            for cc in CS:
                lo, hi = central(x, w, cc); row[f"c{cc}"] = inside(r, lo, hi); row[f"cw{cc}"] = float(np.log(hi / lo) / base) if base > 0 else 1.0
            for m in MS:
                lo, hi = short(x, w, m); row[f"m{m}"] = inside(r, lo, hi); row[f"mw{m}"] = float(np.log(hi / lo) / base) if base > 0 else 1.0
            recs.append(row)
        if not recs: continue
        out = {}
        grps = ["all", "L3", "L1"] + (sorted(set(x["U"] for x in recs)) if fam == "OWN" else [])     # 나라·업종은 종목마다 따로도
        for grp in grps:
            R = [x for x in recs if grp == "all" or x["lev"] == grp or x["U"] == grp]
            if len(R) < 5: continue
            R = sorted(R, key=lambda x: x["t0"]); h = len(R) // 2
            g = dict(n=len(R))
            for key, grid in (("c", CS), ("m", MS)):
                for v in grid:
                    k = f"{key}{v}"
                    cov = np.mean([x[k] for x in R]); c1 = np.mean([x[k] for x in R[:h]]); c2 = np.mean([x[k] for x in R[h:]])
                    wd = float(np.median([x[f"{key}w{v}"] for x in R]))
                    g[k] = dict(cov=round(cov * 100), first=round(c1 * 100), second=round(c2 * 100), width_vs_now=round(wd, 2))
            out[grp] = g
        res[fam][kind] = out
json.dump(res, open("probe/res_ranges.json", "w"), indent=1)
for fam, v in res.items():
    for kind, o in v.items():
        if kind == "w4": continue
        for grp, g in o.items():
            print(fam, kind, grp, "n", g["n"], " | ".join(f"{k}:{d['cov']}%({d['first']}/{d['second']}) w{d['width_vs_now']}" for k, d in g.items() if k != "n"))
