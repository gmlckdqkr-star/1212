"""'어제와 달라진 점'이 같은 날 다시 계산해도 직전 거래일과 견주는지 확인."""
import json, importlib


def _bj(tmp_path, monkeypatch):
    monkeypatch.setenv("GRIDLAB_SITE_DATA", str(tmp_path))
    import gridlab.publish.build_json as bj
    return importlib.reload(bj)


def _row(t, price, pb=None, pt=None):
    return dict(ticker=t, price=price, p_bottom_q=pb, p_top_q=pt)


def test_same_day_rerun_keeps_previous_day_base(tmp_path, monkeypatch):
    bj = _bj(tmp_path, monkeypatch)
    json.dump(dict(asof="2026-12-04", tickers=[_row("AAA", 10, 30), _row("BBB", 20, None, 40), _row("CCC", 5, 50)]), open(tmp_path / "tickers.json", "w"))
    today = [_row("AAA", 9, 18), _row("BBB", 21, None, 52), _row("CCC", 5, 52)]
    ch, prev = bj.changes_vs_previous(today, "2026-12-07")
    assert ch == ["AAA 분기급 바닥 확률 30% → 18% (가격 10 → 9)", "BBB 분기급 고점 확률 40% → 52% (가격 20 → 21)"]
    assert prev["asof"] == "2026-12-04" and prev["rows"]["AAA"]["p_bottom_q"] == 30
    # 첫 실행 결과가 저장된 뒤 같은 날 다시 계산: 결과가 그대로여야 한다
    json.dump(dict(asof="2026-12-07", tickers=today, prev=prev), open(tmp_path / "tickers.json", "w"))
    ch2, prev2 = bj.changes_vs_previous(today, "2026-12-07")
    assert ch2 == ch and prev2 == prev


def test_pullback_low_is_not_called_a_quarterly_bottom(tmp_path, monkeypatch):
    bj = _bj(tmp_path, monkeypatch)
    base = {"AAA": dict(price=10, p_bottom_q=30, p_top_q=None)}
    assert bj._changes(base, [dict(_row("AAA", 11, 40), q_forced=True)]) == ["AAA 조정 저점 확률 30% → 40% (가격 10 → 11)"]


def test_no_base_keeps_written_sentences(tmp_path, monkeypatch):
    bj = _bj(tmp_path, monkeypatch)
    today = [_row("AAA", 9, 18)]
    json.dump(dict(asof="2026-12-07", tickers=today), open(tmp_path / "tickers.json", "w"))
    json.dump(dict(asof="2026-12-07", changes_today=["앞서 적은 문장"]), open(tmp_path / "meta.json", "w"))
    assert bj.changes_vs_previous(today, "2026-12-07") == (["앞서 적은 문장"], None)
    (tmp_path / "tickers.json").unlink()
    assert bj.changes_vs_previous(today, "2026-12-07") == ([], None)


def test_month_tail_never_labels_a_future_month_end(monkeypatch):
    import pandas as pd
    from gridlab.macro import load as L
    monkeypatch.setattr(L.S, "ASOF", pd.Timestamp("2026-12-07"))
    d = pd.Series(range(40), index=pd.bdate_range("2026-10-14", periods=40), dtype=float)      # 일간, 끝은 2026-12-08 이전
    d = d.loc[:"2026-12-04"]
    m = d.resample("ME").last()
    assert m.index[-1] == pd.Timestamp("2026-12-31")
    out = L.month_tail(m, d)
    assert list(out.index.strftime("%Y-%m-%d")) == ["2026-10-31", "2026-11-30", "2026-12-04"] and out.iloc[-1] == d.iloc[-1]
    mo = pd.Series([1.0, 2.0], index=pd.to_datetime(["2026-09-01", "2026-10-01"]))               # 월간: 지난 달 월말 표기는 그대로 둔다
    mm = mo.resample("ME").last()
    assert list(L.month_tail(mm, mo).index.strftime("%Y-%m-%d")) == ["2026-09-30", "2026-10-31"]
