"""6번 판정: SOXL 대단위급 판단값(대바닥 확률·다음 대고점 규칙). 계획: docs/big_rule_plan.md.

    python tools/exp2/an_big.py <exp2_out> <SOXL 다리 csv> <결과.json>"""
import glob, json, os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C

if __name__ == "__main__":
    out, soxl_f, res_f = sys.argv[1:4]
    ev = pd.concat([pd.read_csv(f) for f in sorted(glob.glob(os.path.join(out, "big_*.csv")))])
    legs = pd.concat([pd.read_csv(f) for f in sorted(glob.glob(os.path.join(out, "legs_*.csv")))])
    res = dict(n_fams_events=int(ev["fam"].nunique()), n_events_all=int(len(ev)))
    # (가)
    d = ev[ev["held"].notna()].copy()
    d["y"] = d["held"].astype(str).str.lower().eq("true").astype(float); d["p"] = d["p_hold"].astype(float); d["t0"] = pd.to_datetime(d["t0"])
    d = C.walk_base_pooled(d)
    r = C.judge_events(d, 50); r["placebo_false_pass"] = C.placebo_events(d, 50)
    r["pooled_hold_rate"] = round(100 * d["y"].mean(), 1)
    r["bins"] = [dict(lo=lo, hi=hi, n=int(m.sum()), pred=round(100 * d["p"][m].mean(), 1), real=round(100 * d["y"][m].mean(), 1))
                 for lo, hi in ((0, .1), (.1, .2), (.2, .35), (.35, 1.01)) for m in [(d["p"] >= lo) & (d["p"] < hi)] if m.sum()]
    res["ga"] = r; print("ga", {k: v for k, v in r.items() if k != "bins"}, r["bins"], flush=True)
    # (나) 규칙 구간: SOXL 다리 커널(integrate.py와 같은 식)
    L = pd.read_csv(soxl_f); L = L[L["days"] < 1500]
    lm = np.log(L["mult"].values); ld = np.log(L["days"].values); c0 = 0.5 * len(lm) ** (-0.2)
    rng = np.random.default_rng(7); n = 200000; j = rng.integers(0, len(lm), n)
    m4 = np.exp(lm[j] + c0 * lm.std() * rng.standard_normal(n)); d4 = np.exp(ld[j] + c0 * ld.std() * rng.standard_normal(n))
    qm = np.quantile(m4, [.1, .25, .5, .75, .9]); qd = np.quantile(d4, [.1, .25, .5, .75, .9])
    T = legs[legs["fam"] != "SEMI"].copy()
    def hit(x, lo, hi): return round(100 * float(((x >= lo) & (x <= hi)).mean()), 1)
    nb = dict(n_legs_test=int(len(T)), n_fams=int(T["fam"].nunique()), soxl_legs=int(len(L)),
              mult_q=[round(float(v), 2) for v in qm], days_q=[round(float(v)) for v in qd],
              mult_hit50=hit(T["mult"], qm[1], qm[3]), mult_hit80=hit(T["mult"], qm[0], qm[4]),
              days_hit50=hit(T["days"], qd[1], qd[3]), days_hit80=hit(T["days"], qd[0], qd[4]),
              band_mult_8_5_21=hit(T["mult"], 8.5, 21.0), band_days_279_454=hit(T["days"], 279, 454))
    nb["passed"] = bool(len(T) >= 50 and 40 <= nb["mult_hit50"] <= 60 and 70 <= nb["mult_hit80"] <= 90 and 40 <= nb["days_hit50"] <= 60 and 70 <= nb["days_hit80"] <= 90)
    A = legs  # 화면 한 줄(미통과 때): 모은 모든 다리
    nb["pooled"] = dict(n=int(len(A)), mult_med=round(float(A["mult"].median()), 1), mult_q25=round(float(A["mult"].quantile(.25)), 1), mult_q75=round(float(A["mult"].quantile(.75)), 1),
                        months_med=round(float(A["days"].median()) / 21, 1), months_q25=round(float(A["days"].quantile(.25)) / 21, 1), months_q75=round(float(A["days"].quantile(.75)) / 21, 1))
    res["na"] = nb; print("na", nb, flush=True)
    json.dump(res, open(res_f, "w"), ensure_ascii=False, indent=1, default=float)
