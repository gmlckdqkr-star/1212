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

def hist_monthly(name, col):
    """config/history 의 옛 월평균 자료(월말 날짜로 맞춤). 없으면 None."""
    f = os.path.join(S.ROOT, "config", "history", name)
    if not os.path.exists(f): return None
    d = pd.read_csv(f, comment="#")
    s = pd.Series(d[col].astype(float).values, index=pd.to_datetime(d["month"]) + pd.offsets.MonthEnd(0)).dropna()
    return s.loc[:S.ASOF]

def splice_monthly(s, old, min_overlap=60):
    """일별 계열 s 앞에 옛 월평균 계열 old를 이어 붙인 월평균 계열을 만든다(실제 자료끼리만 잇는다).
    겹치는 달의 중앙값 비율로 수준을 맞추고, 얼마나 잘 맞는지를 함께 돌려준다. 겹침이 부족하면 None."""
    if s is None or old is None or len(old) == 0: return None
    g = s.resample("ME")
    new = g.mean()[(g.count() >= 15)].dropna()
    new = new[new.index <= s.index[-1]]                     # 끝나지 않은 달은 뺀다
    both = pd.DataFrame({"o": old, "n": new}).dropna()
    if len(both) < min_overlap: return None
    k = float((both["n"] / both["o"]).median())
    head = old[old.index < new.index[0]] * k
    if len(head) < 12: return None
    info = dict(since=int(head.index[0].year), joined=new.index[0].strftime("%Y-%m"), overlap=int(len(both)), factor=round(k, 3),
                corr=round(float(both["o"].corr(both["n"])), 3), dev=round(float((both["n"] / (both["o"] * k) - 1).abs().median() * 100), 1))
    return pd.concat([head, new]), info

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

def month_tail(m, s):
    """월말로 묶은 계열 m의 끝을 실제 마지막 관측(s의 끝)에 맞춘다.
    이번 달은 아직 끝나지 않았으므로 월말 날짜(앞날)로 적지 않고, 마지막으로 관측된 날짜로 적는다."""
    if m is None or s is None or len(m) == 0 or len(s) == 0: return m
    if m.index[-1] > S.ASOF: return pd.concat([m[m.index < s.index[-1]], s.iloc[-1:]])
    if s.index[-1] > m.index[-1]: return pd.concat([m, s.iloc[-1:]])
    return m

def series_pack(s, digits=3):
    """화면 추이 차트용: 1년(촘촘), 5년, 전체(성기게)."""
    s = s.dropna()
    def ds(x, n):
        if len(x) > n: x = x.iloc[np.linspace(0, len(x) - 1, n).astype(int)]
        return [[d.strftime("%Y-%m-%d"), round(float(v), digits)] for d, v in x.items()]
    if len(s) == 0: return {}
    end = s.index[-1]
    return {"1y": ds(s.loc[end - pd.DateOffset(years=1):], 260), "5y": ds(s.loc[end - pd.DateOffset(years=5):], 260), "all": ds(s, 400)}

def wsts_monthly():
    """WSTS 역사 청구액 엑셀(Monthly Data 시트)의 Worldwide 행 → 월별 매출(10억 달러)."""
    f = os.path.join(S.DATA, "wsts_hist.xlsx")
    if not os.path.exists(f): return None
    x = pd.read_excel(f, sheet_name="Monthly Data", header=None)
    year = None; vals = {}
    for _, r in x.iterrows():
        c0 = r.iloc[0]
        if isinstance(c0, (int, float)) and not pd.isna(c0) and 1980 < float(c0) < 2100: year = int(c0); continue
        if year and isinstance(c0, str) and c0.strip().lower() == "worldwide":
            for m in range(12):
                v = r.iloc[1 + m]
                if isinstance(v, (int, float)) and not pd.isna(v) and v > 0: vals[pd.Timestamp(year=year, month=m + 1, day=1) + pd.offsets.MonthEnd(0)] = float(v) / 1e6
    if not vals: return None
    return pd.Series(vals).sort_index()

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

# 발표 주기별 '정상' 지연(거래일). 이보다 오래된 값일 때만 화면에 '몇 거래일 전 값' 경고를 붙인다(2026-12 검토 B5-1:
# 예전에는 주기와 상관없이 하루만 지나도 붙어서 월간·분기 자료(M2 등)에는 늘 경고가 떠 있었다).
STALE_LIMIT = {"일간": 3, "주간": 10, "월간": 65, "분기": 150}
def freq_of(s):
    """최근 관측 간격(달력일 중앙값)으로 발표 주기를 짐작한다."""
    if s is None or len(s) < 3: return "일간"
    gap = float(np.median(np.diff(s.index[-13:].values).astype("timedelta64[D]").astype(float)))
    return "일간" if gap <= 4 else "주간" if gap <= 10 else "월간" if gap <= 45 else "분기"
def stale_late(s):
    """마지막 값이 그 주기의 정상 지연보다 오래됐는지."""
    if s is None or len(s) == 0: return None
    return stale_days(s.index[-1]) > STALE_LIMIT[freq_of(s)]
