"""홈 알림을 띄울지 정하는 규칙 (2026-12-22 Hee: "자료를 못받아오는 알람이나 신뢰도 부족이 자주 뜨던데").

기록(2026-12-07~21, 발행 89번)을 세어 보니 43번에 알림이 붙었고, 12-18~21에는 35번 연속이었다. 대부분은 출처 하나가
몇 시간 답하지 않았지만 마지막으로 받은 값이 아직 최신인 날이었다(월간 물가를 오늘 다시 못 받아도 숫자는 같다).
그래서 '이번에 실패했나'가 아니라 '화면의 숫자가 정말 낡았나'로 정한다. 실패 자체는 숨기지 않는다:
정보 탭의 출처 표와 run_log/sources_status.json에 그대로 남고, 값 옆에는 늘 그 값의 기준일이 있다.
"""
from datetime import datetime, timezone

# 마지막으로 제대로 받은 뒤 며칠이 지나면 알리나. 날마다 바뀌는 자료는 짧게(주말·연휴를 넘길 만큼), 한 달에 한 번 나오는 자료는 길게.
LIMIT_DAYS = {"yahoo": 5, "cnn_fg": 5, "news": 5, "cboe_pc": 7, "fred": 7}
DEFAULT_DAYS = 21
OWN_RULE = ("nasdaq", "close2")          # 종가 대조는 close_notice가 따로 본다


def _when(v):
    try:
        t = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
        return t if t.tzinfo else t.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def stale_groups(status, now):
    """{묶음: dict(since, codes)}: 정한 날수보다 오래 새로 받지 못한 자료만. 한 번도 받은 적이 없으면 since=None으로 바로 알린다."""
    out = {}
    for key, v in (status or {}).items():
        group, _, code = str(key).partition(":")
        if group in OWN_RULE or not isinstance(v, dict) or v.get("ok"):
            continue
        tried = _when(v.get("last_try"))
        if tried is not None and (now - tried).total_seconds() > 2 * 86400:
            continue                                 # 이제 받지 않는 자료(목록에서 뺀 종목·계열)의 옛 실패 기록
        last = _when(v.get("last_success"))
        if last is not None and (now - last).total_seconds() < LIMIT_DAYS.get(group, DEFAULT_DAYS) * 86400:
            continue
        g = out.setdefault(group, dict(since=None, never=False, codes=[]))
        g["codes"].append(code or group)
        if last is None: g["never"] = True
        elif g["since"] is None or last < g["since"]: g["since"] = last
    return out


def stale_warnings(status, now, names, series_name=lambda c: c):
    warns = []
    for group, g in stale_groups(status, now).items():
        what = ", ".join(series_name(c) for c in g["codes"][:3]) + (f" 등 {len(g['codes'])}개" if len(g["codes"]) > 3 else "")
        tail = f"{g['since'].month}월 {g['since'].day}일 뒤로 새로 받지 못해 그때 값을 보여 줍니다" if g["since"] else "아직 한 번도 받지 못했습니다"
        warns.append(dict(level="warn", kind="stale_source", text=f"{names.get(group, group)}: {tail}" + (f" ({what})." if what != group else ".")))
    return warns


def carry_unverified(quality, prev_meta, asof):
    """둘째 출처와 견주지 못한 종목에, 언제부터 그랬는지(since = 첫 거래일)를 이어 적는다."""
    old = ((prev_meta or {}).get("close_verification") or {}).get("tickers") or {}
    for t, q in quality.items():
        if q.get("status") == "matched": continue
        p = old.get(t) or {}
        q["since"] = str(p.get("since") or p.get("primary_date") or asof) if p and p.get("status") != "matched" else asof
        if q["since"] > asof: q["since"] = asof


def close_notice(quality, asof):
    """종가 대조 알림. 두 곳이 다르다고 답한 것(불일치)은 바로, 답을 못 들은 것은 이틀째(거래일)부터 알린다.
    하루만 못 견준 날에는 종목 화면에 '야후 종가'라고만 적고, 예약 실행이 날마다 다시 견준다(daily.yml decide)."""
    out = []
    differ = [t for t, q in quality.items() if q.get("status") == "mismatch" and not q.get("held")]      # 크게 다른 종목은 새 값을 쓰지 않는다(checks.hold_back이 따로 알림)
    silent = [t for t, q in quality.items() if q.get("status") not in ("matched", "mismatch", "missing_primary", "primary_stale", "driver_stale") and str(q.get("since") or asof) < asof]
    if differ:
        out.append(dict(level="warn", kind="close_health", text=f"두 곳의 종가가 서로 다릅니다: {', '.join(differ)}. 차이가 0.5% 안이라 야후 가격을 보여 줍니다."))
    if silent:
        since = min(quality[t]["since"] for t in silent)
        out.append(dict(level="warn", kind="close_health", text=f"{int(since[5:7])}월 {int(since[8:10])}일부터 다른 곳과 종가를 견주지 못했습니다({len(silent)}종목). 야후 한 곳의 가격입니다."))
    return out


def hole_text(holes, total):
    """holes: {종목: [가격이 빈 거래일]}. 하루 등락이 며칠치로 계산됐을 수 있음을 밝힌다."""
    who = f"{len(holes)}종목" if len(holes) == total or len(holes) > 5 else ", ".join(holes)
    days = "·".join(f"{int(x[5:7])}월 {int(x[8:10])}일" for x in sorted({d for v in holes.values() for d in v}))
    return f"{who}: {days} 가격을 받지 못해 하루 등락이 며칠치로 계산됐을 수 있습니다. 다음 계산에서 다시 받습니다."
