"""2026-12-18 업데이트 속도: 야후 일봉 줄이 빈 날은 meta의 마감 가격으로 채우고, 장중 값은 넣지 않는다."""
import numpy as np
import pandas as pd

NY = "America/New_York"


def _df():
    idx = pd.to_datetime(["2026-12-15", "2026-12-16"]).tz_localize(NY)
    return pd.DataFrame({"Open": [73.0, 72.9], "High": [73.5, 73.0], "Low": [72.8, 72.1], "Close": [73.21, 72.35],
                         "Adj Close": [73.21 * 0.99, 72.35 * 0.99], "Volume": [1e6, 1e6], "Dividends": [0.0, 0.0], "Stock Splits": [0.0, 0.0]}, index=idx)


def _meta(price=73.23, when="2026-12-17 16:00", **kw):
    m = dict(regularMarketPrice=price, regularMarketTime=int(pd.Timestamp(when, tz=NY).timestamp()))
    m.update(kw)
    return m


def test_fills_the_missing_close_after_the_session():
    from gridlab.data.fetch import fill_last_close, drop_open_bar
    raw = pd.concat([_df(), pd.DataFrame({c: [np.nan] for c in _df().columns}, index=pd.DatetimeIndex([pd.Timestamp("2026-12-17", tz=NY)]))])
    now = pd.Timestamp("2026-12-17 22:14", tz=NY)                                  # 12-18 03:14Z, 그날 실제 상황(GLDM)
    df = drop_open_bar(raw, now=now)
    out, day = fill_last_close(df, _meta(regularMarketDayHigh=73.6, regularMarketDayLow=72.4, regularMarketVolume=5e5), now=now)
    assert day == "2026-12-17" and len(out) == 3
    last = out.iloc[-1]
    assert str(out.index[-1])[:10] == "2026-12-17" and out.index.tz is not None
    assert last["Close"] == 73.23 and last["High"] == 73.6 and last["Low"] == 72.4 and last["Volume"] == 5e5
    assert abs(last["Adj Close"] - 73.23 * 0.99) < 1e-9 and last["Dividends"] == 0
    assert list(out.columns) == list(_df().columns)


def test_meta_time_as_datetime_also_works():
    from gridlab.data.fetch import fill_last_close
    m = dict(regularMarketPrice=73.23, regularMarketTime=pd.Timestamp("2026-12-17 16:00", tz=NY))   # yfinance가 시각을 바꿔 주는 경우
    out, day = fill_last_close(_df(), m, now=pd.Timestamp("2026-12-17 20:00", tz=NY))
    assert day == "2026-12-17"


def test_never_fills_intraday_or_right_after_the_bell():
    from gridlab.data.fetch import fill_last_close
    # 장중 시각의 가격
    out, day = fill_last_close(_df(), _meta(when="2026-12-17 13:05"), now=pd.Timestamp("2026-12-17 13:06", tz=NY))
    assert day is None and len(out) == 2
    # 16:00 가격이라도 16:20 전에는(값이 덜 굳음) 넣지 않는다
    out, day = fill_last_close(_df(), _meta(), now=pd.Timestamp("2026-12-17 16:10", tz=NY))
    assert day is None and len(out) == 2


def test_no_change_when_yahoo_already_has_the_day_or_meta_missing():
    from gridlab.data.fetch import fill_last_close
    now = pd.Timestamp("2026-12-17 20:00", tz=NY)
    out, day = fill_last_close(_df(), _meta(when="2026-12-16 16:00"), now=now)    # 휴장일·주말: meta가 이미 있는 날을 가리킴
    assert day is None and len(out) == 2
    out, day = fill_last_close(_df(), {}, now=now)
    assert day is None and len(out) == 2
    out, day = fill_last_close(_df(), dict(regularMarketPrice=None, regularMarketTime=None), now=now)
    assert day is None


def test_early_close_day_uses_the_session_end():
    from gridlab.data.fetch import fill_last_close
    end = int(pd.Timestamp("2026-12-24 13:00", tz=NY).timestamp())
    m = _meta(when="2026-12-24 13:00", currentTradingPeriod=dict(regular=dict(start=end - 12600, end=end)))
    out, day = fill_last_close(_df(), m, now=pd.Timestamp("2026-12-24 13:30", tz=NY))   # 크리스마스 이브 조기 폐장
    assert day == "2026-12-24"
    out, day = fill_last_close(_df(), m, now=pd.Timestamp("2026-12-24 13:10", tz=NY))
    assert day is None


def test_last_session_day():
    from gridlab.data.fetch import last_session_day
    assert last_session_day(pd.Timestamp("2026-12-17 16:30", tz=NY)) == "2026-12-17"
    assert last_session_day(pd.Timestamp("2026-12-17 16:00", tz=NY)) == "2026-12-16"
    assert last_session_day(pd.Timestamp("2026-12-19 10:00", tz=NY)) == "2026-12-18"   # 토요일 → 금요일
    assert last_session_day(pd.Timestamp("2026-12-21 09:00", tz=NY)) == "2026-12-18"   # 월요일 장 전 → 금요일


def test_tz_naive_index_is_kept_naive():
    from gridlab.data.fetch import fill_last_close
    df = _df(); df.index = df.index.tz_localize(None)
    out, day = fill_last_close(df, _meta(), now=pd.Timestamp("2026-12-17 20:00", tz=NY))
    assert day == "2026-12-17" and out.index.tz is None


def test_status_is_safe_with_many_threads(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from gridlab.data.fetch import Status
    st = Status(str(tmp_path))
    def one(i):
        (st.ok if i % 2 else st.fail)(f"k{i}", "x"); st.save()
    with ThreadPoolExecutor(8) as ex: list(ex.map(one, range(400)))
    st.save()
    import json
    assert len(json.load(open(tmp_path / "_status.json"))) == 400
