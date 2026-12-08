"""거인들의 판정: 이름난 투자자 네 사람의 '숫자로 옮길 수 있는' 규칙을 종목마다 좋음/중립/나쁨으로 보여 주고, 과거로 검증한다.

규칙(모두 그날까지의 자료만 쓴다. 숫자는 결과를 보기 전에 정했고, 결과를 보고 바꾸지 않는다):
  1) 오닐 시장 방향(주식 종목만): S&P500 지수(^GSPC)의 가격·거래량.
     - 분산일: 전날보다 0.2% 이상 내리고 거래량이 전날보다 많은 날. 최근 25거래일 안의 것만 세고, 그 뒤 지수가 그날 종가보다 5% 넘게 오르면 지운다.
     - '조정'에서 '확인된 상승'으로: 조정 중 가장 낮은 종가 뒤 첫 상승일이 반등 1일째. 그 저점을 깨면 다시 센다.
       4일째 이후에 +1.25% 이상, 거래량이 전날보다 많은 날(반등 확인일)이 오면 확인된 상승.
     - '확인된 상승'에서 '조정'으로: 분산일 6개 이상, 또는 상승 중 최고 종가보다 8% 이상 내려감.
     - 확인된 상승이고 분산일 0~3개 = 좋음, 4~5개 = 중립(압박받는 상승), 조정 = 나쁨.
  2) 페이버 10개월선: 월말 종가가 10개월 평균보다 1% 넘게 위면 좋음, 1% 넘게 아래면 나쁨, 그 사이는 중립.
     달 중간에는 오늘 값을 이번 달 끝값으로 놓고 계산한다(월말에 확정).
  3) 안토나치 듀얼 모멘텀: 최근 12개월(252거래일) 수익률이 같은 기간 단기국채 이자보다 낮으면 나쁨.
     높으면서 S&P500의 12개월 수익률보다도 높으면(또는 S&P500 종목 자신이면) 좋음, S&P500보다 낮으면 중립.
  4) 리버모어·터틀 돌파: 종가가 앞선 55거래일 최고가를 넘으면 상승 추세(좋음), 앞선 55거래일 최저가를 깨면 하락 추세(나쁨).
     상승 추세는 앞선 20거래일 최저가를 깨면, 하락 추세는 앞선 20거래일 최고가를 넘으면 끝나 중립.
  2~4는 종목의 기초지수(레버리지 ETF는 배수를 뺀 지수, 배당 포함) 기준이다.

검증(미리 정함): 매달 마지막 거래일의 판정과, 그다음 날부터 21거래일(약 한 달) 동안의 그 종목 수익률을 짝짓는다.
  통과 = '좋음'인 달의 평균이 '나쁨'인 달보다 높고, 12개월 블록 부트스트랩 한쪽 p < 0.10.
  좋음·나쁨이 각각 24개월 이상, 합쳐 120개월 이상이어야 판정한다(모자라면 '표본 부족'으로 미통과).
  레버리지 종목은 기초지수 수익률로 만든 닮은꼴 계열(일일 배수·비용 반영)로 검증한다(가격 위치 점수와 같은 방식).
  통과하지 못한 판정도 숨기지 않고 '참고만'으로 표시한다."""
import os, json
import numpy as np, pandas as pd
from .. import settings as S
from . import gridlib as gl, config as cf
from .score import series_for

FWD = 21
MIN_EACH, MIN_ALL = 24, 120
DD_DROP, DD_WIN, DD_EXPIRE = -0.002, 25, 0.05
FTD_UP, FTD_DAY = 0.0125, 4
CORR_DD, CORR_STOP = 6, 0.08
FABER_M, FABER_BAND = 10, 0.01
MOM_N = 252
DON_IN, DON_OUT = 55, 20
NO_ONEIL = {"none"}            # 보정 계열이 없는(주식이 아닌) 종목: 채권·금·추세추종 선물

ITEMS = [
    ("oneil", "시장 방향", "윌리엄 오닐", "S&P500의 분산일(거래량 실린 하락) 개수와 반등 확인일로 지금 주식시장이 상승 국면인지 봅니다."),
    ("faber", "10개월 평균선", "멥 페이버", "월말 가격이 10개월 평균보다 위면 추세가 살아 있다고 봅니다. 큰 하락장을 피하는 규칙으로 알려졌습니다."),
    ("dual", "듀얼 모멘텀", "게리 안토나치", "최근 1년 수익이 단기국채 이자보다 나은지, S&P500보다도 나은지 봅니다."),
    ("turtle", "신고가 돌파", "제시 리버모어·터틀", "55거래일 최고가를 넘으면 상승 추세, 55거래일 최저가를 깨면 하락 추세로 봅니다."),
]
LABEL = {1: "좋음", 0: "중립", -1: "나쁨"}

# ---------------- 규칙 (순수 함수: 배열을 받아 날마다 판정 1/0/-1, 계산 불가 NaN) ----------------
def oneil(close, vol):
    """S&P500 종가·거래량 → (판정, 상태 'up'/'corr', 분산일 수, 반등 시도 일수). 거래량 0(자료 없음)인 날은 분산일·반등 확인일이 되지 않는다."""
    c = np.asarray(close, float); v = np.asarray(vol, float); n = len(c)
    verdict = np.full(n, np.nan); st_out = np.empty(n, object); ddn = np.zeros(n, int); rday = np.zeros(n, int)
    state = "corr"; low = c[0]; rstart = None; peak = c[0]; dds = []
    for i in range(1, n):
        ch = c[i] / c[i - 1] - 1; volup = v[i] > 0 and v[i - 1] > 0 and v[i] > v[i - 1]
        dds = [(j, p) for j, p in dds if i - j < DD_WIN and c[j:i + 1].max() < p * (1 + DD_EXPIRE)]
        if state == "up":
            if ch <= DD_DROP and volup: dds.append((i, c[i]))
            peak = max(peak, c[i])
            if len(dds) >= CORR_DD or c[i] <= peak * (1 - CORR_STOP):
                state = "corr"; low = c[i]; rstart = None
        else:
            if c[i] < low:
                low = c[i]; rstart = None
            elif rstart is None:
                if ch > 0: rstart = i
            elif i - rstart + 1 >= FTD_DAY and ch >= FTD_UP and volup:
                state = "up"; peak = c[i]; dds = []; rstart = None
        st_out[i] = state; ddn[i] = len(dds); rday[i] = 0 if rstart is None else i - rstart + 1
        verdict[i] = (1 if len(dds) <= 3 else 0) if state == "up" else -1
    st_out[0] = "corr"
    seen = np.flatnonzero(st_out == "up")             # 처음 '확인된 상승'이 나오기 전(거래량 자료가 없던 때 포함)은 판정하지 않는다
    verdict[:seen[0] if len(seen) else n] = np.nan
    return verdict, st_out, ddn, rday

def faber(close, dates):
    """월말 종가의 10개월 평균 대비 위치. 달 중간 날은 오늘 값을 이번 달 끝값으로 본다. → (판정, 평균 대비 %)"""
    s = pd.Series(np.asarray(close, float), index=pd.DatetimeIndex(dates))
    key = s.index.year * 12 + s.index.month
    me = s.groupby(key).last()                       # 각 달의 마지막 값(이번 달은 오늘 값)
    prev = me.shift(1)
    out_r = np.full(len(s), np.nan)
    pos_of = {k: j for j, k in enumerate(me.index)}
    mv = me.values
    for i, k in enumerate(key):
        j = pos_of[k]
        if j < FABER_M - 1: continue
        win = np.append(mv[j - FABER_M + 1:j], s.values[i])   # 지난 9개 월말 + 오늘
        out_r[i] = s.values[i] / win.mean() - 1
    v = np.where(np.isnan(out_r), np.nan, np.where(out_r > FABER_BAND, 1, np.where(out_r < -FABER_BAND, -1, 0)))
    return v, out_r

def dual(close, rf, bench, is_bench=False):
    """12개월 수익률 vs 단기국채 이자(연율 rf를 날마다 쌓음), vs S&P500 12개월 수익률. → (판정, 12개월 %, 국채 %, S&P500 %)"""
    c = np.asarray(close, float); rf = np.asarray(rf, float); b = np.asarray(bench, float); n = len(c)
    r12 = np.full(n, np.nan); b12 = np.full(n, np.nan); t12 = np.full(n, np.nan)
    lr = np.log1p(rf / 252.0)
    cs = np.concatenate([[0.0], np.cumsum(np.where(np.isnan(lr), 0.0, lr))]); bad = np.concatenate([[0], np.cumsum(np.isnan(lr))])
    for i in range(MOM_N, n):
        r12[i] = c[i] / c[i - MOM_N] - 1
        b12[i] = b[i] / b[i - MOM_N] - 1 if np.isfinite(b[i]) and np.isfinite(b[i - MOM_N]) else np.nan
        if bad[i + 1] - bad[i + 1 - MOM_N] == 0: t12[i] = np.expm1(cs[i + 1] - cs[i + 1 - MOM_N])
    v = np.full(n, np.nan)
    for i in range(n):
        if not (np.isfinite(r12[i]) and np.isfinite(t12[i])): continue
        if r12[i] <= t12[i]: v[i] = -1
        elif is_bench: v[i] = 1
        elif np.isfinite(b12[i]): v[i] = 1 if r12[i] >= b12[i] else 0
    return v, r12, t12, b12

def turtle(close):
    """55일 돌파 진입, 20일 반대편 이탈. → (판정, 상태가 시작된 위치)"""
    c = pd.Series(np.asarray(close, float))
    hi_in = c.shift(1).rolling(DON_IN).max().values; lo_in = c.shift(1).rolling(DON_IN).min().values
    hi_out = c.shift(1).rolling(DON_OUT).max().values; lo_out = c.shift(1).rolling(DON_OUT).min().values
    x = c.values; n = len(x); v = np.full(n, np.nan); since = np.zeros(n, int); st = 0; s0 = 0
    for i in range(DON_IN, n):
        new = st
        if x[i] > hi_in[i]: new = 1
        elif x[i] < lo_in[i]: new = -1
        elif st == 1 and x[i] < lo_out[i]: new = 0
        elif st == -1 and x[i] > hi_out[i]: new = 0
        if new != st: st = new; s0 = i
        v[i] = st; since[i] = s0
    return v, since, hi_in, lo_in

# ---------------- 검증 ----------------
def month_ends(index):
    s = pd.Series(np.arange(len(index)), index=index)
    return s.groupby([index.year, index.month]).last().values

def _boot(sig, f, reps=2000, block=12, seed=7):
    g = sig == 1; b = sig == -1
    diff = float(f[g].mean() - f[b].mean())
    rng = np.random.default_rng(seed); n = len(f); nb = int(np.ceil(n / block)); bad = ok = 0
    for _ in range(reps):
        st = rng.integers(0, n, nb)
        ii = (st[:, None] + np.arange(block)[None, :]).ravel()[:n] % n
        s2 = sig[ii]; f2 = f[ii]; g2 = s2 == 1; b2 = s2 == -1
        if g2.sum() < 3 or b2.sum() < 3: continue
        ok += 1; bad += (f2[g2].mean() - f2[b2].mean()) <= 0
    return diff, (bad / ok if ok else None)

def validate(verdict, logp, dates):
    """verdict: 날마다 판정(NaN 가능), logp: 같은 날짜의 그 종목 로그가격. 월말 판정 → 다음 날부터 21거래일 수익률."""
    n = len(logp); pos = month_ends(pd.DatetimeIndex(dates))
    pos = pos[(pos + 1 + FWD < n)]
    sig = verdict[pos]; ok = np.isfinite(sig) & np.isfinite(logp[pos + 1]) & np.isfinite(logp[pos + 1 + FWD])
    pos = pos[ok]; sig = sig[ok]
    f = np.expm1(logp[pos + 1 + FWD] - logp[pos + 1])
    groups = []
    for k in (1, 0, -1):
        m = sig == k
        if not m.any(): continue
        groups.append(dict(label=LABEL[k], n=int(m.sum()), mean=round(float(f[m].mean()) * 100, 2), up=round(float((f[m] > 0).mean()) * 100),
                           worst=round(float(np.quantile(f[m], 0.1)) * 100, 1), share=round(float(m.mean()) * 100)))
    ng, nb = int((sig == 1).sum()), int((sig == -1).sum())
    base = dict(n=int(len(sig)), groups=groups, first=pd.Timestamp(dates[pos[0]]).strftime("%Y-%m") if len(pos) else None,
                last=pd.Timestamp(dates[pos[-1]]).strftime("%Y-%m") if len(pos) else None)
    if ng < MIN_EACH or nb < MIN_EACH or ng + nb < MIN_ALL:
        return dict(base, passed=False, diff=None, p=None, reason="표본 부족(좋음·나쁨 달이 모자람)")
    sel = sig != 0
    diff, p = _boot(sig[sel], f[sel])
    passed = bool(diff > 0 and p is not None and p < 0.10)
    return dict(base, passed=passed, diff=round(diff * 100, 2), p=None if p is None else round(float(p), 3),
                reason=None if passed else "'좋음'인 달의 다음 달 수익률이 '나쁨'인 달보다 뚜렷하게 높지 않음")

# ---------------- 종목별 계산 ----------------
_MKT = {}
def market():
    if "m" not in _MKT:
        g = gl.raw("^GSPC")
        v, st, ddn, rday = oneil(g["Close"].values, g["Volume"].values if "Volume" in g.columns else np.zeros(len(g)))
        _MKT["m"] = pd.DataFrame({"v": v, "st": st, "dd": ddn, "rday": rday}, index=g.index)
        _MKT["vol_since"] = g.index[np.argmax(g["Volume"].values > 0)].strftime("%Y-%m-%d") if "Volume" in g.columns and (g["Volume"] > 0).any() else None
    return _MKT["m"]

def _r(x, k=1):
    return None if x is None or not np.isfinite(x) else round(float(x) * 100, k)

def compute(t):
    c = cf.CFG[t]; Uname = c["U"]; U = gl.build_underlyings()
    idx, s = series_for(t)
    dates = idx.index; px = idx.values
    logp = np.log(s.reindex(dates).values)
    rf = gl.rf_series().reindex(dates).ffill().values
    spx = U["SPX"]["idx"].reindex(dates).ffill().values
    res = {}
    # 1) 오닐
    if cf.CALIB.get(t, "none") in NO_ONEIL:
        res["oneil"] = dict(verdict=None, text="주식이 아닌 종목이라 해당 없음(주식시장 전체 판정)", validation=None)
    else:
        m = market(); mm = m.reindex(dates, method="ffill")
        vv = mm["v"].values.astype(float)
        last = m.iloc[-1]
        if last["st"] == "up":
            txt = f"확인된 상승 · 최근 25거래일 분산일 {int(last['dd'])}개" + (" (압박받는 상승)" if 4 <= last["dd"] <= 5 else "")
        else:
            txt = "조정 국면" + (f" · 반등 시도 {int(last['rday'])}일째(반등 확인일 대기)" if last["rday"] > 0 else " · 반등 시도 없음")
        res["oneil"] = dict(verdict=None if not np.isfinite(last["v"]) else int(last["v"]), text=txt, market=True,
                            dd=int(last["dd"]), state=last["st"], validation=validate(vv, logp, dates))
    # 2) 페이버
    v, r = faber(px, dates)
    res["faber"] = dict(verdict=None if not np.isfinite(v[-1]) else int(v[-1]),
                        text=None if not np.isfinite(r[-1]) else f"10개월 평균보다 {abs(r[-1]) * 100:.1f}% {'위' if r[-1] >= 0 else '아래'} (월말에 확정)",
                        gap_pct=_r(r[-1]), validation=validate(v, logp, dates))
    # 3) 듀얼 모멘텀
    is_b = Uname == "SPX"
    v, r12, t12, b12 = dual(px, rf, spx, is_b)
    if np.isfinite(r12[-1]) and np.isfinite(t12[-1]):
        txt = f"1년 수익 {r12[-1] * 100:+.1f}% · 단기국채 {t12[-1] * 100:.1f}%" + ("" if is_b or not np.isfinite(b12[-1]) else f" · S&P500 {b12[-1] * 100:+.1f}%")
    else: txt = None
    res["dual"] = dict(verdict=None if not np.isfinite(v[-1]) else int(v[-1]), text=txt, r12=_r(r12[-1]), tbill=_r(t12[-1]), spx=None if is_b else _r(b12[-1]),
                       validation=validate(v, logp, dates))
    # 4) 터틀
    v, since, hi, lo = turtle(px)
    if np.isfinite(v[-1]):
        d0 = dates[since[-1]].strftime("%Y-%m-%d"); st = int(v[-1])
        txt = {1: f"상승 추세 ({d0} 55일 최고가 돌파)", -1: f"하락 추세 ({d0} 55일 최저가 이탈)",
               0: f"추세 없음 ({d0}부터) · 55일 최고가까지 {(hi[-1] / px[-1] - 1) * 100:+.1f}%"}[st]
    else: txt = None
    res["turtle"] = dict(verdict=None if not np.isfinite(v[-1]) else int(v[-1]), text=txt, validation=validate(v, logp, dates))
    items = []
    for k, title, who, desc in ITEMS:
        x = res[k]; va = x.get("validation") or None
        items.append(dict(id=k, title=title, who=who, desc=desc, verdict=x["verdict"], label=LABEL.get(x["verdict"]) if x["verdict"] is not None else "해당 없음",
                          text=x["text"], validated=bool(va and va.get("passed")), validation=va,
                          **{kk: vv for kk, vv in x.items() if kk not in ("verdict", "text", "validation")}))
    L = int(cf.LEVN.get(t, 1))
    return dict(asof=dates[-1].strftime("%Y-%m-%d"), items=items, synthetic=L != 1, leverage=L, underlying=Uname)

def run():
    out = {}
    for t in cf.ORDER:
        if not os.path.exists(f"{S.DATA}/yf_{t}.csv"): continue
        try: out[t] = compute(t)
        except Exception as ex: out[t] = dict(items=None, reason="계산 실패: " + repr(ex)[:80])
    try: market(); out["_market"] = dict(volume_since=_MKT.get("vol_since"))
    except Exception: pass
    json.dump(out, open(os.path.join(S.OUT, "legends.json"), "w"), ensure_ascii=False, indent=1, default=float)
    return out

if __name__ == "__main__":
    o = run()
    print("market volume since", (o.get("_market") or {}).get("volume_since"))
    for t, v in o.items():
        if t.startswith("_"): continue
        if not v.get("items"): print(t, v.get("reason")); continue
        print(t, v["asof"])
        for it in v["items"]:
            va = it.get("validation") or {}
            gs = " | ".join(f"{g['label']} n{g['n']} {g['mean']:+.2f}% up{g['up']}" for g in va.get("groups", []))
            print("   %-6s %-4s %-3s diff %s p %s %s | %s | %s" % (it["id"], it["label"], "통과" if it["validated"] else "--", va.get("diff"), va.get("p"),
                                                          va.get("first"), gs, it.get("text")))
