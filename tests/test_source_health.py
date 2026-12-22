"""2026-12-22 홈 알림: '이번에 실패했나'가 아니라 '화면의 숫자가 정말 낡았나'로 정한다."""
from datetime import datetime, timedelta, timezone

import pandas as pd

from gridlab.data.fetch import filing_habit
from gridlab.publish import source_health as H

NOW = datetime(2026, 12, 21, 21, 50, tzinfo=timezone.utc)
NAMES = {"fred": "FRED", "yahoo": "야후", "news": "뉴스"}


def _st(days, ok=False, tried=0):
    t = lambda d: (NOW - timedelta(days=d)).isoformat(timespec="minutes")
    return dict(ok=ok, last_success=t(days), last_try=t(tried))


def test_a_source_that_missed_a_day_stays_quiet_and_a_long_gap_is_told():
    assert H.stale_warnings({"fred:CPIAUCSL": _st(2.5), "news:fed": _st(1), "wsts": _st(12)}, NOW, NAMES) == []
    w = H.stale_warnings({"fred:CPIAUCSL": _st(8), "fred:GDP": _st(9), "fred:M2SL": _st(0, ok=True)}, NOW, NAMES, lambda c: {"GDP": "성장률"}.get(c, c))
    assert len(w) == 1 and w[0]["level"] == "warn"
    assert w[0]["text"] == "FRED: 12월 12일 뒤로 새로 받지 못해 그때 값을 보여 줍니다 (CPIAUCSL, 성장률)."
    assert len(H.stale_warnings({"yahoo:^VIX": _st(5.1)}, NOW, NAMES)) == 1 and H.stale_warnings({"yahoo:^VIX": _st(4.5)}, NOW, NAMES) == []


def test_never_received_is_told_at_once_but_dropped_series_are_ignored():
    assert "한 번도" in H.stale_warnings({"fred:NEW": dict(ok=False, last_try=NOW.isoformat())}, NOW, NAMES)[0]["text"]
    assert H.stale_warnings({"yahoo:OLD": _st(90, tried=60), "nasdaq:VOO": _st(30), "close2:cnbc": _st(30)}, NOW, NAMES) == []


def test_unconfirmed_close_is_told_from_the_second_session_and_a_conflict_at_once():
    q = {"VOO": dict(status="missing"), "XLE": dict(status="matched")}
    H.carry_unverified(q, None, "2026-12-21"); assert q["VOO"]["since"] == "2026-12-21" and "since" not in q["XLE"]
    assert H.close_notice(q, "2026-12-21") == []
    day2 = {"VOO": dict(status="unavailable"), "XLE": dict(status="stale")}
    H.carry_unverified(day2, dict(close_verification=dict(tickers=q)), "2026-12-22")
    assert day2["VOO"]["since"] == "2026-12-21" and day2["XLE"]["since"] == "2026-12-22"
    n = H.close_notice(day2, "2026-12-22")
    assert len(n) == 1 and n[0]["kind"] == "close_health" and "12월 21일부터" in n[0]["text"] and "1종목" in n[0]["text"]
    bad = {"VOO": dict(status="mismatch")}; H.carry_unverified(bad, None, "2026-12-22")
    assert "서로 다릅니다: VOO" in H.close_notice(bad, "2026-12-22")[0]["text"]


def _filings(rows):
    f = dict(form=[], items=[], acceptanceDateTime=[], reportDate=[])
    for form, items, at, day in rows:
        f["form"].append(form); f["items"].append(items); f["acceptanceDateTime"].append(at); f["reportDate"].append(day)
    return dict(filings=dict(recent=f))


def test_report_time_comes_from_the_last_four_earnings_filings():
    after = [("8-K", "2.02,9.01", "2026-10-29T20:30:41.000Z", "2026-10-29"), ("10-Q", "", "2026-10-30T10:00:00.000Z", "2026-09-26"),
             ("8-K", "5.02", "2026-09-01T12:00:00.000Z", "2026-09-01"), ("8-K", "2.02,9.01", "2026-07-30T20:30:10.000Z", "2026-07-30"),
             ("8-K", "2.02,9.01", "2026-01-29T21:30:10.000Z", "2026-01-29")]                      # 겨울 21:30 UTC = 뉴욕 16:30
    assert filing_habit(_filings(after)) == "after"
    pre = [("8-K", "2.02", f"2026-{m}-19T{h}:01:00.000Z", f"2026-{m}-19") for m, h in (("11", "12"), ("08", "11"), ("05", "11"))]
    assert filing_habit(_filings(pre)) == "pre"
    assert filing_habit(_filings(pre[:2])) is None and filing_habit(_filings(after[:4] + pre)) is None and filing_habit({}) is None
    next_day = [("8-K", "2.02", "2026-10-22T10:05:00.000Z", "2026-10-21")] * 4                    # 저녁에 발표하고 다음 날 아침 공시
    assert filing_habit(_filings(next_day)) is None


def test_late_notice_waits_for_a_whole_missed_session():
    from gridlab.data.us_equity_session import late_after, next_due
    d = pd.Timestamp("2026-12-24").date()
    assert next_due(d) == "2026-12-28T21:20:00Z" and late_after(d) == "2026-12-29T21:20:00Z"          # 성탄 연휴
    assert late_after(pd.Timestamp("2026-12-21").date()) == "2026-12-23T21:20:00Z"


def test_replaying_the_december_outages():
    """2026-12-18~21에는 35번 연속 알림이 붙었다. 같은 고장(FRED 이틀, 나스닥 닷새)에 새 규칙은 조용해야 한다."""
    now = datetime(2026, 12, 21, 0, 51, tzinfo=timezone.utc)
    st = {f"fred:S{i}": dict(ok=False, last_success="2026-12-18T21:20+00:00", last_try="2026-12-21T00:40+00:00") for i in range(51)}
    st |= {"nasdaq:VOO": dict(ok=False, last_success="2026-12-16T22:13+00:00", last_try="2026-12-21T00:40+00:00"), "wsts": dict(ok=False, last_success="2026-12-18T21:20+00:00", last_try="2026-12-21T00:40+00:00")}
    assert H.stale_warnings(st, now, NAMES) == []
