"""분기급 바닥 확률을 하루 등락에 덜 흔들리게. 계획: docs/steady_plan.md(결과 계산 전에 커밋).
실행: python tools/exp4/run.py fetch | part P1|P1n|P2|P3|R1|R2|R3|F1|F3 | judge | today   (묶음마다 따로 돌려 한꺼번에 돌릴 수 있다)"""
import os, sys, json, time, warnings
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for p in (ROOT, os.path.join(ROOT, "tools", "exp2"), os.path.join(ROOT, "tools", "exp3")): sys.path.insert(0, p)
warnings.filterwarnings("ignore")
import numpy as np, pandas as pd
from gridlab import settings as S
from gridlab.calib import hold_table as ht

OUT = os.path.join(S.OUT, "exp4"); CAND = {"A3": ("p", 3), "A5": ("p", 5), "B3": ("x", 3), "B5": ("x", 5), "E": ("ema", 0.5)}
ALPHA = 0.10 / 313; REPS = 5000; SEED = 11
FRESH7 = ["^IXIC", "^DJI", "^RUT", "^N225", "^KS11", "^TWII", "^BSESN"]          # 계획서 7절: 둘째 시험에만 쓰는 새 자료(파마·프렌치 업종 6개와 함께)
FOREIGN13 = ["^GDAXI", "^FTSE", "^HSI", "^FCHI", "^SSMI", "^AXJO", "^GSPTSE", "^AEX", "^IBEX", "^MXX", "^BVSP", "^STI", "^NZ50"]


def roll(d, col, n):
    """같은 (계열, 저점) 안에서 최근 n거래일 평균. 앞날은 쓰지 않는다. d는 (fam, i) 순."""
    return d.groupby(["fam", "eid"], sort=False)[col].rolling(n, min_periods=1).mean().reset_index(level=[0, 1], drop=True).reindex(d.index)


def walk_daily(days):
    """ht.walk와 같은 걸어가며 예측을 모든 거래일에. 표는 새 과거가 더해질 때만 다시 만든다."""
    A = ht.Agg(days); W = days[days["y"] >= 0].sort_values(["date", "fam"]).reset_index(drop=True)
    p = np.full(len(W), np.nan); b = np.full(len(W), np.nan); dts = W["date"].values.astype("datetime64[D]")
    fam = W["fam"].values; mode = W["mode"].values; s = W["s"].values; pos = -1; cache = {}
    for i in range(len(W)):
        if i == 0 or dts[i] != dts[i - 1]:
            A.advance(dts[i])
            if A.pos != pos: pos = A.pos; cache = {}
        k = (fam[i], mode[i])
        if k not in cache: cache[k] = A.table(fam[i], mode[i])
        t = cache[k]
        if t is not None: p[i] = np.interp(s[i], ht.CENTERS, t["curve"]); b[i] = t["const"]
    return W.assign(p=p, base=b).dropna(subset=["p"]).sort_values(["fam", "i"]).reset_index(drop=True)


def candidates(days):
    days = days.sort_values(["fam", "i"]).reset_index(drop=True); W = walk_daily(days)
    for c, (what, n) in CAND.items():
        if what == "p": W[c] = roll(W, "p", n)
        elif what == "ema": W[c] = W.groupby(["fam", "eid"], sort=False)["p"].transform(lambda v: v.ewm(alpha=n, adjust=False).mean())
        else:
            x = roll(days, "s", n); d2 = days.assign(s=x, b=ht._bucket(x.values))
            W = W.merge(walk_daily(d2)[["fam", "i", "p"]].rename(columns={"p": c}), on=["fam", "i"], how="inner")
    return W


def wobble(W, col):
    a = W[["fam", "i", "eid", col]]; d = a[col].diff().where((a["fam"] == a["fam"].shift()) & (a["i"] - a["i"].shift() == 1) & (a["eid"] == a["eid"].shift()))
    nx = d.shift(-1); ok = d.notna(); both = ok & nx.notna()
    return dict(n=int(ok.sum()), mean=float(d[ok].abs().mean() * 100), big=float((d[ok].abs() >= 0.10).mean() * 100),
                flip=float(((d.abs() >= 0.05) & (nx.abs() >= 0.05) & (d * nx < 0))[both].mean() * 100))


def measure(W, R):
    """W: 모든 거래일. 맞는 정도는 주간 표본에서(3차와 같음)."""
    K = W[W["snap"]].reset_index(drop=True); y = K["y"].values.astype(float); base = K["base"].values
    cl, inv = R._clusters(K); cnt = R._counts(len(cl), REPS, SEED); den = np.bincount(inv, (base - y) ** 2)
    dts = K["date"].values.astype("datetime64[D]"); h1 = dts <= np.sort(dts)[len(dts) // 2]; out = {}
    for c in ["now"] + list(CAND):
        p = K["p" if c == "now" else c].values; m = R.evaluate(K.assign(p=p)); hi = p >= 0.80
        m["hi"] = dict(n=int(hi.sum()), lows=R.nlows(K[hi]) if hi.any() else 0, p=float(p[hi].mean()) if hi.any() else None, y=float(y[hi].mean()) if hi.any() else None)
        m["wobble"] = wobble(W, "p" if c == "now" else c)
        if c != "now":
            num = np.bincount(inv, (K["p"].values - y) ** 2 - (p - y) ** 2)      # S 차이 = Σ(지금 오차² − 새 오차²) ÷ Σ평균 오차²
            m["dS"] = m["S"] - out["now"]["S"]; m["dS_h1"] = m["S_h1"] - out["now"]["S_h1"]; m["dS_h2"] = m["S_h2"] - out["now"]["S_h2"]
            m["dS_lo"] = float(np.quantile((cnt @ num) / np.maximum(cnt @ den, 1e-12), 0.025))
        for k in ("by_fam", "deciles"): m.pop(k, None)
        out[c] = m
    return out


def part(name):
    import run as R3
    R = R3; from gridlab.core import gridlib as gl
    t0 = time.time(); split = name != "P1n"
    if name[0] == "P":
        U = gl.build_underlyings(); rf = gl.rf_series(); th = R.fam_theta(); L = int(name[1]); fams = [f for f in (R.P1 if L == 1 else R.EQ16 + (["USDU"] if L == 2 else [])) if f in U]
    else:
        import common as c2
        info = {}; U = gl.build_underlyings(); rf = gl.rf_series(); L = int(name[1])
        for t in (FOREIGN13 if name[0] == "R" else FRESH7):      # exp2/common.setup과 같은 만들기(같은 θ, 배당 가정)
            try:
                us = t in c2.US; d = gl.load(t, local_dates=not us); d = d.loc[c2.START[t]:] if t in c2.START else d; d = d[d["Close"] > 0]
                r = d["Close"].pct_change(); r = r.where(r.abs() < 0.5); fr = gl._frame(r + c2.US.get(t, 0.02) / 252, gl._intraday(d))
                fr["logr"] = np.log1p(fr["r"]); fr["idx"] = np.exp(fr["logr"].cumsum()); U[c2.fam_name(t)] = fr; info[c2.fam_name(t)] = c2.NEW[t]
            except Exception as ex: print("skip", t, repr(ex))
        if name[0] == "F":
            ff = c2.ff_parse("ff49_daily.zip"); vs = U["SPX"]["logr"].std()
            for c in c2.FF6:
                x = ff[c].dropna(); nan = np.full(len(x), np.nan); fr = gl._frame(x, pd.DataFrame({"lo": nan, "hi": nan, "rc": nan, "valid": False}, index=x.index))
                fr["logr"] = np.log1p(fr["r"]); fr["idx"] = np.exp(fr["logr"].cumsum()); U["FF_" + c] = fr; info["FF_" + c] = c2.theta_of_ratio(fr["logr"].std() / vs)
            rf = c2.rf_long()
        fams = list(info); th = info; print(name, info, flush=True)
    B = R.build(U, rf, fams, L, th, split_f=split)[0]; W = candidates(B); res = dict(fams=fams, asof=str(S.ASOF.date()))
    if name[0] in "RF": res[name] = measure(W, R)
    else:
        for g, mem in R.GROUPS.items():
            if mem[0][1] != L or (L == 1 and (g in ("T4", "T5")) == split): continue      # 나라·업종은 나누지 않은 표
            res[g] = measure(W[W["fam"].isin([R.nm(f, l) for f, l in mem])].reset_index(drop=True), R)
    os.makedirs(OUT, exist_ok=True); json.dump(res, open(os.path.join(OUT, f"{name}.json"), "w"), indent=1, default=float)
    print(name, "rows", len(W), "sec", round(time.time() - t0), flush=True)


def judge():
    G = {}
    for f in ("P1", "P1n", "P2", "P3", "R1", "R2", "R3", "F1", "F3"):
        G.update({k: v for k, v in json.load(open(os.path.join(OUT, f + ".json"))).items() if k[0] in "TRF"})
    T = [f"T{k}" for k in range(1, 8)]; RR = ["R1", "R2", "R3", "F1", "F3"]; V = {}
    for c in CAND:
        crit = {}
        for g in T:
            m, n = G[g][c], G[g]["now"]
            crit[g] = dict(loss=m["dS"] >= -0.02 and min(m["dS_h1"], m["dS_h2"]) >= -0.03 and m["dS_lo"] >= -0.035,
                           skill=m["S"] > 0 and m["p"] <= ALPHA and min(m["S_h1"], m["S_h2"], m["S_F"] or -1, m["S_C"] or -1) > 0,
                           calib=m["bias"] <= 0.05 and all(abs(b["p"] - b["y"]) <= 0.10 for b in m["bins"] if b["lows"] >= 30),
                           high=(m["hi"]["y"] or 0) >= (n["hi"]["y"] or 0) - 0.03,
                           steady=m["wobble"]["mean"] <= 0.75 * n["wobble"]["mean"] and m["wobble"]["big"] <= 0.60 * n["wobble"]["big"])
        for g in RR:
            m, n = G[g][c], G[g]["now"]; crit[g] = dict(loss=m["dS"] >= -0.02, steady=m["wobble"]["mean"] <= 0.75 * n["wobble"]["mean"])
        V[c] = dict(passed=all(all(x.values()) for x in crit.values()), wobble=float(np.mean([G[g][c]["wobble"]["mean"] for g in T])),
                    fails=[f"{g}:{k}" for g, x in crit.items() for k, v in x.items() if not v])
    ok = [c for c in V if V[c]["passed"]]; pick = min(ok, key=lambda c: V[c]["wobble"]) if ok else None
    for g in T + RR:
        for c in ["now"] + list(CAND):
            m = G[g][c]; w = m["wobble"]; print(g, c, f"n={m['n']} lows={m['lows']} S={m['S']:.3f} dS={m.get('dS', 0):+.3f} h={m.get('dS_h1', 0):+.3f}/{m.get('dS_h2', 0):+.3f} lo={m.get('dS_lo', 0):+.3f} p={m['p']:.5f} bias={m['bias']:.3f} bins={[(round(b['p'] or 0, 2), round(b['y'] or 0, 2)) for b in m['bins']]} hi80={m['hi']['n']},{m['hi']['p'] or 0:.2f}->{m['hi']['y'] or 0:.2f} | day {w['mean']:.2f}pp big {w['big']:.1f}% flip {w['flip']:.1f}%")
    print("VERDICT", json.dumps(V, indent=1)); print("PICK", pick)
    if pick:                                        # docs/state_table_result.json에 옮길 숫자
        r2 = lambda v: None if v is None else round(v * 100)
        print("NUMBERS", json.dumps({g: dict(S=round(G[g][pick]["S"], 3), dS=round(G[g][pick]["dS"], 3), p=G[g][pick]["p"], lows=G[g][pick]["lows"], rows=G[g][pick]["n"], first=G[g][pick]["first"][:4], last=G[g][pick]["last"][:4],
              mean_p=round(G[g][pick]["mean_p"] * 100, 1), mean_y=round(G[g][pick]["mean_y"] * 100, 1), S_h1=round(G[g][pick]["S_h1"], 3), S_h2=round(G[g][pick]["S_h2"], 3),
              day=[round(G[g][k]["wobble"]["mean"], 1) for k in ("now", pick)], big=[round(G[g][k]["wobble"]["big"], 1) for k in ("now", pick)],
              bins=[dict(lo=r2(b["lo"]), hi=r2(b["hi"]), p=r2(b["p"]), y=r2(b["y"]), lows=b["lows"]) for b in G[g][pick]["bins"]]) for g in T}))
    json.dump(dict(groups=G, verdict=V, pick=pick), open(os.path.join(OUT, "results.json"), "w"), indent=1, default=float)


def today():
    """매일 계산이 쓰는 코드(hold_now)를 실제 원자료로 돌려, 종목마다 이번 저점 뒤의 '그날 값 → 섞은 값'을 적는다."""
    from gridlab.calib import hold_now as hn
    H = hn.build()["tickers"]; bad = []
    for t, e in H.items():
        run = e.get("run")
        if not run: print("TODAY", t, "no run"); continue
        a = [hn.steady(run[:k + 1], run[k][1], run[k][2])[0] for k in range(len(run))]
        if abs(a[0] - run[0][2]) > 1e-9 or run[-1][0] != str(S.ASOF.date()): bad.append(t)
        print("TODAY", t, e["group"], "low", run[0][0], "day", [round(r[2] * 100) for r in run[-10:]], "mixed", [round(v * 100) for v in a[-10:]])
    print("TODAY checked", len(H), "bad", bad)
    if bad: sys.exit(1)


def fetch():
    import yfinance as yf
    for t in FOREIGN13 + FRESH7:
        for k in range(3):
            try:
                df = yf.Ticker(t).history(period="max", auto_adjust=False, actions=True)
                if len(df) > 1000: df.index.name = "Date"; df.to_csv(os.path.join(S.DATA, "yf_" + t.replace("^", "_") + ".csv")); print(t, len(df), df.index[0]); break
            except Exception as ex: print(t, repr(ex))
            time.sleep(3 * (k + 1))


if __name__ == "__main__":
    a = sys.argv[1]; fetch() if a == "fetch" else judge() if a == "judge" else today() if a == "today" else part(sys.argv[2])
