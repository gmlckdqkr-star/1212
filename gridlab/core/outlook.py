"""시장 전망 확률 세 가지(S&P500, 배당 포함 기준)와 그 과거 검증.
  - crash: 1년(252거래일) 안에 장중 저가가 지금보다 20% 이상 낮아진 적이 있을 확률
  - surge: 1년 안에 장중 고가가 지금보다 30% 이상 높아진 적이 있을 확률
  - boom : 3년(756거래일) 뒤 종가가 지금보다 50% 이상 높을 확률
오늘 값과 과거 값을 '같은 함수'로 계산한다(과거 시점에는 그날까지의 자료만 사용).
과거 값은 63거래일(약 분기)마다 계산해 backtest_outlook.csv에 쌓고, 이미 계산한 날짜는 다시 계산하지 않는다."""
import os, sys, json, time
import numpy as np, pandas as pd
from .. import settings as S
from . import gridlib as gl, cgarch as cg, engine as en, config as cf

UNAME = "SPX"
TICKER = next((k for k, v in cf.CFG.items() if v.get("U") == UNAME), None)      # S&P500 계열을 쓰는 종목의 설정값(θ, bust)을 따른다
EVENTS = {"crash": dict(h=252, kind="min", thr=0.80), "surge": dict(h=252, kind="max", thr=1.30), "boom": dict(h=756, kind="end", thr=1.50)}
STEP = 63; MIN_HIST = 2520; H = 756
FILE = os.path.join(S.OUT, "backtest_outlook.csv")

def _frame():
    U = gl.build_underlyings()[UNAME]; idx = U["idx"]
    lo = U["lo"].where(U["valid"], np.minimum(U["logr"], 0)); hi = U["hi"].where(U["valid"], np.maximum(U["logr"], 0))
    e = pd.DataFrame({"Close": idx, "Low": np.minimum(idx * np.exp(lo - U["logr"]), idx), "High": np.maximum(idx * np.exp(hi - U["logr"]), idx)})
    return U, idx, e

def probs_at(i, n, seed=1):
    """i번째 거래일까지의 자료만으로 세 확률을 계산."""
    U, idx, e = _frame(); c = cf.CFG[TICKER]
    Ud = U.iloc[:i + 1]
    g = cg.fit_cgarch(Ud["logr"], variant="beta-t", rho_max=0.9975)
    pool = gl.build_pool(Ud, g)
    st = en.initial_state(idx.iloc[:i + 1], e.iloc[:i + 1], c["theta"])
    dr = cf.drift_spec(UNAME, asof=idx.index[i], mu_bust=c["bust"])
    out = en.simulate(g, pool, st, 0.0, 1.0, 0.0, dr, n=n, H=H, seed=seed)
    P0 = st["P0"]; cps = out["cps"]; r = {}
    for k, ev in EVENTS.items():
        ci = cps.index(ev["h"])
        x = out["cp"]["mn" if ev["kind"] == "min" else "mx" if ev["kind"] == "max" else "P"][ci] / P0
        r[k] = float((x <= ev["thr"]).mean() if ev["kind"] == "min" else (x >= ev["thr"]).mean())
    r["vol"] = float(np.sqrt(g["sig2_next"] * 252))
    return r

def realized(i):
    """i 시점 이후 실제로 일어났는지. 아직 기간이 안 지났으면 None."""
    U, idx, e = _frame(); P0 = float(e["Close"].iloc[i]); n = len(idx); r = {}
    for k, ev in EVENTS.items():
        h = ev["h"]
        if i + h >= n: r[k] = None; continue
        if ev["kind"] == "min": r[k] = bool(e["Low"].values[i + 1:i + h + 1].min() / P0 <= ev["thr"])
        elif ev["kind"] == "max": r[k] = bool(e["High"].values[i + 1:i + h + 1].max() / P0 >= ev["thr"])
        else: r[k] = bool(e["Close"].values[i + h] / P0 >= ev["thr"])
    return r

def _one(args):
    i, n = args
    try: return i, probs_at(i, n, seed=1000 + i)
    except Exception as ex: return i, repr(ex)[:100]

def backfill(n=20000, procs=None, verbose=True):
    U, idx, e = _frame(); dates = idx.index
    old = pd.read_csv(FILE) if os.path.exists(FILE) else pd.DataFrame(columns=["date", "crash", "surge", "boom", "vol"])
    have = set(old["date"]); t0 = time.time()
    todo = [i for i in range(MIN_HIST, len(idx) - 1, STEP) if dates[i].strftime("%Y-%m-%d") not in have]
    rows = []
    if todo:
        procs = procs or max(1, min(4, os.cpu_count() or 1))
        if procs > 1 and len(todo) > 3:
            import multiprocessing as mp
            with mp.get_context("fork").Pool(procs) as pool: res = pool.map(_one, [(i, n) for i in todo], chunksize=4)
        else: res = [_one((i, n)) for i in todo]
        for i, p in res:
            d = dates[i].strftime("%Y-%m-%d")
            if isinstance(p, str):
                if verbose: print("outlook skip", d, p, flush=True)
                continue
            rows.append(dict(date=d, **{k: round(v, 4) for k, v in p.items()}))
        if verbose: print("outlook backfill: %d new dates in %.0fs (%d procs)" % (len(rows), time.time() - t0, procs), flush=True)
    df = pd.concat([old, pd.DataFrame(rows)], ignore_index=True) if rows else old
    df = df.drop_duplicates("date").sort_values("date").reset_index(drop=True)
    df.to_csv(FILE, index=False)
    return df

BINS = [0, 0.10, 0.15, 0.20, 0.30, 1.0001]
def _lab(a, b): return "%d~%d%%" % (round(a * 100), min(100, round(b * 100)))

def summarize(df, now):
    U, idx, e = _frame(); dates = idx.index; pos = {d.strftime("%Y-%m-%d"): i for i, d in enumerate(dates)}
    df = df[df["date"].isin(pos)].copy()
    R = [realized(pos[d]) for d in df["date"]]
    out = {}
    for k, ev in EVENTS.items():
        y = pd.Series([r[k] for r in R], index=df.index); p = df[k]
        m = y.notna(); yv = y[m].astype(float); pv = p[m].astype(float)
        base = float(yv.mean()) if len(yv) else None
        cal = []
        for a, b in zip(BINS[:-1], BINS[1:]):
            s = (pv >= a) & (pv < b)
            if s.sum(): cal.append(dict(bin=_lab(a, b), lo=a, hi=min(b, 1.0), n=int(s.sum()), pred=round(float(pv[s].mean()) * 100), real=round(float(yv[s].mean()) * 100), hits=int(yv[s].sum())))
        brier = float(((pv - yv) ** 2).mean()) if len(yv) else None
        brier_base = float(((base - yv) ** 2).mean()) if len(yv) else None
        pn = now[k]; mine = next((c for c in cal if c["lo"] <= pn < c["hi"] or (pn >= 1 and c["hi"] >= 1)), None)
        out[k] = dict(p=pn, h=ev["h"], thr=ev["thr"], kind=ev["kind"], base_rate=base, n=int(len(yv)), first=df["date"][m].min() if m.any() else None,
                      last=df["date"][m].max() if m.any() else None, mean_pred=float(pv.mean()) if len(pv) else None, brier=brier, brier_base=brier_base,
                      skill=None if not brier_base else 1 - brier / brier_base, calibration=cal, my_bin=mine,
                      history=[[d, round(float(v) * 100, 1)] for d, v in zip(df["date"], p)])
    return out

def run(n_now=None, n_bt=20000):
    U, idx, e = _frame()
    now = probs_at(len(idx) - 1, n_now or S.PATHS, seed=7)
    df = backfill(n=n_bt)
    out = dict(asof=idx.index[-1].strftime("%Y-%m-%d"), basis="S&P500 (배당 포함 수익률 기준)", step_days=STEP, paths_now=int(n_now or S.PATHS), paths_past=n_bt,
               vol_now=now["vol"], events=summarize(df, now))
    json.dump(out, open(os.path.join(S.OUT, "outlook.json"), "w"), ensure_ascii=False, indent=1, default=float)
    return out

if __name__ == "__main__":
    o = run()
    for k, v in o["events"].items():
        print(k, "now %.1f%% | base %.1f%% n=%d | mean pred %.1f%% | skill %s" % (v["p"] * 100, (v["base_rate"] or 0) * 100, v["n"], (v["mean_pred"] or 0) * 100, None if v["skill"] is None else round(v["skill"], 3)))
        for c in v["calibration"]: print("    ", c["bin"], "n", c["n"], "pred", c["pred"], "real", c["real"])
