"""다가오는 일정(events.json) 만들기 시험. 실행: python3 tests/test_events.py"""
import json, os, shutil, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from gridlab.publish import events as E

def setup():
    d = tempfile.mkdtemp(); raw = os.path.join(d, "raw"); site = os.path.join(d, "site"); os.makedirs(raw); os.makedirs(site)
    open(os.path.join(raw, "cal_fomc.html"), "w").write(
        '<h4>2026 FOMC Meetings</h4><div class="fomc-meeting__month col"><strong>Dec</strong></div><div class="fomc-meeting__date col">8-9</div>'
        '<h4>2027 FOMC Meetings</h4><div class="fomc-meeting__month col"><strong>January</strong></div><div class="fomc-meeting__date col">26-27</div>')
    open(os.path.join(raw, "cal_bea.html"), "w").write("<td>December 23</td><td>8:30 AM</td><td>GDP (Third Estimate)</td><td>December 23 10:00 AM Personal Income and Outlays</td>")
    json.dump({"companies": [{"ticker": "MU"}, {"ticker": "MSFT"}, {"ticker": "NVDA"}, {"ticker": "AVGO"}], "semis": []}, open(os.path.join(site, "fundamentals.json"), "w"))
    json.dump({"yahoo": {"MU": ["2026-12-16"], "MSFT": ["2027-01-26", "2027-01-30"], "NVDA": ["2027-02-24", "2027-03-01"], "AVGO": ["2026-12-10"]},
               "habit": {"MU": "after", "MSFT": "pre"}},
              open(os.path.join(raw, "earn_dates.json"), "w"))
    return d, raw, site

def main():
    d, raw, site = setup()
    try:
        o = E.build(site, raw, now="2026-12-11T07:30:00Z")
        by = {(x["kind"], x.get("tk") or x["title"]): x for x in o["items"]}
        mu = by[("earn", "MU")]
        assert mu["at"] == "2026-12-16T21:30:00Z" and mu["when"] == "보통 장 마감 뒤" and mu.get("approx"), mu      # 뉴욕 16:30 = UTC 21:30
        ms = by[("earn", "MSFT")]
        assert ms["date"] == "2027-01-26" and ms["est"] is True and ms["at"] == "2027-01-26T13:00:00Z", "야후가 범위면 첫날, 추정으로"
        nv = by[("earn", "NVDA")]
        assert nv["est"] is True and nv["at"] is None and not nv.get("when"), "때를 모르면 적지 않는다"
        fomc = [x for x in o["items"] if x["kind"] == "fomc"]
        assert [x["date"] for x in fomc] == ["2027-01-27"], "지난 FOMC(12-09)는 이틀 전이라 빠짐"
        assert fomc[0]["at"] == "2027-01-27T19:00:00Z", "뉴욕 14:00(겨울) = UTC 19:00"
        pce = [x for x in o["items"] if x["kind"] == "pce"][0]
        assert pce["at"] == "2026-12-23T15:00:00Z", "BEA 표의 10:00 AM을 읽음"
        hol = [x for x in o["items"] if x["kind"] == "holiday"]
        assert hol and hol[0]["date"] == "2026-12-25" and hol[0]["at"] is None
        jobs = [x for x in o["items"] if x["title"].startswith("고용보고서 (2027-03)")][0]
        assert jobs["at"] == "2027-04-02T12:30:00Z", "서머타임(4월) 08:30 = UTC 12:30"
        assert o["recent_earn"].get("AVGO") == "2026-12-10", "어제 발표한 실적은 '지난 발표'로 기억"
        assert all(x["at"] is None or x["end"] > x["at"] for x in o["items"])
        # 일주일 뒤: 원자료가 끊겨도(실적 파일 없음, 연준 누리집 없음) 이전 파일의 앞날 일정을 쓴다
        os.remove(os.path.join(raw, "earn_dates.json")); os.remove(os.path.join(raw, "cal_fomc.html"))
        o2 = E.build(site, raw, now="2026-12-18T07:30:00Z")
        assert o2["recent_earn"].get("MU") == "2026-12-16", o2["recent_earn"]
        assert any(x["kind"] == "fomc" for x in o2["items"]), "연준 일정은 이전 것을 이어 씀"
        assert any(x.get("tk") == "MSFT" for x in o2["items"]) and o2["earn_old"]
        assert not any(x.get("tk") == "MU" for x in o2["items"])
        print("ok test_events")
    finally:
        shutil.rmtree(d)

if __name__ == "__main__":
    main()
