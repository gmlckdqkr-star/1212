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
    assert cw.decide(T("2026-12-25 18:30"), "2026-12-24", False, T("2026-12-24 00:00"))[0] == "done"
    # 아침(뉴욕 새벽)에 늦게 도착: 전날 자료가 아직이면 바로 계산
    assert cw.decide(T("2026-12-18 03:00"), "2026-12-16", False, T("2026-12-17 00:00")) == ("run", "2026-12-17")

def test_christmas_session_and_repair():
    assert cw.target_day(T("2026-12-24 13:19")).strftime("%F") == "2026-12-23"
    close = T("2026-12-24 13:20")
    assert cw.target_day(close).strftime("%F") == "2026-12-24"
    assert cw.decide(close, "2026-12-23", False, T("2026-12-24")) == ("run", "2026-12-24")
    assert cw.decide(T("2026-12-25 18:30"), "2026-12-23", False, T("2026-12-24")) == ("run", "2026-12-24")
    assert cw.next_cutoff(close) == T("2026-12-28 16:20")


def test_stale_provider_is_not_a_holiday():
    assert cw.decide(T("2026-12-21 19:00"), "2026-12-18", False, T("2026-12-18")) == ("wait_data", "2026-12-21")


def test_dst_and_thanksgiving():
    assert cw.next_cutoff(T("2026-03-06 17:00")).astimezone(cw.dt.timezone.utc) == pd.Timestamp("2026-03-09 20:20Z")
    assert cw.next_cutoff(T("2026-10-30 17:00")).astimezone(cw.dt.timezone.utc) == pd.Timestamp("2026-11-02 21:20Z")
    assert cw.next_cutoff(T("2027-11-24 17:00")) == T("2027-11-26 13:20")


def test_primary_last_bar_at_early_close():
    from gridlab.data.fetch import drop_open_bar, fill_last_close, last_session_day
    frame = pd.DataFrame({"Close": [1.0, 2.0]}, index=pd.to_datetime(["2026-12-23", "2026-12-24"]))
    assert len(drop_open_bar(frame, T("2026-12-24 13:19"))) == 1
    assert len(drop_open_bar(frame, T("2026-12-24 13:20"))) == 2
    assert len(drop_open_bar(frame, T("2026-12-24 13:20"), us_equity=False)) == 1
    assert last_session_day(T("2026-12-25 18:30")) == "2026-12-24"
    meta = {"regularMarketPrice": 2, "regularMarketTime": int(T("2026-12-24 13:00").timestamp())}
    _, day = fill_last_close(frame.iloc[:1], meta, T("2026-12-24 13:20"))
    assert day == "2026-12-24"


def test_backup_workflow_uses_same_session(monkeypatch, tmp_path):
    import datetime as dt
    import json
    from pathlib import Path
    from types import SimpleNamespace
    import yaml

    workflow = Path(__file__).resolve().parents[1] / ".github/workflows/daily.yml"
    steps = yaml.safe_load(workflow.read_text())["jobs"]["compute"]["steps"]
    command = next(step["run"] for step in steps if step.get("id") == "d")
    script = command.split("\n", 1)[1].rsplit("\nPY", 1)[0]
    monkeypatch.chdir(tmp_path)
    meta = Path("site/data/meta.json")
    meta.parent.mkdir(parents=True)
    monkeypatch.setattr(cw.subprocess, "run", lambda *a, **kw: SimpleNamespace(stdout=""))
    cases = [
        ("2026-12-24T18:19:00Z", "2026-12-23", "2026-12-23T22:00:00Z", True, "schedule", True),
        ("2026-12-24T18:20:00Z", "2026-12-23", "2026-12-23T22:00:00Z", True, "schedule", False),
        ("2026-12-25T22:30:00Z", "2026-12-24", "2026-12-24T19:00:00Z", True, "schedule", True),
        ("2026-12-25T22:30:00Z", "2026-12-23", "2026-12-25T17:00:00Z", True, "schedule", False),
        ("2026-12-25T22:30:00Z", "2026-12-24", "2026-12-24T19:00:00Z", False, "schedule", False),
        ("2026-12-25T22:30:00Z", "2026-12-24", "2026-12-24T19:00:00Z", True, "workflow_dispatch", False),
    ]
    for now, asof, gen, ok, event, skip in cases:
        meta.write_text(json.dumps(dict(asof=asof, generated_at=gen, close_verification={"ok": ok})))
        monkeypatch.setenv("GITHUB_EVENT_NAME", event)
        ns = {}
        fixture = script.replace("dt.datetime.now(dt.timezone.utc)", f"dt.datetime.fromisoformat({now!r})")
        exec(compile(fixture, str(workflow), "exec"), ns)
        assert ns["skip"] == str(skip).lower(), (now, asof, event, ok)


def test_next_due_skips_holidays_and_early_close():
    """앱이 '자료가 늦었다'를 판단하는 시각(meta.next_due). 휴장일은 건너뛰고 일찍 마감하는 날은 그 시각으로."""
    from datetime import date
    from gridlab.data.us_equity_session import next_due
    assert next_due(date(2026, 12, 21)) == "2026-12-22T21:20:00Z"
    assert next_due(date(2026, 12, 23)) == "2026-12-24T18:20:00Z"        # 성탄 전날 13:00 마감
    assert next_due(date(2026, 12, 24)) == "2026-12-28T21:20:00Z"        # 휴장 + 주말
    assert next_due(date(2026, 12, 31)) == "2027-01-04T21:20:00Z"
    assert next_due(date(2027, 3, 25)) == "2027-03-29T20:20:00Z"         # 서머타임
