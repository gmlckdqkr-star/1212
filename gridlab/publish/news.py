"""핵심 뉴스(화면 표시 전용). 시장이 평소보다 크게 움직인 날의 뉴스 제목만 남긴다.

규칙(사람이 읽을 수 있게 단순하게):
  1. S&P500·나스닥100·VIX·10년 금리 가운데 하나라도 그날 움직임이 평소 하루 움직임
     (직전 60거래일의 표준편차)의 2배를 넘으면 '크게 움직인 날'.
  2. 그런 날에 나온 제목만 남긴다(연준 발표 먼저, 그다음 출처별 노출 순서대로 번갈아, 하루 최대 8개).
  3. 주말·휴일에 나온 뉴스는 다음 거래일에 붙인다.
점수를 매기지 않고, 어떤 계산에도 넣지 않는다. 그날 나온 뉴스일 뿐 원인이라고 단정하지 않는다.
"""
import json, os, re
import numpy as np, pandas as pd
from .. import settings as S
from ..macro.load import yf

WATCH = [("^GSPC", "S&P500", "pct"), ("^NDX", "나스닥100", "pct"), ("^VIX", "VIX", "pt"), ("^TNX", "10년 금리", "pp")]
UNIT = {"pct": "%", "pt": "", "pp": "%p"}
Z_BIG, WIN, N_DAYS, MAX_PER_DAY, MAX_LATEST = 2.0, 60, 10, 8, 10
ORDER = ["fed", "g_market", "g_fed", "g_semi", "mw"]
FEED_NAME = {"fed": "연준 발표(영문)", "g_market": "뉴욕증시", "g_fed": "연준·금리", "g_semi": "반도체", "mw": "MarketWatch(영문)"}
RULE = dict(
    text="S&P500·나스닥100·VIX·10년 금리 가운데 하나라도 평소 하루 움직임(최근 60거래일)의 2배 넘게 움직인 날의 뉴스 제목만 남깁니다.",
    limits=["그날 나온 뉴스일 뿐, 시장이 움직인 원인이라고 단정할 수 없습니다.",
            "점수를 매기지 않고 어떤 계산에도 쓰지 않습니다. 제목과 링크만 보여 줍니다.",
            "무료 공개 피드(구글 뉴스 검색, 연준, MarketWatch)에 올라온 것만 보입니다. 빠진 뉴스가 있을 수 있습니다.",
            "연준 발표는 통화정책 관련 제목(FOMC, 금리, 대차대조표)만 싣습니다.",
            "뉴스를 모으기 시작하기 전의 날짜는 크게 움직였어도 제목이 없을 수 있습니다."])
# 연준 보도자료 가운데 통화정책 관련만(은행 규제·행사 안내 등은 뺀다). 점수가 아니라 고정 규칙.
FED_RE = re.compile(r"FOMC|Open Market|monetary policy|discount rate|federal funds|balance sheet|interest rate", re.I)
_fed_ok = lambda x: x.get("f") != "fed" or bool(FED_RE.search(str(x.get("t", ""))))

def moves():
    """거래일별: 지표가 평소의 몇 배 움직였나."""
    rows = {}
    cal = None          # 거래일 달력은 첫 지표(S&P500)의 날짜로 정한다
    for tk, name, kind in WATCH:
        e = yf(tk)
        if e is None or len(e) < WIN + 30: continue
        if cal is None: cal = set(e.index[-(N_DAYS + 5):])
        c = e["Close"].dropna()
        d = c.pct_change() * 100 if kind == "pct" else c.diff()
        z = (d / d.rolling(WIN).std().shift(1)).tail(N_DAYS + 5)
        for dt_, zz in z.items():
            if np.isfinite(zz) and dt_ in cal:
                rows.setdefault(dt_.strftime("%Y-%m-%d"), []).append(dict(name=name, chg=round(float(d.loc[dt_]), 2), unit=UNIT[kind], x=round(abs(float(zz)), 1)))
    return rows

def _key(t):
    return re.sub(r"[\W_]+", "", t)[:14].lower()

def _pick(items, limit):
    """점수 없이 고른다: 연준 발표 먼저(최대 2개), 그다음 출처별 노출 순서대로 번갈아. 비슷한 제목은 하나만."""
    by = {f: sorted([x for x in items if x.get("f") == f], key=lambda x: (x.get("r", 99), x.get("ts", ""))) for f in ORDER}
    out, seen = [], set()
    def take(x):
        k = _key(x.get("t", ""))
        if not k or k in seen or len(out) >= limit: return
        seen.add(k); out.append({a: x[a] for a in ("f", "t", "u", "s", "ts") if x.get(a)})
    for x in by["fed"][:2]: take(x)
    for i in range(40):
        for f in ORDER[1:]:
            if i < len(by[f]): take(by[f][i])
    return out

def build(site_dir, raw_path=None):
    mv = moves()
    tdays = sorted(mv.keys())[-N_DAYS:]
    if not tdays: raise RuntimeError("no market data")
    raw_path = raw_path or os.path.join(S.DATA, "news_raw.json")
    raw = json.load(open(raw_path, encoding="utf-8")) if os.path.exists(raw_path) else []
    raw = [x for x in raw if isinstance(x, dict) and str(x.get("u", "")).startswith("https://") and x.get("t") and x.get("ts") and _fed_ok(x)]
    prev = {}
    try: prev = json.load(open(os.path.join(site_dir, "news.json"), encoding="utf-8"))
    except Exception: pass
    prev_days = {d.get("date"): d for d in prev.get("days", []) if isinstance(d, dict)}
    # 뉴스 날짜(미국 동부 기준) → 그날 또는 그 뒤 첫 거래일
    assign = {}
    all_days = sorted(mv.keys())
    for x in raw:
        et = pd.Timestamp(x["ts"]).tz_convert("America/New_York").strftime("%Y-%m-%d")
        day = next((d for d in all_days if d >= et), None)
        if day: assign.setdefault(day, []).append(x)
    days = []
    for d in reversed(tdays):
        m = sorted(mv[d], key=lambda r: -r["x"]); big = bool(m and m[0]["x"] >= Z_BIG)
        items = []
        if big:
            old = [dict(x, r=i) for i, x in enumerate(y for y in (prev_days.get(d, {}).get("items", []) or []) if isinstance(y, dict) and _fed_ok(y))]      # 앞서 실은 것은 그대로 두고 빈자리만 채운다
            items = (old + _pick([x for x in assign.get(d, []) if _key(x["t"]) not in {_key(o["t"]) for o in old}], MAX_PER_DAY))[:MAX_PER_DAY]
            items = [{a: x[a] for a in ("f", "t", "u", "s", "ts") if x.get(a)} for x in items]
        days.append(dict(date=d, big=big, moves=m, items=items))
    latest = _pick(sorted(raw, key=lambda x: x["ts"], reverse=True)[:60], MAX_LATEST) if raw else (prev.get("latest") or [])
    latest = sorted(latest, key=lambda x: x.get("ts", ""), reverse=True)
    out = dict(asof=tdays[-1], rule=RULE, feeds=FEED_NAME, days=days, latest=latest,
               fetched=max((x["ts"] for x in raw), default=prev.get("fetched")))
    json.dump(out, open(os.path.join(site_dir, "news.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    return out
