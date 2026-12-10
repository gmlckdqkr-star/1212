
# engine_big.py — big-frame (대사이클) Monte Carlo for a leveraged ETF: major bottom / major top defined on the ETF's own intraday price
#   major bottom = running low from which the ETF subsequently rises >= up_mult (x5) before undercutting it
#   major top    = running high after that bottom from which the ETF subsequently falls >= down_thr (80%)
import numpy as np, pandas as pd, time
from . import engine as en

def simulate_big(g, pool, P0, lev_a, lev_b, div_yield, drift, init, n=200000, H=2520, seed=101, floor=0.05, sig_cap=0.20, up_mult=5.0, down_thr=0.80, extra_mult=(4.0, 6.67), extra_down=(0.75, 0.85)):
    """init: dict(bmin, bmin_t, U_trough (log U min close since peak rel. now), U_trough_t, U_peak (log rel. now), run_high (max high since bmin), run_high_t)"""
    rng = np.random.default_rng(seed)
    omega, rho, phi, alpha, gamma, beta, nu = g["omega"], g["rho"], g["phi"], g["alpha"], g["gamma"], g["beta"], g["nu"]
    sig2 = np.full(n, g["sig2_next"]); q = np.full(n, g["q_next"])
    logU = np.zeros(n); P = np.full(n, P0)
    mu_a = drift["m_a"] + drift["s_a"]*rng.standard_normal(n)
    conv = rng.random(n) < drift.get("p_arith", 0.5)
    ub = rng.random(n); bust = ub < drift.get("w_bust", 0.0); boom = ub > 1.0 - drift.get("w_boom", 0.0)
    D = rng.integers(drift.get("bust_min", 250), drift.get("bust_max", 500)+1, n)
    mu_bust = drift.get("mu_bust_log", -0.5)/252.0; mu_boom = drift.get("mu_boom_log", 0.5)/252.0
    lrv = drift["lr_var_ann"]; dy = div_yield/252.0
    # big-frame trackers (primary thresholds) + alternates for sensitivity
    cfgs = [(up_mult, down_thr)] + [(m, d) for m, d in zip(extra_mult, extra_down)]
    K = len(cfgs)
    phase = np.zeros((K, n), dtype=np.int8)
    bmin = np.full((K, n), init["bmin"]); bmin_t = np.full((K, n), init["bmin_t"], dtype=np.int32); bU = np.full((K, n), init.get("U_at_bmin", init["U_trough"]))
    bconf_t = np.full((K, n), -1, dtype=np.int32)
    tmax = np.full((K, n), init["run_high"]); tmax_t = np.full((K, n), init["run_high_t"], dtype=np.int32); tU = np.zeros((K, n)); tconf_t = np.full((K, n), -1, dtype=np.int32)
    # underlying trackers
    Umin = np.full(n, init["U_trough"]); Umin_t = np.full(n, init["U_trough_t"], dtype=np.int32)            # running min of U close since the 2026 peak (until primary bottom confirmed)
    Umin_bear = np.full(n, np.nan); Umin_bear_t = np.zeros(n, dtype=np.int32)
    Umax_after = np.full(n, -np.inf); Umax_after_t = np.zeros(n, dtype=np.int32)                             # running max of U after primary bottom confirmation until top confirmation
    premax = np.full(n, init["run_high"])                                                                    # highest intraday high reached BEFORE the first undercut of the initial low (trigger table)
    # fixed windows
    cps = [c for c in en.CHECKPOINTS if c <= H]
    cp = dict(P=np.empty((len(cps), n), dtype=np.float32), mn=np.empty((len(cps), n), dtype=np.float32), mx=np.empty((len(cps), n), dtype=np.float32), U=np.empty((len(cps), n), dtype=np.float32),
              Umn=np.empty((len(cps), n), dtype=np.float32), mn_t=np.empty((len(cps), n), dtype=np.int32), mx_t=np.empty((len(cps), n), dtype=np.int32))
    runmin = np.full(n, np.inf); runmax = np.full(n, -np.inf); runmin_t = np.zeros(n, dtype=np.int32); runmax_t = np.zeros(n, dtype=np.int32); runUmin = np.full(n, np.inf)
    vol_acc = np.zeros(n); vol_at = {}
    for t in range(1, H+1):
        j = rng.integers(0, pool["n"], n)
        z = pool["z"][j]; elo = pool["e_lo"][j]; ehi = pool["e_hi"][j]
        sig = np.sqrt(sig2)
        mu_log = np.where(conv, mu_a - 0.5*sig2*252.0, mu_a - 0.5*lrv)/252.0
        if t <= 500:
            inb = (t <= D); mu_log = np.where(bust & inb, mu_bust, np.where(boom & inb, mu_boom, mu_log))
        eps = sig*z; r = mu_log + eps
        l = r - sig*elo; h = r + sig*ehi
        gc = np.maximum(1.0 + lev_a + lev_b*np.expm1(r) - dy, floor)
        glo = np.minimum(np.maximum(1.0 + lev_a + lev_b*np.expm1(l), floor*0.8), gc); ghi = np.maximum(1.0 + lev_a + lev_b*np.expm1(h), gc)
        Plow = P*glo; Phigh = P*ghi; P = P*gc; logU += r
        z2 = z*z; u = (nu+1.0)*z2/((nu-2.0)+z2)*sig2
        qn = np.maximum(omega + rho*q + phi*(u - sig2), 1e-10)
        sn = np.clip(qn + alpha*(u - q) + gamma*((eps < 0)*u - 0.5*q) + beta*(sig2 - q), 0.05*qn, sig_cap**2)
        q = qn; sig2 = sn; vol_acc += r*r
        m = Plow < runmin; runmin[m] = Plow[m]; runmin_t[m] = t
        m = Phigh > runmax; runmax[m] = Phigh[m]; runmax_t[m] = t
        np.minimum(runUmin, logU, out=runUmin)
        for k, (um, dth) in enumerate(cfgs):
            p0 = phase[k] == 0; p1 = phase[k] == 1
            nl = p0 & (Plow < bmin[k])
            if k == 0:
                alive = p0 & (bmin_t[0] <= 0) & ~nl
                if alive.any(): premax[alive] = np.maximum(premax[alive], Phigh[alive])
            if nl.any(): bmin[k][nl] = Plow[nl]; bmin_t[k][nl] = t; bU[k][nl] = logU[nl]
            cf = p0 & ~nl & (Phigh >= um*bmin[k])
            if cf.any():
                bconf_t[k][cf] = t; phase[k][cf] = 1; tmax[k][cf] = Phigh[cf]; tmax_t[k][cf] = t; tU[k][cf] = logU[cf]
            nh = p1 & ~cf & (Phigh > tmax[k])
            if nh.any(): tmax[k][nh] = Phigh[nh]; tmax_t[k][nh] = t; tU[k][nh] = logU[nh]
            tc = p1 & ~cf & ~nh & (Plow <= (1.0-dth)*tmax[k])
            if tc.any(): tconf_t[k][tc] = t; phase[k][tc] = 2
            if k == 0:
                # underlying min during the bear (until primary bottom confirmed) and max afterwards
                a0 = (phase[0] == 0) | cf
                mU = a0 & (logU < Umin); Umin[mU] = logU[mU]; Umin_t[mU] = t
                if cf.any(): Umin_bear[cf] = Umin[cf]; Umin_bear_t[cf] = Umin_t[cf]
                a1 = (phase[0] == 1) | tc
                mM = a1 & (logU > Umax_after); Umax_after[mM] = logU[mM]; Umax_after_t[mM] = t
        if t in cps:
            ci = cps.index(t)
            cp["P"][ci] = P; cp["mn"][ci] = runmin; cp["mx"][ci] = runmax; cp["U"][ci] = logU; cp["Umn"][ci] = runUmin; cp["mn_t"][ci] = runmin_t; cp["mx_t"][ci] = runmax_t
            vol_at[t] = np.sqrt(vol_acc/t*252).astype(np.float32)
    un = np.isnan(Umin_bear); Umin_bear[un] = Umin[un]; Umin_bear_t[un] = Umin_t[un]
    return dict(cfgs=cfgs, phase=phase, bmin=bmin, bmin_t=bmin_t, bU=bU, bconf_t=bconf_t, tmax=tmax, tmax_t=tmax_t, tU=tU, tconf_t=tconf_t,
                Umin_bear=Umin_bear, Umin_bear_t=Umin_bear_t, Umax_after=Umax_after, Umax_after_t=Umax_after_t, premax=premax, cp=cp, cps=cps, vol_at=vol_at,
                bust=bust, boom=boom, conv=conv, mu_a=mu_a, n=n, H=H, P0=P0)
