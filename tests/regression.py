"""기준선 회귀 테스트: 기준일 2026-12-04, reference/data로 다시 계산한 결과가 이전 분석(reference/out)과 맞는지 대조.
허용 오차: 변곡점(날짜·가격) 완전 일치, 확률 ±1%p, 가격 분위수 ±2%, 시점 분위수 ±5거래일.

    python tests/regression.py <새 결과 폴더> <reference/out 폴더> [report.md]
reference/는 저장소에 올리지 않으므로 GitHub에서는 이 테스트를 돌리지 않는다."""
import json, sys, os
import numpy as np, pandas as pd

TK = ["SOXL", "USD", "SOXX", "TQQQ", "QLD", "QQQM", "SPY", "SCHD", "GDE"]
# 2026-12: 화면 종목 SPY는 VOO로 바뀌었다(같은 S&P500 계열). 지금 설정에 없는 종목은 대조에서 건너뛴다.
import yaml as _yaml
_HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_NOW = set(_yaml.safe_load(open(os.path.join(_HERE, "config", "tickers.yaml"), encoding="utf-8")).keys())
_SKIP = [t for t in TK if t not in _NOW]
if _SKIP: print("설정에 없어 건너뜀:", ", ".join(_SKIP))
TK = [t for t in TK if t in _NOW]
rows = []
def chk(area, name, new, ref, kind):
    ok = True; diff = ""
    try:
        if kind == "exact":
            ok = (str(new) == str(ref)) if not isinstance(new, float) else abs(new - ref) < 1e-6
            diff = "" if ok else f"{new} vs {ref}"
        elif kind == "prob":          # 0~1 scale or 0~100 scale handled by caller
            d = abs(float(new) - float(ref)); ok = d <= 1.0 + 1e-9; diff = f"{d:.2f}%p"
        elif kind == "price":
            d = abs(float(new) / float(ref) - 1) * 100 if float(ref) != 0 else abs(float(new)); ok = d <= 2.0 + 1e-9; diff = f"{d:.2f}%"
        elif kind == "date":
            d = abs(np.busday_count(pd.Timestamp(ref).date(), pd.Timestamp(new).date())); ok = d <= 5; diff = f"{d}일"
    except Exception as e:
        ok = False; diff = f"error {e!r}"
    rows.append(dict(area=area, item=name, new=new, ref=ref, kind=kind, diff=diff, ok=bool(ok)))

def quarterly(new_dir, ref_dir):
    for t in TK:
        a = json.load(open(f"{new_dir}/result_{t}.json")); b = json.load(open(f"{ref_dir}/result_{t}.json"))
        for k in ("U_peak_date", "U_trough_date", "prior_low_date", "prior_low_close_date", "rebound_high_date"):
            chk(t, f"변곡점 {k}", a["state"][k], b["state"][k], "exact")
        for k in ("prior_low", "prior_low_close"):
            chk(t, f"변곡점 {k}", round(a["state"][k], 4), round(b["state"][k], 4), "exact")
        chk(t, "직전 고점", round(a["top"]["prior_top"], 4), round(b["top"]["prior_top"], 4), "exact")
        for k in ("p_hold", "p_hold_M1", "p_hold_close_M1"):
            chk(t, f"저점 유지 확률 {k}", a["bottom"][k] * 100, b["bottom"][k] * 100, "prob")
        if b["bottom"]["p_hold_emp"] is not None:
            chk(t, "저점 유지 확률 p_hold_emp", a["bottom"]["p_hold_emp"] * 100, b["bottom"]["p_hold_emp"] * 100, "prob")
        for grp, key in (("bottom", "all_price_q"), ("bottom", "newlow_price_q"), ("top", "price_q")):
            for q in ("0.1", "0.25", "0.5", "0.75", "0.9"):
                chk(t, f"{grp}.{key}[{q}]", a[grp][key][q], b[grp][key][q], "price")
        for grp, key in (("bottom", "newlow_t_q"), ("top", "t_q")):
            for q in ("0.1", "0.5", "0.9"):
                chk(t, f"{grp}.{key}[{q}]", a[grp][key][q], b[grp][key][q], "date")
        for i in range(3):
            ca, cb = a["bottom"]["cells"][i], b["bottom"]["cells"][i]
            chk(t, f"바닥 {i+1}순위 셀", f"{ca['zone_label']}|{ca['win_label']}", f"{cb['zone_label']}|{cb['win_label']}", "exact")
            chk(t, f"바닥 {i+1}순위 확률", ca["prob"] * 100, cb["prob"] * 100, "prob")
    sa = pd.read_csv(f"{new_dir}/summary_table.csv").set_index("ticker"); sb = pd.read_csv(f"{ref_dir}/summary_table.csv").set_index("ticker")
    for t in TK:
        for c in ("p_bottom_in", "p_bottom_in_M1"):
            chk(t, f"summary {c}", sa.loc[t, c], sb.loc[t, c], "prob")
        for c in ("fair_lo", "fair_mid", "fair_hi", "st_low_med", "st_high_med", "newlow_med"):
            chk(t, f"summary {c}", sa.loc[t, c], sb.loc[t, c], "price")

def big(new_dir, ref_dir):
    a = json.load(open(f"{new_dir}/integrated_SOXL.json")); b = json.load(open(f"{ref_dir}/integrated_SOXL.json"))
    la = pd.read_csv(f"{new_dir}/big_legs_SOXL.csv"); lb = pd.read_csv(f"{ref_dir}/big_legs_SOXL.csv")
    for i in range(len(lb)):
        for c in ("bottom_date", "top_date"):
            chk("SOXL 대단위", f"대사이클 {i+1} {c}", la[c].iloc[i] if i < len(la) else None, lb[c].iloc[i], "exact")
        for c in ("bottom", "top"):
            chk("SOXL 대단위", f"대사이클 {i+1} {c}", round(la[c].iloc[i], 2) if i < len(la) else None, round(lb[c].iloc[i], 2), "exact")
    chk("SOXL 대단위", "저점 유지 확률(통합)", a["p_hold"], b["p_hold"], "prob")
    for sa_, sb_ in zip(a["scenarios"], b["scenarios"]):
        chk("SOXL 대단위", f"시나리오 {sb_['scenario']}", sa_["prob"], sb_["prob"], "prob")
    for k in ("bottom_all_q", "top_all_q"):
        for q in ("10", "25", "50", "75", "90"):
            chk("SOXL 대단위", f"{k}[{q}]", a[k][q], b[k][q], "price")
    for q in ("10", "25", "50", "75", "90"):
        chk("SOXL 대단위", f"top_date_q[{q}]", a["top_date_q"][q], b["top_date_q"][q], "date")
    for k in ("p_top_ge302", "p_top_ge100", "p_top_lt_now"):
        chk("SOXL 대단위", k, a[k], b[k], "prob")
    for x, y in zip(a["level_ensemble"].items(), b["level_ensemble"].items()):
        chk("SOXL 대단위", f"수준 앙상블 {y[0]}", x[1], y[1], "prob")

if __name__ == "__main__":
    nd, rd = sys.argv[1], sys.argv[2]
    quarterly(nd, rd)
    try: big(nd, rd)
    except FileNotFoundError as e: rows.append(dict(area="SOXL 대단위", item="파일 없음", new=str(e), ref="", kind="", diff="", ok=False))
    R = pd.DataFrame(rows); n_bad = int((~R["ok"]).sum())
    print(f"checks {len(R)}, failed {n_bad}")
    if n_bad: print(R[~R["ok"]].to_string(index=False))
    if len(sys.argv) > 3:
        L = ["# 기준선 회귀 테스트 결과 (기준일 2026-12-04)", "", f"- 대조 항목 {len(R)}개, 허용 오차 밖 {n_bad}개",
             "- 허용 오차: 변곡점 완전 일치, 확률 ±1%p, 가격 분위수 ±2%, 시점 분위수 ±5거래일", "",
             "| 구분 | 항목 | 새 계산 | 이전 분석 | 차이 | 통과 |", "|---|---|---|---|---|---|"]
        for r in rows:
            fmtv = lambda v: f"{v:.4g}" if isinstance(v, float) else str(v)
            L.append(f"| {r['area']} | {r['item']} | {fmtv(r['new'])} | {fmtv(r['ref'])} | {r['diff']} | {'✓' if r['ok'] else '✗'} |")
        open(sys.argv[3], "w").write("\n".join(L) + "\n")
    sys.exit(1 if n_bad else 0)
