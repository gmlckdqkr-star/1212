"""Validate two unadjusted closing prices from the same market session."""
import csv
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path


def _price(value):
    p = Decimal(str(value))
    if not p.is_finite() or p <= 0:
        raise ValueError("invalid close")
    return p


def _same(a, b):
    # Allow one cent for source rounding, capped at 0.10% for low-priced ETFs.
    return abs(a - b) <= min(Decimal("0.01"), min(a, b) * Decimal("0.001"))


def backup_close(path, expected, primary_close, order=("cnbc", "tradingview")):
    """Check the primary close against keyless backup sources (gridlab/data/close_backup.py).

    Returns None when the backups prove nothing, so the caller keeps the Nasdaq result.
    matched  : at least one backup has the same close for the same session, and no larger group says otherwise.
    mismatch : two or more backups agree with each other and differ from the primary.
    One backup alone differing is not called a mismatch: a single new source can be wrong itself.
    """
    try:
        primary = _price(primary_close)
        seen = {}
        with open(path, newline="", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                if date.fromisoformat(row["date"]).isoformat() == expected and row.get("provider"):
                    seen[row["provider"]] = _price(row["close"])
    except (OSError, KeyError, ValueError, InvalidOperation, csv.Error):
        return None
    names = [p for p in order if p in seen] + sorted(p for p in seen if p not in order)
    agree = [p for p in names if _same(primary, seen[p])]
    base = dict(primary_date=expected, secondary_date=expected, checked=names)
    # 2026-12-22: the primary plus one backup must not outvote two or more backups that agree on another price.
    groups = [[q for q in names if _same(seen[p], seen[q])] for p in names if p not in agree]
    other = max(groups, key=len, default=[])
    if agree and len(agree) + 1 > len(other):
        return dict(base, status="matched", provider=agree[0], agree=agree)
    if len(other) >= 2 and (agree or len(other) == len(names)):
        return dict(base, status="mismatch", provider=other[0], agree=agree, other=float(seen[other[0]]))
    return None


def backup_seen(path, expected):
    """What each backup source last said, for the published record when nothing could be confirmed."""
    seen = {}
    try:
        with open(path, newline="", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                day = date.fromisoformat(row["date"]).isoformat()
                if day <= expected and row.get("provider") and day >= seen.get(row["provider"], [""])[0]:
                    seen[row["provider"]] = [day, float(_price(row["close"]))]
    except (OSError, KeyError, ValueError, InvalidOperation, csv.Error):
        return {}
    return seen


def compare_close(path, expected, primary_date, primary_close, *, source_ok):
    result = dict(status="missing", primary_date=primary_date, secondary_date=None)
    if primary_date != expected:
        return dict(result, status="primary_stale")
    try:
        primary = _price(primary_close)
        if not Path(path).is_file():
            return result
        rows = {}
        with open(path, newline="", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                day = date.fromisoformat(row["date"]).isoformat()
                if day <= expected:
                    if day in rows:
                        raise ValueError("duplicate session")
                    rows[day] = row["close"]
        result["secondary_date"] = max(rows, default=None)
        if expected not in rows:
            return dict(result, status="stale" if rows else "missing")
        if source_ok is not True:
            return dict(result, status="unavailable")
        other = _price(rows[expected])
        return dict(result, status="matched") if _same(primary, other) else dict(result, status="mismatch", other=float(other))
    except (OSError, KeyError, ValueError, InvalidOperation, csv.Error):
        return dict(result, status="invalid")
