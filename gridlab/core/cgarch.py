
# cgarch.py — two-component (Engle-Lee) GJR volatility models with Student-t innovations, numba-accelerated.
#   variant "garch": classic squared-shock news;  variant "beta-t": score-driven (Harvey Beta-t-GARCH) bounded news
import numpy as np, pandas as pd
from numba import njit
from scipy.optimize import minimize
from scipy.special import gammaln

@njit(cache=True)
def _filter(eps, omega, rho, phi, alpha, gamma, beta, v0, nu, score):
    n = eps.shape[0]
    sig2 = np.empty(n); q = np.empty(n)
    q_prev = v0; s_prev = v0; u_prev = v0; neg_prev = 0.5
    for t in range(n):
        qt = omega + rho*q_prev + phi*(u_prev - s_prev)
        if qt < 1e-12: qt = 1e-12
        st = qt + alpha*(u_prev - q_prev) + gamma*(neg_prev*u_prev - 0.5*q_prev) + beta*(s_prev - q_prev)
        if st < 0.05*qt: st = 0.05*qt
        sig2[t] = st; q[t] = qt
        e2 = eps[t]*eps[t]
        if score == 1:
            u = (nu + 1.0)*e2/((nu - 2.0)*st + e2)*st
        else:
            u = e2
        q_prev = qt; s_prev = st; u_prev = u; neg_prev = 1.0 if eps[t] < 0 else 0.0
    return sig2, q

@njit(cache=True)
def _nll_core(eps, omega, rho, phi, alpha, gamma, beta, v0, nu, c0, score):
    sig2, q = _filter(eps, omega, rho, phi, alpha, gamma, beta, v0, nu, score)
    n = eps.shape[0]; ll = 0.0
    for t in range(n):
        ll += c0 - 0.5*np.log(sig2[t]) - 0.5*(nu+1.0)*np.log(1.0 + eps[t]*eps[t]/(sig2[t]*(nu-2.0)))
    return -ll

def _unpack(x, v0, lrv_fixed):
    if lrv_fixed is None:
        mu, lrv, rho, phi, alpha, gamma, beta, nu = x
    else:
        mu, rho, phi, alpha, gamma, beta, nu = x; lrv = lrv_fixed
    omega = lrv*v0*(1-rho)
    return mu, omega, rho, phi, alpha, gamma, beta, nu

def _nll(x, r, v0, score, lrv_fixed, lo, hi):
    if np.any(x < lo) or np.any(x > hi): return 1e12
    mu, omega, rho, phi, alpha, gamma, beta, nu = _unpack(x, v0, lrv_fixed)
    kappa = alpha + gamma/2 + beta
    if kappa >= rho - 1e-4 or kappa < 0 or (alpha + gamma) < 0: return 1e12
    c0 = gammaln((nu+1)/2) - gammaln(nu/2) - 0.5*np.log(np.pi*(nu-2))
    val = _nll_core(r - mu, omega, rho, phi, alpha, gamma, beta, v0, nu, c0, score)
    if not np.isfinite(val): return 1e12
    return val

def fit_cgarch(logr, variant="beta-t", rho_max=0.99995, lrv_fixed=None):
    """logr: pd.Series daily log returns (decimal). lrv_fixed: None (free long-run variance) or multiple of sample variance (variance targeting =1.0)."""
    r = 100.0*logr.values.astype(np.float64)
    v0 = float(np.var(r)); score = 1 if variant == "beta-t" else 0
    m = float(np.mean(r))
    if lrv_fixed is None:
        lo = np.array([-0.5, 0.2, 0.90, 0.0, -0.10, 0.0, 0.0, 2.5]); hi = np.array([0.5, 6.0, rho_max, 0.25, 0.35, 0.6, 0.985, 60.0])
        starts = [[m, 1.0, min(0.997, rho_max-1e-4), 0.03, 0.02, 0.10, 0.80, 8.0], [m, 1.0, min(0.990, rho_max-1e-4), 0.05, 0.05, 0.08, 0.70, 7.0],
                  [m, 1.2, min(0.999, rho_max-1e-4), 0.02, 0.01, 0.15, 0.85, 9.0], [m, 0.8, min(0.995, rho_max-1e-4), 0.04, 0.08, 0.05, 0.60, 6.0]]
    else:
        lo = np.array([-0.5, 0.90, 0.0, -0.10, 0.0, 0.0, 2.5]); hi = np.array([0.5, rho_max, 0.25, 0.35, 0.6, 0.985, 60.0])
        starts = [[m, min(0.997, rho_max-1e-4), 0.03, 0.02, 0.10, 0.80, 8.0], [m, min(0.990, rho_max-1e-4), 0.05, 0.05, 0.08, 0.70, 7.0],
                  [m, min(0.995, rho_max-1e-4), 0.02, 0.01, 0.15, 0.85, 9.0], [m, min(0.995, rho_max-1e-4), 0.04, 0.08, 0.05, 0.60, 6.0]]
    best = None
    for s in starts:
        res = minimize(_nll, np.array(s), args=(r, v0, score, lrv_fixed, lo, hi), method="Nelder-Mead", options=dict(maxiter=6000, xatol=1e-7, fatol=1e-7, adaptive=True))
        if best is None or res.fun < best.fun: best = res
    res2 = minimize(_nll, best.x, args=(r, v0, score, lrv_fixed, lo, hi), method="Nelder-Mead", options=dict(maxiter=6000, xatol=1e-8, fatol=1e-8, adaptive=True))
    if res2.fun < best.fun: best = res2
    mu, omega, rho, phi, alpha, gamma, beta, nu = _unpack(best.x, v0, lrv_fixed)
    eps = r - mu
    sig2, q = _filter(eps, omega, rho, phi, alpha, gamma, beta, v0, nu, score)
    z = eps/np.sqrt(sig2)
    e2 = eps[-1]**2; negT = 1.0 if eps[-1] < 0 else 0.0
    uT = (nu+1.0)*e2/((nu-2.0)*sig2[-1] + e2)*sig2[-1] if score == 1 else e2
    q_next = omega + rho*q[-1] + phi*(uT - sig2[-1])
    s_next = q_next + alpha*(uT - q[-1]) + gamma*(negT*uT - 0.5*q[-1]) + beta*(sig2[-1] - q[-1])
    s_next = max(s_next, 0.05*q_next)
    idx = logr.index
    return dict(variant=variant, score=score, mu=mu/100.0, omega=omega/1e4, rho=float(rho), phi=float(phi), alpha=float(alpha), gamma=float(gamma), beta=float(beta), nu=float(nu),
               kappa=float(alpha+gamma/2+beta), lr_var=omega/(1-rho)/1e4, lr_vol=float(np.sqrt(omega/(1-rho)/1e4*252)),
               sig=pd.Series(np.sqrt(sig2)/100.0, index=idx), q=pd.Series(q/1e4, index=idx), z=pd.Series(z, index=idx),
               sig2_next=float(s_next/1e4), q_next=float(q_next/1e4), loglik=float(-best.fun), nobs=len(r))

def cg_forecast_avgvar(g, s2_next, q_next, h):
    lr = g["lr_var"]; k = g["kappa"]; rho = g["rho"]
    j = np.arange(h)
    a = (k**j).mean(); b = (rho**j).mean()
    return lr + b*(q_next - lr) + a*(s2_next - q_next)

def cg_point_vol(g, h):
    return float(np.sqrt((g["lr_var"] + g["rho"]**h*(g["q_next"]-g["lr_var"]) + g["kappa"]**h*(g["sig2_next"]-g["q_next"]))*252))
