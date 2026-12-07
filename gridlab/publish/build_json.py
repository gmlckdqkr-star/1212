"""계산 결과(work/)를 휴대폰 화면용 JSON(site/data/)으로 정리한다.
화면은 이 파일들만 읽는다. 숫자를 새로 만들지 않고, 계산값을 표시 규칙에 맞게 옮기기만 한다."""
import json, os, glob
import numpy as np, pandas as pd
from .. import settings as S
from .fmt import sig, pct_int, p100, xun, month, span

SITE_DATA = os.environ.get("GRIDLAB_SITE_DATA", os.path.join(S.ROOT, "site", "data"))
import yaml as _yaml
_TK = _yaml.safe_load(open(os.path.join(S.ROOT, "config", "tickers.yaml"), encoding="utf-8"))
NAMES = {k: v.get("name", k) for k, v in _TK.items()}
ORDER = list(_TK.keys())
DISCLAIMER = "수리적 참고 자료이며 투자 조언이 아님"

def _j(p):
    p = os.path.join(S.OUT, p)
    return json.load(open(p)) if os.path.exists(p) else None

def _csv(p):
    p = os.path.join(S.OUT, p)
    return pd.read_csv(p) if os.path.exists(p) else None

def _raw(t):
    f = os.path.join(S.DATA, f"yf_{t.replace('^', '_').replace('=', '_')}.csv")
    df = pd.read_csv(f, index_col=0)
    df.index = pd.to_datetime(df.index, utc=True).tz_convert("America/New_York").tz_localize(None).normalize()
    return df[~df.index.duplicated(keep="last")].sort_index().loc[:S.ASOF]

def _rank(cells, kind, n=3):
    """셀(가격대×시점창) 확률표 → 1·2·3순위 + 나머지. 합계 100."""
    cells = sorted(cells, key=lambda c: -c["prob"])
    top = cells[:n]; rest = max(0.0, 1.0 - sum(c["prob"] for c in top)) if sum(c["prob"] for c in cells) <= 1.0001 else sum(c["prob"] for c in cells[n:])
    ps = pct_int([c["prob"] for c in top] + [rest])
    rows = []
    for i, c in enumerate(top):
        held = c.get("t_med", 1) <= 0
        rows.append(dict(rank=i + 1, price=c["zone_label"], price_med=sig(c["p_med"]), price_lo=sig(c["p_lo"]), price_hi=sig(c["p_hi"]),
                         when=c["win_label"], when_detail=None if held or c.get("unconfirmed") else span_t(c), held=bool(held), prob=ps[i]))
    rows.append(dict(rank=None, price="나머지", when="", prob=ps[-1]))
    return rows

_FD = None
def _date_of(t):
    """거래일 오프셋(기준일=0) → 날짜."""
    global _FD
    from ..core import gridlib as gl
    if _FD is None: _FD = gl.future_trading_days(S.ASOF, 9000)
    t = int(round(t))
    return S.ASOF if t <= 0 else _FD[t - 1]

def span_t(c):
    return span(_date_of(c["t_lo"]), _date_of(c["t_hi"]))

def _q(d, lo="0.1", hi="0.9"):
    return [sig(d[lo]), sig(d[hi])]

def _qlev(d, lev):
    """저장된 분위수(0.05~0.95) 사이를 로그가격으로 보간해 임의 수준의 분위수."""
    ks = sorted(float(k) for k in d); vs = [max(float(d[str(k)] if str(k) in d else d[f"{k:g}"]), 1e-9) for k in ks]
    return float(np.exp(np.interp(lev, ks, np.log(vs))))

def _cal_interval(d, fam, kind):
    """보정된 80% 구간(과거 순차 예측에서 실제 약 80%가 들어오도록 폭 조정). 보정 정보 없으면 10~90분위."""
    cal = _j("calibration.json") or {}
    it = (cal.get("intervals") or {}).get(fam, {}).get(kind)
    if not it: return [sig(d["0.1"]), sig(d["0.9"])], None
    lo, hi = it["levels"]
    return [sig(_qlev(d, lo)), sig(_qlev(d, hi))], dict(levels=[lo, hi], coverage_raw80=it["coverage_raw80"], n=it["n"])

FAM = {k: (None if v.get("calib", "none") == "none" else v["calib"].replace("borrow_", "")) for k, v in _TK.items()}
CALIB_KIND = {k: v.get("calib", "none") for k, v in _TK.items()}
GROUPS = {k: v.get("group", "") for k, v in _TK.items()}

def _ladder_cycles(t, out, from_peak_pct=None):
    tt = _csv("touch_tables.csv")
    if tt is not None:
        x = tt[tt["ticker"] == t]
        out["ladder"] = [dict(side="down" if "하락" in s else "up", level=sig(l), vs_now=round(v), p21=int(round(a)), p63=int(round(b)), p252=int(round(c)))
                         for s, l, v, a, b, c in zip(x["side"], x["level"], x["vs_now_pct"], x["21d"], x["63d"], x["252d"])]
    cy = _csv(f"cycles_{t}.csv")
    if cy is not None:
        cy = cy.tail(8)
        out["cycles"] = [dict(peak_date=a, bottom_date=b, decline=round(c), bear_days=int(d), top_date=e if isinstance(e, str) else None,
                              mult=None if pd.isna(f) else sig(f), bull_days=None if pd.isna(g) else int(g), synthetic=bool(h))
                         for a, b, c, d, e, f, g, h in zip(cy["etf_prev_top_date"], cy["etf_bottom_date"], cy["etf_decline"], cy["etf_bear_days"],
                                                           cy["etf_top_date"], cy["etf_mult"], cy["etf_bull_days"], cy["synthetic"])]
        done = cy.dropna(subset=["etf_decline"])
        if len(done) >= 3 and from_peak_pct is not None:
            out["state"]["decline_pctile"] = int(round((done["etf_decline"] >= from_peak_pct).mean() * 100))

def _fair(t):
    gf = (_j("grid_fair.json") or {}).get(t, {}).get("fair")
    return None if gf is None else dict(lo=sig(gf["fair_lo"]), mid=sig(gf["fair_mid"]), hi=sig(gf["fair_hi"]), gap_pct=round(gf["gap_pct"]),
                                        methods={k: sig(v) for k, v in gf["comp"].items()}, vol_band=[sig(x) for x in gf["vol_band"]],
                                        spread_ratio=sig(gf["max_method"] / gf["min_method"]) if gf.get("min_method") else None)

def quarterly_up(t, r):
    """분기급 상승 파동 진행 중(기준일이 파동 최고 종가). 고점이 먼저, 그다음 바닥."""
    T, B, st = r["top"], r["bottom"], r["state"]; price = r["price"]
    out = dict(
        theta=r["theta"], phase="up", validation="none",
        state=dict(direction="상승 파동 진행 중 (고점 미확정)", run_high=sig(st["run_high"]), run_high_date=st["run_high_date"],
                   rise_pct=round(st["U_rise"] * 100), since=st["U_trough_date"], confirm_down_pct=round(st["confirm_down_pct"] * 100)),
        p_top_in=dict(value=p100(T["p_hold"]), path_model=p100(T["p_hold_M1"])),
        p_bottom_in=None,
        top=dict(rank=_rank(T["cells"], "top"), p80_price=[sig(T["price_q"]["0.1"]), sig(T["price_q"]["0.9"])],
                 p80_when=None if not T.get("newhigh_t_q") else span(T["newhigh_t_q"]["0.1"], T["newhigh_t_q"]["0.9"]),
                 median_price=sig(T["price_q"]["0.5"]), median_when=None),
        bottom=dict(rank=_rank(B["cells"], "bottom"), p80_price=[sig(B["all_price_q"]["0.1"]), sig(B["all_price_q"]["0.9"])],
                    p80_when=span(B["t_q"]["0.1"], B["t_q"]["0.9"]), median_price=sig(B["all_price_q"]["0.5"]), median_when=xun(B["t_q"]["0.5"])),
        fair=_fair(t), methods=dict(path_model=dict(note="상승 파동 상태는 경로모형만 사용(순차 검증 대상 아님)")), uncertain=True)
    _ladder_cycles(t, out)
    out["reasons"] = [f"기초지수가 직전 저점({st['U_trough_date']})에서 {round(st['U_rise'] * 100)}% 올라 오늘이 이번 상승의 최고 종가입니다.",
                      f"여기서 기초지수가 {abs(round(st['confirm_down_pct'] * 100))}% 떨어지면 지금 고점이 분기급 고점으로 확정됩니다.",
                      "이 상태(상승 중)의 확률은 과거 순차 검증을 거치지 않아 불확실성이 큽니다."]
    return out

_FAMK = {"SEMI": "반도체", "NDX": "나스닥100", "SPX": "S&P500"}
def scorecard(t):
    """과거 검증 성적표: 같은 계산을 과거 시점마다 돌려 실제 결과와 비교한 값(backtest_summary.csv)을 옮긴다."""
    kind = CALIB_KIND.get(t, "none")
    if kind == "none":
        return dict(kind="none", title="자체 과거 검증 없음",
                    text="비슷하게 움직이는 지수의 긴 과거 기록이 없어, 확률은 경로모형 값 그대로입니다. 다른 종목보다 덜 검증된 숫자로 보세요.")
    fam = kind.replace("borrow_", ""); bs = _csv("backtest_summary.csv")
    if bs is None: return dict(kind="pending", title="검증 결과 준비 중", text="주간 과거 검증이 아직 끝나지 않았습니다.")
    from ..core import config as cf
    lev = int(cf.LEVN.get(t, 1)); x = bs[bs["underlying"] == fam]
    rows = x[x["leverage"] == ("L3" if lev >= 3 else "L1")] if lev != 2 else x[x["leverage"].isin(["L3", "L1"])]
    if rows.empty: return dict(kind="pending", title="검증 결과 준비 중", text="이 계열의 과거 검증 표본이 없습니다.")
    m = rows.select_dtypes("number").mean()
    def g(k): return None if k not in m or pd.isna(m[k]) else int(round(float(m[k])))
    hp, hr, cv = g("hold_pred"), g("hold_real"), g("cov80_bottom_price")
    gap = None if hp is None or hr is None else abs(hp - hr)
    grade = "좋음" if gap is not None and gap <= 5 else ("보통" if gap is not None and gap <= 10 else "주의")
    widened = bool(((_j("calibration.json") or {}).get("intervals") or {}).get(fam, {}).get("bottom_price"))
    own = not kind.startswith("borrow")
    out = dict(kind="own" if own else "borrow", family=_FAMK.get(fam, fam), grade=grade, n=int(rows["n_instances"].max()),
               period=[str(rows["first"].min())[:4], str(rows["last"].max())[:4]],
               hold_pred=hp, hold_real=hr, bottom_rank1=[g("bottom_rank1_hit"), g("bottom_rank1_pred")], bottom_top3=[g("bottom_top3_hit"), g("bottom_top3_pred")],
               top_top3=[g("top_top3_hit"), g("top_top3_pred")], cov80_bottom=cv, cov80_top=g("cov80_top_price_mix"), cov80_1y=g("cov80_price_1y"), widened=widened,
               note=None if lev != 2 else "2배 종목은 1배·3배 검증값의 평균입니다.")
    out["title"] = (f"과거 {out['n']}번의 하락 파동으로 검증" if own else f"{out['family']} 과거 검증값을 빌려 씀 ({out['n']}번)")
    out["text"] = (f"과거 같은 상황에서 '바닥 확률'을 평균 {hp}%로 냈고, 실제로 바닥이었던 비율은 {hr}%였습니다. "
                   + (f"보정 전 '80% 가격 구간' 안에 실제 바닥이 들어온 비율은 {cv}%였고, 화면의 구간은 실제로 약 80%가 들어오도록 폭을 조정한 것입니다."
                      if widened else f"'80% 가격 구간' 안에 실제 바닥이 들어온 비율은 {cv}%입니다(80%에 가까울수록 정직한 구간).")
                   + ("" if own else " 이 종목 자체 기록이 짧아 비슷한 지수의 성적을 빌려 쓴 값입니다."))
    return out

def quarterly(t):
    r = _j(f"result_{t}.json")
    if r is None: return None
    if r.get("mode") == "up": return quarterly_up(t, r)
    fam = FAM[t]
    B, T, st = r["bottom"], r["top"], r["state"]
    gf = (_j("grid_fair.json") or {}).get(t, {}).get("fair")
    price = r["price"]
    peak_date = T["prior_top_date"]; peak = T["prior_top"]
    out = dict(
        theta=r["theta"],
        phase="down", validation={"none": "none"}.get(CALIB_KIND[t], "borrow" if CALIB_KIND[t].startswith("borrow") else "own"),
        state=dict(direction=("고점 대비 조정 중 (분기급 하락은 아직 미확정)" if r.get("forced") else "하락 파동 진행 중 (바닥 미확정)"), forced=bool(r.get("forced")), peak=sig(peak), peak_date=peak_date, from_peak_pct=round((price / peak - 1) * 100),
                   prior_low=sig(st["prior_low"]), prior_low_date=st["prior_low_date"], rebound_pct=round((price / st["prior_low"] - 1) * 100),
                   rebound_high=sig(st["rebound_high"]), rebound_high_date=st["rebound_high_date"],
                   days_from_peak=int(np.busday_count(pd.Timestamp(peak_date).date(), S.ASOF.date())),
                   underlying_depth_pct=round(st["U_depth"] * 100), confirm_up_pct=round(st["confirm_U_pct"] * 100)),
        p_bottom_in=dict(value=p100(B["p_hold"]), path_model=p100(B["p_hold_M1"]), history=p100(B["p_hold_emp"]) if B["p_hold_emp"] is not None else None,
                         close_basis=p100(B["p_hold_close_M1"]), before_calib=p100(B.get("p_hold_ref_method", B["p_hold"])), calib_method=B.get("calib_method")),
        bottom=dict(rank=_rank(B["cells"], "bottom"),
                    p80_price=_cal_interval(B["all_price_q"], fam, "bottom_price")[0], p80_calib=_cal_interval(B["all_price_q"], fam, "bottom_price")[1], newlow_p80_price=_q(B["newlow_price_q"]),
                    newlow_p80_when=span(B["newlow_t_q"]["0.1"], B["newlow_t_q"]["0.9"]), newlow_median_when=xun(B["newlow_t_q"]["0.5"]),
                    confirm_p80_when=span(B["conf_t_q"]["0.1"], B["conf_t_q"]["0.9"])),
        top=dict(rank=_rank(T["cells"], "top"), p80_price=_cal_interval(T["price_q"], fam, "top_price_mix" if T["w_M4"] > 0 else "top_price_M1")[0],
                 p80_calib=_cal_interval(T["price_q"], fam, "top_price_mix" if T["w_M4"] > 0 else "top_price_M1")[1], p80_when=span(T["t_q"]["0.1"], T["t_q"]["0.9"]),
                 median_price=sig(T["price_q"]["0.5"]), median_when=xun(T["t_q"]["0.5"]), p_above_prior_top=p100(T["p_above_prior_top"]),
                 prior_top=sig(peak), p_below_now=p100(T["p_below_now"])),
        fair=None if gf is None else dict(lo=sig(gf["fair_lo"]), mid=sig(gf["fair_mid"]), hi=sig(gf["fair_hi"]), gap_pct=round(gf["gap_pct"]),
                                          methods={k: sig(v) for k, v in gf["comp"].items()}, vol_band=[sig(x) for x in gf["vol_band"]],
                                          spread_ratio=round(gf["max_method"] / max(gf["min_method"], 1e-9), 1)),
        methods=dict(path_model=dict(top_median=sig(T["M1_price_q"]["0.5"]), top_when=xun(T["M1_t_q"]["0.5"])),
                     cycle_history=dict(top_median=sig(T["M4_price_q"]["0.5"]), top_when=xun(T["M4_t_q"]["0.5"]), n_legs=T["n_legs"]),
                     weight_cycle_history=T["w_M4"]),
    )
    out["uncertain"] = bool(gf and gf["max_method"] / max(gf["min_method"], 1e-9) > 4)
    tt = _csv("touch_tables.csv")
    if tt is not None:
        x = tt[tt["ticker"] == t]
        out["ladder"] = [dict(side="down" if "하락" in s else "up", level=sig(l), vs_now=round(v), p21=int(round(a)), p63=int(round(b)), p252=int(round(c)))
                         for s, l, v, a, b, c in zip(x["side"], x["level"], x["vs_now_pct"], x["21d"], x["63d"], x["252d"])]
    cy = _csv(f"cycles_{t}.csv")
    if cy is not None:
        cy = cy.tail(8)
        out["cycles"] = [dict(peak_date=a, bottom_date=b, decline=round(c), bear_days=int(d), top_date=e if isinstance(e, str) else None,
                              mult=None if pd.isna(f) else sig(f), bull_days=None if pd.isna(g) else int(g), synthetic=bool(h))
                         for a, b, c, d, e, f, g, h in zip(cy["etf_prev_top_date"], cy["etf_bottom_date"], cy["etf_decline"], cy["etf_bear_days"],
                                                           cy["etf_top_date"], cy["etf_mult"], cy["etf_bull_days"], cy["synthetic"])]
        done = cy.dropna(subset=["etf_decline"])
        if len(done) >= 3:
            out["state"]["decline_pctile"] = int(round((done["etf_decline"] >= out["state"]["from_peak_pct"]).mean() * 100))
    out["reasons"] = reasons_q(out)
    return out

def reasons_q(q):
    s = q["state"]; p = q["p_bottom_in"]; R = []
    R.append(f"고점({s['peak_date']}) 대비 {s['from_peak_pct']}%, 직전 저점({s['prior_low_date']}) 대비 +{s['rebound_pct']}%.")
    R.append(f"기초지수가 저점에서 {s['confirm_up_pct']}% 더 오르면 이번 저점이 분기급 바닥으로 확정됩니다.")
    m = p.get("calib_method")
    if m:
        R.append(f"바닥 확률 {p['value']}%: 순차 백테스트에서 가장 잘 맞은 방식({m})으로 계산(경로 시뮬레이션 {p['path_model']}%, 보정 전 {p['before_calib']}%).")
    elif p["history"] is not None:
        R.append(f"바닥 확률 {p['value']}% = 경로 시뮬레이션 {p['path_model']}%와 과거 같은 반등 국면의 실제 빈도 {p['history']}%의 평균.")
    else:
        R.append(f"바닥 확률 {p['value']}%는 경로 시뮬레이션 값입니다.")
    if q.get("fair"):
        f = q["fair"]; R.append(f"적정가 중간값 {f['mid']} 대비 현재가 괴리 {f['gap_pct']:+d}% (방법별 범위 {f['spread_ratio']}배 차이{' → 불확실성 큼' if q['uncertain'] else ''}).")
    t = q["top"]; R.append(f"다음 분기급 고점 80% 구간 {t['p80_price'][0]}~{t['p80_price'][1]}, 시점 {t['p80_when']}.")
    return R

def big_generic(g):
    """big_generic.py 결과(SOXL 외 8종목) → 화면용. phase 0 = 하락 중(대바닥 대기), 1 = 상승 중(대고점 대기)."""
    ph = g["phase"]; st = g["state"]
    def by_date(rows): return [dict(date=x["date"], p=int(round(x["p"]))) for x in rows]
    bottom = dict(rank=_rank(g["bottom_cells"], "bottom"), p80_price=[sig(g["bottom_q"]["10"]), sig(g["bottom_q"]["90"])],
                  p80_when=span(g["bottom_date_q"]["10"], g["bottom_date_q"]["90"]), median_price=sig(g["bottom_q"]["50"]), median_when=xun(g["bottom_date_q"]["50"]))
    top = dict(rank=_rank(g["top_cells"], "top"), p80_price=[sig(g["top_q"]["10"]), sig(g["top_q"]["90"])],
               p80_when=span(g["top_date_q"]["10"], g["top_date_q"]["90"]), median_price=sig(g["top_q"]["50"]), median_when=xun(g["top_date_q"]["50"]),
               p_ge_prior=int(round(g["p_top_ge_ath"])), prior_top=sig(g["ath"]), p_below_now=int(round(g["p_top_lt_now"])))
    if ph == 0: bottom["by_date"] = by_date(g["first_by_date"])
    else: top["by_date"] = by_date(g["first_by_date"])
    if ph == 1:   # 상승 중에는 '직전 대고점 이상'·'지금보다 낮을' 확률이 자명하므로 뺀다
        top.pop("p_ge_prior"); top.pop("p_below_now"); top.pop("prior_top")
    sens = g.get("sensitivity", [])
    hs = [x["p_hold"] for x in sens]
    out = dict(
        generic=True, phase="down" if ph == 0 else "up", small_sample=True, d=g["d"],
        extreme=dict(price=sig(st["ext"]), date=st["ext_date"], anchor=sig(st["anchor"]), anchor_date=st["anchor_date"]),
        p_bottom_in=dict(value=int(round(g["p_hold"]))) if ph == 0 else None,
        p_top_in=dict(value=int(round(g["p_hold"]))) if ph == 1 else None,
        bottom=bottom, top=top,
        methods=[{k: (sig(v) if isinstance(v, float) and "%" not in k else (round(v) if isinstance(v, float) else v)) for k, v in m.items()} for m in g["methods"]],
        confirm=[dict(level=sig(x["level"]), p_reach=int(round(x["p_reach"])), p_hold_if_reached=None if x["p_hold_given"] is None else int(round(x["p_hold_given"]))) for x in g["confirm"]],
        touch_down=[dict(level=sig(x["level"]), p=int(round(x["p"]))) for x in g["touch"]],
        sensitivity=[dict(variant=x["variant"], state=x["state"], p_hold=int(round(x["p_hold"])), next_med=sig(x["next_med"]) if x["next_med"] else None) for x in sens],
        d_range=dict(p_lo=int(round(min(hs))), p_hi=int(round(max(hs)))) if hs else None,
        cycles=[dict(c, synthetic=c.get("synthetic", False)) for c in g.get("cycles", [])][-10:],
        n_cycles_since_1990=g.get("n_bottoms_since_1990"),
        assumptions=dict(preset="경로모형+과거 대사이클 반반 (판단값 없음)"),
    )
    return out

def big(t, tag=""):
    g = _j(f"integrated_{t}{tag}.json")
    if g is None: return None
    if g.get("generic"): return big_generic(g) if not tag else None
    hold = g["p_hold"] / 100.0
    sc = g["scenarios"]; ps = pct_int([x["prob"] for x in sc])
    out = dict(
        small_sample=True,
        p_bottom_in=dict(value=int(round(g["p_hold"]))),
        bottom=dict(rank=_rank(g["bottom_cells_coarse"], "bottom"), p80_price=[sig(g["bottom_all_q"]["10"]), sig(g["bottom_all_q"]["90"])],
                    by_date=[dict(date=x["date"], p=int(round(x["p"]))) for x in g["bottom_by_date"]]),
        top=dict(rank=_rank(g["top_cells_coarse"], "top"), p80_price=[sig(g["top_all_q"]["10"]), sig(g["top_all_q"]["90"])],
                 p80_when=span(g["top_date_q"]["10"], g["top_date_q"]["90"]), median_price=sig(g["top_all_q"]["50"]), median_when=xun(g["top_date_q"]["50"]),
                 p_ge_prior=int(round(g["p_top_ge302"])), p_below_now=int(round(g["p_top_lt_now"]))),
        scenarios=[dict(name=x["scenario"], prob=ps[i], bottom_med=sig(x["bot_q50"]), bottom_when=xun(x["bot_date_q50"]),
                        top_med=sig(x["top_q50"]), top_when=xun(x["top_date_q50"])) for i, x in enumerate(sc)],
        methods=g["method_votes"],
        confirm=[dict(level=sig(x["level"]), p_reach=int(round(x["p_reach"])), p_hold_if_reached=int(round(x["p_hold_given"]))) for x in g["trigger_up"]],
        touch_down=[dict(level=sig(x["level"]), p=int(round(x["p_le"]))) for x in g["touch_bottom"]],
        assumptions=dict(F=g["F"], p_rec=g["p_rec"], hold_share_of_top_bin=g["hold_share_of_top_bin"], preset="2026-12 판단값"),
    )
    sens = _csv(f"sensitivity_bigframe_{t}.csv")
    if sens is not None:
        out["sensitivity"] = [dict(variant=v, p_hold=int(round(h)), top_med=sig(m)) for v, h, m in zip(sens["variant"], sens["p_hold"], sens["top_med"])]
    return out

def chart(t, q, b):
    e = _raw(t)
    w = e["Close"].resample("W-FRI").last().dropna()                       # 상장 이후 전체(주간)
    dly = e.loc[e.index[-1] - pd.DateOffset(years=3):]                      # 최근 3년(일간, 고가·저가 포함)
    out = dict(weekly=[[d.strftime("%Y-%m-%d"), sig(v)] for d, v in w.items()],
               daily=[[d.strftime("%Y-%m-%d"), sig(c), sig(l), sig(h)] for d, c, l, h in zip(dly.index, dly["Close"], dly["Low"], dly["High"])])
    cy = _csv(f"cycles_{t}.csv"); piv = []
    if cy is not None:
        for _, r in cy.iterrows():
            if isinstance(r["etf_bottom_date"], str) and r["etf_bottom_date"] >= str(w.index[0].date()):
                piv.append(dict(frame="q", type="bottom", date=r["etf_bottom_date"], price=sig(r["etf_bottom"]), confirmed=bool(r["trough_confirmed"])))
            if isinstance(r["etf_top_date"], str) and r["etf_top_date"] >= str(w.index[0].date()):
                piv.append(dict(frame="q", type="top", date=r["etf_top_date"], price=sig(r["etf_top"]), confirmed=bool(r["peak_confirmed"])))
    legs = _csv(f"big_legs_{t}.csv")
    if legs is not None:
        for _, r in legs.iterrows():
            for k, ty in (("bottom", "bottom"), ("top", "top")):
                if r[k + "_date"] >= str(w.index[0].date()):
                    piv.append(dict(frame="big", type=ty, date=r[k + "_date"], price=sig(r[k]), confirmed=bool(r["confirmed"]) or ty == "bottom"))
    out["pivots"] = piv
    if q:
        out["boxes"] = [dict(frame="q", type="bottom", p=q["bottom"].get("newlow_p80_price") or q["bottom"]["p80_price"], when=q["bottom"].get("newlow_p80_when") or q["bottom"].get("p80_when")),
                        dict(frame="q", type="top", p=q["top"]["p80_price"], when=q["top"]["p80_when"])]
    return out

# ---------------- 시장 전망 확률 네 가지 ----------------
OUTLOOK_DEF = {
    "crash": ("급락 위험", "1년 안 −20%", "앞으로 1년 안에 S&P500이 지금보다 20% 넘게 떨어진 적이 있을 확률"),
    "recession": ("경기침체", "12개월 안", "앞으로 12개월 안에 미국이 경기침체(NBER 판정 기준)에 들어가 있을 확률"),
    "boom": ("장기 호황", "3년 뒤 +50%", "3년 뒤 S&P500이 지금보다 50% 넘게 올라 있을 확률"),
    "surge": ("급등", "1년 안 +30%", "앞으로 1년 안에 S&P500이 지금보다 30% 넘게 오른 적이 있을 확률"),
}
def _verdict(skill):
    """과거 검증에서 '평소 빈도만 말하는 것'보다 나았는지."""
    if skill is None: return dict(key="none", label="검증 자료 부족", text="과거 검증 표본이 부족합니다.")
    if skill > 0.02: return dict(key="good", label="검증: 평소보다 조금 나음", text="과거 검증에서 '평소 빈도'만 말하는 것보다 조금 더 잘 맞았습니다. 차이는 크지 않습니다.")
    if skill >= -0.02: return dict(key="same", label="검증: 평소 빈도 수준", text="과거 검증에서 '평소 빈도'만 말하는 것과 비슷했습니다. 평소 빈도와 함께 보세요.")
    return dict(key="worse", label="검증: 평소 빈도보다 못함", text="과거 검증에서 '평소 빈도'만 말하는 것보다 못했습니다. 이 숫자보다 평소 빈도를 우선 참고하세요.")

def _pack_q(hist, today):
    """분기 간격 과거 값 + 오늘 값 → 추이 차트용."""
    pts = [[d, float(v)] for d, v in hist if d < today[0]] + [today]
    cut = (pd.Timestamp(today[0]) - pd.DateOffset(years=10)).strftime("%Y-%m-%d")
    return {"10y": [x for x in pts if x[0] >= cut], "all": pts}

def outlook(asof):
    o = _j("outlook.json"); e = _j("macro_econ.json") or {}; rm = e.get("recession_model")
    prev = {}
    try:
        for it in json.load(open(os.path.join(SITE_DATA, "outlook.json"))).get("items", []): prev[it["id"]] = it.get("daily", [])
    except Exception: pass
    items = []
    for k in ("crash", "recession", "boom", "surge"):
        nm, short, df = OUTLOOK_DEF[k]
        if k == "recession":
            if not rm: continue
            sk = None if not rm.get("brier_base") else 1 - rm["brier"] / rm["brier_base"]
            cal = []
            for c in rm.get("calibration", []):
                try: a, b = [float(x) for x in c["bin"].strip("(]").split(",")]; lab = "%d~%d%%" % (round(max(a, 0) * 100), round(b * 100))
                except Exception: a, b, lab = 0, 1, c["bin"]
                cal.append(dict(bin=lab, lo=max(a, 0), hi=b, n=c["n"], pred=c["pred"], real=c["real"]))
            p = rm["p_now"]; base = None
            tot = sum(c["n"] for c in cal)
            if tot: base = sum(c["n"] * c["real"] for c in cal) / tot / 100
            it = dict(id=k, name=nm, short=short, definition=df, p=p100(p), base=None if base is None else int(round(base * 100)), skill=sk, n=rm.get("oos_n"),
                      period=["1995", str(rm.get("asof_month", ""))[:4]], calibration=cal, series=rm.get("series") or {},
                      basis="금리차(10년−3개월)·회사채 스프레드·실업률 변화·금융여건으로 맞춘 프로빗 모형. 1995년부터 매년 그때까지의 자료만으로 다시 맞춰 검증.",
                      asof=rm.get("asof_month"))
        else:
            ev = (o or {}).get("events", {}).get(k)
            if not ev: continue
            pct = round(ev["p"] * 100, 1)
            it = dict(id=k, name=nm, short=short, definition=df, p=p100(ev["p"]), base=None if ev.get("base_rate") is None else int(round(ev["base_rate"] * 100)),
                      skill=ev.get("skill"), n=ev.get("n"), period=[str(ev.get("first") or "")[:4], str(ev.get("last") or "")[:4]],
                      calibration=[dict(bin=c["bin"], lo=c["lo"], hi=c["hi"], n=c["n"], pred=c["pred"], real=c["real"]) for c in ev.get("calibration", [])],
                      series=_pack_q(ev.get("history", []), [o["asof"], pct]),
                      basis=f"{o['basis']}. 종목 계산과 같은 경로 모형을 1960년부터 약 분기마다 그날까지의 자료만으로 다시 돌려 검증(과거 시점은 경로 {o['paths_past']:,}개).",
                      asof=o["asof"])
        pv = it["p"] / 100.0
        it["my_bin"] = next((c for c in it["calibration"] if c["lo"] <= pv < c["hi"] or (pv >= c["hi"] >= 1)), None)
        it["verdict"] = _verdict(it["skill"]); it["skill"] = None if it["skill"] is None else round(float(it["skill"]), 3)
        d = [x for x in prev.get(k, []) if x[0] != asof] + [[asof, it["p"]]]
        it["daily"] = d[-400:]
        items.append(it)
    if not items: return None
    doc = dict(asof=asof, items=items, disclaimer=DISCLAIMER,
               note="확률은 모형값입니다. 숫자 옆 '평소'는 과거에 아무 날이나 골랐을 때 같은 일이 일어난 비율입니다. 예측할 수 없는 사건(블랙스완)은 어떤 확률에도 들어 있지 않습니다.")
    json.dump(doc, open(os.path.join(SITE_DATA, "outlook.json"), "w"), ensure_ascii=False, separators=(",", ":"), default=float)
    return doc

# ---------------- 가격 위치 점수 ----------------
def score_of(t):
    s = (_j("score.json") or {}).get(t)
    if not s: return None
    if s.get("score") is None: return dict(score=None, reason=s.get("reason"))
    v = s.get("validation") or {}
    out = dict(score=s["score"], pct=s["pct"], asof=s.get("asof"), parts=s.get("parts"), synthetic=bool(s.get("synthetic")), leverage=s.get("leverage"),
               validated=bool(v.get("passed")), validation=v, history=s.get("history", [])[-360:])
    out["label"] = "쌈" if s["score"] <= 3 else "비쌈" if s["score"] >= 8 else "중간"
    if v.get("passed"):
        out["text"] = (f"과거 {v['n']}개월 검증에서 점수가 낮을 때(1~3) 1년 뒤 평균 수익률이 높을 때(8~10)보다 {v['diff_low_high']}%p 높았습니다. "
                       "평균의 차이일 뿐이고, 낮은 점수에서도 크게 잃은 해가 있었습니다(표의 '나쁜 경우').")
    else:
        out["text"] = ("이 점수는 '지금 가격이 자기 과거에 비해 어디쯤인가'만 보여 줍니다. 과거 검증에서 점수가 낮다고 1년 뒤 수익률이 뚜렷하게 높지 않았습니다"
                       + (f"({v['reason']})." if v.get("reason") else ".") + " 사고팔 근거로 쓰지 마세요.")
    return out

def publish_macro(asof):
    m = _j("macro_market.json")
    if m: json.dump(m, open(os.path.join(SITE_DATA, "market.json"), "w"), ensure_ascii=False, separators=(",", ":"), default=float)
    e = _j("macro_econ.json"); i = _j("macro_intl.json")
    if e:
        if i: e["intl"] = i
        json.dump(e, open(os.path.join(SITE_DATA, "econ.json"), "w"), ensure_ascii=False, separators=(",", ":"), default=float)

SRC_NAMES = {"yahoo": "야후 파이낸스(가격·VIX·윌셔5000)", "nasdaq": "Nasdaq.com(종가 교차검증)", "fred": "FRED(미국 경제지표)", "oecd_money": "OECD 통화량",
             "oecd_cpi": "OECD 물가", "ecb": "ECB(유로존 통화량·물가)", "bis": "BIS 정책금리", "cnn_fg": "CNN 공포탐욕", "wsts": "WSTS 반도체 매출", "cal": "연준·BEA 일정"}

def sources_status():
    st = {}
    f = os.path.join(S.DATA, "_status.json")
    if os.path.exists(f): st = json.load(open(f))
    agg = {}
    for k, v in st.items():
        g = k.split(":")[0]; a = agg.setdefault(g, dict(n=0, ok=0, last_obs=None, failed=[]))
        a["n"] += 1
        if v.get("ok"): a["ok"] += 1
        else: a["failed"].append(k.split(":")[-1])
        if v.get("last_obs") and (a["last_obs"] is None or str(v["last_obs"]) > a["last_obs"]): a["last_obs"] = str(v["last_obs"])[:10]
    return [dict(name=SRC_NAMES.get(g, g), ok=a["ok"] == a["n"], ok_count=a["ok"], total=a["n"], last=a["last_obs"],
                 note=None if not a["failed"] else "실패: " + ", ".join(a["failed"][:6]) + (" 외" if len(a["failed"]) > 6 else "") + " → 마지막 정상값 사용")
            for g, a in agg.items()]

def changes_vs_previous(summary):
    f = os.path.join(SITE_DATA, "tickers.json")
    if not os.path.exists(f): return []
    try:
        prev = {x["ticker"]: x for x in json.load(open(f))["tickers"]}
    except Exception:
        return []
    out = []
    for x in summary:
        p = prev.get(x["ticker"])
        if not p: continue
        a, b = p.get("p_bottom_q"), x.get("p_bottom_q")
        if a is not None and b is not None and abs(a - b) >= 5:
            out.append(dict(ticker=x["ticker"], text=f"{x['ticker']} 분기급 바닥 확률 {a}% → {b}% (가격 {p['price']} → {x['price']})", delta=b - a))
    out.sort(key=lambda d: -abs(d["delta"]))
    return [d["text"] for d in out[:3]]

def main():
    os.makedirs(SITE_DATA, exist_ok=True)
    asof = S.ASOF.strftime("%Y-%m-%d"); summary = []
    for t in ORDER:
        q = quarterly(t); b = big(t)
        if q is None: continue
        e = _raw(t); price = float(e["Close"].iloc[-1]); prev = float(e["Close"].iloc[-2])
        nb = None; bl = "대단위급 계산 준비 중"
        if b and b.get("phase") == "up":
            nb = f"다음 대바닥 중앙 {b['bottom']['median_price']} ({b['bottom']['median_when']}), 80% 구간 {b['bottom']['p80_price'][0]}~{b['bottom']['p80_price'][1]}"
            bl = f"대단위급 상승 중, 고점 형성 확률 {b['p_top_in']['value']}% (검증 표본 적음)"
        elif b:
            nb = f"다음 대고점 중앙 {b['top']['median_price']} ({b['top']['median_when']}), 80% 구간 {b['top']['p80_price'][0]}~{b['top']['p80_price'][1]}"
            bl = f"대단위급 바닥 확률 {b['p_bottom_in']['value']}% (검증 표본 적음)"
        if q.get("phase") == "up": ql = f"분기급 상승 중, 고점 형성 확률 {q['p_top_in']['value']}%"
        elif q["state"].get("forced"): ql = f"고점 대비 {q['state']['from_peak_pct']}% 조정 중, 바닥 확률 {q['p_bottom_in']['value']}%"
        else: ql = f"분기급 하락 중, 바닥 확률 {q['p_bottom_in']['value']}%"
        lines = dict(quarterly=ql,
                     big=bl,
                     next_top=nb or f"다음 분기급 고점 중앙 {q['top']['median_price']} ({q['top']['median_when']})")
        qp = q.get("p_bottom_in") or {}
        doc = dict(ticker=t, name=NAMES[t], asof=asof, price=sig(price), chg_1d=round((price / prev - 1) * 100, 1), lines=lines,
                   quarterly=q, big=b, chart=chart(t, q, b), scorecard=scorecard(t), score=score_of(t), disclaimer=DISCLAIMER)
        if b:
            ps = {"neutral": b}
            for k, tag in (("optimistic", "_opt"), ("pessimistic", "_pes"), ("rule", "_rule")):
                x = big(t, tag)
                if x: x["assumptions"]["preset"] = k; ps[k] = x
            if len(ps) > 1: doc["presets"] = ps
        json.dump(doc, open(os.path.join(SITE_DATA, f"t_{t}.json"), "w"), ensure_ascii=False, separators=(",", ":"), default=float)
        summary.append(dict(ticker=t, name=NAMES[t], price=doc["price"], chg_1d=doc["chg_1d"], lines=lines, uncertain=q["uncertain"],
                            group=GROUPS.get(t, ""), score=(doc["score"] or {}).get("score"), score_ok=bool((doc["score"] or {}).get("validated")), check=doc["scorecard"].get("grade", doc["scorecard"]["kind"]), q_phase=q.get("phase", "down"), big_phase=(b or {}).get("phase", "down") if b else None,
                            p_bottom_q=qp.get("value"), p_top_q=(q.get("p_top_in") or {}).get("value"), p_bottom_big=b["p_bottom_in"]["value"] if b and b.get("p_bottom_in") else None,
                            p_top_big=b["p_top_in"]["value"] if b and b.get("p_top_in") else None))
    changes = changes_vs_previous(summary)
    json.dump(dict(asof=asof, tickers=summary), open(os.path.join(SITE_DATA, "tickers.json"), "w"), ensure_ascii=False, indent=0)
    publish_macro(asof)
    try: outlook(asof)
    except Exception as ex: print("outlook publish failed:", repr(ex))
    src = sources_status()
    warns = [dict(level="warn", text=f"{x['name']}: {x['note']}") for x in src if not x["ok"]]
    tf = os.path.join(S.OUT, "ticker_failed.txt")
    if os.path.exists(tf):
        names = sorted({ln.split(":")[0] for ln in open(tf) if ln.strip()})
        warns.append(dict(level="warn", text=f"오늘 계산에 실패한 종목({', '.join(names)})은 표시하지 않습니다."))
    bf = os.path.join(S.OUT, "big_failed.txt")
    if os.path.exists(bf):
        names = sorted({ln.split(":")[0] for ln in open(bf) if ln.strip()})
        warns.append(dict(level="warn", text=f"오늘 대단위급 계산이 실패한 종목({', '.join(names)})은 대단위급 결과를 표시하지 않습니다."))
    for nm in ("macro_market.json", "macro_intl.json"):
        for w in (_j(nm) or {}).get("warnings", []): warns.append(dict(level="warn", text=w))
    wd = "월화수목금토일"[S.ASOF.weekday()]
    meta = dict(asof=asof, generated_at=pd.Timestamp.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"), data_time_note=f"{asof}({wd}) 미국 장 마감 기준",
                warnings=warns, changes_today=changes, ok=True, preset="neutral", disclaimer=DISCLAIMER)
    json.dump(meta, open(os.path.join(SITE_DATA, "meta.json"), "w"), ensure_ascii=False, indent=1)
    from . import info as _info
    info = _info.build(econ=_j("macro_econ.json"), market=_j("macro_market.json"), tickers=summary)
    info["sources"] = src
    json.dump(info, open(os.path.join(SITE_DATA, "info.json"), "w"), ensure_ascii=False, indent=1, default=float)
    print("published", len(summary), "tickers to", SITE_DATA)

if __name__ == "__main__":
    main()
