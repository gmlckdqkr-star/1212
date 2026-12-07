
# bt_analysis.py — walk-forward validation: PIT calibration of M1, M4, and the 50/50 mixture; scenario-cell hit rates
import sys, pickle, glob
from .. import settings as S
import numpy as np, pandas as pd
from scipy import stats
pd.set_option("display.width", 300); pd.set_option("display.max_columns", 60); pd.set_option("display.max_rows", 500)
rng = np.random.default_rng(5)
def pit(sim, real, w=None):
    sim = np.asarray(sim, dtype=float)
    if w is None: lo = (sim < real).mean(); hi = (sim <= real).mean()
    else: w = w/w.sum(); lo = w[sim < real].sum(); hi = w[sim <= real].sum()
    return lo + (hi-lo)*rng.random()
BW = [0, 18, 79, 142, 206, 270, 394, 520]           # bottom windows (trading-day offsets): <=0, (0,18], (18,79] ...
TW = [0, 18, 142, 270, 394, 520, 645, 770]          # top windows
STEP = {("SEMI","L3"): 0.64, ("SEMI","L1"): 0.856, ("NDX","L3"): 0.7225, ("NDX","L1"): 0.9025, ("SPX","L3"): 0.78, ("SPX","L1"): 0.9216}
TRAT = {("SEMI","L3"): 2.0, ("SEMI","L1"): 1.25, ("NDX","L3"): 1.65, ("NDX","L1"): 1.18, ("SPX","L3"): 1.45, ("SPX","L1"): 1.13}
def cell_probs(zi, wi, w):
    key = zi.astype(np.int64)*100 + wi.astype(np.int64)
    u, inv = np.unique(key, return_inverse=True)
    p = np.bincount(inv, weights=w)/w.sum()
    return dict(zip(u.tolist(), p.tolist()))
def analyze(Uname, tag="_F", min_legs=3):
    fs = sorted(glob.glob(f"{S.OUT}/btarr_{Uname}{tag}_part*.pkl"))
    A = []
    for f in fs: A += pickle.load(open(f, "rb"))
    A = sorted(A, key=lambda a: (a["lev"], a["t0"]))
    rows = []
    for a in A:
        key = (Uname, a["lev"]); P0 = a["P0"]
        sb = a["sb"].astype(float); sbt = a["sbt"].astype(float); n = len(sb)
        rec = dict(U=Uname, lev=a["lev"], t0=a["t0"].date(), nlegs=len(a["leg_mult"]), bot_done=a["rbconf"], top_done=a["rtconf"])
        prev_low = a["prev_low"]/P0
        # --- bottom cells (M1)
        ratio = STEP[key]
        zb = np.where(sbt <= 0, 0, np.floor(np.log(np.minimum(sb, prev_low*(1-1e-7))/prev_low)/np.log(ratio)).astype(int) + 1)
        wb = np.searchsorted(BW, sbt, side="left")
        cp = cell_probs(zb, wb, np.ones(n))
        if a["rbconf"]:
            rb = a["rb"]; rbt = a["rbt"]
            rz = 0 if rbt <= 0 else int(np.floor(np.log(min(rb, prev_low*(1-1e-7))/prev_low)/np.log(ratio))) + 1
            rw = int(np.searchsorted(BW, rbt, side="left"))
            rk = rz*100 + rw
            ranked = sorted(cp.items(), key=lambda kv: -kv[1])
            keys = [k for k, v in ranked]
            rec.update(b_rank=(keys.index(rk)+1) if rk in keys else 99, b_p1=ranked[0][1], b_p3=sum(v for k, v in ranked[:3]), b_preal=cp.get(rk, 0.0),
                       b_hold_pred=cp.get(0, 0.0), b_hold_real=(rz == 0))
            rec["pit_bot"] = pit(sb, rb)
            # zone-only (price marginal) ranking
            zp = np.bincount(zb, minlength=40)/n; zr = np.argsort(-zp)
            rec.update(bz_rank=int(np.where(zr == rz)[0][0])+1 if rz < 40 else 99, bz_p1=zp[zr[0]], bz_p3=zp[zr[:3]].sum())
        # --- top: M1, M4, mixture
        if a["rtconf"] and a["rbconf"]:
            rt = a["rt"]; rtt = a["rtt"]
            c = a["stc"]; stp = a["stp"][c].astype(float); stt = a["stt"][c].astype(float)
            rec["pit_top_M1"] = pit(stp, rt); rec["pit_topt_M1"] = pit(stt, rtt)
            if len(a["leg_mult"]) >= min_legs:
                lm = np.log(a["leg_mult"]); ld = np.log(np.maximum(a["leg_days"], 3)); nl = len(lm); cc = 0.5*nl**(-0.2)
                j = rng.integers(0, nl, n)
                m4p = sb*np.exp(lm[j] + cc*lm.std()*rng.standard_normal(n)); m4t = sbt + np.maximum(np.round(np.exp(ld[j] + cc*ld.std()*rng.standard_normal(n))), 1)
                rec["pit_top_M4"] = pit(m4p, rt); rec["pit_topt_M4"] = pit(m4t, rtt)
                rec["pit_top_MIX"] = 0.5*(rec["pit_top_M1"] + rec["pit_top_M4"]); rec["pit_topt_MIX"] = 0.5*(rec["pit_topt_M1"] + rec["pit_topt_M4"])
                # cells for mixture
                allp = np.concatenate([stp, m4p]); allt = np.concatenate([stt, m4t]); w = np.concatenate([np.full(len(stp), 0.5/len(stp)), np.full(n, 0.5/n)])
                prev_top = a["prev_top"]/P0; tr = TRAT[key]
                zt = np.floor(np.log(allp/prev_top)/np.log(tr)).astype(int) + 50
                wt = np.searchsorted(TW, allt, side="left")
                cpt = cell_probs(zt, wt, w)
                rzt = int(np.floor(np.log(rt/prev_top)/np.log(tr))) + 50; rwt = int(np.searchsorted(TW, rtt, side="left")); rk = rzt*100 + rwt
                ranked = sorted(cpt.items(), key=lambda kv: -kv[1]); keys = [k for k, v in ranked]
                rec.update(t_rank=(keys.index(rk)+1) if rk in keys else 99, t_p1=ranked[0][1], t_p3=sum(v for k, v in ranked[:3]), t_preal=cpt.get(rk, 0.0), t_ncell=len(ranked))
                # M1-only cells
                zt1 = np.floor(np.log(stp/prev_top)/np.log(tr)).astype(int) + 50; wt1 = np.searchsorted(TW, stt, side="left")
                cp1 = cell_probs(zt1, wt1, np.ones(len(stp))); ranked1 = sorted(cp1.items(), key=lambda kv: -kv[1]); keys1 = [k for k, v in ranked1]
                rec.update(t1_rank=(keys1.index(rk)+1) if rk in keys1 else 99, t1_p1=ranked1[0][1], t1_p3=sum(v for k, v in ranked1[:3]))
        rows.append(rec)
    return pd.DataFrame(rows)
def summ(df, name):
    for lev in ("L3","L1"):
        d = df[df["lev"] == lev]
        if len(d) == 0: continue
        print("=== %s %s: instances %d" % (name, lev, len(d)))
        b = d.dropna(subset=["b_rank"])
        print("  BOTTOM cells (M1): hit@1 %.0f%% (mean predicted prob of rank-1 cell %.0f%%) | hit@3 %.0f%% (mean predicted cum prob of top-3 %.0f%%) | mean prob assigned to realized cell %.1f%% | n=%d" % (
            (b["b_rank"] == 1).mean()*100, b["b_p1"].mean()*100, (b["b_rank"] <= 3).mean()*100, b["b_p3"].mean()*100, b["b_preal"].mean()*100, len(b)))
        print("  BOTTOM price-zone only: hit@1 %.0f%% (pred %.0f%%) | hit@3 %.0f%% (pred %.0f%%) | 'already in' predicted %.0f%% vs realized %.0f%%" % ((b["bz_rank"] == 1).mean()*100, b["bz_p1"].mean()*100, (b["bz_rank"] <= 3).mean()*100, b["bz_p3"].mean()*100, b["b_hold_pred"].mean()*100, b["b_hold_real"].mean()*100))
        t = d.dropna(subset=["t_rank"])
        if len(t):
            print("  TOP cells (M1+M4 mix): hit@1 %.0f%% (pred %.0f%%) | hit@3 %.0f%% (pred %.0f%%) | mean prob of realized cell %.1f%% | n=%d || M1-only: hit@1 %.0f%% (pred %.0f%%) hit@3 %.0f%% (pred %.0f%%)" % (
                (t["t_rank"] == 1).mean()*100, t["t_p1"].mean()*100, (t["t_rank"] <= 3).mean()*100, t["t_p3"].mean()*100, t["t_preal"].mean()*100, len(t),
                (t["t1_rank"] == 1).mean()*100, t["t1_p1"].mean()*100, (t["t1_rank"] <= 3).mean()*100, t["t1_p3"].mean()*100))
        for c in ["pit_bot","pit_top_M1","pit_top_M4","pit_top_MIX","pit_topt_M1","pit_topt_M4","pit_topt_MIX"]:
            if c in d:
                v = d[c].dropna()
                if len(v) > 4:
                    print("  %-13s n=%2d mean %.2f | 80%% band coverage %.0f%% | 50%% band %.0f%% | <0.1: %.0f%% >0.9: %.0f%% | KS %.2f" % (c, len(v), v.mean(), ((v >= 0.1) & (v <= 0.9)).mean()*100, ((v >= 0.25) & (v <= 0.75)).mean()*100, (v < 0.1).mean()*100, (v > 0.9).mean()*100, stats.kstest(v, "uniform").statistic))
if __name__ == "__main__":
    res = {}
    for Uname in sys.argv[1:]:
        df = analyze(Uname); res[Uname] = df; summ(df, Uname)
        df.to_csv(f"{S.OUT}/bt_cells_{Uname}.csv", index=False)
