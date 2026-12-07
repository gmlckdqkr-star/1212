
# engine.py — Monte Carlo engine: two-component Beta-t GJR vol (FHS) on the underlying -> ETF path (leverage, cost, intraday low/high)
#             + zigzag pivot tracker (first two pivots after as-of) + fixed-horizon extremes
import numpy as np, pandas as pd, time
# (gridlib/cgarch not needed for benchmark)

CHECKPOINTS = (5, 10, 21, 42, 63, 126, 189, 252, 378, 504, 756, 1008, 1260, 1764, 2520)

def initial_state(idx, etf, theta, force_down=True):
    """idx: pd.Series underlying TR index up to as-of (inclusive). etf: DataFrame with Close/Low/High aligned by date (price basis to report).
       returns dict describing zigzag state at as-of."""
    vals = idx.values; n = len(vals)
    piv, mode = gl.zigzag(vals, theta)
    i_prov = piv[-1][0]
    last_conf = piv[-2] if len(piv) >= 2 else None
    if mode == "down":
        peak_i = last_conf[0]; trough_i = i_prov; m = 0; forced = False
    else:
        if force_down and vals[-1] < vals[i_prov]*(1-1e-9):
            peak_i = i_prov; trough_i = peak_i + int(np.argmin(vals[peak_i:])); m = 0; forced = True
        else:
            trough_i = last_conf[0] if last_conf is not None else 0; peak_i = i_prov; m = 1; forced = False
    dates = idx.index
    e = etf.loc[:dates[-1]]
    st = dict(mode0=m, forced=forced, theta=theta, peak_date=dates[peak_i], trough_date=dates[trough_i], U_now=float(vals[-1]),
              U_peak=float(vals[peak_i]), U_trough=float(vals[trough_i]), asof=dates[-1])
    def off(d): return int(dates.get_loc(d) - (n-1))
    if m == 0:
        seg = e.loc[dates[peak_i]:]
        seg = seg.iloc[1:] if len(seg) > 1 else seg
        xi_d = seg["Low"].idxmin(); xi = float(seg["Low"].min())
        after = e.loc[xi_d:]
        if len(after) > 1: yi_d = after["High"].iloc[1:].idxmax(); yi = float(after["High"].iloc[1:].max())
        else: yi_d = xi_d; yi = float(e["Close"].loc[xi_d])
        if yi < float(e["Close"].loc[xi_d]): yi = float(e["Close"].loc[xi_d]); yi_d = xi_d
        xc_d = seg["Close"].idxmin(); xc = float(seg["Close"].min())
        afc = e["Close"].loc[xc_d:]
        yc_d = afc.idxmax(); yc = float(afc.max())
        st.update(X_i=xi, X_i_t=off(xi_d), Y_i=yi, Y_i_t=off(yi_d), X_c=xc, X_c_t=off(xc_d), Y_c=yc, Y_c_t=off(yc_d),
                  Uext=float(np.log(vals[trough_i]/vals[-1])), Uext_t=int(trough_i-(n-1)), Upeak=float(np.log(vals[peak_i]/vals[-1])),
                  X_i_date=xi_d, X_c_date=xc_d, Y_i_date=yi_d, Y_c_date=yc_d)
    else:
        seg = e.loc[dates[trough_i]:]
        xi_d = seg["High"].idxmax(); xi = float(seg["High"].max())
        after = e.loc[xi_d:]
        if len(after) > 1: yi_d = after["Low"].iloc[1:].idxmin(); yi = float(after["Low"].iloc[1:].min())
        else: yi_d = xi_d; yi = float(e["Close"].loc[xi_d])
        if yi > float(e["Close"].loc[xi_d]): yi = float(e["Close"].loc[xi_d]); yi_d = xi_d
        xc_d = seg["Close"].idxmax(); xc = float(seg["Close"].max())
        afc = e["Close"].loc[xc_d:]
        yc_d = afc.idxmin(); yc = float(afc.min())
        st.update(X_i=xi, X_i_t=off(xi_d), Y_i=yi, Y_i_t=off(yi_d), X_c=xc, X_c_t=off(xc_d), Y_c=yc, Y_c_t=off(yc_d),
                  Uext=float(np.log(vals[peak_i]/vals[-1])), Uext_t=int(peak_i-(n-1)), Upeak=float(np.log(vals[peak_i]/vals[-1])),
                  X_i_date=xi_d, X_c_date=xc_d, Y_i_date=yi_d, Y_c_date=yc_d)
    st["P0"] = float(e["Close"].iloc[-1])
    return st

def simulate(g, pool, st, lev_a, lev_b, div_yield, drift, n=100000, H=2520, seed=1, floor=0.05, sig_cap=0.20, quant_every=5, verbose=False):
    """g: vol model dict (cgarch fit); pool: FHS pool; st: initial_state dict; lev_a (daily), lev_b: ETF daily simple return = a + b*R_U - div_yield/252
       drift: dict(m_a, s_a, lr_var_ann, w_bust, mu_bust_log, bust_min, bust_max, p_arith)"""
    rng = np.random.default_rng(seed)
    omega, rho, phi, alpha, gamma, beta, nu = g["omega"], g["rho"], g["phi"], g["alpha"], g["gamma"], g["beta"], g["nu"]
    score = g.get("score", 1)
    sig2 = np.full(n, g["sig2_next"]); q = np.full(n, g["q_next"])
    logU = np.zeros(n); P = np.full(n, st["P0"])
    mu_a = drift["m_a"] + drift["s_a"]*rng.standard_normal(n)
    conv = rng.random(n) < drift.get("p_arith", 0.5)
    ub = rng.random(n)
    bust = ub < drift.get("w_bust", 0.0)
    boom = ub > 1.0 - drift.get("w_boom", 0.0)
    D = rng.integers(drift.get("bust_min", 250), drift.get("bust_max", 500)+1, n)
    mu_bust = drift.get("mu_bust_log", -0.5)/252.0
    mu_boom = drift.get("mu_boom_log", -drift.get("mu_bust_log", -0.5))/252.0
    has_branch = (drift.get("w_bust", 0.0) > 0) or (drift.get("w_boom", 0.0) > 0)
    lrv = drift["lr_var_ann"]
    dy = div_yield/252.0
    k = -np.log(1-st["theta"])
    # zigzag trackers
    mode = np.full(n, st["mode0"], dtype=np.int8); npiv = np.zeros(n, dtype=np.int8)
    Uext = np.full(n, st["Uext"]); Uext_t = np.full(n, st["Uext_t"], dtype=np.int32); Upeak = np.full(n, st["Upeak"])
    X_i = np.full(n, st["X_i"]); X_i_t = np.full(n, st["X_i_t"], dtype=np.int32); Y_i = np.full(n, st["Y_i"]); Y_i_t = np.full(n, st["Y_i_t"], dtype=np.int32)
    X_c = np.full(n, st["X_c"]); X_c_t = np.full(n, st["X_c_t"], dtype=np.int32); Y_c = np.full(n, st["Y_c"]); Y_c_t = np.full(n, st["Y_c_t"], dtype=np.int32)
    piv = dict(i=np.full((2,n), np.nan), i_t=np.zeros((2,n), dtype=np.int32), c=np.full((2,n), np.nan), c_t=np.zeros((2,n), dtype=np.int32),
               conf_t=np.full((2,n), -1, dtype=np.int32), U=np.full((2,n), np.nan), U_t=np.zeros((2,n), dtype=np.int32), P_conf=np.full((2,n), np.nan))
    # fixed-horizon trackers
    runmin = np.full(n, np.inf); runmax = np.full(n, -np.inf); runmin_t = np.zeros(n, dtype=np.int32); runmax_t = np.zeros(n, dtype=np.int32)
    cps = [c for c in CHECKPOINTS if c <= H]
    cp = dict(P=np.empty((len(cps), n), dtype=np.float32), mn=np.empty((len(cps), n), dtype=np.float32), mx=np.empty((len(cps), n), dtype=np.float32),
              mn_t=np.empty((len(cps), n), dtype=np.int32), mx_t=np.empty((len(cps), n), dtype=np.int32), U=np.empty((len(cps), n), dtype=np.float32))
    qs = np.array([1, 5, 10, 25, 50, 75, 90, 95, 99])
    q_t = []; q_P = []; q_U = []; q_vol = []
    ar = np.arange(n)
    t0 = time.time()
    for t in range(1, H+1):
        j = rng.integers(0, pool["n"], n)
        z = pool["z"][j]; elo = pool["e_lo"][j]; ehi = pool["e_hi"][j]
        sig = np.sqrt(sig2)
        mu_log = np.where(conv, mu_a - 0.5*sig2*252.0, mu_a - 0.5*lrv)/252.0
        if has_branch and t <= 500:
            inb = (t <= D)
            mu_log = np.where(bust & inb, mu_bust, np.where(boom & inb, mu_boom, mu_log))
        eps = sig*z
        r = mu_log + eps
        l = r - sig*elo; h = r + sig*ehi
        gc = np.maximum(1.0 + lev_a + lev_b*np.expm1(r) - dy, floor)
        glo = np.maximum(1.0 + lev_a + lev_b*np.expm1(l), floor*0.8)
        ghi = np.maximum(1.0 + lev_a + lev_b*np.expm1(h), gc)
        glo = np.minimum(glo, gc)
        Plow = P*glo; Phigh = P*ghi; P = P*gc
        logU += r
        # vol update
        if score == 1:
            z2 = z*z; u = (nu+1.0)*z2/((nu-2.0)+z2)*sig2
        else:
            u = eps*eps
        qn = omega + rho*q + phi*(u - sig2)
        qn = np.maximum(qn, 1e-10)
        sn = qn + alpha*(u - q) + gamma*((eps < 0)*u - 0.5*q) + beta*(sig2 - q)
        sn = np.clip(sn, 0.05*qn, sig_cap**2)
        q = qn; sig2 = sn
        # ---- fixed horizon extremes
        m = Plow < runmin; runmin[m] = Plow[m]; runmin_t[m] = t
        m = Phigh > runmax; runmax[m] = Phigh[m]; runmax_t[m] = t
        # ---- zigzag trackers
        act = npiv < 2
        m0 = act & (mode == 0); m1 = act & (mode == 1)
        # intraday basis
        new0 = m0 & (Plow < X_i); new1 = m1 & (Phigh > X_i)
        upd0 = m0 & ~new0 & (Phigh > Y_i); upd1 = m1 & ~new1 & (Plow < Y_i)
        X_i[new0] = Plow[new0]; X_i[new1] = Phigh[new1]
        nn = new0 | new1; X_i_t[nn] = t; Y_i[nn] = P[nn]; Y_i_t[nn] = t
        Y_i[upd0] = Phigh[upd0]; Y_i[upd1] = Plow[upd1]; uu = upd0 | upd1; Y_i_t[uu] = t
        # close basis
        newc0 = m0 & (P < X_c); newc1 = m1 & (P > X_c)
        updc0 = m0 & ~newc0 & (P > Y_c); updc1 = m1 & ~newc1 & (P < Y_c)
        nc = newc0 | newc1; X_c[nc] = P[nc]; X_c_t[nc] = t; Y_c[nc] = P[nc]; Y_c_t[nc] = t
        uc = updc0 | updc1; Y_c[uc] = P[uc]; Y_c_t[uc] = t
        # underlying extremes
        nU0 = m0 & (logU < Uext); nU1 = m1 & (logU > Uext)
        nU = nU0 | nU1; Uext[nU] = logU[nU]; Uext_t[nU] = t
        conf0 = m0 & ~nU0 & (logU >= np.minimum(Uext + k, Upeak))
        conf1 = m1 & ~nU1 & (logU <= Uext - k)
        cf = conf0 | conf1
        if cf.any():
            ii = np.where(cf)[0]; kk = npiv[ii]
            piv["i"][kk, ii] = X_i[ii]; piv["i_t"][kk, ii] = X_i_t[ii]; piv["c"][kk, ii] = X_c[ii]; piv["c_t"][kk, ii] = X_c_t[ii]
            piv["conf_t"][kk, ii] = t; piv["U"][kk, ii] = Uext[ii]; piv["U_t"][kk, ii] = Uext_t[ii]; piv["P_conf"][kk, ii] = P[ii]
            # switch
            i1 = np.where(conf1)[0]; Upeak[i1] = Uext[i1]
            mode[ii] = 1 - mode[ii]
            Uext[ii] = logU[ii]; Uext_t[ii] = t
            X_i[ii] = Y_i[ii]; X_i_t[ii] = Y_i_t[ii]; X_c[ii] = Y_c[ii]; X_c_t[ii] = Y_c_t[ii]
            Y_i[ii] = P[ii]; Y_i_t[ii] = t; Y_c[ii] = P[ii]; Y_c_t[ii] = t
            npiv[ii] += 1
        if t in cps:
            ci = cps.index(t)
            cp["P"][ci] = P; cp["mn"][ci] = runmin; cp["mx"][ci] = runmax; cp["mn_t"][ci] = runmin_t; cp["mx_t"][ci] = runmax_t; cp["U"][ci] = logU
        if t % quant_every == 0 or t == 1:
            q_t.append(t); q_P.append(np.percentile(P, qs)); q_U.append(np.percentile(logU, qs)); q_vol.append(np.percentile(np.sqrt(sig2*252), [10, 50, 90]))
        if verbose and t % 500 == 0: print("   t=%d  %.1fs" % (t, time.time()-t0), flush=True)
    # censored pivots
    cens = np.where(npiv < 2)[0]
    if len(cens) > 0:
        kk = npiv[cens]
        piv["i"][kk, cens] = X_i[cens]; piv["i_t"][kk, cens] = X_i_t[cens]; piv["c"][kk, cens] = X_c[cens]; piv["c_t"][kk, cens] = X_c_t[cens]
        piv["U"][kk, cens] = Uext[cens]; piv["U_t"][kk, cens] = Uext_t[cens]
    out = dict(piv=piv, npiv=npiv, cp=cp, cps=cps, q_t=np.array(q_t), q_P=np.array(q_P), q_U=np.array(q_U), q_vol=np.array(q_vol), qs=qs,
               bust=bust, boom=boom, conv=conv, mu_a=mu_a, P_end=P, logU_end=logU, mode0=st["mode0"], H=H, n=n)
    return out
