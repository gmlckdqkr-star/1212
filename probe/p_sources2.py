"""출처 점검 2: 뉴스 RSS, RSST 합성 이력용 가격, 기업 재무(SEC EDGAR, 야후). 결과는 probe/res_sources2.json."""
import json, time, xml.etree.ElementTree as ET
import numpy as np, pandas as pd, requests

out = {"feeds": {}, "prices": {}, "rsst": {}, "edgar": {}, "yf_fund": {}}
UA = {"User-Agent": "python-requests/2.31"}
A = "{http://www.w3.org/2005/Atom}"

def get(url, ua=UA, timeout=20):
    try: return requests.get(url, headers=ua, timeout=timeout)
    except Exception as e: return e

FEEDS = {
    "fed_all": "https://www.federalreserve.gov/feeds/press_all.xml",
    "fed_monetary": "https://www.federalreserve.gov/feeds/press_monetary.xml",
    "gnews_ko_market": "https://news.google.com/rss/search?q=%EB%89%B4%EC%9A%95%EC%A6%9D%EC%8B%9C+when:2d&hl=ko&gl=KR&ceid=KR:ko",
    "gnews_ko_fed": "https://news.google.com/rss/search?q=%EC%97%B0%EC%A4%80+OR+FOMC+when:2d&hl=ko&gl=KR&ceid=KR:ko",
    "gnews_ko_semi": "https://news.google.com/rss/search?q=%EB%B0%98%EB%8F%84%EC%B2%B4%EC%A3%BC+OR+%EC%97%94%EB%B9%84%EB%94%94%EC%95%84+when:2d&hl=ko&gl=KR&ceid=KR:ko",
    "gnews_ko_business": "https://news.google.com/rss/headlines/section/topic/BUSINESS?hl=ko&gl=KR&ceid=KR:ko",
    "cnbc_top": "https://www.cnbc.com/id/100003114/device/rss/rss.html",
    "cnbc_economy": "https://www.cnbc.com/id/20910258/device/rss/rss.html",
    "mw_top": "https://feeds.content.dowjones.io/public/rss/mw_topstories",
    "yna_economy": "https://www.yna.co.kr/rss/economy.xml",
    "hankyung_finance": "https://www.hankyung.com/feed/finance",
    "mk_stock": "https://www.mk.co.kr/rss/50200011/",
    "bea": "https://apps.bea.gov/rss/rss.xml",
}
for k, u in FEEDS.items():
    r = get(u); d = {}
    if isinstance(r, Exception): d["err"] = repr(r)[:160]
    else:
        d.update(status=r.status_code, bytes=len(r.content))
        try:
            root = ET.fromstring(r.content)
            items = root.findall(".//item") or root.findall(f".//{A}entry")
            tx = lambda it, *tags: next(((it.find(t).text or "")[:110] for t in tags if it.find(t) is not None), None)
            d["n"] = len(items)
            d["first"] = [dict(t=tx(i, "title", A + "title"), d=tx(i, "pubDate", A + "updated", A + "published"), s=tx(i, "source")) for i in items[:2]]
            d["last_date"] = tx(items[-1], "pubDate", A + "updated", A + "published") if items else None
        except Exception as e: d["parse_err"] = repr(e)[:160]
    out["feeds"][k] = d
    time.sleep(0.5)

# ---- 가격: RSST 합성 이력 점검 ----
import yfinance as yf
P = {}
for t in ["RSST", "DBMF", "AQMIX", "ASFYX", "PQTIX", "KMLM", "EFA", "IWM", "^SP500TR", "^IRX", "SPY"]:
    try:
        df = yf.Ticker(t).history(period="max", auto_adjust=False, actions=True)
        df.index = pd.to_datetime(df.index).tz_localize(None).normalize()
        P[t] = df; out["prices"][t] = dict(n=len(df), first=str(df.index[0].date()), last=str(df.index[-1].date()))
    except Exception as e:
        out["prices"][t] = dict(err=repr(e)[:160])
    time.sleep(0.5)

def stats(a, b):
    """a: 실제, b: 합성 (일간 수익률). 일간·주간 상관, 연 추적오차, 연 평균 차이, 누적 수익."""
    d = pd.DataFrame({"a": a, "b": b}).dropna()
    if len(d) < 60: return dict(n=len(d))
    w = (1 + d).resample("W-FRI").prod() - 1
    return dict(n=int(len(d)), start=str(d.index[0].date()), corr_d=round(float(d["a"].corr(d["b"])), 4), corr_w=round(float(w["a"].corr(w["b"])), 4),
                te_ann=round(float((d["a"] - d["b"]).std() * np.sqrt(252) * 100), 2), diff_ann=round(float((d["a"] - d["b"]).mean() * 252 * 100), 2),
                cum_a=round(float(((1 + d["a"]).prod() - 1) * 100), 1), cum_b=round(float(((1 + d["b"]).prod() - 1) * 100), 1),
                vol_a=round(float(d["a"].std() * np.sqrt(252) * 100), 1), vol_b=round(float(d["b"].std() * np.sqrt(252) * 100), 1))
try:
    ret = lambda t: P[t]["Adj Close"].pct_change()
    spx = P["^SP500TR"]["Close"].pct_change() if "^SP500TR" in P else ret("SPY")
    cash = (P["^IRX"]["Close"] / 100 / 252).reindex(spx.index).ffill()
    FEE = 0.0014
    mf = {"dbmf": ret("DBMF") - cash}
    if "AQMIX" in P and "ASFYX" in P: mf["blend"] = pd.concat([ret("AQMIX"), ret("ASFYX")], axis=1).mean(axis=1) - cash
    for k in ("PQTIX", "KMLM"):
        if k in P: mf[k.lower()] = ret(k) - cash
    rs = ret("RSST")
    R = out["rsst"]
    for k, m in mf.items():
        R["rsst_vs_spx+" + k] = stats(rs, spx + m - FEE / 252)
    R["rsst_vs_spx_only"] = stats(rs, spx)
    # 설계 비중(1,1) 대신 실제 민감도는 얼마였나 (주간, 참고)
    d = pd.DataFrame({"y": rs - cash, "s": spx - cash, "m": mf["dbmf"]}).dropna()
    w = (1 + d).resample("W-FRI").prod() - 1
    X = np.column_stack([np.ones(len(w)), w["s"], w["m"]]); b = np.linalg.lstsq(X, w["y"].values, rcond=None)[0]
    R["ols_weekly"] = dict(alpha_ann=round(float(b[0] * 52 * 100), 2), beta_spx=round(float(b[1]), 3), beta_mf=round(float(b[2]), 3), n=int(len(w)))
    # 대체 계열이 DBMF를 얼마나 닮았나 (DBMF 상장 이후)
    for k in [x for x in mf if x != "dbmf"]:
        dd = pd.DataFrame({"a": mf["dbmf"], "b": mf[k]}).dropna(); ww = (1 + dd).resample("W-FRI").prod() - 1
        R["dbmf_vs_" + k] = dict(n=int(len(dd)), start=str(dd.index[0].date()), corr_w=round(float(ww["a"].corr(ww["b"])), 3),
                                 vol_ratio=round(float(dd["a"].std() / dd["b"].std()), 3), beta_w=round(float(np.polyfit(ww["b"], ww["a"], 1)[0]), 3))
except Exception as e:
    out["rsst"]["err"] = repr(e)[:300]

# ---- 기업 재무: SEC EDGAR companyfacts ----
CIK = {"NVDA": 1045810, "MSFT": 789019, "AAPL": 320193, "AVGO": 1730168, "AMZN": 1018724, "META": 1326801, "GOOGL": 1652044, "TSLA": 1318605, "AMD": 2488, "MU": 723125}
CON = ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet", "OperatingIncomeLoss", "NetIncomeLoss",
       "EarningsPerShareDiluted", "WeightedAverageNumberOfDilutedSharesOutstanding"]
UAS = [{"User-Agent": "etf-dashboard-bot/1.0"}, {"User-Agent": "python-requests/2.31"}, {"User-Agent": "Mozilla/5.0 (compatible; dashboard-bot/1.0)"}]
ua_ok = None
for t, c in CIK.items():
    url = f"https://data.sec.gov/api/xbrl/companyfacts/CIK{c:010d}.json"; d = {}
    r = None
    for i, ua in (list(enumerate(UAS)) if ua_ok is None else [(ua_ok, UAS[ua_ok])]):
        r = get(url, ua, 30)
        d.setdefault("tries", []).append(repr(r)[:80] if isinstance(r, Exception) else r.status_code)
        if not isinstance(r, Exception) and r.status_code == 200:
            if ua_ok is None: ua_ok = i
            break
        time.sleep(1.0)
    if r is not None and not isinstance(r, Exception) and r.status_code == 200:
        j = r.json(); g = j.get("facts", {}).get("us-gaap", {}); d["name"] = j.get("entityName"); d["bytes"] = len(r.content)
        for cn in CON:
            if cn not in g: continue
            for unit, arr in g[cn]["units"].items():
                q = [x for x in arr if x.get("start") and 80 <= (pd.Timestamp(x["end"]) - pd.Timestamp(x["start"])).days <= 100]
                last = max(arr, key=lambda x: (x["end"], x.get("filed", "")))
                d[cn] = dict(unit=unit, n=len(arr), n_q=len(q), first=min(x["end"] for x in arr), last_end=last["end"], last_val=last["val"],
                             last_form=last.get("form"), last_fp=last.get("fp"), last_filed=last.get("filed"))
    out["edgar"][t] = d
    time.sleep(0.4)
out["edgar"]["_ua_index_ok"] = ua_ok

# ---- 기업 재무: 야후(yfinance) ----
for t in ["NVDA", "GOOGL"]:
    d = {}
    try:
        tk = yf.Ticker(t)
        q = tk.quarterly_income_stmt; a = tk.income_stmt
        d["q_cols"] = [str(c)[:10] for c in q.columns]; d["a_cols"] = [str(c)[:10] for c in a.columns]
        d["q_rows"] = {k: (None if k not in q.index else [None if pd.isna(v) else float(v) for v in q.loc[k].values[:5]])
                       for k in ["Total Revenue", "Operating Income", "Net Income", "Diluted EPS"]}
    except Exception as e: d["stmt_err"] = repr(e)[:160]
    try:
        inf = tk.info; d["info"] = {k: inf.get(k) for k in ["trailingPE", "trailingEps", "forwardPE", "profitMargins", "revenueGrowth", "marketCap"]}
    except Exception as e: d["info_err"] = repr(e)[:160]
    out["yf_fund"][t] = d
    time.sleep(0.5)

json.dump(out, open("probe/res_sources2.json", "w"), ensure_ascii=False, indent=1)
print(json.dumps(out, ensure_ascii=False)[:3000])
