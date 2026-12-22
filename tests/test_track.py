"""실전 기록장 채점 규칙 시험 (gridlab/publish/track.py)."""
import os, sys, tempfile
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from gridlab.publish import track as tr

def _px(d, t, closes, lows=None, highs=None, start="2027-01-04"):
    idx = pd.bdate_range(start, periods=len(closes))
    df = pd.DataFrame({"Close": closes, "Low": lows or closes, "High": highs or closes}, index=idx.strftime("%Y-%m-%d"))
    df.to_csv(os.path.join(d, f"yf_{t}.csv"))
    return idx

def _row(**k):
    r = dict(asof="", ticker="", kind="", value="50", shown="1", base="", ref="", ref_date="", validated="", y="", resolved="")
    r.update({a: str(b) for a, b in k.items()}); return r

def test_bottom_broken_and_held():
    with tempfile.TemporaryDirectory() as d:
        idx = _px(d, "AAA", [10, 11, 12, 11, 9.5, 10], lows=[10, 11, 12, 11, 9.4, 10])
        _px(d, "BBB", [10, 11, 12, 13, 14, 15])
        a = str(idx[0].date())
        rows = [_row(asof=a, ticker="AAA", kind="bottom", ref=9.8, ref_date=a),
                _row(asof=a, ticker="BBB", kind="bottom", ref=9.8, ref_date=a),
                _row(asof=str(idx[2].date()), ticker="BBB", kind="top", ref=12, ref_date=str(idx[2].date()))]
        out = tr.resolve(pd.DataFrame(rows, columns=tr.COLS), d)
        assert out.loc[0, "y"] == "0" and out.loc[0, "resolved"] == str(idx[4].date())    # 저점 아래로 → 깨짐
        assert out.loc[1, "y"] == "1" and out.loc[1, "resolved"] == str(idx[2].date())    # 상승 파동으로 바뀜 → 지켜짐
        assert out.loc[2, "y"] == "0"                                                    # 고점 위로 → 고점 깨짐

def test_score_and_crash_need_full_year():
    with tempfile.TemporaryDirectory() as d:
        n = 300; c = list(np.linspace(100, 120, n)); lo = list(c); lo[10] = 79
        idx = _px(d, "SPY", c, lows=lo)
        a = str(idx[0].date())
        rows = [_row(asof=a, ticker="SPY", kind="score", value=2, ref=100, ref_date=a, validated=1),
                _row(asof=a, ticker="SPY", kind="crash", value=20),
                _row(asof=a, ticker="SPY", kind="surge", value=20),
                _row(asof=str(idx[-5].date()), ticker="SPY", kind="surge", value=20)]
        out = tr.resolve(pd.DataFrame(rows, columns=tr.COLS), d)
        assert abs(float(out.loc[0, "y"]) - (c[252] / 100 - 1) * 100) < 0.11
        assert out.loc[1, "y"] == "1"            # −20% 닿음
        assert out.loc[2, "y"] == "0"            # 1년 지나도 +30% 못 닿음
        assert out.loc[3, "y"] == ""             # 아직 1년 안 됨 → 미확정

def test_summary_counts_episode_once():
    rows = [_row(asof="2027-01-0%d" % i, ticker="AAA", kind="bottom", value=v, base=40, ref=10, ref_date="2026-12-30", y=1, resolved="2027-02-01")
            for i, v in ((4, 70), (5, 30), (6, 30))]
    s = tr.summary(pd.DataFrame(rows, columns=tr.COLS))
    it = [x for x in s["items"] if x["kind"] == "bottom"][0]
    assert it["episodes"] == 1 and it["records"] == 3 and it["mean_pred"] == 70

if __name__ == "__main__":
    for k, f in list(globals().items()):
        if k.startswith("test_"): f(); print("ok", k)

def test_table_method_scored_apart():
    """2026-12-14: '과거 비율'로 시작한 하락과 예전 계산값으로 시작한 하락은 따로 채점한다. 옛 기록(method 칸 없음)도 읽힌다."""
    old = [_row(asof="2026-12-08", ticker="AAA", kind="bottom", value=30, base=50, ref=10, ref_date="2026-12-01", y=0, resolved="2026-12-10"),
           _row(asof="2026-12-14", ticker="AAA", kind="bottom", value=20, base=45, ref=10, ref_date="2026-12-01", y=0, resolved="2026-12-10", method="table")]   # 예전에 시작한 하락은 예전 쪽
    new = [_row(asof="2026-12-14", ticker="BBB", kind="bottom", value=80, base=45, ref=20, ref_date="2026-12-12", y=1, resolved="2026-12-20", method="table"),
           _row(asof="2026-12-15", ticker="BBB", kind="bottom", value=85, base=45, ref=20, ref_date="2026-12-12", y=1, resolved="2026-12-20", method="table")]
    d = pd.DataFrame(old + new)                                   # _row에는 method가 없을 수 있다 → 빈칸
    d["method"] = d["method"].fillna("") if "method" in d else ""
    s = tr.summary(d)
    b = [x for x in s["items"] if x["kind"] == "bottom"]
    assert [x["name"] for x in b] == ["바닥 확률 (과거 비율)", "바닥 확률 (예전 계산값)"]
    assert b[0]["episodes"] == 1 and b[0]["records"] == 2 and b[0]["mean_pred"] == 80 and b[0]["held_pct"] == 100 and b[0]["held_n"] == 1
    assert b[1]["episodes"] == 1 and b[1]["records"] == 2 and b[1]["mean_pred"] == 30
    assert s.get("notes")
    s0 = tr.summary(pd.DataFrame(old[:1], columns=[c for c in tr.COLS if c != "method"]))        # method 칸이 없는 옛 기록만
    assert [x["name"] for x in s0["items"] if x["kind"] == "bottom"] == ["바닥 확률"]      # 안내 문구(notes)는 12-20부터 옛 기록에도 항상 붙는다

def test_today_rows_marks_table(tmp_path):
    import json
    q = dict(phase="down", state=dict(prior_low=10, prior_low_date="2026-12-01"),
             p_bottom_in=dict(value=62, table=dict(value=62, base=47, used=True)))
    json.dump(dict(asof="2026-12-14", tickers=[dict(ticker="AAA", score=None)]), open(tmp_path / "tickers.json", "w"))
    json.dump(dict(quarterly=q), open(tmp_path / "t_AAA.json", "w"))
    _, rows = tr.today_rows(str(tmp_path))
    assert rows[0]["method"] == "table" and rows[0]["base"] == 47 and rows[0]["shown"] == 1
    q["p_bottom_in"] = dict(value=30, demoted=True, base=54, table=dict(value=40, base=47, used=False))      # 참고만 구간: 예전처럼
    json.dump(dict(quarterly=q), open(tmp_path / "t_AAA.json", "w"))
    _, rows = tr.today_rows(str(tmp_path))
    assert rows[0]["method"] == "" and rows[0]["base"] == 54 and rows[0]["shown"] == 0
