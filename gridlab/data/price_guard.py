"""받은 종가가 정말 맞는지, 계산에 쓰기 전에 바로잡는다 (2026-12-22 최종 점검).

왜: 그전에는 야후 종가가 틀린 것을 알아채도(다른 두 곳이 같은 값으로 '아니다') 틀린 값으로 계산해 그대로 보여 주고 안내문만 붙였다.
분할 직후처럼 새 단위 가격이 옛 단위 이력 뒤에 붙으면 하루 -90% 같은 가짜 급락이 만들어질 수도 있었다. 순서대로
  1. 마지막 줄이 하루에 있을 수 없는 폭으로 움직였으면(분할이 이력에 아직 안 먹힌 경우 포함) 그 줄을 버린다.
  2. 다른 두 곳 이상이 같은 값을 말하는데 야후만 다르거나, 야후에 그날 줄이 아예 없으면 그 값을 쓴다.
     야후와 같은 값을 말하는 곳이 하나라도 있으면 건드리지 않는다. 고친 값도 1의 폭을 넘으면 쓰지 않는다.
  3. 그래도 그날 줄이 없는 종목은 이번 계산에서 빠지고(build_json), 앱은 직전 값을 '며칠 기준'과 함께 보여 준다(checks.hold_back).
고친 것은 모두 _status.json 의 note 로 남는다.
"""
import csv, os
import pandas as pd

from gridlab.data.us_equity_session import latest_session

DRIVERS = ("SPY", "QQQ")       # 여러 종목의 확률 계산에 바탕으로 쓰이지만 화면 종목은 아닌 것. 종가 대조를 같이 받는다
DAY_LIMIT = 0.22                      # 1배 종목이 하루에 움직일 수 있다고 보는 폭. 미국 시장은 S&P500이 20% 내리면 그날 거래를 멈춘다
RATIOS = (2, 3, 4, 5, 6, 8, 10, 15, 20, 25, 50)


def possible_day(ratio, lev=1):
    """어제 종가 대비 오늘 종가의 비(ratio)가 실제 하루 움직임일 수 있나."""
    if not ratio > 0:
        return False
    move = abs(ratio - 1)
    if move > DAY_LIMIT * lev:
        return False
    if move > 0.30:                   # 배수 종목은 폭이 넓어 1:2 분할(-50%)이 통과할 수 있다. 딱 떨어지는 분할 비율은 따로 막는다
        return all(abs(ratio * k - 1) > 0.03 and abs(ratio / k - 1) > 0.03 for k in RATIOS)
    return True


def same(a, b):
    return abs(a - b) <= min(0.011, min(a, b) * 0.001)


def votes(path, day):
    out = {}
    try:
        with open(path, newline="", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                if r.get("date") == day and r.get("provider"):
                    v = float(r["close"])
                    if v > 0: out[r["provider"]] = v
    except (OSError, ValueError, KeyError, TypeError, csv.Error):
        return {}
    return out


def agreed(v):
    """서로 같은 값을 말하는 곳이 둘 이상이고, 나머지 가운데 다른 값으로 뭉친 곳이 없을 때 그 값."""
    vals = list(v.values())
    best = max(vals, key=lambda x: sum(same(x, y) for y in vals), default=None)
    if best is None: return None
    n = sum(same(best, y) for y in vals)
    return best if n >= 2 and n > len(vals) - n else None


def settle_frame(df, day, v, lev=1):
    """(고친 표, 한 일 설명 또는 None). df: 야후 일봉(색인 = 날짜 글자). day: 가장 최근에 끝난 거래일. v: {출처: 종가}."""
    did = []
    close = pd.to_numeric(df["Close"], errors="coerce")
    if len(df) >= 2 and not possible_day(float(close.iloc[-1]) / float(close.iloc[-2]), lev):
        did.append(f"{str(df.index[-1])[:10]} 종가 {float(close.iloc[-1]):g}는 하루에 있을 수 없는 폭이라 뺌")
        df = df.iloc[:-1]; close = close.iloc[:-1]
    if not len(df): return df, "; ".join(did) or None
    last = str(df.index[-1])[:10]; val = agreed(v)
    if val is None or last > day: return df, "; ".join(did) or None
    if last == day:
        now = float(close.iloc[-1]); prev = float(close.iloc[-2]) if len(df) > 1 else None
        if any(same(now, x) for x in v.values()) or (prev and not possible_day(val / prev, lev)):
            return df, "; ".join(did) or None
        df = df.copy(); num = [c for c in ("Open", "High", "Low", "Close", "Adj Close") if c in df.columns]
        df[num] = df[num].astype(float); far = abs(val / now - 1) > 0.03; i = df.index[-1]
        if "Adj Close" in df.columns: df.loc[i, "Adj Close"] = float(df["Adj Close"].iloc[-1]) * val / now
        for c, pick in (("High", max), ("Low", min), ("Open", None)):          # 크게 틀린 날은 그날 고가·저가도 믿을 수 없다
            if c in df.columns:
                if far: df.loc[i, c] = val
                elif pick: df.loc[i, c] = pick(float(df[c].iloc[-1]), val)
        df.loc[i, "Close"] = val
        did.append(f"{day} 종가를 다른 {len(v)}곳의 값 {val:g}로 바로잡음(야후 {now:g})")
    else:
        prev = float(close.iloc[-1])
        if not possible_day(val / prev, lev): return df, "; ".join(did) or None
        row = {c: float("nan") for c in df.columns}
        for c in ("Open", "High", "Low", "Close"):
            if c in row: row[c] = val
        if "Adj Close" in row: row["Adj Close"] = val * float(df["Adj Close"].iloc[-1]) / prev
        for c in ("Volume", "Dividends", "Stock Splits", "Capital Gains"):
            if c in row: row[c] = 0.0
        df = pd.concat([df, pd.DataFrame([row], index=[day + str(df.index[-1])[10:]])[df.columns]])
        did.append(f"{day} 종가를 다른 {len(v)}곳의 값 {val:g}로 채움(야후 일봉 줄이 빔)")
    return df, "; ".join(did) or None


def missed_sessions(last, day):
    """last 다음 거래일부터 day까지 거래일이 몇 번인가."""
    from datetime import date, timedelta
    from gridlab.data.us_equity_session import regular_close
    a, b = date.fromisoformat(last), date.fromisoformat(day); n = 0
    while a < b:
        a += timedelta(days=1); n += regular_close(a) is not None
    return n


def empty_days(days, n=10):
    """가진 날짜(글자, 오름차순)의 마지막 n거래일 안에서 가운데가 빈 거래일들. 비어 있으면 하루 등락이 이틀치 이상으로 계산된다(2026-12-25)."""
    from datetime import date, timedelta
    from gridlab.data.us_equity_session import regular_close
    have = {str(x)[:10] for x in days[-n:]}
    if len(have) < 2: return []
    a, b, out = date.fromisoformat(min(have)), date.fromisoformat(max(have)), []
    while a < b:
        a += timedelta(days=1)
        if a < b and regular_close(a) is not None and a.isoformat() not in have: out.append(a.isoformat())
    return out


def settle(d, st, lev, now=None):
    """lev: {티커: 배수}. 화면 종목과 DRIVERS의 마지막 줄을 바로잡아 파일에 다시 적는다."""
    now = now if now is not None else pd.Timestamp.now(tz="UTC")
    day = latest_session(now.to_pydatetime() if hasattr(now, "to_pydatetime") else now)[0].isoformat()
    for t in list(lev) + [x for x in DRIVERS if x not in lev]:
        path = os.path.join(d, f"yf_{t}.csv")
        if not os.path.exists(path): continue
        try:
            df = pd.read_csv(path, index_col=0)
            if not len(df): continue
            v = votes(os.path.join(d, f"close2_{t}.csv"), day)
            if missed_sessions(str(df.index[-1])[:10], day) > 1: v = {}       # 며칠이 비었으면 한 줄만 채워서는 이력이 이어지지 않는다
            out, note = settle_frame(df, day, v, lev.get(t, 1))
            if not note: continue
            out.index.name = df.index.name or "Date"
            tmp = path + ".tmp"; out.to_csv(tmp); os.replace(tmp, path)
            print(f"  price guard {t}: {note}", flush=True)
            with st._lock: st.s.setdefault("yahoo:" + t, {}).update(note=note, last_obs=str(out.index[-1])[:10])
        except Exception as e:
            print(f"  price guard {t}: {type(e).__name__}", flush=True)
