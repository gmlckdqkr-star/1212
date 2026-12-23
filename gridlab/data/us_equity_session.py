"""Regular US equity sessions for the published NYSE calendar, 2026–2028.

Source: https://www.nyse.com/trade/hours-calendars
Outside the published range the same NYSE holiday rules are applied (rule_holidays); tests check that
the rules reproduce the published 2026–2028 list exactly.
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


def _nth(year, month, weekday, n):
    """n-th given weekday of a month (n = -1: the last one)."""
    if n < 0:
        d = date(year + month // 12, month % 12 + 1, 1) - _ONE_DAY
        return d - timedelta(days=(d.weekday() - weekday) % 7)
    d = date(year, month, 1)
    return d + timedelta(days=(weekday - d.weekday()) % 7 + 7 * (n - 1))


def _easter(y):
    a, b, c = y % 19, y // 100, y % 100
    h = (19 * a + b - b // 4 - (b - (b + 8) // 25 + 1) // 3 + 15) % 30
    l = (32 + 2 * (b % 4) + 2 * (c // 4) - h - c % 4) % 7
    m = (a + 11 * h + 22 * l) // 451
    n = h + l - 7 * m + 114
    return date(y, n // 31, n % 31 + 1)


def rule_holidays(year):
    """({day: name}, {early close days}) by the exchange's standing rules."""
    def observed(m, d):
        x = date(year, m, d)
        return x + timedelta(days={5: -1, 6: 1}.get(x.weekday(), 0))
    closed = {_nth(year, 1, 0, 3): "마틴 루서 킹 데이", _nth(year, 2, 0, 3): "대통령의 날", _easter(year) - timedelta(days=2): "성금요일",
              _nth(year, 5, 0, -1): "현충일", observed(6, 19): "노예해방기념일", observed(7, 4): "독립기념일",
              _nth(year, 9, 0, 1): "노동절", _nth(year, 11, 3, 4): "추수감사절", observed(12, 25): "크리스마스"}
    first = date(year, 1, 1)                   # New Year's Day on a Saturday is not moved to Friday
    if first.weekday() != 5:
        closed[first + (_ONE_DAY if first.weekday() == 6 else timedelta())] = "새해"
    early = {_nth(year, 11, 3, 4) + _ONE_DAY, date(year, 7, 3), date(year, 12, 24)}
    return closed, {d for d in early if d.weekday() < 5 and d not in closed}


def regular_close(day):
    if day.weekday() >= 5:
        return None
    if 2026 <= day.year <= 2028:
        closed, early = _CLOSED, _EARLY
    else:
        closed, early = rule_holidays(day.year)
    if day in closed:
        return None
    return datetime.combine(day, time(13 if day in early else 16), NY)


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
