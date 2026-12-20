"""2026-12-21 홈 알림 글: 실적 발표일은 나스닥 달력(시간대 구분)만 실패한 날에 무엇이 빠졌는지를 그대로 알린다."""
import ast, json, os

import pandas as pd

SRC = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "gridlab", "publish", "build_json.py"), encoding="utf-8").read()


def _load():
    tree = ast.parse(SRC); ns = dict(json=json, pd=pd, os=os)
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "SRC_NAMES" for t in node.targets):
            exec(compile(ast.Module([node], []), "src_names", "exec"), ns)
        if isinstance(node, ast.FunctionDef) and node.name in ("source_warning", "earn_dates_all_from_yahoo"):
            exec(compile(ast.Module([node], []), node.name, "exec"), ns)
    return ns


def test_only_the_timing_source_failing_is_an_information_line():
    ns = _load(); f = ns["source_warning"]; names = ns["SRC_NAMES"]
    only_timing = dict(name=names["earn"], ok=False, note="실패: nasdaq → 마지막 정상값 사용")
    w = f(only_timing, True)
    assert w["level"] == "info" and "장 시작 전" in w["text"] and "실패" not in w["text"]
    old = f(only_timing, False)                                                         # 나스닥의 지난 날짜를 쓰는 회사가 있으면 경고로 남긴다
    assert old["level"] == "warn" and "바뀌었을 수 있습니다" in old["text"] and f(only_timing)["level"] == "warn"
    both = f(dict(name=names["earn"], ok=False, note="실패: yahoo, nasdaq → 마지막 정상값 사용"), True)
    assert both["level"] == "warn" and both["text"].startswith(names["earn"])           # 날짜 출처까지 실패하면 경고 그대로
    fred = f(dict(name=names["fred"], ok=False, note="실패: GDP → 마지막 정상값 사용"), True)
    assert fred == dict(level="warn", text=names["fred"] + ": 실패: GDP → 마지막 정상값 사용")


def test_dates_count_as_fresh_only_when_every_nasdaq_dated_company_has_one_yahoo_date(tmp_path):
    g = _load()["earn_dates_all_from_yahoo"]; p = tmp_path / "earn_dates.json"; today = "2026-12-20"
    def put(yahoo, nasdaq): p.write_text(json.dumps(dict(yahoo=yahoo, nasdaq=nasdaq)))
    put({"NVDA": ["2027-02-24"]}, {"NVDA": {"date": "2027-02-24", "time": "time-after-hours"}})
    assert g(p, today) is True
    put({"NVDA": ["2027-02-24", "2027-02-28"]}, {"NVDA": {"date": "2027-02-25", "time": ""}})
    assert g(p, today) is False                                                         # 야후가 범위(확정 전)면 나스닥의 지난 날짜가 화면에 나온다
    put({}, {"AAPL": {"date": "2027-01-28", "time": ""}})
    assert g(p, today) is False
    put({"NVDA": ["2027-02-24", "2027-02-28"]}, {"AAPL": {"date": "2026-10-29", "time": ""}})
    assert g(p, today) is True                                                          # 이미 지난 나스닥 날짜는 화면에 쓰이지 않는다
    assert g(tmp_path / "none.json", today) is False
