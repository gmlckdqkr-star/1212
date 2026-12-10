"""외부 검토 2차 1번: docs/multitest_result.json 판정이 화면 규칙으로 이어지는지."""
from gridlab.calib import multitest as mt
from gridlab.publish import build_json as B


def test_verdicts_loaded():
    assert mt.verdict("sentiment", "breadth_q10_lo") == "검증됨"
    for g in ("L1", "COUNTRY", "SECTOR"):
        assert mt.demoted("bottom_groups", g)
    assert mt.demoted("global_risk", "oil_jump") and mt.demoted("score", "IWM")
    assert mt.verdict("score", "VOO") is None


def test_check_label_for_demoted():
    sc = dict(kind="own", skill=dict(status="demoted"))
    assert B._check(sc) == "참고만"
    sc = dict(kind="borrow", skill=dict(status="demoted"))
    assert B._check(sc) == "참고만"
