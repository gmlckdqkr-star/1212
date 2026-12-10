"""주요 기업 재무(화면 표시 전용, 계산에는 쓰지 않음).

출처: 미국 증권거래위원회(SEC) EDGAR 공시 원자료(companyfacts) + 야후 종가. 전망치·AI 없음.
  · 분기 값: 3개월짜리 공시값. 4분기는 연간 값에서 앞 세 분기를 뺀다.
  · 같은 기간이 여러 번 공시됐으면 가장 나중 공시값(정정 반영).
  · 주당순이익은 공시일 뒤에 있었던 주식분할만큼 나눠 지금 주식 수 기준으로 맞춘다(야후 분할 기록).
  · 후행 PER = 종가 ÷ 최근 4개 분기 희석 주당순이익 합. 과거 PER은 그때까지 공시된 실적만 쓴다.
"""
import json, os
import numpy as np, pandas as pd
from .. import settings as S
from .load import yf, cfg

REV = ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet"]
NI = ["NetIncomeLoss", "ProfitLoss", "NetIncomeLossAvailableToCommonStockholdersBasic"]
OP = ["OperatingIncomeLoss"]; EPS = ["EarningsPerShareDiluted"]; SH = ["WeightedAverageNumberOfDilutedSharesOutstanding"]

def _quarters(facts, tags, splits=None, mode=None):
    """→ DataFrame(index=분기 끝, v=값, filed=처음 공시된 날). 값은 가장 나중 공시값. mode: 'eps'면 분할만큼 나누고 'shares'면 곱한다."""
    best, first = {}, {}
    for k, tg in enumerate(tags):
        for x in facts.get(tg, []):
            if x.get("val") is None or not x.get("start") or not x.get("filed"): continue
            key = (x["start"], x["end"])
            if key not in best or (x["filed"], -k) > (best[key][1], -best[key][2]): best[key] = (float(x["val"]), x["filed"], k)
            first[key] = min(first.get(key, x["filed"]), x["filed"])          # 처음 공시된 날 = 그 값이 알려진 날
    def adj(v, filed):
        if not splits or mode is None: return v
        r = 1.0
        for d, ratio in splits:
            if d > filed: r *= ratio
        return v / r if mode == "eps" else v * r
    q, fy = {}, []
    for (s, e), (v, f, _) in best.items():
        n = (pd.Timestamp(e) - pd.Timestamp(s)).days
        if 80 <= n <= 100: q[e] = (adj(v, f), first[(s, e)])
        elif 350 <= n <= 380: fy.append((s, e, adj(v, f), first[(s, e)]))
    for s, e, v, f in fy:
        if e in q: continue
        if mode == "shares": q[e] = (v, f); continue          # 주식 수(가중평균)는 연간 값을 4분기 값으로 쓴다
        ins = [q[k][0] for k in q if s < k and (pd.Timestamp(e) - pd.Timestamp(k)).days > 60 and (pd.Timestamp(k) - pd.Timestamp(s)).days > 60]
        if len(ins) == 3: q[e] = (v - sum(ins), f)            # 4분기 = 연간 − 앞 세 분기
    if not q: return pd.DataFrame(columns=["v", "filed"])
    d = pd.DataFrame.from_dict(q, orient="index", columns=["v", "filed"]); d.index = pd.to_datetime(d.index)
    return d.sort_index()

def _ttm(d):
    """연속한 4개 분기 합(중간에 분기가 빠지면 비움)."""
    if len(d) < 4: return pd.Series(dtype=float)
    s = d["v"].rolling(4).sum()
    span = pd.Series(d.index, index=d.index).diff(3).dt.days
    return s[(span >= 255) & (span <= 295)]

def _yoy(s):
    """1년 전(±20일) 값 대비 증가율(%)."""
    out = {}
    for t, v in s.items():
        p = s[(s.index >= t - pd.Timedelta(days=385)) & (s.index <= t - pd.Timedelta(days=345))]
        if len(p) and p.iloc[-1] > 0: out[t] = (v / p.iloc[-1] - 1) * 100
    return pd.Series(out, dtype=float)

N_Q = 100          # 차트에 싣는 분기 수의 위쪽 한계(25년). 공시 자료(대개 2009년 이후)가 있는 만큼 다 싣는다.

def _pts(s, digits=1, n=N_Q):
    s = s.dropna().tail(n)
    return [[d.strftime("%Y-%m-%d"), round(float(v), digits)] for d, v in s.items()]

def one(t, name):
    f = os.path.join(S.DATA, f"edgar_{t}.json")
    if not os.path.exists(f): return None
    facts = json.load(open(f))["facts"]
    px = yf(t)
    splits = []
    if px is not None and "Stock Splits" in px.columns:
        sp = px["Stock Splits"]; splits = [(d.strftime("%Y-%m-%d"), float(r)) for d, r in sp[sp > 0].items()]
    rev = _quarters(facts, REV); op = _quarters(facts, OP); ni = _quarters(facts, NI)
    eps = _quarters(facts, EPS, splits, "eps"); sh = _quarters(facts, SH, splits, "shares")
    if len(rev) < 8: return None
    if len(eps) and len(sh):                     # 순이익 공시 항목이 끊긴 분기는 주당순이익 × 주식 수로 채운다
        est = (eps["v"] * sh["v"].reindex(eps.index)).dropna()
        miss = [k for k in est.index if k not in ni.index and k in rev.index]
        if miss: ni = pd.concat([ni, pd.DataFrame({"v": est.loc[miss], "filed": eps["filed"].loc[miss]})]).sort_index()
    rt, ot, nt, et = _ttm(rev), _ttm(op), _ttm(ni), _ttm(eps)
    last = rev.index[-1]
    d = dict(ticker=t, name=name, period=last.strftime("%Y-%m-%d"), filed=str(rev["filed"].iloc[-1]))
    d["lag_days"] = int((S.ASOF - last).days)      # 마지막 분기 말에서 며칠 지났나(120일 넘으면 새 분기 보고서가 아직 안 들어온 것)
    yq, yt = _yoy(rev["v"]), _yoy(rt)
    om = (ot / rt * 100).dropna(); nm = (nt / rt * 100).dropna()
    g = lambda s: None if not len(s) or s.index[-1] != last else round(float(s.iloc[-1]), 1)
    d.update(rev_ttm_bn=None if not len(rt) else round(float(rt.iloc[-1]) / 1e9, 1), rev_yoy_q=g(yq), rev_yoy_ttm=g(yt), op_margin=g(om), net_margin=g(nm))
    d["series"] = dict(rev_yoy=_pts(yt), op_margin=_pts(om), net_margin=_pts(nm))
    # 후행 PER: 지금, 그리고 월말 추이(그 시점까지 공시된 실적만)
    if px is not None and len(et):
        c = px["Close"].dropna()
        known = pd.Series(et.values, index=pd.to_datetime(eps["filed"].reindex(et.index).values)).sort_index()
        known = known[~known.index.duplicated(keep="last")]
        e_now = float(known.iloc[-1]) if len(known) else None
        d["eps_ttm"] = None if e_now is None else round(e_now, 2)
        d["price"] = round(float(c.iloc[-1]), 2); d["price_asof"] = c.index[-1].strftime("%Y-%m-%d")
        if len(sh) and float(sh["v"].iloc[-1]) > 0:          # 시가총액(근사) = 최근 분기 희석 주식 수(분할 반영) × 종가
            d["mcap_bn"] = round(float(c.iloc[-1]) * float(sh["v"].iloc[-1]) / 1e9, 0)
        d["per"] = round(float(c.iloc[-1]) / e_now, 1) if e_now and e_now > 0 else None
        m = c.resample("ME").last()
        m.index = [min(x, c.index[-1]) for x in m.index]          # 끝나지 않은 달은 마지막 거래일 날짜로
        ek = known.reindex(known.index.union(m.index)).ffill().reindex(m.index)
        per_all = (m / ek).where(ek > 0).dropna()
        per_all = per_all[(per_all > 0) & (per_all < 500)]         # 차트에는 실적 공시가 있는 기간 전체
        per = per_all.loc[c.index[-1] - pd.DateOffset(years=10):]  # 백분위와 "보통 범위"는 전과 같이 최근 10년 기준
        if d["per"] is not None and len(per) >= 24:
            d["per_pctile"] = int(round(float((per < d["per"]).mean() * 100)))
            d["per_range"] = dict(low=round(float(per.quantile(0.1)), 1), mid=round(float(per.median()), 1), high=round(float(per.quantile(0.9)), 1), since=str(per.index[0].year))
        d["series"]["per"] = _pts(per_all, 1, 330)
    return d

N_SHOW = 10          # 화면에 보일 기업 수: 후보 가운데 시가총액 상위
N_SEMI = 3           # 상위 밖의 반도체 기업을 따로 보일 수

def build(site_dir):
    comps = cfg("companies.yaml") or {}
    rows, miss = [], []
    for t, v in comps.items():
        try:
            r = one(t, v.get("name", t))
        except Exception as e:
            r = None; print(f"  fundamentals {t}: {e!r}", flush=True)
        (rows if r else miss).append(r or t)
    if not rows: raise RuntimeError("no company data")
    # 후보 가운데 시가총액 상위 N_SHOW곳만 싣는다(매일 다시 고름). 시가총액을 못 구한 곳은 뒤로.
    rows.sort(key=lambda r: -(r.get("mcap_bn") or 0))
    for i, r in enumerate(rows): r["rank"] = i + 1
    top, rest = rows[:N_SHOW], rows[N_SHOW:]
    semis = [r for r in rest if (comps.get(r["ticker"]) or {}).get("semi")][:N_SEMI]      # 상위 10곳 밖의 반도체 기업, 큰 순서
    out = dict(asof=S.ASOF.strftime("%Y-%m-%d"), companies=top, semis=semis, missing=miss, pool_n=len(comps),
               others=[dict(ticker=r["ticker"], name=r["name"], rank=r["rank"], mcap_bn=r.get("mcap_bn")) for r in rest[:5]],
               rule=f"후보 {len(comps)}곳 가운데 시가총액 상위 {N_SHOW}곳을 매일 자동으로 고릅니다. 시가총액은 최근 분기 희석 주식 수 × 종가로 구한 근삿값입니다. 그 밖의 반도체 기업은 큰 순서로 {N_SEMI}곳을 따로 보여 줍니다.",
               note="미국 증권거래위원회(SEC) 공시 원자료와 야후 종가로 계산합니다. 매출·이익률은 최근 4개 분기 합 기준, 후행 PER은 종가 ÷ 최근 4개 분기 희석 주당순이익. 애널리스트 전망은 넣지 않습니다. 화면 표시용이며 다른 계산에는 쓰지 않습니다. 실적 발표 뒤 정식 보고서가 공시 자료에 들어올 때까지 며칠에서 몇 주 늦을 수 있습니다. 미국에 분기 보고서를 내는 기업만 후보에 넣을 수 있어 TSMC·ASML 같은 해외 기업은 빠져 있고, 버크셔 해서웨이는 주식 구조가 달라 넣지 않았습니다. 후보 밖의 회사가 상위에 오르면 후보 목록(config/companies.yaml)에 추가해야 합니다.")
    json.dump(out, open(os.path.join(site_dir, "fundamentals.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    return out
