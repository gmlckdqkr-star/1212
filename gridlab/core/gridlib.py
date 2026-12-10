
# gridlib.py — common library: data loading, underlying construction, GARCH-FHS, zigzag utilities
from .. import settings as S
import numpy as np, pandas as pd, warnings, json, os
warnings.filterwarnings("ignore")
DATA = S.DATA
ASOF = S.ASOF

def load(t, local_dates=False):
    df = pd.read_csv(f"{DATA}/yf_{t.replace('^','_').replace('=','_')}.csv", index_col=0)
    if local_dates:      # 미국 밖 거래소의 지수: 그 나라 거래일 그대로 쓴다(자정 기준 시각을 뉴욕 시각으로 바꾸면 하루 앞 날짜가 되어 일요일 날짜까지 생긴다)
        df.index = pd.to_datetime([str(x)[:10] for x in df.index])
    else:
        df.index = pd.to_datetime(df.index, utc=True).tz_convert("America/New_York").tz_localize(None).normalize()
    df = df[~df.index.duplicated(keep="last")].sort_index()
    df = df.loc[:ASOF]                       # as-of discipline: never read data after the as-of date
    if "Adj Close" not in df.columns: df["Adj Close"] = df["Close"]
    return df

def _intraday(df):
    """log low/high relative to previous close; valid flag"""
    pc = df["Close"].shift(1)
    lo = np.log(df["Low"]/pc); hi = np.log(df["High"]/pc); rc = np.log(df["Close"]/pc)
    valid = (df["High"] > df["Low"]) & (df["Low"] <= df["Close"]+1e-9) & (df["High"] >= df["Close"]-1e-9) & pc.notna()
    # sanity: discard absurd ranges
    valid &= ((hi - lo) < 0.6)
    return pd.DataFrame({"lo": lo, "hi": hi, "rc": rc, "valid": valid})

def _splice(primary, older):
    """primary/older: DataFrames with columns r, lo, hi, rc, valid ; older used before primary starts"""
    cut = primary.index[0]
    return pd.concat([older.loc[:cut - pd.Timedelta(days=1)], primary]).sort_index()

def _frame(r, intr):
    out = pd.DataFrame({"r": r}).join(intr, how="left")
    out["valid"] = out["valid"].fillna(False).astype(bool)
    return out.dropna(subset=["r"])

def pre_chain(v):
    """설정의 pre를 [(티커, 연 가산율, 방식, 환율)] 목록으로. 방식 "tr" = 배당 포함 수익률(쌍둥이 ETF), "px" = 가격 수익률 + 연 가산율.
    연 가산율이 "match"면 겹치는 기간에 바로 뒤 자료와 연평균 수익률이 같아지는 값을 쓴다(match_add).
    환율 = FRED 계열 이름(달러당 현지 통화). 있으면 현지 통화 지수를 달러로 바꿔서 쓴다."""
    p = v.get("pre") if isinstance(v, dict) else None
    if not p: return []
    if isinstance(p[0], str): p = [p]
    return [(str(c[0]), ("match" if len(c) > 1 and c[1] == "match" else float(c[1]) if len(c) > 1 else 0.0), str(c[2]) if len(c) > 2 else "px",
             str(c[3]) if len(c) > 3 and c[3] else None) for c in p]

def pre_returns(df, add, mode):
    col = "Adj Close" if mode == "tr" and "Adj Close" in df.columns else "Close"
    return df[col].pct_change() + float(add) / 252

MATCH_CAP = 0.03
def fx_series(sid):
    """FRED 환율 일별 계열(달러당 현지 통화). 파일이 없으면 None."""
    f = f"{DATA}/fred_{sid}.csv"
    if not os.path.exists(f): return None
    x = pd.read_csv(f)
    s = pd.Series(pd.to_numeric(x["value"], errors="coerce").values, index=pd.to_datetime(x["date"])).dropna()
    return s[s > 0].sort_index().loc[:ASOF]

def pre_level(df, mode, fx=None):
    """이을 자료의 가격 계열. fx(달러당 현지 통화)가 있으면 그날(없으면 직전 고시일) 환율로 나눠 달러 기준으로 바꾼다. 환율 자료가 없으면 None."""
    col = "Adj Close" if mode == "tr" and "Adj Close" in df.columns else "Close"
    c = df[col].dropna(); c = c[c > 0]
    if fx:
        f = fx_series(fx)
        if f is None or not len(f): return None
        c = (c / f.reindex(c.index.union(f.index)).ffill().reindex(c.index)).dropna()
    return c

def _month_logs(a, b):
    """두 일별 수익률 계열(달력이 달라도 됨)을 겹치는 기간의 월말 로그 수준으로 맞춘다. 끝나지 않은 마지막 달은 뺀다."""
    A = np.log1p(a.dropna()).cumsum(); B = np.log1p(b.dropna()).cumsum()
    if not len(A) or not len(B): return pd.DataFrame({"a": [], "b": []})
    st = max(A.index[0], B.index[0]); en = min(A.index[-1], B.index[-1]); A = A.loc[st:en]; B = B.loc[st:en]
    me = lambda x: x.groupby([x.index.year, x.index.month]).last()
    return pd.concat([me(A), me(B)], axis=1, keys=["a", "b"]).dropna().iloc[:-1]

def match_add(newer_r, proxy_r, cap=MATCH_CAP):
    """겹치는 기간(월말 기준)에 이을 자료의 연평균 로그 수익률이 바로 뒤 자료와 같아지게 하는 연 보정. ±cap으로 자른다. 겹침이 3년 미만이면 0."""
    m = _month_logs(newer_r, proxy_r)
    if len(m) < 37: return 0.0
    yrs = (len(m) - 1) / 12.0
    return float(np.clip(((m["a"].iloc[-1] - m["a"].iloc[0]) - (m["b"].iloc[-1] - m["b"].iloc[0])) / yrs, -cap, cap))

def overlap_monthly(newer_r, proxy_r):
    """달력이 다른 두 자료(미국 상장 ETF와 현지 지수)가 겹치는 기간에 얼마나 같았나. 날짜가 어긋나도 되도록 월말 기준으로 잰다."""
    m = _month_logs(newer_r, proxy_r)
    if len(m) < 25: return None
    r = m.diff().dropna()
    cum = lambda c: round(float(np.expm1(m[c].iloc[-1] - m[c].iloc[0]) * 100), 1)
    vol = lambda c: round(float(r[c].std() * np.sqrt(12) * 100), 1)
    return dict(start=str(m.index[0][0]) + "-" + str(m.index[0][1]).zfill(2), n_days=int(round(len(r) * 21)), n_months=int(len(r)), corr_m=round(float(r["a"].corr(r["b"])), 3),
                te_ann=round(float((r["a"] - r["b"]).std() * np.sqrt(12) * 100), 1), cum_actual=cum("a"), cum_synth=cum("b"), vol_actual=vol("a"), vol_synth=vol("b"))

# ---- 가격 위치 점수와 그 검증에만 쓰는 더 옛 구간(tickers.yaml의 long, docs/history_ext_plan.md) ----
LONG_MIN_CORR = 0.90            # 겹친 기간 월간 수익률 상관이 이보다 낮으면 잇지 않는다(미리 정함)
LONG_FF_START = "1973-01-01"    # 파마·프렌치 업종 자료를 쓰기 시작하는 날(CRSP에 나스닥 종목이 1972-12에 들어옴)
HIST = os.path.join(S.ROOT, "data_hist")

def long_chain(v):
    p = v.get("long") if isinstance(v, dict) else None
    return [(str(c[0]), "match" if len(c) > 1 and c[1] == "match" else float(c[1]) if len(c) > 1 else 0.0, str(c[2]) if len(c) > 2 else "tr") for c in (p or [])]

def _long_returns(src, mode):
    """이을 자료의 일별 수익률. ff_ = 저장소 data_hist/의 파마·프렌치 수익률(배당 포함), 그 밖에는 야후 자료."""
    if src.startswith("ff_"):
        f = os.path.join(HIST, f"{src}.csv")
        if not os.path.exists(f): return None
        x = pd.read_csv(f)
        r = pd.Series(pd.to_numeric(x["r"], errors="coerce").values, index=pd.to_datetime(x["date"].astype(str))).dropna().sort_index()
        r = r[~r.index.duplicated(keep="last")]
        return r.loc[LONG_FF_START:ASOF]
    if not os.path.exists(f"{DATA}/yf_{src.replace('^','_').replace('=','_')}.csv"): return None
    return pre_returns(load(src), 0.0, mode).dropna()

def long_extend(t, v, U):
    """U(그 종목 기초 계열)의 시작 전을 long 자료로 잇는다. 돌려주는 것: (늘린 계열, 잇기 기록 목록). GRIDLAB_NO_LONG=1이면 늘리지 않는다(전·후 비교용)."""
    key = ("long", t)
    if key in _cache: return _cache[key]
    chain = long_chain(v); info = []
    if not chain or os.environ.get("GRIDLAB_NO_LONG"):
        _cache[key] = (U, info); return _cache[key]
    a = U[["r", "lo", "hi", "rc", "valid"]].copy()
    for src, add, mode in chain:
        r = _long_returns(src, mode)
        if r is not None: r = r[r.abs() < 0.5]
        if r is None or len(r) < 500:
            info.append(dict(src=src, used=False, why="자료 없음")); break
        addv = match_add(a["r"], r) if add == "match" else float(add)
        rr = r + addv / 252
        ov = overlap_monthly(a["r"], rr)
        ok = bool(ov and ov["corr_m"] >= LONG_MIN_CORR and rr.index[0] < a.index[0])
        info.append(dict(src=src, used=ok, add=round(addv, 4), start=str(rr.index[0].date()), until=str(a.index[0].date()), overlap=ov,
                         why=None if ok else ("겹친 기간이 짧음" if not ov else "겹친 기간 월간 상관 %.3f < %.2f" % (ov["corr_m"], LONG_MIN_CORR) if ov["corr_m"] < LONG_MIN_CORR else "더 옛 구간 없음")))
        if not ok: break
        nan = np.full(len(rr), np.nan)
        b = _frame(rr, pd.DataFrame({"lo": nan, "hi": nan, "rc": nan, "valid": False}, index=rr.index))
        a = _splice(a, b)
    if any(x["used"] for x in info):
        a = a.loc[:ASOF].copy(); a["logr"] = np.log1p(a["r"]); a["idx"] = np.exp(a["logr"].cumsum())
    else:
        a = U
    _cache[key] = (a, info)
    return _cache[key]

_cache = {}
def build_underlyings(verbose=False):
    if "U" in _cache: return _cache["U"]
    import yaml as _yaml, os as _os
    _cfgT = _yaml.safe_load(open(_os.path.join(S.ROOT, "config", "tickers.yaml"), encoding="utf-8"))
    _tk = list(_cfgT.keys())
    _tk = [t for t in _tk if _os.path.exists(f"{DATA}/yf_{t}.csv")]          # 자료가 없는 종목은 건너뛴다(그 종목만 계산 제외)
    _abroad = {c[0] for v in _cfgT.values() for c in pre_chain(v) if c[3]}       # 환율로 달러 환산하는 현지 지수
    T = {t: load(t, t in _abroad) for t in _tk + [x for x in ["^SOX","^NDX","^GSPC","QQQ","SPY","GLD","GC=F","^IRX","VYM","DVY","AQMIX","ASFYX"] + [c[0] for v in _cfgT.values() for c in pre_chain(v)]
                                           if x not in _tk and _os.path.exists(f"{DATA}/yf_{x.replace('^','_').replace('=','_')}.csv")]}
    rf = (T["^IRX"]["Close"]/100.0).dropna()      # 야후가 장 마감 직후 그날 값을 잠깐 비워 줄 때가 있다(2026-12-10 01:38Z): 빈 값 하나가 기대수익을 NaN으로 만들어 모든 시뮬이 멈췄음
    U = {}
    # --- SEMI (SOXX TR; pre-2001 ^SOX price)
    a = _frame(T["SOXX"]["Adj Close"].pct_change(), _intraday(T["SOXX"]))
    b = _frame(T["^SOX"]["Close"].pct_change(), _intraday(T["^SOX"]))
    U["SEMI"] = _splice(a, b)
    # --- NDX (QQQ TR; pre-1999 ^NDX price + 0.3%/yr)
    a = _frame(T["QQQ"]["Adj Close"].pct_change(), _intraday(T["QQQ"]))
    b = _frame(T["^NDX"]["Close"].pct_change() + 0.003/252, _intraday(T["^NDX"]))
    U["NDX"] = _splice(a, b)
    # --- SPX (SPY TR; pre-1993 ^GSPC price + 3.5%/yr), from 1950
    a = _frame(T["SPY"]["Adj Close"].pct_change(), _intraday(T["SPY"]))
    g = T["^GSPC"].loc["1950-01-01":]
    b = _frame(g["Close"].pct_change() + 0.035/252, _intraday(g))
    U["SPX"] = _splice(a, b)
    # long SPX from 1928 for zigzag statistics only
    g2 = T["^GSPC"].loc["1928-01-01":]
    b2 = _frame(g2["Close"].pct_change() + 0.035/252, _intraday(g2))
    U["SPX1928"] = _splice(a, b2)
    # --- USD underlying (de-levered USD; pre-2007 SEMI proxy)
    usd = T["USD"]
    rfa = rf.reindex(usd.index).ffill().bfill()
    c_usd = (0.0095 + 1.0*(rfa + 0.005))/252.0
    r_u = (usd["Adj Close"].pct_change() + c_usd)/2.0
    intr = _intraday(usd)
    intr["lo"] = np.log1p(((np.exp(intr["lo"]) - 1) + c_usd)/2.0)
    intr["hi"] = np.log1p(((np.exp(intr["hi"]) - 1) + c_usd)/2.0)
    intr["rc"] = np.log1p(((np.exp(intr["rc"]) - 1) + c_usd)/2.0)
    a = _frame(r_u, intr)
    x = pd.DataFrame({"u": a["r"], "s": U["SEMI"]["r"]}).dropna().loc["2007-02-02":"2012-12-31"]
    beta_us = float(np.polyfit(x["s"], x["u"], 1)[0])
    b = U["SEMI"].copy(); b["r"] = b["r"]*beta_us; b["lo"] *= beta_us; b["hi"] *= beta_us; b["rc"] *= beta_us
    U["USDU"] = _splice(a, b)
    # --- SCHD (pre-2011 proxy: VYM+SPY, DVY+SPY, SPY)
    s = T["SCHD"]["Adj Close"].pct_change()
    x = pd.DataFrame({"s": s, "vym": T["VYM"]["Adj Close"].pct_change(), "dvy": T["DVY"]["Adj Close"].pct_change(), "spy": T["SPY"]["Adj Close"].pct_change()})
    y = x.dropna()
    c1, *_ = np.linalg.lstsq(y[["vym","spy"]].values, y["s"].values, rcond=None)
    c2, *_ = np.linalg.lstsq(y[["dvy","spy"]].values, y["s"].values, rcond=None)
    c3 = float(np.polyfit(y["spy"], y["s"], 1)[0])
    p1 = (x["vym"]*c1[0] + x["spy"]*c1[1]); p2 = (x["dvy"]*c2[0] + x["spy"]*c2[1]); p3 = x["spy"]*c3
    proxy = p1.combine_first(p2).combine_first(p3)
    a = _frame(s, _intraday(T["SCHD"]))
    b = _frame(proxy, _intraday(T["SPY"]).assign(valid=False))
    U["SCHDU"] = _splice(a, b)
    # --- GDE (pre-2022 synthetic: SPY + GLD (pre-2004: GC=F))
    gde = T["GDE"]["Adj Close"].pct_change()
    gld = T["GLD"]["Adj Close"].pct_change()
    gcf = T["GC=F"]["Close"].pct_change()
    gold = gld.combine_first(gcf)
    x = pd.DataFrame({"g": gde, "spy": T["SPY"]["Adj Close"].pct_change(), "gold": gold}).dropna()
    X = np.column_stack([np.ones(len(x)), x["spy"], x["gold"]])
    cg, *_ = np.linalg.lstsq(X, x["g"].values, rcond=None)
    xx = pd.DataFrame({"spy": T["SPY"]["Adj Close"].pct_change(), "gold": gold}).dropna()
    syn = cg[0] + cg[1]*xx["spy"] + cg[2]*xx["gold"]
    ig = _intraday(T["GDE"]); ig.loc[:"2022-12-31","valid"] = False
    a = _frame(gde, ig)
    b = _frame(syn, _intraday(T["SPY"]).assign(valid=False))
    U["GDEU"] = _splice(a, b)
    # --- RSST (S&P500 1배 + 추세추종 선물 1배, 2023-09 상장). 상장 전은 실제 수익률을 합쳐 만든 합성 이력:
    #     SPY 총수익 + lam × (추세추종 펀드 AQMIX·ASFYX 평균 총수익 − 단기금리).  2010-08부터.
    #     · 주식 1배 + 추세추종 1배는 펀드 설계값 그대로 둔다(회귀로 맞추지 않음).
    #     · lam: 상장 뒤 실제 RSST의 변동성과 같아지도록 추세추종 쪽 크기만 맞춘 값(0.8~1.8). 위험을 작게 잡지 않기 위함.
    #     · 비용: 얹은 1배의 조달 비용은 단기금리를 빼서 반영. 펀드 수익률에는 그 펀드 보수(연 1.3~1.5%)가 이미 빠져 있고
    #       RSST 총보수(연 0.99%)보다 커서 더 빼지 않는다(조금 보수적).
    #     · DBMF는 쓰지 않는다: 2026-12 점검에서 실제 RSST와의 주간 상관이 두 펀드 평균(0.95)보다 낮았고(0.94) 누적 수익 차이가 컸다.
    synth = {}
    if "RSST" in T:
        rs = T["RSST"]["Adj Close"].pct_change()
        a = _frame(rs, _intraday(T["RSST"]))
        U["RSSTU"] = a
        if "AQMIX" in T and "ASFYX" in T:
            spy = T["SPY"]["Adj Close"].pct_change()
            cash = (rf / 252).reindex(spy.index).ffill()
            mfx = pd.concat([T["AQMIX"]["Adj Close"].pct_change(), T["ASFYX"]["Adj Close"].pct_change()], axis=1).mean(axis=1, skipna=False) - cash
            ov = pd.DataFrame({"y": rs, "s": spy, "m": mfx}).dropna()
            lam = 1.0
            if len(ov) > 250:
                vs, vm, vy, c = ov["s"].var(), ov["m"].var(), ov["y"].var(), ov["s"].cov(ov["m"])
                disc = c * c - vm * (vs - vy)
                if vm > 0 and disc > 0: lam = float(np.clip((-c + np.sqrt(disc)) / vm, 0.8, 1.8))
            syn = (spy + lam * mfx).dropna()
            syn = syn[np.isfinite(syn) & (syn.abs() < 0.5)]
            if len(syn) > 1000:
                U["RSSTU"] = _splice(a, _frame(syn, _intraday(T["SPY"]).assign(valid=False)))
                synth.update(listed=str(T["RSST"].index[0].date()), since=str(syn.index[0].date()), parts=["SPY", "AQMIX", "ASFYX"], lam=round(lam, 2))
                o2 = pd.DataFrame({"a": rs, "b": syn}).dropna()
                if len(o2) > 120:
                    wk = (1 + o2).resample("W-FRI").prod() - 1
                    synth["overlap"] = dict(start=str(o2.index[0].date()), n_days=int(len(o2)), corr_w=round(float(wk["a"].corr(wk["b"])), 3),
                                            te_ann=round(float((o2["a"] - o2["b"]).std() * np.sqrt(252) * 100), 1),
                                            cum_actual=round(float(((1 + o2["a"]).prod() - 1) * 100), 1), cum_synth=round(float(((1 + o2["b"]).prod() - 1) * 100), 1),
                                            vol_actual=round(float(o2["a"].std() * np.sqrt(252) * 100), 1), vol_synth=round(float(o2["b"].std() * np.sqrt(252) * 100), 1))
        try:
            fp = _os.path.join(S.OUT, "synth_RSST.json"); tmp = fp + f".{_os.getpid()}.tmp"
            _os.makedirs(S.OUT, exist_ok=True); json.dump(synth, open(tmp, "w"), ensure_ascii=False); _os.replace(tmp, fp)
        except Exception:
            pass
    # --- 자기 자신을 기초지수로 쓰는 종목(self: true): ETF 총수익 계열, 상장 전은 pre 지수 가격수익률 + 연 가산율
    pre_info = {}
    for tk, v in _cfgT.items():
        if not v.get("self") or tk not in T: continue
        a = _frame(T[tk]["Adj Close"].pct_change(), _intraday(T[tk]))
        for ptk, add, mode, fx in pre_chain(v):                # 차례로 더 옛 구간을 잇는다
            if ptk not in T: continue
            pz = T[ptk]
            if fx or add == "match":                           # 달러로 바꾼 현지 지수, 또는 겹치는 기간에 맞춘 연 보정
                lv = pre_level(pz, mode, fx)
                if lv is None or len(lv) < 500: continue
                r = lv.pct_change(); r = r[r.abs() < 0.5]
                addv = match_add(a["r"], r) if add == "match" else float(add)
                ov = overlap_monthly(a["r"], r + addv / 252)
                b = _frame(r + addv / 252, _intraday(pz))
            else:
                addv = float(add); ov = None
                b = _frame(pre_returns(pz, add, mode), _intraday(pz))
            if len(b) and b.index[0] < a.index[0]:
                pre_info.setdefault(tk, []).append(dict(src=ptk, fx=fx, mode=mode, add=round(addv, 4), start=str(b.index[0].date()), until=str(a.index[0].date()), overlap=ov))
            a = _splice(a, b)
        U[v["U"]] = a
    try:
        fp = _os.path.join(S.OUT, "pre_info.json"); tmp = fp + f".{_os.getpid()}.tmp"
        json.dump(pre_info, open(tmp, "w"), ensure_ascii=False); _os.replace(tmp, fp)
    except Exception:
        pass
    info = dict(beta_usd_semi=beta_us, schd_vym_spy=c1.tolist(), schd_dvy_spy=c2.tolist(), schd_spy=c3, gde_coef=cg.tolist(),
                gde_r2=float(1 - ((x["g"] - X@cg).var()/x["g"].var())), schd_r2=float(1-((y["s"]-(y["vym"]*c1[0]+y["spy"]*c1[1])).var()/y["s"].var())))
    for k in U:
        U[k] = U[k].loc[:ASOF]
        U[k]["logr"] = np.log1p(U[k]["r"])
        U[k]["idx"] = np.exp(U[k]["logr"].cumsum())
    _cache["U"] = U; _cache["T"] = T; _cache["rf"] = rf; _cache["info"] = info
    if verbose:
        print("proxy info:", json.dumps(info, indent=0))
        for k,v in U.items(): print(k, v.index[0].date(), "->", v.index[-1].date(), len(v), "valid OHLC days:", int(v["valid"].sum()))
    return U

def raw(t):
    build_underlyings(); return _cache["T"][t]
# 레버리지 합성 차입 스프레드(단기금리 위 덧붙는 비용). 1.5% → 0.15%: 외부 검토 2차 3번 덤 기준(docs/lev_cost_plan.md·lev_cost_result.md),
# 실제 SOXL·TQQQ·QLD·USD 앞 절반에서 맞춘 값의 가운데값이 뒤 절반에서 4개 중 3개 더 잘 맞음.
LEV_SPREAD = 0.0015

def rf_series():
    build_underlyings(); return _cache["rf"]

# ---------------- GARCH (GJR) fit + FHS pools ----------------
def fit_garch(logr, dist="t"):
    """logr: pd.Series of daily log returns (decimal). Returns dict with params (decimal units), sigma series, z series."""
    from arch import arch_model
    am = arch_model(100*logr, mean="Constant", vol="GARCH", p=1, o=1, q=1, dist=dist)
    res = am.fit(disp="off", show_warning=False)
    p = res.params
    mu = p["mu"]/100.0; omega = p["omega"]/1e4; alpha = p["alpha[1]"]; gamma = p["gamma[1]"]; beta = p["beta[1]"]
    sig = res.conditional_volatility/100.0
    eps = res.resid/100.0
    z = eps/sig
    epsT = eps.iloc[-1]; sigT = sig.iloc[-1]
    sig2_next = omega + (alpha + gamma*(epsT < 0))*epsT**2 + beta*sigT**2
    pers = alpha + gamma/2 + beta
    lr_var = omega/(1-pers) if pers < 1 else np.nan
    return dict(mu=mu, omega=omega, alpha=alpha, gamma=gamma, beta=beta, nu=p.get("nu", np.nan), sig=sig, z=z, sig2_next=float(sig2_next),
                pers=float(pers), lr_vol=float(np.sqrt(lr_var*252)) if pers < 1 else np.nan, loglik=float(res.loglikelihood))

def build_pool(Udf, g, seed=7):
    """FHS pool: standardized residual z and standardized intraday excess ranges (e_lo, e_hi) >= 0 for each day in fit sample."""
    z = g["z"].values.copy()
    sig = g["sig"].values
    d = Udf.loc[g["z"].index]
    e_lo = ((d["rc"] - d["lo"])/sig).values
    e_hi = ((d["hi"] - d["rc"])/sig).values
    valid = d["valid"].values & np.isfinite(e_lo) & np.isfinite(e_hi) & (e_lo >= -1e-9) & (e_hi >= -1e-9)
    e_lo = np.where(valid, np.maximum(e_lo, 0), np.nan); e_hi = np.where(valid, np.maximum(e_hi, 0), np.nan)
    # fill invalid days by nearest-z matching among valid days (random among 10 nearest)
    rng = np.random.default_rng(seed)
    vi = np.where(valid)[0]
    if len(vi) < 200:
        # no usable intraday data in the fit window: generic excess ranges (exponential, calibrated to typical means)
        e_lo = rng.exponential(0.60, len(z)); e_hi = rng.exponential(0.57, len(z))
        zc = (z - z.mean())/z.std()
        return dict(z=zc, e_lo=e_lo, e_hi=e_hi, n=len(zc))
    order = vi[np.argsort(z[vi])]; zs = z[order]
    inv = np.where(~valid)[0]
    if len(inv) > 0:
        pos = np.searchsorted(zs, z[inv])
        jit = rng.integers(-5, 6, size=len(inv))
        pos = np.clip(pos + jit, 0, len(order)-1)
        src = order[pos]
        e_lo[inv] = e_lo[src]; e_hi[inv] = e_hi[src]
    zc = (z - z.mean())/z.std()
    return dict(z=zc, e_lo=e_lo, e_hi=e_hi, n=len(zc))

# ---------------- zigzag utilities ----------------
def zigzag(vals, theta):
    """closing-basis zigzag. vals: np.array. returns list of (i_ext, type, i_confirm) ; last = provisional with confirm None, and final mode"""
    piv = []; mode = None
    hi = lo = vals[0]; hi_i = lo_i = 0
    for i in range(len(vals)):
        v = vals[i]
        if mode is None:
            if v > hi: hi, hi_i = v, i
            if v < lo: lo, lo_i = v, i
            if v <= hi*(1-theta): mode = "down"; piv.append((hi_i, "peak", i)); lo, lo_i = v, i
            elif v >= lo/(1-theta): mode = "up"; piv.append((lo_i, "trough", i)); hi, hi_i = v, i
        elif mode == "down":
            if v < lo: lo, lo_i = v, i
            elif v >= lo/(1-theta): piv.append((lo_i, "trough", i)); mode = "up"; hi, hi_i = v, i
        else:
            if v > hi: hi, hi_i = v, i
            elif v <= hi*(1-theta): piv.append((hi_i, "peak", i)); mode = "down"; lo, lo_i = v, i
    piv.append((lo_i, "trough?", None) if mode == "down" else (hi_i, "peak?", None))
    return piv, mode

# NYSE-like trading calendar for future dates
def future_trading_days(start, n):
    from pandas.tseries.holiday import AbstractHolidayCalendar, Holiday, nearest_workday, USMartinLutherKingJr, USPresidentsDay, GoodFriday, USMemorialDay, USLaborDay, USThanksgivingDay
    class NYSE(AbstractHolidayCalendar):
        rules = [Holiday("NewYear", month=1, day=1, observance=nearest_workday), USMartinLutherKingJr, USPresidentsDay, GoodFriday, USMemorialDay,
                 Holiday("Juneteenth", month=6, day=19, observance=nearest_workday), Holiday("July4", month=7, day=4, observance=nearest_workday),
                 USLaborDay, USThanksgivingDay, Holiday("Christmas", month=12, day=25, observance=nearest_workday)]
    end = start + pd.Timedelta(days=int(n*1.5)+40)
    hol = NYSE().holidays(start, end)
    days = pd.bdate_range(start + pd.Timedelta(days=1), end, freq="C", holidays=hol)
    return days[:n]
