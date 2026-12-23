"""시장 알림 (2026-12-08, Hee 요청: 큰 변화·바닥 징후·고점 징후 알림, 같은 알림 반복 금지).

새 계산이나 새 기준을 만들지 않고, 앱이 이미 내고 있고 과거 검증을 거친 숫자만 본다.
  move   시장 큰 움직임: 하루에 3종목 이상이 '자기 지난 3년 하루 변동 중 가장 큰 1%' 안에 드는 움직임
         (예측이 아니라 '보기 드문 움직임이 있었다'는 사실 알림)
  bot    분기급 바닥 형성 확률 80% 이상, 자기 자료로 한 검증을 통과한 종목만 (70% 밑으로 내려가야 다시 울림)
         미통과 종목은 tickers.json의 p_bottom_q가 비어 있어 저절로 빠진다(2026-12-09)
         2026-12-14(docs/state_table_result.md): 확률이 '지금 위치의 과거 비율'이 되면서 25종목 모두 대상이 됐다. 고점에서 조금 내려온
         조정(q_forced, 분기급 하락 미확정)은 전고점 근처로 되돌아올 때마다 80%를 넘으므로 알리지 않고, 분기급 하락이 확정된 종목만 본다.
  top    분기급 고점 형성 확률 80% 이상, 같은 조건                               (70% 밑으로 내려가야 다시 울림)
         (2026-12 검토 B2: 다른 계열 검증을 빌려 쓰는 종목(borrow, 예: INDA는 S&P500 것)은 '좋음'이어도 넣지 않는다)
  cheap  가격 위치 1/10(긴 과거 대비 가장 싼 구간), 가격 위치 검증 통과 종목만 (3 이상이 돼야 다시 울림)
  dear   가격 위치 10/10(가장 비싼 구간), 검증 통과 종목만                  (8 이하가 돼야 다시 울림)
  crash  S&P500 1년 안 −20% 확률 30% 이상(과거 검증의 가장 높은 구간)    (25% 밑으로 내려가야 다시 울림)

같은 알림 반복 막기: 조건이 '새로 켜질 때'만 한 번 울린다. 켜진 채로 있는 동안은 울리지 않고,
위 괄호의 '다시 울림' 선까지 확실히 내려간 뒤에야 다음에 다시 울릴 수 있다(경계에서 오락가락 방지).
상태는 alerts.json 안의 state에 남아 다음 실행이 이어 받는다.

폰 알림: --send 로 부르면 이번 실행에서 새로 켜진 알림을 ntfy(무료 공개 알림 서비스)로 한 번에 보낸다.
구독 이름은 GitHub 비밀값 NTFY_TOPIC 에만 둔다(공개 저장소·화면에 쓰지 말 것).
"""
import datetime as dt
import glob
import json
import os
import sys
import urllib.request

SITE_DATA = os.environ.get("GRIDLAB_SITE_DATA", os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "site", "data"))

APP_URL = "https://gmlckdqkr-star.github.io/1212/"
P_ON, P_OFF = 80, 70
CRASH_ON, CRASH_OFF = 30, 25
MOVE_Q, MOVE_MIN_N, MOVE_KEEP_DAYS = 0.99, 3, 30
LOG_MAX = 30

RULES = [
    dict(id="move", name="시장 큰 움직임", text="하루에 3종목 이상이 각자 지난 3년 동안의 하루 변동 가운데 가장 큰 1% 안에 드는 폭으로 움직이면 알립니다. 예측이 아니라 보기 드문 움직임이 있었다는 사실 알림입니다."),
    dict(id="bot", name="바닥 징후", text="분기급 하락이 확정된 종목(고점에서 분기급 기준 폭 넘게 내린 종목)에서, 바닥이 이미 형성됐을 확률이 80% 이상이 되면 알립니다. 이 확률은 과거에 지금과 같은 위치(저점에서 확정선까지 올라온 정도)였던 날들 가운데 그 저점이 끝내 지켜진 비율이고, 과거에 80% 이상으로 나온 날은 실제로도 10번에 8번쯤 지켜졌습니다. 저점에서 꽤 올라온 뒤에야 뜨므로 바닥을 미리 알려 주는 알림은 아닙니다. 고점에서 조금 내려온 조정(분기급 하락 미확정)에는 뜨지 않습니다. 70% 밑으로 내려갔다가 다시 80%를 넘어야 또 알립니다."),
    dict(id="top", name="고점 징후", text="분기급 고점이 이미 형성됐을 확률이 80% 이상이 되면 알립니다. 지금은 고점 확률이 과거 검증을 통과한 종목이 없어 뜨지 않습니다."),
    dict(id="cheap", name="가격 위치 가장 싼 구간", text="가격 위치 점수가 1/10이 되면 알립니다. 가격 위치 검증을 통과한 종목만 봅니다. 싸다는 신호이지 바닥이 났다는 신호가 아니어서, 대단위급 '바닥 이미 형성 확률'이 있는 종목은 그 값을 같이 적습니다. 3 이상으로 올라갔다가 다시 1이 돼야 또 알립니다."),
    dict(id="dear", name="가격 위치 가장 비싼 구간", text="가격 위치 점수가 10/10이 되면 알립니다. 검증 통과 종목만, 8 이하로 내려갔다가 다시 10이 돼야 또 알립니다."),
    dict(id="crash", name="급락 위험 높음", text="S&P500이 1년 안에 20% 넘게 떨어질 확률이 30% 이상(과거 검증의 가장 높은 구간)이 되면 알립니다. 평소 빈도(약 14%)보다 조금 나은 정도의 검증 결과라 참고로만 보세요. 25% 밑으로 내려갔다가 다시 30%를 넘어야 또 알립니다."),
]


def _load(name):
    try:
        return json.load(open(os.path.join(SITE_DATA, name), encoding="utf-8"))
    except Exception:
        return None


def _num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def big_moves(asof):
    """오늘(asof) 자기 지난 3년 하루 변동 상위 1% 안에 드는 종목들."""
    hits = []
    for f in sorted(glob.glob(os.path.join(SITE_DATA, "t_*.json"))):
        try:
            d = json.load(open(f, encoding="utf-8"))
            rows = [r for r in d["chart"]["daily"] if isinstance(r, list) and len(r) > 1 and _num(r[1]) and r[1] > 0]
        except Exception:
            continue
        if (d.get("close_check") or {}).get("status") == "mismatch":
            continue
        if len(rows) < 250 or rows[-1][0] != asof:
            continue
        rets = [(rows[i][1] / rows[i - 1][1] - 1) * 100 for i in range(1, len(rows))]
        past = sorted(abs(x) for x in rets[:-1])
        th = past[int(len(past) * MOVE_Q)]
        if abs(rets[-1]) >= th:
            hits.append(dict(t=d.get("ticker"), x=round(rets[-1], 1), th=round(th, 1)))
    return hits


def conditions(tk, outlook, asof):
    """지금 켜진 조건(on)과, 확실히 꺼진 조건(off)을 키별로 돌려준다. 둘 다 아니면 그대로 둔다."""
    on, off = {}, set()
    for t in (tk or {}).get("tickers", []):
        s = t.get("ticker")
        if not s:
            continue
        href = "#/t/" + s
        nm = f"{s} {t.get('name') or ''}".strip()
        if t.get("check") in ("좋음", "겨우 통과") and t.get("check_kind") == "own":       # 빌린 검증(borrow)·검증 없음은 제외
            for kind, field, word in (("bot", "p_bottom_q", "바닥"), ("top", "p_top_q", "고점")):
                p = t.get(field)
                if kind == "bot" and t.get("q_forced"):            # 고점에서 조금 내려온 조정(분기급 하락 미확정)의 저점은 '분기급 바닥'이 아니다 → 알리지 않는다
                    off.add(f"{kind}:{s}"); continue
                if _num(p) and p >= P_ON:
                    on[f"{kind}:{s}"] = dict(kind=kind, title=f"{s} {word} 징후", text=f"{nm}: 분기급 {word}이 이미 형성됐을 확률 {p:g}%", href=href)
                elif not _num(p) or p < P_OFF:
                    off.add(f"{kind}:{s}")
        else:
            off.update({f"bot:{s}", f"top:{s}"})
        sc = t.get("score")
        if t.get("score_ok") and _num(sc):
            if sc <= 1:
                pb = t.get("p_bottom_big")
                extra = f". 대단위급 바닥 이미 형성 확률은 {pb:g}% (싸다는 것과 바닥이 났다는 것은 다릅니다)" if _num(pb) else ""
                on[f"cheap:{s}"] = dict(kind="cheap", title=f"{s} 가격 위치 가장 싼 구간", text=f"{nm}: 가격 위치 {sc:g}/10 (긴 과거와 견준 수준, 검증 통과 종목){extra}", href=href)
            elif sc >= 3:
                off.add(f"cheap:{s}")
            if sc >= 10:
                on[f"dear:{s}"] = dict(kind="dear", title=f"{s} 가격 위치 가장 비싼 구간", text=f"{nm}: 가격 위치 {sc:g}/10 (긴 과거와 견준 수준, 검증 통과 종목)", href=href)
            elif sc <= 8:
                off.add(f"dear:{s}")
        else:
            off.update({f"cheap:{s}", f"dear:{s}"})
    for it in (outlook or {}).get("items", []):
        if it.get("id") != "crash":
            continue
        p = it.get("p")
        if _num(p) and p >= CRASH_ON:
            on["crash"] = dict(kind="crash", title="급락 위험 높음", text=f"S&P500 1년 안 −20% 확률 {p:g}% (평소 빈도 {it.get('base', 14)}%)", href="#/outlook/crash")
        elif not _num(p) or p < CRASH_OFF:
            off.add("crash")
    mv = big_moves(asof)
    if len(mv) >= MOVE_MIN_N:
        mv.sort(key=lambda r: -abs(r["x"]))
        down = sum(1 for r in mv if r["x"] < 0)
        word = "급락" if down * 2 > len(mv) else "급등" if down * 2 < len(mv) else "큰 등락"
        lst = ", ".join(f"{r['t']} {r['x']:+g}%" for r in mv[:6]) + (f" 외 {len(mv) - 6}개" if len(mv) > 6 else "")
        on[f"move:{asof}"] = dict(kind="move", title=f"시장 {word}: {len(mv)}종목이 보기 드문 폭으로 움직임", text=f"{asof} {lst}", href="#/news")
    return on, off


def build(now=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    meta, tk, outlook = _load("meta.json"), _load("tickers.json"), _load("outlook.json")
    prev = _load("alerts.json") or {}
    asof = (tk or {}).get("asof") or (meta or {}).get("asof")
    if not asof:
        return None
    health = (meta or {}).get("close_verification")
    # A historical probability grade and this session's checked close are different.
    checks = health.get("tickers") if isinstance(health, dict) and (meta or {}).get("asof") == asof else {}
    checks = checks if isinstance(checks, dict) else {}
    def mismatch(ticker):
        row = checks.get(ticker)
        return (isinstance(row, dict) and row.get("status") == "mismatch"
                and row.get("primary_date") == asof and row.get("secondary_date") == asof)
    if checks:
        tk = dict(tk or {}, tickers=[t for t in (tk or {}).get("tickers", []) if not mismatch(t.get("ticker"))])
    on, off = conditions(tk, outlook, asof)
    for k, alert in on.items():
        kind, _, symbol = k.partition(":")
        if kind not in {"bot", "top", "cheap", "dear"}:
            continue
        q = checks.get(symbol)
        if not (isinstance(q, dict) and q.get("status") == "matched"
                and q.get("primary_date") == asof and q.get("secondary_date") == asof):
            alert["text"] += " (야후 한 곳의 종가 기준)"      # 다른 곳이 답하지 않은 날. 두 곳이 서로 다르면 위에서 알림 자체를 뺀다
    state = {k: v for k, v in (prev.get("state") or {}).items() if isinstance(v, dict)}
    fired = []
    for k, a in on.items():
        st = state.get(k)
        if not (st and st.get("on")):
            state[k] = dict(on=True, since=asof)
            fired.append(dict(a, key=k, since=asof))
    for k in off:
        if k not in on:
            state.pop(k, None)
    cut = (dt.date.fromisoformat(asof) - dt.timedelta(days=MOVE_KEEP_DAYS)).isoformat()
    state = {k: v for k, v in state.items() if (k[5:] >= cut if k.startswith("move:") else v.get("on"))}
    active = [dict(a, key=k, since=state[k].get("since", asof)) for k, a in on.items() if not k.startswith("move:") or k == f"move:{asof}"]
    order = {"move": 0, "crash": 1, "bot": 2, "top": 3, "cheap": 4, "dear": 5}
    active.sort(key=lambda a: (order.get(a["kind"], 9), a["key"]))
    gen = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    log = ([dict(f, at=gen) for f in fired] + [x for x in prev.get("log", []) if isinstance(x, dict)])[:LOG_MAX]
    out = dict(asof=asof, generated_at=gen, run_id=_run_identity(), rules=RULES, active=active, new=[f["key"] for f in fired], log=log, state=state,
               note="자료가 새로 계산될 때(평일 아침, 미국 장 마감 뒤)만 확인합니다. 장중 실시간 알림이 아닙니다.")
    json.dump(out, open(os.path.join(SITE_DATA, "alerts.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    return out


LATE_KEY = "late"


def outage(site=None, now=None):
    """자료가 거래일 두 번 넘게 새로 들어오지 않으면 '자료 멈춤' 알림을 켠다(2026-12-22). 계산이 실패한 실행 끝에서 부른다.
    왜: 계산이 며칠 계속 실패해도 앱을 열기 전에는 알 길이 없었다. 폰 앱(APK)은 alerts.json의 active만 보므로 여기에 적으면 새로 설치하지 않아도 폰에 뜬다.
    새 계산이 성공하면 build()가 파일을 새로 만들면서 저절로 사라진다."""
    from ..data.us_equity_session import latest_session, late_after
    now = now or dt.datetime.now(dt.timezone.utc)
    site = site or SITE_DATA
    def load(name):
        try: return json.load(open(os.path.join(site, name), encoding="utf-8"))
        except (OSError, ValueError): return {}
    a, meta = load("alerts.json"), load("meta.json")
    asof = str(meta.get("asof") or "")
    if not asof or not a.get("rules"): return False
    due = dt.datetime.fromisoformat(late_after(dt.date.fromisoformat(asof)).replace("Z", "+00:00"))
    late = now >= due
    had = any(x.get("key") == LATE_KEY for x in a.get("active", []))
    if late == had: return late
    a["active"] = [x for x in a.get("active", []) if x.get("key") != LATE_KEY]
    if late:
        a["active"].insert(0, dict(kind=LATE_KEY, key=LATE_KEY, since=latest_session(now)[0].isoformat(), title="앱 자료가 새로 들어오지 않고 있습니다", href="#/info",
                                   text=f"화면의 숫자는 {int(asof[5:7])}월 {int(asof[8:10])}일 미국 장 마감 값에 멈춰 있습니다. 자동으로 다시 시도하고 있습니다."))
    with open(os.path.join(site, "alerts.json"), "w", encoding="utf-8") as fh:
        json.dump(a, fh, ensure_ascii=False, separators=(",", ":"))
    return late


def _run_identity():
    run_id = os.environ.get("GITHUB_RUN_ID")
    return run_id + ":" + os.environ.get("GITHUB_RUN_ATTEMPT", "1") if run_id else None


def send(path):
    """이번 실행에서 새로 켜진 알림을 ntfy로 한 번에 보낸다. 구독 이름이 없으면 조용히 건너뛴다."""
    topic = os.environ.get("NTFY_TOPIC", "").strip()
    try:
        a = json.load(open(path, encoding="utf-8"))
    except Exception as e:
        print("alerts: no file", e); return
    if _run_identity() and a.get("run_id") != _run_identity():
        print("alerts: file not from this run -> skip"); return
    try:   # 이번 실행에서 알림 계산이 실패해 지난 파일이 남아 있으면 같은 알림을 다시 보내지 않는다
        age = dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(a["generated_at"].replace("Z", "+00:00"))
    except Exception:
        age = None
    if age is None or age > dt.timedelta(hours=6):
        print("alerts: file not from this run -> skip"); return
    new = [x for x in a.get("active", []) if x.get("key") in set(a.get("new", []))]
    if not new:
        print("alerts: nothing new"); return
    if not topic:
        print(f"alerts: {len(new)} new, NTFY_TOPIC not set -> app banner only"); return
    big = any(x["kind"] in ("move", "crash") for x in new)
    title = new[0]["title"] if len(new) == 1 else f"CH바닥탐지 알림 {len(new)}건"
    body = "\n".join(("• " if len(new) > 1 else "") + (x["text"] if len(new) == 1 else f"{x['title']} — {x['text']}") for x in new)
    body += "\n(수리적 참고 자료이며 투자 조언이 아님)"
    msg = dict(topic=topic, title=title, message=body, priority=5 if big else 4,
               tags=["rotating_light" if big else "bell"], click=APP_URL)
    req = urllib.request.Request("https://ntfy.sh/", data=json.dumps(msg, ensure_ascii=False).encode("utf-8"),
                                 headers={"Content-Type": "application/json", "User-Agent": "gridlab-alerts"})
    for i in range(3):
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                print("alerts: sent", len(new), r.status); return
        except Exception as e:
            print("alerts: send failed", i + 1, type(e).__name__)
    sys.exit(1)


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "--outage":
        print("outage alert:", outage(sys.argv[2]))
    elif len(sys.argv) > 2 and sys.argv[1] == "--send":
        send(sys.argv[2])
    else:
        r = build()
        print("alerts:", "none" if r is None else f"{len(r['active'])} active, new={r['new']}")
