"""2026-12-21 종가 대조 보조 출처: 나스닥이 답하지 않아도 다른 곳이 같은 날 같은 종가를 주면 대조 완료.

응답 모양은 각 출처의 공개 형식을 따라 만든 견본이다. 실제 응답이 다르면 그 출처만 '실패'로 남고 나머지는 계속된다."""
import csv, json, os
from datetime import datetime, timezone

import pytest

from gridlab.data import close_backup as cb
from gridlab.publish.close_health import backup_close, backup_seen, compare_close

DAY = "2026-12-18"
NOW = datetime(2026, 12, 20, 9, 30, tzinfo=timezone.utc)          # 일요일: 끝난 마지막 장은 12-18(금)

CNBC = {"FormattedQuoteResult": {"FormattedQuote": [
    {"symbol": "SOXL", "last": "45.10", "last_time": "2026-12-18T16:00:00.000-0500", "curmktstatus": "CLOSED"},
    {"symbol": "VOO", "last": "1,671.02", "last_time": "2026-12-18T16:00:00.000-0500", "curmktstatus": "POST_MKT"},
    {"symbol": "QLD", "last": "88.00", "last_time": "2026-12-21T10:01:00.000-0500", "curmktstatus": "REG_MKT"},
    {"symbol": "BAD", "last": "N/A", "last_time": "2026-12-18T16:00:00.000-0500"}]}}
STOOQ = "Symbol,Date,Time,Open,High,Low,Close,Volume\r\nSOXL.US,2026-12-18,22:00:12,44,46,43.5,45.1,1000\r\nVOO.US,N/D,N/D,N/D,N/D,N/D,N/D,N/D\r\n"
CBOE = {"symbol": "SOXL", "data": [{"date": "2026-12-17", "open": "40", "high": "46", "low": "40", "close": "44.02", "volume": "5"},
                                   {"date": "2026-12-18", "open": "44", "high": "46", "low": "43.5", "close": "45.10", "volume": "9"}]}


class Resp:
    def __init__(self, body): self.text = body if isinstance(body, str) else json.dumps(body)
    def json(self): return json.loads(self.text)


class St:
    def __init__(self): self.s = {}
    def ok(self, key, last_obs=None, note=None): self.s[key] = dict(ok=True, last_obs=last_obs, note=note)
    def fail(self, key, err): self.s[key] = dict(ok=False, last_error=str(err)[:160])


def test_parsers_keep_only_usable_rows():
    assert cb.parse_cnbc(CNBC) == {"SOXL": (DAY, 45.10), "VOO": (DAY, 1671.02)}       # 장중 시세(QLD)와 숫자 아닌 값은 버림
    assert cb.parse_stooq(STOOQ) == {"SOXL": (DAY, 45.1)}
    assert cb.parse_cboe(CBOE) == [("2026-12-17", 44.02), (DAY, 45.10)]
    assert cb.parse_cboe({"data": {"oops": 1}}) == [] and cb.parse_stooq("Get your apikey") == {}
    with pytest.raises((KeyError, TypeError)): cb.parse_cnbc({"error": "x"})


def _run(tmp_path, answers):
    def get(url, headers=None, tries=1, timeout=None):
        for key, body in answers.items():
            if key in url:
                if isinstance(body, Exception): raise body
                return Resp(body)
        raise RuntimeError("HTTP 404")
    st = St()
    cb.fetch_close_backups(str(tmp_path), st, ["SOXL", "VOO"], get, {}, now=NOW, pause=0)
    return st


def test_one_source_down_does_not_stop_the_others(tmp_path):
    st = _run(tmp_path, {"cnbc.com": RuntimeError("ReadTimeout"), "stooq.com": STOOQ, "SOXL.json": CBOE})
    assert st.s["close2:cnbc"]["ok"] is False and st.s["close2:stooq"]["ok"] is True and st.s["close2:cboe"]["ok"] is True
    rows = list(csv.DictReader(open(tmp_path / "close2_SOXL.csv")))
    assert {(r["date"], r["provider"]) for r in rows} == {(DAY, "stooq"), (DAY, "cboe"), ("2026-12-17", "cboe")}
    assert not os.path.exists(tmp_path / "close2_VOO.csv")                             # 아무도 답하지 않은 종목은 파일을 만들지 않는다
    assert backup_close(tmp_path / "close2_SOXL.csv", DAY, 45.1000137)["status"] == "matched"
    assert backup_close(tmp_path / "close2_VOO.csv", DAY, 671.0) is None


def test_other_addresses_of_the_same_source_are_tried(tmp_path):
    quote = {"timestamp": "2026-12-19 01:00:00", "data": {"symbol": "SOXL", "close": 45.1, "current_price": 45.3, "last_trade_time": "2026-12-18T16:00:00"}}
    daily = "Date,Open,High,Low,Close,Volume\n2026-12-17,1,1,1,44.02,5\n2026-12-18,1,1,1,45.1,9\n"
    st = _run(tmp_path, {"quotes/SOXL.json": RuntimeError("HTTP 403"), "options/SOXL.json": quote, "q/d/l/?s=soxl.us": daily})
    assert st.s["close2:cboe"]["ok"] is True and st.s["close2:stooq"]["ok"] is True
    rows = {(r["date"], r["provider"]): float(r["close"]) for r in csv.DictReader(open(tmp_path / "close2_SOXL.csv"))}
    assert rows == {(DAY, "cboe"): 45.1, (DAY, "stooq"): 45.1, ("2026-12-17", "stooq"): 44.02}
    assert cb.parse_cboe({"data": {"close": 0, "current_price": 45.3, "last_trade_time": "2026-12-18T16:00:00"}}) == [(DAY, 45.3)]
    assert cb.parse_cboe({"data": {"close": 45.1, "current_price": 45.3}}) == []       # 날짜 없는 시세는 쓰지 않는다


def test_unconfirmed_tickers_keep_what_the_backups_said(tmp_path):
    p = tmp_path / "close2_X.csv"; p.write_text(f"date,close,provider\n2026-12-17,44.0,cnbc\n{DAY},46.0,cnbc\n2026-12-17,44.0,cboe\n")
    assert backup_close(p, DAY, 45.10) is None
    assert backup_seen(p, DAY) == {"cnbc": [DAY, 46.0], "cboe": ["2026-12-17", 44.0]} and backup_seen(tmp_path / "no.csv", DAY) == {}


def test_unexpected_answers_are_failures_not_crashes(tmp_path):
    st = _run(tmp_path, {"cnbc.com": "<html>blocked</html>", "stooq.com": "Get your apikey", "SOXL.json": {"data": []}})
    assert all(v["ok"] is False for v in st.s.values()) and len(st.s) == 3
    assert "unexpected answer" in st.s["close2:stooq"]["last_error"]


def test_quotes_from_an_unfinished_or_older_session_prove_nothing(tmp_path):
    late = json.loads(json.dumps(CNBC)); late["FormattedQuoteResult"]["FormattedQuote"][0]["last_time"] = "2026-12-17T16:00:00.000-0500"
    st = _run(tmp_path, {"cnbc.com": late})
    assert backup_close(tmp_path / "close2_SOXL.csv", DAY, 45.10) is None              # 전날 시세는 오늘 종가를 확인해 주지 않는다
    assert backup_close(tmp_path / "close2_VOO.csv", DAY, 1671.02)["provider"] == "cnbc"
    assert st.s["close2:cnbc"]["note"] == "1/2"


def _file(tmp_path, rows):
    p = tmp_path / "close2_X.csv"
    p.write_text("date,close,provider\n" + "".join(f"{d},{c},{n}\n" for d, c, n in rows))
    return p


def test_backup_verdicts(tmp_path):
    one_agrees = _file(tmp_path, [(DAY, 45.10, "stooq"), (DAY, 47.00, "cnbc")])
    r = backup_close(one_agrees, DAY, 45.105)
    assert r["status"] == "matched" and r["provider"] == "stooq" and r["secondary_date"] == DAY and r["checked"] == ["cnbc", "stooq"]
    two_against = _file(tmp_path, [(DAY, 46.00, "stooq"), (DAY, 46.00, "cnbc")])
    assert backup_close(two_against, DAY, 45.10)["status"] == "mismatch"               # 두 곳이 서로 같고 야후만 다르면 불일치
    lone_dissent = _file(tmp_path, [(DAY, 46.00, "stooq")])
    assert backup_close(lone_dissent, DAY, 45.10) is None                              # 새 출처 한 곳만 다르면 판정하지 않는다(미검증 그대로)
    scattered = _file(tmp_path, [(DAY, 46.00, "stooq"), (DAY, 44.00, "cnbc")])
    assert backup_close(scattered, DAY, 45.10) is None
    assert backup_close(_file(tmp_path, [("2026-12-17", 45.10, "cnbc")]), DAY, 45.10) is None
    assert backup_close(one_agrees, DAY, float("nan")) is None and backup_close(tmp_path / "none.csv", DAY, 45.1) is None


def test_old_rows_expire_and_reruns_do_not_duplicate(tmp_path):
    p = str(tmp_path / "close2_X.csv")
    cb.merge_rows(p, [("2026-11-01", 1.0, "cboe"), (DAY, 45.1, "cboe"), ("2026-12-21", 50.0, "cboe")], DAY)
    assert cb.merge_rows(p, [(DAY, 45.1, "cboe"), (DAY, 45.1, "stooq")], DAY) == 2


def test_nasdaq_check_is_unchanged(tmp_path):
    p = tmp_path / "nasdaq_X.csv"; p.write_text(f"date,close\n{DAY},45.10\n")
    assert compare_close(p, DAY, DAY, 45.11, source_ok=True)["status"] == "matched"
    assert compare_close(p, DAY, DAY, 46.10, source_ok=True)["status"] == "mismatch"
