"""합성 원자료 생성(단위 테스트용). 실제 숫자가 아니다. 모든 계산 경로가 오류 없이 도는지만 확인한다."""
import json, os, sys, shutil
import numpy as np, pandas as pd

def make(d, ref_data=None, end="2026-12-04", seed=0):
    os.makedirs(d, exist_ok=True); rng = np.random.default_rng(seed); end = pd.Timestamp(end)
    def fred(sid, start, freq, level, vol, trend=0.0):
        idx = pd.date_range(start, end, freq=freq)
        v = level + np.cumsum(rng.normal(trend, vol, len(idx)))
        pd.DataFrame({"date": idx.strftime("%Y-%m-%d"), "value": np.round(v, 4)}).to_csv(f"{d}/fred_{sid}.csv", index=False)
    spec = {"GDP": ("1947-01-01", "QS", 300, 50, 120), "NCBEILQ027S": ("1950-01-01", "QS", 1e5, 2e5, 3e5), "BAMLH0A0HYM2": ("2023-12-05", "B", 3.5, 0.03),
            "BAA10Y": ("1986-01-02", "B", 2.0, 0.02), "DGS10": ("1962-01-02", "B", 5, 0.03), "T10Y2Y": ("1976-06-01", "B", 0.5, 0.02),
            "T10Y3M": ("1982-01-04", "B", 1.0, 0.03), "DGS2": ("1976-06-01", "B", 4, 0.03), "DFII10": ("2003-01-02", "B", 1.5, 0.02),
            "DFEDTARU": ("2008-12-16", "B", 2, 0.01), "DFEDTARL": ("2008-12-16", "B", 1.75, 0.01), "MORTGAGE30US": ("1971-04-02", "W-THU", 7, 0.05), "UNRATE": ("1948-01-01", "MS", 5, 0.1),
            "NFCI": ("1971-01-08", "W-FRI", 0, 0.05), "A191RL1Q225SBEA": ("1947-04-01", "QS", 3, 1.0), "GDPNOW": ("2011-07-01", "QS", 2, 0.5),
            "INDPRO": ("1919-01-01", "MS", 10, 0.3, 0.08), "RSAFS": ("1992-01-01", "MS", 1.6e5, 1e3, 1.6e3), "CFNAI": ("1967-03-01", "MS", 0, 0.3),
            "UMCSENT": ("1952-11-01", "MS", 80, 2), "CPIAUCSL": ("1947-01-01", "MS", 20, 0.1, 0.33), "CPILFESL": ("1957-01-01", "MS", 25, 0.1, 0.33),
            "PCEPI": ("1959-01-01", "MS", 15, 0.05, 0.14), "PCEPILFE": ("1959-01-01", "MS", 15, 0.05, 0.14), "T10YIE": ("2003-01-02", "B", 2.2, 0.01),
            "DCOILWTICO": ("1986-01-02", "B", 40, 0.5), "PAYEMS": ("1939-01-01", "MS", 3e4, 100, 160), "ICSA": ("1967-01-07", "W-SAT", 3e5, 5e3),
            "JTSJOL": ("2000-12-01", "MS", 5000, 80, 3), "SAHMREALTIME": ("1959-12-01", "MS", 0.1, 0.05), "M2SL": ("1959-01-01", "MS", 300, 5, 30),
            "WM2NS": ("1981-01-05", "W-MON", 2000, 10, 9), "WALCL": ("2002-12-18", "W-WED", 7e5, 1e4, 7e3), "WRESBAL": ("2002-12-18", "W-WED", 5e4, 5e3, 3e3),
            "RRPONTSYD": ("2003-02-07", "B", 50, 5), "WTREGEN": ("2002-12-18", "W-WED", 5e5, 1e4), "STLFSI4": ("1993-12-31", "W-FRI", 0, 0.1),
            "DRTSCILM": ("1990-04-01", "QS", 5, 5), "DTWEXBGS": ("2006-01-02", "B", 100, 0.3), "DEXUSEU": ("1999-01-04", "B", 1.1, 0.005),
            "DEXJPUS": ("1971-01-04", "B", 150, 0.5), "DEXCHUS": ("1981-01-02", "B", 7, 0.01), "DEXKOUS": ("1981-04-13", "B", 1200, 3),
            "DEXUSUK": ("1971-01-04", "B", 1.3, 0.005), "DTB3": ("1954-01-04", "B", 3, 0.02),
            "HOUST": ("1959-01-01", "MS", 1400, 40), "PERMIT": ("1960-01-01", "MS", 1400, 40), "GACDFSA066MSFRBPHI": ("1968-05-01", "MS", 5, 6),
            "WTISPLC": ("1946-01-01", "MS", 20, 0.8), "DFEDTAR": ("1982-09-27", "B", 6, 0.01), "RETAIL": ("1947-01-01", "MS", 1e4, 200, 300),
            "BAA": ("1919-01-01", "MS", 7, 0.1), "GS10": ("1953-04-01", "MS", 5, 0.1)}
    for k, v in spec.items(): fred(k, *v)
    # USREC: 0/1 with a few recessions
    idx = pd.date_range("1854-12-01", end - pd.DateOffset(months=1), freq="MS"); r = np.zeros(len(idx))
    for s, e in [("1980-01", "1980-07"), ("1981-07", "1982-11"), ("1990-07", "1991-03"), ("2001-03", "2001-11"), ("2007-12", "2009-06"), ("2020-02", "2020-04")]:
        r[(idx >= s) & (idx <= e)] = 1
    pd.DataFrame({"date": idx.strftime("%Y-%m-%d"), "value": r}).to_csv(f"{d}/fred_USREC.csv", index=False)
    if ref_data:
        for f in os.listdir(ref_data):
            if f.startswith("yf_"): shutil.copy(os.path.join(ref_data, f), d)
    def yf(t, start, level, vol):
        idx = pd.bdate_range(start, end); c = level * np.exp(np.cumsum(rng.normal(0.0003, vol, len(idx))))
        pd.DataFrame({"Date": idx.strftime("%Y-%m-%d"), "Open": c, "High": c * 1.01, "Low": c * 0.99, "Close": c, "Adj Close": c, "Volume": 0,
                      "Dividends": 0.0, "Stock Splits": 0.0}).to_csv(f"{d}/yf_{t}.csv", index=False)
    for t, s, l, v in [("_W5000", "1989-01-03", 3000, 0.01), ("TLT", "2002-07-30", 80, 0.008), ("RSP", "2003-05-01", 40, 0.011)]:
        if not os.path.exists(f"{d}/yf_{t}.csv"): yf(t, s, l, v)
    rows = []
    for a in ["USA", "EA20", "JPN", "CHN", "KOR", "GBR"]:
        for i, m in enumerate(pd.period_range("1990-01", "2026-10", freq="M")):
            rows.append(dict(DATAFLOW="x", REF_AREA=a, FREQ="M", MEASURE="MABM", UNIT_MEASURE="XDC", ACTIVITY="_Z", ADJUSTMENT="N", TRANSFORMATION="_Z",
                             TIME_HORIZ="_Z", METHODOLOGY="_Z", TIME_PERIOD=str(m), OBS_VALUE=1000 * 1.005 ** i, UNIT_MULT=9))
    pd.DataFrame(rows).to_csv(f"{d}/oecd_money.csv", index=False)
    rows = [dict(REF_AREA=a, FREQ="M", METHODOLOGY="N", MEASURE="CPI", UNIT_MEASURE="PA", EXPENDITURE="_T", ADJUSTMENT="N", TRANSFORMATION="GY",
                 TIME_PERIOD=str(m), OBS_VALUE=2.0 + 0.1 * i % 1) for a in ["USA", "CHN", "KOR", "GBR"] for i, m in enumerate(pd.period_range("2015-01", "2026-10", freq="M"))]
    pd.DataFrame(rows).to_csv(f"{d}/oecd_cpi.csv", index=False)
    for nm, lv in (("M3", 1.5e7), ("M2", 1.4e7)):
        pd.DataFrame({"TIME_PERIOD": [str(m) for m in pd.period_range("1997-09", "2026-10", freq="M")],
                      "OBS_VALUE": [lv * 1.004 ** i for i in range(len(pd.period_range("1997-09", "2026-10", freq="M")))]}).to_csv(f"{d}/ecb_{nm}.csv", index=False)
    pd.DataFrame({"TIME_PERIOD": [str(m) for m in pd.period_range("1997-01", "2026-10", freq="M")], "OBS_VALUE": 2.0}).to_csv(f"{d}/ecb_HICP.csv", index=False)
    pd.concat([pd.DataFrame({"TIME_PERIOD": [str(m) for m in pd.period_range("1995-01", "2026-11", freq="M")], "OBS_VALUE": 3.0, "area": a})
               for a in ["USA", "EA20", "JPN", "CHN", "KOR", "GBR"]]).to_csv(f"{d}/bis_cbpol.csv", index=False)
    ts = int(pd.Timestamp(end).timestamp() * 1000)
    json.dump({"fear_and_greed": {"score": 39.8, "rating": "fear", "timestamp": end.strftime("%Y-%m-%dT23:59:54+00:00")},
               "fear_and_greed_historical": {"data": [{"x": ts - k * 86400000, "y": 50 + 10 * np.sin(k / 9)} for k in range(400)]}}, open(f"{d}/cnn_fg.json", "w"))
    open(f"{d}/cal_fomc.html", "w").write('<h4><a>2026 FOMC Meetings</a></h4><div class="fomc-meeting__month col"><strong>December</strong></div><div class="fomc-meeting__date col">8-9</div>'
                                          '<h4><a>2027 FOMC Meetings</a></h4><div class="fomc-meeting__month col"><strong>Jan/Feb</strong></div><div class="fomc-meeting__date col">31-1</div>')
    open(f"{d}/cal_bea.html", "w").write("<td>December 23</td><td>8:30 AM</td><td>GDP (Third Estimate), 3rd Quarter 2026</td><td>December 23 10:00 AM Personal Income and Outlays, November 2026</td>")
    json.dump({}, open(f"{d}/_status.json", "w"))

if __name__ == "__main__":
    make(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
