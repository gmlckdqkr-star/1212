"""Keyless backup sources for the same-session close cross-check.

Why (2026-12-21): the only second source, api.nasdaq.com, stopped answering GitHub runners on
2026-12-17 (ReadTimeout on every symbol). From then on every published snapshot had 0 of 25
closes cross-checked and the app showed "종가 미검증" on every ticker. Retrying the same host
does not help, so this module asks several unrelated public sources for the same closing price.

What real runs showed (2026-12-20, GitHub runners):
  CNBC quote service       answered; 23 of 25 closes equal to Yahoo (no usable quote for GDE, RSST)
  Stooq                    404 on the multi-symbol address, an HTML page on the per-symbol file
  Cboe delayed quotes      403 on quotes/, options/ and charts/historical/
  Nasdaq chart host        403
  TradingView screener     answered; 25 of 25 closes equal to Yahoo
Stooq, Cboe and the Nasdaq chart host were removed again. That leaves two unrelated sources that
answer runners: 23 tickers are confirmed by both, GDE and RSST by TradingView (CNBC's quote for
those two is a stale one still marked as in-session, which parse_cnbc drops).

2026-12-22: stockanalysis.com was added as a standby. Its history page carries dated closes, so it also
works outside TradingView's window. It is asked for every ticker the first two could not confirm; on a
normal day it is asked for one ticker only, so the run log shows whether the standby still answers.

Each source writes rows into data_raw/close2_<TICKER>.csv (date,close,provider). Only rows for a
finished regular session are kept. gridlab/publish/close_health.backup_close() decides what the
rows prove; this file only collects them.
"""
import csv, io, json, os, re, time
from datetime import datetime, time as _clock, timezone, timedelta

from gridlab.data.us_equity_session import NY, cutoff, latest_session, regular_close

PROVIDERS = ("cnbc", "tradingview", "stockanalysis")     # order = which name is shown first when several agree
KEEP_DAYS = 30
CNBC_URL = ("https://quote.cnbc.com/quote-html-webservice/restQuote/symbolType/symbol?symbols={}"
            "&requestMethod=itv&noform=1&partnerId=2&fund=1&exthrs=1&output=json")
TV_URL = "https://scanner.tradingview.com/america/scan"
SA_URL = "https://stockanalysis.com/etf/{}/history/"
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


def parse_stockanalysis(page):
    """[(session day, close)] from the history table. The columns are read from the header row, never assumed."""
    rows = [[re.sub(r"<!--.*?-->|<[^>]+>", "", c, flags=re.S).strip() for c in re.findall(r"<t[hd]\b[^>]*>(.*?)</t[hd]>", r, re.S)]
            for r in re.findall(r"<tr\b[^>]*>(.*?)</tr>", str(page), re.S)]
    head = next((r for r in rows if "Date" in r and "Close" in r), None)
    if head is None:
        raise ValueError("no history table")
    di, ci = head.index("Date"), head.index("Close"); out = []
    for r in rows:
        if r is head or len(r) != len(head):
            continue
        try:
            day = datetime.strptime(r[di], "%b %d, %Y").date().isoformat()
        except ValueError:
            continue
        price = _num(r[ci])
        if price is not None:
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
    with st._lock:                                 # sources tried and removed must not linger in the status file as failures
        for key in [k for k in st.s if k.startswith("close2:") and k.split(":", 1)[1] not in PROVIDERS]:
            del st.s[key]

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

    # 2) TradingView screener: one request, no date in the answer, so only inside the quote window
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

    # 3) stockanalysis.com, one page per ticker: whatever is still unconfirmed, or a single health check
    short = [t for t in tickers if not any(day == session_day for day, _, _ in found[t])]
    got = {}; err = None; asked = short or list(tickers[:1])
    for i, t in enumerate(asked):
        try:
            r = get(SA_URL.format(t.lower()), headers=headers, tries=1, timeout=(6, 15))
            try:
                got[t] = parse_stockanalysis(r.text)
            except ValueError:
                raise RuntimeError(_shape(r.text))
        except Exception as e:
            err = e
            if i >= 1 and not got:                 # two misses in a row: the site is not answering this runner
                break
        if i + 1 < len(asked):
            time.sleep(pause)
    record("stockanalysis", got, err, extra=" (대기 출처 확인)" if not short else "")

    for t in tickers:
        if found[t] or os.path.exists(os.path.join(d, f"close2_{t}.csv")):
            merge_rows(os.path.join(d, f"close2_{t}.csv"), found[t], session_day)
    return found
