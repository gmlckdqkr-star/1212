"""2번 판정: 늘린 사건 표본으로 배수별(L1·L2·L3) 바닥 확률 구별력. 계획: docs/lev_power_plan.md.

    python tools/exp2/an_lev.py <exp2_out> <기존 work 폴더> <결과.json>"""
import glob, json, os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C

def load_events(out, work):
    rows = []
    for f in sorted(glob.glob(os.path.join(out, "bt_*.csv"))):
        fam = os.path.basename(f)[3:-4]
        if fam.startswith("FF_"): continue
        rows.append(pd.read_csv(f).assign(fam=fam))
    for fam in ("SEMI", "NDX", "SPX"):
        fs = sorted(glob.glob(os.path.join(work, f"bt_{fam}_F_part*.csv")))
        rows.append(pd.concat([pd.read_csv(x) for x in fs]).assign(fam=fam))
    d = pd.concat(rows)
    d = d[d["r_bot_conf"].astype(bool)]
    return pd.DataFrame(dict(fam=d["fam"].values, lev=d["lev"].values, t0=pd.to_datetime(d["t0"].values),
                             p=d["p_hold_i"].astype(float).values, y=d["r_hold_i"].astype(bool).astype(float).values, x=d["x"].astype(float).values))

if __name__ == "__main__":
    out, work, res_f = sys.argv[1:4]
    D = load_events(out, work); res = {}
    for lev in ("L1", "L2", "L3"):
        d = C.walk_base(D[D["lev"] == lev].copy())
        r = C.judge_events(d, 200)
        r["placebo_false_pass"] = C.placebo_events(d, 200)
        r["by_fam"] = {f: dict(n=int(len(g)), real=round(100 * g["y"].mean(), 1), pred=round(100 * g["p"].mean(), 1),
                               S=round(C.S_of(g["y"].values, g["p"].values, g["base"].values), 4)) for f, g in d.groupby("fam")}
        # 보조: 3개 기존 계열만(지금 116건) 같은 식
        old = d[d["fam"].isin(["SEMI", "NDX", "SPX"])]
        r["old_only"] = dict(n=int(len(old)), S=round(C.S_of(old["y"].values, old["p"].values, old["base"].values), 4), pairs=C.pairs(old["y"].values, old["p"].values, old["fam"].values))
        res[lev] = r; print(lev, {k: v for k, v in r.items() if k != "by_fam"}, flush=True)
    json.dump(res, open(res_f, "w"), ensure_ascii=False, indent=1)
