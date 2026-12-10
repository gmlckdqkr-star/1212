"""파마·프렌치(Kenneth French Data Library) 일별 업종·시장 수익률을 받아 data_hist/에 저장한다(docs/history_ext_plan.md).
옛 구간을 잇는 데만 쓰므로 한 번 받아 저장소에 넣고, 매일 실행은 다시 받지 않는다.

    python tools/fetch_french.py

저장 형식: data_hist/ff_<이름>.csv  (date, r)  r = 하루 수익률(배당 포함, 소수). 업종은 1973-01부터(계획서 규칙 3), 시장은 받아지는 전부."""
import io, os, re, sys, zipfile, json, time
import requests
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data_hist")
BASE = "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/"
JOBS = [("49_Industry_Portfolios_daily_CSV.zip", {"Chips": "ff_Chips"}, "1973-01-01"),
        ("12_Industry_Portfolios_daily_CSV.zip", {"Enrgy": "ff_Enrgy", "Hlth": "ff_Hlth", "Money": "ff_Money"}, "1973-01-01"),
        ("Developed_ex_US_3_Factors_Daily_CSV.zip", {"Mkt-RF+RF": "ff_DevExUS"}, None)]

def first_block(text):
    """첫 표(업종 파일은 '시가총액 가중 평균 수익률 -- 일별')의 머리글과 행."""
    lines = text.splitlines(); head = None; rows = []
    for ln in lines:
        f = [x.strip() for x in ln.split(",")]
        if head is None:
            if len(f) > 2 and f[0] == "" and all(f[1:]): head = f[1:]
            continue
        if re.fullmatch(r"\d{8}", f[0] or ""): rows.append(f)
        elif rows: break
    return head, rows

def column(head, rows, col, start=None):
    """첫 표에서 col(여러 개면 '+'로 더함)의 (날짜, 하루 수익률 소수) 목록."""
    ix = [head.index(p) + 1 for p in col.split("+")]
    out = []
    for f in rows:
        d = f"{f[0][:4]}-{f[0][4:6]}-{f[0][6:]}"
        if start and d < start: continue
        v = [float(f[i]) for i in ix]
        if any(x <= -99 for x in v): continue                     # 없는 값 표시(-99.99, -999)
        out.append((d, sum(v) / 100))
    return out

def main():
    os.makedirs(OUT, exist_ok=True); meta = {}
    for fn, cols, start in JOBS:
        for k in range(4):
            try:
                z = requests.get(BASE + fn, timeout=60, headers={"User-Agent": "python-requests/2.32 gridlab"}); z.raise_for_status(); break
            except Exception as e:
                if k == 3: raise
                time.sleep(5 * (k + 1))
        zf = zipfile.ZipFile(io.BytesIO(z.content)); name = zf.namelist()[0]
        head, rows = first_block(zf.read(name).decode("latin-1"))
        for col, out in cols.items():
            lines = ["date,r"] + [f"{d},{r:.6f}" for d, r in column(head, rows, col, start)]
            open(os.path.join(OUT, f"{out}.csv"), "w").write("\n".join(lines) + "\n")
            meta[out] = dict(file=fn, table=name, column=col, first=lines[1][:10], last=lines[-1][:10], rows=len(lines) - 1)
            print(out, meta[out])
    json.dump(dict(source="Kenneth R. French Data Library (Dartmouth), value-weighted daily returns", url=BASE, fetched=time.strftime("%Y-%m-%d"), files=meta),
              open(os.path.join(OUT, "sources.json"), "w"), ensure_ascii=False, indent=1)

if __name__ == "__main__":
    main()
