"""임시 점검: 실질실효환율(BIS 광의 REER)이 키 없이 받아지는지. 합치기 전에 지운다."""
import io, json, time
import pandas as pd, requests
UA = {"User-Agent": "python-requests/2.32 gridlab"}
out = {"bis": {}, "fred": {}, "series": {}}
def get(u):
    for k in range(3):
        try:
            r = requests.get(u, headers=UA, timeout=(8, 40))
            if r.status_code == 200: return r
            err = f"HTTP {r.status_code}"
            if r.status_code in (403, 404): break
        except Exception as e:
            err = type(e).__name__
        time.sleep(2)
    raise RuntimeError(err)
for c in ["US", "XM", "JP", "GB", "CN", "KR"]:
    for key in (f"M.R.B.{c}", f"M.R.N.{c}"):
        u = f"https://stats.bis.org/api/v2/data/dataflow/BIS/WS_EER/1.0/{key}?format=csv&startPeriod=1960-01"
        try:
            r = get(u); x = pd.read_csv(io.StringIO(r.text))
            s = x[["TIME_PERIOD", "OBS_VALUE"]].dropna()
            out["bis"][key] = {"ok": True, "cols": list(x.columns)[:14], "n": len(s), "first": str(s["TIME_PERIOD"].iloc[0]), "last": str(s["TIME_PERIOD"].iloc[-1]),
                               "last_v": float(s["OBS_VALUE"].iloc[-1]), "meta": {k: str(x[k].iloc[0]) for k in x.columns if k not in ("TIME_PERIOD", "OBS_VALUE")}}
            if key.startswith("M.R.B"):
                out["series"][c] = [[str(a), float(b)] for a, b in zip(s["TIME_PERIOD"], s["OBS_VALUE"])]
        except Exception as e:
            out["bis"][key] = {"ok": False, "err": str(e)[:120]}
for fid in ["RBUSBIS", "RBXMBIS", "RBJPBIS", "RBGBBIS", "RBCNBIS", "RBKRBIS"]:
    try:
        r = get(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={fid}")
        x = pd.read_csv(io.StringIO(r.text)); x.columns = ["d", "v"]; x = x[pd.to_numeric(x["v"], errors="coerce").notna()]
        out["fred"][fid] = {"ok": True, "n": len(x), "first": str(x["d"].iloc[0]), "last": str(x["d"].iloc[-1]), "last_v": float(x["v"].iloc[-1]),
                            "tail": [[str(a), float(b)] for a, b in zip(x["d"].tail(3), x["v"].tail(3))]}
    except Exception as e:
        out["fred"][fid] = {"ok": False, "err": str(e)[:120]}
json.dump(out, open("probe/res_reer.json", "w"), ensure_ascii=False)
print(json.dumps({k: out[k] for k in ("bis", "fred")}, ensure_ascii=False)[:3000])
