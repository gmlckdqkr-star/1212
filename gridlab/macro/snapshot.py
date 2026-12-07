"""미국 경제 스냅샷: 여섯 묶음 지표, 한 줄 총평, 국면 판정, 달라진 점, 과거 같은 국면, 다가오는 일정.
해석 문구는 고정된 틀과 과거 분포 백분위로만 만든다(뉴스·연준 발언 해석 없음)."""
import json, os, re
import numpy as np, pandas as pd
from .. import settings as S
from .load import fred, yf, pctile, cfg, stale_days
from . import recession

def _transform(s, it):
    if s is None or len(s) < 3: return None
    s = s * it.get("scale", 1.0)
    t = it["transform"]
    if t == "level": return s
    per = {"M": 12, "Q": 4, "W": 52}.get(it["freq"], 12)
    if t == "yoy": return (s / s.shift(per) - 1).dropna() * 100
    if t == "diff": return s.diff().dropna()
    return s

def _netliq():
    w = fred("WALCL"); t = fred("WTREGEN"); r = fred("RRPONTSYD")
    if w is None or t is None or r is None: return None
    df = pd.DataFrame({"w": w / 1e6, "t": t / 1e6}).dropna()
    rr = r.reindex(df.index.union(r.index)).ffill().reindex(df.index) / 1000.0
    return (df["w"] - df["t"] - rr.fillna(0)).dropna()

def _ref(d, freq):
    d = pd.Timestamp(d)
    if freq == "Q": return f"{d.year}년 {(d.month - 1) // 3 + 1}분기"
    if freq == "M": return f"{d.year}년 {d.month}월"
    return d.strftime("%Y-%m-%d")

def _series_pack(s):
    def ds(x, n):
        if len(x) > n: x = x.iloc[np.linspace(0, len(x) - 1, n).astype(int)]
        return [[d.strftime("%Y-%m-%d"), round(float(v), 3)] for d, v in x.items()]
    end = s.index[-1]
    return {"1y": ds(s.loc[end - pd.DateOffset(years=1):], 80), "5y": ds(s.loc[end - pd.DateOffset(years=5):], 120), "all": ds(s, 200)}

def items():
    C = cfg("indicators.yaml"); groups = []; flat = {}
    for g in C["groups"]:
        rows = []
        for it in g["items"]:
            try:
                s = _netliq() if it.get("derived") else _transform(fred(it["id"]), it)
                if s is None or len(s) < 3: rows.append(dict(id=it["id"], name=it["name"], missing=True)); continue
                v = float(s.iloc[-1]); prev = float(s.iloc[-2])
                d = s.diff().dropna(); z = float((v - prev) / d.std()) if len(d) > 10 and d.std() > 0 else 0.0
                k = 3 if it["freq"] in ("M", "Q") else (4 if it["freq"] == "W" else 21)
                ref_back = float(s.iloc[-1 - k]) if len(s) > k else prev
                dirn = "상승" if v > ref_back + 1e-9 else ("하락" if v < ref_back - 1e-9 else "보합")
                yoy = None
                if it["transform"] == "level" and it["freq"] != "D":
                    per = {"M": 12, "Q": 4, "W": 52}[it["freq"]]
                    yoy = None if len(s) <= per else round(v - float(s.iloc[-1 - per]), 2)
                elif it["freq"] == "D":
                    y1 = s.loc[: s.index[-1] - pd.DateOffset(years=1)]; yoy = None if len(y1) == 0 else round(v - float(y1.iloc[-1]), 2)
                row = dict(id=it["id"], name=it["name"], value=round(v, 2), unit=it["unit"], prev=round(prev, 2), change=round(v - prev, 2),
                           change_1y=yoy, pctile=None if pctile(s, v) is None else int(round(pctile(s, v))), pctile_from=str(s.index[0].year),
                           direction=dirn, ref_period=_ref(s.index[-1], it["freq"]), obs_date=s.index[-1].strftime("%Y-%m-%d"), z=round(z, 2),
                           series=_series_pack(s))
                rows.append(row); flat[it["id"]] = (row, s, it)
            except Exception as e:
                rows.append(dict(id=it["id"], name=it["name"], missing=True, error=type(e).__name__))
        groups.append(dict(id=g["id"], name=g["name"], items=rows))
    return groups, flat

def _word(p, hi, mid, lo, cut=(40, 60)):
    if p is None: return "판단 보류"
    return hi if p >= cut[1] else (lo if p < cut[0] else mid)

def headline(flat, rec):
    parts = []
    g = flat.get("A191RL1Q225SBEA"); c = flat.get("CFNAI")
    if g:
        gp = g[0]["pctile"]; parts.append(dict(axis="성장", state=_word(gp, "견조", "보통", "둔화"), evidence=f"GDP {g[0]['value']:+.1f}%"))
    p = flat.get("PCEPILFE") or flat.get("PCEPI")
    if p:
        v = p[0]["value"]; parts.append(dict(axis="물가", state="높음" if v >= 3 else ("보통" if v >= 2 else "낮음"), evidence=f"근원 PCE {v:.1f}%",
                                             rule="연준 목표 2% 기준: 3% 이상 높음, 2~3% 보통"))
    f = flat.get("DFEDTARU")
    if f:
        s = f[1]; ch6 = float(s.iloc[-1] - s.loc[: s.index[-1] - pd.DateOffset(months=6)].iloc[-1]) if len(s) > 200 else 0.0
        core = p[0]["value"] if p else None; real = None if core is None else f[0]["value"] - core
        st = "인상 중" if ch6 > 0 else ("인하 중" if ch6 < 0 else "동결")
        parts.append(dict(axis="정책", state=st, evidence=f"기준금리 {f[0]['value']:.2f}%" + ("" if real is None else f", 실질 {real:+.1f}%p")))
    m = flat.get("M2SL")
    if m:
        v = m[0]["value"]; st = "확대" if v >= 6 else ("완만 확대" if v >= 2 else ("정체" if v >= 0 else "축소"))
        parts.append(dict(axis="유동성", state=st, evidence=f"M2 {v:+.1f}%"))
    n = flat.get("NFCI"); b = flat.get("BAA10Y")
    if n or b:
        pp = [x[0]["pctile"] for x in (n, b) if x and x[0]["pctile"] is not None]
        avg = np.mean(pp) if pp else None
        parts.append(dict(axis="신용", state=_word(avg, "긴장", "보통", "양호", cut=(40, 75)), evidence=(f"NFCI {n[0]['value']:+.2f}" if n else f"Baa 스프레드 {b[0]['value']:.2f}%p")))
    text = ", ".join((f"연준 {x['state']}" if x["axis"] == "정책" else f"{x['axis']} {x['state']}") + f"({x['evidence']})" for x in parts)
    return text, parts

def _mom(s, k):
    if s is None or len(s) <= k: return None
    return float(s.iloc[-1] - s.iloc[-1 - k])

def regime_series(asof=None):
    """월별 국면(성장·물가 모멘텀). 발표 시차만큼 늦춘 값만 쓴다(그 달에 실제로 알 수 있던 값)."""
    ip = fred("INDPRO", asof); cp = fred("CPILFESL", asof)
    if ip is None or cp is None: return None
    def lagged(s, lag_days):
        s = s.copy(); s.index = s.index + pd.offsets.MonthEnd(0) + pd.Timedelta(days=lag_days)
        return s.resample("ME").last().ffill()
    ipy = lagged((ip / ip.shift(12) - 1) * 100, 17); cpy = lagged((cp / cp.shift(12) - 1) * 100, 14)
    df = pd.DataFrame({"g": ipy, "i": cpy}).dropna()
    df["g_up"] = df["g"] > df["g"].shift(3); df["i_up"] = df["i"] > df["i"].shift(3)
    df = df.iloc[3:]
    df["quad"] = np.where(df["g_up"], "성장 가속", "성장 감속") + "·" + np.where(df["i_up"], "물가 가속", "물가 감속")
    return df

def past_regimes(df):
    if df is None or len(df) < 60: return None
    q = df["quad"].iloc[-1]; months = df.index[df["quad"] == q][:-1]
    rows = []
    for nm, t in (("S&P500", "^GSPC"), ("나스닥100", "^NDX"), ("반도체", "^SOX")):
        e = yf(t)
        if e is None: continue
        c = e["Close"].resample("ME").last()
        r = {}
        for h in (3, 6, 12):
            fwd = (c.shift(-h) / c - 1) * 100
            v = fwd.reindex(months).dropna()
            v = v[v.index <= S.ASOF - pd.DateOffset(months=h)]
            r[f"h{h}"] = dict(median=None if len(v) == 0 else round(float(v.median()), 1), up=None if len(v) == 0 else int(round((v > 0).mean() * 100)),
                              n=int(len(v)), small=len(v) < 5)
        rows.append(dict(asset=nm, **r))
    return dict(quadrant=q, since=str(df.index[0].year), rows=rows, note="그 달에 실제로 발표돼 있던 값만으로 국면을 판정했습니다(발표 시차 반영).")

def calendar():
    ev = []; today = S.ASOF
    def add(d, e, src, stale=False):
        if d >= today - pd.Timedelta(days=1): ev.append(dict(date=d.strftime("%Y-%m-%d"), event=e, source=src, stale=stale))
    f = os.path.join(S.DATA, "cal_fomc.html")
    if os.path.exists(f):
        h = open(f, encoding="utf-8", errors="ignore").read()
        parts = re.split(r"(\d{4}) FOMC Meetings", h)
        for yr, yb in zip(parts[1::2], parts[2::2]):
            for mo, days in re.findall(r'fomc-meeting__month[^>]*>\s*<strong>([A-Za-z/]+)</strong>.*?fomc-meeting__date[^>]*>\s*([\d\-–]+)', yb, flags=re.S):
                try:
                    d = pd.Timestamp(f"{mo.split('/')[-1][:3]} {re.split(r'[-–]', days)[-1]} {yr}")
                    add(d, "FOMC 결과 발표", "연준")
                except Exception:
                    pass
    f = os.path.join(S.DATA, "cal_bea.html")
    if os.path.exists(f):
        h = open(f, encoding="utf-8", errors="ignore").read()
        txt = re.sub(r"<[^>]+>", " ", h); txt = re.sub(r"\s+", " ", txt)
        for m in re.finditer(r"([A-Z][a-z]+ \d{1,2})\s+\d{1,2}:\d{2} [AP]M\s+[A-Za-z ]*?(GDP|Personal Income and Outlays)[^A-Z]{0,80}", txt):
            try:
                d = pd.Timestamp(f"{m.group(1)} {today.year}")
                if d < today - pd.Timedelta(days=30): d = d + pd.DateOffset(years=1)
                add(d, "GDP 발표" if m.group(2) == "GDP" else "개인소득·PCE 물가", "BEA")
            except Exception:
                pass
    man = cfg("calendar_manual.yaml"); upd = man.get("updated")
    future = [e for e in man.get("events") or [] if pd.Timestamp(e["date"]) >= today]
    stale = upd is None or (today - pd.Timestamp(str(upd))).days > 60 or len(future) < 3
    for e in future: add(pd.Timestamp(e["date"]), e["event"], e.get("source", "수동"), stale)
    ev = sorted({(e["date"], e["event"]): e for e in ev}.values(), key=lambda e: e["date"])[:12]
    return ev, stale

def build():
    groups, flat = items()
    rec = None
    try: rec = recession.run()
    except Exception: rec = None
    text, parts = headline(flat, rec)
    rs = regime_series()
    reg = dict()
    if rs is not None and len(rs):
        last = rs.iloc[-1]; reg.update(quadrant=last["quad"], growth_mom="가속" if last["g_up"] else "감속", infl_mom="가속" if last["i_up"] else "감속",
                                      basis="산업생산 전년비와 근원 CPI 전년비의 3개월 전 대비 변화")
    for x in parts:
        if x["axis"] == "정책": reg["policy"] = x["state"]
        if x["axis"] == "유동성": reg["liquidity"] = x["state"]
        if x["axis"] == "신용": reg["credit"] = x["state"]
    sahm = flat.get("SAHMREALTIME"); curve = flat.get("T10Y3M")
    reg["recession"] = dict(probit=None if rec is None else int(round(rec["p_now"] * 100)), probit_adopted=None if rec is None else rec["adopted"],
                            sahm=None if not sahm else sahm[0]["value"], sahm_trigger=bool(sahm and sahm[0]["value"] >= 0.5),
                            curve_10y3m=None if not curve else curve[0]["value"],
                            note="앞으로 12개월 안 침체 확률(금리차·Baa 스프레드·실업률 변화·금융여건 프로빗). 삼의 법칙 0.5 이상이면 침체 신호.")
    recent = [(r, s, it) for r, s, it in flat.values() if stale_days(r["obs_date"]) is not None and (S.ASOF - pd.Timestamp(r["obs_date"])).days <= 45]
    recent.sort(key=lambda x: -abs(x[0]["z"]))
    changes = [dict(text=f"{r['name']} {r['value']}{r['unit']} (직전 {r['prev']}{r['unit']}, 변화가 과거 변동폭의 {abs(r['z']):.1f}배)", sigma=abs(r["z"]), id=r["id"])
               for r, s, it in recent if abs(r["z"]) >= 1.0][:5]
    cal, cal_stale = calendar()
    out = dict(asof=S.ASOF.strftime("%Y-%m-%d"), headline=text, headline_parts=parts, regime=reg, changes=changes, groups=groups,
               past_regimes=past_regimes(rs), calendar=cal, calendar_stale=cal_stale)
    if rec is not None:
        out["recession_model"] = {k: v for k, v in rec.items() if k != "history"}
    json.dump(out, open(os.path.join(S.OUT, "macro_econ.json"), "w"), ensure_ascii=False, indent=1, default=float)
    return out
