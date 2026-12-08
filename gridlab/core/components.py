
# components.py — 통합 앙상블에 들어가는 '과거 통계형' 입력 벡터를 데이터에서 직접 계산해 components.json으로 저장 (재현용)
#   수준(SOXX 약세장 종가 저점 구간) : ② 과거 반도체 대약세장 깊이, ③ 3배 ETF 유사국면, ④ 10년 추세채널 z
#   시점(신저가 시 최종 저점 시기)    : ② 대약세장 지속기간, ③ 3배 ETF 유사국면, ④ 매출 증가율 정점 후 시차, ⑦ 중간선거 이후 계절성
#   규칙: 구간별 빈도(%) -> (약세장별 동일가중과 단순빈도의 평균) -> 소표본 보정(각 칸 +s%p 후 정규화; 수준 s=3, 시점 s=2)
import sys, json
from .. import settings as S
import numpy as np, pandas as pd
from . import gridlib as gl, cycle_state as cs_
OUT = S.OUT
CS = cs_.get()                                             # 사이클 상태(기준일 자료): 대고점 날짜, SOXX 환산 고점·저점 종가, 구간 경계
px = cs_.soxx_px()                                          # 반도체 기초지수를 기준일 SOXX 종가로 환산
ASOF = S.ASOF; PEAK_DATE = pd.Timestamp(CS["top_date"])
PEAK_CLOSE = CS["soxx_peak_close"]; LOW_CLOSE = CS["soxx_low_close"]; LOW_CLOSE_DATE = CS["soxx_low_close_date"]
EDGES = np.array(CS["soxx_edges"])
DATE_EDGES = cs_.date_edges()
def lbin(level): return int(np.searchsorted(-EDGES, -level, side="left"))                 # 0: 첫 경계 이상 ... 5: 마지막 경계 미만
def dbin(date): return int(np.searchsorted(np.array(DATE_EDGES, dtype="datetime64[ns]"), np.datetime64(pd.Timestamp(date)), side="left"))
def freq(idx, w=None, k=6):
    idx = np.asarray(idx); w = np.ones(len(idx)) if w is None else np.asarray(w, dtype=float); w = w/w.sum()
    return np.array([w[idx == j].sum()*100 for j in range(k)])
def smooth(p, s): p = np.asarray(p, dtype=float) + s; return p/p.sum()*100
def add_months(d0, m): return pd.Timestamp(d0) + pd.Timedelta(days=float(m)*30.4375)
res = {"meta": dict(PEAK_CLOSE=PEAK_CLOSE, LOW_CLOSE=LOW_CLOSE, asof=str(ASOF.date())), "level": {}, "date": {}}
print("SOXX(환산) 고점 종가 %.2f, 종가 저점 %.2f (%.1f%%)" % (PEAK_CLOSE, LOW_CLOSE, (LOW_CLOSE/PEAK_CLOSE-1)*100))

# ---------- 수준 ②: 과거 대약세장(3배 합성 SOXL 대사이클 기준)의 기초지수 종가 최대낙폭 -> 이번 고점에 적용
TOPS = ["1995-08-17", "1997-08-21", "2000-03-14", "2004-01-20", "2020-01-24", "2022-01-04", "2024-07-11"]
BOTS = ["1996-07-16", "1998-10-08", "2002-10-08", "2008-11-21", "2020-03-18", "2022-10-13", "2025-04-07"]
rows = []
for a, b in zip(TOPS, BOTS):
    seg = px.loc[pd.Timestamp(a) - pd.Timedelta(days=120): pd.Timestamp(b) + pd.Timedelta(days=7)]
    pk = seg.loc[:pd.Timestamp(a) + pd.Timedelta(days=30)].idxmax(); lo = seg.loc[pk:].idxmin()
    rows.append(dict(top=a, bottom=b, peak_close_date=str(pk.date()), low_close_date=str(lo.date()), dd=float(seg[lo]/seg[pk]-1), months=float((pd.Timestamp(b) - pd.Timestamp(a)).days/30.4375)))
B = pd.DataFrame(rows); print(B.round(3).to_string(index=False))
cur_dd = LOW_CLOSE/PEAK_CLOSE - 1
deep = B[B["dd"] <= cur_dd + 0.005].copy(); deep["soxx_eq_low"] = PEAK_CLOSE*(1 + deep["dd"])
raw = freq([lbin(x) for x in deep["soxx_eq_low"]])
res["level"]["2"] = dict(vec=smooth(raw, 3).round(1).tolist(), raw=raw.round(1).tolist(), n=int(len(deep)), detail=deep.round(3).to_dict("records"), rule="이번 낙폭(%.1f%%) 이상에 도달한 과거 대약세장 %d회의 최종 종가 낙폭을 이번 고점 종가에 적용" % (cur_dd*100, len(deep)))
print("수준②", res["level"]["2"]["raw"], "->", res["level"]["2"]["vec"])

# ---------- 수준 ③ / 시점 ③: 3배 ETF 유사국면(big_analog_instances.csv; 현재 약세장 제외)
A = pd.read_csv(f"{OUT}/big_analog_instances.csv"); A = A[A["top_date"] < CS["top_date"]].copy(); A["held"] = A["held"].astype(str) == "True"
fin = A[A["held"]].set_index("top_date")["soxx_dd_at_low"]
A["further_soxx"] = (1 + A["top_date"].map(fin)/100.0)/(1 + A["soxx_dd_at_low"]/100.0) - 1
A["level"] = LOW_CLOSE*(1 + A["further_soxx"]); A["lb"] = [lbin(x) for x in A["level"]]
A["w_ep"] = 1.0/A.groupby("top_date")["held"].transform("size")
raw = freq(A["lb"]); ep = freq(A["lb"], A["w_ep"])
res["level"]["3"] = dict(vec=smooth(0.5*raw + 0.5*ep, 3).round(1).tolist(), raw=raw.round(1).tolist(), episode_weighted=ep.round(1).tolist(), n=int(len(A)), n_episodes=int(A["top_date"].nunique()), held=int(A["held"].sum()),
                         rule="-85%% 이상 하락 후 저점 대비 종가 +55%% 반등한 과거 %d회(약세장 %d개)의 이후 기초지수 추가 낙폭을 현재 종가 저점에 적용" % (len(A), A["top_date"].nunique()))
print("수준③ raw", raw.round(1), "episode", ep.round(1), "->", res["level"]["3"]["vec"])
NH = A[~A["held"]].copy(); NH["db"] = [dbin(add_months(ASOF, m)) for m in NH["months_to_final"]]; NH["w_ep"] = 1.0/NH.groupby("top_date")["held"].transform("size")
raw = freq(NH["db"]); ep = freq(NH["db"], NH["w_ep"])
res["date"]["3"] = dict(vec=smooth(0.5*raw + 0.5*ep, 2).round(1).tolist(), raw=raw.round(1).tolist(), episode_weighted=ep.round(1).tolist(), n=int(len(NH)), rule="위 유사국면 중 저점이 깨진 %d회의 '최종 저점까지 개월'을 오늘부터 적용" % len(NH))
print("시점③ raw", raw.round(1), "episode", ep.round(1), "->", res["date"]["3"]["vec"])

# ---------- 수준 ④: 10년 추세채널 z (과거 대바닥의 z를 오늘 채널의 3·6개월 뒤 수준으로 환산)
def z_at(dt, years=10):
    s = px.loc[:dt].iloc[-int(252*years):]; x = np.arange(len(s))/252.0; y = np.log(s.values); b, a = np.polyfit(x, y, 1); r = y - (a + b*x); return r[-1]/r.std()
zl = {dt: float(z_at(dt)) for dt in ("2018-12-24", "2020-03-20", "2022-10-14", "2025-04-08")}
s = px.iloc[-2520:]; x = np.arange(len(s))/252.0; y = np.log(s.values); b, a = np.polyfit(x, y, 1); sd = (y - (a + b*x)).std()
lv = []; det = []
for dt, z in zl.items():
    for h in (0.25, 0.5):
        v = float(np.exp(a + b*(x[-1] + h) + z*sd)); lv.append(v); det.append(dict(low=dt, z=round(z, 2), horizon_months=int(h*12), soxx_level=round(v, 1)))
raw = freq([lbin(v) for v in lv])
res["level"]["4"] = dict(vec=smooth(raw, 3).round(1).tolist(), raw=raw.round(1).tolist(), detail=det, z_now=float(z_at(ASOF)), z_at_low=float(z_at(LOW_CLOSE_DATE)), sd=float(sd), trend_pct=float((np.exp(b)-1)*100),
                         rule="최근 4회 대바닥(2018·2020·2022·2025)의 10년 추세채널 z값(-1.2~-3.4)을 현재 채널의 3·6개월 뒤 가격으로 환산")
print("수준④ z", {k: round(v, 2) for k, v in zl.items()}, "levels", np.round(lv, 0), "raw", raw.round(1), "->", res["level"]["4"]["vec"])

# ---------- 시점 ②: 대약세장 지속기간(대고점->대바닥; 3배 합성 기준) 중 현재 경과(%.1f개월)보다 긴 것
el = (ASOF - PEAK_DATE).days/30.4375
D2 = B[B["months"] > el].copy(); D2["bottom_date"] = [add_months(PEAK_DATE, m) for m in D2["months"]]
raw = freq([dbin(x) for x in D2["bottom_date"]])
res["date"]["2"] = dict(vec=smooth(raw, 2).round(1).tolist(), raw=raw.round(1).tolist(), durations_months=B["months"].round(1).tolist(), elapsed=round(el, 1), implied_dates=[str(x.date()) for x in D2["bottom_date"]],
                        rule="과거 대약세장 7회의 지속기간 중 현재 경과(%.1f개월)보다 긴 %d회를 %s 고점에 더함" % (el, len(D2), CS["top_date"]))
print("시점② durations", B["months"].round(1).tolist(), "implied", res["date"]["2"]["implied_dates"], "raw", raw.round(1), "->", res["date"]["2"]["vec"])

# ---------- 시점 ④: 매출 전년비 정점 -> SOX 저점 시차 (wsts3.py 표의 'SOX bottom months after YoY peak' 7개 사이클), 정점=2026-10(최신치가 최고) 가정
lags = [13, 26, 3, 13, 17, 22, 16]; yoy_peak = pd.Timestamp("2026-10-31")
dts = [add_months(yoy_peak, m) for m in lags]
raw = freq([dbin(max(x, ASOF + pd.Timedelta(days=1))) for x in dts])
res["date"]["4"] = dict(vec=smooth(raw, 2).round(1).tolist(), raw=raw.round(1).tolist(), lags_months=lags, implied_dates=[str(x.date()) for x in dts], rule="과거 7개 사이클에서 매출 전년비 정점 후 3~26개월(중앙 16개월) 뒤 SOX 저점 -> 2026-10 정점 가정에 적용")
print("시점④ implied", res["date"]["4"]["implied_dates"], "raw", raw.round(1), "->", res["date"]["4"]["vec"])

# ---------- 시점 ⑦: 중간선거 이후 계절성 — 선거 약 1개월 뒤(지금과 같은 시점)부터 12개월간 종가 최저점이 나온 시기
elec = ["1994-11-08", "1998-11-03", "2002-11-05", "2006-11-07", "2010-11-02", "2014-11-04", "2018-11-06", "2022-11-08"]
rows = []
for e in elec:
    i = px.index.searchsorted(pd.Timestamp(e)) + 21; seg = px.iloc[i:i+253]
    j = int(np.argmin(seg.values)); rows.append(dict(year=e[:4], start=str(seg.index[0].date()), low_date=str(seg.index[j].date()), months_after=round(j/21.0, 1), drawdown=round((seg.values[j]/seg.values[0]-1)*100, 1), ret12=round((seg.values[-1]/seg.values[0]-1)*100, 1)))
M = pd.DataFrame(rows); print(M.to_string(index=False))
raw = freq([dbin(add_months(ASOF, m)) for m in M["months_after"]])
res["date"]["7"] = dict(vec=smooth(raw, 2).round(1).tolist(), raw=raw.round(1).tolist(), detail=M.to_dict("records"), rule="중간선거 8회: 선거 약 1개월 뒤부터 12개월 동안의 종가 최저점 시기(개월)를 오늘부터 적용")
print("시점⑦ raw", raw.round(1), "->", res["date"]["7"]["vec"])
json.dump(res, open(f"{OUT}/components.json", "w"), ensure_ascii=False, indent=1)
print("saved components.json")
