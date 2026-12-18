"""장 마감 지킴이(tools/close_watch.py)의 판단. 2026-12-18."""
import os, sys
import pandas as pd
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import close_watch as cw

NY = "America/New_York"
T = lambda s: pd.Timestamp(s, tz=NY)


def test_target_and_next_cutoff():
    assert cw.target_day(T("2026-12-17 16:25")).strftime("%F") == "2026-12-17"
    assert cw.target_day(T("2026-12-17 15:00")).strftime("%F") == "2026-12-16"
    assert cw.target_day(T("2026-12-20 12:00")).strftime("%F") == "2026-12-18"        # 일요일 → 금요일
    assert cw.next_cutoff(T("2026-12-17 13:00")) == T("2026-12-17 16:20")
    assert cw.next_cutoff(T("2026-12-18 17:00")) == T("2026-12-21 16:20")              # 금요일 마감 뒤 → 월요일


def test_decide():
    now = T("2026-12-17 16:25")
    assert cw.decide(now, "2026-12-17", False, None)[0] == "done"
    assert cw.decide(now, "2026-12-16", True, None)[0] == "busy"
    assert cw.decide(now, "2026-12-16", False, T("2026-12-17 00:00"))[0] == "run"
    assert cw.decide(now, "2026-12-16", False, T("2026-12-16 00:00"))[0] == "wait_data"   # 마감 가격이 아직 안 들어옴
    assert cw.decide(now, "2026-12-16", False, None)[0] == "wait_data"                     # 야후 응답 없음
    assert cw.decide(T("2026-12-25 18:30"), "2026-12-24", False, T("2026-12-24 00:00"))[0] == "holiday"
    # 아침(뉴욕 새벽)에 늦게 도착: 전날 자료가 아직이면 바로 계산
    assert cw.decide(T("2026-12-18 03:00"), "2026-12-16", False, T("2026-12-17 00:00")) == ("run", "2026-12-17")
