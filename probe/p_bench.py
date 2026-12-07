"""One-off source check + runner benchmark (run on GitHub Actions). section bench."""
import json, time, io, platform, os, sys, traceback
import requests, numpy as np, pandas as pd
UA = {"User-Agent": "Mozilla/5.0 (compatible; dashboard-probe/1.0)"}
R = {"when": pd.Timestamp.utcnow().isoformat(), "python": sys.version, "cpu": os.cpu_count(), "platform": platform.platform()}
def get(url, **kw):
    t = time.time()
    try:
        r = requests.get(url, headers=UA, timeout=(8,15), **kw)
        return dict(status=r.status_code, bytes=len(r.content), ctype=r.headers.get("content-type",""), sec=round(time.time()-t,1)), r
    except Exception as e:
        return dict(status="ERR", err=repr(e)[:200], sec=round(time.time()-t,1)), None

sys.path.insert(0, os.path.dirname(__file__)); import engine_ref as en
g = dict(omega=1e-6, rho=0.995, phi=0.03, alpha=0.05, gamma=0.08, beta=0.85, nu=6.0, score=1, sig2_next=(0.025)**2, q_next=(0.02)**2)
rng = np.random.default_rng(0); N = 6000
pool = dict(z=rng.standard_t(6, N)/np.sqrt(1.5), e_lo=rng.exponential(0.6, N), e_hi=rng.exponential(0.57, N), n=N)
st = dict(mode0=0, theta=0.25, Uext=-0.4, Uext_t=-7, Upeak=0.6, X_i=24.6, X_i_t=-7, Y_i=40.0, Y_i_t=-2, X_c=26.0, X_c_t=-7, Y_c=38.2, Y_c_t=0, P0=38.2)
drift = dict(m_a=0.10, s_a=0.06, lr_var_ann=0.09, w_bust=0.15, w_boom=0.15, mu_bust_log=-0.5, bust_min=250, bust_max=500, p_arith=0.5)
bench = {}
for n in (20000,):
    t = time.time(); en.simulate(g, pool, st, -0.0003, 3.0, 0.0, drift, n=n, H=2520, seed=1); bench[n] = round(time.time()-t, 1)
R["bench_sec_per_ticker_10y"] = bench


json.dump(R, open(os.path.join(os.path.dirname(__file__), "res_bench.json"), "w"), indent=1, default=str)
print("done bench")
