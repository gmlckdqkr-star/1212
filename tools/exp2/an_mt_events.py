"""1번 바닥 확률 재확인: 쓰지 않은 나라 13개(1배) / 쓰지 않은 업종 6개(1배). 계획: docs/multitest_plan.md.

    python tools/exp2/an_mt_events.py <exp2_out> <결과.json>"""
import glob, json, os, sys
import pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C

def load(out, fams, lev="L1"):
    rows = []
    for fam in fams:
        f = os.path.join(out, f"bt_{fam}.csv")
        if not os.path.exists(f): continue
        d = pd.read_csv(f); d = d[d["r_bot_conf"].astype(bool) & (d["lev"] == lev)]
        rows.append(pd.DataFrame(dict(fam=fam, t0=pd.to_datetime(d["t0"].values), p=d["p_hold_i"].astype(float).values, y=d["r_hold_i"].astype(bool).astype(float).values)))
    return pd.concat(rows) if rows else pd.DataFrame()

if __name__ == "__main__":
    out, res_f = sys.argv[1:3]; res = {}
    for name, fams in (("foreign13_L1", [C.fam_name(t) for t in C.FOREIGN13]), ("ff6_L1", [C.fam_name(t) for t in C.FF6])):
        D = load(out, fams)
        if D.empty: res[name] = None; print(name, "no data"); continue
        d = C.walk_base(D)
        r = C.judge_events(d, 30); r["placebo_false_pass"], r["placebo_pass_p_le_obs"] = C.placebo_events(d, 30, p_obs=r["p"])
        r["by_fam"] = {f: dict(n=int(len(g)), real=round(100 * g["y"].mean(), 1), pred=round(100 * g["p"].mean(), 1), S=round(C.S_of(g["y"].values, g["p"].values, g["base"].values), 4)) for f, g in d.groupby("fam")}
        res[name] = r; print(name, {k: v for k, v in r.items() if k != "by_fam"}, flush=True)
    json.dump(res, open(res_f, "w"), ensure_ascii=False, indent=1)
