"""심리 쏠림·반도체 가격 흐름 신호를 실제 자료로 한 번 검증하는 도구(docs/sentiment_plan.md). 결과는 docs/sentiment_result.md에 옮겨 적는다.

    python -m gridlab.data.fetch data_raw yahoo,fred,wsts && python tools/sent_check.py probe/res_sent.json [--backfill]

--backfill: CBOE 일별 주식 풋/콜(2019-10~)을 처음부터 받아 data_hist/cboe_equity_pc_daily.csv에 저장(한 번만).
결과를 보고 문턱·기간·조합을 바꿔 다시 돌리지 말 것."""
import json, os, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
os.environ.setdefault("GRIDLAB_DATA", os.path.join(ROOT, "data_raw"))
import numpy as np, pandas as pd
if "GRIDLAB_ASOF" not in os.environ:
    os.environ["GRIDLAB_ASOF"] = str(pd.read_csv(os.path.join(os.environ["GRIDLAB_DATA"], "yf_SPY.csv"), index_col=0).index[-1])[:10]
from gridlab.data import fetch as F
from gridlab.macro import sentiment as se

def main(path, backfill=False):
    t0 = time.time(); d = os.environ["GRIDLAB_DATA"]
    if backfill and not os.path.exists(os.path.join(F.HIST, "cboe_equity_pc_daily.csv")):
        s = F.cboe_daily("2019-10-07", pd.Timestamp.today().normalize())
        s.index = pd.to_datetime(s.index); os.makedirs(F.HIST, exist_ok=True)
        s.rename("equity_pc").to_csv(os.path.join(F.HIST, "cboe_equity_pc_daily.csv")); print("backfill", len(s), s.index[0], s.index[-1], flush=True)
    st = F.Status(d); F.fetch_sent(d, st); st.save(); print({k: v for k, v in st.s.items() if k in ("aaii", "naaim", "cboe_pc", "finra", "ff49")}, flush=True)

    src = se.sent_series()
    out = dict(asof=os.environ["GRIDLAB_ASOF"], data={}, sent={}, semi={}, buckets={}, fake={})
    for sid, (x, how, _e) in src.items():
        out["data"][sid] = None if x is None or not len(x) else dict(first=x.index[0].strftime("%Y-%m"), last=x.index[-1].strftime("%Y-%m"), n=int(len(x)),
                                                                      now=round(float(x.iloc[-1]), 2), mean=round(float(x.mean()), 2))
    ssrc = se.semi_series()
    for sid, (x, how) in ssrc.items():
        out["data"]["semi_" + sid] = None if x is None or not len(x) else dict(first=x.index[0].strftime("%Y-%m"), last=x.index[-1].strftime("%Y-%m"), n=int(len(x)), now=round(float(x.iloc[-1]), 2))
    tg = se.target("^GSPC"); ts = se.target("^SOX")
    out["sent"] = se.validate_sent(se.sent_signals(src), tg)
    out["semi"] = se.validate_semi(se.semi_signals(ssrc), ts)
    # 함께 알릴 것: 통과한 심리 신호의 반도체지수 6개월 뒤
    for key, r in out["sent"].items():
        if r.get("passed"):
            sig = se.sent_signals(src)[key]; j = se._join(sig["sig"], sig["lag"], ts)
            on = j["on"].values > 0.5; y = j["f126"].values
            r["sox_on"] = float(np.nanmean(y[on])) if on.any() else None; r["sox_off"] = float(np.nanmean(y[~on])) if (~on).any() else None
    for sid, nm, fixed, lag in se.SENT:
        x = src[sid][0]
        out["buckets"][sid] = dict(pct=se.buckets(x, lag, tg), val=se.buckets(x, lag, tg, [0, 30, 40, 50, 60, 70, 100.0001]) if fixed else None)
    y_s = tg["f126"].dropna(); y_s = y_s[y_s.index >= "1990-01-01"].values
    y_m = ts["f126"].dropna().values
    out["fake"]["sent"] = se.fake_check(y_s, se.SENT_RULE, False)
    out["fake"]["semi"] = se.fake_check(y_m, se.SEMI_RULE, True)
    nt_s = sum(1 for r in out["sent"].values() if not r.get("missing")); nt_m = sum(1 for r in out["semi"].values() if not r.get("missing"))
    out["tests"] = dict(sent=nt_s, semi=nt_m, sent_passed=[k for k, r in out["sent"].items() if r.get("passed")], semi_passed=[k for k, r in out["semi"].items() if r.get("passed")],
                        expected_false_sent=round(nt_s * out["fake"]["sent"]["rate"], 2), expected_false_semi=round(nt_m * out["fake"]["semi"]["rate"], 2))
    out["seconds"] = round(time.time() - t0)
    json.dump(out, open(path, "w"), ensure_ascii=False, indent=1, default=float)
    for k, r in {**out["sent"], **out["semi"]}.items():
        print(k, "PASS" if r.get("passed") else "-", {kk: (round(vv, 4) if isinstance(vv, float) else vv) for kk, vv in r.items() if kk in ("n", "n_on", "episodes", "mean_on", "mean_off", "stat", "p", "checks")})
    print("tests", out["tests"]); print("fake", out["fake"])

if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("--") else os.path.join(ROOT, "work", "sent.json"), "--backfill" in sys.argv)
