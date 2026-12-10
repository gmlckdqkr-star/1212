"""여러 지표를 합친 확률을 실제 자료로 한 번 검증하는 도구(docs/combo_plan.md). 결과는 docs/combo_result.md에 옮겨 적는다.

    GRIDLAB_DATA=data_raw python tools/combo_check.py probe/res_combo.json

결과를 보고 재료·λ·기간·기준을 바꿔 다시 돌리지 말 것."""
import json, os, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
os.environ.setdefault("GRIDLAB_DATA", os.path.join(ROOT, "data_raw"))
import numpy as np, pandas as pd
if "GRIDLAB_ASOF" not in os.environ:
    os.environ["GRIDLAB_ASOF"] = str(pd.read_csv(os.path.join(os.environ["GRIDLAB_DATA"], "yf_SPY.csv"), index_col=0).index[-1])[:10]
from gridlab.macro import combo as cb, global_risk as gr

def _r(x, k=4):
    if isinstance(x, dict): return {a: _r(b, k) for a, b in x.items()}
    if isinstance(x, (list, tuple)): return [_r(b, k) for b in x]
    if isinstance(x, (float, np.floating)): return None if not np.isfinite(x) else round(float(x), k)
    if isinstance(x, np.integer): return int(x)
    return x

def path_model_compare(oa):
    """앱 '급락 위험'(경로 모형) 과거 값과 같은 달에서 견줌(기준에는 안 씀)."""
    try:
        o = json.load(open(os.path.join(ROOT, "site", "data", "outlook.json")))
        it = next(i for i in o["items"] if i["id"] == "crash"); pts = it["series"]["all"]
    except Exception as ex: return dict(error=repr(ex)[:80])
    s = pd.Series({pd.Timestamp(d) + pd.offsets.MonthEnd(0): v / 100 for d, v in pts})
    j = oa.join(s.rename("path"), how="inner").dropna()
    if len(j) < 20: return dict(n=int(len(j)))
    return dict(n=int(len(j)), first=j.index[0].strftime("%Y-%m"), last=j.index[-1].strftime("%Y-%m"),
                S_combo=cb.skill(j["p"].values, j["base"].values, j["y"].values), S_path=cb.skill(j["path"].values, j["base"].values, j["y"].values),
                brier_combo=cb.brier(j["p"].values, j["y"].values), brier_path=cb.brier(j["path"].values, j["y"].values), brier_base=cb.brier(j["base"].values, j["y"].values))

def oil_only(d):
    """유가 신호 하나만(세계 위험 칸의 켜짐/꺼짐 비율)과 견줌: 같은 처음 보는 달, 같은 갱신 방식(기준에는 안 씀)."""
    sig = gr.signals()["oil_jump"]["sig"].shift(1, freq="ME")
    j = d.join(sig.rename("on"), how="left"); out = []
    for Y in sorted(set(j.index.year)):
        cut = cb._cut(Y); tr = (j.index <= cut) & j["crash"].notna() & j["on"].notna()
        if tr.sum() < cb.TRAIN_MIN: continue
        te = (j.index.year == Y) & j["crash"].notna() & j["on"].notna()
        if not te.any(): continue
        t = j[tr]; rate = {v: (t.loc[t["on"] == v, "crash"].sum() + 1) / ((t["on"] == v).sum() + 2) for v in (0.0, 1.0)}
        b = (t["crash"].sum() + 1) / (len(t) + 2)
        x = j[te]; out.append(pd.DataFrame(dict(p=x["on"].map(rate).values, base=b, y=x["crash"].values), index=x.index))
    if not out: return None
    o = pd.concat(out)
    return dict(n=int(len(o)), S=cb.skill(o["p"].values, o["base"].values, o["y"].values))

def main(path):
    t0 = time.time(); out = dict(asof=os.environ["GRIDLAB_ASOF"], plan="docs/combo_plan.md")
    raw = cb.raw_features()
    out["data"] = {k: (None if s is None else dict(first=s.index[0].strftime("%Y-%m"), last=s.index[-1].strftime("%Y-%m"), n=int(len(s)), lag=l)) for k, (s, l) in raw.items()}
    X = cb.features(raw); tg = gr.target()
    d = cb.frame_a(X, tg); dk = d[d["crash"].notna()]
    print("A frame", len(d), len(dk), d.index[0], d.index[-1], flush=True)
    oa = cb.walk_a(dk); ea = cb.eval_a(oa)
    print("A", _r(ea), flush=True)
    na = cb.null_a(dk, ea["S"]); print("A null", na, round(time.time() - t0), flush=True)
    passA = dict(skill=ea["S"] > 0.02, halves=all(h is not None and h > 0 for h in ea["S_halves"]), null=na["p"] < 0.05, top=ea["rate_top"] > ea["rate_all"])
    out["A"] = dict(eval=ea, null=na, checks=passA, passed=all(passA.values()), now=cb.now_a(cb.full_frame_a(X)),
                    path_compare=path_model_compare(oa), oil_only=oil_only(dk),
                    oos_tail=[[i.strftime("%Y-%m"), round(float(r.p), 4), int(r.y)] for i, r in oa.iloc[-36:].iterrows()],
                    oos_yearly={str(y): dict(p=round(float(g["p"].mean()), 3), real=round(float(g["y"].mean()), 3), base=round(float(g["base"].mean()), 3)) for y, g in oa.groupby(oa.index.year)})
    # 모형 B
    P = cb.panel_b(X); print("B panel", len(P), P["t"].nunique(), round(time.time() - t0), flush=True)
    P = cb.prep_b(P, X)
    ob = cb.walk_b(P, X); eb = cb.eval_b(ob); print("B", _r(eb), flush=True)
    nb = cb.null_b(P, X, eb["S"]); print("B null", nb, round(time.time() - t0), flush=True)
    passB = dict(skill=eb["S"] > 0.01, halves=all(h is not None and h > 0 for h in eb["S_halves"]), null=nb["p"] < 0.05, tickers=eb["share_pos"] >= 0.6)
    out["B"] = dict(eval=eb, null=nb, checks=passB, passed=all(passB.values()), now=cb.now_b(P, X))
    out["seconds"] = round(time.time() - t0)
    json.dump(_r(out), open(path, "w"), ensure_ascii=False, indent=1, default=str)
    print("A passed", out["A"]["passed"], passA, "B passed", out["B"]["passed"], passB, out["seconds"], flush=True)

if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "work", "combo.json"))
