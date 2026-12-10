"""2차 출처 확인: CBOE 일별 풋/콜 JSON이 옛 날짜도 되는지, NAAIM 파일 주소, FRED 반도체 계열 이름."""
import json, os, re, time, datetime as dt
import requests
OUT = os.path.dirname(os.path.abspath(__file__))
UA_P = {"User-Agent": "python-requests/2.32 gridlab"}
UA_B = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Safari/537.36"}
res = {}
for d in ("2019-10-07", "2019-12-02", "2020-03-16", "2021-06-01", "2023-06-01", "2025-01-02", "2026-12-09"):
    try:
        r = requests.get(f"https://cdn.cboe.com/data/us/options/market_statistics/daily/{d}_daily_options", headers=UA_B, timeout=20)
        v = None
        if r.status_code == 200:
            j = r.json(); v = {x["name"]: x["value"] for x in j.get("ratios", [])}.get("EQUITY PUT/CALL RATIO")
        res["cboe_" + d] = dict(status=r.status_code, equity_pc=v)
    except Exception as e: res["cboe_" + d] = str(e)[:100]
# NAAIM: 피드·사이트맵·올리기 폴더에서 xlsx 찾기
for u in ("https://naaim.org/programs/naaim-exposure-index/feed/", "https://naaim.org/wp-sitemap.xml", "https://naaim.org/wp-json/wp/v2/media?search=USE_Data&per_page=5",
          "https://naaim.org/wp-json/wp/v2/media?search=exposure&per_page=5"):
    try:
        r = requests.get(u, headers=UA_B, timeout=20)
        res["naaim_" + u[-40:]] = dict(status=r.status_code, links=list(dict.fromkeys(re.findall(r'https?:\\?/\\?/naaim\.org[^"\s<>]+?\.xlsx?', r.text)))[:6])
    except Exception as e: res["naaim_" + u[-40:]] = str(e)[:100]
for s in ("A34KVS", "PCU33441333441314", "PCU3344133344137", "PCU334413334413A", "PCU334413334413P", "PCU3344133344131", "PCU33441333441312", "PCU334413334413SM", "PCU334413334413M"):
    try:
        r = requests.get(f"https://fred.stlouisfed.org/series/{s}", headers=UA_P, timeout=20)
        m = re.search(r"<title>(.*?)</title>", r.text, re.S)
        res["fredname_" + s] = dict(status=r.status_code, title=(m.group(1).strip()[:150] if m else None))
    except Exception as e: res["fredname_" + s] = str(e)[:100]
    time.sleep(0.3)
json.dump(res, open(os.path.join(OUT, "res_sentsrc2.json"), "w"), indent=1, ensure_ascii=False)
print(json.dumps(res, indent=1, ensure_ascii=False))
