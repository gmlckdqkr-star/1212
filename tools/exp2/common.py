"""외부 검토 2차 실험 공통: 계열 만들기, 단기금리, 판정 함수(묶음 재표본). 계획: docs/lev_power_plan.md, docs/multitest_plan.md 등.

환경: GRIDLAB_DATA(원자료), GRIDLAB_ASOF=2026-12-09, GRIDLAB_OUT(작업 폴더)."""
import io, os, re, sys, zipfile
import numpy as np, pandas as pd
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path: sys.path.insert(0, ROOT)
from gridlab import settings as S
from gridlab.core import gridlib as gl

# ---- 계열 표 (1번 계획의 변동성 비율 표로 정한 값. 결과를 보고 바꾸지 않음) ----
OLD = {"SEMI": (0.25, 0.38, -0.50), "NDX": (0.20, 0.32, -0.35), "SPX": (0.15, 0.33, -0.25)}
US = {"^IXIC": 0.01, "^DJI": 0.01, "^RUT": 0.013}
NEW = {"^IXIC": 0.175, "^DJI": 0.15, "^RUT": 0.175, "^N225": 0.175, "^KS11": 0.20, "^TWII": 0.175, "^BSESN": 0.175,
       "^GDAXI": 0.175, "^FTSE": 0.15, "^HSI": 0.20, "^FCHI": 0.175, "^SSMI": 0.15, "^AXJO": 0.15, "^GSPTSE": 0.15, "^AEX": 0.175,
       "^IBEX": 0.175, "^MXX": 0.175, "^BVSP": 0.25, "^STI": 0.15, "^NZ50": 0.15}
FOREIGN13 = ["^GDAXI", "^FTSE", "^HSI", "^FCHI", "^SSMI", "^AXJO", "^GSPTSE", "^AEX", "^IBEX", "^MXX", "^BVSP", "^STI", "^NZ50"]
FF6 = ["Autos", "Steel", "Mach", "Rtail", "Util", "Food"]
BUST = {0.15: -0.25, 0.175: -0.30, 0.20: -0.35, 0.25: -0.50}
START = {"^BVSP": "1995-01-01"}
X0 = 0.33

def theta_of_ratio(r):
    return 0.15 if r < 1.15 else 0.175 if r < 1.45 else 0.20 if r < 1.9 else 0.25

def fam_name(t): return t.replace("^", "I_") if t.startswith("^") else "FF_" + t

def ff_parse(fname, start=None):
    """파마·프렌치 zip의 첫 표(가치가중 일별 수익률) → DataFrame(소수)."""
    f = os.path.join(S.DATA, fname)
    z = zipfile.ZipFile(f); txt = z.read(z.namelist()[0]).decode("latin-1")
    head = None; rows = []
    for ln in txt.splitlines():
        p = [q.strip() for q in ln.split(",")]
        if head is None:
            if len(p) > 2 and p[0] == "" and all(p[1:]): head = p[1:]
            continue
        if re.fullmatch(r"\d{8}", p[0] or ""): rows.append(p)
        elif rows: break
    idx = pd.to_datetime([r[0] for r in rows], format="%Y%m%d")
    a = np.array([[float(v) for v in r[1:len(head) + 1]] for r in rows]); a[a <= -99] = np.nan
    d = pd.DataFrame(a / 100, index=idx, columns=head)
    return d.loc[start:] if start else d

def rf_long():
    """^IRX(1960~) 앞을 TB3MS 월별로, 그 전은 1934년 첫 값으로 잇는다(3배 합성 비용)."""
    rf = gl.rf_series()
    x = pd.read_csv(os.path.join(S.DATA, "fred_TB3MS.csv")); m = pd.Series(pd.to_numeric(x["value"], errors="coerce").values / 100, index=pd.to_datetime(x["date"])).dropna()
    days = pd.bdate_range("1926-01-01", rf.index[0] - pd.Timedelta(days=1))
    old = m.reindex(days.union(m.index)).ffill().reindex(days).bfill()
    return pd.concat([old, rf]).sort_index()

_ready = {}
def setup():
    """기존 계열 + 새 계열을 gl 캐시에 넣는다. 반환: {계열 이름: dict(theta, x0, bust, kind)}"""
    if _ready: return _ready
    U = gl.build_underlyings()
    gl._cache["rf"] = rf_long()
    vs = U["SPX"]["logr"].std() * np.sqrt(252)
    info = {}
    for k, (th, x0, b) in OLD.items(): info[k] = dict(theta=th, x0=x0, bust=b, kind="old", ratio=None)
    for t, th in NEW.items():
        us = t in US
        d = gl.load(t, local_dates=not us)
        if t in START: d = d.loc[START[t]:]
        d = d[d["Close"] > 0]
        add = US.get(t, 0.02)
        r = d["Close"].pct_change(); r = r.where(r.abs() < 0.5)
        fr = gl._frame(r + add / 252, gl._intraday(d))
        fr["logr"] = np.log1p(fr["r"]); fr["idx"] = np.exp(fr["logr"].cumsum())
        name = fam_name(t); U[name] = fr
        info[name] = dict(theta=th, x0=X0, bust=BUST[th], kind="foreign13" if t in FOREIGN13 else "idx", src=t)
    try:
        ff = ff_parse("ff49_daily.zip")
        for c in FF6:
            r = ff[c].dropna(); nan = np.full(len(r), np.nan)
            fr = gl._frame(r, pd.DataFrame({"lo": nan, "hi": nan, "rc": nan, "valid": False}, index=r.index))
            fr["logr"] = np.log1p(fr["r"]); fr["idx"] = np.exp(fr["logr"].cumsum())
            v = fr["logr"].std() * np.sqrt(252); th = theta_of_ratio(v / vs)
            name = fam_name(c); U[name] = fr
            info[name] = dict(theta=th, x0=X0, bust=BUST[th], kind="ff6", ratio=round(v / vs, 2))
    except Exception as e:
        print("FF parse failed", e)
    # 업종(1926~)은 SPX(1950~)가 없는 시기가 있어 베타를 SPX1928(긴 S&P 가격)로 잰다. 계획에 없던 기술 보완(결과와 무관).
    from gridlab.core import config as cfg
    if not getattr(cfg, "_exp2_beta", False):
        orig = cfg.beta_vs_spx
        def beta2(Uname, asof=None, years=10):
            a = U[Uname]["logr"]; b = U["SPX"]["logr"]
            if asof is not None: a = a.loc[:asof]; b = b.loc[:asof]
            if not Uname.startswith("FF_") or len(pd.DataFrame({"a": a, "b": b}).dropna()) >= 252 * years: return orig(Uname, asof, years)
            b = U["SPX1928"]["logr"]
            if asof is not None: b = b.loc[:asof]
            x = pd.DataFrame({"a": a, "b": b}).dropna().iloc[-252 * years:]
            w = x.resample("W-FRI").sum()
            return float(np.polyfit(w["b"], w["a"], 1)[0])
        cfg.beta_vs_spx = beta2; cfg._exp2_beta = True
    _ready.update(info)
    return info

# ---------------- 판정 ----------------
def quarter(t): t = pd.Timestamp(t); return t.year * 4 + (t.month - 1) // 3

def walk_base(d, gap=365, m=10):
    """'그때까지의 과거 평균': 365일 이상 앞선 사건으로, 그 계열 비율을 전체 비율 쪽으로 m건만큼 당긴 값."""
    d = d.sort_values("t0").reset_index(drop=True)
    t = d["t0"].values.astype("datetime64[D]"); y = d["y"].values.astype(float); f = d["fam"].values
    base = np.empty(len(d))
    for i in range(len(d)):
        P = t <= t[i] - np.timedelta64(gap, "D")
        pool = (y[P].sum() + 1) / (P.sum() + 2)
        Pf = P & (f == f[i])
        base[i] = (y[Pf].sum() + m * pool) / (Pf.sum() + m)
    return d.assign(base=base)

def walk_base_pooled(d, gap=365):
    d = d.sort_values("t0").reset_index(drop=True)
    t = d["t0"].values.astype("datetime64[D]"); y = d["y"].values.astype(float)
    base = np.array([(y[P].sum() + 1) / (P.sum() + 2) for P in (t <= ti - np.timedelta64(gap, "D") for ti in t)])
    return d.assign(base=base)

def S_of(y, pm, pb):
    bm = np.sum((pm - y) ** 2); bb = np.sum((pb - y) ** 2)
    return float(1 - bm / bb) if bb > 0 else float("nan")

def pairs(y, p, fam=None):
    num = den = 0
    groups = [np.arange(len(y))] if fam is None else [np.where(fam == f)[0] for f in np.unique(fam)]
    for ix in groups:
        a = p[ix][y[ix] == 1]; b = p[ix][y[ix] == 0]
        if len(a) and len(b):
            num += (a[:, None] > b[None, :]).sum() + 0.5 * (a[:, None] == b[None, :]).sum(); den += len(a) * len(b)
    return None if den == 0 else round(100 * num / den, 1)

def cluster_boot_S(y, pm, pb, cl, reps=2000, seed=11):
    """분기 묶음째 다시 뽑아 S ≤ 0인 비율(한쪽 p)."""
    rng = np.random.default_rng(seed); u = np.unique(cl); ix = [np.where(cl == c)[0] for c in u]
    bad = 0
    for _ in range(reps):
        j = np.concatenate([ix[k] for k in rng.integers(0, len(u), len(u))])
        bad += S_of(y[j], pm[j], pb[j]) <= 0
    return (bad + 1) / (reps + 1)

def judge_events(d, min_n, reps=2000, seed=11):
    """d: fam, t0, y, p(예측), base. 2번·1번 공통 판정."""
    d = d.sort_values("t0").reset_index(drop=True)
    y = d["y"].values.astype(float); pm = d["p"].values; pb = d["base"].values; cl = np.array([quarter(t) for t in d["t0"]])
    S = S_of(y, pm, pb); p = cluster_boot_S(y, pm, pb, cl, reps, seed)
    med = d["t0"].median(); a = (d["t0"] <= med).values
    Sa = S_of(y[a], pm[a], pb[a]); Sb = S_of(y[~a], pm[~a], pb[~a])
    ok = bool(len(d) >= min_n and S > 0 and p < 0.10 and Sa > 0 and Sb > 0)
    return dict(n=int(len(d)), clusters=int(len(np.unique(cl))), fams=int(d["fam"].nunique()), S=round(S, 4), p=round(p, 4), S_front=round(Sa, 4), S_back=round(Sb, 4),
                pairs=pairs(y, pm, d["fam"].values), pairs_pooled=pairs(y, pm), real=round(100 * y.mean(), 1), mean_pred=round(100 * pm.mean(), 1),
                mean_base=round(100 * pb.mean(), 1), first=str(d["t0"].min().date()), last=str(d["t0"].max().date()), passed=ok)

def placebo_events(d, min_n, n=200, seed=5, p_obs=None):
    """예측을 분기 묶음째 섞은 가짜로 틀린 통과 비율. p_obs를 주면 (통과 비율, 통과하면서 p ≤ p_obs인 비율)."""
    rng = np.random.default_rng(seed); d = d.sort_values("t0").reset_index(drop=True)
    cl = np.array([quarter(t) for t in d["t0"]]); u = np.unique(cl); ok = strict = 0
    for k in range(n):
        perm = dict(zip(u, rng.permutation(u)))
        # 묶음째 섞기: 각 묶음의 예측을 다른 묶음의 예측 분포에서 다시 뽑음
        q = d["p"].values.copy()
        for c in u:
            src = np.where(cl == perm[c])[0]; dst = np.where(cl == c)[0]
            q[dst] = d["p"].values[rng.choice(src, len(dst))]
        r = judge_events(d.assign(p=q), min_n, reps=300, seed=k)
        ok += r["passed"]; strict += (r["passed"] and p_obs is not None and r["p"] <= p_obs)
    if p_obs is None: return round(100 * ok / n, 1)
    return round(100 * ok / n, 1), round(100 * strict / n, 1)
