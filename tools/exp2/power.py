"""2번 가: 지금 3배 표본(116건)으로 55%·58% 실력을 잡을 확률(검정력). 계획: docs/lev_power_plan.md.

    python tools/exp2/power.py <백테스트 work 폴더> <결과.json>"""
import json, os, sys
import numpy as np, pandas as pd
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); sys.path.insert(0, ROOT)
from gridlab.calib import bottom_skill as bs

def auc(y, p):
    a = p[y == 1]; b = p[y == 0]
    return ((a[:, None] > b[None, :]).sum() + 0.5 * (a[:, None] == b[None, :]).sum()) / (len(a) * len(b))

def find_c(b, target, rng, n=200000):
    lo, hi = 0.0, 3.0; x = rng.standard_normal(n); u = rng.random(n); L = np.log(b / (1 - b))
    for _ in range(30):
        c = 0.5 * (lo + hi); pi = 1 / (1 + np.exp(-(L + c * x))); y = (u < pi).astype(int)
        k = rng.choice(n, 6000, replace=False); a = auc(y[k], pi[k])
        if a < target: lo = c
        else: hi = c
    return 0.5 * (lo + hi)

def make(skel, b, c, rng):
    L = np.log(b / (1 - b)); x = rng.standard_normal(len(skel)); pi = 1 / (1 + np.exp(-(L + c * x)))
    y = (rng.random(len(skel)) < pi).astype(float)
    parts = [bs.walk(g.assign(p=pi[g.index], y=y[g.index], x=0.0), bs.RAW) for _, g in skel.groupby("fam")]
    return pd.concat(parts).reset_index(drop=True)

if __name__ == "__main__":
    D = bs.load(sys.argv[1]); D = D[D["lev"] == "L3"].reset_index(drop=True)
    b = float(D["y"].mean()); rng = np.random.default_rng(7)
    out = dict(plan="docs/lev_power_plan.md", n=int(len(D)), base_rate=round(b, 3), reps=500, results=[])
    cs = {t: find_c(b, t, rng) for t in (0.55, 0.58)}
    out["c"] = {str(k): round(v, 3) for k, v in cs.items()}
    t0min, t0max = D["t0"].min(), D["t0"].max(); share = D["fam"].value_counts(normalize=True)
    for n in (116, 300, 500, 800):
        if n == len(D): skel = D[["fam", "t0"]].copy()
        else:
            fams = rng.choice(share.index.values, n, p=share.values)
            t0 = t0min + pd.to_timedelta(np.sort(rng.integers(0, (t0max - t0min).days, n)), "D")
            skel = pd.DataFrame(dict(fam=fams, t0=t0, lev="L3"))
        skel = skel.reset_index(drop=True)
        for t, c in cs.items():
            ok = 0
            for r in range(out["reps"]):
                ok += bs.judge(make(skel, b, c, rng), rng, n_shuf=1000)["passed"]
            out["results"].append(dict(n=n, auc=t, power=round(100 * ok / out["reps"], 1)))
            print(n, t, out["results"][-1]["power"], flush=True)
    json.dump(out, open(sys.argv[2], "w"), ensure_ascii=False, indent=1)
