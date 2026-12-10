"""6번(SOXL 대단위급 판단값) 사건 모으기. 계획: docs/big_rule_plan.md.

    python tools/exp2/big_events.py <계열 이름> <출력 폴더> [프로세스 수]

3배 합성(synth_lev) 장중 가격의 대사이클(하락 80%·상승 5배) 지그재그에서
 (가) 대약세장 안 첫 1.5배 반등 사건과 경로모형 '이미 형성' 확률, 실제 결과
 (나) 확정된 상승 다리(대바닥 → 대고점) 배수·기간
을 저장한다."""
import os, sys, time
import multiprocessing as mp
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C
D = 0.80; UP = 1 / (1 - D); BOUNCE = 1.5; MIN_HIST = 900; NPATH = 20000

def series(fam):
    C.setup()
    from gridlab.core import gridlib as gl, backtest as bt
    U = gl.build_underlyings()[fam]
    e = bt.synth_lev(U, gl.rf_series(), L=3.0)
    return U, e

def scan(e):
    """대사이클 지그재그를 앞으로 걸으며 사건을 찾는다. 반환: (사건 목록, 확정 극점 목록)."""
    from gridlab.core import big_generic as bg
    lo, hi, cl = e["Low"].values, e["High"].values, e["Close"].values
    piv = bg.zigzag(lo, hi, UP, D)
    conf = [p for p in piv if not p[1].endswith("?")]
    ev = []; mode = None; mn = lo[0]; mn_i = 0; mx = hi[0]; mx_i = 0; fired = False; top_i = None
    for i in range(len(lo)):
        if mode is None:
            if hi[i] > mx: mx, mx_i = hi[i], i
            if lo[i] < mn: mn, mn_i = lo[i], i
            if lo[i] <= (1 - D) * mx and mx_i < i: mode = "down"; top_i = mx_i; mn, mn_i = lo[i], i; fired = False
            elif hi[i] >= UP * mn and mn_i < i: mode = "up"; mx, mx_i = hi[i], i
        elif mode == "down":
            if lo[i] < mn: mn, mn_i = lo[i], i; fired = False
            elif hi[i] >= UP * mn: mode = "up"; mx, mx_i = hi[i], i; continue
            if not fired and cl[i] >= BOUNCE * mn and i > mn_i:
                fired = True; ev.append(dict(i=i, low_i=mn_i, low=mn, top_i=top_i, top=float(hi[top_i])))
        else:
            if hi[i] > mx: mx, mx_i = hi[i], i
            elif lo[i] <= (1 - D) * mx: mode = "down"; top_i = mx_i; mn, mn_i = lo[i], i; fired = False
    bottoms = {p[0] for p in conf if p[1] == "bottom"}
    last = piv[-1]
    for x in ev:
        # 결과: 그 저점이 확정 대바닥인가. 아직 하락 국면이 안 끝났으면(마지막 진행 중 극점이 그 저점 이후 'bottom?') 미확정
        if x["low_i"] in bottoms: x["held"] = True
        elif last[1] == "bottom?" and last[0] >= x["low_i"] and not any(b > x["low_i"] for b in bottoms): x["held"] = None
        else: x["held"] = False
    legs = []
    for a, b in zip(conf[:-1], conf[1:]):
        if a[1] == "bottom" and b[1] == "top": legs.append(dict(bottom_i=a[0], top_i=b[0], mult=float(b[2] / a[2]), days=int(b[0] - a[0])))
    return ev, legs

def model(args):
    fam, i = args
    info = C.setup()[fam]
    from gridlab.core import gridlib as gl, cgarch as cg, config as cf, big_generic as bg
    U, e = series(fam)
    Ud = U.iloc[:i + 1]
    g = cg.fit_cgarch(Ud["logr"], variant="beta-t", rho_max=0.9975); pool = gl.build_pool(Ud, g)
    st0 = bg.history(e.iloc[:i + 1], D)[0]
    dr = cf.drift_spec(fam, asof=U.index[i], w_bust=0.15, mu_bust=info["bust"], w_boom=0.15, p_arith=0.5)
    sp = dict(g=g, pool=pool, st=dict(P0=float(e["Close"].iloc[i])), a=float(e["a"].iloc[i]), b=3.0, dy=0.0, drift=dr)
    sim = bg.simulate(sp, [st0], n=NPATH, seed=101 + i % 1000)
    return float((sim["pv_t"][0, 0] <= 0).mean()), int(st0["phase"])

if __name__ == "__main__":
    fam, outdir = sys.argv[1], sys.argv[2]; k = int(sys.argv[3]) if len(sys.argv) > 3 else 4
    os.makedirs(outdir, exist_ok=True); t = time.time()
    U, e = series(fam)
    ev, legs = scan(e)
    dates = e.index
    use = [x for x in ev if x["i"] >= MIN_HIST]
    with mp.get_context("fork").Pool(k) as pool:
        res = pool.map(model, [(fam, x["i"]) for x in use])
    rows = []
    for x, (p, ph) in zip(use, res):
        rows.append(dict(fam=fam, t0=str(dates[x["i"]].date()), low_date=str(dates[x["low_i"]].date()), top_date=str(dates[x["top_i"]].date()),
                         drop=round(1 - x["low"] / x["top"], 3), p_hold=p, phase0=ph, held=x["held"]))
    pd.DataFrame(rows).to_csv(os.path.join(outdir, f"big_{fam}.csv"), index=False)
    pd.DataFrame([dict(fam=fam, bottom_date=str(dates[l["bottom_i"]].date()), top_date=str(dates[l["top_i"]].date()), mult=l["mult"], days=l["days"]) for l in legs]).to_csv(
        os.path.join(outdir, f"legs_{fam}.csv"), index=False)
    print(fam, "events", len(ev), "used", len(use), "legs", len(legs), "%.0fs" % (time.time() - t))
