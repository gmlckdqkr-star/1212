"""가격 위치 검증용 더 옛 구간 잇기(long_extend, docs/history_ext_plan.md)가 규칙대로 잇고 버리는지 확인."""
import numpy as np, pandas as pd
from gridlab.core import gridlib as gl


def _u(idx, r):
    nan = np.full(len(idx), np.nan)
    return pd.DataFrame({"r": r, "lo": nan, "hi": nan, "rc": nan, "valid": False}, index=idx)


def _setup(tmp_path, monkeypatch, noise, name):
    monkeypatch.setattr(gl, "HIST", str(tmp_path)); monkeypatch.setattr(gl, "ASOF", pd.Timestamp("2030-01-01"))
    gl._cache.pop(("long", name), None)
    full = pd.bdate_range("1970-01-01", "2010-12-31")
    rng = np.random.default_rng(3)
    base = pd.Series(rng.normal(0.0004, 0.012, len(full)), index=full)
    ff = base + rng.normal(0, noise, len(full))
    pd.DataFrame({"date": full.strftime("%Y-%m-%d"), "r": ff.values}).to_csv(tmp_path / "ff_T.csv", index=False)
    u = base.loc["1995-01-01":] + 0.01 / 252
    return _u(u.index, u.values)


def test_long_extend_joins_close_source_from_1973(tmp_path, monkeypatch):
    U = _setup(tmp_path, monkeypatch, 0.002, "A")
    a, info = gl.long_extend("A", {"long": [["ff_T", "match", "tr"]]}, U)
    assert info[0]["used"] and info[0]["overlap"]["corr_m"] >= 0.9
    assert str(a.index[0].date()) >= "1973-01-01" and a.index[0] < pd.Timestamp("1973-01-10")       # 1973 전은 쓰지 않는다
    assert abs(info[0]["add"]) <= gl.MATCH_CAP
    assert (a.loc["1995-01-01":, "r"].values == U["r"].values).all()                                  # 원래 구간은 그대로
    assert "idx" in a and np.isclose(a["idx"].iloc[0], 1 + a["r"].iloc[0])


def test_long_extend_drops_weak_source_and_can_be_switched_off(tmp_path, monkeypatch):
    U = _setup(tmp_path, monkeypatch, 0.03, "B")
    a, info = gl.long_extend("B", {"long": [["ff_T", "match", "tr"]]}, U)
    assert not info[0]["used"] and "상관" in info[0]["why"] and a is U
    gl._cache.pop(("long", "C"), None); monkeypatch.setenv("GRIDLAB_NO_LONG", "1")
    a, info = gl.long_extend("C", {"long": [["ff_T", "match", "tr"]]}, U)
    assert a is U and info == []
    assert gl.long_chain({"long": [["VUSTX", 0.0, "tr"]]}) == [("VUSTX", 0.0, "tr")] and gl.long_chain({}) == []


def test_french_parser_reads_the_named_column_not_its_neighbour():
    import importlib.util, os
    spec = importlib.util.spec_from_file_location("ff", os.path.join(os.path.dirname(__file__), "..", "tools", "fetch_french.py"))
    ff = importlib.util.module_from_spec(spec); spec.loader.exec_module(ff)
    text = "note line\n\n Average Value Weighted Returns -- Daily\n,NoDur,Durbl,Enrgy\n19730102,   1.00,   2.00,   3.00\n19730103,  -99.99,   0.50,  -1.00\n\n Equal Weighted\n,NoDur,Durbl,Enrgy\n19730102,9,9,9\n"
    head, rows = ff.first_block(text)
    assert head == ["NoDur", "Durbl", "Enrgy"] and len(rows) == 2                 # 첫 표(시가총액 가중)만
    assert ff.column(head, rows, "Enrgy") == [("1973-01-02", 0.03), ("1973-01-03", -0.01)]
    assert ff.column(head, rows, "NoDur") == [("1973-01-02", 0.01)]              # 없는 값(-99.99)은 뺀다
    assert ff.column(head, rows, "Durbl+Enrgy", "1973-01-03") == [("1973-01-03", -0.005)]


def test_drop_open_bar_also_drops_trailing_empty_rows():
    import pandas as pd, numpy as np
    from gridlab.data.fetch import drop_open_bar
    idx = pd.to_datetime(["2026-12-07", "2026-12-08", "2026-12-09"]).tz_localize("America/New_York")
    df = pd.DataFrame({"Close": [1.0, 2.0, np.nan]}, index=idx)
    out = drop_open_bar(df, now=pd.Timestamp("2026-12-09 20:40", tz="America/New_York"))
    assert list(out["Close"]) == [1.0, 2.0]
    df2 = pd.DataFrame({"Close": [1.0, 2.0, 3.0]}, index=idx)
    assert len(drop_open_bar(df2, now=pd.Timestamp("2026-12-09 20:40", tz="America/New_York"))) == 3
    assert len(drop_open_bar(df2, now=pd.Timestamp("2026-12-09 15:00", tz="America/New_York"))) == 2
