"""다가오는 일정(화면 표시 전용, 계산에는 쓰지 않음) → site/data/events.json

넣는 것
  · 경제 발표: FOMC(연준 누리집), GDP·개인소득/PCE(BEA 누리집), CPI·고용보고서·JOLTS(BLS, config/calendar_manual.yaml)
  · 미국 증시 휴장·일찍 마감(config/calendar_manual.yaml, NYSE 발표)
  · 주요 기업 실적 발표: 화면의 '주요 기업'에 나오는 회사들(야후·나스닥 실적 달력, data_raw/earn_dates.json)

시각은 뉴욕 시각으로 정하고 UTC로 적는다. 화면(앱)이 휴대폰 시각으로 바꿔 보여 주고, 이미 지난 일정은 화면에서 바로 뺀다.
그래서 자료를 새로 만들지 못한 날에도 지난 일정이 '다가오는 일정'에 남지 않는다.

따로 실행(일정만 빨리 새로): python -m gridlab.publish.events --fetch <원자료 폴더> <site/data 폴더>
"""
import json, os, re, sys
import pandas as pd
from .. import settings as S
from ..data.us_equity_session import rule_holidays

ET = "America/New_York"
HORIZON_DAYS = 120          # 이만큼 앞까지
KEEP_PAST_DAYS = 14         # 지난 실적 발표는 이만큼 기억해 '발표됨, 공시 반영 대기' 안내에 쓴다

NOTE = {
    "fomc": "기준금리 결정. 발표 직후 주가·금리·환율이 크게 움직일 때가 많습니다.",
    "cpi": "소비자물가. 금리 전망을 바꿀 수 있는 핵심 물가 지표입니다.",
    "jobs": "일자리 수와 실업률. 경기와 금리 전망에 큰 영향을 줍니다.",
    "jolts": "기업의 구인 건수. 일자리 시장이 얼마나 뜨거운지 봅니다.",
    "gdp": "경제 성장률.",
    "pce": "연준이 가장 중요하게 보는 물가 지표(PCE)가 함께 나옵니다.",
    "holiday": "미국 증시가 열리지 않습니다.",
    "early": "미국 증시가 뉴욕 시각 오후 1시에 일찍 끝납니다.",
    "earn": "분기 실적 발표. 발표 뒤 주가가 크게 움직일 수 있습니다.",
}
BIG = {"fomc", "cpi", "jobs", "pce"}          # 홈에서 먼저 보여 줄 큰 일정


def _cfg(name):
    import yaml
    return yaml.safe_load(open(os.path.join(S.ROOT, "config", name), encoding="utf-8")) or {}


def _utc(day, hhmm):
    """뉴욕 날짜·시각 → UTC ISO 문자열."""
    h, m = (int(x) for x in hhmm.split(":"))
    t = pd.Timestamp(day.strftime("%Y-%m-%d")) + pd.Timedelta(hours=h, minutes=m)
    return t.tz_localize(ET).tz_convert("UTC").strftime("%Y-%m-%dT%H:%M:%SZ")


def _item(day, kind, title, src, hhmm=None, approx=False, **kw):
    day = pd.Timestamp(day).normalize()
    at = _utc(day, hhmm) if hhmm else None
    end = (pd.Timestamp(at) + pd.Timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ") if at else _utc(day, "23:59")
    d = dict(date=day.strftime("%Y-%m-%d"), at=at, end=end, kind=kind, title=title, src=src, note=NOTE.get(kind, ""), big=kind in BIG)
    if approx: d["approx"] = True
    d.update({k: v for k, v in kw.items() if v not in (None, False, "")})
    return d


def _12h(s):
    m = re.match(r"(\d{1,2}):(\d{2}) ([AP])M", s or "")
    if not m: return None
    h = int(m.group(1)) % 12 + (12 if m.group(3) == "P" else 0)
    return f"{h:02d}:{m.group(2)}"


def econ_events(raw_dir, today):
    """경제 발표 일정. today(뉴욕 날짜) 하루 전부터."""
    today = pd.Timestamp(today).normalize()
    ev = []
    def add(d, *a, **k):
        if d >= today - pd.Timedelta(days=1): ev.append(_item(d, *a, **k))
    f = os.path.join(raw_dir, "cal_fomc.html")
    if os.path.exists(f):
        h = open(f, encoding="utf-8", errors="ignore").read()
        parts = re.split(r"(\d{4}) FOMC Meetings", h)
        for yr, yb in zip(parts[1::2], parts[2::2]):
            for mo, days in re.findall(r'fomc-meeting__month[^>]*>\s*<strong>([A-Za-z/]+)</strong>.*?fomc-meeting__date[^>]*>\s*([\d\-–]+)', yb, flags=re.S):
                try:
                    d = pd.Timestamp(f"{mo.split('/')[-1][:3]} {re.split(r'[-–]', days)[-1]} {yr}")
                    add(d, "fomc", "FOMC 금리 결정", "연준", "14:00")
                except Exception:
                    pass
    f = os.path.join(raw_dir, "cal_bea.html")
    if os.path.exists(f):
        h = open(f, encoding="utf-8", errors="ignore").read()
        txt = re.sub(r"<[^>]+>", " ", h); txt = re.sub(r"\s+", " ", txt)
        for m in re.finditer(r"([A-Z][a-z]+ \d{1,2})\s+(\d{1,2}:\d{2} [AP]M)\s+[A-Za-z ]*?(GDP|Personal Income and Outlays)[^A-Z]{0,80}", txt):
            try:
                d = pd.Timestamp(f"{m.group(1)} {today.year}")
                if d < today - pd.Timedelta(days=30): d = d + pd.DateOffset(years=1)
                gdp = m.group(3) == "GDP"
                add(d, "gdp" if gdp else "pce", "GDP 성장률" if gdp else "개인소득·PCE 물가", "BEA", _12h(m.group(2)) or "08:30")
            except Exception:
                pass
    man = _cfg("calendar_manual.yaml")
    for e in man.get("events") or []:
        try:
            d = pd.Timestamp(e["date"]); t = str(e["event"]); k = e.get("kind")
            if not k: k = "cpi" if t.startswith("CPI") else "jobs" if t.startswith("고용") else "jolts" if t.startswith("JOLTS") else "other"
            tm = e.get("time") or {"cpi": "08:30", "jobs": "08:30", "jolts": "10:00"}.get(k)
            add(d, k, t, e.get("source", "수동"), tm)
        except Exception:
            pass
    # 2026-12-22: 손으로 적은 표가 끝난 뒤에도 비지 않게. 휴장일은 거래소 규칙으로, 물가·고용·구인 발표일은 FRED가 알려 주는 날짜로 잇는다
    typed = [e for e in man.get("events") or [] if e.get("date")]
    last_hol = max((str(e["date"]) for e in typed if e.get("kind") in ("holiday", "early")), default="")
    for y in (today.year, today.year + 1):
        closed, early = rule_holidays(y)
        for d, nm in closed.items():
            if str(d) > last_hol: add(pd.Timestamp(d), "holiday", f"미국 증시 휴장 ({nm})", "NYSE", None)
        for d in early:
            if str(d) > last_hol: add(pd.Timestamp(d), "early", "미국 증시 일찍 마감", "NYSE", "13:00")
    try: rel = json.load(open(os.path.join(raw_dir, "cal_fred.json"), encoding="utf-8"))
    except (OSError, ValueError): rel = {}
    for k, (nm, tm, pre) in {"cpi": ("CPI 소비자물가", "08:30", "CPI"), "jobs": ("고용보고서", "08:30", "고용"), "jolts": ("JOLTS 구인", "10:00", "JOLTS")}.items():
        last = max((str(e["date"]) for e in typed if str(e["event"]).startswith(pre)), default="")
        for d in rel.get(k) or []:
            if d > last: add(pd.Timestamp(d), k, nm, "FRED", tm)
    ev = sorted({(e["date"], e["title"]): e for e in ev}.values(), key=lambda e: (e["date"], e["at"] or "~"))
    return ev


def manual_stale(today, raw_dir=None):
    """앞으로의 물가·고용·구인 발표일이 3개 미만이면(손으로 적은 표도 끝나고 FRED 날짜도 못 받음) 알린다."""
    man = _cfg("calendar_manual.yaml")
    fut = [e for e in man.get("events") or [] if e.get("source") == "BLS" and pd.Timestamp(e["date"]) >= pd.Timestamp(today)]
    n = len(fut)
    try:
        rel = json.load(open(os.path.join(raw_dir or S.DATA, "cal_fred.json"), encoding="utf-8"))
        n += sum(pd.Timestamp(d) >= pd.Timestamp(today) for v in rel.values() if isinstance(v, list) for d in v)
    except (OSError, ValueError):
        pass
    return n < 3


def _shown_companies(site_dir):
    comps = _cfg("companies.yaml")
    try:
        f = json.load(open(os.path.join(site_dir, "fundamentals.json"), encoding="utf-8"))
        tks = [c["ticker"] for c in (f.get("companies") or []) + (f.get("semis") or []) if c.get("ticker")]
    except Exception:
        tks = []
    if not tks: tks = list(comps)[:13]
    return [(t, (comps.get(t) or {}).get("name", t)) for t in tks]


def earnings_events(raw_dir, site_dir, today):
    """화면 '주요 기업'에 나오는 회사들의 다음 실적 발표.
    날짜: 야후 날짜가 하나(회사 확정)면 그것, 범위면 첫날(추정 표시).
    시각: 그 회사가 최근 네 번 실적 공시를 늘 장 시작 전에 냈는지 마감 뒤에 냈는지(SEC). 분 단위는 달라 '쯤'으로 적는다."""
    today = pd.Timestamp(today).normalize()
    f = os.path.join(raw_dir, "earn_dates.json")
    if not os.path.exists(f): return [], False
    j = json.load(open(f))
    yh, habit = j.get("yahoo") or {}, j.get("habit") or {}
    out = []
    for tk, name in _shown_companies(site_dir):
        ys = sorted(d for d in (yh.get(tk) or []) if pd.Timestamp(d) >= today - pd.Timedelta(days=1))
        if not ys: continue
        day, est = ys[0], len(ys) > 1
        if (pd.Timestamp(day) - today).days > HORIZON_DAYS: continue
        hhmm, when = {"pre": ("08:00", "보통 장 시작 전"), "after": ("16:30", "보통 장 마감 뒤")}.get(habit.get(tk), (None, None))
        out.append(_item(day, "earn", f"{name} 실적 발표", "야후", hhmm, approx=bool(hhmm), tk=tk, when=when, est=est))
    return out, bool(j.get("yahoo_old"))


def build(site_dir, raw_dir=None, now=None):
    raw_dir = raw_dir or S.DATA
    now = pd.Timestamp(now) if now is not None else pd.Timestamp.now(tz="UTC")
    if now.tzinfo is None: now = now.tz_localize("UTC")
    today = now.tz_convert(ET).tz_localize(None).normalize()
    path = os.path.join(site_dir, "events.json")
    try: prev = json.load(open(path, encoding="utf-8"))
    except Exception: prev = {}
    econ = econ_events(raw_dir, today)
    for k in ("fomc", "gdp", "pce"):            # 연준·BEA 누리집을 이번에 못 받았으면 이전 파일의 앞날 일정을 그대로 쓴다
        if not any(e["kind"] == k for e in econ):
            econ += [x for x in prev.get("items") or [] if x.get("kind") == k and pd.Timestamp(x["date"]) >= today - pd.Timedelta(days=1)]
    earn, earn_old = earnings_events(raw_dir, site_dir, today)
    if not earn and prev.get("items"):          # 실적 날짜를 못 받았으면 이전 것 가운데 아직 안 지난 것을 그대로
        earn = [x for x in prev["items"] if x.get("kind") == "earn" and pd.Timestamp(x["date"]) >= today - pd.Timedelta(days=1)]
        earn_old = True
    items = [e for e in econ + earn if (pd.Timestamp(e["date"]) - today).days <= HORIZON_DAYS]
    items.sort(key=lambda e: (e["at"] or e["end"], e["title"]))
    # 지난 실적 발표 기억: 이전 파일에 '다가오는 일정'으로 있었고 지금은 지난 것(최근 14일)
    recent = dict(prev.get("recent_earn") or {})
    for x in (prev.get("items") or []) + items:
        if x.get("kind") == "earn" and x.get("tk") and pd.Timestamp(x["end"]) < now:
            recent[x["tk"]] = x["date"]
    recent = {k: v for k, v in recent.items() if (today - pd.Timestamp(v)).days <= KEEP_PAST_DAYS}
    for x in items:                              # 다시 다가오는 일정에 있으면 '지난 발표'에서 빼지 않는다(날짜가 앞당겨진 경우 등)
        if x.get("kind") == "earn" and x.get("tk") in recent and pd.Timestamp(x["end"]) >= now and recent[x["tk"]] >= x["date"]: recent.pop(x["tk"])
    out = dict(generated_at=now.strftime("%Y-%m-%dT%H:%M:%SZ"), today_et=today.strftime("%Y-%m-%d"), items=items, recent_earn=recent,
               econ_stale=manual_stale(today, raw_dir), earn_old=earn_old,
               note="시각은 휴대폰 시각(한국이면 한국 시각)으로 바꿔 보여 줍니다. 실적 발표 시각은 그 회사가 지난 네 번 공시를 낸 때로 어림한 것이라 '쯤'으로 적었습니다. "
                    "실적 날짜 가운데 '추정'은 회사가 아직 확정하지 않은 날짜입니다. 경제 발표는 연준·BEA·BLS 공식 일정, 휴장일은 NYSE 발표입니다.")
    tmp = path + ".tmp"
    json.dump(out, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    os.replace(tmp, path)
    return out


def main(argv):
    """--fetch <원자료 폴더> <site/data>: 일정 원자료(연준·BEA·실적)만 받고 events.json만 새로 만든다."""
    args = [a for a in argv[1:] if a != "--fetch"]
    raw = args[0] if args else S.DATA
    site = args[1] if len(args) > 1 else os.path.join(S.ROOT, "site", "data")
    if "--fetch" in argv:
        from ..data import fetch
        fetch.fetch_all(raw, ["cal", "earn"])
    o = build(site, raw)
    print("events:", len(o["items"]), "items,", sum(1 for x in o["items"] if x["kind"] == "earn"), "earnings")


if __name__ == "__main__":
    main(sys.argv)
