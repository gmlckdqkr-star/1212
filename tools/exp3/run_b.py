"""3차 덧붙임(docs/state_table_plan.md 7절): 조정(F) 상태 표를 조정 깊이 5칸으로 나눈 판 T1b~T7b.
실행: GRIDLAB_DATA=<원자료> GRIDLAB_ASOF=2026-12-09 GRIDLAB_OUT=<임시> python tools/exp3/run_b.py"""
import os, sys, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd
import run as R
from gridlab import settings as S
from gridlab.core import gridlib as gl
from gridlab.calib import hold_table as ht

N_TOTAL = 303; ALPHA = 0.10 / N_TOTAL


def depth_cells(W):
    """기준 8: F 상태 줄을 깊이 5칸 × 예측 3칸으로."""
    F = W[W["mode"].str[0] == "F"]; out = []
    if len(F) == 0: return out
    dc = ht.depth_class(F["dep"].values); p = F["p"].values; y = F["y"].values.astype(float)
    for d in range(len(ht.DEPTH_EDGES)):
        for lo, hi in ((0, 0.3), (0.3, 0.6), (0.6, 1.01)):
            k = (dc == d) & (p >= lo) & (p < hi)
            if k.any(): out.append(dict(depth=d, lo=lo, n=int(k.sum()), lows=R.nlows(F[k]), p=round(float(p[k].mean()), 3), y=round(float(y[k].mean()), 3)))
    return out


def S_F(W):
    F = W[W["mode"].str[0] == "F"]; return R.S_of(F["y"].values.astype(float), F["p"].values, F["base"].values)


def main():
    U = gl.build_underlyings(); rf = gl.rf_series(); theta = R.fam_theta()
    res = dict(asof=str(S.ASOF.date()), alpha=ALPHA, n_total=N_TOTAL, tables={}, rep={}, verdict={})
    WL = {}; W0 = {}
    for L, fams in ((1, R.P1), (3, R.EQ16), (2, R.EQ16 + ["USDU"])):
        WL[L] = ht.walk(R.build(U, rf, fams, L, theta, split_f=True)[0]); W0[L] = ht.walk(R.build(U, rf, fams, L, theta)[0])
    # 기준 9: 같은 줄(둘 다 예측이 있는 줄)에서 견줌. 평균(base)은 나누지 않은 판의 F 평균을 쓴다.
    key = ["fam", "i"]; a = WL[1][WL[1]["mode"].str[0] == "F"].merge(W0[1][W0[1]["mode"] == "F"][key + ["p", "base"]], on=key, suffixes=("", "_0"))
    y = a["y"].values.astype(float)
    res["crit9"] = dict(n=int(len(a)), S_split=R.S_of(y, a["p"].values, a["base_0"].values), S_plain=R.S_of(y, a["p_0"].values, a["base_0"].values))
    for g, mem in R.GROUPS.items():
        W = WL[mem[0][1]]; W = W[W["fam"].isin([R.nm(f, l) for f, l in mem])]
        m = R.evaluate(W); m["depth_cells"] = depth_cells(W); res["tables"][g + "b"] = m
    import common as c2
    info = c2.setup(); U = gl.build_underlyings(); rfl = gl.rf_series()
    F13 = [c2.fam_name(t) for t in c2.FOREIGN13 if c2.fam_name(t) in U]; th13 = {f: info[f]["theta"] for f in F13}
    for L, k in ((1, "R1"), (3, "R3"), (2, "R2")):
        W = ht.walk(R.build(U, rfl, F13, L, th13, split_f=True)[0]); m = R.evaluate(W); m["depth_cells"] = depth_cells(W); res["rep"][k] = m
    UN, thN = R.noneq_rep(); W = ht.walk(R.build(UN, rfl, list(UN), 1, thN, split_f=True)[0]); m = R.evaluate(W); m["depth_cells"] = depth_cells(W); res["rep"]["RN"] = m
    R.ALPHA = ALPHA
    for g in R.GROUPS:
        m = res["tables"][g + "b"]; ok, c = R.judge_table(m, modes=True, rep=res["rep"].get(R.REP_OF[g]))
        c["depth"] = all(abs(x["p"] - x["y"]) <= 0.10 for x in m["depth_cells"] if x["lows"] >= 30)
        c["better"] = res["crit9"]["S_split"] > res["crit9"]["S_plain"]
        res["verdict"][g + "b"] = dict(passed=bool(all(c.values())), criteria={k: bool(v) for k, v in c.items()})
    json.dump(res, open(os.path.join(R.OUT, "results_b.json"), "w"), ensure_ascii=False, indent=1, default=float)
    print("crit9", res["crit9"])
    for g, v in res["verdict"].items():
        m = res["tables"][g]
        print(g, "PASS" if v["passed"] else "fail", {k: (round(x, 5) if isinstance(x, float) else x) for k, x in m.items() if k in ("n", "lows", "S", "p", "S_h1", "S_h2", "S_F", "S_C", "bias", "S_rw")}, [k for k, x in v["criteria"].items() if not x])
        bad = [x for x in m["depth_cells"] if x["lows"] >= 30 and abs(x["p"] - x["y"]) > 0.07]
        if bad: print("    depth cells off >7:", bad)
    for k, m in res["rep"].items(): print(k, {a: (round(b, 5) if isinstance(b, float) else b) for a, b in m.items() if a in ("n", "lows", "S", "p", "S_h1", "S_h2", "bias")})


if __name__ == "__main__":
    main()
