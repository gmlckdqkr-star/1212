"""심리 쏠림·반도체 가격 출처가 GitHub 실행기에서 받아지는지 확인(키 없는 무료 출처만). 결과 probe/res_sentsrc.json, 작은 원자료는 probe/dl/."""
import io, json, os, re, time, zipfile
import requests
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)))
DL = os.path.join(OUT, "dl"); os.makedirs(DL, exist_ok=True)
UA_P = {"User-Agent": "python-requests/2.32 gridlab"}
UA_B = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8", "Accept-Language": "en-US,en;q=0.9"}
res = {}

def get(key, url, ua=UA_P, save=None, maxkb=3000):
    t = time.time()
    try:
        r = requests.get(url, headers=ua, timeout=(8, 40))
        d = dict(url=url, status=r.status_code, bytes=len(r.content), ctype=r.headers.get("content-type", ""), sec=round(time.time() - t, 1),
                 head=r.content[:160].decode("latin-1", "replace"))
        if r.status_code == 200 and save and len(r.content) <= maxkb * 1024:
            open(os.path.join(DL, save), "wb").write(r.content); d["saved"] = save
        res[key] = d; return r
    except Exception as e:
        res[key] = dict(url=url, err=f"{type(e).__name__}: {str(e)[:120]}"); return None

# 1) AAII 투자자 심리 조사(주간, 1987~)
for k, ua in (("plain", UA_P), ("browser", UA_B)):
    get("aaii_xls_" + k, "https://www.aaii.com/files/surveys/sentiment.xls", ua, save="aaii_sentiment.xls")
get("aaii_page", "https://www.aaii.com/sentimentsurvey/sent_results", UA_B, save="aaii_page.html")
get("aaii_page2", "https://www.aaii.com/sentimentsurvey", UA_B)

# 2) NAAIM 운용자 주식 비중(주간, 2006~)
r = get("naaim_page", "https://naaim.org/programs/naaim-exposure-index/", UA_B, save="naaim_page.html")
if r is not None and r.status_code == 200:
    links = sorted(set(re.findall(r'https?://[^"\']+\.xlsx?', r.text)))
    res["naaim_links"] = links[:20]
    for i, u in enumerate([u for u in links if "USE_Data" in u or "naaim" in u.lower()][:2]):
        get(f"naaim_xlsx{i}", u, UA_B, save=f"naaim_{i}.xlsx")

# 3) CBOE 풋/콜 비율: 옛 보관 파일(~2019)과 최근 일별 통계
for nm in ("totalpc", "equitypc", "indexpc"):
    get("cboe_" + nm, f"https://cdn.cboe.com/resources/options/volume_and_call_put_ratios/{nm}.csv", UA_B, save=f"cboe_{nm}.csv")
for nm in ("totalpcarchive", "equitypcarchive"):
    get("cboe_" + nm, f"https://cdn.cboe.com/resources/options/volume_and_call_put_ratios/{nm}.csv", UA_B, save=f"cboe_{nm}.csv")
get("cboe_daily_page", "https://www.cboe.com/us/options/market_statistics/daily/", UA_B)
get("cboe_daily_json", "https://cdn.cboe.com/data/us/options/market_statistics/daily/2026-12-08_daily_options", UA_B, save="cboe_daily.json")
get("cboe_hist_page", "https://www.cboe.com/us/options/market_statistics/historical_data/", UA_B)
for t in ("_CPC", "_CPCE", "^CPC", "^CPCE", "^PCCE"):
    get("yahoo_" + t, f"https://query1.finance.yahoo.com/v8/finance/chart/{t.replace('_','%5E') if t.startswith('_') else t}?range=5y&interval=1d", UA_B)

# 4) FINRA 신용 융자(월간, 1997~)
r = get("finra_page", "https://www.finra.org/rules-guidance/key-topics/margin-accounts/margin-statistics", UA_B)
if r is not None and r.status_code == 200:
    links = sorted(set(re.findall(r'href="([^"]+\.xlsx?)"', r.text)))
    res["finra_links"] = links[:10]
    for i, u in enumerate(links[:1]):
        get(f"finra_xlsx{i}", u if u.startswith("http") else "https://www.finra.org" + u, UA_B, save="finra_margin.xlsx")

# 5) 예일 쉴러 투자자 신뢰 지수
get("yale_conf", "https://som.yale.edu/centers/international-center-for-finance/data/stock-market-confidence-indices/united-states", UA_B)

# 6) FRED 후보(소비자심리·반도체 물가·생산·가동률·주문). 없는 ID는 404.
FRED = ["UMCSENT", "PCU334413334413", "PCU3344133344131", "PCU33441333441312", "PCU334413334413P", "WPU117801", "WPU1178", "WPU11780101",
        "IPG3344S", "IPG3344N", "CAPUTLG3344S", "CAPG3344S", "IPHITEK2S", "A34SNO", "A34SVS", "A34KVS", "A34SNOT", "A34HNO",
        "IR3344", "IQ3344", "PCU334413334413A", "PCU3344133344132", "PCU3344133344133", "PCU33441333441311"]
for s in FRED:
    r = get("fred_" + s, f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={s}")
    if r is not None and r.status_code == 200:
        lines = r.text.strip().splitlines(); res["fred_" + s].update(first=lines[1][:30] if len(lines) > 1 else None, last=lines[-1][:30], rows=len(lines) - 1)
    time.sleep(0.3)
# FRED 검색 결과(HTML)에서 반도체·메모리 계열 ID 찾기
for q in ("semiconductor+price", "DRAM", "memory+chips", "semiconductor+shipments"):
    r = get("fredsearch_" + q, f"https://fred.stlouisfed.org/searchresults/?st={q}", UA_P)
    if r is not None and r.status_code == 200:
        ids = re.findall(r'/series/([A-Z0-9]{4,30})"', r.text)
        res["fredsearch_" + q]["ids"] = list(dict.fromkeys(ids))[:40]

# 7) 파마·프렌치 49업종 일별(업종 폭: 200일선 위 업종 비율 계산용)
r = get("ff49", "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/49_Industry_Portfolios_daily_CSV.zip", UA_P)
if r is not None and r.status_code == 200:
    z = zipfile.ZipFile(io.BytesIO(r.content)); res["ff49"]["files"] = z.namelist()

# 8) 반도체 매출(WSTS), SIA
get("wsts_page", "https://www.wsts.org/67/Historical-Billings-Report", UA_B)
get("sia_page", "https://www.semiconductors.org/resources/?fwp_resource_type=global-sales-report", UA_B)

# 9) 메모리 가격 공개 페이지(무료로 되는지)
get("dramx", "https://www.dramexchange.com/", UA_B)
get("trendforce_dram", "https://www.trendforce.com/price/dram/dram_spot", UA_B, save="tf_dram.html")
get("trendforce_flash", "https://www.trendforce.com/price/flash/flash_spot", UA_B)

# 10) 야후 반도체·메모리 지수/주식
for t in ("^SOX", "MU", "005930.KS", "000660.KS"):
    get("yahoo_" + t, f"https://query1.finance.yahoo.com/v8/finance/chart/{t}?range=1mo&interval=1d", UA_B)

for k, v in res.items():
    if isinstance(v, dict) and "head" in v: v["head"] = v["head"][:100]
json.dump(res, open(os.path.join(OUT, "res_sentsrc.json"), "w"), indent=1, ensure_ascii=False)
for k, v in res.items(): print(k, {kk: vv for kk, vv in v.items() if kk != "head"} if isinstance(v, dict) else v)
