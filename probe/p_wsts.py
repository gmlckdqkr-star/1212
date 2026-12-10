import re, requests, pandas as pd, io, json
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Safari/537.36"}
page = requests.get("https://www.wsts.org/67/Historical-Billings-Report", headers=UA, timeout=30).text
links = re.findall(r'href="([^"]+\.xlsx)"', page)
out = {"links": links}
u = [l for l in links if "Historical-Billings-Report" in l][0]; u = u if u.startswith("http") else "https://www.wsts.org" + u
b = requests.get(u, headers=UA, timeout=60).content
xl = pd.ExcelFile(io.BytesIO(b)); out["sheets"] = xl.sheet_names
x = pd.read_excel(io.BytesIO(b), sheet_name="Monthly Data", header=None)
rows = []
for i in range(len(x)):
    c0 = x.iloc[i, 0]
    rows.append([str(v)[:14] for v in x.iloc[i, :16].tolist()])
out["head"] = rows[:12]; out["tail"] = rows[-60:]
json.dump(out, open("probe/res_wsts.json", "w"), indent=0, ensure_ascii=False)
