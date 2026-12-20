"""Keyless backup sources for the same-session close cross-check.

Why (2026-12-21): the only second source, api.nasdaq.com, stopped answering GitHub runners on
2026-12-17 (ReadTimeout on every symbol). From then on every published snapshot had 0 of 25
closes cross-checked and the app showed "종가 미검증" on every ticker. Retrying the same host
does not help, so this module asks several unrelated public sources for the same closing price.

Each source writes rows into data_raw/close2_<TICKER>.csv (date,close,provider). Only rows for a
finished regular session are kept. gridlab/publish/close_health.backup_close() decides what the
rows prove; this file only collects them.
"""
import csv, io, json, os, re, time
from datetime import datetime, timezone, timedelta

from gridlab.data.us_equity_session import NY, latest_session

PROVIDERS = ("cnbc", "stooq", "cboe")          # order = which name is shown first when several agree
KEEP_DAYS = 30
CNBC_URL = ("https://quote.cnbc.com/quote-html-webservice/restQuote/symbolType/symbol?symbols={}"
            "&requestMethod=itv&noform=1&partnerId=2&fund=1&exthrs=1&output=json")
STOOQ_URL = "https://stooq.com/q/l/?s={}&f=sd2t2ohlcv&h&e=csv"
STOOQ_DAILY_URL = "https://stooq.com/q/d/l/?s={}.us&i=d"
# 2026-12-20 첫 실제 실행: charts/historical 은 HTTP 403(그 파일이 없을 때의 답). 같은 서버의 다른 주소를 차례로 시도한다.
CBOE_URLS = (("quotes", "https://cdn.cboe.com/api/global/delayed_quotes/quotes/{}.json"),
             ("options", "https://cdn.cboe.com/api/global/delayed_quotes/options/{}.json"),
             ("historical", "https://cdn.cboe.com/api/global/delayed_quotes/charts/historical/{}.json"))
_DAY = re.compile(r"^(\d{4}-\d{2}-\d{2})")


def _num(v):
    try:
        x = float(str(v).replace(",", "").replace("$", "").strip())
    except (TypeError, ValueError):
        return None
    return x if x == x and 0 < x < 1e7 else None


def _iso_day(v):
    m = _DAY.match(str(v or "").strip())
    if not m:
        return None
    try:
        datetime.strptime(m.group(1), "%Y-%m-%d")
    except ValueError:
        return None
    return m.group(1)


def parse_cnbc(payload):
    """{TICKER: (session day, last regular price)}. Quotes still inside the regular session are dropped."""
    q = payload["FormattedQuoteResult"]["FormattedQuote"]
    if isinstance(q, dict):
        q = [q]
    out = {}
    for x in q:
        if not isinstance(x, dict) or str(x.get("curmktstatus") or "").upper() == "REG_MKT":
            continue
        day = _iso_day(x.get("last_time"))
        if day is None and str(x.get("last_time_msec") or "").isdigit():
            day = datetime.fromtimestamp(int(x["last_time_msec"]) / 1000, NY).date().isoformat()
        price = _num(x.get("last"))
        sym = str(x.get("symbol") or "").upper()
        if sym and day and price is not None:
            out[sym] = (day, price)
    return out


def parse_stooq(text):
    """{TICKER: (day, close)} from the light quote CSV (Symbol,Date,Time,Open,High,Low,Close,Volume)."""
    out = {}
    for row in csv.DictReader(io.StringIO(text)):
        sym = str(row.get("Symbol") or "").upper()
        day = _iso_day(row.get("Date")); price = _num(row.get("Close"))
        if sym.endswith(".US") and day and price is not None:
            out[sym[:-3]] = (day, price)
    return out


def parse_stooq_daily(text):
    """[(day, close)] from the per-symbol daily CSV (Date,Open,High,Low,Close,Volume)."""
    out = []
    for row in list(csv.DictReader(io.StringIO(text)))[-15:]:
        day = _iso_day(row.get("Date")); price = _num(row.get("Close"))
        if day and price is not None:
            out.append((day, price))
    return out


def parse_cboe(payload):
    """[(day, close)]: either the latest quote (data.close + data.last_trade_time) or recent daily bars."""
    rows = payload.get("data") if isinstance(payload, dict) else payload
    if isinstance(rows, dict) and ("last_trade_time" in rows or "current_price" in rows):
        day = _iso_day(rows.get("last_trade_time"))
        price = _num(rows.get("close"))
        if price is None: price = _num(rows.get("current_price"))
        return [(day, price)] if day and price is not None else []
    if isinstance(rows, dict):
        rows = rows.get("data") or rows.get("history") or []
    out = []
    for x in (rows or [])[-15:]:
        if not isinstance(x, dict):
            continue
        day = _iso_day(x.get("date")); price = _num(x.get("close"))
        if day and price is not None:
            out.append((day, price))
    return out


def merge_rows(path, new_rows, session_day):
    """Keep one row per (date, provider); drop anything after the finished session or older than KEEP_DAYS."""
    rows = {}
    if os.path.exists(path):
        try:
            with open(path, newline="", encoding="utf-8") as fh:
                for r in csv.DictReader(fh):
                    d = _iso_day(r.get("date")); c = _num(r.get("close")); p = str(r.get("provider") or "")
                    if d and c is not None and p:
                        rows[(d, p)] = c
        except (OSError, csv.Error):
            rows = {}
    for d, c, p in new_rows:
        rows[(d, p)] = c
    oldest = (datetime.strptime(session_day, "%Y-%m-%d") - timedelta(days=KEEP_DAYS)).strftime("%Y-%m-%d")
    keep = sorted((d, p, c) for (d, p), c in rows.items() if oldest <= d <= session_day)
    tmp = path + ".tmp"
    with open(tmp, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh); w.writerow(["date", "close", "provider"])
        for d, p, c in keep:
            w.writerow([d, repr(c), p])
    os.replace(tmp, path)
    return len(keep)


def _shape(text):
    """Short, harmless description of an unexpected answer for the run log."""
    return "unexpected answer: " + re.sub(r"\s+", " ", str(text)[:90])


def fetch_close_backups(d, st, tickers, get, headers, now=None, pause=0.25):
    """Ask every backup source. One source failing never stops the others."""
    now = now or datetime.now(timezone.utc)
    session_day = latest_session(now)[0].isoformat()
    found = {t: [] for t in tickers}

    def record(name, got, err=None):
        """got: {ticker: [(day, close)]}. A quote counts only for the finished session."""
        n = 0
        for t, rows in got.items():
            if t not in found:
                continue
            fresh = [(day, c, name) for day, c in rows if day <= session_day]
            found[t].extend(fresh)
            n += any(day == session_day for day, _, _ in fresh)
        if n:
            st.ok("close2:" + name, session_day, f"{n}/{len(tickers)}")
        else:
            st.fail("close2:" + name, err or "no row for " + session_day)

    # 1) CNBC: one request for all symbols
    try:
        r = get(CNBC_URL.format("|".join(tickers)), headers=headers, tries=2, timeout=(6, 20))
        try:
            got = {t: [v] for t, v in parse_cnbc(r.json()).items()}
        except (KeyError, TypeError, ValueError):
            got = {}; raise RuntimeError(_shape(r.text))
        record("cnbc", got)
    except Exception as e:
        record("cnbc", {}, e)

    def each(name, urls, parse):
        """One small file per symbol. The first address that answers for the first symbol is used for the rest;
        three failures in a row end the source for this run."""
        got = {}; bad = 0; errs = {}; chosen = None
        for t in tickers:
            if bad >= 3:
                break
            for label, url in ([chosen] if chosen else urls):
                try:
                    r = get(url.format(t if name == "cboe" else t.lower()), headers=headers, tries=1, timeout=(6, 15))
                    rows = parse(r)
                    if not rows:
                        raise RuntimeError(_shape(r.text))
                    got[t] = rows; chosen = (label, url); break
                except Exception as e:
                    errs[label] = str(e)[:60]
            bad = 0 if t in got else bad + 1
            time.sleep(pause)
        record(name, got, "; ".join(f"{k}: {v}" for k, v in errs.items()) or None)

    # 2) Stooq: one request for all symbols; if that fails, the per-symbol daily file
    try:
        r = get(STOOQ_URL.format("+".join(t.lower() + ".us" for t in tickers)), headers=headers, tries=2, timeout=(6, 20))
        got = {t: [v] for t, v in parse_stooq(r.text).items()}
        if not got:
            raise RuntimeError(_shape(r.text))
        record("stooq", got)
    except Exception:
        each("stooq", (("daily", STOOQ_DAILY_URL),), lambda r: parse_stooq_daily(r.text))

    # 3) Cboe
    each("cboe", CBOE_URLS, lambda r: parse_cboe(r.json()))

    for t in tickers:
        if found[t] or os.path.exists(os.path.join(d, f"close2_{t}.csv")):
            merge_rows(os.path.join(d, f"close2_{t}.csv"), found[t], session_day)
    return found
