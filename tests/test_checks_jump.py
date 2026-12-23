"""발행 전 검사 6번(원인 없는 급변) 시험 (gridlab/publish/checks.py)."""
import datetime as dt, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from gridlab.publish import checks as ck

NOW = dt.datetime(2026, 12, 10, 3, 0, tzinfo=dt.timezone.utc)

def _doc(asof, price, p, kind="bottom", direction="고점 대비 조정 중", ref=None):
    key = "p_bottom_in" if kind == "bottom" else "p_top_in"
    st = {"direction": direction}
    if ref is not None:
        st["prior_low" if kind == "bottom" else "run_high"] = ref
    return {"ticker": "EWY", "asof": asof, "price": price,
            "quarterly": {"phase": "down" if kind == "bottom" else "up", key: {"value": p},
                          "state": st}}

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

def test_real_2026_12_10_near_prior_low_passes():
    # 2026-12-10 실제(SCHD·XLV·XLF): 직전 저점 쪽으로 2~3% 내리며 남은 거리를 크게 좁힘 → 가격으로 설명됨
    assert _jump_errs(_doc("2026-12-09", 35.2, 76, ref=33.9), _doc("2026-12-10", 34.28, 39)) == []
    assert _jump_errs(_doc("2026-12-09", 184.0, 54, ref=177.0), _doc("2026-12-10", 179.95, 23)) == []
    assert _jump_errs(_doc("2026-12-09", 56.2, 41, ref=54.4), _doc("2026-12-10", 54.68, 8)) == []

def test_near_prior_low_still_checks_size_and_direction():
    # 거리의 30%만 좁혔는데 45%p 내림 → 설명 안 됨
    assert len(_jump_errs(_doc("2026-12-09", 100.0, 70, ref=90.0), _doc("2026-12-10", 97.0, 25))) == 1
    # 저점 쪽으로 내렸는데 바닥 확률이 크게 오름 → 방향이 틀림
    assert len(_jump_errs(_doc("2026-12-09", 35.2, 39, ref=33.9), _doc("2026-12-10", 34.28, 76))) == 1
    # 저점에서 멀어지는(오르는) 쪽은 거리 규칙을 쓰지 않음: 2% 오르며 40%p 오름은 여전히 막힘
    assert len(_jump_errs(_doc("2026-12-09", 100.0, 20, ref=99.0), _doc("2026-12-10", 102.0, 60))) == 1

def test_top_near_run_high():
    # 상승 중 최고가 쪽으로 다가가면 '고점 이미 지남' 확률이 가파르게 내릴 수 있음
    assert _jump_errs(_doc("2026-12-09", 100.0, 60, "top", ref=103.0), _doc("2026-12-10", 102.5, 25, "top")) == []

if __name__ == "__main__":
    for k, f in list(globals().items()):
        if k.startswith("test_"): f(); print("ok", k)

def test_method_change_day_not_compared():
    # 신뢰도 높이기 3차: 계산 방식이 '과거 비율 표'로 바뀐 날은 전날 값과 견주지 않는다(가격 변화 없이 58 → 12여도 통과). 그다음 날부터는 다시 견준다.
    new = _doc("2026-12-15", 147.2, 12); new["quarterly"]["p_bottom_in"]["table"] = {"value": 12, "used": True}
    assert _jump_errs(_doc("2026-12-14", 147.0, 58), new) == []
    nxt = _doc("2026-12-16", 147.3, 60); nxt["quarterly"]["p_bottom_in"]["table"] = {"value": 60, "used": True}
    assert len(_jump_errs(new, nxt)) == 1


def _tdoc(asof, price, p, x, forced=True, depth=8, low="2026-12-01"):
    d = _doc(asof, price, p)
    d["quarterly"]["p_bottom_in"]["table"] = dict(value=p, used=True, x_pct=x, depth_pct=depth, forced=forced)
    d["quarterly"]["state"]["prior_low_date"] = low
    return d

def test_table_days_judged_by_position():
    """2026-12-14: 과거 비율 표를 쓰는 날끼리는 가격이 아니라 위치(x)로 설명되는지 본다."""
    # 얕은 조정: 가격은 0.3% 올랐을 뿐인데 위치가 5% → 85%로 바뀌어 확률 33 → 66% (가격 규칙이면 막혔을 날)
    assert _jump_errs(_tdoc("2026-12-14", 100.0, 33, 5), _tdoc("2026-12-15", 100.3, 66, 85)) == []
    # 같은 자리인데 답이 30%p 달라짐 → 막힘
    e = _jump_errs(_tdoc("2026-12-14", 100.0, 33, 40), _tdoc("2026-12-15", 100.1, 63, 41))
    assert len(e) == 1 and "위치" in e[0]
    # 위치는 올랐는데 확률이 크게 내림 → 막힘
    assert len(_jump_errs(_tdoc("2026-12-14", 100.0, 60, 40), _tdoc("2026-12-15", 101.0, 35, 55))) == 1
    # 위치가 조금 바뀌었는데 너무 크게 바뀜(5%p 움직임에 40%p) → 막힘
    assert len(_jump_errs(_tdoc("2026-12-14", 100.0, 30, 40), _tdoc("2026-12-15", 100.5, 70, 45))) == 1
    # 새 저점(직전 저점 날짜 바뀜)·조정 깊이 바뀜·확정 하락으로 바뀜 → 견주지 않음
    assert _jump_errs(_tdoc("2026-12-14", 100.0, 70, 80), _tdoc("2026-12-15", 97.0, 15, 0, low="2026-12-15")) == []
    assert _jump_errs(_tdoc("2026-12-14", 100.0, 70, 80), _tdoc("2026-12-15", 98.0, 15, 0, depth=12)) == []
    assert _jump_errs(_tdoc("2026-12-14", 100.0, 70, 80), _tdoc("2026-12-15", 98.0, 15, 0, forced=False, depth=100)) == []
    # 20%p 안쪽 변화는 위치가 그대로여도 통과
    assert _jump_errs(_tdoc("2026-12-14", 100.0, 40, 40), _tdoc("2026-12-15", 100.0, 55, 40)) == []


def test_steady_days_judged_by_todays_own_value():
    """2026-12-23: 섞은 값은 위치가 살짝 내린 날에도 따라 오를 수 있다. 멀쩡한 날을 막지 않고, 섞기 전 값이 이상하면 여전히 막는다."""
    def s(asof, p, day, x):
        d = _tdoc(asof, 100.0, p, x); d["quarterly"]["p_bottom_in"]["table"]["day"] = day; return d
    assert _jump_errs(s("2026-12-14", 45, 85, 92), s("2026-12-15", 66, 84, 91)) == []
    assert len(_jump_errs(s("2026-12-14", 45, 40, 40), s("2026-12-15", 58, 72, 41))) == 1
    assert _jump_errs(_tdoc("2026-12-14", 100.0, 60, 60), s("2026-12-15", 50, 58, 58)) == []
