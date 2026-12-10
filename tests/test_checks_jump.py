"""발행 전 검사 6번(원인 없는 급변) 시험 (gridlab/publish/checks.py)."""
import datetime as dt, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from gridlab.publish import checks as ck

NOW = dt.datetime(2026, 12, 10, 3, 0, tzinfo=dt.timezone.utc)

def _doc(asof, price, p, kind="bottom", direction="고점 대비 조정 중"):
    key = "p_bottom_in" if kind == "bottom" else "p_top_in"
    return {"ticker": "EWY", "asof": asof, "price": price,
            "quarterly": {"phase": "down" if kind == "bottom" else "up", key: {"value": p},
                          "state": {"direction": direction}}}

def _jump_errs(prev, new):
    return [e for e in ck.check_ticker(new, prev, NOW) if "확률" in e and "→" in e]

def test_real_ewy_case_passes():
    # 2026-12-09 실제: 147 → 151(+2.7%), 35 → 58%. 직전 저점 바로 위라 가격으로 설명됨.
    assert _jump_errs(_doc("2026-12-08", 147.0, 35), _doc("2026-12-09", 151.0, 58)) == []

def test_flat_price_still_blocked():
    e = _jump_errs(_doc("2026-12-08", 147.0, 35), _doc("2026-12-09", 147.5, 58))
    assert len(e) == 1 and "EWY" in e[0]

def test_wrong_direction_blocked():
    # 가격이 올랐는데 '바닥 이미 지남' 확률이 크게 내림 → 설명 안 됨
    assert len(_jump_errs(_doc("2026-12-08", 147.0, 58), _doc("2026-12-09", 151.0, 35))) == 1

def test_too_steep_blocked():
    # 가격 2% 오르는데 40%p 오름(1%당 20%p) → 설명 안 됨
    assert len(_jump_errs(_doc("2026-12-08", 100.0, 20), _doc("2026-12-09", 102.0, 60))) == 1

def test_price_down_bottom_down_passes():
    assert _jump_errs(_doc("2026-12-08", 100.0, 50), _doc("2026-12-09", 97.5, 27)) == []

def test_top_probability_direction():
    # 상승 중 '고점 이미 지남' 확률은 가격이 내리면 오름
    assert _jump_errs(_doc("2026-12-08", 100.0, 30, "top"), _doc("2026-12-09", 97.5, 52, "top")) == []
    assert len(_jump_errs(_doc("2026-12-08", 100.0, 30, "top"), _doc("2026-12-09", 102.5, 52, "top"))) == 1

def test_big_price_move_and_state_change_still_cause():
    assert _jump_errs(_doc("2026-12-08", 100.0, 20), _doc("2026-12-09", 94.0, 60)) == []
    assert _jump_errs(_doc("2026-12-08", 100.0, 20), _doc("2026-12-09", 100.0, 60, direction="하락 확정")) == []

if __name__ == "__main__":
    for k, f in list(globals().items()):
        if k.startswith("test_"): f(); print("ok", k)
