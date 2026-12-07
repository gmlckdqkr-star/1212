"""One-off source check + runner benchmark (run on GitHub Actions). Writes probe/result.json."""
import json, time, io, platform, os, sys, traceback
import requests, numpy as np, pandas as pd
UA = {"User-Agent": "Mozilla/5.0 (compatible; dashboard-probe/1.0)"}
R = {"when": pd.Timestamp.utcnow().isoformat(), "python": sys.version, "cpu": os.cpu_count(), "platform": platform.platform()}
def get(url, **kw):
    t = time.time()
    try:
        r = requests.get(url, headers=UA, timeout=40, **kw)
        return dict(status=r.status_code, bytes=len(r.content), ctype=r.headers.get("content-type",""), sec=round(time.time()-t,1)), r
    except Exception as e:
        return dict(status="ERR", err=repr(e)[:200], sec=round(time.time()-t,1)), None

# --- Yahoo via yfinance
import yfinance as yf
yres = {}
for tk in ["SOXL","USD","SOXX","QQQM","QLD","TQQQ","SPY","SCHD","GDE","^VIX","^VIX3M","^W5000","^SOX","^NDX","^GSPC","^IRX"]:
    try:
        d = yf.Ticker(tk).history(period="max", auto_adjust=False, actions=True)
        yres[tk] = dict(rows=len(d), first=str(d.index[0].date()) if len(d) else None, last=str(d.index[-1].date()) if len(d) else None,
                        last_close=float(d["Close"].iloc[-1]) if len(d) else None)
    except Exception as e:
        yres[tk] = dict(err=repr(e)[:200])
    time.sleep(0.5)
R["yahoo"] = yres

# --- FRED keyless CSV
FRED = ["GDP","NCBEILQ027S","BAMLH0A0HYM2","BAA10Y","DGS10","T10Y2Y","T10Y3M","DGS2","DFII10","DFEDTARU","MORTGAGE30US","USREC","UNRATE","NFCI",
        "A191RL1Q225SBEA","GDPNOW","INDPRO","RSAFS","CFNAI","UMCSENT","CPIAUCSL","CPILFESL","PCEPI","PCEPILFE","T10YIE","DCOILWTICO",
        "PAYEMS","ICSA","JTSJOL","SAHMREALTIME","M2SL","WM2NS","WALCL","WRESBAL","RRPONTSYD","WTREGEN","STLFSI4","DRTSCILM","DTWEXBGS",
        "DEXUSEU","DEXJPUS","DEXCHUS","DEXKOUS","DEXUSUK","WILL5000IND"]
fr = {}
for s in FRED:
    info, r = None, None
    for k in range(3):
        info, r = get(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={s}")
        if r is not None and r.status_code == 200: break
        time.sleep(2*(k+1))
    if r is not None and r.status_code == 200 and r.text.startswith(("observation_date","DATE")):
        df = pd.read_csv(io.StringIO(r.text)); df = df[pd.to_numeric(df.iloc[:,1], errors="coerce").notna()]
        info.update(first=str(df.iloc[0,0]), last=str(df.iloc[-1,0]), last_val=float(df.iloc[-1,1]), n=len(df))
    fr[s] = info; time.sleep(0.3)
R["fred"] = fr

# --- OECD money (broad money MABM, national currency)
oe = {}
for c in ["USA","EA20","JPN","CHN","KOR","GBR"]:
    info, r = get(f"https://sdmx.oecd.org/public/rest/data/OECD.SDD.STES,DSD_STES@DF_MONAGG,/{c}.M.MABM.XDC._Z.N._Z?startPeriod=2024-01&format=csvfile")
    if r is not None and r.status_code == 200:
        try:
            df = pd.read_csv(io.StringIO(r.text)); info.update(rows=len(df), last=str(df["TIME_PERIOD"].max()), cols=list(df.columns)[:12])
        except Exception as e: info["parse"] = repr(e)[:120]
    oe[c] = info; time.sleep(1.5)
R["oecd_money"] = oe
# --- OECD prices (CPI YoY)
op = {}
for c in ["USA","EA20","JPN","CHN","KOR","GBR"]:
    info, r = get(f"https://sdmx.oecd.org/public/rest/data/OECD.SDD.TPS,DSD_PRICES@DF_PRICES_ALL,/{c}.M.N.CPI.PA._T.N.GY?startPeriod=2025-01&format=csvfile")
    if r is not None and r.status_code == 200:
        try:
            df = pd.read_csv(io.StringIO(r.text)); info.update(rows=len(df), last=str(df["TIME_PERIOD"].max()))
        except Exception as e: info["parse"] = repr(e)[:120]
    op[c] = info; time.sleep(1.5)
R["oecd_cpi"] = op
# --- ECB BSI M2/M3 stocks
ec = {}
for nm, key in {"M3": "M.U2.Y.V.M30.X.1.U2.2300.Z01.E", "M2": "M.U2.Y.V.M20.X.1.U2.2300.Z01.E"}.items():
    info, r = get(f"https://data-api.ecb.europa.eu/service/data/BSI/{key}?lastNObservations=3&format=csvdata")
    if r is not None and r.status_code == 200:
        try:
            df = pd.read_csv(io.StringIO(r.text)); info.update(last=str(df["TIME_PERIOD"].max()), val=float(df["OBS_VALUE"].iloc[-1]))
        except Exception as e: info["parse"] = repr(e)[:120]
    ec[nm] = info
R["ecb"] = ec
# --- BIS policy rates
bi = {}
for c in ["US","XM","JP","CN","KR","GB"]:
    info, r = get(f"https://stats.bis.org/api/v2/data/dataflow/BIS/WS_CBPOL/1.0/M.{c}?lastNObservations=3&format=csv")
    if r is not None and r.status_code == 200:
        try:
            df = pd.read_csv(io.StringIO(r.text)); info.update(last=str(df["TIME_PERIOD"].max()), val=float(df["OBS_VALUE"].iloc[-1]))
        except Exception as e: info["parse"] = repr(e)[:120]; info["head"] = r.text[:150]
    bi[c] = info
R["bis"] = bi
# --- pages / blocked candidates
pages = {"fomc": "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm", "bea": "https://www.bea.gov/news/schedule",
         "bls_ics": "https://www.bls.gov/schedule/news_release/bls.ics", "bls_html": "https://www.bls.gov/schedule/2026/home.htm",
         "cnn_fg": "https://production.dataviz.cnn.io/index/fearandgreed/graphdata", "wsts": "https://www.wsts.org/67/Historical-Billings-Report",
         "nasdaq": "https://api.nasdaq.com/api/quote/SOXL/historical?assetclass=etf&fromdate=2026-11-01&limit=10", "stooq": "https://stooq.com/q/d/l/?s=soxl.us&i=d"}
pg = {}
for k, u in pages.items():
    info, r = get(u)
    if r is not None: info["head"] = r.text[:100].replace("\n", " ")
    if k == "wsts" and r is not None:
        import re; info["xlsx_links"] = re.findall(r'href="([^"]+\.xlsx?[^"]*)"', r.text)[:5] + re.findall(r'href="(/DocumentCenter/View/[^"]+)"', r.text)[:5]
    pg[k] = info
R["pages"] = pg

# --- benchmark: reference engine with synthetic vol model
sys.path.insert(0, os.path.dirname(__file__)); import engine_ref as en
g = dict(omega=1e-6, rho=0.995, phi=0.03, alpha=0.05, gamma=0.08, beta=0.85, nu=6.0, score=1, sig2_next=(0.025)**2, q_next=(0.02)**2)
rng = np.random.default_rng(0); N = 6000
pool = dict(z=rng.standard_t(6, N)/np.sqrt(1.5), e_lo=rng.exponential(0.6, N), e_hi=rng.exponential(0.57, N), n=N)
st = dict(mode0=0, theta=0.25, Uext=-0.4, Uext_t=-7, Upeak=0.6, X_i=24.6, X_i_t=-7, Y_i=40.0, Y_i_t=-2, X_c=26.0, X_c_t=-7, Y_c=38.2, Y_c_t=0, P0=38.2)
drift = dict(m_a=0.10, s_a=0.06, lr_var_ann=0.09, w_bust=0.15, w_boom=0.15, mu_bust_log=-0.5, bust_min=250, bust_max=500, p_arith=0.5)
bench = {}
for n in (20000, 50000):
    t = time.time(); en.simulate(g, pool, st, -0.0003, 3.0, 0.0, drift, n=n, H=2520, seed=1); bench[n] = round(time.time()-t, 1)
R["bench_sec_per_ticker_10y"] = bench
json.dump(R, open(os.path.join(os.path.dirname(__file__), "result.json"), "w"), indent=1, default=str)
print(json.dumps(R, indent=1, default=str)[:3000])
