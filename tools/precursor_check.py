"""큰 하락 전조 신호를 실제 자료로 한 번 돌리는 도구(docs/precursor_plan.md). 결과는 docs/precursor_result.md에 옮겨 적는다.

    python -m gridlab.data.fetch data_raw yahoo,fred && python tools/precursor_check.py [결과.json]

결과를 보고 문턱·기간·조합을 바꿔 다시 돌리지 말 것."""
import json, os, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
os.environ.setdefault("GRIDLAB_DATA", os.path.join(ROOT, "data_raw"))
import numpy as np, pandas as pd
if "GRIDLAB_ASOF" not in os.environ:
    os.environ["GRIDLAB_ASOF"] = str(pd.read_csv(os.path.join(os.environ["GRIDLAB_DATA"], "yf_SPY.csv"), index_col=0).index[-1])[:10]
from gridlab.macro import precursor as pc, global_risk as gr

def main(path):
    t0 = time.time(); sigs = pc.signals(); tg = gr.target(); val = pc.validate(sigs, tg)
    out = dict(asof=os.environ["GRIDLAB_ASOF"], target_first=str(tg.dropna().index[0].date()), target_last=str(tg.dropna().index[-1].date()),
               base_all=round(float(tg["crash"].dropna().mean()), 4), results={}, now={}, items_passed=pc.items(True))
    for sid, nm in pc.SPEC:
        v = val.get(sid, {}); d = sigs[sid]
        out["results"][sid] = dict(name=nm, **{k: v.get(k) for k in ("passed", "checks", "n", "n_on", "episodes", "rate_on", "rate_off", "base", "diff", "p", "halves", "fwd_on", "fwd_off", "since", "until", "missing")})
        if d.get("sig") is not None and len(d["sig"]):
            on = d["sig"]; out["now"][sid] = dict(on=bool(on.iloc[-1] > 0.5), asof=on.index[-1].strftime("%Y-%m"), text=pc.now_text(d),
                                                 last_on=on[on > 0.5].index[-1].strftime("%Y-%m") if (on > 0.5).any() else None,
                                                 on_months_recent=[x.strftime("%Y-%m") for x in on[on > 0.5].index[-24:]])
    # 같은 기준의 틀린 통과 비율(세계 위험 신호 때와 같은 점검, 이번 대상 기간으로)
    out["fake_check"] = gr.fake_check(tg)
    # 큰 급락 구간마다 직전 12개월에 각 신호가 켜졌던 달 수(설명용)
    eps = {}
    for a, b in (("1929-08", "1929-09"), ("1937-02", "1937-03"), ("1946-04", "1946-05"), ("1961-11", "1961-12"), ("1968-10", "1968-11"), ("1972-12", "1973-01"),
                 ("1980-10", "1980-11"), ("1987-07", "1987-08"), ("2000-02", "2000-03"), ("2007-09", "2007-10"), ("2020-01", "2020-02"), ("2021-12", "2022-01")):
        end = pd.Timestamp(b) + pd.offsets.MonthEnd(0); start = end - pd.DateOffset(months=12)
        eps[b] = {sid: (None if sigs[sid].get("sig") is None else int(sigs[sid]["sig"].loc[start:end].sum())) for sid, _ in pc.SPEC}
    out["before_peaks"] = eps
    out["seconds"] = round(time.time() - t0)
    json.dump(out, open(path, "w"), ensure_ascii=False, indent=1, default=float)
    for sid, r in out["results"].items(): print(sid, r)
    print("now", out["now"]); print("fake", out["fake_check"]); print("peaks", eps)

if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "work", "precursor.json"))
