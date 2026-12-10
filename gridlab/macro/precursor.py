"""큰 하락 전조 신호(작은 흔들림·중간 충격·변동성 튐·신용 악화·겹침). 방법은 결과 전에 docs/precursor_plan.md에 적었다.
대상·통과 기준·가짜 대조는 세계 위험 신호(global_risk)와 같은 코드를 쓴다. 여기 숫자를 결과를 보고 바꾸지 말 것.
2026-12-10 실제 자료로 5개 모두 미통과(docs/precursor_result.md) → 매일 실행에는 연결하지 않았다. 다시 붙이려면 global_risk.build에서 items(passed_only=True)를 더하면 된다."""
import numpy as np, pandas as pd
from .load import yf
from . import global_risk as gr

SMALL = -0.015; W_SMALL = 63          # P1: 하루 −1.5% 이하, 최근 63거래일
MID = -0.05; MID_DAYS = 5             # P2: 5거래일 −5%
NEAR = 0.95; W_HI = 252               # 고점 근처: 직전 252거래일 최고의 95% 이상
V_SHORT, V_LONG = 21, 252             # P3
LOOK = 3                              # P5: 최근 3개월

SPEC = [
    ("pre_small", "작은 흔들림이 잦아짐(하루 −1.5% 이하인 날 수)"),
    ("pre_mid", "고점 근처에서 중간 충격(5일 −5%)"),
    ("pre_vol", "변동성이 갑자기 커짐"),
    ("pre_credit", "주가는 고점인데 신용은 나빠짐"),
    ("pre_stack", "전조가 둘 이상 겹침"),
]

def _month_end(s):
    me = s.groupby(s.index.to_period("M")).tail(1)
    out = pd.Series(me.values, index=me.index.to_period("M").to_timestamp() + pd.offsets.MonthEnd(0))
    return out

def signals():
    """id → dict(name, sig(월말 0/1), x(설명값), thr, kind). 가격 신호는 늦추지 않은 값, 신용은 이미 한 달 늦춘 값."""
    e = yf("^GSPC")
    if e is None: return {sid: dict(name=nm, sig=None) for sid, nm in SPEC}
    c = e["Close"].dropna(); r = c.pct_change(); lr = np.log(c).diff()
    small = (r <= SMALL).astype(float).rolling(W_SMALL).sum()
    r5 = c / c.shift(MID_DAYS) - 1
    mid_hit = (r5 <= MID).astype(float).rolling(W_SMALL).max()
    near = c >= NEAR * c.rolling(W_HI).max()
    vr = lr.rolling(V_SHORT).std() / lr.rolling(V_LONG).std()
    out = {}
    x1 = _month_end(small).dropna(); s1, t1 = gr._jump(x1)
    out["pre_small"] = dict(sig=s1.dropna(), x=x1, thr=t1.dropna(), kind="count")
    m2 = _month_end(mid_hit); n2 = _month_end(near.astype(float))
    s2 = ((m2 > 0.5) & (n2 > 0.5)).astype(float); s2[m2.isna() | _month_end(c.rolling(W_HI).max()).isna()] = np.nan
    out["pre_mid"] = dict(sig=s2.dropna(), x=_month_end(r5.rolling(W_SMALL).min()).dropna(), thr=None, kind="mid")
    x3 = _month_end(vr).dropna(); s3, t3 = gr._jump(x3)
    out["pre_vol"] = dict(sig=s3.dropna(), x=x3, thr=t3.dropna(), kind="ratio")
    cr = gr._sources().get("credit", (None, ""))[0]
    if cr is not None and len(cr) > 24:
        ch = (cr - cr.shift(12)).shift(1, freq="ME")                     # 한 달 늦춤
        j = pd.DataFrame({"ch": ch, "near": n2}).dropna()
        s4 = ((j["ch"] > 0) & (j["near"] > 0.5)).astype(float)
        out["pre_credit"] = dict(sig=s4, x=j["ch"], thr=None, kind="credit")
    else:
        out["pre_credit"] = dict(sig=None)
    parts = [out[k]["sig"] for k in ("pre_small", "pre_mid", "pre_vol", "pre_credit") if out[k].get("sig") is not None]
    df = pd.concat(parts, axis=1)
    ever = df.rolling(LOOK, min_periods=LOOK).max()                     # 최근 3개월에 한 번이라도 켜짐
    ok = df.notna().all(axis=1).astype(float).rolling(LOOK).min() == 1   # 최근 3개월 모두 신호가 정해진 달만
    s5 = (ever.sum(axis=1) >= 2).astype(float)[ok]
    out["pre_stack"] = dict(sig=s5, x=ever.sum(axis=1)[ok], thr=None, kind="stack")
    for sid, nm in SPEC: out[sid]["name"] = nm
    return out

def validate(sigs=None, tg=None):
    """세계 위험 신호와 같은 평가. 가격 신호는 이미 그 달 말에 아는 값이라 늦추지 않는다(신용은 signals에서 늦춤)."""
    sigs = sigs or signals(); tg = tg if tg is not None else gr.target(); res = {}
    for sid, d in sigs.items():
        if d.get("sig") is None or tg is None: res[sid] = dict(passed=False, missing=True); continue
        j = pd.DataFrame({"on": d["sig"]}).join(tg, how="inner").dropna(subset=["on", "crash"])
        if len(j) < 24: res[sid] = dict(passed=False, missing=True); continue
        rr = gr.evaluate(j["on"].values > 0.5, j["crash"].values, j["fwd"].values, list(j.index))
        rr.update(since=str(j.index[0].year), until=j.index[-1].strftime("%Y-%m"))
        res[sid] = rr
    return res

def now_text(d):
    x = d["x"]; v = float(x.iloc[-1]); when = x.index[-1].strftime("%Y-%m"); k = d["kind"]
    th = None if d.get("thr") is None or not len(d["thr"]) else float(d["thr"].iloc[-1])
    if k == "count": return f"{when} 말까지 63거래일 중 {v:.0f}일" + (f" (켜지는 기준 {th:.0f}일 이상)" if th is not None else "")
    if k == "ratio": return f"{when} 말 최근 한 달 흔들림이 1년 평균의 {v:.1f}배" + (f" (켜지는 기준 {th:.1f}배 이상)" if th is not None else "")
    if k == "mid": return f"{when} 말까지 석 달 중 가장 큰 5일 하락 {v * 100:+.1f}% (−5% 이하이고 고점 근처면 켜짐)"
    if k == "credit": return f"{when} 기준 Baa−10년 금리차 1년 변화 {v:+.2f}%p (넓어지고 주가가 고점 근처면 켜짐)"
    return f"{when} 말 최근 석 달에 켜진 전조 {v:.0f}개 (2개 이상이면 켜짐)"

def items(passed_only=True):
    """세계 위험 신호 칸에 더할 줄(global_risk.build 모양). 미리 정한 대로 통과한 것만."""
    sigs = signals(); val = validate(sigs); out = []
    for sid, nm in SPEC:
        d = sigs[sid]; v = val.get(sid, {})
        if passed_only and not v.get("passed"): continue
        it = dict(id=sid, name=nm, source="야후 ^GSPC 일별 종가" + (", FRED Baa−10년" if sid in ("pre_credit", "pre_stack") else ""), passed=bool(v.get("passed")), plan="docs/precursor_plan.md")
        if d.get("sig") is not None and len(d["sig"]):
            it.update(on=bool(d["sig"].iloc[-1] > 0.5), asof=d["sig"].index[-1].strftime("%Y-%m"), now=now_text(d))
        else: it.update(on=None, missing=True)
        for k in ("rate_on", "rate_off", "base", "fwd_on", "fwd_off"):
            if v.get(k) is not None: it[k] = int(round(v[k] * 100))
        for k in ("n", "n_on", "episodes", "p", "since", "until", "checks", "halves"):
            if k in v: it[k] = v[k]
        out.append(it)
    return out
