"""첫 화면 시장 지표 6개: 가치(버핏지수)·심리(공포탐욕)·변동성(VIX)·신용(하이일드)·금리(10년물)·추세(200일선)."""
import json, os
import numpy as np, pandas as pd
from .. import settings as S
from .load import fred, yf, pctile, band, chg, spark, stale_days, cfg

def _card(id, name, s, unit, hist, rules, period, digits=2, extra=None, value=None):
    v = float(s.iloc[-1]) if value is None else value
    p = pctile(hist, v); bd = band(p, rules)
    d = dict(id=id, name=name, value=round(v, digits), unit=unit, chg_1w=None if chg(s, 7) is None else round(chg(s, 7), digits),
             chg_1m=None if chg(s, 30) is None else round(chg(s, 30), digits), pctile=None if p is None else int(round(p)), pctile_period=period,
             band=rules["band_words"].get(bd), band_key=bd, text=rules["cards"][id].get(bd, ""), asof=s.index[-1].strftime("%Y-%m-%d"),
             stale_days=stale_days(s.index[-1]), spark=spark(s))
    if extra: d.update(extra)
    return d

def buffett():
    """미국 전체 시가총액(Wilshire 5000 지수, 1포인트≈10억 달러로 근사) ÷ 명목 GDP(연율, 10억 달러)."""
    w = yf("^W5000"); gdp = fred("GDP")
    if w is None or gdp is None: return None
    w = w["Close"]
    # GDP는 분기 시작일 표기, 발표는 분기 종료 약 1개월 뒤 → 분기말+30일부터 사용
    g = gdp.copy(); g.index = g.index + pd.offsets.QuarterEnd(0) + pd.Timedelta(days=30)
    gd = g.reindex(w.index.union(g.index)).ffill().reindex(w.index)
    r = (w / gd * 100).dropna()
    r = r[r.index >= "1971-01-01"]
    m = r.resample("ME").last().dropna()
    t = np.arange(len(m)); b = np.polyfit(t, np.log(m.values), 1)
    gap = float(np.exp(np.log(m.values[-1]) - (b[0] * t[-1] + b[1])) - 1) * 100
    z1 = fred("NCBEILQ027S"); cross = None
    if z1 is not None and len(z1):
        zz = z1.iloc[-1] / 1000.0 / gdp.reindex([z1.index[-1]]).ffill().iloc[-1] * 100 if z1.index[-1] in gdp.index else None
        if zz is not None and np.isfinite(zz):
            cross = dict(name="연준 Z.1 비금융기업 주식시가 ÷ GDP", value=f"{zz:.0f}%", asof=z1.index[-1].strftime("%Y-%m"))
    return r, m, gap, cross

def own_feargreed():
    """CNN 방식에 가까운 자체 계산(근사): 항목별로 최근 5년 백분위를 0~100점으로 바꿔 평균."""
    spx = yf("^GSPC"); vix = yf("^VIX"); tlt = yf("TLT"); rsp = yf("RSP")
    if spx is None or vix is None: return None
    c = spx["Close"]; comp = {}
    comp["모멘텀(S&P500 125일선 이격)"] = c / c.rolling(125).mean() - 1
    v = vix["Close"].reindex(c.index).ffill(); comp["변동성(VIX vs 50일 평균, 역)"] = -(v / v.rolling(50).mean() - 1)
    hy = fred("BAMLH0A0HYM2"); baa = fred("BAA10Y")
    sp = hy if (hy is not None and len(hy) > 500) else baa
    if sp is not None: comp["신용(스프레드, 역)"] = -sp.reindex(c.index).ffill()
    if tlt is not None:
        tc = tlt["Close"].reindex(c.index).ffill(); comp["안전자산 수요(주식-국채 20일 수익률 차)"] = c.pct_change(20) - tc.pct_change(20)
    if rsp is not None:
        rc = rsp["Close"].reindex(c.index).ffill(); comp["폭(동일가중 S&P500 125일선 이격)"] = rc / rc.rolling(125).mean() - 1
    sc = {}
    for k, s in comp.items():
        s = s.dropna()
        sc[k] = s.rolling(1260, min_periods=500).apply(lambda a: (a[:-1] < a[-1]).mean() * 100, raw=True)
    df = pd.DataFrame(sc).dropna(how="all")
    tot = df.mean(axis=1, skipna=True).dropna()
    return tot, {k: (None if pd.isna(df[k].iloc[-1]) else int(round(df[k].iloc[-1]))) for k in df.columns}

def build():
    R = cfg("rules_text.yaml"); cards = []; warn = []
    # 1 버핏지수
    try:
        r, m, gap, cross = buffett()
        cards.append(_card("buffett", "버핏지수", r, "%", m, R, f"{m.index[0].year}~ 월말", digits=0,
                           extra=dict(trend_gap_pct=int(round(gap)), cross_check=cross, note="Wilshire 5000 지수 1포인트를 10억 달러로 근사(오차 있음). 수준보다 백분위·추세 괴리를 보세요.")))
    except Exception as e:
        warn.append(f"버핏지수 계산 실패: {type(e).__name__}")
    # 2 공포탐욕
    try:
        own = own_feargreed()
        cnn = None; f = os.path.join(S.DATA, "cnn_fg.json")
        if os.path.exists(f):
            j = json.load(open(f)); fg = j.get("fear_and_greed", {})
            ts = pd.Timestamp(fg.get("timestamp", "1900-01-01")[:10])
            if fg.get("score") is not None and (S.ASOF - ts).days <= 4 and ts <= S.ASOF + pd.Timedelta(days=1):
                hist = pd.Series({pd.Timestamp(x["x"], unit="ms"): x["y"] for x in j.get("fear_and_greed_historical", {}).get("data", [])}).sort_index()
                cnn = (float(fg["score"]), hist.loc[:S.ASOF], ts)
        if own is not None:
            tot, comps = own
        if cnn is not None:
            s = cnn[1] if len(cnn[1]) > 30 else pd.Series([cnn[0]], index=[cnn[2]])
            hist = tot if own is not None else s
            d = _card("feargreed", "공포탐욕지수", s, "점", hist, R, "자체 계산 기준 분포", digits=0, value=cnn[0])
            d.update(source="CNN", own_calc=None if own is None else int(round(tot.iloc[-1])), components=None if own is None else comps)
            d["pctile"] = None if own is None else d["pctile"]
            d["band"] = "극단" if cnn[0] <= 25 or cnn[0] >= 75 else ("낮음" if cnn[0] < 45 else ("높음" if cnn[0] > 55 else "보통"))
            cards.append(d)
        elif own is not None:
            d = _card("feargreed", "공포탐욕지수(자체 계산·근사)", tot, "점", tot, R, f"{tot.index[0].year}~", digits=0)
            d.update(source="자체 계산(근사)", components=comps); cards.append(d)
    except Exception as e:
        warn.append(f"공포탐욕 계산 실패: {type(e).__name__}")
    # 3 VIX
    try:
        v = yf("^VIX")["Close"]; v3 = yf("^VIX3M")
        ratio = float(v.iloc[-1] / v3["Close"].reindex(v.index).ffill().iloc[-1]) if v3 is not None else None
        tx = f"VIX/VIX3M {ratio:.2f}: {'1을 넘어 단기 공포가 큽니다' if ratio and ratio > 1 else '1 아래라 단기 공포가 장기보다 크지 않습니다'}." if ratio else ""
        d = _card("vix", "VIX", v, "", v, R, f"{v.index[0].year}~", digits=1, extra=dict(ratio_vix3m=None if ratio is None else round(ratio, 2)))
        d["text"] = d["text"] + " " + tx; cards.append(d)
    except Exception as e:
        warn.append(f"VIX 실패: {type(e).__name__}")
    # 4 하이일드 (현재값은 BAMLH0A0HYM2, 장기 백분위는 BAA10Y)
    try:
        hy = fred("BAMLH0A0HYM2"); baa = fred("BAA10Y")
        p = pctile(baa, float(baa.iloc[-1]))
        d = _card("hy", "하이일드 스프레드", hy if hy is not None else baa, "%p", baa, R, f"Baa-10년 스프레드 {baa.index[0].year}~ 기준", digits=2)
        d["pctile"] = None if p is None else int(round(p)); bd = band(p, R); d["band"] = R["band_words"][bd]; d["band_key"] = bd; d["text"] = R["cards"]["hy"][bd]
        d["baa10y"] = round(float(baa.iloc[-1]), 2); d["note"] = "하이일드 지수는 FRED에서 최근 3년치만 제공되어, 장기 비교는 Baa-10년 스프레드로 합니다."
        cards.append(d)
    except Exception as e:
        warn.append(f"하이일드 실패: {type(e).__name__}")
    # 5 금리
    try:
        t10 = fred("DGS10"); t2 = fred("T10Y2Y")
        d = _card("rates", "10년물 금리", t10, "%", t10, R, f"{t10.index[0].year}~", digits=2, extra=dict(t10y2y=round(float(t2.iloc[-1]), 2)))
        d["text"] += f" 10년-2년 금리차 {float(t2.iloc[-1]):+.2f}%p" + ("(역전)." if t2.iloc[-1] < 0 else ".")
        cards.append(d)
    except Exception as e:
        warn.append(f"금리 실패: {type(e).__name__}")
    # 6 추세
    try:
        c = yf("^GSPC")["Close"]; g = (c / c.rolling(200).mean() - 1).dropna() * 100
        above = 0; n = 0
        for t in ["SOXL", "USD", "SOXX", "TQQQ", "QLD", "QQQM", "SPY", "SCHD", "GDE"]:
            e = yf(t)
            if e is None or len(e) < 200: continue
            n += 1; above += int(e["Close"].iloc[-1] > e["Close"].rolling(200).mean().iloc[-1])
        d = _card("trend", "S&P500 200일선 이격", g, "%", g, R, f"{g.index[0].year}~", digits=1, extra=dict(above200=above, of=n))
        d["text"] += f" 9종목 중 200일선 위: {above}개."; cards.append(d)
    except Exception as e:
        warn.append(f"추세 실패: {type(e).__name__}")
    out = dict(asof=S.ASOF.strftime("%Y-%m-%d"), cards=cards, warnings=warn)
    json.dump(out, open(os.path.join(S.OUT, "macro_market.json"), "w"), ensure_ascii=False, indent=1, default=float)
    return out
