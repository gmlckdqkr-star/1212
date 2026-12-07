import requests, time, json, os, io
import pandas as pd
H = {"User-Agent": "python-requests/2.32"}
R = {"fred": {}, "oecd": {}}
FRED = ["GDP","NCBEILQ027S","BAMLH0A0HYM2","BAA10Y","DGS10","T10Y2Y","T10Y3M","DGS2","DFII10","DFEDTARU","MORTGAGE30US","USREC","UNRATE","NFCI",
        "A191RL1Q225SBEA","GDPNOW","INDPRO","RSAFS","CFNAI","UMCSENT","CPIAUCSL","CPILFESL","PCEPI","PCEPILFE","T10YIE","DCOILWTICO",
        "PAYEMS","ICSA","JTSJOL","SAHMREALTIME","M2SL","WM2NS","WALCL","WRESBAL","RRPONTSYD","WTREGEN","STLFSI4","DRTSCILM","DTWEXBGS",
        "DEXUSEU","DEXJPUS","DEXCHUS","DEXKOUS","DEXUSUK"]
for s in FRED:
    info = {}
    for k in range(3):
        try:
            r = requests.get(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={s}", headers=H, timeout=(6, 20)); info["status"] = r.status_code
            if r.status_code == 200:
                df = pd.read_csv(io.StringIO(r.text)); df = df[pd.to_numeric(df.iloc[:, 1], errors="coerce").notna()]
                info.update(first=str(df.iloc[0, 0]), last=str(df.iloc[-1, 0]), val=float(df.iloc[-1, 1])); break
        except Exception as e:
            info["status"] = "ERR " + type(e).__name__
        time.sleep(3 * (k + 1))
    R["fred"][s] = info; print(s, info, flush=True); time.sleep(0.5)
for c in ["USA", "EA20", "JPN", "CHN", "KOR", "GBR"]:
    for nm, u in {"money": f"https://sdmx.oecd.org/public/rest/data/OECD.SDD.STES,DSD_STES@DF_MONAGG,/{c}.M.MABM......?startPeriod=2025-06&format=csvfile",
                  "cpi": f"https://sdmx.oecd.org/public/rest/data/OECD.SDD.TPS,DSD_PRICES@DF_PRICES_ALL,/{c}.M..CPI.PA._T..GY?startPeriod=2025-06&format=csvfile"}.items():
        try:
            r = requests.get(u, headers=H, timeout=(6, 25)); info = dict(status=r.status_code)
            if r.status_code == 200:
                df = pd.read_csv(io.StringIO(r.text)); info.update(rows=len(df), last=str(df["TIME_PERIOD"].max()),
                    keys=sorted(set(df.apply(lambda x: "|".join(str(x[k]) for k in df.columns[1:9]), axis=1)))[:4])
            else: info["msg"] = r.text[:100]
        except Exception as e: info = dict(status="ERR " + type(e).__name__)
        R["oecd"][c + "_" + nm] = info; print(c, nm, info, flush=True); time.sleep(2)
json.dump(R, open(os.path.join(os.path.dirname(__file__), "res_fred3.json"), "w"), indent=1)
