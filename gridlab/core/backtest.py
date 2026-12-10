
# backtest.py — run the exact M1 pipeline as of past analog moments and compare with realized outcomes
import sys, time, pickle
from .. import settings as S
import numpy as np, pandas as pd
from . import gridlib as gl, cgarch as cg, engine as en, config as cf, cycles as cy

def synth_lev(Udf, rf, L=3.0, er=0.0095, spread=gl.LEV_SPREAD):
    r = Udf["r"]; rfa = rf.reindex(Udf.index).ffill().bfill()
    a = -(er + (L-1)*(rfa + spread))/252.0
    gc = np.maximum(1 + a + L*r, 0.05)
    close = gc.cumprod()
    pc = close.shift(1).fillna(1.0)
    lo = Udf["lo"].where(Udf["valid"], np.minimum(Udf["logr"], 0)*1.0)
    hi = Udf["hi"].where(Udf["valid"], np.maximum(Udf["logr"], 0)*1.0)
    low = pc*np.maximum(1 + a + L*np.expm1(lo), 0.04)
    high = pc*np.maximum(1 + a + L*np.expm1(hi), 0.05)
    low = np.minimum(low, close); high = np.maximum(high, close)
    return pd.DataFrame({"Close": close, "Low": low, "High": high, "a": a})

def instances(idx, theta, x0):
    vals = idx.values; n = len(vals)
    piv, mode = gl.zigzag(vals, theta)
    k = -np.log(1-theta); rows = []
    for j in range(len(piv)-1):
        (i0, t0, c0), (i1, t1, c1) = piv[j], piv[j+1]
        if t0 != "peak": continue
        end = c1 if c1 is not None else n-1
        peak = vals[i0]; L = peak; L_i = i0; fired = False
        for i in range(i0+1, end+1):
            v = vals[i]
            if v < L: L = v; L_i = i; fired = False
            elif (1 - L/peak) >= theta and not fired and np.log(v/L)/k >= x0:
                fired = True
                rows.append(dict(peak_i=i0, low_i=L_i, t0_i=i, depth=1-L/peak, x=np.log(v/L)/k, held=(L_i == i1 and c1 is not None), leg_complete=c1 is not None))
    return pd.DataFrame(rows)

def realized_pivots(st, logr, close, low, high, theta):
    """replicate tracker on realized future arrays (close/low/high = ETF prices for t=1..)"""
    k = -np.log(1-theta)
    mode = st["mode0"]; npiv = 0
    Uext = st["Uext"]; Uext_t = st["Uext_t"]; Upeak = st["Upeak"]
    X_i, X_i_t, Y_i, Y_i_t = st["X_i"], st["X_i_t"], st["Y_i"], st["Y_i_t"]
    X_c, X_c_t, Y_c, Y_c_t = st["X_c"], st["X_c_t"], st["Y_c"], st["Y_c_t"]
    logU = 0.0; res = []
    for t in range(1, len(logr)+1):
        logU += logr[t-1]; P = close[t-1]; Pl = low[t-1]; Ph = high[t-1]
        if mode == 0:
            if Pl < X_i: X_i, X_i_t, Y_i, Y_i_t = Pl, t, P, t
            elif Ph > Y_i: Y_i, Y_i_t = Ph, t
            if P < X_c: X_c, X_c_t, Y_c, Y_c_t = P, t, P, t
            elif P > Y_c: Y_c, Y_c_t = P, t
            if logU < Uext: Uext, Uext_t = logU, t
            elif logU >= min(Uext + k, Upeak):
                res.append(dict(i=X_i, i_t=X_i_t, c=X_c, c_t=X_c_t, conf_t=t, U=Uext, U_t=Uext_t))
                mode = 1; Uext, Uext_t = logU, t; X_i, X_i_t, X_c, X_c_t = Y_i, Y_i_t, Y_c, Y_c_t; Y_i, Y_i_t, Y_c, Y_c_t = P, t, P, t; npiv += 1
        else:
            if Ph > X_i: X_i, X_i_t, Y_i, Y_i_t = Ph, t, P, t
            elif Pl < Y_i: Y_i, Y_i_t = Pl, t
            if P > X_c: X_c, X_c_t, Y_c, Y_c_t = P, t, P, t
            elif P < Y_c: Y_c, Y_c_t = P, t
            if logU > Uext: Uext, Uext_t = logU, t
            elif logU <= Uext - k:
                res.append(dict(i=X_i, i_t=X_i_t, c=X_c, c_t=X_c_t, conf_t=t, U=Uext, U_t=Uext_t))
                Upeak = Uext; mode = 0; Uext, Uext_t = logU, t; X_i, X_i_t, X_c, X_c_t = Y_i, Y_i_t, Y_c, Y_c_t; Y_i, Y_i_t, Y_c, Y_c_t = P, t, P, t; npiv += 1
        if npiv == 2: break
    while len(res) < 2:
        res.append(dict(i=X_i if len(res) == npiv else np.nan, i_t=X_i_t, c=X_c, c_t=X_c_t, conf_t=-1, U=Uext, U_t=Uext_t))
    return res

def pit(sim, real, rng):
    lo = (sim < real).mean(); hi = (sim <= real).mean()
    return lo + (hi - lo)*rng.random()

def run_instances(Uname, theta, x0, bust, n=20000, H=2520, min_hist=900, L=3.0, part=None, nparts=1, w_bust=cf.W_BUST, p_arith=0.5, w_boom=0.0, levs=("L3", "L1")):
    U = gl.build_underlyings()[Uname]; rf = gl.rf_series()
    idx = U["idx"]; dates = idx.index
    S = synth_lev(U, rf, L=L)
    inst = instances(idx, theta, x0)
    inst = inst[(inst["t0_i"] >= min_hist)].reset_index(drop=True)
    rows = []; rng = np.random.default_rng(123); ARR = []
    for q, r in inst.iterrows():
        if part is not None and (q % nparts) != part: continue
        i = int(r["t0_i"]); t0 = dates[i]
        fut = len(idx) - 1 - i
        t_start = time.time()
        Ud = U.iloc[:i+1]
        g = cg.fit_cgarch(Ud["logr"], variant="beta-t", rho_max=0.9975)
        pool = gl.build_pool(Ud, g)
        for lev_b, etf, a0, tagL in [c for c in ((L, S, float(S["a"].iloc[i]), "L3"), (1.0, None, 0.0, "L1")) if c[3] in levs]:   # 나라·업종은 1배(L1)만
            if etf is None:
                e = pd.DataFrame({"Close": idx, "Low": idx*np.exp(U["lo"].where(U["valid"], np.minimum(U["logr"],0)) - U["logr"]), "High": idx*np.exp(U["hi"].where(U["valid"], np.maximum(U["logr"],0)) - U["logr"])})
            else: e = etf
            st = en.initial_state(idx.iloc[:i+1], e.iloc[:i+1], theta)
            dr = cf.drift_spec(Uname, asof=t0, w_bust=w_bust, mu_bust=bust, w_boom=w_boom, p_arith=p_arith)
            out = en.simulate(g, pool, st, a0, lev_b, 0.0, dr, n=n, H=H, seed=1000+q)
            piv = out["piv"]; P0 = st["P0"]
            # realized
            lr = U["logr"].values[i+1:i+1+H]; cl = e["Close"].values[i+1:i+1+H]; lo = e["Low"].values[i+1:i+1+H]; hi = e["High"].values[i+1:i+1+H]
            rp = realized_pivots(st, lr, cl, lo, hi, theta)
            __RP_READY__ = True
            sub = np.arange(0, n, max(1, n//8000))
            try:
                legs = cy.cycle_table(idx.iloc[:i+1], e.iloc[:i+1].assign(synthetic=False), theta)
                legs = legs[legs.get("peak_confirmed", pd.Series(False, index=legs.index)) == True] if "peak_confirmed" in legs else legs.iloc[0:0]
                leg_mult = legs["etf_mult"].values.astype(float) if len(legs) else np.array([]); leg_days = legs["etf_bull_days"].values.astype(float) if len(legs) else np.array([])
                prev_top = float(cy.cycle_table(idx.iloc[:i+1], e.iloc[:i+1].assign(synthetic=False), theta)["etf_prev_top"].iloc[-1])
            except Exception as ex:
                leg_mult = np.array([]); leg_days = np.array([]); prev_top = np.nan
            ARR.append(dict(U=Uname, lev=tagL, t0=t0, P0=P0 if False else st["P0"], prev_low=st["X_i"], prev_low_t=st["X_i_t"], prev_top=prev_top,
                            sb=(piv["i"][0][sub]/st["P0"]).astype(np.float32), sbt=piv["i_t"][0][sub].astype(np.int32),
                            stp=(piv["i"][1][sub]/st["P0"]).astype(np.float32), stt=piv["i_t"][1][sub].astype(np.int32), stc=(piv["conf_t"][1][sub] > 0),
                            rb=rp[0]["i"]/st["P0"], rbt=rp[0]["i_t"], rbconf=rp[0]["conf_t"] > 0, rt=rp[1]["i"]/st["P0"], rtt=rp[1]["i_t"], rtconf=rp[1]["conf_t"] > 0,
                            leg_mult=leg_mult, leg_days=leg_days))
            rec = dict(U=Uname, lev=tagL, t0=t0.date(), depth=round(r["depth"]*100,1), x=round(r["x"],2), fut_days=fut, vol_now=round(np.sqrt(g["sig2_next"]*252)*100,1), q_now=round(np.sqrt(g["q_next"]*252)*100,1),
                       p_hold_U=float((piv["U_t"][0] <= 0).mean()), p_hold_i=float((piv["i_t"][0] <= 0).mean()), p_hold_c=float((piv["c_t"][0] <= 0).mean()),
                       r_hold_U=bool(rp[0]["U_t"] <= 0), r_hold_i=bool(rp[0]["i_t"] <= 0), r_hold_c=bool(rp[0]["c_t"] <= 0), r_bot_conf=rp[0]["conf_t"] > 0, r_top_conf=rp[1]["conf_t"] > 0)
            # bottom price (intraday) relative to P0
            sb = piv["i"][0]/P0; rb = rp[0]["i"]/P0
            rec.update(r_bot=round(rb,4), s_bot_q10=float(np.quantile(sb,0.1)), s_bot_q50=float(np.quantile(sb,0.5)), s_bot_q90=float(np.quantile(sb,0.9)), pit_bot=pit(sb, rb, rng) if rp[0]["conf_t"] > 0 else np.nan)
            # conditional on new low
            nl = piv["i_t"][0] > 0
            if rp[0]["i_t"] > 0 and nl.sum() > 100 and rp[0]["conf_t"] > 0:
                rec["pit_bot_newlow"] = pit(sb[nl], rb, rng); rec["pit_bott_newlow"] = pit(piv["i_t"][0][nl].astype(float), float(rp[0]["i_t"]), rng)
                rec["r_bot_t"] = rp[0]["i_t"]; rec["s_bott_q50"] = float(np.median(piv["i_t"][0][nl]))
            # top
            c2 = piv["conf_t"][1] > 0
            if rp[1]["conf_t"] > 0:
                stp = piv["i"][1][c2]/P0; rt = rp[1]["i"]/P0
                rec.update(r_top=round(rt,3), s_top_q10=float(np.quantile(stp,0.1)), s_top_q50=float(np.quantile(stp,0.5)), s_top_q90=float(np.quantile(stp,0.9)), pit_top=pit(stp, rt, rng),
                           r_top_t=rp[1]["i_t"], s_topt_q10=float(np.quantile(piv["i_t"][1][c2],0.1)), s_topt_q50=float(np.quantile(piv["i_t"][1][c2],0.5)), s_topt_q90=float(np.quantile(piv["i_t"][1][c2],0.9)),
                           pit_topt=pit(piv["i_t"][1][c2].astype(float), float(rp[1]["i_t"]), rng),
                           r_mult=round(rp[1]["i"]/rp[0]["i"],2), s_mult_q50=float(np.median(piv["i"][1][c2]/piv["i"][0][c2])), pit_mult=pit(piv["i"][1][c2]/piv["i"][0][c2], rp[1]["i"]/rp[0]["i"], rng))
            # horizon returns
            for h in (63, 126, 252, 504, 756):
                if h in out["cps"] and i+h < len(idx):
                    ci = out["cps"].index(h)
                    rr = e["Close"].values[i+h]/P0
                    rec["pit_P%d" % h] = pit(out["cp"]["P"][ci]/P0, rr, rng); rec["r_P%d" % h] = round(rr,3); rec["s_P%d_q50" % h] = float(np.median(out["cp"]["P"][ci]/P0))
                    rmn = e["Low"].values[i+1:i+h+1].min()/P0; rmx = e["High"].values[i+1:i+h+1].max()/P0
                    rec["pit_mn%d" % h] = pit(out["cp"]["mn"][ci]/P0, rmn, rng); rec["pit_mx%d" % h] = pit(out["cp"]["mx"][ci]/P0, rmx, rng)
            rows.append(rec)
        print("%s %s done in %.1fs (inst %d/%d)" % (Uname, t0.date(), time.time()-t_start, q+1, len(inst)), flush=True)
    return pd.DataFrame(rows), ARR

if __name__ == "__main__":
    Uname = sys.argv[1]; theta = float(sys.argv[2]); x0 = float(sys.argv[3]); bust = float(sys.argv[4]); part = int(sys.argv[5]); nparts = int(sys.argv[6])
    tag = sys.argv[7] if len(sys.argv) > 7 else ""
    w_bust = float(sys.argv[8]) if len(sys.argv) > 8 else cf.W_BUST
    p_arith = float(sys.argv[9]) if len(sys.argv) > 9 else 0.5
    w_boom = float(sys.argv[10]) if len(sys.argv) > 10 else 0.0
    levs = tuple(sys.argv[11].split(",")) if len(sys.argv) > 11 else ("L3", "L1")
    df, ARR = run_instances(Uname, theta, x0, bust, part=part, nparts=nparts, w_bust=w_bust, p_arith=p_arith, w_boom=w_boom, levs=levs)
    df.to_csv(f"{S.OUT}/bt_{Uname}{tag}_part{part}.csv", index=False)
    pickle.dump(ARR, open(f"{S.OUT}/btarr_{Uname}{tag}_part{part}.pkl", "wb"), protocol=4)
    print("saved", len(df))
