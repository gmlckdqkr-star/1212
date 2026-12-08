import json, os, sys, subprocess
os.environ["GRIDLAB_DATA"] = "/tmp/raw"; os.environ["GRIDLAB_OUT"] = "/tmp/out"
from gridlab.data import fetch
fetch.fetch_all("/tmp/raw", ["yahoo", "fred", "cnn"])
import pandas as pd
from gridlab import settings as S
from gridlab.macro import snapshot, market
e = snapshot.build(); m = market.build()
res = {"warnings": m["warnings"], "cards": {}, "econ": {}}
for c in m["cards"]:
    res["cards"][c["id"]] = dict(value=c["value"], pctile=c.get("pctile"), period=c.get("pctile_period"), first=(c["series"].get("all") or [[None]])[0][0],
                                 n_all=len(c["series"].get("all") or []), alt=c.get("alt_labels"), alt_first=((c.get("alt_series") or {}).get("all") or [[None]])[0][0],
                                 note=c.get("note"), trend_gap=c.get("trend_gap_pct"), tone=(c.get("reading") or {}).get("tone"), good=(c.get("reading") or {}).get("good"))
for g in e["groups"]:
    for it in g["items"]:
        res["econ"][it["id"]] = dict(value=it.get("value"), pctile=it.get("pctile"), pfrom=it.get("pctile_from"), first=((it.get("series") or {}).get("all") or [[None]])[0][0],
                                     ref=it.get("ref_period"), missing=it.get("missing"), err=it.get("error"), note=it.get("note"))
res["headline"] = e["headline"]
json.dump(res, open("probe/res_ind2.json", "w"), ensure_ascii=False, indent=1, default=str)
print(json.dumps(res, ensure_ascii=False, indent=1, default=str)[:3000])
# rerun 1796700705
# rerun2
