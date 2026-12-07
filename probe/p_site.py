"""뉴스 출처 후보 점검: 공개 피드가 있는지, robots.txt가 자동 수집을 막는지. 본문은 저장하지 않고 짧은 정보만 남긴다."""
import json, re, sys
import requests
UA = {"User-Agent": "etf-dashboard-bot/1.0", "Accept": "*/*"}
BASE = "https://www.saveticker.com"
out = {"paths": {}}
def get(path):
    try:
        r = requests.get(BASE + path, headers=UA, timeout=20, allow_redirects=True)
        return r
    except Exception as e:
        return e
for p in ["/robots.txt", "/news", "/rss", "/rss.xml", "/feed", "/feed.xml", "/atom.xml", "/news/rss", "/sitemap.xml", "/terms", "/policy", "/api/news"]:
    r = get(p)
    if isinstance(r, Exception):
        out["paths"][p] = {"error": repr(r)[:160]}; continue
    info = {"status": r.status_code, "type": r.headers.get("content-type", "")[:60], "bytes": len(r.content), "final": r.url[:120]}
    t = r.text if "text" in info["type"] or "xml" in info["type"] or "json" in info["type"] else ""
    if p == "/robots.txt": info["text"] = t[:3000]
    if p == "/news" and r.status_code == 200:
        info["title"] = (re.search(r"<title[^>]*>(.*?)</title>", t, re.S) or [None, ""])[1][:120]
        info["next_data"] = "__NEXT_DATA__" in t or "self.__next_f" in t
        info["meta_robots"] = re.findall(r'<meta[^>]+name=["\']robots["\'][^>]*>', t)[:2]
        info["feed_links"] = re.findall(r'<link[^>]+(?:rss|atom)[^>]*>', t, re.I)[:5]
        hrefs = set(re.findall(r'href=["\']([^"\']+)["\']', t))
        info["links_of_interest"] = sorted(h for h in hrefs if re.search(r"rss|feed|atom|terms|policy|privacy|약관|api", h, re.I))[:20]
        info["api_hosts"] = sorted(set(re.findall(r'https?://[a-zA-Z0-9.-]*(?:api|supabase|firebase)[a-zA-Z0-9.-]*', t)))[:10]
        info["has_login_wall"] = bool(re.search(r"로그인|login|sign in", t, re.I))
        info["n_article_like"] = len(re.findall(r"<article|/news/\d+|/news/[a-z0-9-]{8,}", t))
    elif r.status_code == 200 and p not in ("/robots.txt",):
        info["head"] = t[:300]
    out["paths"][p] = info
json.dump(out, open(sys.argv[1], "w"), ensure_ascii=False, indent=1)
print(json.dumps({k: (v.get("status"), v.get("type"), v.get("bytes")) if "status" in v else v for k, v in out["paths"].items()}, ensure_ascii=False))
