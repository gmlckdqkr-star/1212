"""2026-12-21 홈 알림 글: 실적 발표일은 나스닥 달력(시간대 구분)만 실패한 날에 무엇이 빠졌는지를 그대로 알린다."""
import ast, os

SRC = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "gridlab", "publish", "build_json.py"), encoding="utf-8").read()


def _load():
    tree = ast.parse(SRC); ns = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "SRC_NAMES" for t in node.targets):
            exec(compile(ast.Module([node], []), "src_names", "exec"), ns)
        if isinstance(node, ast.FunctionDef) and node.name == "source_warning":
            exec(compile(ast.Module([node], []), "source_warning", "exec"), ns)
    return ns


def test_only_the_timing_source_failing_is_an_information_line():
    ns = _load(); f = ns["source_warning"]; names = ns["SRC_NAMES"]
    w = f(dict(name=names["earn"], ok=False, note="실패: nasdaq → 마지막 정상값 사용"))
    assert w["level"] == "info" and "장 시작 전" in w["text"] and "실패" not in w["text"]
    both = f(dict(name=names["earn"], ok=False, note="실패: yahoo, nasdaq → 마지막 정상값 사용"))
    assert both["level"] == "warn" and both["text"].startswith(names["earn"])           # 날짜 출처까지 실패하면 경고 그대로
    fred = f(dict(name=names["fred"], ok=False, note="실패: GDP → 마지막 정상값 사용"))
    assert fred == dict(level="warn", text=names["fred"] + ": 실패: GDP → 마지막 정상값 사용")
