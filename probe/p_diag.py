import os, sys, subprocess
sys.path.insert(0, os.getcwd())
import pandas as pd, numpy as np
if len(sys.argv) > 1:
    from gridlab.core import config as cf, engine as en
    sp = cf.build_spec("VOO")
    out = en.simulate(sp["g"], sp["pool"], sp["st"], sp["a"], sp["b"], sp["dy"], sp["drift"], n=4000, H=300, seed=11)
    P = out["cp"]["P"]; print("asof", os.environ["GRIDLAB_ASOF"], "cps", out["cps"][:3], "P nan", int(np.isnan(P[0]).sum()), "P pct", np.nanpercentile(P[0], [5, 50, 95]) if np.isfinite(P[0]).any() else None)
    print("mn pct", np.nanpercentile(out["cp"]["mn"][0], [5, 50, 95]) if np.isfinite(out["cp"]["mn"][0]).any() else None, "i_t<=0", float((out["piv"]["i_t"][0] <= 0).mean()))
    print("q_vol", out["q_vol"][:2], "q_P", out["q_P"][:2])
    sys.exit(0)
for d in ["2026-12-08", "2026-12-09"]:
    env = dict(os.environ, GRIDLAB_ASOF=d, GRIDLAB_DATA=os.path.abspath("data_raw"), GRIDLAB_OUT=os.path.abspath("work_" + d))
    os.makedirs(env["GRIDLAB_OUT"], exist_ok=True)
    print(subprocess.run([sys.executable, __file__, "x"], env=env, capture_output=True, text=True).stdout[-1500:], flush=True)
