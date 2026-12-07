
# run_sim.py — run MC for one ticker and save raw results
import sys, time, pickle
from .. import settings as S
import numpy as np, pandas as pd
from . import gridlib as gl, cgarch as cg, engine as en, config as cf

def run(ticker, n=200000, H=2520, seed=11, w_bust=cf.W_BUST, theta=None, tag="", verbose=True, p_arith=None, save=True):
    sp = cf.build_spec(ticker, w_bust=w_bust, theta=theta)
    if p_arith is not None: sp["drift"]["p_arith"] = p_arith
    t0 = time.time()
    out = en.simulate(sp["g"], sp["pool"], sp["st"], sp["a"], sp["b"], sp["dy"], sp["drift"], n=n, H=H, seed=seed, verbose=False)
    out["spec"] = dict(ticker=ticker, st=sp["st"], a=sp["a"], b=sp["b"], dy=sp["dy"], drift=sp["drift"], cfg=sp["cfg"], Uname=sp["Uname"],
                       g={k: v for k, v in sp["g"].items() if k not in ("sig","q","z")})
    if verbose: print("%s simulated n=%d H=%d in %.1fs" % (ticker, n, H, time.time()-t0), flush=True)
    if save:
        pickle.dump(out, open(f"{S.OUT}/sim_{ticker}{tag}.pkl", "wb"), protocol=4)
    return out

def quick_summary(out):
    st = out["spec"]["st"]; piv = out["piv"]; n = out["n"]
    fd = gl.future_trading_days(gl.ASOF, out["H"])
    def d(t):
        t = int(round(t))
        return fd[t-1].date() if t >= 1 else "past(t=%d)" % t
    if out["mode0"] == 0:
        hold_i = (piv["i_t"][0] <= 0); hold_c = (piv["c_t"][0] <= 0); conf = piv["conf_t"][0] > 0
        print("  P(bottom intraday low already in [%.2f]) = %.1f%% | P(closing low already in [%.2f]) = %.1f%% | bottom confirmed within horizon: %.1f%%" % (st["X_i"], hold_i.mean()*100, st["X_c"], hold_c.mean()*100, conf.mean()*100))
        Ulow_hold = (piv["U_t"][0] <= 0)
        print("  P(underlying closing trough already in) = %.1f%%" % (Ulow_hold.mean()*100))
        nb = ~hold_i
        pr = piv["i"][0][nb]; tt = piv["i_t"][0][nb]
        print("  new-low branch (%.1f%%): bottom price pct [5,10,25,50,75,90,95] = %s ; date pct = %s" % (nb.mean()*100, np.round(np.percentile(pr, [5,10,25,50,75,90,95]),2), [str(d(x)) for x in np.percentile(tt, [5,10,25,50,75,90,95])]))
        allp = piv["i"][0]
        print("  bottom price (all paths) pct [5,10,25,50,75,90] = %s" % np.round(np.percentile(allp, [5,10,25,50,75,90]),2))
        ct = piv["conf_t"][0][conf]
        print("  bottom confirmation date pct [10,25,50,75,90] = %s" % [str(d(x)) for x in np.percentile(ct, [10,25,50,75,90])])
        # top
        has2 = np.isfinite(piv["i"][1]); c2 = piv["conf_t"][1] > 0
        print("  top: recorded %.1f%% (confirmed %.1f%%, censored-in-progress %.1f%%)" % (has2.mean()*100, c2.mean()*100, (has2 & ~c2).mean()*100))
        tp = piv["i"][1][c2]; tt = piv["i_t"][1][c2]
        print("  top price (confirmed) pct [5,10,25,50,75,90,95] = %s ; date pct = %s" % (np.round(np.percentile(tp, [5,10,25,50,75,90,95]),1), [str(d(x)) for x in np.percentile(tt, [5,10,25,50,75,90,95])]))
        mult = piv["i"][1][c2]/piv["i"][0][c2]
        print("  top/bottom multiple pct [5,25,50,75,95] = %s" % np.round(np.percentile(mult, [5,25,50,75,95]),2))
        ub = np.exp(piv["U"][0])*st["U_now"]; ut = np.exp(piv["U"][1][c2])*st["U_now"]
        print("  underlying at bottom (rel. now) pct [5,25,50,75,95] = %s ; U top/bottom gain pct = %s" % (np.round(np.percentile(np.exp(piv["U"][0])-1, [5,25,50,75,95])*100,1), np.round((np.percentile(np.exp(piv["U"][1][c2]-piv["U"][0][c2]), [5,25,50,75,95])-1)*100,0)))
    cps = out["cps"]
    for h in (63, 126, 252, 504, 756, 1260, 2520):
        if h in cps:
            ci = cps.index(h)
            print("  horizon %4d d: close pct[5,25,50,75,95]=%s | min pct[5,25,50,75]=%s | max pct[25,50,75,95]=%s | P(close>P0)=%.0f%%" % (h, np.round(np.percentile(out["cp"]["P"][ci], [5,25,50,75,95]),1), np.round(np.percentile(out["cp"]["mn"][ci], [5,25,50,75]),1), np.round(np.percentile(out["cp"]["mx"][ci], [25,50,75,95]),1), (out["cp"]["P"][ci] > st["P0"]).mean()*100))
    print("  vol path median (ann %%) at t=", [(int(t), round(float(v[1])*100)) for t, v in zip(out["q_t"], out["q_vol"]) if t in (1, 20, 60, 125, 250, 500, 1000, 2500)])

if __name__ == "__main__":
    tk = sys.argv[1]; n = int(sys.argv[2]) if len(sys.argv) > 2 else 200000
    out = run(tk, n=n)
    quick_summary(out)
