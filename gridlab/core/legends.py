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
  통과하지 못한 판정도 숨기지 않고 '참고만'으로 표시한다.

2차 검증 '쉬어 가기'(2026-12-08 추가. 기준 전문은 docs/legends_validation_v2.md, 실제 자료로 돌리기 전에 저장소에 먼저 올렸다):
  위 규칙의 숫자는 하나도 바꾸지 않는다. 바꾼 것은 '무엇을 시험하느냐'다. 이 규칙들은 다음 달 수익을 맞히려는 게 아니라 나쁜 구간을 피하려는 것이므로
  "판정이 '나쁨'인 달에 쉬었다면(단기국채), 같은 만큼 아무 때나 쉰 것보다 위험 대비 수익이 뚜렷이 좋았는가"를 본다.
  - 매달 마지막 거래일의 판정이 '나쁨'이면 그다음 한 달은 단기국채, 아니면(좋음·중립) 그 종목을 들고 있는다. 판정 다음 날 종가에 갈아탄다(하루 늦게).
    갈아탈 때마다 0.2%를 비용으로 뺀다.
  - 위험 대비 수익 = 달마다 단기국채를 뺀 수익의 평균 ÷ 표준편차(샤프 비율).
  - 비교 대상(우연): 같은 판정 순서를 14개월 이상 어긋나게 밀어 붙인 모든 경우(쉰 달 수와 뭉친 모양은 같고 시점만 무관).
    p = (그 가운데 샤프 비율이 실제 이상인 경우 + 1) / (경우 수 + 1).
  - 통과 = ① 모든 칸의 p를 한꺼번에 놓고 벤자미니-호크버그 10% 기준을 넘고(여러 칸을 보면 우연히 통과하는 칸이 생기는 것을 막음),
           ② 기간을 앞뒤 절반으로 나눠도 양쪽 모두에서 어긋나게 민 경우들의 중간보다 낫고(각 p < 0.5),
           ③ 샤프 비율이 그냥 들고 있을 때보다 낮지 않을 것. 셋 다 만족해야 한다.
  - 120개월 이상, '나쁨'인 달과 아닌 달이 각각 24개월 이상이어야 판정한다(모자라면 '표본 부족').
  - 최대 낙폭·연 수익률은 화면에 보여 주기만 하고 통과 판정에는 쓰지 않는다. (처음에는 최대 낙폭으로 판정하려 했으나, 아무 구조 없는 가짜 가격에서도
    '내린 뒤에 쉬는' 규칙은 낙폭이 저절로 줄어 통과가 지나치게 잦았다. 실제 자료를 보기 전에 가짜 자료 시험에서 확인하고 바꿨다.)
  종합 판정(2026-12-08 추가): 그 종목에 해당하는 규칙들의 (좋음 수 − 나쁨 수)가 +2 이상이면 좋음, −2 이하면 나쁨, 그 밖은 중립. 가중치·맞춤 없음.
  1차 검증(다음 달 수익)은 같은 10% 여러 칸 보정까지 넘은 칸만 '뚜렷함'으로 적는다(ret_ok). 화면 줄의 통과 표시는 2차 검증만 따른다.
  2026-12-08 실제 결과를 본 뒤 고친 것(검증 계산과 무관, docs 8절에 적음): 오닐 줄의 '지금' 판정을 종목 날짜에 맞춤, 결과 파일을 한 번에 바꿔 쓰기,
  실패했을 때 화면에 나가는 글."""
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
# 2차 검증(쉬어 가기) 상수. 실제 자료 결과를 보기 전에 정했다(docs/legends_validation_v2.md). 결과를 보고 바꾸지 않는다.
ASIDE_COST = 0.002             # 갈아탈 때마다 빼는 비용(한 방향 0.2%)
ASIDE_GAP = 14                 # 판정 순서를 어긋나게 밀 때 건너뛰는 최소 달 수(판정이 돌아보는 12개월과 겹치지 않게)
BH_Q = 0.10                    # 여러 칸 보정(벤자미니-호크버그) 기준
HALF_P = 0.5                   # 앞뒤 절반 각각에서 넘어야 하는 선(어긋나게 민 경우들의 중간보다 나음)
NET_GOOD, NET_BAD = 2, -2      # 종합 판정: 좋음 수 − 나쁨 수

ITEMS = [
    ("oneil", "시장 방향", "윌리엄 오닐", "S&P500의 분산일(거래량 실린 하락) 개수와 반등 확인일로 지금 주식시장이 상승 국면인지 봅니다."),
    ("faber", "10개월 평균선", "멥 페이버", "월말 가격이 10개월 평균보다 위면 추세가 살아 있다고 봅니다. 큰 하락장을 피하는 규칙으로 알려졌습니다."),
    ("dual", "듀얼 모멘텀", "게리 안토나치", "최근 1년 수익이 단기국채 이자보다 나은지, S&P500보다도 나은지 봅니다."),
    ("turtle", "신고가 돌파", "제시 리버모어·터틀", "55거래일 최고가를 넘으면 상승 추세, 55거래일 최저가를 깨면 하락 추세로 봅니다."),
]
ALL_ITEM = ("all", "종합 판정", "네 규칙 다수결", "해당하는 규칙 가운데 좋음이 나쁨보다 둘 이상 많으면 좋음, 나쁨이 둘 이상 많으면 나쁨, 그 밖은 중립입니다. 규칙마다 같은 한 표입니다.")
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

def consensus(vs):
    """해당 규칙들의 날마다 판정(배열 목록) → (종합 판정, 좋음 수 − 나쁨 수). 하나라도 계산 불가인 날은 NaN."""
    M = np.vstack([np.asarray(v, float) for v in vs]); ok = np.isfinite(M).all(axis=0)
    net = (M == 1).sum(axis=0) - (M == -1).sum(axis=0)
    v = np.where(net >= NET_GOOD, 1.0, np.where(net <= NET_BAD, -1.0, 0.0)); v[~ok] = np.nan
    return v, net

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
    return diff, (bad / ok if ok else None), (bad, ok)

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
    diff, p, (nbad, nok) = _boot(sig[sel], f[sel])
    passed = bool(diff > 0 and p is not None and p < 0.10)
    return dict(base, passed=passed, diff=round(diff * 100, 2), p=None if p is None else round(float(p), 3),
                p_adj=None if p is None else (nbad + 1) / (nok + 1),          # 여러 칸 보정에 쓰는 값(0이 나오지 않게 1을 더함)
                reason=None if passed else "'좋음'인 달의 다음 달 수익률이 '나쁨'인 달보다 뚜렷하게 높지 않음")

# ---------------- 검증 2: 쉬어 가기 (기준은 docs/legends_validation_v2.md. 실제 자료 결과를 보기 전에 정했다) ----------------
SHORT = "표본 부족(달 수나 '나쁨'인 달이 모자람)"
WHY_BH = "'나쁨'일 때 쉰 결과가, 같은 만큼 아무 때나 쉰 경우와 뚜렷이 구별되지 않음"
WHY_HALF = "기간을 앞뒤 절반으로 나누면 한쪽에서는 효과가 보이지 않음"
WHY_HOLD = "쉬어 간 쪽의 위험 대비 수익이 그냥 들고 있을 때보다 낮았음"

def _sharpe_rows(E, ra, rc):
    """E: (경우 수, 달 수) 그 달에 들고 있으면 True, 쉬면 False. ra·rc: 달마다 종목·단기국채 수익률. → 줄마다 샤프 비율(연율).
    갈아탄 달에는 비용을 뺀다."""
    R = np.where(E, ra[None, :], rc[None, :])
    R[:, 1:] = np.where(E[:, 1:] != E[:, :-1], (1 + R[:, 1:]) * (1 - ASIDE_COST) - 1, R[:, 1:])
    x = R - rc[None, :]; sd = x.std(axis=1, ddof=1)
    return np.where(sd > 0, x.mean(axis=1) / np.where(sd > 0, sd, 1.0) * np.sqrt(12), -np.inf)

def _shift_p(e, ra, rc):
    """e: 달마다 들고 있음 여부. 실제 순서의 샤프 비율과, 순서를 ASIDE_GAP달 이상 어긋나게 민 모든 경우의 샤프 비율.
    → (실제 값, 민 경우들의 값 배열, 그 가운데 실제 이상인 수)"""
    B = len(e); ks = np.arange(ASIDE_GAP, B - ASIDE_GAP + 1)
    obs = float(_sharpe_rows(e[None, :], ra, rc)[0])
    null = _sharpe_rows(e[(np.arange(B)[None, :] - ks[:, None]) % B], ra, rc)
    return obs, null, int((null >= obs - 1e-12).sum())

def _path(e_day, la, lc, first):
    """날마다 들고 있음 여부 → (최대 낙폭 비율, 연 복리 수익률). 갈아탄 달의 첫날에 비용을 뺀다. 화면에 보여 주는 숫자일 뿐 통과 판정에는 쓰지 않는다."""
    lr = np.where(e_day, la, lc)
    f = first[1:]; lr[f] += np.where(e_day[f] != e_day[f - 1], np.log1p(-ASIDE_COST), 0.0)
    w = np.cumsum(lr); peak = np.maximum(np.maximum.accumulate(w), 0.0)              # 시작 자산(로그 0)도 고점으로 친다
    return float(-np.expm1((w - peak).min())), float(np.expm1(w[-1] * 252.0 / len(w)))

def aside(verdict, logp, rf, dates):
    """쉬어 가기 검증. verdict: 날마다 판정(NaN 가능), logp: 같은 날짜의 그 종목 로그가격, rf: 단기국채 연 이자율(소수).
    월말 판정이 '나쁨'이면 다음 달은 단기국채, 아니면 그 종목(판정 다음 날 종가에 갈아탐).
    여기서는 칸 하나의 숫자만 낸다. 여러 칸 보정(bh)과 최종 통과(passed)는 finalize()가 모든 칸을 모아 채운다."""
    logp = np.asarray(logp, float); rf = np.asarray(rf, float); n = len(logp)
    dates = pd.DatetimeIndex(dates); pos = month_ends(dates); nb = len(pos) - 2
    base = dict(n=0, passed=False, bh=None, p=None, p_raw=None)
    if nb < 1: return dict(base, reason=SHORT)
    la_all = np.full(n, np.nan); la_all[1:] = np.diff(logp)
    lc_all = np.full(n, np.nan); lc_all[1:] = np.log1p(rf[:-1] / 252.0)                  # 전날 이자율로 하루치 이자
    cb = np.concatenate([[0], np.cumsum(~(np.isfinite(la_all) & np.isfinite(lc_all)))])
    lo = pos[:nb] + 2; hi = pos[1:nb + 1] + 2                                             # 달 b에 들고 있는 날: lo[b] ≤ d < hi[b] (판정 이틀 뒤 수익부터)
    sig = np.asarray(verdict, float)[pos[:nb]]
    okb = np.isfinite(sig) & ((cb[hi] - cb[lo]) == 0)
    inv = np.flatnonzero(~okb); b0 = int(inv[-1]) + 1 if len(inv) else 0                  # 판정·가격·이자율이 끊김 없이 있는 구간만
    B = nb - b0
    if B < MIN_ALL: return dict(base, n=int(max(B, 0)), reason=SHORT)
    sig = sig[b0:]; lo = lo[b0:]; hi = hi[b0:]
    e = sig != -1; n_out = int((~e).sum())
    d0 = int(lo[0]); la = la_all[d0:int(hi[-1])]; lc = lc_all[d0:int(hi[-1])]
    blk = np.repeat(np.arange(B), hi - lo); first = lo - d0
    info = dict(n=int(B), first=dates[pos[b0]].strftime("%Y-%m"), last=dates[pos[b0 + B - 1]].strftime("%Y-%m"), out_share=round(n_out / B * 100))
    if n_out < MIN_EACH or B - n_out < MIN_EACH: return dict(base, **info, reason=SHORT)
    ra = np.expm1(np.bincount(blk, weights=la, minlength=B)); rc = np.expm1(np.bincount(blk, weights=lc, minlength=B))
    sh, null, better = _shift_p(e, ra, rc)
    p = (better + 1) / (len(null) + 1)
    sh_hold = float(_sharpe_rows(np.ones((1, B), bool), ra, rc)[0])
    half_p = []
    for a, b in ((0, B // 2), (B // 2, B)):                                               # 앞 절반, 뒤 절반 따로
        _, nl, bt = _shift_p(e[a:b], ra[a:b], rc[a:b])
        half_p.append((bt + 1) / (len(nl) + 1))
    mdd, cagr = _path(e[blk], la, lc, first); mdd_h, cagr_h = _path(np.ones(len(la), bool), la, lc, first)
    pc = lambda x, k=1: round(float(x) * 100, k)
    return dict(info, p=round(p, 4), p_raw=p, shifts=int(len(null)), better=better,
                switches_per_year=round(float((e[1:] != e[:-1]).sum()) / (len(la) / 252.0), 1),
                rule=dict(sharpe=round(sh, 2), mdd=pc(mdd, 2), cagr=pc(cagr)), hold=dict(sharpe=round(sh_hold, 2), mdd=pc(mdd_h, 2), cagr=pc(cagr_h)),
                random_sharpe=round(float(np.median(null)), 2),
                half_p=[round(x, 3) for x in half_p], halves_ok=bool(all(x < HALF_P for x in half_p)), hold_ok=bool(sh >= sh_hold),
                bh=None, passed=False, reason=None)

def bh(ps, q):
    """벤자미니-호크버그. ps: p값 목록(None = 판정 불가, 셈에서 뺌) → 통과 여부 목록."""
    idx = [i for i, x in enumerate(ps) if x is not None]; m = len(idx); out = [False] * len(ps)
    order = sorted(idx, key=lambda i: ps[i]); kmax = 0
    for r, i in enumerate(order, 1):
        if ps[i] <= r * q / m: kmax = r
    for i in order[:kmax]: out[i] = True
    return out

def finalize(out):
    """모든 종목의 모든 칸을 한꺼번에 놓고 여러 칸 보정을 한 뒤, 칸마다 최종 통과 여부를 채운다."""
    items = [it for t, v in out.items() if not t.startswith("_") and v.get("items") for it in v["items"]]
    ds = [it.get("aside") or {} for it in items]
    for it, d, ok in zip(items, ds, bh([d.get("p_raw") for d in ds], BH_Q)):
        if d.get("p_raw") is not None:
            d["bh"] = bool(ok); d["passed"] = bool(ok and d["halves_ok"] and d["hold_ok"])
            d["reason"] = None if d["passed"] else (WHY_BH if not ok else WHY_HALF if not d["halves_ok"] else WHY_HOLD)
        it["validated"] = bool(d.get("passed"))
    vs = [it.get("validation") or {} for it in items]
    for it, v, ok in zip(items, vs, bh([v.get("p_adj") for v in vs], BH_Q)):
        if v.get("p_adj") is not None: v["bh"] = bool(ok)
        it["ret_ok"] = bool(v.get("passed") and v.get("bh"))
    return out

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
    res = {}; daily = {}
    def both(v):                                      # 1차(다음 달 수익)와 2차(쉬어 가기) 검증
        return dict(validation=validate(v, logp, dates), aside=aside(v, logp, rf, dates))
    # 1) 오닐
    if cf.CALIB.get(t, "none") in NO_ONEIL:
        res["oneil"] = dict(verdict=None, text="주식이 아닌 종목이라 해당 없음(주식시장 전체 판정)", validation=None, aside=None)
    else:
        m = market(); mm = m.reindex(dates, method="ffill")
        vv = mm["v"].values.astype(float); daily["oneil"] = vv
        last = mm.iloc[-1]                             # 종목의 마지막 날짜에 맞춘 판정(종합 판정이 세는 값과 같게)
        if last["st"] == "up":
            txt = f"확인된 상승 · 최근 25거래일 분산일 {int(last['dd'])}개" + (" (압박받는 상승)" if 4 <= last["dd"] <= 5 else "")
        else:
            txt = "조정 국면" + (f" · 반등 시도 {int(last['rday'])}일째(반등 확인일 대기)" if last["rday"] > 0 else " · 반등 시도 없음")
        res["oneil"] = dict(verdict=None if not np.isfinite(last["v"]) else int(last["v"]), text=txt, market=True,
                            dd=int(last["dd"]), state=last["st"], **both(vv))
    # 2) 페이버
    v, r = faber(px, dates); daily["faber"] = v
    res["faber"] = dict(verdict=None if not np.isfinite(v[-1]) else int(v[-1]),
                        text=None if not np.isfinite(r[-1]) else f"10개월 평균보다 {abs(r[-1]) * 100:.1f}% {'위' if r[-1] >= 0 else '아래'} (월말에 확정)",
                        gap_pct=_r(r[-1]), **both(v))
    # 3) 듀얼 모멘텀
    is_b = Uname == "SPX"
    v, r12, t12, b12 = dual(px, rf, spx, is_b); daily["dual"] = v
    if np.isfinite(r12[-1]) and np.isfinite(t12[-1]):
        txt = f"1년 수익 {r12[-1] * 100:+.1f}% · 단기국채 {t12[-1] * 100:.1f}%" + ("" if is_b or not np.isfinite(b12[-1]) else f" · S&P500 {b12[-1] * 100:+.1f}%")
    else: txt = None
    res["dual"] = dict(verdict=None if not np.isfinite(v[-1]) else int(v[-1]), text=txt, r12=_r(r12[-1]), tbill=_r(t12[-1]), spx=None if is_b else _r(b12[-1]),
                       **both(v))
    # 4) 터틀
    v, since, hi, lo = turtle(px); daily["turtle"] = v
    if np.isfinite(v[-1]):
        d0 = dates[since[-1]].strftime("%Y-%m-%d"); st = int(v[-1])
        txt = {1: f"상승 추세 ({d0} 55일 최고가 돌파)", -1: f"하락 추세 ({d0} 55일 최저가 이탈)",
               0: f"추세 없음 ({d0}부터) · 55일 최고가까지 {(hi[-1] / px[-1] - 1) * 100:+.1f}%"}[st]
    else: txt = None
    res["turtle"] = dict(verdict=None if not np.isfinite(v[-1]) else int(v[-1]), text=txt, **both(v))
    # 5) 종합: 해당하는 규칙들의 다수결
    keys = [k for k, *_ in ITEMS if k in daily]
    v, net = consensus([daily[k] for k in keys])
    if np.isfinite(v[-1]):
        cnt = {x: int(sum(daily[k][-1] == x for k in keys)) for x in (1, 0, -1)}
        res["all"] = dict(verdict=int(v[-1]), text=f"좋음 {cnt[1]} · 중립 {cnt[0]} · 나쁨 {cnt[-1]}", net=int(net[-1]), rules=len(keys), **both(v))
    else:
        res["all"] = dict(verdict=None, text=None, rules=len(keys), **both(v))
    items = []
    for k, title, who, desc in ITEMS + [ALL_ITEM]:
        x = res[k]; va = x.get("validation") or None
        if k == "all" and len(keys) != len(ITEMS): who = {3: "세 규칙 다수결", 2: "두 규칙 다수결"}.get(len(keys), who)
        items.append(dict(id=k, title=title, who=who, desc=desc, verdict=x["verdict"], label=LABEL.get(x["verdict"]) if x["verdict"] is not None else "해당 없음",
                          text=x["text"], validated=False, ret_ok=False, validation=va, aside=x.get("aside") or None,
                          **{kk: vv for kk, vv in x.items() if kk not in ("verdict", "text", "validation", "aside")}))
    L = int(cf.LEVN.get(t, 1))
    return dict(asof=dates[-1].strftime("%Y-%m-%d"), items=items, synthetic=L != 1, leverage=L, underlying=Uname)

def run():
    out = {}
    for t in cf.ORDER:
        if not os.path.exists(f"{S.DATA}/yf_{t}.csv"): continue
        try: out[t] = compute(t)
        except Exception as ex:
            print("legends failed", t, repr(ex)[:200])    # 자세한 까닭은 실행 기록에만
            out[t] = dict(items=None, reason="이번 계산에서 판정을 만들지 못했습니다")
    finalize(out)
    cells = [it for t, v in out.items() if not t.startswith("_") and v.get("items") for it in v["items"]]
    A = lambda it: it.get("aside") or {}; V = lambda it: it.get("validation") or {}
    out["_summary"] = dict(
        aside=dict(tested=sum(1 for it in cells if A(it).get("p_raw") is not None), passed=sum(1 for it in cells if it.get("validated")),
                   bh=sum(1 for it in cells if A(it).get("bh")), raw10=sum(1 for it in cells if (A(it).get("p_raw") or 1) < 0.10)),
        ret=dict(tested=sum(1 for it in cells if V(it).get("p_adj") is not None), passed=sum(1 for it in cells if it.get("ret_ok")),
                 raw10=sum(1 for it in cells if V(it).get("passed"))))
    try: market(); out["_market"] = dict(volume_since=_MKT.get("vol_since"))
    except Exception: pass
    f = os.path.join(S.OUT, "legends.json")               # 쓰다 만 파일을 다음 단계가 읽지 않게 한 번에 바꿔 놓는다
    with open(f + ".tmp", "w") as fh: json.dump(out, fh, ensure_ascii=False, indent=1, default=float)
    os.replace(f + ".tmp", f)
    return out

if __name__ == "__main__":
    o = run()
    print("market volume since", (o.get("_market") or {}).get("volume_since"))
    print("summary", json.dumps(o.get("_summary"), ensure_ascii=False))
    for t, v in o.items():
        if t.startswith("_"): continue
        if not v.get("items"): print(t, v.get("reason")); continue
        print(t, v["asof"])
        for it in v["items"]:
            va = it.get("validation") or {}; d = it.get("aside") or {}
            gs = " | ".join(f"{g['label']} n{g['n']} {g['mean']:+.2f}% up{g['up']}" for g in va.get("groups", []))
            print("   %-6s %-5s 수익 %-3s diff %s p %s %s | %s | %s" % (it["id"], it["label"], "통과" if it.get("ret_ok") else "--", va.get("diff"), va.get("p"),
                                                                 va.get("first"), gs, it.get("text")))
            if d.get("p_raw") is None: print("          쉬어가기 --  %s (n %s)" % (d.get("reason"), d.get("n"))); continue
            print("          쉬어가기 %-3s p %.4f (%d/%d) bh %s 절반 %s 보유이상 %s | 샤프 %s→%s (우연 %s) 낙폭 %s→%s 연수익 %s→%s | 쉼 %s%% 갈아탐 %s/년 %s~%s n%s" % (
                "통과" if it.get("validated") else "--", d["p_raw"], d["better"], d["shifts"], d["bh"], d["half_p"], d["hold_ok"],
                d["hold"]["sharpe"], d["rule"]["sharpe"], d["random_sharpe"], d["hold"]["mdd"], d["rule"]["mdd"], d["hold"]["cagr"], d["rule"]["cagr"],
                d["out_share"], d["switches_per_year"], d["first"], d["last"], d["n"]))
