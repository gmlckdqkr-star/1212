"""원자료 수집. 모든 출처는 키 없는 공개 주소. 실패하면 이전 파일을 그대로 두고 상태 파일에 기록한다.

출력 (data_raw/):
  yf_<티커>.csv          야후 일봉 (분할 조정 가격 + Adj Close, 배당)
  nasdaq_<티커>.csv      Nasdaq.com 종가 (교차검증용, 최근 1년)
  fred_<계열>.csv         FRED 계열
  oecd_money.csv, oecd_cpi.csv, ecb_<이름>.csv, bis_cbpol.csv, bis_reer.csv
  cnn_fg.json, wsts_hist.xlsx, cal_fomc.html, cal_bea.html, earn_dates.json(다음 실적 발표일)
  _status.json           출처별 성공 여부, 마지막 성공 시각, 최신 관측일
"""
import io, json, os, re, time
import pandas as pd
import requests
from gridlab.data.us_equity_session import NY, cutoff, latest_session, regular_close

# FRED는 브라우저처럼 보이는 요청에 응답하지 않는다(2026-12 GitHub 실행기에서 확인). 일반 프로그램 이름을 쓴다.
UA_PLAIN = {"User-Agent": "python-requests/2.32 gridlab"}
UA_BROWSER = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Safari/537.36",
              "Accept": "application/json, text/plain, */*", "Accept-Language": "en-US,en;q=0.9"}

import yaml as _yaml
_TCFG = _yaml.safe_load(open(os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "config", "tickers.yaml"), encoding="utf-8"))
ETFS = list(_TCFG.keys())
def _pre_rows(v):
    p = v.get("pre") or []
    return [p] if p and isinstance(p[0], str) else p
PRE_YAHOO = [str(c[0]) for v in _TCFG.values() for c in _pre_rows(v)]                           # 상장 전 구간을 잇는 자료(지수·옛 ETF)
PRE_FX = [str(c[3]) for v in _TCFG.values() for c in _pre_rows(v) if len(c) > 3 and c[3]]       # 그 지수를 달러로 바꿀 환율(FRED)
YAHOO = ETFS + [x for x in ["^SOX", "^NDX", "^GSPC", "QQQ", "SPY", "GLD", "EFA", "GC=F", "^IRX", "VYM", "DVY", "^VIX", "^VIX3M", "^W5000", "^TNX", "^VXN", "TLT", "RSP",
                            "^RUT", "IWM", "HG=F", "CL=F", "BTC-USD", "DX-Y.NYB", "AQMIX", "ASFYX", "ITA"] if x not in ETFS]
YAHOO += [x for x in dict.fromkeys(PRE_YAHOO) if x not in YAHOO]
LONG_YAHOO = [str(c[0]) for v in _TCFG.values() for c in (v.get("long") or []) if not str(c[0]).startswith("ff_")]   # 가격 위치 검증용 옛 구간(파마·프렌치는 data_hist/에 저장돼 있어 받지 않음)
YAHOO += [x for x in dict.fromkeys(LONG_YAHOO) if x not in YAHOO]
FRED = ["GDP", "NCBEILQ027S", "BAMLH0A0HYM2", "BAA10Y", "DGS10", "T10Y2Y", "T10Y3M", "DGS2", "DFII10", "DFEDTARU", "DFEDTARL", "MORTGAGE30US", "USREC",
        "UNRATE", "NFCI", "A191RL1Q225SBEA", "GDPNOW", "INDPRO", "RSAFS", "CFNAI", "UMCSENT", "CPIAUCSL", "CPILFESL", "PCEPI", "PCEPILFE",
        "T10YIE", "DCOILWTICO", "PAYEMS", "ICSA", "JTSJOL", "SAHMREALTIME", "M2SL", "WM2NS", "WALCL", "WRESBAL", "RRPONTSYD", "WTREGEN",
        "STLFSI4", "DRTSCILM", "DTWEXBGS", "BAA", "GS10", "DEXUSEU", "DEXJPUS", "DEXCHUS", "DEXKOUS", "DEXUSUK", "DTB3",
        # 2026-12-08: 주택착공·건축허가, ISM 대신 필라델피아 연준 제조업지수, 기간을 늘리기 위한 옛 계열(유가 월평균 1946~, 기준금리 목표 1982~2008, 소매판매 1947~2001)
        "HOUST", "PERMIT", "GACDFSA066MSFRBPHI", "WTISPLC", "DFEDTAR", "RETAIL",
        # 2026-12-09 세계 위험 신호: 옛 3개월·2년 금리(금리차 잇기), 생산자물가 곡물·비료 원료
        "TB3MS", "GS2", "WPU012", "WPU0652",
        # 2026-12-10 반도체 가격·업황(docs/sentiment_plan.md): 반도체 생산자물가, 반도체 생산, 반도체 가동률
        "PCU334413334413", "IPG3344S", "CAPUTLG3344S"]
FRED += [x for x in dict.fromkeys(PRE_FX) if x not in FRED]
COMPANIES = _yaml.safe_load(open(os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "config", "companies.yaml"), encoding="utf-8")) or {}
YAHOO += [x for x in COMPANIES if x not in YAHOO]
# SEC는 자동 요청에 프로그램 이름을 요구한다. 개인 연락처는 넣지 않는다(2026-12 GitHub 실행기에서 이 이름으로 200 확인).
UA_SEC = {"User-Agent": "etf-dashboard-bot/1.0", "Accept-Encoding": "gzip, deflate"}
EDGAR_TAGS = ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet", "OperatingIncomeLoss", "NetIncomeLoss", "ProfitLoss",
              "NetIncomeLossAvailableToCommonStockholdersBasic", "EarningsPerShareDiluted", "WeightedAverageNumberOfDilutedSharesOutstanding"]
# 뉴스 제목(RSS). 2026-12 GitHub 실행기에서 열리는 것만. (CNBC·한국경제·매일경제 RSS는 403)
_GN = "https://news.google.com/rss/search?q={}+when:2d&hl=ko&gl=KR&ceid=KR:ko"
NEWS_FEEDS = [("fed", "https://www.federalreserve.gov/feeds/press_all.xml"),
              ("g_market", _GN.format("%EB%89%B4%EC%9A%95%EC%A6%9D%EC%8B%9C")),
              ("g_fed", _GN.format("%EC%97%B0%EC%A4%80+OR+FOMC")),
              ("g_semi", _GN.format("%EB%B0%98%EB%8F%84%EC%B2%B4%EC%A3%BC+OR+%EC%97%94%EB%B9%84%EB%94%94%EC%95%84")),
              ("mw", "https://feeds.content.dowjones.io/public/rss/mw_topstories")]
OECD_AREAS = ["USA", "EA20", "JPN", "CHN", "KOR", "GBR"]
BIS_AREAS = {"US": "USA", "XM": "EA20", "JP": "JPN", "CN": "CHN", "KR": "KOR", "GB": "GBR"}

def _fname(t): return t.replace("^", "_").replace("=", "_")

def _get(url, headers=UA_PLAIN, tries=3, timeout=(8, 30)):
    err = None
    for k in range(tries):
        try:
            r = requests.get(url, headers=headers, timeout=timeout)
            if r.status_code == 200: return r
            err = f"HTTP {r.status_code}"
            if r.status_code in (403, 404): break
        except Exception as e:
            err = type(e).__name__
        time.sleep(2 * (k + 1))
    raise RuntimeError(err)

class Status:
    """출처별 상태. 2026-12-18부터 여러 출처를 동시에 받으므로 잠금을 건다."""
    def __init__(self, d):
        import threading
        self.path = os.path.join(d, "_status.json")
        self.s = json.load(open(self.path)) if os.path.exists(self.path) else {}
        self._lock = threading.Lock()
    def ok(self, key, last_obs=None, note=None):
        v = dict(ok=True, last_success=pd.Timestamp.now("UTC").isoformat(timespec="minutes"), last_obs=str(last_obs) if last_obs is not None else None)
        if note: v["note"] = note
        with self._lock: self.s[key] = v
    def fail(self, key, err):
        with self._lock:
            prev = dict(self.s.get(key, {}))
            prev.update(ok=False, last_error=str(err)[:160], last_try=pd.Timestamp.now("UTC").isoformat(timespec="minutes"))
            self.s[key] = prev
    def save(self):
        with self._lock:
            tmp = self.path + ".tmp"
            with open(tmp, "w") as f: json.dump(self.s, f, indent=1, ensure_ascii=False)
            os.replace(tmp, self.path)

def drop_open_bar(df, now=None, *, us_equity=True):
    """Discard today's unsettled bar; leave other asset classes on the previous rule."""
    now = (now if now is not None else pd.Timestamp.now(tz=NY)).astimezone(NY)
    limit = cutoff(now.date()) if us_equity else now.replace(hour=16, minute=20, second=0, microsecond=0)
    if len(df) and str(df.index[-1])[:10] == now.date().isoformat() and (limit is None or now < limit):
        df = df.iloc[:-1]
    while len(df) and "Close" in df.columns and pd.isna(df["Close"].iloc[-1]):     # 끝의 빈 줄(장 마감 직후 야후가 값 없이 먼저 만들어 두는 줄)도 뺀다.
        df = df.iloc[:-1]                                                          # 2026-12-10 01:38Z: 이런 줄 때문에 시뮬 가격이 모두 NaN이 되어 계산이 멈췄음
    return df

def _ny(t):
    """초(int) 또는 시각 → 뉴욕 시각. 못 바꾸면 None."""
    if t is None: return None
    try:
        ts = pd.Timestamp(int(t), unit="s", tz="UTC") if isinstance(t, (int, float)) else pd.Timestamp(t)
        if pd.isna(ts): return None
        return (ts.tz_localize("UTC") if ts.tzinfo is None else ts).tz_convert("America/New_York")
    except Exception:
        return None

def _meta_close(meta):
    """야후 차트 응답의 meta에서 (정규장 마지막 가격, 그 시각, 그날 정규장 끝 시각)을 꺼낸다(뉴욕 시각). 없으면 None들.
    정규장 끝 시각은 currentTradingPeriod.regular.end(조기 폐장일 13:00도 맞게 나옴). 공식 달력과 다르면 공식 달력을 사용한다."""
    try:
        p, ts = meta.get("regularMarketPrice"), _ny(meta.get("regularMarketTime"))
        if p is None or ts is None or not float(p) > 0: return None, None, None
        end = _ny(((meta.get("currentTradingPeriod") or {}).get("regular") or {}).get("end"))
        official = regular_close(ts.date())
        if official is None: return None, None, None
        if end != official: end = pd.Timestamp(official)
        return float(p), ts, end
    except Exception:
        return None, None, None

def last_session_day(now=None):
    now = now if now is not None else pd.Timestamp.now(tz=NY)
    return latest_session(now)[0].isoformat()

def fill_last_close(df, meta, now=None):
    """2026-12-18: 야후 일봉은 장 마감 뒤 몇 시간(12-17엔 6시간+)이 지나도 그날 줄을 빈 값으로 두는 일이 잦다.
    같은 서버의 차트 응답 meta에는 마감 가격(regularMarketPrice, 시각 = 정규장 끝)이 이미 있다. 그 날짜 줄이 없으면 그 값으로 한 줄을 채운다.
    · 정규장이 끝난 뒤(가격 시각이 정규장 끝 이후이고, 지금이 그 20분 뒤)만. 장중 값은 절대 넣지 않는다.
    · Adj Close는 전날의 조정 비율을 그대로 쓴다(배당·분할이 그날 있었으면 다음 실행에서 야후 정식 줄로 바뀜).
    · 다음 실행이 전체 이력을 다시 받으므로 야후가 정식 줄을 채우면 그것으로 자동 교체된다.
    반환: (df, 채운 날짜 또는 None)"""
    now = now if now is not None else pd.Timestamp.now(tz="America/New_York")
    price, ts, end = _meta_close(meta or {})
    if price is None or not len(df) or "Close" not in df.columns: return df, None
    if ts < end - pd.Timedelta(minutes=1) or now < end + pd.Timedelta(minutes=20): return df, None
    day = ts.strftime("%Y-%m-%d")
    if day <= str(df.index[-1])[:10]: return df, None
    last = df.iloc[-1]
    row = {c: float("nan") for c in df.columns}
    hi, lo = meta.get("regularMarketDayHigh"), meta.get("regularMarketDayLow")
    row.update(Close=price, Open=price, High=float(hi) if hi else price, Low=float(lo) if lo else price)
    if "Adj Close" in df.columns:
        r = float(last["Adj Close"]) / float(last["Close"]) if float(last["Close"]) else 1.0
        row["Adj Close"] = price * r
    if "Volume" in df.columns: row["Volume"] = float(meta.get("regularMarketVolume") or 0)
    for c in ("Dividends", "Stock Splits", "Capital Gains"):
        if c in df.columns: row[c] = 0.0
    idx = df.index
    key = pd.Timestamp(day)
    if getattr(idx, "tz", None) is not None: key = key.tz_localize(idx.tz)
    add = pd.DataFrame([row], index=pd.DatetimeIndex([key], name=idx.name))[df.columns]
    return pd.concat([df, add]), day

def keep_history(path, df):
    """야후가 가끔 이력 앞부분을 잘라 보낸다. 가진 파일보다 1년 넘게 늦게 시작하면 새 줄만 믿고 앞부분은 가진 것을 쓴다(2026-12-22).
    겹치는 첫날 종가가 다르면(분할로 단위가 바뀜) 이을 수 없으므로 실패로 처리해 가진 파일을 그대로 둔다."""
    if not os.path.exists(path): return df
    try: old = pd.read_csv(path, index_col=0)
    except Exception: return df
    a, b = str(old.index[0])[:10] if len(old) else "", str(df.index[0])[:10]
    if not a or (pd.Timestamp(b) - pd.Timestamp(a)).days <= 365: return df
    days = [str(i)[:10] for i in old.index]
    if b not in days: raise RuntimeError("history cut short")
    k = days.index(b); x, y = float(old["Close"].iloc[k]), float(df["Close"].iloc[0])
    if not (x > 0 and abs(y / x - 1) < 0.005): raise RuntimeError("history cut short")
    new = df.copy(); new.index = [str(i) for i in df.index]
    out = pd.concat([old.iloc[:k], new.reindex(columns=old.columns)]); out.index.name = "Date"
    if "Adj Close" in out.columns and float(old["Adj Close"].iloc[k]) > 0:      # 앞부분의 배당 조정 비율을 새 자료에 맞춘다
        out.iloc[:k, out.columns.get_loc("Adj Close")] *= float(df["Adj Close"].iloc[0]) / float(old["Adj Close"].iloc[k])
    return out

def _ny_day(i):
    ts = pd.Timestamp(i)
    return (ts.tz_convert(NY) if ts.tzinfo is not None else ts).strftime("%Y-%m-%d")

def fill_gaps(path, df, days=30):
    """2026-12-25: 야후는 새 하루가 끝난 직후 그 전날 줄을 도로 비워 보내기도 한다(12-23 마감 뒤 25종목 모두 12-22 줄이 빔).
    그대로 두면 하루 등락이 이틀치로 계산된다(SOXL +5.0%가 -9.5%로 나감). 앞선 실행이 받아 둔 파일에 그날 줄이 있으면 그 줄을 되살린다.
    · 최근 days일만 보고, 새 자료에 값이 있는 날은 건드리지 않는다. 겹치는 날 종가가 다르면(분할로 단위가 바뀜) 잇지 않는다.
    반환: (df, 되살린 날짜들)"""
    if not len(df) or "Close" not in df.columns: return df, []
    since = (pd.Timestamp(_ny_day(df.index[-1])) - pd.Timedelta(days=days)).strftime("%Y-%m-%d")
    empty = [pd.isna(c) and _ny_day(i) >= since for i, c in zip(df.index[-days:], df["Close"].iloc[-days:])]
    if any(empty): df = df[[True] * (len(df) - len(empty)) + [not x for x in empty]]      # 가운데에 낀 빈 줄도 없는 날로 본다
    if not len(df) or not os.path.exists(path): return df, []
    try: old = pd.read_csv(path, index_col=0).iloc[-days:]
    except Exception: return df, []
    if "Close" not in old.columns: return df, []
    have = {_ny_day(i): k for k, i in enumerate(df.index[-days:], max(0, len(df) - days))}
    old = old[pd.to_numeric(old["Close"], errors="coerce") > 0]; was = [_ny_day(i) for i in old.index]
    first = min(have); add, got = [], []
    for k, day in enumerate(was):
        if day in have or day < since or day < first: continue
        near = next((j for j in range(k - 1, -1, -1) if was[j] in have), None)            # 바로 앞의 겹치는 날로 단위를 맞춰 본다
        if near is None: continue
        o, n = old.iloc[near], df.iloc[have[was[near]]]
        if abs(float(n["Close"]) / float(o["Close"]) - 1) > 0.005: continue
        row = old.iloc[k].reindex(df.columns)
        if "Adj Close" in df.columns and float(o.get("Adj Close") or 0) > 0:
            row["Adj Close"] = float(row["Adj Close"]) * float(n["Adj Close"]) / float(o["Adj Close"])
        add.append(row); got.append(day)
    if not add: return df, []
    tz = getattr(df.index, "tz", None)
    idx = pd.DatetimeIndex([pd.Timestamp(d, tz=tz) for d in got], name=df.index.name)
    more = pd.DataFrame([r.values for r in add], index=idx, columns=df.columns).apply(pd.to_numeric, errors="coerce")
    return pd.concat([df, more]).sort_index(), got

def _quote_meta(t):
    try:
        j = _get(f"https://query2.finance.yahoo.com/v8/finance/chart/{t}?range=5d&interval=1d", headers=UA_BROWSER, tries=2, timeout=(6, 15)).json()
        return j["chart"]["result"][0]["meta"]
    except Exception:
        return {}

def fetch_yahoo(d, st):
    import yfinance as yf
    for t in YAHOO:
        key = "yahoo:" + t
        try:
            df = None
            for k in range(3):
                try:
                    df = yf.Ticker(t).history(period="max", auto_adjust=False, actions=True)
                    if len(df): break
                except Exception:
                    pass
                time.sleep(3 * (k + 1))
            if df is None or len(df) < 50: raise RuntimeError("empty")
            # 2026-12-22: 지수(^)도 조기 폐장일엔 ETF와 같이 일찍 끝난다(12-24 13:00). 예전 16:20 기준이면 그날 낮 계산에서 VIX·S&P500이 하루 뒤처졌다.
            df = drop_open_bar(df, us_equity=not any(c in t for c in "=-"))
            path = os.path.join(d, f"yf_{_fname(t)}.csv")
            back = []
            if not any(c in t for c in "=-"): df, back = fill_gaps(path, df)      # 마감 값을 채우기 전에: 전날 줄이 있어야 하루 등락이 맞다
            if back: print(f"  yahoo {t}: {', '.join(back)} 줄이 비어 앞서 받은 값으로 되살림", flush=True)
            filled = None
            # 미국 상장 ETF·주식만(지수·선물·코인은 마감 시각이 달라 채우지 않음). 마지막 거래일 줄이 빠진 종목만 한 번 더 묻는다.
            if not any(c in t for c in "^=-") and str(df.index[-1])[:10] < last_session_day():
                meta = _quote_meta(t)
                if str(meta.get("instrumentType") or "ETF").upper() in ("ETF", "EQUITY", "MUTUALFUND"):
                    df, filled = fill_last_close(df, meta)
            df.index.name = "Date"
            df = keep_history(path, df)
            df.to_csv(path + ".tmp"); os.replace(path + ".tmp", path)      # 도중에 끊겨도 반쪽 파일이 남지 않게
            st.ok(key, str(df.index[-1])[:10], note=f"{filled} 종가는 야후 마감 가격(일봉 줄이 아직 빔)" if filled else None)
        except Exception as e:
            st.fail(key, e)
        time.sleep(0.4)

def fetch_nasdaq(d, st):
    start = (pd.Timestamp.today() - pd.Timedelta(days=400)).strftime("%Y-%m-%d"); end = pd.Timestamp.today().strftime("%Y-%m-%d")
    bad = 0
    # Give symbols skipped last time the first chance after a partial outage.
    # The sequence is frozen before fetching; one failure ends the attempt.
    order = sorted(ETFS, key=lambda t: (
        st.s.get("nasdaq:" + t, {}).get("last_error") != "skipped: nasdaq unreachable",
        st.s.get("nasdaq:" + t, {}).get("last_attempted", ""),
    ))
    for t in order:
        key = "nasdaq:" + t
        if bad >= 1:                      # 2026-12-18: 나스닥이 응답하지 않으면 종목마다 2분씩 기다려 받기 단계 전체(25분)를 다 써 버렸다.
            # 2026-12-22: 12-17부터 계속 답이 없어 한 종목만 두드려 본다(다시 열리면 저절로 세 번째 대조 출처가 된다). 대조는 close_backup.py가 맡는다.
            st.fail(key, "skipped: nasdaq unreachable"); continue
        attempted = pd.Timestamp.now("UTC").isoformat(timespec="seconds")
        try:
            j = _get(f"https://api.nasdaq.com/api/quote/{t}/historical?assetclass=etf&fromdate={start}&limit=9999&todate={end}", headers=UA_BROWSER, tries=2, timeout=(6, 15)).json()
            x = pd.DataFrame(j["data"]["tradesTable"]["rows"]); x["date"] = pd.to_datetime(x["date"])
            for c in ["close", "open", "high", "low"]:
                x[c] = x[c].astype(str).str.replace("$", "", regex=False).str.replace(",", "", regex=False).astype(float)
            x = x.set_index("date").sort_index()[["close", "open", "high", "low"]]
            x.to_csv(os.path.join(d, f"nasdaq_{t}.csv")); st.ok(key, x.index[-1].date()); bad = 0
        except Exception as e:
            st.fail(key, e); bad += 1
        with st._lock:
            st.s[key]["last_attempted"] = attempted
        time.sleep(1.0)

def fetch_close2(d, st):
    """2026-12-21: 나스닥이 응답하지 않는 날에도 종가를 대조할 수 있게, 키 없이 쓰는 보조 출처 여러 곳에 같은 종가를 묻는다(gridlab/data/close_backup.py)."""
    from gridlab.data.close_backup import fetch_close_backups
    from gridlab.data.price_guard import DRIVERS
    fetch_close_backups(d, st, ETFS + [t for t in DRIVERS if t not in ETFS], _get, UA_BROWSER)

def parse_fred_api(payload):
    """api.stlouisfed.org 의 observations 응답을 fredgraph.csv 와 같은 date,value 표로 바꾼다(빈 값 '.' 은 버린다)."""
    x = pd.DataFrame([(o["date"], o["value"]) for o in payload["observations"]], columns=["date", "value"])
    x["value"] = pd.to_numeric(x["value"], errors="coerce")
    return x.dropna().reset_index(drop=True)

def fetch_fred(d, st, workers=6):
    """2026-12-18: FRED는 계열 하나에 8~10초씩 걸려(서버가 느림) 64개를 차례로 받으면 10분이 넘었다. 6개씩 동시에 받는다(약 2분)."""
    from concurrent.futures import ThreadPoolExecutor
    def one(s):
        key = "fred:" + s
        try:
            x = None; via = None
            if api_key and not api_off:
                # 2026-12-21: 공식 API(무료 열쇠). 열쇠 없는 그래프 주소는 12-19부터 GitHub 실행기에 403을 준다(64개 중 1~8개만 성공).
                # 열쇠는 주소에 들어가므로 오류 글에는 주소를 남기지 않는다(_get 은 상태 코드·오류 종류만 돌려준다).
                try:
                    x = parse_fred_api(_get(f"https://api.stlouisfed.org/fred/series/observations?series_id={s}&api_key={api_key}&file_type=json", tries=2, timeout=(8, 60)).json())
                    if len(x) < 5: raise RuntimeError("too few rows")
                    via = "FRED API"
                except Exception as e:
                    x = None; api_errors.append(str(e)[:40] if isinstance(e, RuntimeError) else type(e).__name__)
                    if len(api_errors) >= 6 and not api_seen: api_off.append(True)      # 처음 여섯 번이 모두 실패면 열쇠가 틀렸거나 막힌 것: 나머지는 예전 길로만
            if x is None:
                r = _get(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={s}", timeout=(8, 60))
                x = pd.read_csv(io.StringIO(r.text))
                x.columns = ["date", "value"]; x["value"] = pd.to_numeric(x["value"], errors="coerce"); x = x.dropna()
                if len(x) < 5: raise RuntimeError("too few rows")
            else: api_seen.append(s)
            path = os.path.join(d, f"fred_{s}.csv")
            if s in ("DGS2", "DGS10", "T10Y2Y", "T10Y3M") and os.path.exists(path):
                previous = pd.read_csv(path)
                if len(previous) and str(previous["date"].iloc[-1]) > str(x["date"].iloc[-1]):
                    # Keep the newer cache and its provenance; an older release is not a network error.
                    st.ok(key, previous["date"].iloc[-1], "Retained newer nominal observation; FRED release was older")
                    return
            x.to_csv(path, index=False); st.ok(key, x["date"].iloc[-1], via)
        except Exception as e:
            st.fail(key, e)
    api_key = re.sub(r"[^0-9a-z]", "", os.environ.get("FRED_API_KEY", ""))       # 32자 소문자·숫자. 붙여 넣다 섞인 빈칸·줄바꿈은 버린다
    api_seen = []; api_errors = []; api_off = []
    with ThreadPoolExecutor(workers) as ex: list(ex.map(one, FRED))
    if api_key:
        print(f"  fred api: {len(api_seen)}/{len(FRED)} via key" + (f", errors {sorted(set(api_errors))[:4]}" if api_errors else ""), flush=True)
    _refresh_treasury_rates(d, st)


def _refresh_treasury_rates(d, st, now=None):
    from .treasury import SERIES, append_confirmed, month_urls, parse_month
    now = now if now is not None else pd.Timestamp.now(tz=NY)
    today = now.astimezone(NY).date()
    obs = {symbol: {} for symbol in SERIES}
    for url in month_urls(today):
        try:
            monthly = parse_month(_get(url, tries=1, timeout=(5, 15)).content, url[-6:], today)
            for symbol in SERIES:
                obs[symbol].update(monthly[symbol])
        except Exception as e:
            print(f"US Treasury nominal feed {url[-6:]}: {type(e).__name__}", flush=True)
    for symbol in SERIES:
        path = os.path.join(d, f"fred_{symbol}.csv")
        try:
            existing = pd.read_csv(path, dtype={"date": str})
            updated = append_confirmed(existing, obs[symbol], today)
            if updated is None:
                continue
            tmp = path + ".treasury.tmp"
            updated.to_csv(tmp, index=False)
            os.replace(tmp, path)
            key = "fred:" + symbol
            prior = st.s.get(key, {})
            st.ok(key, updated["date"].iloc[-1],
                  "US Treasury nominal CMT append; FRED "
                  + ("latest available observation was older" if prior.get("ok")
                     else f"request failed ({prior.get('last_error', 'unknown')})"))
        except Exception as e:
            print(f"US Treasury {symbol}: {type(e).__name__}; kept prior data", flush=True)


def fetch_japan_cpi(d, st, today=None):
    from datetime import date
    from urllib.parse import urlsplit
    from gridlab.data.japan_cpi import CACHE, HOST, LISTING, SOURCE, csv_url, parse_rates

    today = today or pd.Timestamp.now(tz="UTC").date()
    key = "estat:cpi:JPN"
    path = os.path.join(d, CACHE)
    try:
        def read(url):
            response = _get(url, tries=1, timeout=(5, 18))
            if not response.url.startswith(HOST + "/") or urlsplit(response.url).hostname != "www.e-stat.go.jp":
                raise ValueError("Unexpected e-Stat redirect")
            return response.content
        listing = read(LISTING)
        if len(listing) > 1_000_000:
            raise ValueError("Unexpected e-Stat listing size")
        url = csv_url(listing.decode("utf-8-sig"))
        period, rate = parse_rates(read(url), today)
        if (today.year - period.year) * 12 + today.month - period.month > 2:
            raise ValueError(f"Japan CPI observations stale: {period:%Y-%m}")
        if os.path.exists(path):
            last = pd.read_csv(path, dtype=str).iloc[0]
            if date.fromisoformat(last["month"]) >= period:
                if last["month"] == period.isoformat() and float(last["yoy"]) == float(rate):
                    st.ok(key, period.strftime("%Y-%m"), SOURCE)
                    return
                raise ValueError("Unexpected revision or older Japan CPI month; kept first verified value")
        tmp = path + ".tmp"
        pd.DataFrame([dict(month=period.isoformat(), yoy=str(rate), observed=today.isoformat())]).to_csv(tmp, index=False)
        os.replace(tmp, path)
        st.ok(key, period.strftime("%Y-%m"), SOURCE)
    except Exception as exc:
        st.fail(key, exc)


def fetch_oecd(d, st):
    # 광의통화(MABM, 자국통화 XDC). 키는 9칸이어야 한다.
    for nm, flow, key_tpl in (("money", "OECD.SDD.STES,DSD_STES@DF_MONAGG,", "{a}.M.MABM......"),
                              ("cpi", "OECD.SDD.TPS,DSD_PRICES@DF_PRICES_ALL,", "{a}.M..CPI.PA._T..GY")):
        frames = []
        for a in OECD_AREAS:
            try:
                r = _get(f"https://sdmx.oecd.org/public/rest/data/{flow}/{key_tpl.format(a=a)}?startPeriod=1990-01&format=csvfile", timeout=(8, 60))
                frames.append(pd.read_csv(io.StringIO(r.text))); st.ok(f"oecd_{nm}:{a}", frames[-1]["TIME_PERIOD"].max())
            except Exception as e:
                st.fail(f"oecd_{nm}:{a}", e)
            time.sleep(2.0)
        if frames:
            pd.concat(frames).to_csv(os.path.join(d, f"oecd_{nm}.csv"), index=False)
    fetch_japan_cpi(d, st)


def fetch_ecb(d, st):
    # HICP: 2026년 불가리아 가입 뒤 옛 ICP U2 계열이 2025-12에서 멈춤 → 새 HICP 데이터셋(I10)을 먼저, 옛 계열로 앞부분을 이어 붙임
    series = {"M3": ["BSI/M.U2.Y.V.M30.X.1.U2.2300.Z01.E"], "M2": ["BSI/M.U2.Y.V.M20.X.1.U2.2300.Z01.E"],
              "HICP": ["HICP/M.I10.N.000000.4D0.ANR", "ICP/M.U2.N.000000.4.ANR"]}
    for nm, keys in series.items():
        parts, err = [], None
        for k in keys:
            try:
                r = _get(f"https://data-api.ecb.europa.eu/service/data/{k}?format=csvdata&startPeriod=1997-01")
                parts.append(pd.read_csv(io.StringIO(r.text))[["TIME_PERIOD", "OBS_VALUE"]])
            except Exception as e:
                err = e
        if parts:
            x = pd.concat(parts).drop_duplicates("TIME_PERIOD", keep="first").sort_values("TIME_PERIOD")
            x.to_csv(os.path.join(d, f"ecb_{nm}.csv"), index=False); st.ok("ecb:" + nm, x["TIME_PERIOD"].max())
        else:
            st.fail("ecb:" + nm, err)

def fetch_bis(d, st):
    frames = []
    for c in BIS_AREAS:
        try:
            r = _get(f"https://stats.bis.org/api/v2/data/dataflow/BIS/WS_CBPOL/1.0/M.{c}?format=csv&startPeriod=1995-01")
            x = pd.read_csv(io.StringIO(r.text))[["TIME_PERIOD", "OBS_VALUE"]]; x["area"] = BIS_AREAS[c]
            frames.append(x); st.ok("bis:" + c, x["TIME_PERIOD"].max())
        except Exception as e:
            st.fail("bis:" + c, e)
    if frames: pd.concat(frames).to_csv(os.path.join(d, "bis_cbpol.csv"), index=False)
    # 실질실효환율(광의, 2020=100). 한 곳이라도 실패하면 이전 파일을 그대로 둔다(나라가 빠진 파일로 덮어쓰지 않게).
    frames = []
    for c in BIS_AREAS:
        try:
            r = _get(f"https://stats.bis.org/api/v2/data/dataflow/BIS/WS_EER/1.0/M.R.B.{c}?format=csv&startPeriod=1994-01")
            x = pd.read_csv(io.StringIO(r.text))[["TIME_PERIOD", "OBS_VALUE"]]; x["area"] = BIS_AREAS[c]
            frames.append(x); st.ok("reer:" + c, x["TIME_PERIOD"].max())
        except Exception as e:
            st.fail("reer:" + c, e)
    f = os.path.join(d, "bis_reer.csv")
    if frames and (len(frames) == len(BIS_AREAS) or not os.path.exists(f)): pd.concat(frames).to_csv(f, index=False)

def fetch_cnn(d, st):
    # 정상 응답일 때만 쓴다. 막히면 우회하지 않고 자체 계산판을 쓴다.
    try:
        # 시작일을 주면 그날부터의 과거를 준다. 2026-12-08 확인: 2021-01-01은 되고 2020년 이전은 빈 응답 → 되는 가장 이른 날부터 차례로 시도.
        j = None
        for st_ in ("/2020-07-01", "/2020-10-01", "/2021-01-01", ""):
            try:
                r = _get("https://production.dataviz.cnn.io/index/fearandgreed/graphdata" + st_, headers=UA_BROWSER, tries=1 if st_ else 2)
                j = r.json(); assert "fear_and_greed" in j
                break
            except Exception:
                j = None
        if j is None: raise RuntimeError("no data")
        json.dump(j, open(os.path.join(d, "cnn_fg.json"), "w")); st.ok("cnn_fg", j["fear_and_greed"].get("timestamp", "")[:10])
    except Exception as e:
        st.fail("cnn_fg", e)

def fetch_wsts(d, st):
    try:
        page = _get("https://www.wsts.org/67/Historical-Billings-Report", headers=UA_BROWSER).text
        links = re.findall(r'href="([^"]+Historical-Billings-Report[^"]*\.xlsx)"', page)
        if not links: raise RuntimeError("no xlsx link")
        url = links[0] if links[0].startswith("http") else "https://www.wsts.org" + links[0]
        r = _get(url, headers=UA_BROWSER)
        open(os.path.join(d, "wsts_hist.xlsx"), "wb").write(r.content)
        m = re.search(r"Report-([A-Za-z]+)_?(\d{4})", url); st.ok("wsts", (m.group(1) + " " + m.group(2)) if m else url[-30:])
    except Exception as e:
        st.fail("wsts", e)

HIST = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "data_hist")
CBOE_DAILY = "https://cdn.cboe.com/data/us/options/market_statistics/daily/{}_daily_options"

def cboe_daily(start, end, cap=None, pause=0.15):
    """CBOE 일별 통계에서 주식 풋/콜 비율(평일마다 한 번 요청, 휴장일은 403/404라 건너뜀)."""
    out = {}; n = 0
    for day in pd.bdate_range(start, end):
        if cap and n >= cap: break
        n += 1
        try:
            r = requests.get(CBOE_DAILY.format(day.strftime("%Y-%m-%d")), headers=UA_BROWSER, timeout=(8, 20))
            if r.status_code != 200: continue
            v = {x.get("name"): x.get("value") for x in r.json().get("ratios", [])}.get("EQUITY PUT/CALL RATIO")
            if v not in (None, ""): out[day.strftime("%Y-%m-%d")] = float(v)
        except Exception:
            pass
        time.sleep(pause)
    return pd.Series(out, dtype=float)

def fetch_sent(d, st):
    """심리 쏠림 자료(docs/sentiment_plan.md): AAII 주간 조사, NAAIM, CBOE 주식 풋/콜, FINRA 신용 융자, 파마·프렌치 49업종 일별."""
    try:
        r = _get("https://www.aaii.com/files/surveys/sentiment.xls", headers=UA_BROWSER)
        open(os.path.join(d, "aaii_sentiment.xls"), "wb").write(r.content); st.ok("aaii")
    except Exception as e: st.fail("aaii", e)
    try:
        urls = set()
        for q in ("USE_Data", "Inception", "exposure"):
            try:
                j = _get(f"https://naaim.org/wp-json/wp/v2/media?search={q}&per_page=50&orderby=date&order=desc", headers=UA_BROWSER, tries=1).json()
                urls |= {x.get("source_url", "") for x in j if x.get("source_url", "").endswith(".xlsx") and ("USE_Data" in x.get("source_url", "") or "Inception" in x.get("source_url", ""))}
            except Exception:
                pass
        if not urls: raise RuntimeError("no xlsx")
        u = max(urls, key=lambda x: re.findall(r"(\d{4}-\d{2}-\d{2})", x)[-1] if re.findall(r"(\d{4}-\d{2}-\d{2})", x) else "")
        open(os.path.join(d, "naaim.xlsx"), "wb").write(_get(u, headers=UA_BROWSER).content); st.ok("naaim", u[-15:-5])
    except Exception as e: st.fail("naaim", e)
    try:   # 주식 풋/콜: 옛 보관 파일 두 개 + 저장소의 일별 이어 받은 것(data_hist) + 그 뒤 날짜만 새로 요청
        parts = []
        for nm, skip in (("equitypcarchive", 2), ("equitypc", 2)):
            t = _get(f"https://cdn.cboe.com/resources/options/volume_and_call_put_ratios/{nm}.csv", headers=UA_BROWSER).text
            x = pd.read_csv(io.StringIO(t), skiprows=skip); x.columns = [c.strip() for c in x.columns]
            dc = x.columns[0]; pc = [c for c in x.columns if "P/C" in c][0]
            s = pd.Series(pd.to_numeric(x[pc], errors="coerce").values, index=pd.to_datetime(x[dc].astype(str).str.strip(), errors="coerce", format="mixed")).dropna()
            parts.append(s[s.index.notna()])
        hp = os.path.join(HIST, "cboe_equity_pc_daily.csv")
        if os.path.exists(hp):
            h = pd.read_csv(hp, index_col=0, parse_dates=True).iloc[:, 0]; parts.append(h)
        old = pd.concat(parts); old = old[~old.index.duplicated(keep="last")].sort_index()
        new = cboe_daily(old.index[-1] + pd.Timedelta(days=1), pd.Timestamp.today().normalize(), cap=400)
        if len(new): new.index = pd.to_datetime(new.index)
        s = pd.concat([old, new]); s = s[~s.index.duplicated(keep="last")].sort_index()
        s.rename("equity_pc").to_csv(os.path.join(d, "cboe_equity_pc.csv")); st.ok("cboe_pc", s.index[-1].date())
        if len(new) and os.path.isdir(HIST):           # 일별로 이어 받은 부분은 저장소에도 남긴다(매일 실행이 커밋, 다음 날은 그 뒤만 요청)
            s[s.index >= "2019-10-07"].rename("equity_pc").to_csv(hp)
    except Exception as e: st.fail("cboe_pc", e)
    try:
        page = _get("https://www.finra.org/rules-guidance/key-topics/margin-accounts/margin-statistics", headers=UA_BROWSER).text
        links = re.findall(r'href="([^"]+margin-statistics[^"]*\.xlsx)"', page)
        if not links: raise RuntimeError("no xlsx link")
        u = links[0] if links[0].startswith("http") else "https://www.finra.org" + links[0]
        open(os.path.join(d, "finra_margin.xlsx"), "wb").write(_get(u, headers=UA_BROWSER).content); st.ok("finra")
    except Exception as e: st.fail("finra", e)
    try:
        r = _get("https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/49_Industry_Portfolios_daily_CSV.zip", timeout=(8, 90))
        open(os.path.join(d, "ff49_daily.zip"), "wb").write(r.content); st.ok("ff49")
    except Exception as e: st.fail("ff49", e)

def fetch_gpr(d, st):
    """지정학 위험 지수(Caldara·Iacoviello, 월간). 긴 판 GPRH는 1900년부터."""
    try:
        r = _get("https://www.matteoiacoviello.com/gpr_files/data_gpr_export.xls", headers=UA_PLAIN, timeout=(8, 60))
        open(os.path.join(d, "gpr.xls"), "wb").write(r.content)
        x = pd.read_excel(os.path.join(d, "gpr.xls"))
        st.ok("gpr", str(x.iloc[:, 0].dropna().iloc[-1])[:10])
    except Exception as e:
        st.fail("gpr", e)

def fetch_calendars(d, st):
    for nm, url in (("fomc", "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm"), ("bea", "https://www.bea.gov/news/schedule")):
        try:
            open(os.path.join(d, f"cal_{nm}.html"), "w").write(_get(url, headers=UA_BROWSER).text); st.ok("cal:" + nm)
        except Exception as e:
            st.fail("cal:" + nm, e)
    # 2026-12-22: 물가·고용·구인 발표일. 손으로 적은 표(calendar_manual.yaml)가 2027-12에 끝난 뒤를 저절로 잇는다. 열쇠가 든 주소는 오류 글에 남기지 않는다
    key = re.sub(r"[^0-9a-z]", "", os.environ.get("FRED_API_KEY", ""))
    if not key: return
    try:
        out = {}
        for nm, rid in (("cpi", 10), ("jobs", 50), ("jolts", 192)):
            j = _get(f"https://api.stlouisfed.org/fred/release/dates?release_id={rid}&include_release_dates_with_no_data=true&sort_order=desc&limit=40&api_key={key}&file_type=json", tries=2, timeout=(8, 30)).json()
            out[nm] = sorted({str(x["date"]) for x in j["release_dates"]})
        json.dump(out, open(os.path.join(d, "cal_fred.json"), "w")); st.ok("cal:fred", max(v[-1] for v in out.values() if v))
    except Exception as e:
        st.fail("cal:fred", str(e) if isinstance(e, RuntimeError) else type(e).__name__)

def filing_habit(sub, need=3):
    """SEC 제출 목록에서 최근 실적 공시(8-K의 2.02항) 네 번이 장 시작 전이었나 마감 뒤였나. 뚜렷하지 않으면 None.
    접수 시각은 UTC. 발표 날(reportDate)과 접수 날이 다르면(다음 날 아침에 낸 회사) 그 번은 세지 않는다."""
    r = ((sub.get("filings") or {}).get("recent")) or {}
    got = []
    for form, items, at, day in zip(r.get("form") or [], r.get("items") or [], r.get("acceptanceDateTime") or [], r.get("reportDate") or []):
        if form != "8-K" or "2.02" not in str(items): continue
        try: t = pd.Timestamp(at)
        except ValueError: continue
        t = (t if t.tzinfo else t.tz_localize("UTC")).tz_convert("America/New_York")
        hm = t.hour * 60 + t.minute
        got.append(None if t.strftime("%Y-%m-%d") != str(day)[:10] else "pre" if hm < 9 * 60 + 30 else "after" if hm >= 16 * 60 else None)
        if len(got) == 4: break
    kinds = {g for g in got if g}
    return kinds.pop() if len(kinds) == 1 and sum(g is not None for g in got) >= need else None

def fetch_earnings(d, st):
    """주요 기업(config/companies.yaml 후보)의 다음 실적 발표일. 결과: earn_dates.json
    · 야후(yfinance calendar): 회사별 다음 발표일. 날짜가 둘(범위)이면 회사가 아직 확정하지 않은 추정.
    · SEC 제출 목록: 장 시작 전/마감 뒤 가운데 늘 어느 쪽이었나(최근 네 번). 2026-12-22: 예전에는 나스닥 실적 달력에서 받았는데
      12-17부터 답이 없어 홈에 알림이 계속 떴고, 확정 전인 회사는 나스닥의 낡은 날짜가 남았다. 그래서 출처를 바꿨다.
    실패한 쪽은 이전에 받은 것을 쓴다(지난 날짜는 화면 만들 때 걸러짐)."""
    out = dict(fetched_at=pd.Timestamp.now("UTC").isoformat(timespec="minutes"), yahoo={}, habit={})
    with st._lock: st.s.pop("earn:nasdaq", None)           # 뺀 출처의 옛 실패 기록이 남아 알림이 되지 않게
    try:
        import yfinance as yf
        for t in COMPANIES:
            try:
                cal = yf.Ticker(t).calendar or {}
                ds = [str(x)[:10] for x in (cal.get("Earnings Date") or []) if x is not None]
                if ds: out["yahoo"][t] = sorted(set(ds))
            except Exception:
                pass
            time.sleep(0.3)
        if out["yahoo"]: st.ok("earn:yahoo", pd.Timestamp.now("UTC").date())
        else: st.fail("earn:yahoo", "no dates")
    except Exception as e:
        st.fail("earn:yahoo", e)
    n = 0; err = None
    for t, v in COMPANIES.items():
        try:
            h = filing_habit(_get(f"https://data.sec.gov/submissions/CIK{int(v['cik']):010d}.json", headers=UA_SEC, tries=2, timeout=(8, 30)).json())
            n += 1
            if h: out["habit"][t] = h
        except Exception as e:
            err = e
            if n == 0 and t != next(iter(COMPANIES)): break       # 앞의 두 회사가 모두 실패하면 이번에는 그만둔다
        time.sleep(0.25)
    if n: st.ok("earn:sec", pd.Timestamp.now("UTC").date(), f"{len(out['habit'])}/{n}")
    else: st.fail("earn:sec", err)
    f = os.path.join(d, "earn_dates.json")
    try: prev = json.load(open(f)) if os.path.exists(f) else {}
    except Exception: prev = {}
    out["habit"] = {**(prev.get("habit") or {}), **out["habit"]}
    if not out["yahoo"] and prev.get("yahoo"): out["yahoo"] = prev["yahoo"]; out["yahoo_old"] = True
    if out["yahoo"] or out["habit"]:
        json.dump(out, open(f, "w"), indent=1)

def fetch_news(d, st):
    """뉴스 제목·링크·시각만 모은다(본문은 받지 않음). 결과: news_raw.json"""
    import xml.etree.ElementTree as ET
    from email.utils import parsedate_to_datetime
    items = []
    for fid, url in NEWS_FEEDS:
        key = "news:" + fid
        try:
            r = _get(url)
            if len(r.content) > 3_000_000 or b"<!ENTITY" in r.content or b"<!DOCTYPE" in r.content[:300]: raise RuntimeError("unexpected feed")
            n = 0; newest = None
            for rank, it in enumerate(ET.fromstring(r.content).findall(".//item")[:80]):
                title = " ".join(re.sub(r"<[^>]{1,40}>", "", it.findtext("title") or "").split()); link = (it.findtext("link") or "").strip(); src = " ".join((it.findtext("source") or "").split())
                try: ts = parsedate_to_datetime(it.findtext("pubDate") or "")
                except Exception: continue
                if ts.tzinfo is None or not title or not link.startswith("https://"): continue
                if src and title.endswith(" - " + src): title = title[: -len(src) - 3]
                iso = pd.Timestamp(ts).tz_convert("UTC").strftime("%Y-%m-%dT%H:%M:%SZ")
                items.append(dict(f=fid, t=title[:160], u=link[:700], s=src[:40], ts=iso, r=rank)); n += 1
                newest = iso if newest is None or iso > newest else newest
            if n == 0: raise RuntimeError("no items")
            st.ok(key, newest)
        except Exception as e:
            st.fail(key, e)
        time.sleep(0.5)
    if items: json.dump(items, open(os.path.join(d, "news_raw.json"), "w"), ensure_ascii=False)

def fetch_edgar(d, st):
    """SEC EDGAR 공시 원자료(companyfacts)에서 필요한 항목만 남겨 저장. 결과: edgar_<티커>.json"""
    for t, v in COMPANIES.items():
        key = "edgar:" + t
        try:
            j = _get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{int(v['cik']):010d}.json", headers=UA_SEC, timeout=(8, 60)).json()
            g = j.get("facts", {}).get("us-gaap", {}); out = {}
            for tg in EDGAR_TAGS:
                rows = []
                for unit, arr in (g.get(tg, {}).get("units", {}) or {}).items():
                    if unit not in ("USD", "USD/shares", "shares"): continue
                    rows += [dict(start=x.get("start"), end=x["end"], val=x["val"], filed=x.get("filed"), form=x.get("form")) for x in arr if x.get("start") and x.get("filed")]
                if rows: out[tg] = rows
            if not out: raise RuntimeError("no facts")
            json.dump(dict(name=j.get("entityName"), facts=out), open(os.path.join(d, f"edgar_{t}.json"), "w"))
            st.ok(key, max(x["end"] for r in out.values() for x in r))
        except Exception as e:
            st.fail(key, e)
        time.sleep(0.4)

# 2026-12-18: 출처들을 차례로 받으면 느린 곳(FRED 10분, 응답 없는 나스닥 20분+) 하나가 뒤의 출처를 모두 막았다.
# 서로 다른 서버끼리는 동시에 받는다. 같은 서버(야후끼리, 나스닥끼리)는 한 줄에 두어 차단을 피한다.
FETCH_LANES = [["yahoo", "earn"], ["fred"], ["nasdaq"], ["close2"], ["cnn", "oecd", "ecb", "bis", "wsts", "gpr", "cal", "news", "edgar", "sent"]]

def fetch_all(d, parts=None):
    from concurrent.futures import ThreadPoolExecutor
    os.makedirs(d, exist_ok=True); st = Status(d)
    jobs = dict(yahoo=fetch_yahoo, nasdaq=fetch_nasdaq, close2=fetch_close2, fred=fetch_fred, oecd=fetch_oecd, ecb=fetch_ecb, bis=fetch_bis, cnn=fetch_cnn, wsts=fetch_wsts, gpr=fetch_gpr, cal=fetch_calendars, earn=fetch_earnings, news=fetch_news, edgar=fetch_edgar, sent=fetch_sent)
    lanes = [[k for k in lane if k in jobs and (not parts or k in parts)] for lane in FETCH_LANES]
    lanes.append([k for k in jobs if not any(k in l for l in FETCH_LANES) and (not parts or k in parts)])
    def run_lane(lane):
        for k in lane:
            t = time.time()
            try: jobs[k](d, st)
            except Exception as e: print(f"  fetch {k}: error {type(e).__name__}", flush=True)
            st.save()
            print(f"  fetch {k}: {time.time()-t:.0f}s", flush=True)
    t0 = time.time()
    with ThreadPoolExecutor(len(lanes)) as ex: list(ex.map(run_lane, [l for l in lanes if l] or [[]]))
    print(f"  fetch all: {time.time()-t0:.0f}s", flush=True)
    from gridlab.data.price_guard import settle
    settle(d, st, {t: int(v.get("L") or 1) for t, v in _TCFG.items()}); st.save()
    bad = [k for k, v in st.s.items() if not v.get("ok")]
    print(f"  fetch done, failed: {bad if bad else 'none'}", flush=True)
    return st.s

if __name__ == "__main__":
    import sys
    fetch_all(sys.argv[1] if len(sys.argv) > 1 else "data_raw", sys.argv[2].split(",") if len(sys.argv) > 2 else None)
