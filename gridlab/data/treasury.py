"""Keyless, bounded append from US Treasury nominal constant-maturity rates."""
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
import xml.etree.ElementTree as ET

import pandas as pd

URL = "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/pages/xml"
SERIES = ("DGS2", "DGS10", "T10Y2Y", "T10Y3M")


def month_urls(today):
    month = today.replace(day=1)
    for day in (month - timedelta(days=1), month):
        yield f"{URL}?data=daily_treasury_yield_curve&field_tdr_date_value_month={day:%Y%m}"


def parse_month(payload, month, through):
    if not 0 < len(payload) <= 1_000_000:
        raise ValueError("Unexpected Treasury payload size")
    out = {s: {} for s in SERIES}
    seen = set()
    for item in ET.fromstring(payload).findall(".//{*}properties"):
        row = {node.tag.split("}")[-1]: node.text for node in item}
        day = date.fromisoformat(row["NEW_DATE"][:10])
        if day.strftime("%Y%m") != month or day in seen:
            raise ValueError("Wrong month or duplicate Treasury date")
        seen.add(day)
        if day > through or day.weekday() >= 5:
            continue
        def val(key):
            try:
                result = Decimal(row.get(key) or "")
                return result if result.is_finite() and -5 <= result <= 30 else None
            except InvalidOperation:
                return None
        two, ten, three = (val(k) for k in ("BC_2YEAR", "BC_10YEAR", "BC_3MONTH"))
        for symbol, value in zip(SERIES, (two, ten,
                None if ten is None or two is None else ten - two,
                None if ten is None or three is None else ten - three)):
            if value is not None:
                out[symbol][day.isoformat()] = float(value)
    return out


def append_confirmed(history, observations, through):
    """Never replace prior rows or create an unanchored short history."""
    if list(history.columns) != ["date", "value"] or len(history) < 5:
        return None
    dates = history["date"].astype(str)
    if dates.duplicated().any() or not dates.is_monotonic_increasing:
        return None
    last = date.fromisoformat(dates.iloc[-1])
    if not 0 <= (through - last).days <= 40:
        return None
    overlap = [(d, v) for d, v in zip(dates, history["value"]) if
               (last - timedelta(days=14)).isoformat() <= d <= last.isoformat() and d in observations]
    if len(overlap) < 2 or any(not abs(float(v) - observations[d]) <= 0.005 for d, v in overlap):
        return None
    additions = sorted((d, v) for d, v in observations.items() if last.isoformat() < d <= through.isoformat())
    if not additions or additions[-1][0] < (through - timedelta(days=5)).isoformat():
        return None
    return pd.concat([history, pd.DataFrame(additions, columns=["date", "value"])], ignore_index=True)
