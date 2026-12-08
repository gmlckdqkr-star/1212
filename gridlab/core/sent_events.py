
# sent_events.py — 심리(공포) 이벤트 스터디: 반도체지수가 고점 대비 크게 빠진(신저가) 상태에서 VIX가 급등(종가>=TH)한 뒤 10% 이상 반등한 시점(=지금과 같은 자리)의 이후 결과
#   최종 저점 = 그 약세장의 '대바닥'(3배 합성 SOXL 기준 x5 상승 전 저점; big2.py의 대사이클 목록)까지의 기초지수 종가 최저
import sys
from .. import settings as S
import numpy as np, pandas as pd
from . import gridlib as gl, cycle_state as cs_
pd.set_option("display.width", 250); pd.set_option("display.max_rows", 200)
CS = cs_.get()                                       # 사이클 상태(기준일 자료)
px = cs_.soxx_px()                                   # 반도체 기초지수(1994~)를 기준일 SOXX 종가로 환산
vix = pd.read_csv(S.DATA + "/yf__VIX.csv", index_col=0)["Close"]
vix.index = pd.to_datetime(vix.index.astype(str).str[:10])   # 야후 원자료는 시간대 포함/미포함이 섞여 있어 날짜만 쓴다
vix = vix[~vix.index.duplicated(keep="last")].sort_index().loc[:S.ASOF].reindex(px.index).ffill()
c = px.values; n = len(c); dates = px.index
roll_max = pd.Series(c).rolling(756, min_periods=60).max().values
roll_min250 = pd.Series(c).rolling(250, min_periods=60).min().values
dd = c/roll_max - 1
MAJOR_BOTTOMS = ["1996-07-16", "1998-10-08", "2002-10-08", "2008-11-21", "2020-03-18", "2022-10-13", "2025-04-07"]
MB = [dates.searchsorted(pd.Timestamp(d)) for d in MAJOR_BOTTOMS]
def study(TH=33.0, DD=-0.35, bounce=0.10, gap=40, verbose=True):
    panic = (vix.values >= TH) & (dd <= DD)
    idxs = np.where(panic)[0]
    clusters = []
    for i in idxs:
        if not clusters or i - clusters[-1][-1] > gap: clusters.append([i])
        else: clusters[-1].append(i)
    rows = []
    for cl in clusters:
        s = cl[0]
        m = c[s]; mi = s; t0 = None
        for j in range(s, n):
            if c[j] < m: m, mi = c[j], j
            if c[j] >= (1+bounce)*m and j > mi: t0 = j; break
        if t0 is None: continue
        L = m; Li = mi
        pk = int(np.argmax(c[max(Li-756, 0):Li+1])) + max(Li-756, 0)      # 3년 내 고점 위치
        if L > c[pk:Li].min()*1.0001 if Li > pk else False: continue      # 고점 이후 최저 종가(약세장 신저가)가 아니면(회복 국면) 제외
        nxt = [b for b in MB if b >= Li - 5]
        cur = len(nxt) == 0
        if cur:
            rows.append(dict(cluster_start=dates[s].date(), vix_max=float(vix.values[cl].max()), low_date=dates[Li].date(), dd_at_low=round(dd[Li]*100, 1), t0=dates[t0].date(), held=None, further=None, months_to_final=None, final_date=None, final_dd=None, episode="현재"))
            continue
        b = nxt[0]; seg = c[t0:b+6]
        if len(seg) == 0 or seg.min() >= L: fl = L; fli = Li
        else: fl = float(seg.min()); fli = t0 + int(np.argmin(seg))
        rows.append(dict(cluster_start=dates[s].date(), vix_max=float(vix.values[cl].max()), low_date=dates[Li].date(), dd_at_low=round(dd[Li]*100, 1), t0=dates[t0].date(), held=bool(fl >= L), further=round((fl/L-1)*100, 1),
                         months_to_final=round((fli - t0)/21.0, 1) if fl < L else 0.0, final_date=dates[fli].date(), final_dd=round((fl/roll_max[Li]-1)*100, 1), episode=MAJOR_BOTTOMS[MB.index(b)]))
    D = pd.DataFrame(rows)
    if verbose: print(D.to_string(index=False))
    return D
L0 = CS["soxx_low_close"]; edges = CS["soxx_edges"]          # 현재 SOXX 환산 종가 저점, 구간 경계(사이클 상태)
res = {}
for TH, DDv in ((33.0, -0.35), (30.0, -0.35), (33.0, -0.30), (30.0, -0.30)):
    print("\n=== VIX >= %.0f, 반도체지수 3년 고점 대비 <= %.0f%% & 신저가, 이후 종가 저점 대비 +10%% 반등한 날(t0) ===" % (TH, DDv*100))
    D = study(TH, DDv)
    H = D[D["episode"] != "현재"].copy().drop_duplicates(subset=["low_date"])
    H["held"] = H["held"].astype(bool); H["further"] = H["further"].astype(float); H["months_to_final"] = H["months_to_final"].astype(float)
    ep_n = H.groupby("episode")["held"].transform("size"); H["w"] = 1.0/ep_n; H["w"] /= H["w"].sum()
    print("과거 사건 n=%d (약세장 %d개) | 저점 유지: %d (%.0f%%; 약세장별 동일가중 %.0f%%)" % (len(H), H["episode"].nunique(), H["held"].sum(), H["held"].mean()*100, (H["w"]*H["held"]).sum()*100))
    nh = H[~H["held"]]
    if len(nh): print("저점 붕괴 시: 추가 하락(그 저점 대비) 중앙 %.0f%% (IQR %.0f..%.0f) ; 최종 저점까지 개월 중앙 %.1f (IQR %.1f..%.1f)" % (nh["further"].median(), nh["further"].quantile(0.25), nh["further"].quantile(0.75), nh["months_to_final"].median(), nh["months_to_final"].quantile(0.25), nh["months_to_final"].quantile(0.75)))
    low_eq = L0*(1 + H["further"].values/100.0)
    b = np.array([np.searchsorted(-np.array(edges), -x, side="left") for x in low_eq])
    pe = [float(H["w"].values[b == k].sum()*100) for k in range(6)]; pr = [float((b == k).mean()*100) for k in range(6)]
    print("SOXX 저점 구간 %s :" % cs_.bin_labels(CS), "약세장 동일가중 %s | 단순 %s" % (np.round(pe, 1), np.round(pr, 1)))
    mt = nh["months_to_final"].values; wn = nh["w"].values/nh["w"].sum()
    be = [2.9, 5.9, 8.9, 12.9, 18.9]
    db = np.searchsorted(be, mt, side="left")
    pde = [float(wn[db == k].sum()*100) for k in range(6)]; pdr = [float((db == k).mean()*100) for k in range(6)]
    print("신저가 시점 구간 [~27.2, 27.3-5, 27.6-8, 27.9-12, 28상, 이후]: 약세장 동일가중 %s | 단순 %s" % (np.round(pde, 1), np.round(pdr, 1)))
    bn = b[~H["held"].values]; wnn = H["w"].values[~H["held"].values]; wnn = wnn/wnn.sum()
    res[(TH, DDv)] = dict(level_nh_ep=[float(wnn[bn == k].sum()*100) for k in range(6)], level_nh_raw=[float((bn == k).mean()*100) for k in range(6)], level_ep=pe, level_raw=pr, date_ep=pde, date_raw=pdr, n=len(H), n_ep=int(H["episode"].nunique()), held_raw=float(H["held"].mean()*100), held_ep=float((H["w"]*H["held"]).sum()*100))
    H.to_csv(S.OUT + "/sentiment_events_VIX%d_DD%d.csv" % (TH, -DDv*100), index=False)
# 평균(4개 설정 × 두 가중 방식)
lv = np.mean([np.array(v["level_ep"]) for v in res.values()] + [np.array(v["level_raw"]) for v in res.values()], axis=0)
lv_nh = np.mean([np.array(v["level_nh_ep"]) for v in res.values()] + [np.array(v["level_nh_raw"]) for v in res.values()], axis=0)
dt = np.mean([np.array(v["date_ep"]) for v in res.values()] + [np.array(v["date_raw"]) for v in res.values()], axis=0)
# 이번은 '부분 항복'(과거 대바닥 대비 항복 지표 10개 중 2개만 하단 충족) -> '전체 사건'과 '이후 저점이 깨진(항복 미완) 사건'을 반반 혼합, 소표본 0칸 보정(+3%p 후 정규화)
blend = 0.5*lv + 0.5*lv_nh; sm = blend + 3.0; sm = sm/sm.sum()*100
dts = dt + 2.0; dts = dts/dts.sum()*100
print("\n심리 이벤트 성분: 전체 사건 평균", np.round(lv, 1), "| 저점 붕괴 사건만", np.round(lv_nh, 1), "| 혼합·보정(최종)", np.round(sm, 1), "| 시점(신저가 조건부, 보정)", np.round(dts, 1))
import json; json.dump(dict(level=sm.round(1).tolist(), level_all=lv.round(1).tolist(), level_notheld=lv_nh.round(1).tolist(), date=dts.round(1).tolist(), detail={"VIX>=%d, DD<=%d" % (k[0], k[1]*100): v for k, v in res.items()}), open(S.OUT + "/sentiment_component.json", "w"), indent=1, ensure_ascii=False)
