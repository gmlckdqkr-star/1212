
# config.py — per-ticker configuration and spec builder
import numpy as np, pandas as pd
from . import gridlib as gl, cgarch as cg, engine as en

RF_NOW = None
import os as _os, yaml as _yaml
from .. import settings as _S
_A = _yaml.safe_load(open(_os.path.join(_S.ROOT, "config", "assumptions.yaml"), encoding="utf-8"))["model"]
ERP = _A["ERP"]; W_BUST = _A["W_BUST"]; W_BOOM = _A["W_BOOM"]; P_ARITH = _A["P_ARITH"]
_T = _yaml.safe_load(open(_os.path.join(_S.ROOT, "config", "tickers.yaml"), encoding="utf-8"))
CFG = {k: {kk: vv for kk, vv in v.items() if kk not in ("big_d", "name", "L", "group", "calib", "self", "pre", "bundle", "pre_name", "link", "long", "long_name")} for k, v in _T.items()}
BIG_D = {k: v["big_d"] for k, v in _T.items()}
LEVN = {k: int(v.get("L", 1)) for k, v in _T.items()}            # 레버리지 배수
NAMES = {k: v.get("name", k) for k, v in _T.items()}
ORDER = list(_T.keys())
CALIB = {k: v.get("calib", "none") for k, v in _T.items()}          # SEMI|NDX|SPX|borrow_SPX|none                                          # 화면·계산 순서
_fit_cache = {}
def vol_fit(Uname, asof=None):
    key = (Uname, asof)
    if key not in _fit_cache:
        U = gl.build_underlyings()[Uname]
        d = U if asof is None else U.loc[:asof]
        g = cg.fit_cgarch(d["logr"], variant="beta-t", rho_max=0.9975)
        pool = gl.build_pool(d, g)
        _fit_cache[key] = (g, pool)
    return _fit_cache[key]

def beta_vs_spx(Uname, asof=None, years=10):
    U = gl.build_underlyings()
    a = U[Uname]["logr"]; b = U["SPX"]["logr"]
    if asof is not None: a = a.loc[:asof]; b = b.loc[:asof]
    x = pd.DataFrame({"a": a, "b": b}).dropna()
    x = x.iloc[-252*years:]
    w = x.resample("W-FRI").sum()
    return float(np.polyfit(w["b"], w["a"], 1)[0])

def drift_spec(Uname, asof=None, w_bust=None, mu_bust=-0.5, rf=None, w_boom=None, p_arith=None):
    if w_bust is None: w_bust = W_BUST
    if w_boom is None: w_boom = W_BOOM
    if p_arith is None: p_arith = P_ARITH
    U = gl.build_underlyings()[Uname]
    d = U if asof is None else U.loc[:asof]
    yrs = len(d)/252.0
    H_a = float(d["r"].mean()*252)
    vol = float(d["logr"].std()*np.sqrt(252))
    if rf is None:
        rfs = gl.rf_series().loc[:d.index[-1]]
        rf = float(rfs.iloc[-1]) if len(rfs) else 0.03
    beta = 1.0 if Uname.startswith("SPX") else beta_vs_spx(Uname, asof)
    S_a = rf + beta*ERP
    m_a = 0.5*(H_a + S_a); se = vol/np.sqrt(yrs)
    s_a = float(np.sqrt(se**2 + (0.5*(H_a - S_a))**2))
    return dict(m_a=m_a, s_a=s_a, lr_var_ann=vol**2, w_bust=w_bust, w_boom=w_boom, mu_bust_log=mu_bust, mu_boom_log=-mu_bust, bust_min=250, bust_max=500, p_arith=p_arith,
                H_a=H_a, S_a=S_a, beta=beta, rf=rf, vol=vol, se=se)

def etf_frame(ticker, tr_basis=False):
    e = gl.raw(ticker)[["Open","High","Low","Close","Adj Close","Dividends"]].copy()
    if tr_basis:
        f = e["Adj Close"]/e["Close"]
        for c in ["Open","High","Low","Close"]: e[c] = e[c]*f
    return e

def lev_params(ticker, mode, Uname, start="2024-01-01"):
    U = gl.build_underlyings()[Uname]
    e = gl.raw(ticker)
    if mode == "one":
        a, b = 0.0, 1.0
    elif mode == "usd":
        rf = float(gl.rf_series().iloc[-1]); a = -(0.0095 + (rf + 0.005))/252.0; b = 2.0
    else:
        x = pd.DataFrame({"L": e["Adj Close"].pct_change(), "U": U["r"]}).dropna().loc[start:]
        b, a = np.polyfit(x["U"], x["L"], 1); a = float(a); b = float(b)
    # trailing-12m dividend yield (price basis)
    div = float(e["Dividends"].loc[e.index[-1]-pd.Timedelta(days=365):].sum())
    dy = div/float(e["Close"].iloc[-1])
    return a, b, dy

def build_spec(ticker, w_bust=None, theta=None, force_down=True, w_boom=None, p_arith=None):
    c = CFG[ticker]
    Uname = c["U"]; th = c["theta"] if theta is None else theta
    U = gl.build_underlyings()[Uname]
    g, pool = vol_fit(Uname)
    a, b, dy = lev_params(ticker, c["lev"], Uname)
    if c.get("tr_basis"): dy = 0.0
    e = etf_frame(ticker, c.get("tr_basis", False))
    st = en.initial_state(U["idx"], e, th, force_down=force_down)
    dr = drift_spec(Uname, w_bust=w_bust, mu_bust=c["bust"], w_boom=w_boom, p_arith=p_arith)
    return dict(ticker=ticker, cfg=c, g=g, pool=pool, st=st, a=a, b=b, dy=dy, drift=dr, etf=e, Uname=Uname)
