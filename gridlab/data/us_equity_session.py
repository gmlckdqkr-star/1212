"""Regular US equity sessions for the published NYSE calendar, 2026–2028.

Source: https://www.nyse.com/trade/hours-calendars
Outside the published range use the previous weekday/16:00 behavior.
"""
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

NY = ZoneInfo("America/New_York")
_CLOSED = frozenset(date.fromisoformat(s) for s in """
2026-01-01 2026-01-19 2026-02-16 2026-04-03 2026-05-25 2026-06-19 2026-07-03 2026-09-07 2026-11-26 2026-12-25
2027-01-01 2027-01-18 2027-02-15 2027-03-26 2027-05-31 2027-06-18 2027-07-05 2027-09-06 2027-11-25 2027-12-24
2028-01-17 2028-02-21 2028-04-14 2028-05-29 2028-06-19 2028-07-04 2028-09-04 2028-11-23 2028-12-25
""".split())
_EARLY = frozenset(date.fromisoformat(s) for s in """
2026-11-27 2026-12-24 2027-11-26 2028-07-03 2028-11-24
""".split())
_ONE_DAY = timedelta(days=1)


def regular_close(day):
    if day.weekday() >= 5 or day in _CLOSED:
        return None
    return datetime.combine(day, time(13 if day in _EARLY else 16), NY)


def cutoff(day):
    close = regular_close(day)
    return close + timedelta(minutes=20) if close is not None else None


def _session(now, direction):
    if now.tzinfo is None:
        raise ValueError("Expected a timezone-aware clock")
    now = now.astimezone(NY)
    day = now.date()
    while True:
        limit = cutoff(day)
        if limit is not None and (limit <= now if direction < 0 else limit > now):
            return day, limit
        day += direction * _ONE_DAY


def latest_session(now):
    return _session(now, -1)


def next_cutoff(now):
    return _session(now, 1)[1]


def next_due(day):
    """UTC ISO time when the session after `day` is over and its close can be calculated.

    The app compares its own clock with this, so holidays and early closes never look like an outage."""
    nxt = day + _ONE_DAY
    while cutoff(nxt) is None:
        nxt += _ONE_DAY
    return cutoff(nxt).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def late_after(day):
    """UTC ISO time when data still at `day` has missed one whole session: the second close after `day`.

    A run that is a few hours late fixes itself (nine scheduled tries a day), so the app stays quiet until then."""
    nxt = day + _ONE_DAY
    while cutoff(nxt) is None:
        nxt += _ONE_DAY
    return next_due(nxt)
