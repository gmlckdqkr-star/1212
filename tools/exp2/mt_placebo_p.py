"""1번 보조: 업종 폭 재확인 가짜 신호 200개의 p 분포(틀린 통과 16.5%가 실제 p .0035에도 해당하는지)."""
import json, sys, os
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C, multitest as M
C.setup(); T = M.foreign_targets()
rng = np.random.default_rng(5); months = pd.date_range("1984-01-31", "2026-11-30", freq="ME"); ps = []
for k in range(200):
    on = np.zeros(len(months)); i = 0
    while i < len(months):
        if rng.random() < 0.10 / 6.0: on[i:i + 6] = 1; i += 6
        else: i += 1
    r = M.rep_monthly("fake", pd.Series(on, index=months), 0, T, "f126", "ret")
    ps.append((r["p"], r["passed"], r["on"] - r["off"]))
ps = np.array(ps, dtype=float)
out = dict(n=200, pass_rate=float(ps[:, 1].mean() * 100), share_p_le_0035=float((ps[:, 0] <= 0.0035).mean() * 100),
           share_pass_and_p_le_0035=float(((ps[:, 0] <= 0.0035) & (ps[:, 1] > 0)).mean() * 100), share_diff_ge_12pp=float((ps[:, 2] >= 0.124).mean() * 100))
print(out); json.dump(out, open(sys.argv[1], "w"))
