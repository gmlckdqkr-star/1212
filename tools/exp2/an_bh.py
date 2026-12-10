"""1번 BH(틀린 발견 비율 10%): 장부(docs/experiments_pvalues.json)의 p 있는 가설 전체. 계획: docs/multitest_plan.md.

    python tools/exp2/an_bh.py <multitest_a.json> <결과.json> [이번 차례 p json ...]"""
import json, sys
import numpy as np

def bh(ps, q=0.10):
    ps = np.asarray(ps, float); o = np.argsort(ps, kind="stable"); m = len(ps); k = 0
    for r, i in enumerate(o, 1):
        if ps[i] <= q * r / m: k = r
    keep = np.zeros(m, bool); keep[o[:k]] = True
    return keep, (q * k / m if k else 0.0)

if __name__ == "__main__":
    A = json.load(open(sys.argv[1]))["recompute"]
    L = json.load(open("docs/experiments_pvalues.json"))
    rows = [dict(r) for r in L["rows"] if r.get("p") is not None]
    new_p = {"gr_oil_jump": A["oil_jump"]["p_20000"], "gr_grain_jump": A["grain_jump"]["p_20000"],
             "sent_breadth_q10_lo": A["breadth_q10_lo"]["p_20000"], "bot_SECTOR": A["sector_bottom"]["p_20000"]}
    for r in rows:
        if r["id"] in new_p: r["p_old"] = r["p"]; r["p"] = new_p[r["id"]]
    res = dict(m=len(rows), q=0.10)
    keep, thr = bh([r["p"] for r in rows]); res["threshold"] = thr
    for r, k in zip(rows, keep): r["bh"] = bool(k)
    nl = [r for r in rows if not r["family"].startswith("거인들")]; k2, t2 = bh([r["p"] for r in nl])
    res["ref_no_legends"] = dict(m=len(nl), threshold=t2, kept=[r["id"] for r, k in zip(nl, k2) if k])
    fam = {}
    for f in sorted({r["family"] for r in rows}):
        g = [r for r in rows if r["family"] == f]; kk, tt = bh([r["p"] for r in g]); fam[f] = dict(m=len(g), kept=[r["id"] for r, k in zip(g, kk) if k])
    res["ref_within_family"] = fam
    extra = []
    for f in sys.argv[3:]:
        extra += json.load(open(f))
    if extra:
        allr = rows + extra; k3, t3 = bh([r["p"] for r in allr])
        res["ref_with_this_round"] = dict(m=len(allr), threshold=t3, kept=[r["id"] for r, k in zip(allr, k3) if k])
    res["passed_signals"] = [dict(id=r["id"], name=r["name"], p=r["p"], p_old=r.get("p_old"), bh=r["bh"]) for r in rows if r.get("passed")]
    res["kept_all"] = [dict(id=r["id"], p=r["p"], passed=r.get("passed")) for r in rows if r["bh"]]
    print(json.dumps({k: v for k, v in res.items() if k != "ref_within_family"}, ensure_ascii=False, indent=1))
    json.dump(res, open(sys.argv[2], "w"), ensure_ascii=False, indent=1)
