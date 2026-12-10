"""4번 판정: 변동성 상태로 범위 폭 조정. 계획: docs/vol_range_plan.md.

    python tools/exp2/an_vol.py <exp2_out> <결과.json>"""
import json, os, sys
import numpy as np, pandas as pd
TAU = np.round(np.arange(0.05, 0.96, 0.05), 2); QC = [f"q{int(round(t * 100)):02d}" for t in TAU]

def adj(Q, k):
    med = Q[:, [9]]; return med + k[:, None] * (Q - med)

def pinball(Q, y):
    e = y[:, None] - Q; return np.mean(np.maximum(TAU * e, (TAU - 1) * e), axis=1)

def cover(Q, y, lo, hi): return (y >= Q[:, lo]) & (y <= Q[:, hi])

def k_of(d, c, w):
    sm = (d["q90"] - d["q10"]) / 2.563 / np.sqrt(d["h"] / 252); st = 0.5 * d["ivx"] + 0.5 * d["rv21"]
    return c * (st / sm).values ** w

if __name__ == "__main__":
    out, res_f = sys.argv[1:3]
    D = pd.concat([pd.read_csv(os.path.join(out, f"vr_{f}.csv")) for f in ("SEMI", "NDX", "SPX")]).dropna(subset=["real", "iv", "rv21"])
    D["t0"] = pd.to_datetime(D["t0"])
    D["ivx"] = np.where(D["fam"] == "SEMI", D["iv"] * D["beta"], D["iv"])     # 반도체 = VXN × 베타
    cut = D["t0"].median(); A = D[D["t0"] <= cut]; B = D[D["t0"] > cut]
    QA = A[QC].values; yA = A["real"].values
    best = None
    for c in np.round(np.arange(0.70, 1.301, 0.05), 2):
        for w in np.round(np.arange(0, 1.01, 0.1), 1):
            L = pinball(adj(QA, k_of(A, c, w)), yA).mean()
            if best is None or L < best[0]: best = (L, c, w)
    _, c, w = best
    res = dict(cut=str(cut.date()), c=float(c), w=float(w), n_front=int(len(A)), n_back=int(len(B)), horizons={})
    for h in (21, 63, 126):
        b = B[B["h"] == h]; Q = b[QC].values; y = b["real"].values; Qa = adj(Q, k_of(b, c, w))
        r = dict(n=int(len(b)))
        for nm, QQ in (("now", Q), ("adj", Qa)):
            r[nm] = dict(c80=round(100 * cover(QQ, y, 1, 17).mean(), 1), c50=round(100 * cover(QQ, y, 4, 14).mean(), 1),
                         pin={f: round(float(pinball(QQ[(b["fam"] == f).values], y[(b["fam"] == f).values]).mean()), 5) for f in ("SEMI", "NDX", "SPX")})
        better = sum(r["adj"]["pin"][f] < r["now"]["pin"][f] for f in ("SEMI", "NDX", "SPX"))
        r["pin_better_groups"] = int(better)
        r["passed"] = bool(abs(r["adj"]["c80"] - 80) <= 5 and abs(r["adj"]["c50"] - 50) <= 5 and better >= 2)
        res["horizons"][str(h)] = r
    # (가) 반영 정도
    a = D[D["h"] == 21].copy(); a["sm"] = (a["q90"] - a["q10"]) / 2.563 / np.sqrt(21 / 252)
    res["ga"] = dict(corr_model_rv21=round(float(a["sm"].corr(a["rv21"])), 3), corr_model_iv=round(float(a["sm"].corr(a["ivx"])), 3),
                     ratio_model_to_target_median=round(float((a["sm"] / (0.5 * a["ivx"] + 0.5 * a["rv21"])).median()), 3))
    rows = []
    for h in (21, 63, 126):
        x = D[D["h"] == h].sort_values(["fam", "t0"]).reset_index(drop=True); terc = np.full(len(x), np.nan)
        for f, g in x.groupby("fam"):
            iv = g["ivx"].values
            for j, ix in enumerate(g.index):
                if j < 11: continue
                lo, hi = np.quantile(iv[:j + 1], [1 / 3, 2 / 3]); terc[ix] = 0 if iv[j] <= lo else 2 if iv[j] > hi else 1
        cv = cover(x[QC].values, x["real"].values, 1, 17)
        rows.append(dict(h=h, **{nm: round(100 * float(cv[terc == k].mean()), 1) for k, nm in ((0, "low"), (1, "mid"), (2, "high"))}))
    res["ga"]["c80_by_iv_tercile"] = rows
    print(json.dumps(res, ensure_ascii=False, indent=1)); json.dump(res, open(res_f, "w"), ensure_ascii=False, indent=1)
