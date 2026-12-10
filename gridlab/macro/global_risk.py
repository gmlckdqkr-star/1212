"""세계 위험 신호: 금리차 역전·역전 뒤 풀림·급등 신호(신용·달러·유가·곡물·비료·원화)·지정학 위험.
검증 방법은 결과를 보기 전에 docs/global_risk_plan.md 에 적었다. 여기 숫자(문턱·대상·기준)를 결과를 보고 바꾸지 말 것.
대상: 월말마다 그 뒤 252거래일 안에 S&P500 종가가 그 월말보다 20% 이상 낮아진 적이 있는지('급락')."""
import json, os, sys
import numpy as np, pandas as pd
from .. import settings as S
from .load import fred, yf

H = 252; DROP = 0.80; MIN_HIST = 120; Q = 0.90
NULL_N = 1000; NULL_SEED = 11; NULL_GAP = 24
FAKE_N = 200; FAKE_SEED = 7

# ---------------- 자료 ----------------
def _m(s):
    """월평균. 끝나지 않은 달(일간 자료의 이번 달)은 뺀다: 검증은 다 끝난 달의 평균을 한 달 늦춰 썼으므로 화면의 '지금'도 마지막으로 끝난 달로 본다."""
    if s is None or len(s) == 0: return None
    m = s.resample("ME").mean().dropna()
    return m[m.index <= S.ASOF]

def _splice(new, old, min_corr=0.95):
    """새 월평균 계열 앞에 옛 월평균 계열을 잇는다(겹치는 기간 상관 0.95 이상일 때만, 값은 그대로)."""
    if new is None: return None, None
    if old is None or len(old) == 0: return new, None
    both = pd.DataFrame({"o": old, "n": new}).dropna()
    if len(both) < 24: return new, None
    c = float(both["o"].corr(both["n"]))
    if c < min_corr: return new, dict(corr=round(c, 3), used=False)
    head = old[old.index < new.index[0]]
    return pd.concat([head, new]), dict(corr=round(c, 3), used=True, since=int(head.index[0].year) if len(head) else int(new.index[0].year))

def _diff(a, b):
    a = _m(a); b = _m(b)
    return None if a is None or b is None else (a - b).dropna()

def _gpr():
    f = os.path.join(S.DATA, "gpr.xls")
    if not os.path.exists(f): return None, None
    x = pd.read_excel(f)
    dc = x.columns[0]; x[dc] = pd.to_datetime(x[dc], errors="coerce"); x = x.dropna(subset=[dc]).set_index(dc)
    for col, lab in (("GPRH", "GPRH"), ("GPR", "GPR")):
        if col in x.columns:
            s = pd.to_numeric(x[col], errors="coerce").dropna()
            if len(s) > MIN_HIST:
                s.index = s.index + pd.offsets.MonthEnd(0)
                return s.loc[:S.ASOF], lab
    return None, None

def _sources():
    """신호 이름 → (월평균 계열, 출처 설명)."""
    out = {}
    c3, i3 = _splice(_m(fred("T10Y3M")), _diff(fred("GS10"), fred("TB3MS")))
    out["curve3m"] = (c3, "FRED T10Y3M" + (f", {i3['since']}~ GS10−TB3MS 이음(상관 {i3['corr']})" if i3 and i3.get("used") else ""))
    c2, i2 = _splice(_m(fred("T10Y2Y")), _diff(fred("GS10"), fred("GS2")))
    out["curve2y"] = (c2, "FRED T10Y2Y" + (f", {i2['since']}~ GS10−GS2 이음(상관 {i2['corr']})" if i2 and i2.get("used") else ""))
    bo = _diff(fred("BAA"), fred("GS10"))
    cb, ib = _splice(_m(fred("BAA10Y")), bo)
    out["credit"] = (cb, "FRED BAA10Y" + (f", {ib['since']}~ BAA−GS10 이음(상관 {ib['corr']})" if ib and ib.get("used") else ""))
    dx = yf("DX-Y.NYB")
    out["dollar"] = (None if dx is None else _m(dx["Close"]), "야후 DX-Y.NYB")
    co, io_ = _splice(_m(fred("DCOILWTICO")), _m(fred("WTISPLC")))
    out["oil"] = (co, "FRED DCOILWTICO" + (f", {io_['since']}~ WTISPLC 이음(상관 {io_['corr']})" if io_ and io_.get("used") else ""))
    out["grain"] = (_m(fred("WPU012")), "FRED WPU012(생산자물가 곡물)")
    out["fert"] = (_m(fred("WPU0652")), "FRED WPU0652(생산자물가 비료 원료)")
    g, gl = _gpr()
    out["gpr"] = (g, f"Caldara·Iacoviello 지정학 위험 지수 {gl}" if gl else "지정학 위험 지수")
    out["krw"] = (_m(fred("DEXKOUS")), "FRED DEXKOUS(원/달러)")
    return out

# ---------------- 신호(켜짐 1 / 꺼짐 0 / 없음 NaN), 한 달 늦추기 전 ----------------
def _pct_chg(s, k): return (s / s.shift(k) - 1) * 100

def _jump(x):
    """x가 그 달 '이전' 자료의 90번째 백분위 이상이면 켜짐. 이전 자료 120개월 미만이면 없음."""
    v = x.values; out = np.full(len(v), np.nan); thr = np.full(len(v), np.nan)
    for i in range(len(v)):
        if not np.isfinite(v[i]): continue
        prev = v[:i][np.isfinite(v[:i])]
        if len(prev) < MIN_HIST: continue
        thr[i] = np.quantile(prev, Q); out[i] = float(v[i] >= thr[i])
    return pd.Series(out, index=x.index), pd.Series(thr, index=x.index)

def _uninv(s):
    neg = (s < 0).astype(float)
    cnt = neg.shift(1).rolling(12).sum()
    sig = ((s >= 0) & (cnt >= 3)).astype(float)
    sig[cnt.isna() | s.isna()] = np.nan
    return sig

SPEC = [  # id, 화면 이름, 출처 키, 종류
    ("curve_inv", "장단기 금리차 역전(10년-3개월)", "curve3m", "inv"),
    ("curve_uninv_3m", "역전 뒤 풀림(10년-3개월)", "curve3m", "uninv"),
    ("curve_uninv_2y", "역전 뒤 풀림(10년-2년)", "curve2y", "uninv"),
    ("credit_jump", "신용 스프레드 급등(Baa-10년)", "credit", ("chg", 6)),
    ("dollar_jump", "달러 급등(DXY)", "dollar", ("pct", 12)),
    ("oil_jump", "유가 급등(WTI)", "oil", ("pct", 12)),
    ("grain_jump", "곡물값 급등", "grain", ("pct", 12)),
    ("fert_jump", "비료값 급등", "fert", ("pct", 12)),
    ("gpr_high", "전쟁·지정학 위험 높음", "gpr", "level"),
    ("krw_drop", "원화 급락(신흥국 위기 번짐)", "krw", ("pct", 12)),
]

def signals():
    src = _sources(); out = {}
    for sid, name, key, kind in SPEC:
        s, how = src.get(key, (None, ""))
        if s is None or len(s) < 24:
            out[sid] = dict(name=name, source=how, sig=None); continue
        thr = None
        if kind == "inv": sig = (s < 0).astype(float); x = s
        elif kind == "uninv": sig = _uninv(s); x = s
        elif kind == "level": x = s; sig, thr = _jump(s)
        else:
            x = (s - s.shift(kind[1])) if kind[0] == "chg" else _pct_chg(s, kind[1])
            sig, thr = _jump(x.dropna())
        out[sid] = dict(name=name, source=how, sig=sig.dropna(), x=x.dropna(), thr=None if thr is None else thr.dropna(), raw=s, kind=kind)
    return out

# ---------------- 대상 ----------------
def target():
    e = yf("^GSPC")
    if e is None: return None
    c = e["Close"].dropna(); v = c.values; n = len(v)
    me = c.groupby(c.index.to_period("M")).tail(1)
    pos = c.index.get_indexer(me.index)
    crash = []; fwd = []
    for i in pos:
        if i + H >= n: crash.append(np.nan); fwd.append(np.nan); continue
        crash.append(float(v[i + 1:i + H + 1].min() / v[i] <= DROP)); fwd.append(v[i + H] / v[i] - 1)
    idx = me.index.to_period("M").to_timestamp() + pd.offsets.MonthEnd(0)
    return pd.DataFrame({"crash": crash, "fwd": fwd}, index=idx)

# ---------------- 검증 ----------------
def _episodes(on, gap=6):
    k = 0; off = gap
    for b in on:
        if b:
            if off >= gap: k += 1
            off = 0
        else: off += 1
    return k

def ages(on, gap=6):
    """켜진 달마다 그 켜짐 구간이 처음 켜진 달부터 몇 달째인지(처음 = 0). 꺼진 달은 -1.
    구간 규칙은 _episodes와 같다: 꺼진 달이 gap개월 이상 이어져야 다음 켜짐이 새 구간(docs/signal_age_plan.md)."""
    on = np.asarray(on, bool); out = np.full(len(on), -1, int); start = None; off = gap
    for i, b in enumerate(on):
        if b:
            if start is None or off >= gap: start = i
            out[i] = i - start; off = 0
        else: off += 1
    return out

def _stat(on, y):
    if on.sum() == 0 or (~on).sum() == 0: return np.nan
    return y[on].mean() - y[~on].mean()

def evaluate(on, y, fwd=None, dates=None, null_seed=NULL_SEED, null_n=NULL_N):
    on = np.asarray(on, bool); y = np.asarray(y, float); n = len(y)
    r = dict(n=int(n), n_on=int(on.sum()), episodes=_episodes(on))
    r["rate_on"] = float(y[on].mean()) if on.any() else None
    r["rate_off"] = float(y[~on].mean()) if (~on).any() else None
    r["base"] = float(y.mean()) if n else None
    st = _stat(on, y); r["diff"] = None if not np.isfinite(st) else float(st)
    p = None
    if np.isfinite(st) and n > 2 * NULL_GAP + 10:
        rng = np.random.default_rng(null_seed); ks = rng.integers(NULL_GAP, n - NULL_GAP, null_n)
        nul = np.array([_stat(np.roll(on, k), y) for k in ks]); nul = nul[np.isfinite(nul)]
        p = float((nul >= st).mean()) if len(nul) else None
    r["p"] = p
    half = n // 2; hv = []
    for a, b in ((0, half), (half, n)):
        o2, y2 = on[a:b], y[a:b]
        h = dict(n_on=int(o2.sum()), rate_on=float(y2[o2].mean()) if o2.any() else None, rate_off=float(y2[~o2].mean()) if (~o2).any() else None)
        if dates is not None: h.update(since=str(dates[a].year), until=str(dates[b - 1].year))
        hv.append(h)
    r["halves"] = hv
    if fwd is not None:
        f = np.asarray(fwd, float)
        r["fwd_on"] = float(np.nanmean(f[on])) if on.any() else None; r["fwd_off"] = float(np.nanmean(f[~on])) if (~on).any() else None
    c1 = n >= 360 and r["n_on"] >= 24 and r["episodes"] >= 3
    c2 = p is not None and p < 0.05
    c3 = all(h["n_on"] >= 6 and h["rate_on"] is not None and h["rate_off"] is not None and h["rate_on"] > h["rate_off"] for h in hv)
    c4 = r["base"] is not None and r["base"] > 0 and r["rate_on"] is not None and r["rate_on"] >= 1.5 * r["base"]
    r["checks"] = dict(sample=bool(c1), null=bool(c2), halves=bool(c3), size=bool(c4))
    r["passed"] = bool(c1 and c2 and c3 and c4)
    return r

def validate(sigs=None, tg=None):
    sigs = sigs or signals(); tg = tg if tg is not None else target(); res = {}
    for sid, d in sigs.items():
        if d.get("sig") is None or tg is None: res[sid] = dict(passed=False, missing=True); continue
        s = d["sig"].shift(1, freq="ME") if len(d["sig"]) else d["sig"]          # 한 달 늦춰 씀(발표 시차)
        j = pd.DataFrame({"on": s}).join(tg, how="inner").dropna(subset=["on", "crash"])
        if len(j) < 24: res[sid] = dict(passed=False, missing=True); continue
        r = evaluate(j["on"].values > 0.5, j["crash"].values, j["fwd"].values, list(j.index))
        r.update(since=str(j.index[0].year), until=j.index[-1].strftime("%Y-%m"))
        res[sid] = r
    return res

def fake_check(tg=None, share=0.15, run=6.0):
    """실제와 비슷하게 오래 켜졌다 꺼지는 무작위 신호(마르코프)를 같은 기준에 넣어 틀린 통과 비율을 잰다."""
    tg = tg if tg is not None else target()
    y = tg["crash"].dropna(); y = y[y.index >= "1955-01-01"].values
    rng = np.random.default_rng(FAKE_SEED); p_off = 1 / run; p_on = p_off * share / (1 - share); passed = 0
    for k in range(FAKE_N):
        on = np.zeros(len(y), bool); st = rng.random() < share
        for i in range(len(y)):
            st = (rng.random() >= p_off) if st else (rng.random() < p_on); on[i] = st
        passed += evaluate(on, y, null_seed=1000 + k, null_n=300)["passed"]
    return dict(n=FAKE_N, passed=int(passed), rate=round(passed / FAKE_N, 3))

# ---------------- 화면용 ----------------
def _now_text(d):
    x = d["x"]; v = float(x.iloc[-1]); kind = d["kind"]; when = x.index[-1].strftime("%Y-%m")
    if kind in ("inv", "uninv"):
        neg = int((x.iloc[-13:-1] < 0).sum()) if len(x) > 13 else None
        t = f"{when} 평균 {v:+.2f}%p"
        if kind == "uninv" and neg is not None: t += f", 직전 12개월 중 역전 {neg}개월"
        return t
    thr = d["thr"]; th = None if thr is None or len(thr) == 0 else float(thr.iloc[-1])
    if kind == "level": return f"{when} {v:.0f}" + (f" (켜지는 기준 {th:.0f} 이상)" if th is not None else "")
    unit = "%p" if kind[0] == "chg" else "%"
    per = f"{kind[1]}개월 변화"
    return f"{when}까지 {per} {v:+.1f}{unit}" + (f" (켜지는 기준 {th:+.1f}{unit} 이상)" if th is not None else "")

# 켜진 지 오래되면 약해지나(docs/signal_age_plan.md, 결과 docs/signal_age_result.md, 2026-12-10 한 번 검증해 고정).
# 판정 A = 오래돼도 유효(켜진 지 6개월 이상 된 달도 원래 통과 기준 넷을 만족). early/late = 0~5개월째·6개월째 이상 켜진 달의 1년 안 급락 비율(%).
AGE_CHECK = {
    "oil_jump": dict(verdict="A", early=25, late=44, n_late=55, ep_late=7),
    "grain_jump": dict(verdict="A", early=8, late=55, n_late=51, ep_late=6),
}

def _on_since(sig):
    """지금 켜져 있으면 이번 켜짐 구간이 처음 켜진 달과 지난 개월 수(구간 규칙은 ages와 같음). 꺼져 있으면 None."""
    full = sig.asfreq("ME"); on = full.fillna(0).values > 0.5
    if not len(on) or not on[-1]: return None
    a = int(ages(on)[-1])
    return dict(on_since=full.index[len(full) - 1 - a].strftime("%Y-%m"), age_m=a)

def build(save=True):
    sigs = signals(); tg = target(); val = validate(sigs, tg)
    items = []
    for sid, name, key, kind in SPEC:
        d = sigs[sid]; v = val.get(sid, {})
        it = dict(id=sid, name=name, source=d.get("source"), passed=bool(v.get("passed")))
        if d.get("sig") is not None and len(d["sig"]):
            it.update(on=bool(d["sig"].iloc[-1] > 0.5), asof=d["sig"].index[-1].strftime("%Y-%m"), now=_now_text(d))
            if it["on"]: it.update(_on_since(d["sig"]) or {})
        else: it.update(on=None, missing=True)
        for k in ("rate_on", "rate_off", "base", "fwd_on", "fwd_off"):
            if v.get(k) is not None: it[k] = int(round(v[k] * 100))
        for k in ("n", "n_on", "episodes", "p", "since", "until", "checks", "halves"):
            if k in v: it[k] = v[k]
        if sid in AGE_CHECK: it["age_check"] = AGE_CHECK[sid]
        items.append(it)
    items.sort(key=lambda it: (not it["passed"], not bool(it.get("on")), SPEC.index(next(s for s in SPEC if s[0] == it["id"]))))
    out = dict(asof=S.ASOF.strftime("%Y-%m-%d"), items=items, target="1년 안에 S&P500이 20% 이상 하락", plan="docs/global_risk_plan.md")
    if save: json.dump(out, open(os.path.join(S.OUT, "macro_global.json"), "w"), ensure_ascii=False, indent=1, default=float)
    return out

if __name__ == "__main__":
    o = build()
    if "--validate" in sys.argv:
        o["fake_check"] = fake_check()
        dst = sys.argv[sys.argv.index("--validate") + 1] if len(sys.argv) > sys.argv.index("--validate") + 1 else "global_risk_result.json"
        json.dump(o, open(dst, "w"), ensure_ascii=False, indent=1, default=float)
    for it in o["items"]:
        print(it["id"], "PASS" if it["passed"] else "-", it.get("on"), it.get("rate_on"), it.get("rate_off"), it.get("base"), it.get("p"), it.get("n"), it.get("n_on"), it.get("episodes"), it.get("checks"), it.get("now"))
    if "fake_check" in o: print("fake", o["fake_check"])
