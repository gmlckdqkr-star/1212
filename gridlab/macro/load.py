"""원자료 읽기. 모든 읽기는 기준일(S.ASOF)까지만 자른다."""
import json, os
import numpy as np, pandas as pd
import yaml
from .. import settings as S

def fred(sid, asof=None):
    f = os.path.join(S.DATA, f"fred_{sid}.csv")
    if not os.path.exists(f): return None
    x = pd.read_csv(f); x["date"] = pd.to_datetime(x["date"]); s = x.set_index("date")["value"].astype(float).dropna()
    return s.loc[:asof or S.ASOF]

def yf(t, asof=None):
    f = os.path.join(S.DATA, f"yf_{t.replace('^', '_').replace('=', '_')}.csv")
    if not os.path.exists(f): return None
    df = pd.read_csv(f, index_col=0)
    df.index = pd.to_datetime(df.index, utc=True).tz_convert("America/New_York").tz_localize(None).normalize()
    return df[~df.index.duplicated(keep="last")].sort_index().loc[:asof or S.ASOF]

def status():
    f = os.path.join(S.DATA, "_status.json")
    return json.load(open(f)) if os.path.exists(f) else {}

def cfg(name):
    return yaml.safe_load(open(os.path.join(S.ROOT, "config", name), encoding="utf-8"))

def pctile(hist, v):
    """v의 과거 분포 내 백분위(0~100)."""
    h = np.asarray(pd.Series(hist).dropna(), float)
    if len(h) < 10 or v is None or not np.isfinite(v): return None
    return float((h < v).mean() * 100 + (h == v).mean() * 50)

def band(p, rules=None):
    if p is None: return None
    b = (rules or cfg("rules_text.yaml"))["bands"]
    if p >= b["extreme_high"]: return "extreme_high"
    if p >= b["high"]: return "high"
    if p <= b["extreme_low"]: return "extreme_low"
    if p < b["low"]: return "low"
    return "mid"

def yoy(s, tol_days=4):
    """달력 기준 전년비(%): 1년 전 같은 날짜(±tol_days)의 값과 비교. 빠진 달이 있어도 13개월 전과 비교하는 일이 없다."""
    s = s.dropna()
    prev = s.reindex(s.index - pd.DateOffset(years=1), method="nearest", tolerance=pd.Timedelta(days=tol_days))
    out = pd.Series(s.values / prev.values - 1, index=s.index) * 100
    return out.dropna()

def diff_cal(s, max_gap_days=40):
    """전기 대비 변화. 직전 관측이 max_gap_days보다 멀면(빠진 달) 비워 둔다."""
    s = s.dropna(); d = s.diff(); gap = s.index.to_series().diff().dt.days
    return d[gap <= max_gap_days].dropna()

def chg(s, days):
    """달력 기준 days일 전 값 대비 변화."""
    if s is None or len(s) < 2: return None
    past = s.loc[:s.index[-1] - pd.Timedelta(days=days)]
    return None if len(past) == 0 else float(s.iloc[-1] - past.iloc[-1])

def spark(s, n=60, years=1):
    if s is None or len(s) == 0: return []
    x = s.loc[s.index[-1] - pd.DateOffset(years=years):]
    if len(x) > n: x = x.iloc[np.linspace(0, len(x) - 1, n).astype(int)]
    return [[d.strftime("%Y-%m-%d"), round(float(v), 4)] for d, v in x.items()]

def stale_days(d):
    if d is None: return None
    return int(np.busday_count(pd.Timestamp(d).date(), S.ASOF.date()))
