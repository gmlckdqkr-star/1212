"""가격 위치 검증용 과거 자료 늘리기를 실제 자료로 한 번 돌리는 도구(docs/history_ext_plan.md). 결과는 docs/history_ext_result.md에 옮겨 적는다.

    python -m gridlab.data.fetch data_raw yahoo && python tools/fetch_french.py && python tools/history_ext.py [결과.json]

같은 자료로 늘리기 전(GRIDLAB_NO_LONG=1)과 후를 각각 따로 계산한다. 결과를 보고 설정을 바꿔 다시 돌려 좋은 쪽을 고르지 말 것."""
import json, os, sys, time, subprocess
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
DATA = os.path.join(ROOT, "data_raw")
TARGETS = ["SOXL", "USD", "SOXX", "XLE", "XLV", "XLF", "VEA", "TLT"]

def one(tag):
    """한 프로세스에서 점수·검증을 계산(캐시가 섞이지 않게 따로 띄운다)."""
    from gridlab.core import config as cf, score as sc, gridlib as gl
    cf.ORDER = [t for t in cf.ORDER if t in TARGETS]
    for src in dict.fromkeys(c[0] for t in TARGETS for c in gl.long_chain(cf._T[t])):        # 진단: 이을 자료가 제대로 읽히나
        r = gl._long_returns(src, "tr")
        print(tag, src, None if r is None else (len(r), str(r.index[0]) if len(r) else None, str(r.index[-1]) if len(r) else None, float(r.abs().max()) if len(r) else None), flush=True)
    o = sc.run()
    U = gl.build_underlyings(); res = {}
    for t in TARGETS:
        v = o.get(t) or {}; va = v.get("validation") or {}
        ext, info = gl.long_extend(t, cf._T[t], U[cf.CFG[t]["U"]])
        res[t] = dict(score=v.get("score"), reason=v.get("reason"), passed=va.get("passed"), n=va.get("n"), first=va.get("first"), last=va.get("last"),
                      diff=va.get("diff_low_high"), p=va.get("p"), p_pairs=va.get("p_pairs"), spearman=va.get("spearman"), hit=va.get("hit"),
                      why=va.get("reason"), groups=va.get("groups"), series_start=str(ext.index[0].date()), series_days=int(len(ext)),
                      long=info if tag == "after" else None)
    return res

if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "--one":
        json.dump(one(sys.argv[2]), open(sys.argv[3], "w"), ensure_ascii=False, indent=1, default=float); sys.exit(0)
    t0 = time.time()
    import pandas as pd
    asof = str(pd.read_csv(os.path.join(DATA, "yf_SPY.csv"), index_col=0).index[-1])[:10]
    out = dict(asof=asof, targets=TARGETS, sources=json.load(open(os.path.join(ROOT, "data_hist", "sources.json"))))
    for tag in ("before", "after"):
        env = dict(os.environ, GRIDLAB_ASOF=asof, GRIDLAB_DATA=DATA, GRIDLAB_OUT=os.path.join(ROOT, "work_" + tag))
        if tag == "before": env["GRIDLAB_NO_LONG"] = "1"
        os.makedirs(env["GRIDLAB_OUT"], exist_ok=True)
        f = os.path.join(env["GRIDLAB_OUT"], "res.json"); t1 = time.time()
        subprocess.run([sys.executable, os.path.abspath(__file__), "--one", tag, f], env=env, check=True, cwd=ROOT)
        out[tag] = json.load(open(f)); out[tag + "_seconds"] = round(time.time() - t1)
    out["seconds"] = round(time.time() - t0)
    json.dump(out, open(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "work", "history_ext.json"), "w"), ensure_ascii=False, indent=1, default=float)
    for t in TARGETS:
        b, a = out["before"][t], out["after"][t]
        print("%-5s before %s n%s p%s hit%s s%s | after %s n%s p%s hit%s s%s from %s" % (t, b["passed"], b["n"], b["p"], b["hit"], b["score"], a["passed"], a["n"], a["p"], a["hit"], a["score"], a["series_start"]))
    print("done", out["seconds"], "s")
