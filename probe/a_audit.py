"""임시 점검(2026-12-09): 바뀐 '같은 방향 읽기'(앞·뒤 절반 일치)를 실제 자료로 돌려 본다. PR 합치기 전에 지운다."""
import json, os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.getcwd())
from gridlab.macro import market as M
out = M.build()
res = {"cards": [], "warnings": out["warnings"]}
for c in out["cards"]:
    r = c.get("reading") or {}
    res["cards"].append(dict(id=c["id"], value=c["value"], pctile=c["pctile"], band=c["band_key"], good=r.get("good"), basis=r.get("basis"),
                             split=r.get("split"), fav=r.get("fav"), tone=r.get("tone"), p=r.get("p"), halves=r.get("halves"), zones=r.get("zones"), note=r.get("note")))
# 공포탐욕(자체 근사) 구간별 1·3·6·12개월 뒤 S&P500, 앞·뒤 절반
own = M.own_feargreed()
if own is not None:
    tot = own[0].resample("ME").last().dropna(); sp = M._target()
    fg = {}
    for h in (1, 3, 6, 12):
        f = (sp.shift(-h) / sp - 1).reindex(tot.index)
        d = pd.DataFrame({"x": tot, "f": f}).dropna()
        pr = d["x"].rank(pct=True) * 100
        row = {}
        for name, part in (("all", d.index), ("first", d.index[: len(d) // 2]), ("second", d.index[len(d) // 2:])):
            dd = d.loc[part]; pp = pr.loc[part]
            row[name] = dict(since=str(dd.index[0].date()), until=str(dd.index[-1].date()), low=round(float(dd["f"][pp < 100 / 3].mean()) * 100, 1),
                             high=round(float(dd["f"][pp > 200 / 3].mean()) * 100, 1), ext_fear=round(float(dd["f"][dd["x"] < 25].mean()) * 100, 1), n_ext=int((dd["x"] < 25).sum()))
        fg[f"{h}m"] = row
    res["feargreed_horizons"] = fg
os.makedirs("probe", exist_ok=True)
json.dump(res, open("probe/res_audit.json", "w"), ensure_ascii=False, indent=1, default=float)
print(json.dumps(res, ensure_ascii=False, indent=1, default=float)[:6000])
