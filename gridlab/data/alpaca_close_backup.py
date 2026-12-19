"""Fetch same-session raw US consolidated closes as a cross-check only."""
import csv
from datetime import datetime, date, time, timedelta, timezone
import json
import math
import os
from pathlib import Path
import sys
from zoneinfo import ZoneInfo
from urllib.request import Request, urlopen
from urllib.parse import urlencode

NY = ZoneInfo("America/New_York")

def rows_for_day(payload, day):
    out = {}
    for symbol, bars in (payload.get("bars") or {}).items():
        closes = []
        for bar in bars:
            try:
                stamp = datetime.fromisoformat(bar["t"].replace("Z", "+00:00"))
                local = stamp.astimezone(NY)
                if stamp.tzinfo and local.date().isoformat() == day and local.time() == time():
                    closes.append(float(bar["c"]))
            except (ValueError, TypeError, KeyError, AttributeError):
                continue
        if len(closes) == 1 and math.isfinite(closes[0]) and closes[0] > 0:
            out[symbol] = closes[0]
    return out

def apply_backup(check, backup, symbol, expected, primary):
    from decimal import Decimal, InvalidOperation
    if check.get("status") not in {"missing", "stale", "unavailable"}:
        return check
    if not isinstance(backup, dict) or backup.get("asof") != expected or check.get("primary_date") != expected:
        return check
    try:
        second = Decimal(str(backup["closes"][symbol]))
        first = Decimal(str(primary))
        if any(not p.is_finite() or p <= 0 for p in (first, second)):
            return check
        tolerance = min(Decimal("0.01"), min(first, second) * Decimal("0.001"))
        return dict(check, status="matched" if abs(first - second) <= tolerance else "mismatch",
                    secondary_date=expected, provider="alpaca_sip", nasdaq_status=check.get("status"))
    except (InvalidOperation, KeyError, TypeError):
        return check

def main(raw, output):
    import yaml
    key, secret = os.getenv("APCA_API_KEY_ID"), os.getenv("APCA_API_SECRET_KEY")
    out = Path(output)
    out.unlink(missing_ok=True)
    if not key or not secret:
        print("SIP backup not configured")
        return
    tickers = list(yaml.safe_load(Path("config/tickers.yaml").read_text()))
    with (Path(raw) / "yf_SPY.csv").open() as fh:
        day = date.fromisoformat(list(csv.reader(fh))[-1][0][:10])
    start = datetime.combine(day, time(), NY)
    end = min(start + timedelta(days=1) - timedelta(seconds=1),
              datetime.now(timezone.utc) - timedelta(minutes=16))
    if end < datetime.combine(day, time(16,20), NY):
        print("SIP backup waiting for a closed session")
        return
    url = "https://data.alpaca.markets/v2/stocks/bars?" + urlencode(dict(
        symbols=",".join(tickers), timeframe="1Day", feed="sip",
        adjustment="raw", start=start.isoformat(), end=end.isoformat(), limit=1000))
    req = Request(url, headers={"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret})
    try:
        with urlopen(req, timeout=15) as response:
            payload = json.load(response)
        if payload.get("next_page_token"):
            raise ValueError("unexpected pagination")
        closes = rows_for_day(payload, day.isoformat())
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(dict(asof=day.isoformat(), closes=closes)), encoding="utf-8")
        print(f"SIP backup: {len(closes)}/{len(tickers)} symbols for {day}")
    except Exception as exc:
        print(f"SIP backup unavailable: {type(exc).__name__} ({getattr(exc, 'code', 'no status')})")
        raise SystemExit(1) from None

if __name__ == "__main__":
    main(*sys.argv[1:])
