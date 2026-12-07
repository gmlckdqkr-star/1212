
# touch_tables.py — probability of touching price levels within horizons (blended weights), per ticker
import sys, json, pickle
from .. import settings as S
import numpy as np, pandas as pd
from . import post as po, config as cf
CUSTOM = {"SOXL": dict(down=[30.88, 24.61, 20, 15, 10, 5, 2], up=[48.67, 60, 75, 100, 150, 200, 302])}
HS = [21, 63, 126, 252, 504, 756, 1260]
def run(tk):
    out = po.load_sim(tk); r = json.load(open(f"{S.OUT}/result_{tk}.json"))
    P0 = r["price"]; pF = r["bottom"]["p_hold"]; pM1 = r["bottom"]["p_hold_M1"]
    hold = out["piv"]["i_t"][0] <= 0
    w = np.where(hold, pF/max(pM1, 1e-9), (1-pF)/max(1-pM1, 1e-9)); w = w/w.sum()
    if tk in CUSTOM: down = CUSTOM[tk]["down"]; up = CUSTOM[tk]["up"]
    else:
        pl = r["state"]["prior_low"]; pt = r["top"]["prior_top"]
        down = [round(P0*0.95, 2), round(pl, 2), round(P0*0.85, 2), round(P0*0.75, 2), round(P0*0.6, 2), round(P0*0.4, 2)]
        up = [round(P0*1.1, 2), round(P0*1.25, 2), round(pt, 2), round(P0*1.5, 2), round(P0*2, 2), round(P0*3, 2)]
        down = sorted(set(down), reverse=True); up = sorted(set(up))
    rows = []
    for lv in down:
        rec = dict(ticker=tk, side="하락 터치(<=)", level=lv, vs_now_pct=round((lv/P0-1)*100, 1))
        for h in HS:
            ci = out["cps"].index(h); rec["%dd" % h] = round(float(w[out["cp"]["mn"][ci] <= lv].sum())*100, 1)
        rows.append(rec)
    for lv in up:
        rec = dict(ticker=tk, side="상승 터치(>=)", level=lv, vs_now_pct=round((lv/P0-1)*100, 1))
        for h in HS:
            ci = out["cps"].index(h); rec["%dd" % h] = round(float(w[out["cp"]["mx"][ci] >= lv].sum())*100, 1)
        rows.append(rec)
    return pd.DataFrame(rows)
if __name__ == "__main__":
    pd.set_option("display.width", 250)
    allr = []
    import os as _os
    for tk in cf.CFG:
        if not _os.path.exists(f"{S.OUT}/sim_{tk}.pkl"): continue
        df = run(tk); allr.append(df)
        if tk in ("SOXL",): print(df.to_string(index=False))
    A = pd.concat(allr); A.to_csv(S.OUT + "/touch_tables.csv", index=False)
    print(A[A["ticker"] != "SOXL"].to_string(index=False))
