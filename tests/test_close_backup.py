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
CHART = {"companyName": "X", "marketData": [{"Date": "2026-12-17 00:00:00", "Close": 44.02}, {"Date": "12/18/2026", "Close": "45.10"}]}
TV = {"totalCount": 3, "data": [{"s": "AMEX:SOXL", "d": ["SOXL", 45.1, "AMEX", "fund"]}, {"s": "OTC:SOXL", "d": ["SOXL", 1.0, "OTC", "stock"]},
                                {"s": "AMEX:VOO", "d": ["VOO", 671.0, "AMEX", "fund"]}, {"s": "NYSE:VOO", "d": ["VOO", 9.0, "NYSE", "fund"]},
                                {"s": "AMEX:ZZZ", "d": ["ZZZ", 5.0, "AMEX", "fund"]}]}


class Resp:
    def __init__(self, body): self.text = body if isinstance(body, str) else json.dumps(body)
    def json(self): return json.loads(self.text)


class St:
    def __init__(self): self.s = {}
    def ok(self, key, last_obs=None, note=None): self.s[key] = dict(ok=True, last_obs=last_obs, note=note)
    def fail(self, key, err): self.s[key] = dict(ok=False, last_error=str(err)[:160])


def test_parsers_keep_only_usable_rows():
    assert cb.parse_cnbc(CNBC) == {"SOXL": (DAY, 45.10), "VOO": (DAY, 1671.02)}       # 장중 시세(QLD)와 숫자 아닌 값은 버림
    assert cb.parse_nasdaq_chart(CHART) == [("2026-12-17", 44.02), (DAY, 45.10)]
    assert cb.parse_nasdaq_chart({"marketData": None}) == [] and cb.parse_nasdaq_chart([]) == []
    assert cb.parse_tradingview(TV, {"SOXL", "VOO"}) == {"SOXL": 45.1}                # 장외(OTC) 줄은 버리고, 값이 갈리는 종목은 쓰지 않는다
    with pytest.raises((KeyError, TypeError)): cb.parse_cnbc({"error": "x"})
    with pytest.raises((KeyError, TypeError)): cb.parse_tradingview({"error": "x"}, {"SOXL"})


def test_a_dateless_quote_is_only_asked_between_the_close_and_the_next_premarket():
    at = lambda s: datetime.fromisoformat(s).replace(tzinfo=timezone.utc)
    assert not cb.quote_window(at("2026-12-18T21:10"), DAY)                            # 마감 10분 뒤: 아직 덜 굳음
    assert cb.quote_window(at("2026-12-18T21:20"), DAY) and cb.quote_window(at("2026-12-20T09:30"), DAY)
    assert cb.quote_window(at("2026-12-21T08:59"), DAY) and not cb.quote_window(at("2026-12-21T09:00"), DAY)   # 월요일 04:00 뉴욕부터 장전 거래
    assert cb.quote_window(at("2026-12-25T20:00"), "2026-12-24")                       # 성탄절 휴장: 다음 장은 12-28


def _run(tmp_path, answers, now=NOW):
    def get(url, headers=None, tries=1, timeout=None):
        for key, body in answers.items():
            if key in url:
                if isinstance(body, Exception): raise body
                return Resp(body)
        raise RuntimeError("HTTP 404")
    st = St()
    cb.fetch_close_backups(str(tmp_path), st, ["SOXL", "VOO"], get, {}, now=now, pause=0, post=lambda url, payload, headers: get(url))
    return st


def test_one_source_down_does_not_stop_the_others(tmp_path):
    st = _run(tmp_path, {"cnbc.com": RuntimeError("ReadTimeout"), "symbol=SOXL": CHART, "tradingview.com": TV})
    assert st.s["close2:cnbc"]["ok"] is False and st.s["close2:nasdaq_chart"]["ok"] is True and st.s["close2:tradingview"]["ok"] is True
    rows = list(csv.DictReader(open(tmp_path / "close2_SOXL.csv")))
    assert {(r["date"], r["provider"]) for r in rows} == {(DAY, "nasdaq_chart"), ("2026-12-17", "nasdaq_chart"), (DAY, "tradingview")}
    assert not os.path.exists(tmp_path / "close2_VOO.csv")                             # 아무도 답하지 않은 종목은 파일을 만들지 않는다
    r = backup_close(tmp_path / "close2_SOXL.csv", DAY, 45.1000137)
    assert r["status"] == "matched" and r["provider"] == "nasdaq_chart" and r["agree"] == ["nasdaq_chart", "tradingview"]
    assert backup_close(tmp_path / "close2_VOO.csv", DAY, 671.0) is None


def test_unexpected_answers_are_failures_not_crashes(tmp_path):
    st = _run(tmp_path, {"cnbc.com": "<html>blocked</html>", "nasdaq.com": "<html>no</html>", "tradingview.com": {"error": "bad"}})
    assert all(v["ok"] is False for v in st.s.values()) and len(st.s) == 3
    assert "unexpected answer" in st.s["close2:tradingview"]["last_error"]


def test_dateless_source_is_skipped_outside_the_window(tmp_path):
    st = _run(tmp_path, {"cnbc.com": CNBC, "tradingview.com": TV}, now=datetime(2026, 12, 21, 13, 0, tzinfo=timezone.utc))   # 월요일 장전
    assert "close2:tradingview" not in st.s and st.s["close2:cnbc"]["ok"] is True


def test_quotes_from_an_unfinished_or_older_session_prove_nothing(tmp_path):
    late = json.loads(json.dumps(CNBC)); late["FormattedQuoteResult"]["FormattedQuote"][0]["last_time"] = "2026-12-17T16:00:00.000-0500"
    st = _run(tmp_path, {"cnbc.com": late})
    assert backup_close(tmp_path / "close2_SOXL.csv", DAY, 45.10) is None              # 전날 시세는 오늘 종가를 확인해 주지 않는다
    assert backup_close(tmp_path / "close2_VOO.csv", DAY, 1671.02)["provider"] == "cnbc"
    assert st.s["close2:cnbc"]["note"].startswith("1/2 없음 SOXL: None/45.10/2026-12-17")   # 못 준 종목과 까닭이 기록에 남는다


def _file(tmp_path, rows):
    p = tmp_path / "close2_X.csv"
    p.write_text("date,close,provider\n" + "".join(f"{d},{c},{n}\n" for d, c, n in rows))
    return p


def test_backup_verdicts(tmp_path):
    one_agrees = _file(tmp_path, [(DAY, 45.10, "tradingview"), (DAY, 47.00, "cnbc")])
    r = backup_close(one_agrees, DAY, 45.105)
    assert r["status"] == "matched" and r["provider"] == "tradingview" and r["secondary_date"] == DAY and r["checked"] == ["cnbc", "tradingview"]
    two_against = _file(tmp_path, [(DAY, 46.00, "tradingview"), (DAY, 46.00, "cnbc")])
    assert backup_close(two_against, DAY, 45.10)["status"] == "mismatch"               # 두 곳이 서로 같고 야후만 다르면 불일치
    lone_dissent = _file(tmp_path, [(DAY, 46.00, "tradingview")])
    assert backup_close(lone_dissent, DAY, 45.10) is None                              # 새 출처 한 곳만 다르면 판정하지 않는다(미검증 그대로)
    scattered = _file(tmp_path, [(DAY, 46.00, "tradingview"), (DAY, 44.00, "cnbc")])
    assert backup_close(scattered, DAY, 45.10) is None
    assert backup_close(_file(tmp_path, [("2026-12-17", 45.10, "cnbc")]), DAY, 45.10) is None
    assert backup_close(one_agrees, DAY, float("nan")) is None and backup_close(tmp_path / "none.csv", DAY, 45.1) is None


def test_unconfirmed_tickers_keep_what_the_backups_said(tmp_path):
    p = tmp_path / "close2_X.csv"; p.write_text(f"date,close,provider\n2026-12-17,44.0,cnbc\n{DAY},46.0,cnbc\n2026-12-17,44.0,tradingview\n")
    assert backup_close(p, DAY, 45.10) is None
    assert backup_seen(p, DAY) == {"cnbc": [DAY, 46.0], "tradingview": ["2026-12-17", 44.0]} and backup_seen(tmp_path / "no.csv", DAY) == {}


def test_old_rows_expire_and_reruns_do_not_duplicate(tmp_path):
    p = str(tmp_path / "close2_X.csv")
    cb.merge_rows(p, [("2026-11-01", 1.0, "cnbc"), (DAY, 45.1, "cnbc"), ("2026-12-21", 50.0, "cnbc")], DAY)
    assert cb.merge_rows(p, [(DAY, 45.1, "cnbc"), (DAY, 45.1, "tradingview")], DAY) == 2


def test_nasdaq_check_is_unchanged(tmp_path):
    p = tmp_path / "nasdaq_X.csv"; p.write_text(f"date,close\n{DAY},45.10\n")
    assert compare_close(p, DAY, DAY, 45.11, source_ok=True)["status"] == "matched"
    assert compare_close(p, DAY, DAY, 46.10, source_ok=True)["status"] == "mismatch"
