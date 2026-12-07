
# build_report.py — assemble summary tables (CSV/Markdown) and a digest of all headline numbers from result_*.json
import sys, json, glob
from .. import settings as S
import numpy as np, pandas as pd
from . import config as cf, post as po
OUT = S.OUT
import os as _os
TK = [t for t in cf.ORDER if _os.path.exists(f"{S.OUT}/result_{t}.json") and json.load(open(f"{S.OUT}/result_{t}.json")).get("mode") != "up"]
R = {t: json.load(open(f"{OUT}/result_{t}.json")) for t in TK}
GF = json.load(open(f"{OUT}/grid_fair.json"))
def d(t): return po.date_of(t).strftime("%Y-%m-%d")
def rank_rows(t, kind):
    r = R[t]; cells = pd.DataFrame(r[kind]["cells"]); rows = []
    ps = [int(round(x*100)) for x in cells["prob"].head(3)]
    for k in range(3):
        c = cells.iloc[k]
        rows.append(dict(ticker=t, kind="바닥" if kind == "bottom" else "고점", rank="%d순위" % (k+1), price_zone=c["zone_label"], price_med=round(c["p_med"], 2), window=c["win_label"], date_med=d(c["t_med"]),
                         date_range="%s~%s" % (d(c["t_lo"]), d(c["t_hi"])), prob_pct=ps[k]))
    rest = cells.iloc[3:]
    w = rest["prob"].values/rest["prob"].sum()
    rows.append(dict(ticker=t, kind="바닥" if kind == "bottom" else "고점", rank="4순위 이하 통합", price_zone="(그 외 모든 조합)", price_med=round(float(np.sum(w*rest["p_med"].values)), 2), window="", date_med="", date_range="", prob_pct=100-sum(ps)))
    return rows
allr = []
for t in TK: allr += rank_rows(t, "bottom") + rank_rows(t, "top")
RT = pd.DataFrame(allr); RT.to_csv(f"{OUT}/rank_tables.csv", index=False)
# summary table
S = []
for t in TK:
    r = R[t]; B = r["bottom"]; T = r["top"]; h = r["horizon"]["63"]; f = GF[t]["fair"]; Q = r["Q"]
    qi = {q: i for i, q in enumerate(Q)}
    buy_lo = B["all_price_q"]["0.25"]; buy_hi = h["min_q"][qi[0.9]]; sell_lo = max(T["price_q"]["0.25"], h["max_q"][qi[0.5]]); sell_hi = T["price_q"]["0.75"]
    S.append(dict(ticker=t, price=r["price"], fair_lo=round(f["fair_lo"], 2), fair_mid=round(f["fair_mid"], 2), fair_hi=round(f["fair_hi"], 2), gap_pct=round(f["gap_pct"], 1),
                  st_low_med=round(h["min_q"][qi[0.5]], 2), st_low_10=round(h["min_q"][qi[0.1]], 2), st_low_90=round(h["min_q"][qi[0.9]], 2), st_low_mode_week="%s~%s" % (h["min_mode_week"]["start"], h["min_mode_week"]["end"]), st_low_date_med=h["min_t_q"][1],
                  st_high_med=round(h["max_q"][qi[0.5]], 2), st_high_10=round(h["max_q"][qi[0.1]], 2), st_high_90=round(h["max_q"][qi[0.9]], 2), st_high_mode_week="%s~%s" % (h["max_mode_week"]["start"], h["max_mode_week"]["end"]), st_high_date_med=h["max_t_q"][1],
                  prior_low=r["state"]["prior_low"], prior_low_date=r["state"]["prior_low_date"], p_bottom_in=round(B["p_hold"]*100), p_bottom_in_M1=round(B["p_hold_M1"]*100, 1), p_emp=None if B["p_hold_emp"] is None else round(B["p_hold_emp"]*100, 1),
                  p_close_low_holds_M1=round(B["p_hold_close_M1"]*100), prior_low_close=r["state"]["prior_low_close"],
                  newlow_med=round(B["newlow_price_q"]["0.5"], 2), newlow_25=round(B["newlow_price_q"]["0.25"], 2), newlow_75=round(B["newlow_price_q"]["0.75"], 2), newlow_10=round(B["newlow_price_q"]["0.1"], 2), newlow_90=round(B["newlow_price_q"]["0.9"], 2),
                  newlow_date_med=B["newlow_t_q"]["0.5"], newlow_date_10=B["newlow_t_q"]["0.1"], newlow_date_90=B["newlow_t_q"]["0.9"], newlow_mode="$%.2f @ %s" % (B["newlow_mode_price"], B["newlow_mode_date"]),
                  top_med=round(T["price_q"]["0.5"], 2), top_10=round(T["price_q"]["0.1"], 2), top_25=round(T["price_q"]["0.25"], 2), top_75=round(T["price_q"]["0.75"], 2), top_90=round(T["price_q"]["0.9"], 2),
                  top_date_med=T["t_q"]["0.5"], top_date_10=T["t_q"]["0.1"], top_date_25=T["t_q"]["0.25"], top_date_75=T["t_q"]["0.75"], top_date_90=T["t_q"]["0.9"], top_mode="$%.2f @ %s" % (T["mode_price"], T["mode_date"]),
                  prior_top=T["prior_top"], p_top_ge_prior_top=round(T["p_above_prior_top"]*100), w_M4=T["w_M4"],
                  top_if_hold_med=round(T["cond_hold"]["price_q"]["0.5"], 2), top_if_hold_date=T["cond_hold"]["t_q"]["0.5"], top_if_newlow_med=round(T["cond_newlow"]["price_q"]["0.5"], 2), top_if_newlow_date=T["cond_newlow"]["t_q"]["0.5"],
                  max3y_med=round(r["max3y"]["price_q"]["0.5"], 2), max3y_10=round(r["max3y"]["price_q"]["0.1"], 2), max3y_90=round(r["max3y"]["price_q"]["0.9"], 2), p_max3y_first_month=round(r["max3y"]["p_first_month"]*100), p_max3y_ge_prior_top=round(r["max3y"]["p_ge_prior_top"]*100),
                  p_below_prior_low_3y=round(r["min3y"]["p_below_prior_low"]*100),
                  close_1y_med=round(r["horizon"]["252"]["close_q"][qi[0.5]], 2), close_1y_25=round(r["horizon"]["252"]["close_q"][qi[0.25]], 2), close_1y_75=round(r["horizon"]["252"]["close_q"][qi[0.75]], 2), p_up_1y=round(r["horizon"]["252"]["p_up"]*100),
                  buy_grid="%.2f~%.2f" % (buy_lo, buy_hi), sell_grid="%.2f~%.2f" % (sell_lo, sell_hi), vol_now=round(r["vol_now"]*100), vol_lr=round(r["vol_lr"]*100), theta=r["theta"], forced=r["forced"], x_now=round(r["x_now"], 3),
                  U_depth=round(r["state"]["U_depth"]*100, 1), U_peak_date=r["state"]["U_peak_date"], grid_levels=GF[t]["grid_levels"]))
ST = pd.DataFrame(S); ST.to_csv(f"{OUT}/summary_table.csv", index=False)
pd.set_option("display.width", 300); pd.set_option("display.max_columns", 80); pd.set_option("display.max_rows", 200)
print(ST.set_index("ticker").T.to_string())
print()
print(RT.to_string(index=False))
