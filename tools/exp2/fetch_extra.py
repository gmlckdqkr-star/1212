"""외부 검토 2차 실험(docs/experiments.md)용 자료 묶음. 임시 실행 설정(.github/workflows/exp2-data.yml)에서만 돈다.
매일 계산이 남긴 원자료(data_raw)에 긴 지수·변동성·파마·프렌치 몇 개를 더 받아 exp2_data/에 압축해 둔다."""
import io, os, sys, time, json
import pandas as pd, requests
D = sys.argv[1] if len(sys.argv) > 1 else "data_raw"
os.makedirs(D, exist_ok=True)
UA = {"User-Agent": "python-requests/2.32 gridlab"}
EXTRA_Y = ["^IXIC", "^DJI", "^GDAXI", "^FTSE", "^HSI", "^FCHI", "^SSMI", "^AXJO", "^GSPTSE", "^AEX", "^IBEX", "^STOXX50E",
           "^MXX", "^BVSP", "^STI", "^NZ50", "^N225", "^KS11", "^TWII", "^BSESN", "^RUT", "^GSPC", "^NDX", "^SOX", "^VIX", "^VXN", "^VIX3M", "^IRX"]
EXTRA_F = ["VIXCLS", "VXNCLS", "VXVCLS", "FEDFUNDS", "DFF", "BAA10Y", "BAA", "AAA", "GS10", "DFEDTAR", "DFEDTARU", "DFEDTARL", "TB3MS", "DTB3"]
FF = ["Portfolios_Formed_on_ME_daily_CSV.zip", "Portfolios_Formed_on_D-P_Daily_CSV.zip", "Portfolios_Formed_on_D-P_CSV.zip", "49_Industry_Portfolios_daily_CSV.zip"]
st = {}
import yfinance as yf
for t in EXTRA_Y:
    f = os.path.join(D, "yf_" + t.replace("^", "_").replace("=", "_") + ".csv")
    if os.path.exists(f) and os.path.getsize(f) > 10000 and t not in ("^IXIC",):
        st[t] = "have"; continue
    try:
        df = None
        for k in range(3):
            try:
                df = yf.Ticker(t).history(period="max", auto_adjust=False, actions=True)
                if len(df): break
            except Exception: pass
            time.sleep(3 * (k + 1))
        df.index.name = "Date"; df.to_csv(f); st[t] = f"ok {len(df)} {df.index[0]}"
    except Exception as e:
        st[t] = f"fail {e}"
    time.sleep(0.5)
for s in EXTRA_F:
    f = os.path.join(D, f"fred_{s}.csv")
    try:
        r = requests.get(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={s}", headers=UA, timeout=(8, 40))
        x = pd.read_csv(io.StringIO(r.text)); x.columns = ["date", "value"]; x["value"] = pd.to_numeric(x["value"], errors="coerce"); x = x.dropna()
        x.to_csv(f, index=False); st[s] = f"ok {len(x)} {x['date'].iloc[0]}"
    except Exception as e:
        st[s] = f"fail {e}"
for z in FF:
    f = os.path.join(D, "ffx_" + z)
    try:
        r = requests.get("https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/" + z, headers=UA, timeout=(8, 90))
        open(f, "wb").write(r.content); st[z] = f"ok {len(r.content)}"
    except Exception as e:
        st[z] = f"fail {e}"
json.dump(st, open(os.path.join(D, "_exp2_status.json"), "w"), indent=1)
print(json.dumps(st, indent=1))
