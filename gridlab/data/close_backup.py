"""Keyless backup sources for the same-session close cross-check.

Why (2026-12-21): the only second source, api.nasdaq.com, stopped answering GitHub runners on
2026-12-17 (ReadTimeout on every symbol). From then on every published snapshot had 0 of 25
closes cross-checked and the app showed "종가 미검증" on every ticker. Retrying the same host
does not help, so this module asks several unrelated public sources for the same closing price.

What real runs showed (2026-12-20, GitHub runners):
  CNBC quote service       answered; 23 of 25 closes equal to Yahoo (no usable quote for GDE, RSST)
  Stooq                    404 on the multi-symbol address, an HTML page on the per-symbol file
  Cboe delayed quotes      403 on quotes/, options/ and charts/historical/
Stooq and Cboe were removed again. TradingView's screener and Nasdaq's chart host were added to
cover the two tickers CNBC does not have and so that one host going quiet is not the end again.

Each source writes rows into data_raw/close2_<TICKER>.csv (date,close,provider). Only rows for a
finished regular session are kept. gridlab/publish/close_health.backup_close() decides what the
rows prove; this file only collects them.
"""
import csv, io, json, os, re, time
from datetime import datetime, time as _clock, timezone, timedelta

from gridlab.data.us_equity_session import NY, cutoff, latest_session, regular_close

PROVIDERS = ("cnbc", "nasdaq_chart", "tradingview")     # order = which name is shown first when several agree
KEEP_DAYS = 30
CNBC_URL = ("https://quote.cnbc.com/quote-html-webservice/restQuote/symbolType/symbol?symbols={}"
            "&requestMethod=itv&noform=1&partnerId=2&fund=1&exthrs=1&output=json")
NASDAQ_CHART_URL = "https://charting.nasdaq.com/data/charting/historical?symbol={}&date={}~{}&"
TV_URL = "https://scanner.tradingview.com/america/scan"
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


def parse_nasdaq_chart(payload):
    """[(day, close)] from charting.nasdaq.com (marketData rows with Date and Close)."""
    rows = payload.get("marketData") if isinstance(payload, dict) else None
    out = []
    for x in (rows or [])[-15:]:
        if not isinstance(x, dict):
            continue
        raw = str(x.get("Date") or "").strip(); day = _iso_day(raw)
        if day is None and re.match(r"^\d{1,2}/\d{1,2}/\d{4}", raw):          # 12/18/2026
            m, dd, y = raw.split()[0].split("/"); day = _iso_day(f"{y}-{int(m):02d}-{int(dd):02d}")
        price = _num(x.get("Close"))
        if day and price is not None:
            out.append((day, price))
    return out


def tradingview_query(tickers):
    return {"filter": [{"left": "name", "operation": "in_range", "right": list(tickers)}],
            "options": {"lang": "en"}, "markets": ["america"], "symbols": {"query": {"types": []}, "tickers": []},
            "columns": ["name", "close", "exchange", "type"], "range": [0, 300]}


def parse_tradingview(payload, tickers):
    """{TICKER: close}. The screener gives no session date, so the caller only asks inside quote_window()."""
    seen = {}
    for row in payload["data"]:
        d = row.get("d") or []
        if len(d) < 4 or str(d[2]).upper() == "OTC":
            continue
        name = str(d[0]).upper(); price = _num(d[1])
        if name in tickers and price is not None:
            seen.setdefault(name, []).append((str(d[3]), price))
    out = {}
    for name, rows in seen.items():
        funds = [p for kind, p in rows if kind == "fund"] or [p for _, p in rows]
        if len(set(funds)) == 1:                 # the same symbol on two exchanges with different prices proves nothing
            out[name] = funds[0]
    return out


def quote_window(now, session_day):
    """True while a quote without a date can only mean session_day's close:
    from 20 minutes after that close until pre-market trading of the next session starts (04:00 New York)."""
    day = datetime.strptime(session_day, "%Y-%m-%d").date()
    nxt = day + timedelta(days=1)
    while regular_close(nxt) is None:
        nxt += timedelta(days=1)
    return cutoff(day) <= now.astimezone(NY) < datetime.combine(nxt, _clock(4, 0), NY)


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


def _post_json(url, payload, headers, timeout=(6, 20)):
    import requests
    r = requests.post(url, json=payload, headers=headers, timeout=timeout)
    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code}")
    return r


def fetch_close_backups(d, st, tickers, get, headers, now=None, pause=0.25, post=_post_json):
    """Ask every backup source. One source failing never stops the others."""
    now = now or datetime.now(timezone.utc)
    session_day = latest_session(now)[0].isoformat()
    found = {t: [] for t in tickers}

    def record(name, got, err=None, extra=""):
        """got: {ticker: [(day, close)]}. A quote counts only for the finished session."""
        n = 0
        for t, rows in got.items():
            if t not in found:
                continue
            fresh = [(day, c, name) for day, c in rows if day <= session_day]
            found[t].extend(fresh)
            n += any(day == session_day for day, _, _ in fresh)
        if n:
            st.ok("close2:" + name, session_day, f"{n}/{len(tickers)}" + extra)
        else:
            st.fail("close2:" + name, err or "no row for " + session_day)

    # 1) CNBC: one request for all symbols
    try:
        r = get(CNBC_URL.format("|".join(tickers)), headers=headers, tries=2, timeout=(6, 20))
        try:
            payload = r.json(); parsed = parse_cnbc(payload)
        except (KeyError, TypeError, ValueError):
            raise RuntimeError(_shape(r.text))
        raw = payload["FormattedQuoteResult"]["FormattedQuote"]
        raw = {str(x.get("symbol") or "").upper(): x for x in (raw if isinstance(raw, list) else [raw]) if isinstance(x, dict)}
        gone = [t for t in tickers if parsed.get(t, ("",))[0] != session_day]
        why = "; ".join(f"{t}: " + ("no entry" if t not in raw else "/".join(str(raw[t].get(k)) for k in ("code", "last", "last_time", "curmktstatus")))
                        for t in gone[:3])
        record("cnbc", {t: [v] for t, v in parsed.items()}, extra=(" 없음 " + why)[:110] if gone else "")
    except Exception as e:
        record("cnbc", {}, e)

    # 2) Nasdaq's chart host (not the api host that stopped answering): daily bars with dates, one file per symbol
    got = {}; bad = 0; err = None
    start = (datetime.strptime(session_day, "%Y-%m-%d") - timedelta(days=10)).strftime("%Y-%m-%d")
    for t in tickers:
        if bad >= 3:                               # three failures in a row end this source for the run
            break
        try:
            r = get(NASDAQ_CHART_URL.format(t, start, session_day), headers=headers, tries=1, timeout=(6, 12))
            rows = parse_nasdaq_chart(r.json())
            if not rows:
                raise RuntimeError(_shape(r.text))
            got[t] = rows; bad = 0
        except Exception as e:
            err = e; bad += 1
        time.sleep(pause)
    record("nasdaq_chart", got, err)

    # 3) TradingView screener: one request, no date in the answer, so only inside the quote window
    if quote_window(now, session_day):
        try:
            r = post(TV_URL, tradingview_query(tickers), dict(headers, **{"Content-Type": "application/json"}))
            try:
                parsed = parse_tradingview(r.json(), set(tickers))
            except (KeyError, TypeError, ValueError, AttributeError):
                raise RuntimeError(_shape(r.text))
            if not parsed:
                raise RuntimeError(_shape(r.text))
            record("tradingview", {t: [(session_day, c)] for t, c in parsed.items()})
        except Exception as e:
            record("tradingview", {}, e)

    for t in tickers:
        if found[t] or os.path.exists(os.path.join(d, f"close2_{t}.csv")):
            merge_rows(os.path.join(d, f"close2_{t}.csv"), found[t], session_day)
    return found
