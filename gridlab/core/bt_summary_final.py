
# bt_summary_final.py — compact summary of the walk-forward validation (final spec, tag _F) + analog statistics
import sys, glob, pickle
from .. import settings as S
import numpy as np, pandas as pd
from . import bt_analysis as ba
OUT = S.OUT
rows = []
for Uname in ("SEMI", "NDX", "SPX"):
    fs = sorted(glob.glob(f"{OUT}/bt_{Uname}_F_part*.csv")); df = pd.concat([pd.read_csv(f) for f in fs])
    cells = ba.analyze(Uname)
    for lev in ("L3", "L1"):
        d = df[df["lev"] == lev]; dc = d[d["r_bot_conf"]]; c = cells[cells["lev"] == lev]
        b = c.dropna(subset=["b_rank"]); t = c.dropna(subset=["t_rank"])
        cov = lambda v: float(((v >= 0.1) & (v <= 0.9)).mean()*100) if len(v) else np.nan
        rec = dict(underlying=Uname, leverage=lev, n_instances=int(len(dc)), first=str(d["t0"].min()), last=str(d["t0"].max()),
                   hold_pred=round(dc["p_hold_i"].mean()*100, 1), hold_real=round(dc["r_hold_i"].mean()*100, 1),
                   bottom_rank1_hit=round((b["b_rank"] == 1).mean()*100), bottom_rank1_pred=round(b["b_p1"].mean()*100), bottom_top3_hit=round((b["b_rank"] <= 3).mean()*100), bottom_top3_pred=round(b["b_p3"].mean()*100),
                   top_rank1_hit=round((t["t_rank"] == 1).mean()*100) if len(t) else np.nan, top_rank1_pred=round(t["t_p1"].mean()*100) if len(t) else np.nan,
                   top_top3_hit=round((t["t_rank"] <= 3).mean()*100) if len(t) else np.nan, top_top3_pred=round(t["t_p3"].mean()*100) if len(t) else np.nan,
                   cov80_bottom_price=round(cov(c["pit_bot"].dropna())), cov80_top_price_M1=round(cov(c["pit_top_M1"].dropna())), cov80_top_price_mix=round(cov(c["pit_top_MIX"].dropna())) if "pit_top_MIX" in c else np.nan,
                   cov80_top_date_M1=round(cov(c["pit_topt_M1"].dropna())), cov80_top_date_mix=round(cov(c["pit_topt_MIX"].dropna())) if "pit_topt_MIX" in c else np.nan,
                   pitmean_top_M1=round(c["pit_top_M1"].mean(), 2), pitmean_top_mix=round(c["pit_top_MIX"].mean(), 2) if "pit_top_MIX" in c else np.nan,
                   cov80_price_1y=round(cov(d["pit_P252"].dropna())), cov80_price_3y=round(cov(d["pit_P756"].dropna())), pitmean_price_1y=round(d["pit_P252"].mean(), 2), pitmean_price_3y=round(d["pit_P756"].mean(), 2),
                   pitmean_newlow_price=round(d["pit_bot_newlow"].mean(), 2), pitmean_newlow_date=round(d["pit_bott_newlow"].mean(), 2))
        rows.append(rec)
S = pd.DataFrame(rows); S.to_csv(f"{OUT}/backtest_summary.csv", index=False)
pd.set_option("display.width", 300); pd.set_option("display.max_columns", 60)
print(S.T.to_string())
# selected examples (SEMI L3)
fs = sorted(glob.glob(f"{OUT}/bt_SEMI_F_part*.csv")); df = pd.concat([pd.read_csv(f) for f in fs]); d = df[df["lev"] == "L3"].sort_values("t0")
ex = d[d["t0"].isin(["2000-12-27", "2002-10-11", "2008-11-26", "2020-03-24", "2022-06-02", "2022-10-28", "2025-04-09"])]
print(ex[["t0","vol_now","p_hold_i","r_hold_i","r_bot","s_bot_q10","s_bot_q50","s_bot_q90","r_top","s_top_q10","s_top_q50","s_top_q90","pit_top","r_top_t","s_topt_q10","s_topt_q50","s_topt_q90","r_mult"]].round(3).to_string(index=False))
ex.to_csv(f"{OUT}/backtest_examples_SEMI3x.csv", index=False)
# analog statistics
for Uname in ("SEMI", "NDX"):
    a = pd.read_csv(f"{OUT}/analog_instances_{Uname}.csv")
    a2 = a.dropna(subset=["U_252"])
    print(Uname, "analog n=%d held=%.0f%% | 3x fwd median 126d %.1f%% 252d %.1f%% P(3x>0 @252d) %.0f%% | U fwd median 252d %.1f%% | not-held 3x bottom vs t0 median %.1f%% (IQR %.1f..%.1f), days to final median %.0f | 3x top mult median %.1f (IQR %.1f..%.1f), days to top median %.0f | rv next252 median %.0f%%" % (
        len(a), a["held"].mean()*100, a2["L3_126"].median(), a2["L3_252"].median(), (a2["L3_252"] > 0).mean()*100, a2["U_252"].median(),
        a.loc[~a["held"], "L3_bottom_vs_t0"].median(), a.loc[~a["held"], "L3_bottom_vs_t0"].quantile(0.25), a.loc[~a["held"], "L3_bottom_vs_t0"].quantile(0.75), a.loc[~a["held"], "days_to_final"].median(),
        a["L3_top_mult_bottom"].median(), a["L3_top_mult_bottom"].quantile(0.25), a["L3_top_mult_bottom"].quantile(0.75), a["days_to_top"].median(), a2["rv_252"].median()))
