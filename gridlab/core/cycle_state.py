# cycle_state.py — SOXL 대단위급 '사이클 상태': 기준일 자료에서 한 번 만들고, 대단위급 단계(run_big, big2, big3,
#   components, sent_events, integrate, sensitivity, touch_tables)는 모두 이것만 읽는다. (2026-12 외부 검토 A2)
#   예전에는 2026-12-04 값(SOXL 38.20, SOXX 137.60, 저점 24.61, 고점 302 등)이 코드에 박혀 있었다.
#
#   내용: SOXL·SOXX 기준일 종가, 직전 대고점(가격·날짜), 그 뒤 최저가(장중, 날짜), 최저가 뒤 반등 고가(날짜), 사상 최고가,
#         SOXX 환산 종가 기준 대고점 종가와 고점 이후 최저 종가, 시나리오 구간 경계(SOXX 가격), 하락 국면 가정 점검 결과.
#   구간 경계는 비율로 적는다: S1/N1 경계 = 현재 SOXX 종가 저점 × EDGE_LOW_RATIO, 나머지 = 직전 대고점 SOXX 종가 × EDGE_PEAK_RATIOS.
#   (2026-12-04 상태에서는 예전 고정값 118 / 105 / 92 / 80 / 65가 그대로 나온다: 저점 종가 123.40, 고점 종가 218.19)
import json, os
import numpy as np, pandas as pd
from .. import settings as S
from . import gridlib as gl, cycles as cy

TICKER, UNAME, LEV, UPRICE = "SOXL", "SEMI", 3, "SOXX"
UP_MULT, DOWN_THR = 5.0, 0.80                       # 대바닥 = 그 뒤 5배 오르기 전 저점, 대고점 = 그 뒤 80% 빠지기 전 고점
EDGE_LOW_RATIO = 0.9562399009                       # 118 / 123.40 (2026-12-04 SOXX 종가 저점)
EDGE_PEAK_RATIOS = (0.4812231189, 0.4216431137, 0.3666461858, 0.2979000260)   # 105, 92, 80, 65 / 218.194 (2026-06-22 SOXX 환산 종가)


def big_zigzag(lo, hi, up=UP_MULT, down=DOWN_THR):
    """장중 가격의 x up / -down 지그재그. [(위치, 'top'|'bottom'|'top?'|'bottom?', 가격)], 마지막은 미확정."""
    piv = []; mode = None; mn = lo[0]; mn_i = 0; mx = hi[0]; mx_i = 0
    for i in range(len(lo)):
        if mode is None:
            if hi[i] > mx: mx, mx_i = hi[i], i
            if lo[i] < mn: mn, mn_i = lo[i], i
            if lo[i] <= (1-down)*mx and mx_i < i: mode = "down"; piv.append((mx_i, "top", mx)); mn, mn_i = lo[i], i
            elif hi[i] >= up*mn and mn_i < i: mode = "up"; piv.append((mn_i, "bottom", mn)); mx, mx_i = hi[i], i
        elif mode == "down":
            if lo[i] < mn: mn, mn_i = lo[i], i
            elif hi[i] >= up*mn: piv.append((mn_i, "bottom", mn)); mode = "up"; mx, mx_i = hi[i], i
        else:
            if hi[i] > mx: mx, mx_i = hi[i], i
            elif lo[i] <= (1-down)*mx: piv.append((mx_i, "top", mx)); mode = "down"; mn, mn_i = lo[i], i
    piv.append((mn_i, "bottom?", mn) if mode == "down" else (mx_i, "top?", mx))
    return piv


def soxx_px():
    """반도체 기초지수(SOXX 총수익, 2001년 전은 ^SOX)를 기준일 SOXX 종가에 맞춰 환산한 가격 계열."""
    U = gl.build_underlyings()[UNAME]["idx"]
    return U*soxx_close()/U.iloc[-1]


def soxx_close():
    return float(gl.raw(UPRICE)["Close"].iloc[-1])


def _d(x): return str(pd.Timestamp(x).date())


def compute():
    e = cy.extended_etf(TICKER, UNAME, LEV)
    raw = gl.raw(TICKER)
    lo = e["Low"].values; hi = e["High"].values; dates = e.index
    piv = big_zigzag(lo, hi)
    reasons = []
    last = piv[-1]
    tops = [p for p in piv if p[1] == "top"]
    top_i, _, top_p = tops[-1]
    top_date = dates[top_i]
    seg = e.loc[top_date:].iloc[1:]
    low_date = seg["Low"].idxmin(); low = float(seg["Low"].min())
    after = e.loc[low_date:]
    if len(after) > 1: reb_date = after["High"].iloc[1:].idxmax(); reb = float(after["High"].iloc[1:].max())
    else: reb_date = low_date; reb = float(e["Close"].loc[low_date])
    if reb < float(e["Close"].loc[low_date]): reb = float(e["Close"].loc[low_date]); reb_date = low_date
    ath = float(raw["High"].max()); ath_date = raw["High"].idxmax()
    if last[1] != "bottom?":
        reasons.append("대바닥이 이미 확정돼(저점 대비 %.0f배 상승) 하락 국면 가정이 맞지 않음" % UP_MULT)
    if float(e["High"].loc[top_date:].iloc[1:].max() if len(seg) else 0) > top_p:
        reasons.append("직전 대고점(%.2f)을 넘는 고가가 나옴" % top_p)
    if pd.Timestamp(ath_date) > top_date:
        reasons.append("직전 대고점 뒤에 사상 최고가 갱신(%.2f, %s)" % (ath, _d(ath_date)))
    if reb >= UP_MULT*low:
        reasons.append("최저가 대비 %.0f배 이상 반등(대바닥 확정 수준)" % UP_MULT)
    px = soxx_px()
    peak_close = float(px.loc[:top_date].iloc[-1])
    lc = px.loc[top_date:]
    low_close = float(lc.min()); low_close_date = lc.idxmin()
    edges = [EDGE_LOW_RATIO*low_close] + [r*peak_close for r in EDGE_PEAK_RATIOS]
    for k in range(1, len(edges)):           # 저점이 크게 깨지면 첫 경계가 둘째보다 낮아질 수 있다 → 그 구간은 빈 구간
        edges[k] = min(edges[k], edges[k-1])
    return dict(ticker=TICKER, asof=_d(raw.index[-1]), soxl_close=float(raw["Close"].iloc[-1]), soxx_close=soxx_close(),
                top=float(top_p), top_date=_d(top_date), low=low, low_date=_d(low_date), rebound_high=reb, rebound_date=_d(reb_date),
                ath=ath, ath_date=_d(ath_date), confirm_level=UP_MULT*low,
                soxx_peak_close=peak_close, soxx_low_close=low_close, soxx_low_close_date=_d(low_close_date), soxx_edges=[float(x) for x in edges],
                valid=not reasons, reasons=reasons)


def path():
    return os.path.join(S.OUT, f"cycle_state_{TICKER}.json")


def get():
    """기준일이 같은 저장본이 있으면 그것을, 없으면 새로 계산해 저장한다."""
    f = path()
    if os.path.exists(f):
        cs = json.load(open(f, encoding="utf-8"))
        if cs.get("asof") == str(S.ASOF.date()) and cs.get("data") == os.path.abspath(S.DATA):
            return cs
    cs = compute(); cs["data"] = os.path.abspath(S.DATA)
    json.dump(cs, open(f, "w"), ensure_ascii=False, indent=1)
    return cs


def note_sim(cs, st):
    """시뮬레이션이 쓴 저점(분기급 지그재그 상태 st)이 사이클 상태의 저점과 같은지 적는다. 다르면 '재계산 필요'."""
    ok = st.get("mode0") == 0 and abs(float(st["X_i"]) - cs["low"]) < 1e-6
    cs["sim_low"] = float(st["X_i"]) if st.get("mode0") == 0 else None
    if not ok:
        cs["valid"] = False
        msg = "시뮬레이션이 쓰는 저점(%s)이 자료의 고점 이후 최저가(%.2f)와 다름" % ("상승 파동" if st.get("mode0") != 0 else "%.2f" % st["X_i"], cs["low"])
        if msg not in cs["reasons"]: cs["reasons"].append(msg)
    json.dump(cs, open(path(), "w"), ensure_ascii=False, indent=1)
    return cs


def lbin(level, cs):
    """SOXX 가격 → 시나리오 구간 번호 (0: S1/N1 경계 이상 ... 5: 마지막 경계 미만)"""
    return int(np.searchsorted(-np.array(cs["soxx_edges"]), -level, side="left"))


def bin_labels(cs):
    e = [round(x) for x in cs["soxx_edges"]]
    return ["SOXX>=%d" % e[0]] + ["%d-%d" % (e[k], e[k-1]) for k in range(1, len(e))] + ["<%d" % e[-1]]


def month_end(ts, k):
    """ts가 속한 달에서 k달 뒤 달의 말일."""
    return (pd.Timestamp(ts) + pd.offsets.MonthEnd(0)) + pd.offsets.MonthEnd(k)


DATE_MONTHS = (2, 5, 8, 12, 18)                      # 시점 구간 경계: 기준일이 속한 달 + 2, 5, 8, 12, 18달의 말일 (12-04 기준 2027-02-28 … 2028-06-30)
def date_edges(asof=None):
    a = pd.Timestamp(S.ASOF if asof is None else asof)
    return [month_end(a, k) for k in DATE_MONTHS]


def date_labels(asof=None):
    a = pd.Timestamp(S.ASOF if asof is None else asof); E = date_edges(a)
    starts = [a.replace(day=1)] + [x + pd.Timedelta(days=1) for x in E]
    def lab(s, t):
        return "%d-%02d~%02d" % (s.year, s.month, t.month) if s.year == t.year else "%d-%02d~%d-%02d" % (s.year, s.month, t.year, t.month)
    return [lab(s, t) for s, t in zip(starts[:-1], E)] + ["%d-%02d 이후" % (starts[-1].year, starts[-1].month)]


if __name__ == "__main__":
    print(json.dumps(get(), ensure_ascii=False, indent=1))
