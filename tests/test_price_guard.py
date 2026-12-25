"""일부러 고장 낸 자료로 시험: 틀린 종가, 분할, 빠진 줄, 한 종목만의 문제, 멈춘 자료(2026-12-22 최종 점검)."""
import datetime as dt, json, os, sys, threading
import pandas as pd, pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from gridlab.data import price_guard as pg, fetch
from gridlab.data import us_equity_session as cal
from gridlab.publish import checks, alerts, track, source_health
from gridlab.publish.close_health import backup_close

DAY = "2026-12-21"


def frame(closes, days=("2026-12-17", "2026-12-18", "2026-12-21")):
    c = list(closes)
    return pd.DataFrame({"Open": c, "High": [x * 1.01 for x in c], "Low": [x * .99 for x in c], "Close": c, "Adj Close": [x * .5 for x in c],
                         "Volume": [1.] * len(c), "Dividends": 0., "Stock Splits": 0.}, index=[d + " 00:00:00-05:00" for d in days[:len(c)]])


TWO = lambda x: {"cnbc": x, "tradingview": x}


def test_a_wrong_yahoo_close_is_replaced_by_two_agreeing_sources():
    out, note = pg.settle_frame(frame([44, 45, 450]), DAY, TWO(44.2), 3)            # 10배로 잘못 온 값
    assert out["Close"].iloc[-1] == 44.2 and out["High"].iloc[-1] == 44.2 and note
    assert out["Adj Close"].iloc[-1] == pytest.approx(22.1)
    out, note = pg.settle_frame(frame([44, 45, 44.6]), DAY, TWO(44.2), 3)           # 조금 틀린 값
    assert out["Close"].iloc[-1] == 44.2 and out["High"].iloc[-1] == pytest.approx(44.6 * 1.01)


def test_yahoo_stays_when_anyone_agrees_with_it_or_only_one_differs():
    for v in ({"cnbc": 44.6, "tradingview": 44.2, "stockanalysis": 44.2}, {"cnbc": 44.2}, {}, {"cnbc": 44.2, "tradingview": 44.9}):
        out, note = pg.settle_frame(frame([44, 45, 44.6]), DAY, v, 3)
        assert out["Close"].iloc[-1] == 44.6 and note is None


def test_a_split_that_yahoo_history_does_not_know_yet_is_not_turned_into_a_crash():
    for ratio, lev in ((10, 1), (10, 3), (2, 1), (2, 3), (0.1, 3), (0.25, 1), (3, 2)):
        out, note = pg.settle_frame(frame([300, 300, 303 / ratio]), DAY, TWO(303 / ratio), lev)
        assert len(out) == 2 and out["Close"].iloc[-1] == 300 and note, (ratio, lev)
    for move, lev in ((-.12, 1), (.15, 1), (-.35, 3), (.37, 3), (-.22, 2)):          # 실제로 있을 수 있는 큰 하루
        out, note = pg.settle_frame(frame([300, 300, 300 * (1 + move)]), DAY, {}, lev)
        assert len(out) == 3 and note is None, (move, lev)


def test_a_missing_last_row_is_filled_only_when_one_session_is_missing(tmp_path):
    class St:
        s = {}; _lock = threading.Lock()
    now = pd.Timestamp("2026-12-21T22:00:00Z")
    for name, days, want in (("SOXL", ("2026-12-17", "2026-12-18"), 3), ("SPY", ("2026-12-16", "2026-12-17"), 2)):
        frame([44, 45], days).to_csv(tmp_path / f"yf_{name}.csv", index_label="Date")
        (tmp_path / f"close2_{name}.csv").write_text(f"date,close,provider\n{DAY},44.2,cnbc\n{DAY},44.2,tradingview\n")
        pg.settle(str(tmp_path), St(), {"SOXL": 3}, now)
        out = pd.read_csv(tmp_path / f"yf_{name}.csv", index_col=0)
        assert len(out) == want, name
    assert "바로잡" in (pg.settle_frame(frame([44, 45, 40]), DAY, TWO(44.2), 3)[1])


def bars(closes, days, adj=.5):
    df = frame(closes, days); df["Adj Close"] = df["Close"] * adj
    df.index = pd.DatetimeIndex([pd.Timestamp(d, tz="America/New_York") for d in days], name="Date"); return df


def test_a_day_yahoo_blanks_again_comes_back_from_the_last_run(tmp_path):
    """2026-12-23 마감 뒤 실제로 있었던 일: 12-22 줄이 비어 SOXL 하루 등락 +5.0%가 -9.5%로 나갔다."""
    p = str(tmp_path / "yf_SOXL.csv"); nan = float("nan")
    d = ["2026-12-18", "2026-12-21", "2026-12-22", "2026-12-23"]
    bars([42., 44.25, 38.15], d[:3]).to_csv(p)
    now = pd.Timestamp("2026-12-23T21:25:00Z")
    end = int(pd.Timestamp("2026-12-23T21:00:00Z").timestamp())
    meta = dict(regularMarketPrice=40.05, regularMarketTime=end, currentTradingPeriod=dict(regular=dict(end=end)))
    got = fetch.drop_open_bar(bars([42., 44.25, nan, nan], d, adj=.4), now)          # 끝의 빈 두 줄이 함께 빠진다
    assert len(got) == 2
    out, back = fetch.fill_gaps(p, got); out, filled = fetch.fill_last_close(out, meta, now)
    c = out["Close"]
    assert back == ["2026-12-22"] and filled == "2026-12-23" and [str(i)[:10] for i in out.index] == d
    assert round((c.iloc[-1] / c.iloc[-2] - 1) * 100, 1) == 5.0 and out["Adj Close"].iloc[2] == pytest.approx(38.15 * .4)
    out, back = fetch.fill_gaps(p, bars([42., 44.25, nan, 40.05], d))                 # 가운데 낀 빈 줄
    assert back == ["2026-12-22"] and out["Close"].tolist() == [42., 44.25, 38.15, 40.05]
    assert pg.empty_days([str(i)[:10] for i in out.index]) == []


def test_a_gap_is_not_filled_with_another_unit_and_is_reported(tmp_path):
    p = str(tmp_path / "yf_X.csv"); d = ["2026-12-18", "2026-12-21", "2026-12-22", "2026-12-23"]
    bars([420., 442.5, 381.5], d[:3]).to_csv(p)                                       # 10:1 분할 전 단위
    new = bars([42., 44.25, 40.05], [d[0], d[1], d[3]])
    out, back = fetch.fill_gaps(p, new)
    assert back == [] and len(out) == 3 and pg.empty_days([str(i)[:10] for i in out.index]) == ["2026-12-22"]
    assert fetch.fill_gaps(str(tmp_path / "none.csv"), new)[1] == []
    same = bars([42., 44.25, 38.2, 40.05], d); bars([42., 44.25, 38.15], d[:3]).to_csv(p)
    out, back = fetch.fill_gaps(p, same)                                              # 새 자료에 값이 있으면 그 값이 이긴다
    assert back == [] and out["Close"].iloc[2] == 38.2
    assert pg.empty_days(["2026-12-23", "2026-12-24", "2026-12-28"]) == []            # 휴장일은 빈 날이 아니다
    text = source_health.hole_text({"SOXL": ["2026-12-22"]}, 25)
    assert "SOXL" in text and "12월 22일" in text


def test_a_shortened_history_keeps_the_old_beginning(tmp_path):
    p = tmp_path / "yf_X.csv"; days = [d.strftime("%Y-%m-%d") for d in pd.bdate_range("2020-01-01", "2026-12-18")]
    old = frame([100.] * len(days), days); old.to_csv(p, index_label="Date")
    new = frame([100.] * 60 + [101.], days[-60:] + ["2026-12-21"]); new["Adj Close"] = new["Close"] * .4
    new.index = pd.DatetimeIndex([d[:10] for d in new.index])
    out = fetch.keep_history(str(p), new)
    assert len(out) == len(days) + 1 and out["Close"].iloc[-1] == 101 and out["Adj Close"].iloc[0] == pytest.approx(40)
    new["Close"] = new["Close"] / 10                                                # 단위가 바뀌었으면 잇지 않는다
    with pytest.raises(RuntimeError): fetch.keep_history(str(p), new)


def test_index_bars_survive_an_early_close():
    now = pd.Timestamp("2026-12-24T18:25:00Z")                                       # 뉴욕 13:25, 13:00에 끝난 날
    idx = pd.DatetimeIndex(["2026-12-23", "2026-12-24"])
    df = pd.DataFrame({"Close": [1., 2.]}, index=idx)
    assert len(fetch.drop_open_bar(df, now, us_equity=True)) == 2 and len(fetch.drop_open_bar(df, now, us_equity=False)) == 1


def test_one_backup_does_not_outvote_two(tmp_path):
    f = tmp_path / "c.csv"
    def ask(rows, price):
        f.write_text("date,close,provider\n" + "".join(f"{DAY},{c},{p}\n" for p, c in rows)); return backup_close(f, DAY, price)
    r = ask([("cnbc", 303), ("tradingview", 30.3), ("stockanalysis", 30.3)], 303)
    assert r["status"] == "mismatch" and r["other"] == 30.3
    assert ask([("cnbc", 303), ("tradingview", 30.3)], 303)["status"] == "matched"


def test_holiday_rules_equal_the_published_calendar():
    for y in (2026, 2027, 2028):
        closed, early = cal.rule_holidays(y)
        assert set(closed) == {d for d in cal._CLOSED if d.year == y} and early == {d for d in cal._EARLY if d.year == y}
    assert cal.regular_close(dt.date(2029, 3, 30)) is None and cal.regular_close(dt.date(2029, 7, 3)).hour == 13


# ---- 발행 단계
def doc(t, day, price=45., p=40, **k):
    return dict(ticker=t, asof=day, price=price, quarterly=dict(p_bottom_in=dict(value=p), state=dict(direction="x")), **k)


def snapshot(d, day, docs, **meta):
    d.mkdir(exist_ok=True)
    for x in docs: (d / f"t_{x['ticker']}.json").write_text(json.dumps(x))
    (d / "tickers.json").write_text(json.dumps(dict(asof=day, tickers=[dict(ticker=x["ticker"], price=x["price"], p_bottom_q=x["quarterly"]["p_bottom_in"]["value"]) for x in docs])))
    (d / "meta.json").write_text(json.dumps(dict(dict(asof=day, generated_at=day + "T22:00:00Z", warnings=[], changes_today=["SOXL 확률", "VOO 확률"], ok=True), **meta)))


@pytest.fixture
def box(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path); monkeypatch.setattr(checks, "configured_tickers", lambda: ["SOXL", "VOO", "TLT"])
    class Clock(dt.datetime):
        @classmethod
        def now(cls, tz=None): return dt.datetime(2026, 12, 21, 23, tzinfo=dt.timezone.utc)
    monkeypatch.setattr(checks.dt, "datetime", Clock)
    live, new = tmp_path / "live", tmp_path / "new"
    snapshot(live, "2026-12-18", [doc("SOXL", "2026-12-18"), doc("VOO", "2026-12-18"), doc("TLT", "2026-12-18")])
    def publish():
        assert checks.main(["x", str(new), str(live)]) == 0
        return {f: json.loads((live / f).read_text()) for f in os.listdir(live)}
    return live, new, publish


def test_one_bad_ticker_keeps_its_last_value_and_the_rest_is_published(box):
    live, new, publish = box
    snapshot(new, DAY, [doc("SOXL", DAY, p=95), doc("VOO", DAY, 46.)])               # SOXL: 까닭 없는 40→95%, TLT: 종가를 못 받아 빠짐
    (new / "alerts.json").write_text(json.dumps(dict(generated_at="g", active=[dict(key="bot:SOXL"), dict(key="crash")], new=["bot:SOXL"],
                                                     log=[dict(key="bot:SOXL", at="g")], state={"bot:SOXL": dict(on=True)})))
    got = publish(); m = got["meta.json"]; rows = {x["ticker"]: x for x in got["tickers.json"]["tickers"]}
    assert m["ok"] and m["asof"] == DAY and m["held"] == {"SOXL": "2026-12-18", "TLT": "2026-12-18"} and m["retry"]
    assert list(rows) == ["SOXL", "VOO", "TLT"] and rows["SOXL"]["held"] and rows["SOXL"]["p_bottom_q"] == 40 and "held" not in rows["VOO"]
    assert got["t_SOXL.json"]["asof"] == "2026-12-18" and got["t_SOXL.json"]["held_for"] == DAY and got["t_VOO.json"]["price"] == 46
    assert m["changes_today"] == ["VOO 확률"] and "12월 18일" in m["warnings"][0]["text"]
    assert [x["key"] for x in got["alerts.json"]["active"]] == ["crash"] and not got["alerts.json"]["new"] and not got["alerts.json"]["state"]


def test_a_real_change_is_accepted_the_next_session_but_not_by_rerunning_the_same_day():
    old = doc("SOXL", "2026-12-18", held=True, held_for=DAY)
    now = dt.datetime(2026, 12, 22, 23, tzinfo=dt.timezone.utc)
    assert checks.check_ticker(doc("SOXL", DAY, p=95), old, now) and not checks.check_ticker(doc("SOXL", "2026-12-22", p=95), old, now)


def test_an_older_day_or_a_broken_file_never_replaces_the_site(box):
    live, new, publish = box
    snapshot(new, "2026-12-17", [doc(t, "2026-12-17") for t in ("SOXL", "VOO", "TLT")])
    got = publish(); assert got["meta.json"]["asof"] == "2026-12-18" and got["meta.json"]["ok"] is False
    snapshot(new, DAY, [doc(t, DAY) for t in ("SOXL", "VOO", "TLT")]); (new / "market.json").write_text('{"cards": [')
    assert publish()["meta.json"]["asof"] == "2026-12-18"


def test_a_blank_number_in_an_indicator_does_not_stop_everything(box):
    live, new, publish = box
    snapshot(new, DAY, [doc(t, DAY) for t in ("SOXL", "VOO", "TLT")])
    (new / "market.json").write_text('{"cards": [{"id": "vix", "value": NaN}]}'); (new / "outlook.json").write_text('{"p": Infinity}')
    got = publish()
    assert got["meta.json"]["asof"] == DAY and got["market.json"]["cards"][0]["value"] is None and got["outlook.json"]["p"] is None


def test_the_phone_is_told_only_after_two_missed_sessions(tmp_path):
    (tmp_path / "meta.json").write_text(json.dumps(dict(asof=DAY)))
    (tmp_path / "alerts.json").write_text(json.dumps(dict(asof=DAY, rules=[1], active=[dict(key="crash")])))
    at = lambda s: dt.datetime.fromisoformat(s).replace(tzinfo=dt.timezone.utc)
    keys = lambda: [x["key"] for x in json.loads((tmp_path / "alerts.json").read_text())["active"]]
    assert not alerts.outage(str(tmp_path), at("2026-12-23T12:00")) and keys() == ["crash"]
    assert alerts.outage(str(tmp_path), at("2026-12-23T22:00")) and keys() == ["late", "crash"]
    assert alerts.outage(str(tmp_path), at("2026-12-24T22:00")) and keys() == ["late", "crash"]
    (tmp_path / "meta.json").write_text(json.dumps(dict(asof="2026-12-24")))
    assert not alerts.outage(str(tmp_path), at("2026-12-24T22:00")) and keys() == ["crash"]


def test_a_split_does_not_break_open_forecast_records(tmp_path):
    e = pd.DataFrame({"Low": [30., 31., 32.], "High": [31., 32., 33.]}, index=pd.to_datetime(["2026-12-01", "2026-12-02", "2026-12-03"]))
    assert track._ref_now(dict(ref="300", ref_date="2026-12-01"), e, "Low") == 30.
    assert track._ref_now(dict(ref="30.1", ref_date="2026-12-01"), e, "Low") == 30.1 and track._ref_now(dict(ref="300", ref_date=""), e, "Low") == 300.


def test_notice_for_a_held_price_is_not_doubled():
    q = {"A": dict(status="mismatch", held=True), "B": dict(status="mismatch"), "C": dict(status="driver_stale", since="2026-12-18")}
    w = source_health.close_notice(q, DAY)
    assert len(w) == 1 and "B" in w[0]["text"] and "A" not in w[0]["text"]
