"""심리 쏠림(7:3)과 반도체 가격·업황 흐름 신호. 방법은 결과를 보기 전에 docs/sentiment_plan.md 에 적었다.
여기 숫자(문턱·대상·기준·시차)를 결과를 보고 바꾸지 말 것."""
import io, json, os, re, sys, zipfile
import numpy as np, pandas as pd
from .. import settings as S
from .load import fred, yf, wsts_monthly

H = 126; MIN_PRIOR = 60
NULL_N = 1000; NULL_SEED = 11; NULL_GAP = 24
FAKE_N = 200; FAKE_SEED = 7
SENT_RULE = dict(n=180, n_on=18, eps=3, half_on=6, size=0.02)
SEMI_RULE = dict(n=240, n_on=24, eps=3, half_on=6, size=0.03)

# ---------------- 자료 (월말 값) ----------------
def _me(s, how="last"):
    if s is None or len(s) == 0: return None
    s = s.dropna().sort_index(); s = s[~s.index.duplicated(keep="last")]
    m = s.resample("ME").last() if how == "last" else s.resample("ME").mean()
    m = m.dropna(); return m[m.index <= S.ASOF + pd.offsets.MonthEnd(0)]

def _done(m):
    """끝나지 않은 이번 달은 뺀다(월말 신호만 검증했으므로)."""
    if m is None: return None
    end = S.ASOF + pd.offsets.MonthEnd(0)
    return m[m.index < end] if S.ASOF < end else m

def aaii():
    f = os.path.join(S.DATA, "aaii_sentiment.xls")
    if not os.path.exists(f): return None, None
    x = pd.read_excel(f, header=None)
    d = pd.to_datetime(x[0].where(x[0].map(lambda v: hasattr(v, "year"))), errors="coerce")
    b = pd.to_numeric(x[1], errors="coerce"); n = pd.to_numeric(x[2], errors="coerce"); be = pd.to_numeric(x[3], errors="coerce")
    ok = d.notna() & b.notna() & be.notna() & ((b + be) > 0)
    df = pd.DataFrame({"bull": b[ok].values, "neutral": n[ok].values, "bear": be[ok].values}, index=d[ok].values).sort_index()
    df = df[~df.index.duplicated(keep="last")]
    share = df["bull"] / (df["bull"] + df["bear"]) * 100
    return share, df

def naaim():
    f = os.path.join(S.DATA, "naaim.xlsx")
    if not os.path.exists(f): return None
    x = pd.read_excel(f, header=None)
    hr = None
    for i in range(min(15, len(x))):
        row = [str(v).lower() for v in x.iloc[i].tolist()]
        if any("naaim" in v for v in row) and any("date" in v for v in row): hr = i; break
    if hr is None: return None
    row = [str(v).lower() for v in x.iloc[hr].tolist()]
    dc = next(i for i, v in enumerate(row) if "date" in v); vc = next(i for i, v in enumerate(row) if "naaim" in v)
    d = pd.to_datetime(x.iloc[hr + 1:, dc], errors="coerce"); v = pd.to_numeric(x.iloc[hr + 1:, vc], errors="coerce")
    ok = d.notna() & v.notna()
    s = pd.Series(v[ok].values, index=d[ok].values).sort_index()
    return s[~s.index.duplicated(keep="last")]

def putcall():
    f = os.path.join(S.DATA, "cboe_equity_pc.csv")
    if not os.path.exists(f): return None, None
    pc = pd.read_csv(f, index_col=0, parse_dates=True).iloc[:, 0].dropna().sort_index()
    pc = pc[(pc > 0.05) & (pc < 5)]
    calls = 100 / (1 + pc)                                   # 콜 비율(%): 풋/콜 0.6 → 62.5
    m = calls.groupby(calls.index.to_period("M")).apply(lambda a: a.iloc[-10:].mean())
    m.index = m.index.to_timestamp() + pd.offsets.MonthEnd(0)
    return m, pc

def feargreed():
    try:
        from .market import own_feargreed
        o = own_feargreed()
        return None if o is None else o[0]
    except Exception:
        return None

def breadth():
    f = os.path.join(S.DATA, "ff49_daily.zip")
    if not os.path.exists(f): return None
    z = zipfile.ZipFile(f); txt = z.read(z.namelist()[0]).decode("latin-1")
    head = None; rows = []
    for ln in txt.splitlines():
        p = [q.strip() for q in ln.split(",")]
        if head is None:
            if len(p) > 2 and p[0] == "" and all(p[1:]): head = p[1:]
            continue
        if re.fullmatch(r"\d{8}", p[0] or ""): rows.append(p)
        elif rows: break
    idx = pd.to_datetime([r[0] for r in rows], format="%Y%m%d")
    a = np.array([[float(v) for v in r[1:len(head) + 1]] for r in rows]); a[a <= -99] = np.nan
    r = pd.DataFrame(a / 100, index=idx, columns=head)
    lvl = (1 + r.fillna(0)).cumprod().where(r.notna())
    sma = lvl.rolling(200, min_periods=200).mean()
    above = (lvl > sma).astype(float).where(sma.notna())
    cnt = above.notna().sum(axis=1).astype(float)
    b = (above.sum(axis=1) / cnt.where(cnt >= 20) * 100)
    return b.dropna()

def michigan():
    s = fred("UMCSENT")
    if s is None: return None
    s = s.dropna(); s.index = s.index + pd.offsets.MonthEnd(0)
    return s[s.index >= "1978-01-01"]

def margin():
    f = os.path.join(S.DATA, "finra_margin.xlsx")
    if not os.path.exists(f): return None, None
    x = pd.read_excel(f, header=None)
    d = pd.to_datetime(x[0].astype(str).str[:7], format="%Y-%m", errors="coerce"); v = pd.to_numeric(x[1], errors="coerce")
    ok = d.notna() & v.notna()
    s = pd.Series(v[ok].values, index=d[ok] + pd.offsets.MonthEnd(0)).sort_index()
    s = s[~s.index.duplicated(keep="last")]
    return (s / s.shift(12) - 1) * 100, s

SENT = [  # id, 이름, 고정 7:3 쓰는지, 시차(개월), 단위 설명
    ("aaii", "개인투자자 강세 비율", True, 0),
    ("naaim", "운용사 주식 비중(NAAIM)", True, 0),
    ("pc", "옵션 시장 콜 비율", True, 0),
    ("fg", "공포탐욕(자체 근사)", True, 0),
    ("breadth", "업종 폭(200일선 위 업종 비율)", True, 2),
    ("mich", "소비자 심리(미시간대)", False, 1),
    ("margin", "신용 융자 12개월 증가율", False, 1),
]

def sent_series():
    """id → (월말 계열, 출처 설명, 원자료 꼬리 정보)."""
    out = {}
    s, df = aaii(); out["aaii"] = (_me(s), "AAII 주간 투자자 심리 조사(강세÷(강세+약세))", df)
    nm = naaim(); out["naaim"] = (_me(nm), "NAAIM 운용사 주식 노출 지수", nm)
    m, pc = putcall(); out["pc"] = (m, "CBOE 주식 풋/콜 비율 → 콜 비율, 월말 10거래일 평균", pc)
    fg = feargreed(); out["fg"] = (_me(fg), "앱 자체 근사 공포탐욕(야후·FRED)", fg)
    br = breadth(); out["breadth"] = (_me(br), "파마·프렌치 49업종 일별 수익률로 계산", br)
    out["mich"] = (michigan(), "FRED UMCSENT", None)
    g, lv = margin(); out["margin"] = (g.dropna() if g is not None else None, "FINRA 증권 신용 융자 잔고", lv)
    return out

# ---------------- 신호 ----------------
def _prior_q(x, q):
    v = x.values; thr = np.full(len(v), np.nan)
    for i in range(len(v)):
        prev = v[:i][np.isfinite(v[:i])]
        if len(prev) >= MIN_PRIOR and np.isfinite(v[i]): thr[i] = np.quantile(prev, q)
    return pd.Series(thr, index=x.index)

def _rule(x, kind):
    """kind: ('fix', 'hi'|'lo') / ('q30'|'q10', 'hi'|'lo'). 반환: 켜짐 1 / 꺼짐 0 / 없음 NaN, 문턱."""
    typ, side = kind
    if typ == "fix":
        thr = pd.Series(70.0 if side == "hi" else 30.0, index=x.index)
    else:
        q = 0.30 if typ == "q30" else 0.10
        thr = _prior_q(x, 1 - q if side == "hi" else q)
    sig = ((x >= thr) if side == "hi" else (x <= thr)).astype(float)
    sig[thr.isna() | x.isna()] = np.nan
    return sig, thr

KINDS = [("fix", "hi"), ("fix", "lo"), ("q30", "hi"), ("q30", "lo"), ("q10", "hi"), ("q10", "lo")]
KIND_NAME = {"fix": "7:3(값 70 이상/30 이하)", "q30": "과거 상위·하위 30%", "q10": "극단(과거 상위·하위 10%)"}

def sent_signals(src=None):
    src = src or sent_series(); out = {}
    for sid, nm, fixed, lag in SENT:
        x = src[sid][0]
        for kind in KINDS:
            key = f"{sid}_{kind[0]}_{kind[1]}"
            if kind[0] == "fix" and not fixed: continue
            if x is None or len(x) < 24: out[key] = dict(id=sid, kind=kind, lag=lag, sig=None); continue
            sig, thr = _rule(x, kind)
            out[key] = dict(id=sid, kind=kind, lag=lag, sig=sig.dropna(), thr=thr.dropna(), x=x)
    return out

SEMI = [("wsts", "세계 반도체 매출(3개월 평균, 전년비)"), ("ppi", "반도체 생산자물가(칩 값, 3개월 평균, 전년비)"), ("ip", "미국 반도체 생산량(3개월 평균, 전년비)"), ("cu", "반도체 공장 가동률(3개월 평균)")]
SEMI_KINDS = [("q30", "hi"), ("q30", "lo"), ("up", "")]
SEMI_KIND_NAME = {("q30", "hi"): "강함(과거 상위 30%)", ("q30", "lo"): "약함(과거 하위 30%)", ("up", ""): "좋아지는 중(3개월 전보다 높음)"}
SEMI_LAG = 2

def _yoy3(m):
    if m is None or len(m) < 30: return None
    m = m.dropna(); m.index = m.index + pd.offsets.MonthEnd(0); m = m[~m.index.duplicated(keep="last")]
    a = m.rolling(3).mean()
    return ((a / a.shift(12) - 1) * 100).dropna()

def semi_series():
    out = {}
    w = wsts_monthly(); out["wsts"] = (_yoy3(w), "WSTS 세계 반도체 월 매출")
    out["ppi"] = (_yoy3(fred("PCU334413334413")), "FRED PCU334413334413")
    out["ip"] = (_yoy3(fred("IPG3344S")), "FRED IPG3344S")
    c = fred("CAPUTLG3344S")
    if c is not None:
        c = c.dropna(); c.index = c.index + pd.offsets.MonthEnd(0); c = c.rolling(3).mean().dropna()
    out["cu"] = (c, "FRED CAPUTLG3344S")
    return out

def semi_signals(src=None):
    src = src or semi_series(); out = {}
    for sid, nm in SEMI:
        x = src[sid][0]
        for kind in SEMI_KINDS:
            key = f"semi_{sid}_{kind[0]}{kind[1]}"
            if x is None or len(x) < 24: out[key] = dict(id=sid, kind=kind, sig=None); continue
            if kind[0] == "up":
                sig = (x - x.shift(3) > 0).astype(float); sig[x.shift(3).isna()] = np.nan; thr = None
            else:
                sig, thr = _rule(x, kind)
            out[key] = dict(id=sid, kind=kind, lag=SEMI_LAG, sig=sig.dropna(), thr=None if thr is None else thr.dropna(), x=x)
    return out

# ---------------- 대상 ----------------
def target(ticker="^GSPC"):
    e = yf(ticker)
    if e is None: return None
    c = e["Close"].dropna(); v = c.values; n = len(v)
    me = c.groupby(c.index.to_period("M")).tail(1); pos = c.index.get_indexer(me.index)
    cols = {f"f{h}": [] for h in (21, 63, 126, 252)}
    for i in pos:
        for h in (21, 63, 126, 252):
            cols[f"f{h}"].append(v[i + h] / v[i] - 1 if i + h < n else np.nan)
    idx = me.index.to_period("M").to_timestamp() + pd.offsets.MonthEnd(0)
    return pd.DataFrame(cols, index=idx)

# ---------------- 검증 ----------------
def _episodes(on, gap=6):
    k = 0; off = gap
    for b in on:
        if b:
            if off >= gap: k += 1
            off = 0
        else: off += 1
    return k

def _diff(on, y):
    if on.sum() == 0 or (~on).sum() == 0: return np.nan
    return y[on].mean() - y[~on].mean()

def evaluate(on, y, sign, rule, dates=None, two_sided=False, null_seed=NULL_SEED, null_n=NULL_N):
    """sign: +1이면 통계량 = 켜짐−꺼짐, −1이면 꺼짐−켜짐. two_sided면 방향을 정하지 않고 |통계량|."""
    on = np.asarray(on, bool); y = np.asarray(y, float); n = len(y)
    r = dict(n=int(n), n_on=int(on.sum()), episodes=_episodes(on))
    r["mean_on"] = float(y[on].mean()) if on.any() else None
    r["mean_off"] = float(y[~on].mean()) if (~on).any() else None
    d = _diff(on, y); st = d * sign if np.isfinite(d) else np.nan
    r["stat"] = None if not np.isfinite(st) else float(st)
    p = None
    if np.isfinite(st) and n > 2 * NULL_GAP + 10:
        rng = np.random.default_rng(null_seed); ks = rng.integers(NULL_GAP, n - NULL_GAP, null_n)
        nul = np.array([_diff(np.roll(on, k), y) * sign for k in ks]); nul = nul[np.isfinite(nul)]
        if len(nul): p = float((np.abs(nul) >= abs(st)).mean()) if two_sided else float((nul >= st).mean())
    r["p"] = p
    half = n // 2; hv = []
    for a, b in ((0, half), (half, n)):
        o2, y2 = on[a:b], y[a:b]; dd = _diff(o2, y2)
        h = dict(n_on=int(o2.sum()), stat=None if not np.isfinite(dd) else float(dd * sign))
        if dates is not None: h.update(since=str(dates[a].year), until=str(dates[b - 1].year))
        hv.append(h)
    r["halves"] = hv
    c1 = n >= rule["n"] and r["n_on"] >= rule["n_on"] and r["episodes"] >= rule["eps"]
    c2 = p is not None and p < 0.05
    if two_sided:
        c3 = np.isfinite(st) and all(h["n_on"] >= rule["half_on"] and h["stat"] is not None and np.sign(h["stat"]) == np.sign(st) and h["stat"] != 0 for h in hv)
        c4 = np.isfinite(st) and abs(st) >= rule["size"]
    else:
        c3 = all(h["n_on"] >= rule["half_on"] and h["stat"] is not None and h["stat"] > 0 for h in hv)
        c4 = np.isfinite(st) and st >= rule["size"]
    r["checks"] = dict(sample=bool(c1), null=bool(c2), halves=bool(c3), size=bool(c4))
    r["passed"] = bool(c1 and c2 and c3 and c4)
    return r

def _join(sig, lag, tg, col="f126"):
    s = sig.shift(lag, freq="ME") if lag else sig
    j = pd.DataFrame({"on": s}).join(tg, how="inner").dropna(subset=["on", col])
    return j

def validate_sent(sigs=None, tg=None):
    sigs = sigs or sent_signals(); tg = tg if tg is not None else target("^GSPC"); res = {}
    for key, d in sigs.items():
        if d.get("sig") is None or tg is None: res[key] = dict(passed=False, missing=True); continue
        j = _join(d["sig"], d["lag"], tg)
        if len(j) < 24: res[key] = dict(passed=False, missing=True); continue
        sign = -1 if d["kind"][1] == "hi" else +1           # 낙관 쏠림: 꺼짐−켜짐, 비관 쏠림: 켜짐−꺼짐
        r = evaluate(j["on"].values > 0.5, j["f126"].values, sign, SENT_RULE, list(j.index))
        on = j["on"].values > 0.5
        for h in ("f21", "f63", "f252"):
            yy = j[h].values; ok = np.isfinite(yy)
            r[h + "_on"] = float(np.mean(yy[on & ok])) if (on & ok).any() else None
            r[h + "_off"] = float(np.mean(yy[~on & ok])) if (~on & ok).any() else None
        r.update(since=j.index[0].strftime("%Y-%m"), until=j.index[-1].strftime("%Y-%m"))
        res[key] = r
    return res

def validate_semi(sigs=None, tg=None):
    sigs = sigs or semi_signals(); tg = tg if tg is not None else target("^SOX"); res = {}
    for key, d in sigs.items():
        if d.get("sig") is None or tg is None: res[key] = dict(passed=False, missing=True); continue
        j = _join(d["sig"], d["lag"], tg)
        if len(j) < 24: res[key] = dict(passed=False, missing=True); continue
        r = evaluate(j["on"].values > 0.5, j["f126"].values, +1, SEMI_RULE, list(j.index), two_sided=True)
        r.update(since=j.index[0].strftime("%Y-%m"), until=j.index[-1].strftime("%Y-%m"))
        res[key] = r
    return res

def fake_check(y, rule, two_sided, share=0.25, run=6.0, seed=FAKE_SEED):
    """실제와 비슷하게 오래 켜졌다 꺼지는 무작위 신호(마르코프)를 같은 기준에 넣어 틀린 통과 비율을 잰다."""
    y = np.asarray(y, float); y = y[np.isfinite(y)]
    rng = np.random.default_rng(seed); p_off = 1 / run; p_on = p_off * share / (1 - share); passed = 0
    for k in range(FAKE_N):
        on = np.zeros(len(y), bool); st = rng.random() < share
        for i in range(len(y)):
            st = (rng.random() >= p_off) if st else (rng.random() < p_on); on[i] = st
        sign = 1 if two_sided else (1 if k % 2 == 0 else -1)
        passed += evaluate(on, y, sign, rule, two_sided=two_sided, null_seed=1000 + k, null_n=300)["passed"]
    return dict(n=FAKE_N, passed=int(passed), rate=round(passed / FAKE_N, 3))

def buckets(x, lag, tg, edges=None):
    """설명용: 값 구간(또는 그때까지 백분위 구간)마다 6개월 뒤 평균 수익률과 달 수."""
    if x is None or tg is None: return None
    xs = x.shift(lag, freq="ME") if lag else x
    j = pd.DataFrame({"x": xs}).join(tg, how="inner").dropna(subset=["x", "f126"])
    if edges is None:
        pr = []
        v = j["x"].values
        for i in range(len(v)):
            prev = v[:i]
            pr.append((prev < v[i]).mean() * 100 if len(prev) >= MIN_PRIOR else np.nan)
        j["k"] = pr; j = j.dropna(subset=["k"]); col = "k"; edges = [0, 10, 30, 50, 70, 90, 100.0001]
    else:
        col = "x"
    out = []
    for a, b in zip(edges[:-1], edges[1:]):
        m = j[(j[col] >= a) & (j[col] < b)]
        out.append(dict(lo=a, hi=round(min(b, 100), 0) if b > 100 else b, n=int(len(m)), f126=None if not len(m) else round(float(m["f126"].mean()) * 100, 1),
                        f252=None if not len(m["f252"].dropna()) else round(float(m["f252"].dropna().mean()) * 100, 1)))
    return out

# ---------------- 화면용 ----------------
def _fmt_now(sid, x, extra):
    v = float(x.iloc[-1]); when = x.index[-1].strftime("%Y-%m")
    if sid in ("naaim", "fg", "breadth") and isinstance(extra, pd.Series) and len(extra.dropna()):
        e = extra.dropna(); v = float(e.iloc[-1]); x = e                  # 화면의 '지금'은 월말 값이 아니라 마지막 관측일 값
    if sid == "aaii" and extra is not None and len(extra):
        last = extra.iloc[-1]; d = extra.index[-1].strftime("%m-%d")
        return dict(value=round(v, 1), asof=extra.index[-1].strftime("%Y-%m-%d"),
                    text=f"{d} 조사: 강세 {last['bull']*100:.0f}% · 중립 {last['neutral']*100:.0f}% · 약세 {last['bear']*100:.0f}% → 강세:약세 {v:.0f}:{100-v:.0f}")
    if sid == "pc" and extra is not None and len(extra):
        pc = float(extra.iloc[-10:].mean())
        return dict(value=round(v, 1), asof=extra.index[-1].strftime("%Y-%m-%d"), text=f"최근 10거래일 주식 풋/콜 {pc:.2f} → 콜:풋 {v:.0f}:{100-v:.0f}")
    if sid == "margin":
        return dict(value=round(v, 1), asof=when, text=f"{when} 신용 융자 잔고 1년 전보다 {v:+.1f}%")
    if sid == "mich":
        return dict(value=round(v, 1), asof=when, text=f"{when} {v:.1f}")
    if sid == "naaim":
        return dict(value=round(v, 1), asof=x.index[-1].strftime("%Y-%m-%d"), text=f"주식 노출 {v:.0f}%")
    if sid == "breadth":
        return dict(value=round(v, 1), asof=x.index[-1].strftime("%Y-%m-%d"), text=f"49개 업종 중 {v:.0f}%가 200일 평균 위")
    return dict(value=round(v, 1), asof=x.index[-1].strftime("%Y-%m-%d"), text=f"{v:.0f}")

def _side_now(x, kind):
    sig, thr = _rule(x, kind)
    sig = sig.dropna()
    return None if not len(sig) else bool(sig.iloc[-1] > 0.5), (None if not len(thr.dropna()) else float(thr.dropna().iloc[-1]))

def build(save=True, val_sent=None, val_semi=None):
    """매일 실행: 지금 값과 켜짐 여부 + 저장된 검증 결과(docs/sentiment_result.json)를 붙인다. 검증은 매일 다시 하지 않는다."""
    vpath = os.path.join(S.ROOT, "docs", "sentiment_result.json")
    V = json.load(open(vpath)) if os.path.exists(vpath) else {}
    vs = val_sent if val_sent is not None else V.get("sent", {}); vm = val_semi if val_semi is not None else V.get("semi", {})
    src = sent_series(); items = []
    for sid, nm, fixed, lag in SENT:
        x, how, extra = src[sid]
        it = dict(id=sid, name=nm, source=how, lag=lag, sigs=[])
        if x is None or not len(x): it["missing"] = True; items.append(it); continue
        x_now = x if sid in ("aaii", "pc", "naaim", "breadth", "fg") else x
        it.update(_fmt_now(sid, x_now, extra))
        for kind in KINDS:
            if kind[0] == "fix" and not fixed: continue
            key = f"{sid}_{kind[0]}_{kind[1]}"; v = vs.get(key, {})
            on, thr = _side_now(x, kind)
            sg = dict(key=key, kind=kind[0], side=kind[1], on=on, thr=None if thr is None else round(thr, 1), passed=bool(v.get("passed")))
            for k in ("mean_on", "mean_off", "stat", "p", "n", "n_on", "since", "until"):
                if v.get(k) is not None: sg[k] = round(v[k] * 100, 1) if k in ("mean_on", "mean_off", "stat") else v[k]
            it["sigs"].append(sg)
        it["passed"] = any(s["passed"] for s in it["sigs"])
        it["on_passed"] = [s["key"] for s in it["sigs"] if s["passed"] and s["on"]]
        items.append(it)
    items.sort(key=lambda it: (not it.get("passed"), not bool(it.get("on_passed")), [s[0] for s in SENT].index(it["id"])))
    ssrc = semi_series(); semis = []
    for sid, nm in SEMI:
        x, how = ssrc[sid]
        it = dict(id=sid, name=nm, source=how, sigs=[])
        if x is None or not len(x): it["missing"] = True; semis.append(it); continue
        it.update(value=round(float(x.iloc[-1]), 1), asof=x.index[-1].strftime("%Y-%m"))
        for kind in SEMI_KINDS:
            key = f"semi_{sid}_{kind[0]}{kind[1]}"; v = vm.get(key, {})
            if kind[0] == "up":
                on = bool(x.iloc[-1] - x.iloc[-4] > 0) if len(x) > 4 else None; thr = None
            else:
                on, thr = _side_now(x, kind)
            sg = dict(key=key, name=SEMI_KIND_NAME[kind], on=on, thr=None if thr is None else round(thr, 1), passed=bool(v.get("passed")))
            for k in ("mean_on", "mean_off", "stat", "p", "n", "n_on", "since", "until"):
                if v.get(k) is not None: sg[k] = round(v[k] * 100, 1) if k in ("mean_on", "mean_off", "stat") else v[k]
            it["sigs"].append(sg)
        it["passed"] = any(s["passed"] for s in it["sigs"])
        it["on_passed"] = [s["key"] for s in it["sigs"] if s["passed"] and s["on"]]
        semis.append(it)
    out = dict(asof=S.ASOF.strftime("%Y-%m-%d"), items=items, semis=semis, plan="docs/sentiment_plan.md", result="docs/sentiment_result.md",
               target="6개월 뒤 S&P500 수익률", semi_target="6개월 뒤 반도체지수(SOX) 수익률", answer=V.get("answer"))
    if save: json.dump(out, open(os.path.join(S.OUT, "macro_sent.json"), "w"), ensure_ascii=False, indent=1, default=float)
    return out

if __name__ == "__main__":
    o = build()
    for it in o["items"]: print(it["id"], it.get("text"), [(s["key"], s["on"], s["passed"]) for s in it["sigs"]])
    for it in o["semis"]: print(it["id"], it.get("value"), [(s["key"], s["on"], s["passed"]) for s in it["sigs"]])
