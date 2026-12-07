"""통화가 싼지 비싼지: BIS 광의 실질실효환율(REER)과, 원화 기준 '통화 가격 위치'(1 = 쌈 ~ 10 = 비쌈).

[자료] BIS 실질실효환율(광의 64개국, 월평균, 2020년 평균 = 100).
100은 기준 연도일 뿐 '적정 가치'가 아니다. 그래서 받아 둔 기간(1994년~) 평균과도 함께 견준다.
100에서 ±2 안이면 '100 근처'로 적는다(소수점 차이로 싸다·비싸다를 가르지 않으려고).

[통화 가격 위치] 아래 규칙은 실제 자료로 결과를 보기 전에 정했다(2026-12-08). 결과를 보고 바꾸지 않는다.
  재료  q = log(그 통화의 REER / 원화의 REER). 원화에 견준 그 통화의 실질 가치. 재료는 이것 하나뿐이다.
  점수  q의 확장 백분위(그 달까지의 자기 과거만, 자기 포함)를 10등분. 첫 점수까지 60개월이 필요하다.
  시차  m월 REER은 m+1월에 공표된다. 그래서 m월 점수는 m+1월 말 환율에서 시작하는 변화와 짝짓는다.
  대상  그 통화 1단위의 원화 값(FRED 일별 환율의 월말 값)이 36개월 뒤 몇 % 변했나. 12개월 뒤는 참고로만 싣는다.
  통과  표본 120개월 이상, 낮은 점수(1~3) 뒤 36개월 평균 변화가 높은 점수(8~10) 뒤보다 크고,
        36개월 블록 부트스트랩 한쪽 p < 0.10, 순위상관 < 0. (ETF 가격 위치 점수 core/score.py와 같은 방식)
  통과하지 못한 통화는 화면에 '참고만'으로 표시한다.
한계: 검증 기간(1998년~)에 큰 사건은 외환위기 뒤와 2008년 금융위기 정도라, 통과했더라도 믿을 수 있는 정도는 낮게 본다.
BIS는 과거 값을 고쳐 내므로 지금 받은 과거 값이 그때 알려진 값과 조금 다를 수 있다. 다섯 통화 모두 원화가 공통이라 서로 독립된 검증이 아니다. 실질실효환율이 평균으로 돌아가는 데는 몇 년이 걸리고, 돌아가지 않을 수도 있다."""
import os
import numpy as np, pandas as pd
from .. import settings as S
from .load import fred

AREAS = [("USA", "미국", "달러"), ("EA20", "유로존", "유로"), ("JPN", "일본", "엔"), ("CHN", "중국", "위안"), ("KOR", "한국", "원"), ("GBR", "영국", "파운드")]
FX = {"EA20": ("DEXUSEU", True), "JPN": ("DEXJPUS", False), "CHN": ("DEXCHUS", False), "GBR": ("DEXUSUK", True)}   # True: 1단위당 달러
UNIT = {"JPN": 100}       # 화면에는 100엔당 원으로
BASE = "KOR"
NEAR = 2.0
MIN_OBS = 60
LAG, H1, H3, BLOCK = 1, 12, 36, 36
GROUPS = [(1, 3), (4, 7), (8, 10)]
STALE_DAYS = 120

def load_reer():
    f = os.path.join(S.DATA, "bis_reer.csv")
    if not os.path.exists(f): return {}
    b = pd.read_csv(f); out = {}
    for a, g in b.groupby("area"):
        s = pd.Series(pd.to_numeric(g["OBS_VALUE"], errors="coerce").values, index=pd.to_datetime(g["TIME_PERIOD"]) + pd.offsets.MonthEnd(0)).sort_index().dropna()
        s = s[~s.index.duplicated(keep="last")].loc[:S.ASOF]
        if len(s): out[a] = s
    return out

def krw_per(area):
    """그 통화 1단위의 원화 값, 월말. 끝나지 않은 달은 뺀다."""
    k = fred("DEXKOUS")
    if k is None: return None
    if area == "USA": s = k
    else:
        sid, usd_per_unit = FX[area]; x = fred(sid)
        if x is None: return None
        d = pd.concat([k, x], axis=1, join="inner").dropna()
        s = d.iloc[:, 0] * d.iloc[:, 1] if usd_per_unit else d.iloc[:, 0] / d.iloc[:, 1]
    s = s[s > 0]
    return s

def _exp_pct(x, min_obs):
    x = np.asarray(x, float); out = np.full(len(x), np.nan)
    for j in range(len(x)):
        if j + 1 >= min_obs: out[j] = float((x[:j + 1] <= x[j]).mean())
    return out

def _boot_p(sc, f, reps=2000, block=BLOCK, seed=5):
    """낮은 점수(1~3) − 높은 점수(8~10) 평균 변화 차이와, 그 차이가 0 이하일 부트스트랩 비율."""
    lo = sc <= 3; hi = sc >= 8
    if lo.sum() < 12 or hi.sum() < 12: return None, None
    diff = float(f[lo].mean() - f[hi].mean())
    rng = np.random.default_rng(seed); n = len(f); nb = int(np.ceil(n / block)); bad = 0; ok = 0
    for _ in range(reps):
        st = rng.integers(0, n, nb)
        ii = (st[:, None] + np.arange(block)[None, :]).ravel()[:n] % n
        s2 = sc[ii]; f2 = f[ii]; l2 = s2 <= 3; h2 = s2 >= 8
        if l2.sum() < 3 or h2.sum() < 3: continue
        ok += 1; bad += (f2[l2].mean() - f2[h2].mean()) <= 0
    return diff, (bad / ok if ok else None)

def table(rx, rk, fx):
    """월마다 점수와 그 뒤 원화 기준 변화."""
    d = pd.concat([rx, rk], axis=1, join="inner").dropna()
    q = np.log(d.iloc[:, 0] / d.iloc[:, 1])
    pct = _exp_pct(q.values, MIN_OBS)
    score = np.clip(np.ceil(pct * 10 - 1e-9), 1, 10)
    out = pd.DataFrame({"q": q.values, "pct": pct, "score": score}, index=q.index)
    out["fwd1"] = np.nan; out["fwd3"] = np.nan
    if fx is not None and len(fx):
        m = fx.resample("ME").last()
        m = m[m.index <= S.ASOF]                      # 끝나지 않은 달 제외
        m = m.reindex(pd.date_range(min(m.index[0], q.index[0]), max(m.index[-1], q.index[-1]), freq="ME"))
        start = m.shift(-LAG)
        for h, col in ((H1, "fwd1"), (H3, "fwd3")):
            out[col] = (m.shift(-(LAG + h)) / start - 1).reindex(q.index).values
    return out

def validate(df):
    d = df.dropna(subset=["score", "fwd3"])
    if len(d) < 120: return dict(passed=False, reason="표본 부족", n=int(len(d)))
    sc = d["score"].values; f = d["fwd3"].values
    groups = []
    for a, b in GROUPS:
        g = d[(sc >= a) & (sc <= b)]
        if not len(g): continue
        g1 = g["fwd1"].dropna()
        groups.append(dict(label=f"{a}~{b}", n=int(len(g)), mean3=round(float(g["fwd3"].mean()) * 100, 1), median3=round(float(g["fwd3"].median()) * 100, 1),
                           up3=round(float((g["fwd3"] > 0).mean()) * 100), mean1=None if len(g1) < 12 else round(float(g1.mean()) * 100, 1)))
    diff, p = _boot_p(sc, f)
    rho = float(pd.Series(sc).corr(pd.Series(f), method="spearman"))
    if not np.isfinite(rho): rho = 0.0
    passed = bool(diff is not None and diff > 0 and p is not None and p < 0.10 and rho < 0)
    return dict(passed=passed, n=int(len(d)), first=d.index[0].strftime("%Y-%m"), last=d.index[-1].strftime("%Y-%m"), groups=groups,
                diff_low_high=None if diff is None else round(diff * 100, 1), p=None if p is None else round(float(p), 3), spearman=round(rho, 3),
                reason=None if passed else ("표본 부족" if diff is None else "점수대별 3년 뒤 변화의 차이가 통계적으로 뚜렷하지 않음"))

def build(warn=None):
    warn = [] if warn is None else warn
    R = load_reer()
    if not R: return None
    areas = []
    for a, nm, cur in AREAS:
        s = R.get(a)
        if s is None or len(s) < 24: areas.append(dict(area=nm, cur=cur, missing=True)); continue
        v = float(s.iloc[-1]); avg = float(s.mean())
        if (S.ASOF - s.index[-1]).days > STALE_DAYS: warn.append(f"실질실효환율 {nm}: 최신 값이 {s.index[-1].strftime('%Y-%m')}에서 멈춤")
        areas.append(dict(area=nm, cur=cur, v=round(v, 1), ref=s.index[-1].strftime("%Y-%m"), vs100=round(v - 100, 1), avg=round(avg, 1), since=int(s.index[0].year),
                          vs_avg=round((v / avg - 1) * 100, 1), pct=round(float((s <= v).mean()) * 100),
                          label="비쌈" if v >= 100 + NEAR else "쌈" if v <= 100 - NEAR else "100 근처",
                          series=[[d.strftime("%Y-%m"), round(float(x), 1)] for d, x in s.items()]))
    pos = []
    rk = R.get(BASE)
    for a, nm, cur in AREAS:
        if a == BASE or rk is None or a not in R: continue
        try:
            fx = krw_per(a); df = table(R[a], rk, fx)
            h = df.dropna(subset=["score"])
            if not len(h): pos.append(dict(area=nm, cur=cur, score=None, reason="과거 기록이 짧아 계산 불가")); continue
            last = h.iloc[-1]; u = UNIT.get(a, 1)
            row = dict(area=nm, cur=cur, score=int(last["score"]), pct=round(float(last["pct"]) * 100), ref=h.index[-1].strftime("%Y-%m"),
                       rel_vs_avg=round(float(np.expm1(last["q"] - df["q"].mean())) * 100, 1), since=int(df.index[0].year), validation=validate(df))
            # 지금 점수가 속한 점수대가 과거에 어땠는지(화면에서 점수 옆에 그대로 보여 준다)
            for ga, gb in GROUPS:
                if ga <= row["score"] <= gb:
                    hit = [x for x in row["validation"].get("groups", []) if x["label"] == f"{ga}~{gb}"]
                    if hit: row["cur_group"] = hit[0]
            if fx is not None and len(fx):
                row.update(krw=round(float(fx.iloc[-1]) * u, 2 if float(fx.iloc[-1]) * u < 100 else 1), krw_unit=u, krw_ref=fx.index[-1].strftime("%Y-%m-%d"))
            pos.append(row)
        except Exception as ex:
            pos.append(dict(area=nm, cur=cur, score=None, reason="계산 실패: " + type(ex).__name__))
    return dict(areas=areas, pos=pos, base_note="2020년 평균 = 100", source="BIS 실질실효환율(광의 64개국, 월평균)", near=NEAR,
                rule=dict(min_months=MIN_OBS, horizon_months=H3, lag_months=LAG, block_months=BLOCK, p_max=0.10))
