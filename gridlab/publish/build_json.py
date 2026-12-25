"""계산 결과(work/)를 휴대폰 화면용 JSON(site/data/)으로 정리한다.
화면은 이 파일들만 읽는다. 숫자를 새로 만들지 않고, 계산값을 표시 규칙에 맞게 옮기기만 한다."""
import json, os, glob
import numpy as np, pandas as pd
from .. import settings as S
from .close_health import backup_close, backup_seen, compare_close
from ..data.price_guard import empty_days
from .fmt import sig, pct_int, p100, xun, month, span, num, zone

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
        rows.append(dict(rank=i + 1, price=zone(c["zone_label"]), price_med=sig(c["p_med"]), price_lo=sig(c["p_lo"]), price_hi=sig(c["p_hi"]),
                         when=c["win_label"], when_detail=None if held or c.get("unconfirmed") else span_t(c), held=bool(held), unconfirmed=bool(c.get("unconfirmed")), prob=ps[i]))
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

def _sessions_since(t, day):
    """그날 뒤로 지난 거래일 수(가격 자료의 줄 수). 예전엔 휴장일도 세어 몇 일 많았다."""
    try:
        i = _raw(t).index
        return int(((i > pd.Timestamp(day)) & (i <= S.ASOF)).sum())
    except Exception:
        return int(np.busday_count(pd.Timestamp(day).date(), S.ASOF.date()))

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
    fam = fam if fam in ("SEMI", "NDX", "SPX") or fam is None else "SPX"     # 나라·업종 자체 검증 계열: 80% 구간 폭 조정은 S&P500 것을 그대로 빌림(바닥 확률만 자체 검증)
    it = (cal.get("intervals") or {}).get(fam, {}).get(kind)
    if not it: return [sig(d["0.1"]), sig(d["0.9"])], None
    lo, hi = it["levels"]
    return [sig(_qlev(d, lo)), sig(_qlev(d, hi))], dict(levels=[lo, hi], coverage_raw80=it["coverage_raw80"], n=it["n"])

FAM = {k: (None if v.get("calib", "none") == "none" else v["calib"].replace("borrow_", "")) for k, v in _TK.items()}

_CORE = None
def _core_cov():
    """바닥 핵심 범위의 순차 백테스트 적중(calibrate.core_ranges). 주간 보정 파일에 없으면 이번 실행에서 백테스트 캐시로 바로 잰다."""
    global _CORE
    if _CORE is None:
        c = (_j("calibration.json") or {}).get("core")
        if not c or "error" in c:
            try:
                from ..calib.calibrate import core_ranges
                c = core_ranges()
            except Exception as e:
                print(f"  core_ranges: {e!r}", flush=True); c = {}
        _CORE = c or {}
    return _CORE

def _core_pass(t, kind):
    """합격 기준(docs/range_narrow_plan.md): 표본 20건 이상, 실제 적중 48% 이상, 날짜 앞·뒤 절반 각 40% 이상, 2·3배 종목은 3배만 40% 이상.
    합격이면 적중 정보, 아니면 None(지금까지의 가운데 50%를 그대로 씀)."""
    fam = FAM.get(t)
    if fam is None: return None
    fam = fam if fam in ("SEMI", "NDX", "SPX") else "OWN"
    r = (_core_cov().get(fam) or {}).get(kind)
    if not r or r["n"] < 20 or r["cov"] < 48 or min(r["first"], r["second"]) < 40: return None
    if (_TK[t].get("L") or 1) >= 2 and (r.get("cov_L3") is None or r["cov_L3"] < 40): return None
    if fam == "OWN":                                         # 나라·업종: 묶음 합격에 더해 그 종목 자기 기록도 15건 이상, 48% 이상
        # (예전 50%와 견주는 조건은 뺌: 바닥 전체는 예전 50%가 74~85%로 지나치게 넓어 늘 '더 나쁨'으로 잡혀 좁힌 범위가 다 빠졌음, 2026-12-10)
        u = (r.get("by_ticker") or {}).get(t)
        if not u or u["n"] < 15 or u["cov"] < 48: return None
        return dict(hit=int(u["cov"]), n=int(u["n"]), fam=t)
    return dict(hit=int(r["cov"]), n=int(r["n"]), fam=fam)

def _bottom_p50(t, B, key_core, key_q, kind):
    """바닥 50% 칸: 합격한 핵심 범위(더 좁고 실제로 절반 넘게 맞은 범위)가 있으면 그것, 없으면 가운데 50%."""
    ok = _core_pass(t, kind)
    v = B.get(key_core)
    if ok and v and len(v) == 2 and v[0] > 0 and v[1] >= v[0]:
        return [sig(v[0]), sig(v[1])], ok
    return _q(B[key_q], "0.25", "0.75"), None
CALIB_KIND = {k: v.get("calib", "none") for k, v in _TK.items()}
GROUPS = {k: v.get("group", "") for k, v in _TK.items()}

def _ladder_cycles(t, out, from_peak_pct=None):
    tt = _csv("touch_tables.csv")
    if tt is not None:
        x = tt[tt["ticker"] == t]
        out["ladder"] = [dict(side="down" if "하락" in s else "up", level=sig(l), vs_now=round(v), p21=int(round(a)), p63=int(round(b)), p252=int(round(c)))
                         for s, l, v, a, b, c in zip(x["side"], x["level"], x["vs_now_pct"], x["21d"], x["63d"], x["252d"])]
    _cycle_rows(_cycles(t), out, from_peak_pct)

_CYC = {}
def _cycles(t):
    """분기급 과거 사이클 표(기초지수 지그재그 + ETF 고가·저가). 계산 단계는 이 표를 파일로 남기지 않으므로
    발행할 때 계산과 같은 함수(post.legs_for)로 만든다. 실패하면 None(화면은 '자료 없음')."""
    if t not in _CYC:
        try:
            from ..core import post as po
            f = os.path.join(S.OUT, f"cycles_{t}.csv")
            po.legs_for(t).to_csv(f, index=False)
            _CYC[t] = pd.read_csv(f)
        except Exception as e:
            print(f"  cycles {t}: {e!r}", flush=True); _CYC[t] = None
    return _CYC[t]

def _cycle_rows(cy, out, from_peak_pct=None, price=None):
    """화면용 과거 사이클 표(최근 8개)와, 지금 낙폭이 과거에 확정된 분기급 하락 몇 번보다 깊은지."""
    if cy is None or not len(cy): return
    c8 = cy.tail(8)
    out["cycles"] = [dict(peak_date=a, bottom_date=b, decline=round(c), bear_days=int(d), top_date=e if isinstance(e, str) else None,
                          mult=None if pd.isna(f) else sig(f), bull_days=None if pd.isna(g) else int(g), synthetic=bool(h), bottom_confirmed=bool(k),
                          top_confirmed=bool(m) if isinstance(e, str) else None)
                     for a, b, c, d, e, f, g, h, k, m in zip(c8["etf_prev_top_date"], c8["etf_bottom_date"], c8["etf_decline"], c8["etf_bear_days"],
                                                             c8["etf_top_date"], c8["etf_mult"], c8["etf_bull_days"], c8["synthetic"], c8["trough_confirmed"], c8["peak_confirmed"])]
    done = cy[cy["trough_confirmed"].astype(bool)].dropna(subset=["etf_decline"])     # 끝난(확정된) 하락만. 진행 중인 이번 하락은 비교 대상에서 뺀다
    last = cy.iloc[-1]
    if price is not None and from_peak_pct is not None and not bool(last["trough_confirmed"]) and pd.notna(last["etf_prev_top"]) and float(last["etf_prev_top"]) > 0 \
            and str(last["etf_prev_top_date"])[:10] != str(out["state"].get("peak_date"))[:10]:
        # 화면의 '고점'은 최근 2년 고점이라, 그 사이에 파동이 여러 번 있었으면 이번 하락 파동의 고점과 다르다.
        # 과거 하락(파동 하나씩)과 견줄 때는 이번 파동의 고점 기준으로 맞춘다.
        from_peak_pct = (price / float(last["etf_prev_top"]) - 1) * 100
        out["state"].update(leg_peak_date=str(last["etf_prev_top_date"])[:10], leg_from_peak_pct=int(round(from_peak_pct)))
    if price is not None and out["state"].get("forced") and bool(last["trough_confirmed"]) and isinstance(last["etf_top_date"], str) and not bool(last["peak_confirmed"]) \
            and pd.notna(last["etf_top"]) and float(last["etf_top"]) > 0 and str(last["etf_top_date"])[:10] != str(out["state"].get("peak_date"))[:10]:
        # 조정 중인데 화면의 '고점'(최근 2년 고점)이 이번 조정이 시작된 고점과 다른 경우(그 사이에 분기급 바닥이 확정됨, 예: EWY 최근 2년 고점 대비 -36%인데
        # 이번 조정은 -8%). '고점 대비 -36% 조정 중'으로 읽히지 않게 이번 조정의 고점을 따로 적고, 과거 하락과 견줄 때도 이 값으로 맞춘다(2026-12-14 점검).
        from_peak_pct = (price / float(last["etf_top"]) - 1) * 100
        out["state"].update(pull_peak=sig(float(last["etf_top"])), pull_peak_date=str(last["etf_top_date"])[:10], pull_from_peak_pct=int(round(from_peak_pct)))
    if len(done) >= 3 and from_peak_pct is not None:
        k = int((done["etf_decline"] >= from_peak_pct).sum())
        out["state"].update(decline_pctile=int(round(k / len(done) * 100)), decline_n=int(len(done)), decline_deeper_than=k)

def _history(t):
    """자기 가격을 기초로 쓰는 종목(self)의 모형 자료 길이. 15년이 안 되면 화면에 '자료 짧음'으로 알린다."""
    v = _TK[t]
    if v.get("U") == "RSSTU":                    # 상장 전을 실제 수익률을 합쳐 만든 종목
        sy = _j("synth_RSST.json") or {}
        if not sy.get("since"):                   # 합성에 필요한 자료가 없으면 자기 가격(3년)만 쓴 것
            try:
                e = _raw(t); yrs = (S.ASOF - e.index[0]).days / 365.25
                return dict(since=int(e.index[0].year), years=int(yrs), short=True)
            except Exception: return None
        yrs = (S.ASOF - pd.Timestamp(sy["since"])).days / 365.25
        return dict(since=int(sy["since"][:4]), years=int(yrs), short=bool(yrs < 15), synthetic=True, listed=sy.get("listed"),
                    parts="S&P500(SPY)와 추세추종 펀드 2개(AQMIX·ASFYX) 평균", lam=sy.get("lam"), overlap=sy.get("overlap"))
    from ..core.gridlib import pre_chain, pre_returns
    tr = lambda df: df["Adj Close"].pct_change() if "Adj Close" in df.columns else df["Close"].pct_change()
    def linked(own):
        """같은(비슷한) 지수를 따르는 긴 이력의 ETF로 연결한 종목: 겹치는 기간에 얼마나 같았나."""
        lk = v.get("link")
        if not lk: return {}
        try:
            return dict(link=lk, listed=str(own.index[0].date()), parts=v.get("pre_name", lk), overlap=_overlap(tr(own), tr(_raw(lk))))
        except Exception:
            return {}
    if not v.get("self"):
        if not v.get("link"): return None
        try: return linked(_raw(t)) or None
        except Exception: return None
    try:
        own = _raw(t); ch = pre_chain(v)
        e = own
        for c in ch:                              # 가장 옛 자료까지 이어진 길이
            try: z = _raw(c[0]); e = z if z.index[0] < e.index[0] else e
            except Exception: pass
        first = e.index[0]
        pi = (_j("pre_info.json") or {}).get(t) or []           # 실제로 이어 붙인 구간(gridlib이 적어 둠). 달러로 바꾼 지수는 환율 자료가 있는 날부터만 쓰인다
        if pi and any(x.get("fx") or x.get("overlap") for x in pi):
            first = min(pd.Timestamp(x["start"]) for x in pi)
        yrs = (S.ASOF - first).days / 365.25
        out = dict(since=int(first.year), years=int(yrs), short=bool(yrs < 15))
        def near():
            """가장 가까운(바로 앞) 이은 자료가 겹치는 기간에 실제와 얼마나 같았나."""
            c = ch[0]
            if c[3] or c[1] == "match":                          # 달러로 바꾼 현지 지수: 날짜가 어긋나므로 월간으로 잰 값
                return next((x.get("overlap") for x in pi if x.get("src") == c[0]), None)
            return _overlap(tr(own), pre_returns(_raw(c[0]), c[1], c[2]))
        if v.get("link"):
            out.update(linked(own))
        elif ch and (S.ASOF - own.index[0]).days / 365.25 < 15:          # 자기 자료가 짧아 대부분이 이어 붙인 자료인 종목
            out.update(synthetic=True, listed=str(own.index[0].date()), parts=v.get("pre_name", ch[0][0]), overlap=near())
        elif ch and v.get("pre_name"):                                   # 자기 자료도 길지만 그 앞을 다른 자료로 이은 종목: 조용한 한 줄로 알림
            out.update(link=ch[0][0], listed=str(own.index[0].date()), parts=v["pre_name"], overlap=near())
        return out
    except Exception:
        return None

def _overlap(a, b):
    """상장 뒤 실제(a)와 이어 붙인 자료(b)가 얼마나 같았나 (일간 수익률)."""
    o = pd.DataFrame({"a": a, "b": b}).dropna()
    if len(o) < 120: return None
    wk = (1 + o).resample("W-FRI").prod() - 1
    return dict(start=str(o.index[0].date()), n_days=int(len(o)), corr_w=round(float(wk["a"].corr(wk["b"])), 3),
                te_ann=round(float((o["a"] - o["b"]).std() * np.sqrt(252) * 100), 1),
                cum_actual=round(float(((1 + o["a"]).prod() - 1) * 100), 1), cum_synth=round(float(((1 + o["b"]).prod() - 1) * 100), 1),
                vol_actual=round(float(o["a"].std() * np.sqrt(252) * 100), 1), vol_synth=round(float(o["b"].std() * np.sqrt(252) * 100), 1))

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
        top=dict(rank=_rank(T["cells"], "top"), p80_price=[sig(T["price_q"]["0.1"]), sig(T["price_q"]["0.9"])], p50_price=_q(T["price_q"], "0.25", "0.75"),
                 p80_when=None if not T.get("newhigh_t_q") else span(T["newhigh_t_q"]["0.1"], T["newhigh_t_q"]["0.9"]),
                 median_price=sig(T["price_q"]["0.5"]), median_when=None),
        bottom=dict(rank=_rank(B["cells"], "bottom"), p80_price=[sig(B["all_price_q"]["0.1"]), sig(B["all_price_q"]["0.9"])], p50_price=_q(B["all_price_q"], "0.25", "0.75"),
                    p80_when=span(B["t_q"]["0.1"], B["t_q"]["0.9"]), median_price=sig(B["all_price_q"]["0.5"]), median_when=xun(B["t_q"]["0.5"])),
        fair=_fair(t), methods=dict(path_model=dict(note="상승 파동 상태는 경로모형만 사용(순차 검증 대상 아님)")), uncertain=True)
    _ladder_cycles(t, out)
    out["skill"] = q_skill(t)
    out["p_top_in"]["demoted"] = True               # 상승 중 고점 확률은 순차 검증을 거친 적이 없다 → 크게 보이지 않는다(2026-12-09)
    out["reasons"] = [f"기초지수가 직전 저점({st['U_trough_date']})에서 {round(st['U_rise'] * 100)}% 올라 오늘이 이번 상승의 최고 종가입니다.",
                      f"여기서 기초지수가 {abs(round(st['confirm_down_pct'] * 100))}% 떨어지면 지금 고점이 분기급 고점으로 확정됩니다.",
                      "이 상태(상승 중)의 확률은 과거 순차 검증을 거치지 않아 불확실성이 큽니다."]
    return out

def q_skill(t):
    """바닥 확률 구별력 검증(work/bottom_skill.json, 기준 docs/bottom_skill_plan.md)을 이 종목에 적용.
    1배·빌려 쓰는 종목 = 1배 묶음, 3배 = 3배 묶음, 2배 = 둘 다 통과해야 통과. 통과 못 하면 화면에서 확률을 내리고 과거 평균(base)을 보인다."""
    tb = ((_j(f"result_{t}.json") or {}).get("bottom") or {}).get("table")
    if tb and not tb.get("ref_only"):               # 신뢰도 높이기 3차: 이 종목 묶음이 '지금 위치의 과거 비율' 검증을 통과(docs/state_table_result.md)
        from ..calib import hold_now
        gv = (hold_now.verdict().get("groups") or {}).get(tb.get("group")) or {}
        return dict(status="table", passed=True, weak=False, table=True, S=gv.get("S"), better_pct=round((gv.get("S") or 0) * 100), n=gv.get("lows"), groups=[tb.get("group")],
                    base=None, borrow=False, n_family=tb.get("n_fam"), first=gv.get("first"), last=gv.get("last"), steady=([gv["day"][0], gv["day"][1], round(-gv["dS"] * 100, 1)] if gv.get("day") else None), mean_p=gv.get("mean_p"), mean_y=gv.get("mean_y"), bins=gv.get("bins"))
    kind = CALIB_KIND.get(t, "none")
    if kind == "none": return dict(status="none", passed=False, base=None)
    sk = _j("bottom_skill.json")
    if not sk or not sk.get("groups"): return dict(status="pending", passed=False, base=None)
    from ..core import config as cf
    from ..calib import bottom_skill as bsk
    lev = int(cf.LEVN.get(t, 1)); need = ["L3"] if lev >= 3 else (["L1", "L3"] if lev == 2 else ["L1"])
    grp = "COUNTRY" if FAM[t] in bsk.COUNTRY else "SECTOR" if FAM[t] in bsk.SECTOR else None     # 나라·업종: 자기 자료 묶음(docs/country_bottom_plan.md)
    gs = [sk["groups"].get(grp)] if grp else [sk["groups"].get(g) for g in need]
    if grp: need = ["L1"]
    if any(g is None for g in gs): return dict(status="pending", passed=False, base=None)
    fr = [f for f in sk.get("families", []) if f["fam"] == FAM[t] and f["lev"] in need]
    passed = all(g["passed"] for g in gs); Sm = min(g["S"] for g in gs)
    pairs = [g.get("pairs") for g in gs if g.get("pairs") is not None]
    dem = (not passed) and any(g.get("demoted") for g in gs) and all(g["passed"] or g.get("demoted") for g in gs)   # 외부 검토 2차 1번: 기준은 넘었지만 참고만
    return dict(status="demoted" if dem else "passed" if passed else "failed", passed=passed, weak=bool(passed and Sm < 0.10), S=round(Sm, 3),
                better_pct=round(Sm * 100), pairs=min(pairs) if pairs else None, n=min(g["n"] for g in gs), groups=[grp] if grp else need,
                note=next((g.get("note") for g in gs if g.get("note")), None),
                base=round(sum(f["real"] for f in fr) / len(fr)) if fr else None, n_family=min(f["n"] for f in fr) if fr else None,
                borrow=kind.startswith("borrow"))

_FAMK = {"SEMI": "반도체", "NDX": "나스닥100", "SPX": "S&P500"}
_REPNAME = {"T2": "다른 나라 지수 13개를 3배로 만든 가격", "T3": "다른 나라 지수 13개를 2배로 만든 가격", "T7": "주식이 아닌 다른 자산 6개(달러·구리·원유·환율)"}
def _table_scorecard(t, sk):
    """신뢰도 높이기 3차(docs/state_table_result.md): '지금 위치의 과거 비율' 검증을 통과한 묶음의 성적표."""
    g = (sk.get("groups") or [None])[0]; rep = _REPNAME.get(g, "앱에 쓰지 않는 다른 나라 지수 13개")
    text = ("과거에 지금과 같은 위치(저점에서 확정선까지 올라온 정도)에 있었던 날들 가운데, 그 저점이 끝내 지켜진 비율을 그대로 센 숫자입니다. "
            f"이 종목 자신의 과거를 쓰고(지금과 같은 상태였던 저점 {sk.get('n_family'):,}번), 표본이 적은 칸은 비슷한 종목을 모은 값 쪽으로 당깁니다. "
            f"{sk.get('first')}년부터 그때그때 알 수 있던 자료만으로 냈을 때, 늘 평균 하나만 말하는 것보다 약 {sk.get('better_pct')}% 더 잘 맞았습니다"
            f"(묶음 전체 저점 {sk.get('n'):,}번). 평균 {round(sk.get('mean_p'))}%로 냈고 실제로 지켜진 비율은 {round(sk.get('mean_y'))}%였습니다. "
            + ("하루 등락에 덜 흔들리도록 오늘 값과 어제까지의 값을 반씩 섞고, 새 저점을 찍으면 그날부터 새로 셉니다. 이렇게 하면 하루에 바뀌는 폭이 평균 {}%p에서 {}%p로 줄고, 맞는 정도는 섞지 않을 때보다 조금({}%p) 낮아집니다. ".format(*sk["steady"]) if sk.get("steady") else "") +
            f"{rep}에 같은 방법을 처음부터 다시 해 봐도 같은 결과였습니다. "
            "다만 이 숫자는 저점에서 얼마나 올라왔는지만 보고 낸 것이라, 바닥을 미리 알려 주는 숫자는 아닙니다. 새 저점을 찍으면 다시 낮아집니다.")
    return dict(kind="own", family=NAMES.get(t, t), grade="통과", skill=sk, n=sk.get("n"), period=[str(sk.get("first")), str(sk.get("last"))], table=True,
                hold_pred=round(sk.get("mean_p")), hold_real=round(sk.get("mean_y")), title="이 종목 자료로 센 과거 비율 · 그때그때 낸 값과 실제를 견줘 검증", text=text,
                calib=[dict(label=("30% 미만으로 낸 날" if b["lo"] == 0 else "60% 이상으로 낸 날" if b["hi"] >= 100 else f"{b['lo']}~{b['hi']}%로 낸 날"), pred=b["p"], real=b["y"], n=b["lows"])
                       for b in (sk.get("bins") or [])])

def scorecard(t):
    """과거 검증 성적표: 같은 계산을 과거 시점마다 돌려 실제 결과와 비교한 값(backtest_summary.csv)을 옮긴다."""
    sk0 = q_skill(t)
    if sk0.get("status") == "table": return _table_scorecard(t, sk0)
    kind = CALIB_KIND.get(t, "none")
    if kind == "none":
        return dict(kind="none", title="자체 과거 검증 없음",
                    text="비슷하게 움직이는 지수의 긴 과거 기록이 없어 확률을 검증할 수 없습니다. 그래서 확률은 맨 위에 크게 두지 않고 참고로만 흐리게 보여 줍니다.")
    fam = kind.replace("borrow_", ""); bs = _csv("backtest_summary.csv")
    if fam not in ("SEMI", "NDX", "SPX"):          # 나라·업종 자체 검증(docs/country_bottom_plan.md): bottom_skill.json의 그 종목 줄로 성적표
        sk = q_skill(t); fr = [f for f in ((_j("bottom_skill.json") or {}).get("families") or []) if f["fam"] == fam]
        if not fr or sk["status"] == "pending": return dict(kind="pending", title="검증 결과 준비 중", text="이 종목 자료로 한 과거 검증이 아직 끝나지 않았습니다.", skill=sk)
        f = fr[0]; grade = {"passed": "겨우 통과" if sk.get("weak") else "통과", "failed": "미통과", "demoted": "참고만"}.get(sk["status"], "준비 중")
        grp = "나라" if sk["groups"] == ["COUNTRY"] else "업종"
        lead = (f"이 종목 자신의 긴 자료로 과거 비슷한 하락 {f['n']}번을 시험했습니다({f['first'][:4]}~{f['last'][:4]}). "
                + (f"{grp}별 묶음 전체({sk['n']}번)로 보면 이 확률은 늘 과거 평균만 말하는 것보다 약 {sk['better_pct']}% 더 잘 맞았습니다"
                   f"(가려낸 비율 {sk['pairs']}%). " + ("차이가 작아 크게 믿을 숫자는 아닙니다. " if sk.get("weak") else "")
                   if sk["passed"] else
                   f"{grp}별 묶음 전체({sk['n']}번)로 보면 이 확률이 과거 평균보다 조금 나았지만, 여러 번 시험 걸러 내기나 다른 자료 재확인을 넘지 못해 우연일 수 있는 수준이라 "
                   f"큰 숫자 대신 이 종목의 과거 평균({round(f['real'])}%)을 보여 줍니다. "
                   if sk["status"] == "demoted" else
                   f"{grp}별 묶음 전체({sk['n']}번)로 보면 이 확률은 늘 과거 평균만 말하는 것보다 낫지 않았습니다"
                   + (f"({sk['note']})" if sk.get("note") else f"(가려낸 비율 {sk['pairs']}%)") + f". 그래서 큰 숫자 대신 이 종목의 과거 평균({round(f['real'])}%)을 보여 줍니다. "))
        return dict(kind="own", family=NAMES.get(t, t), grade=grade, skill=sk, n=f["n"], period=[f["first"][:4], f["last"][:4]],
                    hold_pred=round(f["mean_model"]), hold_real=round(f["real"]), title=f"이 종목 자료로 과거 {f['n']}번의 하락 파동을 검증",
                    text=lead + f"평균으로는 {round(f['mean_model'])}%로 냈고 실제로 바닥이었던 비율은 {round(f['real'])}%였습니다. 80% 가격 구간의 폭 조정은 S&P500 검증 것을 빌려 씁니다.")
    if bs is None: return dict(kind="pending", title="검증 결과 준비 중", text="주간 과거 검증이 아직 끝나지 않았습니다.")
    from ..core import config as cf
    lev = int(cf.LEVN.get(t, 1)); x = bs[bs["underlying"] == fam]
    rows = x[x["leverage"] == ("L3" if lev >= 3 else "L1")] if lev != 2 else x[x["leverage"].isin(["L3", "L1"])]
    if rows.empty: return dict(kind="pending", title="검증 결과 준비 중", text="이 계열의 과거 검증 표본이 없습니다.")
    m = rows.select_dtypes("number").mean()
    def g(k): return None if k not in m or pd.isna(m[k]) else int(round(float(m[k])))
    hp, hr, cv = g("hold_pred"), g("hold_real"), g("cov80_bottom_price")
    gap = None if hp is None or hr is None else abs(hp - hr)
    sk = q_skill(t)                                  # 2026-12-09: 평균만 맞는 것은 '좋음'이 아님. 구별력 검증으로 등급을 정한다
    grade = {"passed": "겨우 통과" if sk.get("weak") else "통과", "failed": "미통과", "demoted": "참고만"}.get(sk["status"], "준비 중")
    widened = bool(((_j("calibration.json") or {}).get("intervals") or {}).get(fam, {}).get("bottom_price"))
    own = not kind.startswith("borrow")
    out = dict(kind="own" if own else "borrow", family=_FAMK.get(fam, fam), grade=grade, skill=sk, n=int(rows["n_instances"].max()),
               period=[str(rows["first"].min())[:4], str(rows["last"].max())[:4]],
               hold_pred=hp, hold_real=hr, bottom_rank1=[g("bottom_rank1_hit"), g("bottom_rank1_pred")], bottom_top3=[g("bottom_top3_hit"), g("bottom_top3_pred")],
               top_top3=[g("top_top3_hit"), g("top_top3_pred")], cov80_bottom=cv, cov80_top=g("cov80_top_price_mix"), cov80_1y=g("cov80_price_1y"), widened=widened,
               note=None if lev != 2 else "2배 종목은 1배·3배 검증값의 평균입니다.")
    out["title"] = (f"과거 {out['n']}번의 하락 파동으로 검증" if own else f"{out['family']} 과거 검증값을 빌려 씀 ({out['n']}번)")
    if sk["status"] == "passed":
        lead = (f"여러 지수를 모은 과거 비슷한 하락 {sk['n']}번으로 시험했을 때, 이 확률은 늘 과거 평균만 말하는 것보다 약 {sk['better_pct']}% 더 잘 맞았습니다. "
                f"바닥이었던 때와 아니었던 때를 가려낸 비율은 {sk['pairs']}%입니다(동전 던지기는 50%). "
                + ("기준은 넘었지만 차이가 작아, 크게 믿을 숫자는 아닙니다. " if sk.get("weak") else ""))
    elif sk["status"] == "demoted":
        lead = (f"여러 지수를 모은 과거 비슷한 하락 {sk['n']}번으로 시험했을 때 이 확률은 과거 평균보다 조금 나았지만(가려낸 비율 {sk['pairs']}%), 여러 번 시험 걸러 내기나 "
                "다른 자료 재확인을 넘지 못해 우연일 수 있는 수준이었습니다. 그래서 큰 숫자 대신 과거 평균"
                + (f"({sk['base']}%)" if sk.get("base") is not None else "") + "을 보여 주고, 계산값은 참고만 하세요. ")
    elif sk["status"] == "failed":
        lead = (f"여러 지수를 모은 과거 비슷한 하락 {sk['n']}번으로 시험했을 때, 이 확률은 늘 과거 평균만 말하는 것보다 낫지 않았습니다"
                f"(가려낸 비율 {sk['pairs']}%, 동전 던지기는 50%). 그래서 큰 숫자 대신 과거 평균"
                + (f"({sk['base']}%)" if sk.get("base") is not None else "") + "을 보여 줍니다. ")
    else:
        lead = "구별력 검증 결과를 준비하는 중입니다. 그동안 확률은 참고만 하세요. "
    out["text"] = (lead + (f"평균으로는 {hp}%로 냈고 실제로 바닥이었던 비율은 {hr}%였습니다. ")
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
    b50 = _bottom_p50(t, B, "core_price", "all_price_q", "bottom"); n50 = _bottom_p50(t, B, "newlow_core_price", "newlow_price_q", "newlow")
    out = dict(
        theta=r["theta"],
        phase="down", validation={"none": "none"}.get(CALIB_KIND[t], "borrow" if CALIB_KIND[t].startswith("borrow") else "own"),
        state=dict(direction=("고점 대비 조정 중 (분기급 하락은 아직 미확정)" if r.get("forced") else "하락 파동 진행 중 (바닥 미확정)"), forced=bool(r.get("forced")), peak=sig(peak), peak_date=peak_date, from_peak_pct=round((price / peak - 1) * 100),
                   prior_low=sig(st["prior_low"]), prior_low_date=st["prior_low_date"], rebound_pct=round((price / st["prior_low"] - 1) * 100),
                   rebound_high=sig(st["rebound_high"]), rebound_high_date=st["rebound_high_date"],
                   days_from_peak=_sessions_since(t, peak_date),
                   underlying_depth_pct=round(st["U_depth"] * 100), confirm_up_pct=round(st["confirm_U_pct"] * 100)),
        p_bottom_in=dict(value=p100(B["p_hold"]), path_model=p100(B["p_hold_M1"]), history=p100(B["p_hold_emp"]) if B["p_hold_emp"] is not None else None,
                         close_basis=p100(B["p_hold_close_M1"]), before_calib=p100(B.get("p_hold_ref_method", B["p_hold"])), calib_method=B.get("calib_method")),
        bottom=dict(rank=_rank(B["cells"], "bottom"),
                    p80_price=_cal_interval(B["all_price_q"], fam, "bottom_price")[0], p80_calib=_cal_interval(B["all_price_q"], fam, "bottom_price")[1], newlow_p80_price=_q(B["newlow_price_q"]),
                    p50_price=b50[0], p50_hit=b50[1], newlow_p50_price=n50[0], newlow_p50_hit=n50[1],
                    newlow_p80_when=span(B["newlow_t_q"]["0.1"], B["newlow_t_q"]["0.9"]), newlow_median_when=xun(B["newlow_t_q"]["0.5"]),
                    confirm_p80_when=span(B["conf_t_q"]["0.1"], B["conf_t_q"]["0.9"])),
        top=dict(rank=_rank(T["cells"], "top"), p80_price=_cal_interval(T["price_q"], fam, "top_price_mix" if T["w_M4"] > 0 else "top_price_M1")[0],
                 p80_calib=_cal_interval(T["price_q"], fam, "top_price_mix" if T["w_M4"] > 0 else "top_price_M1")[1], p80_when=span(T["t_q"]["0.1"], T["t_q"]["0.9"]),
                 median_price=sig(T["price_q"]["0.5"]), median_when=xun(T["t_q"]["0.5"]), p_above_prior_top=p100(T["p_above_prior_top"]),
                 prior_top=sig(peak), p_below_now=p100(T["p_below_now"]), p50_price=_q(T["price_q"], "0.25", "0.75")),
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
    _cycle_rows(_cycles(t), out, out["state"]["from_peak_pct"], None if _TK[t].get("tr_basis") else price)
    sk = out["skill"] = q_skill(t)
    tb = B.get("table"); dct = B.get("down_confirm_table")
    if tb:                                           # 지금 위치의 과거 비율(표). used=False면 참고만(깊은 조정의 낮은 위치, 계획서 7절)
        out["p_bottom_in"]["table"] = dict(value=p100(tb["day"] if tb["ref_only"] and tb.get("steady") else tb["p"]), x_pct=round(tb["x"] * 100), depth_pct=round(tb["dep"] * 100), forced=tb["state"] != "C", n_fam=tb["n_fam"], n_pool=tb["n_pool"],
                                           base=p100(tb["const"]), day=p100(tb["day"]) if tb.get("steady") else None, used=not tb["ref_only"], capped=bool(tb["raw"] > tb["p"] + 1e-9), split=bool(tb.get("split")))
        if not tb["ref_only"]: out["validation"] = "own"
    if dct and r.get("forced"): out["state"]["down_confirm_p"] = p100(dct["p"])
    if not sk["passed"]:                             # 구별력 검증 미통과·검증 없음 → 큰 숫자 대신 과거 평균(docs/bottom_skill_plan.md)
        out["p_bottom_in"].update(demoted=True, base=sk.get("base"))
    if tb and tb["ref_only"]:                        # 깊은 조정의 새 저점 근처(나누지 않은 표를 쓰는 묶음): 표 값도, 예전 '과거 평균'도 큰 숫자로 쓰지 않는다.
        out["p_bottom_in"].update(demoted=True, base=None, near_low=True)      # 과거 평균은 저점에서 처음 반등한 때를 센 값이라 새 저점 근처에는 맞지 않는다(예: XLE 58%, 같은 위치 과거 비율 21%)
    out["reasons"] = reasons_q(out)
    return out

def reasons_q(q):
    s = q["state"]; p = q["p_bottom_in"]; R = []
    rb = ("+" if s["rebound_pct"] > 0 else "") + f"{s['rebound_pct']}%"      # 0이면 '+0%'가 아니라 '0%'
    if s.get("pull_from_peak_pct") is not None:
        R.append(f"이번 조정의 고점({s['pull_peak_date']}) 대비 {s['pull_from_peak_pct']}%, 조정 저점({s['prior_low_date']}) 대비 {rb}. 최근 2년 고점({s['peak_date']}) 대비로는 {s['from_peak_pct']}%입니다.")
    else:
        R.append(f"고점({s['peak_date']}) 대비 {s['from_peak_pct']}%, 직전 저점({s['prior_low_date']}) 대비 {rb}.")
    R.append(f"기초지수가 지금보다 {s['confirm_up_pct']}% 더 오르면 이번 저점이 분기급 바닥으로 확정됩니다.")
    m = p.get("calib_method"); tb = p.get("table") or {}
    if p.get("near_low"):
        R.append(f"고점에서 깊이 내려온 조정에서 새 저점 근처입니다(조정 저점에서 전고점까지 {tb['x_pct']}% 되돌아옴). 이 위치는 과거 검증에서 숫자가 실제와 10%p 넘게 어긋난 칸이 있어 큰 숫자를 싣지 않습니다. "
                 f"같은 위치의 과거 비율은 {tb['value']}%, 경로 계산값은 {p['value']}%로 둘 다 낮고, 과거에 이런 위치에서 저점이 그대로 지켜진 경우는 적었습니다(대략 10번에 1~3번).")
    elif tb.get("used"):
        where = (f"조정 저점에서 전고점까지 {tb['x_pct']}% 되돌아온 상태" + (", 조정 깊이도 비슷한 경우" if tb.get("split") else "")) if tb.get("forced") else f"저점에서 확정선까지 {tb['x_pct']}% 올라온 상태"
        R.append(f"바닥 확률 {p['value']}%: 과거에 지금과 같은 위치({where})였던 날들 가운데 그 저점이 끝내 지켜진 비율입니다. "
                 f"지금과 같은 상태였던 이 종목의 과거 저점 {tb['n_fam']:,}번을 쓰고, 표본이 적은 칸은 비슷한 종목 모음으로 보탰습니다. "
                 + (f"하루 등락에 덜 흔들리도록 오늘 값과 어제까지의 값을 반씩 섞고, 새 저점을 찍으면 그날부터 새로 셉니다(오늘 가격만 보면 {tb['day']}%). " if tb.get("day") is not None else "") + f"경로 시뮬레이션 값은 {p['path_model']}%입니다.")
    elif p.get("demoted"):
        R.append((f"과거 비슷한 하락에서 저점이 지켜진 비율은 {p['base']}%입니다. " if p.get("base") is not None else "")
                 + f"지금 상황에 맞춘 계산값 {p['value']}%는 과거에 늘 평균만 말하는 것보다 낫지 않아(또는 검증할 과거가 없어) 참고만 하세요.")
    elif m:
        R.append(f"바닥 확률 {p['value']}%: 순차 백테스트에서 가장 잘 맞은 방식({m})으로 계산(경로 시뮬레이션 {p['path_model']}%, 보정 전 {p['before_calib']}%).")
    elif p["history"] is not None:
        R.append(f"바닥 확률 {p['value']}% = 경로 시뮬레이션 {p['path_model']}%와 과거 같은 반등 국면의 실제 빈도 {p['history']}%의 평균.")
    else:
        R.append(f"바닥 확률 {p['value']}%는 경로 시뮬레이션 값입니다.")
    if s.get("down_confirm_p") is not None:
        R.append(f"과거에 고점에서 이만큼 내려온 조정 가운데 분기급 하락(고점 대비 -{round(q['theta'] * 100, 1):g}%)으로 이어진 비율은 {s['down_confirm_p']}%입니다.")
    if q.get("fair"):
        f = q["fair"]; gp = ("%+d" % f['gap_pct']) if f['gap_pct'] else "0"; R.append(f"적정가 중간값 {num(f['mid'])} 대비 현재가 괴리 {gp}% (방법별 범위 {f['spread_ratio']}배 차이{' → 불확실성 큼' if q['uncertain'] else ''}).")
    t = q["top"]; R.append(f"다음 분기급 고점 50% 구간 {num(t['p50_price'][0])}~{num(t['p50_price'][1])}, 시점(80% 구간) {t['p80_when']}.")
    return R

def big_generic(g):
    """big_generic.py 결과(SOXL 외 8종목) → 화면용. phase 0 = 하락 중(대바닥 대기), 1 = 상승 중(대고점 대기)."""
    ph = g["phase"]; st = g["state"]
    def by_date(rows): return [dict(date=x["date"], p=int(round(x["p"]))) for x in rows]
    bottom = dict(rank=_rank(g["bottom_cells"], "bottom"), p80_price=[sig(g["bottom_q"]["10"]), sig(g["bottom_q"]["90"])], p50_price=_q(g["bottom_q"], "25", "75"),
                  p80_when=span(g["bottom_date_q"]["10"], g["bottom_date_q"]["90"]), median_price=sig(g["bottom_q"]["50"]), median_when=xun(g["bottom_date_q"]["50"]))
    top = dict(rank=_rank(g["top_cells"], "top"), p80_price=[sig(g["top_q"]["10"]), sig(g["top_q"]["90"])], p50_price=_q(g["top_q"], "25", "75"),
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

_BIGCYC = {}
def _big_cycles(t):
    """8방법 통합판 종목(SOXL)의 대단위급 과거 사이클 표. 대단위급 다리 표(big_legs)를 일반판(big_generic)과 같은 모양으로 옮긴다."""
    if t not in _BIGCYC: _BIGCYC[t] = _big_cycles_calc(t)
    return _BIGCYC[t]

def _big_cycles_calc(t):
    legs = _csv(f"big_legs_{t}.csv")
    if legs is None or len(legs) < 2: return None
    try:
        from ..core import cycles as cyc, config as cf
        e = cyc.extended_etf(t, cf.CFG[t]["U"], cf.LEVN.get(t, 1), tr_basis=cf.CFG[t].get("tr_basis", False))
        pos = lambda d: int(e.index.searchsorted(pd.Timestamp(d)))
        L = legs.to_dict("records"); rows = []
        for a, b in zip(L[:-1], L[1:]):
            ok = bool(b["confirmed"])
            rows.append(dict(peak_date=a["top_date"], bottom_date=b["bottom_date"], decline=round((b["bottom"] / a["top"] - 1) * 100, 1), bear_days=pos(b["bottom_date"]) - pos(a["top_date"]),
                             top_date=b["top_date"] if ok else None, mult=round(float(b["mult"]), 2) if ok else None, bull_days=int(b["days"]) if ok else None,
                             bottom_confirmed=True, synthetic=bool(e["synthetic"].iloc[min(pos(b["bottom_date"]), len(e) - 1)])))
        last = L[-1]
        if bool(last["confirmed"]):          # 마지막 대고점이 확정됐다 = 지금은 하락 중. 그 뒤 최저가까지를 '미확정' 줄로 붙인다
            seg = e.loc[pd.Timestamp(last["top_date"]):].iloc[1:]
            if len(seg):
                i = int(seg["Low"].values.argmin())
                rows.append(dict(peak_date=last["top_date"], bottom_date=str(seg.index[i].date()), decline=round((float(seg["Low"].iloc[i]) / last["top"] - 1) * 100, 1), bear_days=i + 1,
                                 top_date=None, mult=None, bull_days=None, bottom_confirmed=False, synthetic=False))
        return rows[-10:]
    except Exception as ex:
        print(f"  big cycles {t}: {ex!r}", flush=True); return None

_SUBNAME = {"H": "H 지금 저점이 대바닥 (S1 안)", "N1": "N1 저점을 조금 깨고 바닥 (S1 안)", "N2": "N2 통상 약세장, 덜 깊은 쪽 (S2 안)",
            "N3": "N3 통상 약세장, 더 깊은 쪽 (S2 안)", "N4": "N4 깊은 침체, 덜 깊은 쪽 (S3 안)", "N5": "N5 깊은 침체, 더 깊은 쪽 (S3 안)"}

def _big_rule(t, out, g):
    """외부 검토 2차 6번(docs/big_rule_plan.md·big_rule_result.md): SOXL 대단위급 판단값이 여러 지수 3배 합성 검증을 통과하지 못하면
    (가) '대바닥 확률' 큰 숫자 = 같은 상태(대약세장 안 첫 1.5배 반등 뒤) 과거 사건의 유지 비율, 지금 계산값은 작게 참고만,
    (나) 다음 대고점 곁에 모은 상승 다리의 배수·기간 한 줄. 숫자는 docs/big_rule_result.json에 고정(매일 다시 시험하지 않음)."""
    if t != "SOXL": return
    try: r = json.load(open(os.path.join(S.ROOT, "docs", "big_rule_result.json"), encoding="utf-8"))
    except Exception: return
    ga, na = r.get("ga") or {}, r.get("na") or {}
    if ga and not ga.get("passed") and (g.get("cycle_state") or {}).get("phase", "down") != "up":
        out["p_bottom_in"].update(demoted=True, base=int(round(ga["pooled_hold_rate"])), base_n=ga["n"],
                                  base_label="여러 지수 3배 합성에서 같은 상태 뒤 저점이 대바닥으로 남은 비율",
                                  base_note=f"여러 지수의 3배 합성 가격으로 같은 상태(대약세장 안에서 저점 대비 처음 1.5배 반등)였던 {ga['n']}번 중 그 저점이 대바닥으로 남은 비율입니다. "
                                            "지금 상황에 맞춘 계산값은 이 비율보다 나은지 검증되지 않아 참고만 합니다.")
    pl = na.get("pooled") or {}
    if na and not na.get("passed") and pl:
        out["top"]["pooled_note"] = (f"참고: 여러 지수를 3배로 만든 과거 대바닥 {pl['n']}번에서 다음 대고점은 보통 바닥값의 {pl['mult_med']:g}배(절반은 {pl['mult_q25']:g}~{pl['mult_q75']:g}배), "
                                     f"{round(pl['months_med'])}개월({round(pl['months_q25'])}~{round(pl['months_q75'])}개월) 뒤였습니다. 위 가격·시점 범위는 반도체 과거 7번으로 만든 판단값이라 참고만 하세요.")

def _big_table(t, b):
    """신뢰도 높이기 3차 T9·T10: 대단위급 '이미 생겼을 확률'의 큰 숫자를 같은 위치의 과거 비율로. 상태(방향·극점 날짜)가 화면 계산과 같을 때만.
    계산값(value)은 그대로 두고(후보 표·시나리오와 맞물려 있음) 큰 숫자 자리(base)에 과거 비율을 넣는다."""
    if not b or b.get("recompute_needed"): return
    try:
        from ..calib import hold_now
        bn = hold_now.big_now(t); V = hold_now.verdict()
    except Exception: bn = None
    if not bn: return
    if b.get("generic"): ph = b.get("phase"); ext = (b.get("extreme") or {}).get("date")
    else: ph = "down"; ext = (b.get("cycle") or {}).get("low_date")
    down = ph == "down"; pin = b.get("p_bottom_in" if down else "p_top_in")
    if not isinstance(pin, dict) or bn["phase"] != ph or bn["ext_date"] != ext: return
    gv = V.get("big_bottom" if down else "big_top") or {}; sp = round(bn["s"] * 100)
    pin.update(demoted=True, base=int(round(bn["p"] * 100)), base_n=bn["n_pool"], table=dict(s_pct=sp, n_fam=bn["n_fam"], n_pool=bn["n_pool"], used=True),
               base_label=("과거 같은 위치에서 그 저점이 대바닥으로 남은 비율" if down else "과거 같은 위치에서 그 고점이 대고점으로 남은 비율"),
               base_note=(f"대단위급 {'저점에서 대바닥 확정선까지' if down else '고점에서 대고점 확정선까지'} {sp}% 온 상태였던 과거의 날들을 모아, "
                          f"그 {'저점' if down else '고점'}이 끝내 {'대바닥' if down else '대고점'}으로 남은 비율을 센 숫자입니다(이 종목의 과거 {'저점' if down else '고점'} 후보 {bn['n_fam']:,}번, 25종목 모음 {bn['n_pool']:,}번). "
                          f"그때그때 알 수 있던 자료만으로 냈을 때 평균 하나만 말하는 것보다 약 {round((gv.get('S') or 0) * 100)}% 더 잘 맞았습니다. "
                          "대사이클은 횟수가 적어 10%p쯤 어긋날 수 있고, 얼마나 왔는지만 보고 낸 숫자라 앞일을 미리 알려 주지는 않습니다."))

def _bigp(b, key):
    """목록용 대단위급 숫자: 과거 비율(표)을 쓰는 종목은 그 값, 아니면 계산값."""
    pin = (b or {}).get(key)
    if not isinstance(pin, dict): return None
    return pin.get("base") if pin.get("table") and pin.get("base") is not None else pin.get("value")

def big(t, tag=""):
    g = _j(f"integrated_{t}{tag}.json")
    if g is None: return None
    if g.get("generic"): return big_generic(g) if not tag else None
    cs = g.get("cycle_state") or {}
    if cs and not cs.get("valid", True):           # 하락 국면 가정이 깨졌거나 시뮬레이션 저점이 자료와 다름 → 틀린 숫자 대신 '재계산 필요'
        return dict(recompute_needed=True, reasons=cs.get("reasons", []), asof=cs.get("asof"))
    hold = g["p_hold"] / 100.0
    # 시나리오 10줄 중 S1~S4가 합 100이고, H·N1~N5는 그 세부(S1=H+N1, S2=N2+N3, S3=N4+N5)다.
    # 합 100 맞추기는 S1~S4에만 하고, 세부는 원래 값을 반올림만 한다(두 번 나눈 100을 한꺼번에 맞추면 전부 줄어든다).
    sc = [x for x in g["scenarios"] if x["scenario"][:2] in ("S1", "S2", "S3", "S4")]
    sub = [x for x in g["scenarios"] if x["scenario"][:2] not in ("S1", "S2", "S3", "S4")]
    ps = pct_int([x["prob"] for x in sc])
    out = dict(
        small_sample=True,
        p_bottom_in=dict(value=int(round(g["p_hold"]))),
        bottom=dict(rank=_rank(g["bottom_cells_coarse"], "bottom"), p80_price=[sig(g["bottom_all_q"]["10"]), sig(g["bottom_all_q"]["90"])], p50_price=_q(g["bottom_all_q"], "25", "75"),
                    by_date=[dict(date=x["date"], p=int(round(x["p"]))) for x in g["bottom_by_date"]]),
        top=dict(rank=_rank(g["top_cells_coarse"], "top"), p80_price=[sig(g["top_all_q"]["10"]), sig(g["top_all_q"]["90"])], p50_price=_q(g["top_all_q"], "25", "75"),
                 p80_when=span(g["top_date_q"]["10"], g["top_date_q"]["90"]), median_price=sig(g["top_all_q"]["50"]), median_when=xun(g["top_date_q"]["50"]),
                 p_ge_prior=int(round(g["p_top_ge302"])), p_below_now=int(round(g["p_top_lt_now"]))),
        scenarios=[dict(name=x["scenario"], prob=ps[i], bottom_med=sig(x["bot_q50"]), bottom_when=xun(x["bot_date_q50"]),
                        top_med=sig(x["top_q50"]), top_when=xun(x["top_date_q50"])) for i, x in enumerate(sc)],
        sub_scenarios=[dict(name=_SUBNAME.get(x["scenario"].split()[0], x["scenario"]), prob=int(round(x["prob"])), bottom_med=sig(x["bot_q50"]), bottom_when=xun(x["bot_date_q50"]),
                            top_med=sig(x["top_q50"]), top_when=xun(x["top_date_q50"])) for x in sub],
        methods=g["method_votes"],
        confirm=[dict(level=sig(x["level"]), p_reach=int(round(x["p_reach"])), p_hold_if_reached=int(round(x["p_hold_given"]))) for x in g["trigger_up"] if x["p_reach"] < 99.95],
        confirm_now=next((sig(x["level"]) for x in g["trigger_up"] if x["p_reach"] >= 99.95), None),   # 이미 닿은 가격(지금까지의 반등 고가): 표에서 빼고 한 줄로
        touch_down=[dict(level=sig(x["level"]), p=int(round(x["p_le"]))) for x in g["touch_bottom"]],
        assumptions=dict(F=g["F"], p_rec=g["p_rec"], hold_share_of_top_bin=g["hold_share_of_top_bin"], preset="2026-12 판단값"),
    )
    _big_rule(t, out, g)
    if cs:
        out["cycle"] = dict(asof=cs["asof"], low=sig(cs["low"]), low_date=cs["low_date"], top=sig(cs["top"]), top_date=cs["top_date"],
                            rebound_high=sig(cs["rebound_high"]), rebound_date=cs["rebound_date"], confirm_level=sig(cs["confirm_level"]), valid=True)
    sens = _csv(f"sensitivity_bigframe_{t}.csv")
    if sens is not None:
        out["sensitivity"] = [dict(variant=v, p_hold=int(round(h)), top_med=sig(m)) for v, h, m in zip(sens["variant"], sens["p_hold"], sens["top_med"])]
    cyc = _big_cycles(t)          # 과거 기록이라 가정 프리셋과 상관없이 같다
    if cyc: out["cycles"] = cyc
    return out

def chart(t, q, b):
    e = _raw(t)
    w = e["Close"].resample("W-FRI").last().dropna()                       # 상장 이후 전체(주간)
    if len(w) and w.index[-1] > e.index[-1]:                               # 아직 안 끝난 이번 주는 금요일(앞날)이 아니라 마지막 거래일 날짜로 적는다
        w.index = w.index[:-1].append(pd.DatetimeIndex([e.index[-1]]))
    dly = e.loc[e.index[-1] - pd.DateOffset(years=3):]                      # 최근 3년(일간, 고가·저가 포함)
    out = dict(weekly=[[d.strftime("%Y-%m-%d"), sig(v)] for d, v in w.items()],
               daily=[[d.strftime("%Y-%m-%d"), sig(c), sig(l), sig(h)] for d, c, l, h in zip(dly.index, dly["Close"], dly["Low"], dly["High"])])
    cy = _cycles(t); piv = []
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
        # 차트 상자: 50% 범위(2026-12-10 Hee "범위가 너무 넓어"). 80%는 '가격·시점 범위 자세히'에만.
        out["boxes"] = [dict(frame="q", type="bottom", p=q["bottom"].get("newlow_p50_price") or q["bottom"].get("p50_price") or q["bottom"]["p80_price"], newlow=bool(q["bottom"].get("newlow_p50_price")),
                             when=q["bottom"].get("newlow_p80_when") or q["bottom"].get("p80_when")),
                        dict(frame="q", type="top", p=q["top"].get("p50_price") or q["top"]["p80_price"], when=q["top"]["p80_when"])]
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
    if skill is None: return dict(key="none", label="예측 검증 자료 부족", text="과거 검증 표본이 부족합니다.")
    if skill > 0.02: return dict(key="good", label="예측 검증: 조금 나은 편", text="과거 검증에서 '평소 빈도'만 말하는 것보다 조금 더 잘 맞았습니다. 차이는 크지 않습니다.")
    if skill >= -0.02: return dict(key="same", label="예측 검증: 평소 빈도 수준", text="과거 검증에서 '평소 빈도'만 말하는 것과 비슷했습니다. 평소 빈도와 함께 보세요.")
    return dict(key="worse", label="예측 검증: 평소 빈도보다 못함", text="과거 검증에서 '평소 빈도'만 말하는 것보다 못했습니다. 이 숫자보다 평소 빈도를 우선 참고하세요.")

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
    v = dict(s.get("validation") or {})
    from ..calib import multitest as mt                  # 외부 검토 2차 1번: BH·재확인을 못 넘은 '검증됨'은 참고만
    if v.get("passed") and mt.demoted("score", t): v.update(passed=False, demoted=True, reason="기준은 넘었지만 여러 번 시험 걸러 내기나 다른 자료 재확인을 넘지 못해 우연일 수 있음")
    out = dict(score=s["score"], pct=s["pct"], asof=s.get("asof"), parts=s.get("parts"), synthetic=bool(s.get("synthetic")), leverage=s.get("leverage"),
               validated=bool(v.get("passed")), validation=v, history=s.get("history", [])[-360:], long=s.get("long"))
    out["label"] = "쌈" if s["score"] <= 3 else "비쌈" if s["score"] >= 8 else "중간"
    if v.get("passed"):
        out["text"] = (f"과거 {v['n']}개월 검증에서 점수가 낮을 때(1~3) 1년 뒤 평균 수익률이 높을 때(8~10)보다 {v['diff_low_high']}%p 높았습니다. "
                       "평균의 차이일 뿐이고, 낮은 점수에서도 크게 잃은 해가 있었습니다(표의 '나쁜 경우').")
    elif v.get("demoted"):
        out["text"] = (f"과거 {v['n']}개월 검증에서 점수가 낮을 때(1~3) 1년 뒤 평균 수익률이 높을 때(8~10)보다 {v['diff_low_high']}%p 높았지만, "
                       "여러 번 시험 걸러 내기나 다른 자료 재확인을 넘지 못해 우연일 수 있는 수준이라 참고만 하세요. 사고팔 근거로 쓰지 마세요.")
    else:
        out["text"] = ("이 점수는 '지금 가격이 자기 과거에 비해 어디쯤인가'만 보여 줍니다. 과거 검증에서 점수가 낮다고 1년 뒤 수익률이 뚜렷하게 높지 않았습니다"
                       + (f"({v['reason']})." if v.get("reason") else ".") + " 사고팔 근거로 쓰지 마세요.")
    return out

def publish_macro(asof):
    m = _j("macro_market.json"); sm = _j("macro_sent.json")
    if m and sm: m["sentiment"] = sm          # 심리 쏠림·반도체 업황 신호(docs/sentiment_plan.md)
    if m: json.dump(m, open(os.path.join(SITE_DATA, "market.json"), "w"), ensure_ascii=False, separators=(",", ":"), default=float)
    e = _j("macro_econ.json"); i = _j("macro_intl.json"); g = _j("macro_global.json")
    if e:
        if i: e["intl"] = i
        if g:                               # 세계 위험 신호(docs/global_risk_plan.md)
            from ..calib import multitest as mt   # 외부 검토 2차 1번: BH를 못 넘은 통과 신호는 참고만(흐린 칸, 홈·심플·브리핑에서 뺌)
            for it in g.get("items") or []:
                if it.get("passed") and mt.demoted("global_risk", it.get("id")): it.update(passed=False, demoted=True, demote_note=mt.NOTE)
            g["items"] = sorted(g.get("items") or [], key=lambda it: not it.get("passed"))
            e["global_risk"] = g
        json.dump(e, open(os.path.join(SITE_DATA, "econ.json"), "w"), ensure_ascii=False, separators=(",", ":"), default=float)

SRC_NAMES = {"yahoo": "야후 파이낸스(가격·VIX·윌셔5000)", "nasdaq": "Nasdaq.com(종가 교차검증)", "close2": "보조 종가 출처(CNBC·TradingView)", "fred": "FRED(미국 경제지표)", "oecd_money": "OECD 통화량",
             "oecd_cpi": "OECD 물가", "ecb": "ECB(유로존 통화량·물가)", "bis": "BIS 정책금리", "reer": "BIS 실질실효환율", "cnn_fg": "CNN 공포탐욕", "wsts": "WSTS 반도체 매출", "cal": "연준·BEA 일정", "earn": "실적 발표일(야후·미국 SEC 공시)",
             "news": "뉴스 제목(구글 뉴스 검색·연준·MarketWatch)", "gpr": "지정학 위험 지수(Caldara·Iacoviello)", "edgar": "미국 SEC 공시(기업 재무)",
             "aaii": "AAII 개인투자자 심리 조사", "naaim": "NAAIM 운용사 주식 비중", "cboe_pc": "CBOE 풋/콜 비율", "finra": "FINRA 신용 융자", "estat": "일본 통계청 물가", "ff49": "파마·프렌치 업종 수익률"}

# 2026-12-10 점검: 실패 안내에 'IPG3344S' 같은 기호만 보이면 무엇이 빠졌는지 모름 → 이름을 앞에 붙인다
_FRED_EXTRA = {"IPG3344S": "반도체 생산", "CAPUTLG3344S": "반도체 가동률", "PCU334413334413": "반도체 생산자물가", "WPU012": "곡물 생산자물가", "WPU0652": "비료 생산자물가"}
def _series_name(code):
    try:
        names = dict(_FRED_EXTRA)
        for g in (_yaml.safe_load(open(os.path.join(S.ROOT, "config", "indicators.yaml"), encoding="utf-8")) or {}).get("groups") or []:
            for it in g.get("items") or []:
                if it.get("id") and it.get("name"): names.setdefault(str(it["id"]), str(it["name"]).split("(")[0].strip())
        nm = names.get(code)
        return f"{nm}({code})" if nm else code
    except Exception:
        return code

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
                 note=None if not a["failed"] else "실패: " + ", ".join(_series_name(x) for x in a["failed"][:6]) + (" 외" if len(a["failed"]) > 6 else "") + " → 마지막 정상값 사용")
            for g, a in agg.items()]

def _changes(base_rows, summary):
    """직전 거래일 값(base_rows)과 오늘 값(summary)을 견줘 확률이 5%p 이상 달라진 종목 문장을 만든다(큰 순서로 3개)."""
    out = []
    for x in summary:
        p = (base_rows or {}).get(x["ticker"])
        if not p: continue
        # 고점에서 조금 내려온 조정(분기급 하락 미확정)의 저점은 '분기급 바닥'이라 부르지 않는다(목록·종목 화면과 같은 말)
        for key, word in (("p_bottom_q", "조정 저점" if x.get("q_forced") else "분기급 바닥"), ("p_top_q", "분기급 고점")):
            a, b = p.get(key), x.get(key)
            if a is not None and b is not None and abs(a - b) >= 5:
                out.append(dict(text=f"{x['ticker']} {word} 확률 {a}% → {b}% (가격 {p.get('price')} → {x['price']})", delta=b - a))
    out.sort(key=lambda d: -abs(d["delta"]))
    return [d["text"] for d in out[:3]] + ([f"그 밖에 5%p 이상 달라진 종목 {len(out) - 3}개: " + ", ".join(d["text"].split(" ")[0] for d in out[3:9]) + (" 등" if len(out) > 9 else "")] if len(out) > 3 else [])

def changes_vs_previous(summary, asof):
    """'어제와 달라진 점'. 하루에 여러 번 계산해도 견주는 기준이 오늘 값으로 바뀌지 않도록,
    직전 거래일 값을 tickers.json의 prev에 들고 다닌다. (문장 목록, 다음 실행에 넘길 prev)를 돌려준다."""
    f = os.path.join(SITE_DATA, "tickers.json")
    try:
        old = json.load(open(f))
    except Exception:
        return [], None
    if str(old.get("asof") or "") < asof:          # 지난번 계산이 더 앞 날짜: 그 값이 곧 직전 거래일 값
        base = dict(asof=old.get("asof"), rows={x["ticker"]: {k: x.get(k) for k in ("price", "p_bottom_q", "p_top_q")} for x in old.get("tickers", []) if not x.get("held")})
    else:                                          # 같은 날 다시 계산: 들고 다니던 직전 거래일 값
        base = old.get("prev") if isinstance(old.get("prev"), dict) else None
    if not base or not base.get("rows"):           # 기준이 없으면(처음 한 번) 앞서 적어 둔 문장을 그대로 둔다
        try:
            m = json.load(open(os.path.join(SITE_DATA, "meta.json")))
            return (list(m.get("changes_today") or []) if m.get("asof") == asof else []), None
        except Exception:
            return [], None
    return _changes(base["rows"], summary), base

def _check(sc):
    """목록용 확률 검증 표시: 좋음 = 자기 자료로 구별력 검증 통과, 겨우 통과 = 통과했지만 개선이 작음(S < 0.10, 종목 화면 등급과 같은 말),
    빌림 = 빌려 쓴 검증으로 통과(흐리게), 미통과, none(검증 없음), pending. (2026-12-10 외부 검토 2차 7번: VOO가 화면 '겨우 통과', 목록 '좋음'으로 달랐음)"""
    sk = sc.get("skill") or {}; st = sk.get("status")
    if sc["kind"] in ("none", "pending") or st is None: return sc["kind"] if sc["kind"] in ("none", "pending") else "pending"
    if st == "table": return "좋음"                 # 지금 위치의 과거 비율: 자기 자료 검증 통과(신뢰도 높이기 3차)
    if st == "passed": return ("겨우 통과" if sk.get("weak") else "좋음") if sc["kind"] == "own" else "빌림"
    if st == "demoted": return "참고만"
    return "미통과" if st == "failed" else "pending"

# 기초 계열(tickers.yaml의 U)이 다른 종목의 가격으로 만들어지는 경우, 그 종목들(gridlib.build_underlyings)
_DRIVERS = {"SEMI": ("SOXX",), "NDX": ("QQQ",), "SPX": ("SPY",)}

def _driver_bad(t, asof):
    """바탕 자료가 그날 것이 아니거나, 다른 두 곳이 크게 다르다고 답했나."""
    try:
        e = _raw(t); price = float(e["Close"].iloc[-1])
        if e.index[-1].strftime("%Y-%m-%d") != asof: return True
        q = backup_close(os.path.join(S.DATA, f"close2_{t}.csv"), asof, price) or {}
        return q.get("status") == "mismatch" and abs(q["other"] / price - 1) > 0.005
    except Exception:
        return True

def main():
    os.makedirs(SITE_DATA, exist_ok=True)
    asof = S.ASOF.strftime("%Y-%m-%d"); summary = []; recompute = []
    quality = {}; holes = {}
    try:
        with open(os.path.join(S.DATA, "_status.json"), encoding="utf-8") as fh:
            source_state = json.load(fh)
    except (OSError, ValueError):
        source_state = {}
    if not isinstance(source_state, dict): source_state = {}
    for t in ORDER:
        q = quarterly(t); b = big(t)
        if q is None:
            quality[t] = dict(status="missing_primary", primary_date=None, secondary_date=None)
            continue
        _big_table(t, b)
        if b and b.get("recompute_needed"):         # 대단위급 가정이 깨짐 → 숫자를 싣지 않고 경고만
            recompute.append(f"{t}: " + "; ".join(b.get("reasons") or ["사이클 상태 점검 실패"])); b = None
        e = _raw(t)
        if len(e) < 2:
            quality[t] = dict(status="missing_primary", primary_date=None, secondary_date=None)
            continue
        observed = e.index[-1].strftime("%Y-%m-%d")
        hole = empty_days([x.strftime("%Y-%m-%d") for x in e.index[-10:]])
        if hole: holes[t] = hole
        price = float(e["Close"].iloc[-1]); prev = float(e["Close"].iloc[-2])
        state = source_state.get("nasdaq:" + t) or {}
        quality[t] = compare_close(os.path.join(S.DATA, f"nasdaq_{t}.csv"), asof, observed, price,
                                   source_ok=isinstance(state, dict) and state.get("ok") is True)
        if isinstance(state, dict):
            error = state.get("last_error")
            quality[t]["fetch_status"] = (
                "skipped" if error == "skipped: nasdaq unreachable"
                else "failed" if error and state.get("ok") is not True
                else "received" if state.get("ok") is True
                else "unknown"
            )
        if quality[t]["status"] not in ("matched", "mismatch", "primary_stale"):
            # 2026-12-21: 나스닥이 답하지 않아도 다른 출처가 같은 날 같은 종가를 주면 대조 완료다.
            # 나스닥이 '불일치'라고 한 종목은 덮어쓰지 않는다.
            alt = backup_close(os.path.join(S.DATA, f"close2_{t}.csv"), asof, price)
            if alt: quality[t] = dict(alt, primary_date=observed)
            else:
                seen = backup_seen(os.path.join(S.DATA, f"close2_{t}.csv"), asof)      # 대조하지 못한 까닭을 기록으로 남긴다
                if seen: quality[t]["backup"] = seen
        if quality[t]["status"] == "primary_stale": continue
        # 2026-12-22: 바탕 자료(QQQ·SPY·금)가 하루 늦으면 오늘 가격 옆에 어제 확률이 붙는다. 두 곳이 크게 다르다고 답한 가격도 쓰지 않는다. → 직전 값을 유지(checks.hold_back)
        late = [x for x in _DRIVERS.get(_TK[t].get("U"), ()) if x != t and _driver_bad(x, asof)]
        if late:
            quality[t] = dict(status="driver_stale", primary_date=observed, secondary_date=None, drivers=late); continue
        if quality[t]["status"] == "mismatch" and abs(quality[t].get("other", price) / price - 1) > 0.005:
            quality[t]["held"] = True; continue
        nb = None; bl = "대단위급 계산 준비 중"
        if b and b.get("phase") == "up":
            # 2026-12-09: 한 점 숫자(중앙값·날짜)는 범위가 너무 넓어 요약 줄에서 뺀다. 자세한 값은 대단위급 칸에 그대로 있다
            nb = f"다음 대바닥 50% 구간 {num(b['bottom']['p50_price'][0])}~{num(b['bottom']['p50_price'][1])} (범위가 넓어 참고만)"
            bl = "대단위급 상승 중 (검증 표본이 적어 확률은 참고만)"
        elif b:
            nb = f"다음 대고점 50% 구간 {num(b['top']['p50_price'][0])}~{num(b['top']['p50_price'][1])} (범위가 넓어 참고만)"
            bl = "대단위급 하락 중 (검증 표본이 적어 확률은 참고만)"
        bpin = (b or {}).get("p_top_in" if (b or {}).get("phase") == "up" else "p_bottom_in") if b else None
        if isinstance(bpin, dict) and bpin.get("table") and bpin.get("base") is not None:      # 신뢰도 높이기 3차: 같은 위치의 과거 비율
            bl = (f"대단위급 상승 중, 대고점이 이미 났을 과거 비율 {bpin['base']}%" if b.get("phase") == "up" else f"대단위급 하락 중, 대바닥이 이미 났을 과거 비율 {bpin['base']}%")
        qp = q.get("p_bottom_in") or {}; qt = q.get("p_top_in") or {}
        if q.get("phase") == "up": ql = "분기급 상승 중 (고점 확률은 검증 전이라 참고만)"
        else:
            fp = q["state"].get("pull_from_peak_pct"); fp = q["state"]["from_peak_pct"] if fp is None else fp      # 이번 조정이 시작된 고점 기준
            head = f"고점 대비 {fp}% 조정 중" if q["state"].get("forced") else "분기급 하락 중"
            if not qp.get("demoted"): ql = f"{head}, 바닥 확률 {qp['value']}%"
            elif qp.get("near_low"): ql = f"{head} (새 저점 근처, 저점이 이미 났을 가능성 낮음)"
            elif qp.get("base") is not None: ql = f"{head}, 비슷한 하락에서 저점이 지켜진 비율 {qp['base']}% (과거 평균)"
            else: ql = f"{head} (바닥 확률은 검증할 과거가 없어 참고만)"
        lines = dict(quarterly=ql,
                     big=bl,
                     next_top=nb or (f"다음 분기급 고점 50% 구간 {num(q['top']['p50_price'][0])}~{num(q['top']['p50_price'][1])}" if q['top'].get('p50_price') else "다음 고점 자료 없음"))
        doc = dict(ticker=t, name=NAMES[t], asof=observed, close_check=quality[t], price=sig(price), chg_1d=round((price / prev - 1) * 100, 1), lines=lines,
                   quarterly=q, big=b, chart=chart(t, q, b), scorecard=scorecard(t), score=score_of(t), history=_history(t), disclaimer=DISCLAIMER)
        if b:
            ps = {"neutral": b}
            for k, tag in (("optimistic", "_opt"), ("pessimistic", "_pes"), ("rule", "_rule")):
                x = big(t, tag)
                if x: x["assumptions"]["preset"] = k; _big_table(t, x); ps[k] = x
            if len(ps) > 1: doc["presets"] = ps
        json.dump(doc, open(os.path.join(SITE_DATA, f"t_{t}.json"), "w"), ensure_ascii=False, separators=(",", ":"), default=float)
        summary.append(dict(ticker=t, name=NAMES[t], price=doc["price"], chg_1d=doc["chg_1d"], lines=lines, uncertain=q["uncertain"],
                            group=GROUPS.get(t, ""), bundle=_TK[t].get("bundle"), short_years=(doc["history"] or {}).get("years") if (doc["history"] or {}).get("short") else None, synth=bool((doc["history"] or {}).get("synthetic")), score=(doc["score"] or {}).get("score"), score_ok=bool((doc["score"] or {}).get("validated")), score_hit=((doc["score"] or {}).get("validation") or {}).get("hit"), check=_check(doc["scorecard"]), check_weak=bool((q.get("skill") or {}).get("weak")), check_kind=doc["scorecard"]["kind"], check_family=doc["scorecard"].get("family"), q_phase=q.get("phase", "down"), q_forced=bool((q.get("state") or {}).get("forced")), big_phase=(b or {}).get("phase", "down") if b else None,
                            p_bottom_q=None if qp.get("demoted") else qp.get("value"), p_top_q=None if qt.get("demoted") else qt.get("value"),
                            q_near=bool(qp.get("near_low")), q_demoted=bool(qp.get("demoted") or qt.get("demoted")), p_path_q=qp.get("value", qt.get("value")), p_base_q=qp.get("base"), p_bottom_big=_bigp(b, "p_bottom_in"), p_top_big=_bigp(b, "p_top_in")))
    changes, prev_day = changes_vs_previous(summary, asof)
    json.dump(dict(asof=asof, tickers=summary, prev=prev_day), open(os.path.join(SITE_DATA, "tickers.json"), "w"), ensure_ascii=False, indent=0)
    current_tickers = {x["ticker"] for x in summary}
    for f in glob.glob(os.path.join(SITE_DATA, "t_*.json")):
        if os.path.basename(f)[2:-5] not in current_tickers:
            try: os.remove(f)
            except OSError: pass
    publish_macro(asof)
    try: outlook(asof)
    except Exception as ex: print("outlook publish failed:", repr(ex))
    src = sources_status()
    from . import source_health as _health
    try: raw_status = json.load(open(os.path.join(S.DATA, "_status.json"), encoding="utf-8"))
    except (OSError, ValueError): raw_status = {}
    warns = _health.stale_warnings(raw_status, pd.Timestamp.now(tz="UTC").to_pydatetime(), SRC_NAMES, _series_name)
    try: prev_meta = json.load(open(os.path.join(SITE_DATA, "meta.json"), encoding="utf-8"))
    except (OSError, ValueError): prev_meta = {}
    _health.carry_unverified(quality, prev_meta, asof)
    unverified = [t for t, q in quality.items() if q["status"] != "matched"]
    warns = _health.close_notice(quality, asof) + warns
    for source in src:
        if source["name"] == SRC_NAMES["nasdaq"]:
            count = len(quality) - len(unverified)
            own = sum(q["status"] in ("matched", "mismatch") and not q.get("provider") for q in quality.values())
            source.update(ok=bool(quality) and not unverified, ok_count=count, total=len(quality),
                          note=f"같은 날짜 종가 확인: {count}/{len(quality)}" if unverified
                          else f"나스닥 응답 없음: 보조 출처로 {len(quality) - own}종목 대조" if own < len(quality) else None)
        elif source["name"] == SRC_NAMES["close2"]:      # 2026-12-21: 보조 출처는 일부가 답하지 않아도 대조가 끝났으면 정상이다
            source.update(ok=(bool(quality) and not unverified) or source["ok"],
                          note=None if source["ok_count"] == source["total"] else f"응답한 곳 {source['ok_count']}/{source['total']}")
    # 2026-12-23: 새 값이 더 나오지 않는 자료를 '정상'이라 적지 않는다(심리 화면에서는 이미 뺀 것)
    for it in (_j("macro_sent.json") or {}).get("items") or []:
        day = str(it.get("asof") or "")[:10]
        if it.get("id") in ("naaim", "aaii") and len(day) == 10 and (S.ASOF - pd.Timestamp(day)).days > 35:
            for source in src:
                if source["name"] == SRC_NAMES[it["id"]]: source.update(last=day, stopped="새 자료가 끊겨 쓰지 않음")
    if quality and not any(q["status"] in ("matched", "mismatch") and not q.get("provider") for q in quality.values()):
        for source in src:
            if source["name"] == SRC_NAMES["nasdaq"]: source["stopped"] = "응답 없음"
    tf = os.path.join(S.OUT, "ticker_failed.txt")
    if os.path.exists(tf):
        names = sorted({ln.split(":")[0] for ln in open(tf) if ln.strip()})
        warns.append(dict(level="warn", text=f"오늘 계산에 실패한 종목({', '.join(names)})은 표시하지 않습니다."))
    for r in recompute:
        warns.append(dict(level="warn", text=f"대단위급 재계산 필요({r}). 틀린 숫자를 보여 주지 않으려고 대단위급 결과를 내렸습니다."))
    bf = os.path.join(S.OUT, "big_failed.txt")
    if os.path.exists(bf):
        names = sorted({ln.split(":")[0] for ln in open(bf) if ln.strip()})
        warns.append(dict(level="warn", text=f"오늘 대단위급 계산이 실패한 종목({', '.join(names)})은 대단위급 결과를 표시하지 않습니다."))
    retry = False
    if holes:                                        # 2026-12-25: 가운데 하루가 비면 하루 등락이 이틀치가 된다. 되살리지 못했으면 밝히고 다음 예약에서 다시 받는다
        retry = True
        warns.append(dict(level="warn", kind="close_health", text=_health.hole_text(holes, len(quality))))
    for nm, label, old in (("macro_market.json", "시장 지표", "market.json"), ("macro_econ.json", "경제 지표", "econ.json")):
        if _j(nm): continue                          # 2026-12-22: 지표 계산이 멈춰도 어제 파일이 오늘 자료처럼 조용히 남던 것
        retry = True
        try: day = str(json.load(open(os.path.join(SITE_DATA, old), encoding="utf-8")).get("asof") or "")
        except (OSError, ValueError): day = ""
        warns.append(dict(level="warn", kind="macro", text=f"{label}를 이번에 새로 계산하지 못해 " + (f"{int(day[5:7])}월 {int(day[8:10])}일 값을" if len(day) >= 10 else "이전 값을") + " 보여 줍니다. 다음 계산에서 다시 합니다."))
    if os.path.exists(os.path.join(S.OUT, "calib_failed.txt")):
        retry = True
        warns.append(dict(level="warn", kind="macro", text="이번 주 보정 계산이 끝나지 않아 확률과 가격 범위를 보정 없이 보여 줍니다. 다음 계산에서 다시 합니다."))
    for nm in ("macro_market.json", "macro_intl.json"):
        for w in (_j(nm) or {}).get("warnings", []): warns.append(dict(level="warn", text=w))
    try:                                             # 과거 비율 표를 못 만든 날은 예전 방식으로 보이므로 화면에 밝힌다(조용히 바뀌지 않게)
        from ..calib import hold_now as _hn
        if not (_hn.load() or {}).get("tickers"):
            warns.append(dict(level="warn", text="오늘은 바닥 확률의 '과거 비율' 표를 만들지 못해 예전 방식(과거 평균과 계산값)으로 보여 줍니다. 다음 계산에서 다시 만듭니다."))
    except Exception as e:
        print(f"  hold table status: {e!r}", flush=True)
    # 화면 표시 전용 자료(뉴스 제목, 기업 재무). 실패해도 나머지 발행은 계속하고, 어제 것이 남는다.
    from . import news as _news
    from ..macro import fundamentals as _fund
    from . import events as _events
    for label, fn in (("뉴스", _news.build), ("기업 재무", _fund.build), ("일정", _events.build)):
        try: fn(SITE_DATA)
        except Exception as e:
            print(f"  {label}: {e!r}", flush=True); warns.append(dict(level="warn", text=f"{label} 자료를 새로 만들지 못해 이전 것을 보여 줍니다 ({type(e).__name__})"))
    wd = "월화수목금토일"[S.ASOF.weekday()]
    from ..data.us_equity_session import next_due, late_after
    meta = dict(asof=asof, next_due=next_due(S.ASOF.date()), late_after=late_after(S.ASOF.date()), generated_at=pd.Timestamp.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"), data_time_note=f"{asof}({wd}) 미국 장 마감 기준",
                warnings=warns, changes_today=changes, ok=True, retry=retry,
                close_verification=dict(ok=bool(quality) and not unverified, tickers=quality), preset="neutral", disclaimer=DISCLAIMER)
    json.dump(meta, open(os.path.join(SITE_DATA, "meta.json"), "w"), ensure_ascii=False, indent=1)
    from . import info as _info
    info = _info.build(econ=_j("macro_econ.json"), market=_j("macro_market.json"), tickers=summary)
    info["sources"] = src
    json.dump(info, open(os.path.join(SITE_DATA, "info.json"), "w"), ensure_ascii=False, indent=1, default=float)
    print("published", len(summary), "tickers to", SITE_DATA)

if __name__ == "__main__":
    main()
