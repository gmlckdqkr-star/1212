import os, sys, json
sys.path.insert(0, os.getcwd())
import pandas as pd, numpy as np
asof = str(pd.read_csv("data_raw/yf_SPY.csv", index_col=0).index[-1])[:10]
os.environ.update(GRIDLAB_ASOF=asof, GRIDLAB_DATA=os.path.abspath("data_raw"), GRIDLAB_OUT=os.path.abspath("work_diag"))
os.makedirs("work_diag", exist_ok=True)
print("asof", asof)
for f in ["yf_SPY.csv", "yf_VOO.csv", "yf__IRX.csv", "yf_SOXL.csv"]:
    print(f); print(pd.read_csv("data_raw/" + f).tail(3).to_string()[:900])
from gridlab.core import config as cf, gridlib as gl
sp = cf.build_spec("VOO")
def bad(x):
    try: return not np.all(np.isfinite(np.asarray(x, float)))
    except Exception: return None
print("st", {k: v for k, v in sp["st"].items()})
print("drift", sp["drift"])
print("a b dy", sp["a"], sp["b"], sp["dy"])
for k, v in sp["g"].items():
    try: print("g", k, np.asarray(v).shape, bad(v), (np.asarray(v).ravel()[:3]))
    except Exception as e: print("g", k, type(v))
for k, v in sp["pool"].items():
    try: print("pool", k, np.asarray(v).shape, bad(v))
    except Exception: print("pool", k, v)
U = gl.build_underlyings()["SPX"]; print(U.tail(3))
