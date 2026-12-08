
import sys
from .. import settings as S
import numpy as np, pandas as pd
from . import gridlib as gl, cycles as cy, cycle_state as cs_
pd.set_option("display.width", 250); pd.set_option("display.max_rows", 200)
e = cy.extended_etf("SOXL", "SEMI", 3)
lo = e["Low"].values; hi = e["High"].values; cl = e["Close"].values; dates = e.index
px = cs_.soxx_px().reindex(dates).ffill().values          # SOXX 환산(기준일 종가 기준; 아래에서는 비율로만 쓴다)
def instances(min_drop=0.85, bounce=0.55, up=5.0):
    """within each major bear (from a major top), each running intraday low L after decline>=min_drop; fire when close >= L*(1+bounce) before a new low; outcome: x5 reached (high>=5L) before low< L ?"""
    rows = []
    # major tops via big zigzag
    n = len(lo); mx = hi[0]; mx_i = 0; L = None; L_i = None; fired = False
    i = 0
    while i < n:
        if hi[i] > mx and (L is None or hi[i] >= up*L or True):
            pass
        i += 1
    return rows
# simpler: scan all days; maintain running max (major top) reset when x5 from the low achieved
rows = []
top = hi[0]; top_i = 0; L = lo[0]; L_i = 0; fired = False; in_bear = False
for i in range(1, len(lo)):
    if not in_bear:
        if hi[i] > top: top, top_i = hi[i], i
        if lo[i] <= top*(1-0.80): in_bear = True; L = lo[i]; L_i = i; fired = False
    else:
        if lo[i] < L: L, L_i = lo[i], i; fired = False
        else:
            if hi[i] >= 5.0*L:      # major bottom confirmed -> new bull
                in_bear = False; top = hi[i]; top_i = i; continue
            if (not fired) and cl[i] >= L*1.55 and (1 - L/top) >= 0.85:
                fired = True
                # outcome
                j = i+1; res = None
                while j < len(lo):
                    if lo[j] < L: res = False; break
                    if hi[j] >= 5.0*L: res = True; break
                    j += 1
                # further stats: final major bottom of this bear
                rows.append(dict(t0=dates[i].date(), top_date=dates[top_i].date(), months_from_top=round((i-top_i)/21.0, 1), low_date=dates[L_i].date(), low=L, drop_at_low=round((L/top-1)*100, 1), close_t0=cl[i], bounce=round((cl[i]/L-1)*100), soxx_dd_at_low=round((px[L_i]/px[top_i]-1)*100, 1), held=res, resolved_days=(j-i) if res is not None else None))
D = pd.DataFrame(rows)
# add final outcome: lowest low after t0 until x5 confirmation relative to t0 close, and date
out = []
for _, r in D.iterrows():
    i = dates.get_loc(pd.Timestamp(r["t0"])); L = r["low"]; m = L; m_i = None; j = i+1
    while j < len(lo):
        if lo[j] < m: m = lo[j]; m_i = j
        if hi[j] >= 5.0*m: break
        j += 1
    out.append(dict(final_low_vs_t0=round((m/r["close_t0"]-1)*100, 1), final_low_vs_prevlow=round((m/L-1)*100, 1), months_to_final=round(((m_i - i)/21.0), 1) if m_i is not None else 0.0, final_date=dates[m_i].date() if m_i is not None else r["low_date"], confirmed=(j < len(lo))))
D = pd.concat([D, pd.DataFrame(out)], axis=1)
print(D.to_string(index=False))
c = D[D["held"].notna()]
print("\nbig-frame analog instances (SOXL-type 3x; decline>=85%% from major top; close bounced >=55%% off the low): n=%d ; low held as MAJOR bottom (x5 before undercut): %d (%.0f%%)" % (len(c), c["held"].sum(), c["held"].mean()*100))
nh = c[c["held"] == False]
print("not held: final major low vs t0 close: median %.0f%% (IQR %.0f..%.0f) ; vs previous low: median %.0f%% ; months to final low: median %.1f (IQR %.1f..%.1f)" % (nh["final_low_vs_t0"].median(), nh["final_low_vs_t0"].quantile(0.25), nh["final_low_vs_t0"].quantile(0.75), nh["final_low_vs_prevlow"].median(), nh["months_to_final"].median(), nh["months_to_final"].quantile(0.25), nh["months_to_final"].quantile(0.75)))
# by bear episode
print(c.groupby("top_date").agg(n=("held", "size"), held=("held", "sum")).to_string())
D.to_csv(S.OUT + "/big_analog_instances.csv", index=False)
