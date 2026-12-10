"""첫 화면 시장 지표 6개: 가치(버핏지수)·심리(공포탐욕)·변동성(VIX)·신용(하이일드)·금리(10년물)·추세(200일선)."""
import json, os
import numpy as np, pandas as pd
from .. import settings as S
from .load import fred, yf, pctile, band, chg, spark, stale_days, stale_late, freq_of, cfg, series_pack, month_tail, yoy, wsts_monthly, hist_monthly, splice_monthly

_SIG = {}
def _card(id, name, s, unit, hist, rules, period, digits=2, extra=None, value=None):
    _SIG[id] = hist
    v = float(s.iloc[-1]) if value is None else value
    p = pctile(hist, v); bd = band(p, rules)
    d = dict(id=id, name=name, value=round(v, digits), unit=unit, chg_1w=None if chg(s, 7) is None else round(chg(s, 7), digits),
             chg_1m=None if chg(s, 30) is None else round(chg(s, 30), digits), pctile=None if p is None else int(round(p)), pctile_period=period,
             band=rules["band_words"].get(bd), band_key=bd, text=rules["cards"][id].get(bd, ""), asof=s.index[-1].strftime("%Y-%m-%d"),
             stale_days=stale_days(s.index[-1]), stale_late=stale_late(s), freq=freq_of(s), spark=spark(s), series=series_pack(s, 4 if digits >= 2 else 2))
    if extra: d.update(extra)
    return d

# ---------------- 같은 방향으로 읽기: 이 구간일 때 그 뒤 시장은 어땠나 ----------------
# 통념상 '시장에 우호적'인 쪽. 과거 자료에서 방향이 뚜렷하면 자료를 따르고, 뚜렷하지 않을 때만 통념을 (표시를 달고) 쓴다.
CONV = {"buffett": "low", "feargreed": "low", "m2": "high", "netliq": "high", "vix": None, "hy": "low", "semis": None,
        "rates": "low", "real10y": "low", "trend": "high", "dollar": "low", "copper_gold": "high"}
WORD = {"low": "낮을수록", "high": "높을수록"}
LAG = {"m2": 1, "semis": 2}

def _target(name="^GSPC"):
    e = yf(name)
    return None if e is None else e["Close"].resample("ME").last().dropna()

def _boot(lo, hi, f, reps=2000, block=12, seed=3):
    """낮은 구간 − 높은 구간의 1년 뒤 평균 수익률 차이가 0 이하일 비율(12개월 블록 부트스트랩)."""
    rng = np.random.default_rng(seed); n = len(f); nb = int(np.ceil(n / block)); bad = 0; ok = 0
    for _ in range(reps):
        st = rng.integers(0, n, nb); ii = (st[:, None] + np.arange(block)[None, :]).ravel()[:n] % n
        l2 = lo[ii]; h2 = hi[ii]; f2 = f[ii]
        if l2.sum() < 3 or h2.sum() < 3: continue
        ok += 1; bad += (f2[l2].mean() - f2[h2].mean()) <= 0
    return bad / ok if ok else None

def reading(cid, x, p_now, target=None, target_name="S&P500"):
    """지표 x의 과거 구간(하위 1/3·가운데·상위 1/3)별로 그 뒤 1년 target 수익률을 비교해, 어느 쪽이 우호적이었는지 판단."""
    conv = CONV.get(cid); out = dict(good=None, basis="none", fav=None, tone=None, target=target_name)
    try:
        tg = _target() if target is None else target
        xm = x.resample("ME").last().dropna()
        d = pd.DataFrame({"x": xm, "f": (tg.shift(-12) / tg - 1).reindex(xm.index)}).dropna()
        if len(d) >= 120:
            pr = d["x"].rank(pct=True).values * 100; f = d["f"].values
            lo = pr < 100 / 3; hi = pr > 200 / 3; mid = ~lo & ~hi
            z = lambda m, lab: dict(label=lab, n=int(m.sum()), mean=round(float(f[m].mean()) * 100, 1), up=int(round(float((f[m] > 0).mean()) * 100)))
            zones = [z(lo, "낮은 구간"), z(mid, "가운데"), z(hi, "높은 구간")]
            pb = _boot(lo, hi, f)
            out.update(zones=zones, all_mean=round(float(f.mean()) * 100, 1), n=int(len(d)), since=str(d.index[0].year), p=None if pb is None else round(float(pb), 3))
            # 앞 절반·뒤 절반 기간을 따로 봐도 방향이 같아야 '자료'로 정한다(2026-12-09 점검: 공포탐욕은 1992~2009년엔 높을수록,
            # 2010년 뒤엔 낮을수록 1년 뒤 성적이 좋아 시기마다 반대였는데 '높을수록 우호적'으로만 적혔다). 구간은 전체 기준 그대로 쓴다.
            half = len(d) // 2; halves = []
            for a, b in ((0, half), (half, len(d))):
                l2, h2 = lo[a:b], hi[a:b]
                if l2.sum() >= 12 and h2.sum() >= 12:
                    halves.append(dict(since=str(d.index[a].year), until=str(d.index[b - 1].year),
                                       low=round(float(f[a:b][l2].mean()) * 100, 1), high=round(float(f[a:b][h2].mean()) * 100, 1)))
            out["halves"] = halves
            agree = lambda sign: len(halves) == 2 and all((h["low"] - h["high"]) * sign > 0 for h in halves)
            if pb is not None and pb < 0.05 and agree(1): out.update(good="low", basis="data")
            elif pb is not None and pb > 0.95 and agree(-1): out.update(good="high", basis="data")
            elif pb is not None and (pb < 0.05 or pb > 0.95):          # 전체로는 뚜렷했지만 앞·뒤 절반이 엇갈렸거나(split), 한쪽 절반에 구간 자료가 모자라 확인 못 함(unverified)
                out["split" if len(halves) == 2 else "unverified"] = True
    except Exception:
        pass
    if out["basis"] == "data" and out.get("n", 0) < 360: out["basis"] = "data_short"      # 30년 미만: 우연일 가능성을 표시
    if out["good"] is None and conv: out.update(good=conv, basis="convention")
    if out["good"] and p_now is not None:
        fav = 100 - p_now if out["good"] == "low" else p_now
        out["fav"] = int(round(fav)); out["tone"] = "우호적" if fav >= 200 / 3 else "부담" if fav <= 100 / 3 else "중립"
    zs = out.get("zones")
    ev = f"(과거 {out['since']}년부터: 낮은 구간일 때 {target_name} 1년 뒤 평균 {zs[0]['mean']:+.1f}%, 높은 구간일 때 {zs[2]['mean']:+.1f}%)" if zs else ""
    if out["basis"] in ("data", "data_short"):
        out["note"] = (f"{WORD[out['good']]} 우호적 {ev}" + (" 통념과는 반대입니다." if conv and conv != out["good"] else "")
                       + (f" 자료가 {out['n'] // 12}년치뿐이라 우연일 수 있습니다." if out["basis"] == "data_short" else ""))
    elif out["basis"] == "convention" and out.get("split"):
        hv = out["halves"]
        out["note"] = (f"통념상 {WORD[out['good']]} 우호적. 과거 자료는 시기마다 방향이 반대였습니다"
                       + " (" + ", ".join(f"{h['since']}~{h['until']}년: 낮은 구간 {h['low']:+.1f}% · 높은 구간 {h['high']:+.1f}%" for h in hv) + ")"
                       + f". 숫자는 그 구간일 때 {target_name} 1년 뒤 평균입니다.")
    elif out.get("unverified"):
        out["note"] = ((f"통념상 {WORD[out['good']]} 우호적. " if out["basis"] == "convention" else "")
                       + f"과거 자료는 기간 전체로는 차이가 있었지만, 앞·뒤 기간으로 나눠 확인할 수 없어 방향을 정하지 않았습니다 {ev}")
    elif out["basis"] == "convention": out["note"] = f"통념상 {WORD[out['good']]} 우호적. 다만 과거 자료에서는 차이가 뚜렷하지 않았습니다 {ev}" if zs else f"통념상 {WORD[out['good']]} 우호적 (검증할 과거 자료가 짧음)"
    elif out.get("split"):
        hv = out["halves"]
        out["note"] = ("과거 자료는 시기마다 방향이 반대였습니다"
                       + " (" + ", ".join(f"{h['since']}~{h['until']}년: 낮은 구간 {h['low']:+.1f}% · 높은 구간 {h['high']:+.1f}%" for h in hv) + ")"
                       + f". 숫자는 그 구간일 때 {target_name} 1년 뒤 평균입니다.")
    else: out["note"] = "높낮이와 그 뒤 수익률 사이에 뚜렷한 관계가 없었습니다 " + ev if zs else "방향을 판단할 과거 자료가 부족합니다"
    return out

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
    z1 = fred("NCBEILQ027S"); cross = None; ext = None
    try:          # 윌셔 자료(1989~) 이전은 연준 Z.1 비금융기업 주식시가 ÷ GDP(1945~, 분기)를 겹치는 기간의 비율로 맞춰 잇는다(실제 자료끼리만)
        if z1 is not None and len(z1) > 100:
            zq = (z1 / 1000.0 / gdp * 100).dropna(); zq.index = zq.index + pd.offsets.QuarterEnd(0)
            wq = (w.resample("QE").last() / gdp.set_axis(gdp.index + pd.offsets.QuarterEnd(0)).reindex(w.resample("QE").last().index) * 100).dropna()
            both = pd.DataFrame({"w": wq, "z": zq}).dropna()
            if len(both) >= 40:
                k = float((both["w"] / both["z"]).median()); c = float(np.log(both["w"]).corr(np.log(both["z"])))
                head = zq[zq.index < m.index[0]] * k
                if c >= 0.97 and len(head) >= 20:
                    hm = head.resample("ME").last().ffill()
                    hm = hm[hm.index < m.index[0]]
                    ext = dict(since=int(hm.index[0].year), joined=m.index[0].strftime("%Y-%m"), overlap=int(len(both)), corr=round(c, 3))
                    m = pd.concat([hm, m])
    except Exception:
        ext = None
    mt = m[m.index >= "1971-01-01"]          # 추세선은 처음 설계대로 1971년부터로
    t = np.arange(len(mt)); b = np.polyfit(t, np.log(mt.values), 1)
    gap = float(np.exp(np.log(mt.values[-1]) - (b[0] * t[-1] + b[1])) - 1) * 100
    if z1 is not None and len(z1):
        zz = z1.iloc[-1] / 1000.0 / gdp.reindex([z1.index[-1]]).ffill().iloc[-1] * 100 if z1.index[-1] in gdp.index else None
        if zz is not None and np.isfinite(zz):
            cross = dict(name="연준 Z.1 비금융기업 주식시가 ÷ GDP", value=f"{zz:.0f}%", asof=z1.index[-1].strftime("%Y-%m"))
    return r, m, gap, cross, ext

def own_feargreed():
    """CNN 방식에 가까운 자체 계산(근사): 항목별로 최근 5년 백분위를 0~100점으로 바꿔 평균."""
    spx = yf("^GSPC"); vix = yf("^VIX"); tlt = yf("TLT"); rsp = yf("RSP")
    if spx is None or vix is None: return None
    c = spx["Close"]; comp = {}
    comp["모멘텀(S&P500 125일선 이격)"] = c / c.rolling(125).mean() - 1
    v = vix["Close"].reindex(c.index).ffill(); comp["변동성(VIX vs 50일 평균, 역)"] = -(v / v.rolling(50).mean() - 1)
    hy = fred("BAMLH0A0HYM2"); baa = fred("BAA10Y")
    sp = hy if (hy is not None and len(hy) > 2600) else baa          # FRED 하이일드는 이제 3년치뿐 → 긴 Baa-10년 스프레드로(2026-12-08 검토)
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
    # 항목이 3개 이상 있는 날만 쓴다(2026-12-08 검토: 1990년 이전은 모멘텀 하나뿐이라 '공포탐욕'이라 부를 수 없었음)
    df = df[df.notna().sum(axis=1) >= 3]
    tot = df.mean(axis=1, skipna=True).dropna()
    return tot, {k: (None if pd.isna(df[k].iloc[-1]) else int(round(df[k].iloc[-1]))) for k in df.columns}

def build():
    R = cfg("rules_text.yaml"); cards = []; warn = []; _SIG.clear()
    # 1 버핏지수
    try:
        r, m, gap, cross, ext = buffett()
        note = "Wilshire 5000 지수 1포인트를 10억 달러로 근사(오차 있음). 수준보다 백분위·추세 괴리를 보세요."
        if ext:
            note += (f" {ext['joined'][:4]}년 이전은 연준 Z.1의 비금융기업 주식시가 ÷ GDP(분기)를 겹치는 기간의 비율로 맞춰 이어 붙였습니다"
                     f"({ext['since']}년부터, 겹치는 {ext['overlap']}분기 상관 {ext['corr']:.3f}). 추세 괴리는 1971년부터의 추세로 계산합니다.")
        d = _card("buffett", "버핏지수", r, "%", m, R, f"{m.index[0].year}~ 월말", digits=0, extra=dict(trend_gap_pct=int(round(gap)), cross_check=cross, note=note))
        if ext: d["series"]["all"] = series_pack(month_tail(m, r), 2)["all"]
        cards.append(d)
    except Exception as e:
        warn.append(f"버핏지수 계산 실패: {type(e).__name__}")
    # 2 공포탐욕
    try:
        own = own_feargreed()
        cnn = None; f = os.path.join(S.DATA, "cnn_fg.json")
        if os.path.exists(f):
            j = json.load(open(f)); fg = j.get("fear_and_greed", {})
            ts = pd.Timestamp(fg.get("timestamp", "1900-01-01")[:10])
            hist = pd.Series({pd.Timestamp(x["x"], unit="ms"): x["y"] for x in j.get("fear_and_greed_historical", {}).get("data", [])}, dtype=float).sort_index()
            hist = hist.loc[:S.ASOF + pd.Timedelta(hours=23, minutes=59)]
            if fg.get("score") is not None and (S.ASOF - ts).days <= 4 and ts <= S.ASOF + pd.Timedelta(days=1):
                cnn = (float(fg["score"]), hist, ts)
            elif len(hist) and (S.ASOF - hist.index[-1]).days <= 4:      # CNN의 실시간 값이 기준일보다 뒤(장중)이면 기준일의 CNN 값을 쓴다
                cnn = (float(hist.iloc[-1]), hist, hist.index[-1].normalize())
        if own is not None:
            tot, comps = own
        if cnn is not None:
            s = cnn[1] if len(cnn[1]) > 30 else pd.Series([cnn[0]], index=[cnn[2]])
            hist = tot if own is not None else s
            d = _card("feargreed", "공포탐욕지수", s, "점", hist, R, "자체 계산 분포", digits=0, value=cnn[0])
            d.update(source="CNN", own_calc=None if own is None else int(round(tot.iloc[-1])), components=None if own is None else comps)
            if own is not None and len(tot) > len(s):          # CNN 공식 과거는 2021년부터만 받을 수 있어, 더 긴 자체 근사값을 따로(섞지 않고) 보여 준다
                d.update(alt_series=series_pack(tot, 1), alt_labels=[f"CNN ({s.index[0].year}~)", f"자체 근사 ({tot.index[0].year}~)"], alt_unit="점",
                         note=f"CNN 공식 값은 {s.index[0].year}년 {s.index[0].month}월부터 받아 옵니다(2020년 중반 이전은 CNN이 주지 않음). 그 전은 CNN과 비슷한 방식으로 이 앱이 직접 계산한 근사값으로 볼 수 있고"
                              f"(같은 차트에 섞지 않음), 백분위와 '같은 방향 읽기'도 이 근사값의 {tot.index[0].year}년부터 분포로 계산합니다.")
            d["pctile"] = None if own is None else d["pctile"]
            # 수준 칸·문구는 CNN 자체 구간(극단 공포 <25, 공포 25~45, 중립 45~55, 탐욕 55~75, 극단 탐욕 >75)을 따른다(2026-12-08: 예전엔 문구만 자체 백분위를 따라 어긋났음)
            v = cnn[0]; bk = "extreme_low" if v < 25 else "low" if v < 45 else "mid" if v <= 55 else "high" if v <= 75 else "extreme_high"
            d["band_key"] = bk; d["band"] = R["band_words"][bk]; d["text"] = R["cards"]["feargreed"].get(bk, "")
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
        hy = fred("BAMLH0A0HYM2"); baa = fred("BAA10Y"); hb = baa; more = ""
        try:          # 1986년 이전은 같은 스프레드의 월평균(무디스 Baa 금리 − 10년 국채 금리)으로 잇는다. 실제 자료끼리만.
            mb = fred("BAA"); mg = fred("GS10")
            old = None if mb is None or mg is None else (mb - mg).dropna()
            if old is not None: old.index = old.index + pd.offsets.MonthEnd(0)
            sp = splice_monthly(baa, old, min_overlap=120)
            if sp is not None and sp[1]["corr"] >= 0.98 and abs(sp[1]["factor"] - 1) <= 0.05:
                hb = sp[0]; more = f" {baa.index[0].year}년 이전은 같은 스프레드의 월평균(무디스 Baa 금리 − 10년 국채 금리)으로 이어 붙였습니다."
        except Exception:
            hb = baa
        if not more: warn.append(f"하이일드 옛 자료를 잇지 못해 {baa.index[0].year}년 이후 자료만 썼습니다")
        p = pctile(hb, float(baa.iloc[-1]))
        d = _card("hy", "하이일드 스프레드", hy if hy is not None else baa, "%p", hb, R, f"Baa-10년 스프레드 {hb.index[0].year}~", digits=2)
        d["pctile"] = None if p is None else int(round(p)); bd = band(p, R); d["band"] = R["band_words"][bd]; d["band_key"] = bd; d["text"] = R["cards"]["hy"][bd]
        d["baa10y"] = round(float(baa.iloc[-1]), 2); d["note"] = "하이일드 지수는 FRED에서 최근 3년치만 제공되어, 장기 비교는 Baa-10년 스프레드로 합니다." + more
        if hy is not None and len(hb) > 0 and hb.index[0] < hy.index[0] - pd.DateOffset(years=5):          # 긴 추이는 Baa-10년 스프레드로 따로 본다
            d.update(alt_series=series_pack(hb, 2), alt_labels=[f"하이일드 ({hy.index[0].year}~)", f"Baa-10년 ({hb.index[0].year}~)"], alt_unit="%p")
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
        for t in list(cfg("tickers.yaml").keys()):
            e = yf(t)
            if e is None or len(e) < 200: continue
            n += 1; above += int(e["Close"].iloc[-1] > e["Close"].rolling(200).mean().iloc[-1])
        d = _card("trend", "S&P500 200일선 이격", g, "%", g, R, f"{g.index[0].year}~", digits=1, extra=dict(above200=above, of=n))
        d["text"] += f" {n}종목 중 200일선 위: {above}개."; cards.append(d)
    except Exception as e:
        warn.append(f"추세 실패: {type(e).__name__}")
    # 7~12 최우선 추가 지표
    def add(fn, label):
        try:
            d = fn()
            if d: cards.append(d)
        except Exception as e:
            warn.append(f"{label} 실패: {type(e).__name__}")
    def m2():
        s = fred("M2SL")
        y = yoy(s)
        return _card("m2", "미국 M2 통화량 증가율", y, "%", y, R, f"{y.index[0].year}~ 전년비", digits=1,
                     extra=dict(level_trillion=round(float(s.iloc[-1]) / 1000, 2), ref_period=f"{s.index[-1].year}년 {s.index[-1].month}월",
                                level_series=series_pack(s / 1000, 3), note="M2 잔액(조 달러)의 1년 전 대비 증가율. 월 1회 발표(약 4주 늦음)."))
    def netliq():
        w = fred("WALCL"); t = fred("WTREGEN"); r = fred("RRPONTSYD")
        df = pd.DataFrame({"w": w / 1e6, "t": t / 1e6}).dropna()
        rr = (r / 1000).reindex(df.index, method="ffill").fillna(0)
        s = (df["w"] - df["t"] - rr).dropna()
        d = _card("netliq", "순유동성", s, "조$", s, R, f"{s.index[0].year}~", digits=2,
                  extra=dict(chg_3m=None if chg(s, 91) is None else round(chg(s, 91), 2), note="연준 총자산 − 재무부 현금(TGA) − 역레포. 늘면 시장에 풀린 돈이 많아지는 쪽."))
        return d
    def real10y():
        s = fred("DFII10")
        return _card("real10y", "10년 실질금리", s, "%", s, R, f"{s.index[0].year}~", digits=2,
                     extra=dict(note="물가를 뺀 금리. 오르면 성장주·금에 부담인 경우가 많습니다."))
    def dollar():
        b = fred("DTWEXBGS"); dx = yf("DX-Y.NYB")
        s = None if dx is None else dx["Close"].dropna()
        c1 = lambda x: None if chg(x, 365) is None else round(chg(x, 365), 1)
        if s is not None and len(s) >= 7500 and stale_days(s.index[-1]) <= 10:      # 30년 넘는 실제 자료(DXY)가 있을 때만 그쪽을 기준으로
            ex = dict(chg_1y=c1(s), note="주요 6개 통화(유로·엔·파운드 등) 대비 달러지수(DXY). 오르면 해외 매출 비중 큰 기업에 부담. "
                                         "연준 광의 지수는 2006년부터라 짧아서, 1971년부터 있는 이 지수로 백분위와 방향을 계산합니다.")
            if b is not None and len(b) > 250:
                pb = pctile(b, float(b.iloc[-1]))
                ex["cross_check"] = dict(name="연준 광의 달러지수", value=round(float(b.iloc[-1]), 1), asof=b.index[-1].strftime("%Y-%m-%d"),
                                         pctile=None if pb is None else int(round(pb)), period=f"{b.index[0].year}~")
            return _card("dollar", "달러지수(DXY)", s, "", s, R, f"{s.index[0].year}~", digits=1, extra=ex)
        if b is None: return None
        warn.append("달러지수(DXY)를 받지 못해 연준 광의 지수(2006년부터)로 표시했습니다")
        return _card("dollar", "달러 가치(광의)", b, "", b, R, f"{b.index[0].year}~", digits=1,
                     extra=dict(chg_1y=c1(b), note="주요 교역국 통화 대비 달러지수(연준). 오르면 해외 매출 비중 큰 기업에 부담."))
    def semis():
        m = wsts_monthly()
        if m is None or len(m) < 30: return None
        s3 = m.rolling(3).mean(); y = yoy(s3)
        d = _card("semis", "반도체 매출 증가율(3개월 평균)", y, "%", y, R, f"{y.index[0].year}~ 전년비", digits=1,
                  extra=dict(ref_period=f"{m.index[-1].year}년 {m.index[-1].month}월", sales_bn=round(float(m.iloc[-1]), 1),
                             note="세계반도체무역통계(WSTS) 월 매출. 약 5~6주 늦게 발표. 증가율 정점 뒤 반도체주가 약해진 경우가 많았습니다."))
        return d
    def copper_gold():
        hg = yf("HG=F"); gc = yf("GC=F")
        if hg is None or gc is None: return None
        s = (hg["Close"] / gc["Close"].reindex(hg.index).ffill() * 1000).dropna()
        s = s[s.index >= "2000-01-01"]
        note = "경기에 민감한 구리를 안전자산 금으로 나눈 값(×1000). 오르면 경기 낙관, 내리면 경기 걱정 쪽."
        try: sp = splice_monthly(s, hist_monthly("copper_gold_monthly.csv", "ratio"))
        except Exception: sp = None
        if sp is None:
            warn.append("구리/금 옛 자료를 잇지 못해 2000년 이후 자료만 썼습니다")
            return _card("copper_gold", "구리/금 비율", s, "", s, R, f"{s.index[0].year}~", digits=2, extra=dict(note=note))
        hm, inf = sp          # 백분위·방향은 1980년부터의 월평균 계열로(실제 가격만 이어 붙임)
        note += (f" {inf['joined'][:4]}년 이전은 실제 월평균 가격(구리 IMF, 금 세계은행)으로 이어 붙였습니다."
                 f" 겹치는 {inf['overlap']}개월에서 두 자료는 거의 같게 움직였습니다(상관 {inf['corr']:.3f}, 차이는 보통 {inf['dev']:.0f}% 안팎).")
        d = _card("copper_gold", "구리/금 비율", s, "", hm, R, f"{inf['since']}~ 월평균", digits=2, extra=dict(note=note, history=inf))
        d["series"]["all"] = series_pack(month_tail(hm, s), 4)["all"]
        return d
    for fn, lb in ((m2, "M2"), (netliq, "순유동성"), (real10y, "실질금리"), (dollar, "달러"), (semis, "반도체 매출"), (copper_gold, "구리/금")):
        add(fn, lb)
    for c in cards:          # 같은 방향 읽기
        try:
            x = _SIG.get(c["id"])
            if x is None: continue
            if c["id"] in LAG:          # 발표가 늦는 월간 자료는 실제로 알 수 있었던 달로 늦춘다
                x = x.resample("ME").last().shift(LAG[c["id"]])
            pn = c.get("pctile")          # 우호 막대 위치도 구간(하위·가운데·상위 1/3)과 같은 백분위로 잰다(공포탐욕도 CNN 점수가 아니라 백분위, 2026-12-09)
            tg = (_target("^SOX"), "반도체지수(SOX)") if c["id"] == "semis" else (None, "S&P500")
            c["reading"] = reading(c["id"], x, pn, target=tg[0], target_name=tg[1])
        except Exception as e:
            warn.append(f"{c.get('name')} 방향 읽기 실패: {type(e).__name__}")
    RANK = ["buffett", "feargreed", "m2", "netliq", "vix", "hy", "semis", "rates", "real10y", "trend", "dollar", "copper_gold"]
    CORE = {"buffett", "feargreed", "m2", "netliq", "vix", "hy"}
    for c in cards: c["rank"] = RANK.index(c["id"]) if c["id"] in RANK else 99; c["core"] = c["id"] in CORE
    cards.sort(key=lambda c: c["rank"])
    out = dict(asof=S.ASOF.strftime("%Y-%m-%d"), cards=cards, warnings=warn)
    json.dump(out, open(os.path.join(S.OUT, "macro_market.json"), "w"), ensure_ascii=False, indent=1, default=float)
    return out
