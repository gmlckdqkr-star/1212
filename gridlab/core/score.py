"""가격 위치 점수 (1 = 자기 과거에 비해 쌈 ~ 10 = 비쌈)와 그 과거 검증.

점수는 과거 어느 날에도 '그날까지의 자료만으로' 똑같이 계산할 수 있는 두 가지로만 만든다(그래야 검증할 수 있다).
  (가) 적정가 괴리: 화면의 '적정가'와 같은 여섯 방법(추세회귀 전체·15년, 체류중앙값 1년·3년, 200일 로그평균, 52주 기하중간)의 중앙값 대비 현재 위치
  (나) 3년 고점 대비 하락폭
각각을 '그날까지의 자기 과거 중 몇 %가 지금보다 낮았나'(확장 백분위)로 바꿔 평균하고, 그 평균을 다시 확장 백분위로 바꿔 10등분한다.
바닥·고점 확률은 과거 매 시점에 다시 계산할 수 없어 점수에 넣지 않는다(화면에서 따로 보여 준다).

검증: 월말마다 점수와 그 뒤 1년(252거래일) 수익률을 짝지어, 점수대별 평균·중앙값·오른 비율을 낸다.
통과 기준(미리 정함): 낮은 점수(1~3)의 1년 뒤 평균 수익률이 높은 점수(8~10)보다 높고, 우연일 가능성 p < 0.10, 순위상관 < 0.
p는 '구조 없는 가짜 가격'과 견줘서 잰다(score_null.path_null: 일별 수익률을 63거래일 묶음으로 순서만 섞은 가격 1,000개에서 같은 차이가 나오는 비율).
  처음에는 (점수, 수익률) 짝을 12개월 묶음으로 다시 뽑는 부트스트랩 p를 썼는데, 아무 관계 없는 가짜 가격도 약 20%가 통과해서(적어 둔 10%의 두 배)
  2026-12-08에 바꿨다(docs/country_validation_result.md). 옛 p는 참고용으로 p_pairs에 남긴다.
  가짜 가격 1,000개는 무거워서, 검증 표본(개월 수·기간·차이)이 지난 실행과 같으면 지난 p를 그대로 쓴다(대개 한 달에 한 번만 다시 계산).
레버리지 종목은 기초지수 수익률로 만든 '닮은꼴 계열'(일일 배수·비용 반영)로 길게 검증한다."""
import os, json
import numpy as np, pandas as pd
from .. import settings as S
from . import gridlib as gl, config as cf
from .backtest import synth_lev

MIN_DAYS = 1260          # 첫 계산까지 필요한 과거(5년)
MIN_OBS = 36             # 두 재료의 백분위를 내기 전 필요한 월 수
MIN_OBS2 = 24            # 합친 값의 백분위를 내기 전 필요한 월 수 (합쳐서 첫 점수까지 약 10년)
H1, H3 = 252, 756
NULL_REPS, NULL_SEED = 1000, 11          # 가짜 가격 수와 씨앗(결과를 보고 바꾸지 말 것)
GROUPS = [(1, 2), (3, 4), (5, 6), (7, 8), (9, 10)]

def series_for(t):
    c = cf.CFG[t]; U = gl.build_underlyings()[c["U"]]; L = float(cf.LEVN.get(t, 1))
    U, _ = gl.long_extend(t, cf._T[t], U)               # 더 옛 구간(실제 업종·펀드 수익률, 겹친 기간 상관 0.90 이상일 때만). docs/history_ext_plan.md
    idx = U["idx"]
    s = idx if L == 1 else synth_lev(U, gl.rf_series(), L=L)["Close"]
    return idx, s

def _gap(lu):
    """log(현재 / 적정가 중앙값). 양수 = 적정가보다 위."""
    n = len(lu); now = lu[-1]; f = []
    for w in (n, min(n, 3780)):
        y = lu[-w:]; t = np.arange(w) / 252.0
        b, a = np.polyfit(t, y, 1); f.append(a + b * t[-1])
    f.append(np.median(lu[-252:])); f.append(np.median(lu[-756:])); f.append(lu[-200:].mean())
    f.append(0.5 * (lu[-252:].max() + lu[-252:].min()))
    return float(now - np.median(f))

def _exp_pct(x, min_obs=None):
    """각 시점 값이 '그때까지의 (유효한) 값들' 중 몇 분위인지(자기 포함, 0~1]. 유효값이 min_obs개가 되기 전은 NaN."""
    min_obs = MIN_OBS if min_obs is None else min_obs
    x = np.asarray(x, float); out = np.full(len(x), np.nan); ok = np.isfinite(x)
    for j in range(len(x)):
        if not ok[j]: continue
        past = x[:j + 1][ok[:j + 1]]
        if len(past) >= min_obs: out[j] = float((past <= x[j]).mean())
    return out

def _positions(index):
    s = pd.Series(np.arange(len(index)), index=index)
    pos = s.groupby([index.year, index.month]).last().values
    pos = np.unique(np.append(pos, len(index) - 1))
    return pos[pos >= MIN_DAYS]

def table(t):
    """월말(+기준일)마다 점수와 이후 수익률."""
    idx, s = series_for(t)
    lu = np.log(idx.values); ls = np.log(s.values); n = len(lu)
    pos = _positions(idx.index)
    if len(pos) < MIN_OBS + MIN_OBS2 + 12: return None
    gap = np.array([_gap(lu[:i + 1]) for i in pos])
    dd = np.array([ls[i] - ls[max(0, i - H3 + 1):i + 1].max() for i in pos])
    pg = _exp_pct(gap); pd_ = _exp_pct(dd)
    pc = _exp_pct((pg + pd_) / 2.0, MIN_OBS2)
    score = np.clip(np.ceil(pc * 10 - 1e-9), 1, 10)
    f1 = np.array([np.exp(ls[i + H1] - ls[i]) - 1 if i + H1 < n else np.nan for i in pos])
    f3 = np.array([np.exp(ls[i + H3] - ls[i]) - 1 if i + H3 < n else np.nan for i in pos])
    return pd.DataFrame({"date": idx.index[pos], "gap": gap, "dd": dd, "pct_gap": pg, "pct_dd": pd_, "pct": pc, "score": score, "fwd1": f1, "fwd3": f3})

def _boot_p(sc, f, reps=2000, block=12, seed=5):
    """낮은 점수(1~3) − 높은 점수(8~10) 평균 수익률 차이와, 그 차이가 0 이하일 부트스트랩 비율."""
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

def hit_rate(sc, f):
    """과거 적중률(%): 낮은 점수(1~3)였던 달과 높은 점수(8~10)였던 달을 하나씩 짝지었을 때, 낮은 쪽의 1년 뒤 수익률이 더 높았던 짝의 비율.
    50이면 동전 던지기와 같고(점수가 아무것도 알려 주지 못함), 50보다 낮으면 과거에는 반대였다는 뜻. 어느 한쪽이 12개월 미만이면 None.
    통과 여부(검증됨/참고만)는 이 값으로 정하지 않는다. 효과의 크기를 한눈에 보여 주는 숫자일 뿐이다."""
    sc = np.asarray(sc, float); f = np.asarray(f, float)
    lo = f[sc <= 3]; hi = f[sc >= 8]
    if len(lo) < 12 or len(hi) < 12: return None
    d = lo[:, None] - hi[None, :]
    return float(((d > 0).sum() + 0.5 * (d == 0).sum()) / d.size * 100)

def validate(df, null=None):
    """null: 가짜 가격과 견준 결과 dict(p, reps, seed, sig). 주면 통과 여부를 그 p로 정한다(없으면 짝 부트스트랩 p)."""
    d = df.dropna(subset=["score", "fwd1"])
    if len(d) < 120: return dict(passed=False, reason="표본 부족", n=int(len(d)))
    sc = d["score"].values; f = d["fwd1"].values
    groups = []
    for a, b in GROUPS:
        m = (sc >= a) & (sc <= b); g = d[m]
        if not len(g): continue
        g3 = g["fwd3"].dropna()
        groups.append(dict(label=f"{a}~{b}", n=int(len(g)), mean1=round(float(g["fwd1"].mean()) * 100, 1), median1=round(float(g["fwd1"].median()) * 100, 1),
                           up1=round(float((g["fwd1"] > 0).mean()) * 100), worst1=round(float(g["fwd1"].quantile(0.1)) * 100, 1),
                           mean3=None if len(g3) < 12 else round(float(g3.mean()) * 100, 1), up3=None if len(g3) < 12 else round(float((g3 > 0).mean()) * 100)))
    diff, p = _boot_p(sc, f)
    rho = float(pd.Series(sc).corr(pd.Series(f), method="spearman"))
    hit = hit_rate(sc, f)
    p_pairs = p
    if null is not None and diff is not None: p = null.get("p")
    passed = bool(diff is not None and diff > 0 and p is not None and p < 0.10 and rho < 0)
    out = dict(passed=passed, n=int(len(d)), first=d["date"].iloc[0].strftime("%Y-%m"), last=d["date"].iloc[-1].strftime("%Y-%m"), groups=groups,
               diff_low_high=None if diff is None else round(diff * 100, 1), p=None if p is None else round(float(p), 3), spearman=round(rho, 3),
               hit=None if hit is None else int(round(hit)),
               reason=None if passed else ("표본 부족" if diff is None else "검증 계산을 마치지 못함" if p is None else "점수대별 1년 뒤 수익률 차이가 통계적으로 뚜렷하지 않음"))
    if null is not None and diff is not None:
        out.update(p_pairs=None if p_pairs is None else round(float(p_pairs), 3), null=null)
    return out

def null_sig(v):
    """검증 표본이 같은지 알아보는 표시. 같으면 가짜 가격 계산을 다시 하지 않는다."""
    return [v.get("n"), v.get("first"), v.get("last"), v.get("diff_low_high")]

def _prev_null(t):
    """지난 실행이 발행한 이 종목의 가짜 가격 대조 결과(없으면 None)."""
    try:
        d = os.environ.get("GRIDLAB_SITE_DATA", os.path.join(S.ROOT, "site", "data"))
        return json.load(open(os.path.join(d, f"t_{t}.json"), encoding="utf-8"))["score"]["validation"].get("null")
    except Exception:
        return None

def _null_job(a):
    t, lu, ls, pos = a
    from . import score_null as sn
    r = sn.path_null(lu, ls, pos, reps=NULL_REPS, seed=NULL_SEED)
    return t, (None if r["p"] is None else dict(p=round(float(r["p"]), 4), reps=NULL_REPS, seed=NULL_SEED, reps_ok=int(r["reps_ok"])))

def _long_note(t):
    """더 옛 구간을 이었으면 화면에 알릴 내용(어디서부터 무엇으로, 겹친 기간에 얼마나 같았나). 안 이었으면 None, 잇기를 시도했다 버렸으면 그 까닭."""
    _, info = gl.long_extend(t, cf._T[t], gl.build_underlyings()[cf.CFG[t]["U"]])
    if not info: return None
    used = [x for x in info if x["used"]]
    ov = (used[-1] if used else info[-1]).get("overlap") or {}
    return dict(used=bool(used), name=cf._T[t].get("long_name"), src=info[-1]["src"], start=used[-1]["start"] if used else None, until=used[0]["until"] if used else None,
                corr_m=ov.get("corr_m"), cum_actual=ov.get("cum_actual"), cum_synth=ov.get("cum_synth"), add=(used[-1] if used else info[-1]).get("add"),
                why=None if used else info[-1].get("why"))

def run(jobs=None):
    out = {}; tabs = {}; todo = []; nulls = {}; base = {}
    for t in cf.ORDER:
        if not os.path.exists(f"{S.DATA}/yf_{t}.csv"): continue
        try:
            df = table(t)
            if df is None or not np.isfinite(df["score"].iloc[-1]): out[t] = dict(score=None, reason="과거 기록이 짧아 계산 불가"); continue
            tabs[t] = df; v0 = base[t] = validate(df)
            if v0.get("diff_low_high") is None: continue                       # 표본 부족: 견줄 것이 없다
            prev = _prev_null(t)
            if prev and prev.get("sig") == null_sig(v0) and prev.get("reps") == NULL_REPS and prev.get("seed") == NULL_SEED and prev.get("p") is not None:
                nulls[t] = prev                                                # 검증 표본이 그대로면 지난 결과를 쓴다
            else:
                idx, s = series_for(t); todo.append((t, np.log(idx.values), np.log(s.values), _positions(idx.index)))
        except Exception as ex:
            out[t] = dict(score=None, reason="계산 실패: " + repr(ex)[:80])
    if todo:                                                                   # 가짜 가격 대조(무거움): 여러 코어로
        import multiprocessing as mp
        n = max(1, min(len(todo), jobs or min(4, os.cpu_count() or 1)))
        try:
            if n == 1: raise RuntimeError("single")
            with mp.get_context("fork").Pool(n) as pool: res = pool.map(_null_job, todo, chunksize=1)
        except Exception:
            res = [_null_job(a) for a in todo]
        for t, r in res:
            if r is not None: nulls[t] = dict(r, sig=null_sig(base[t]))
    for t, df in tabs.items():
        try:
            last = df.iloc[-1]; L = int(cf.LEVN.get(t, 1)); h = df.dropna(subset=["score"])
            out[t] = dict(score=int(last["score"]), pct=round(float(last["pct"]) * 100), asof=last["date"].strftime("%Y-%m-%d"),
                          parts=dict(gap_pct=round(float(np.expm1(last["gap"])) * 100, 1), gap_rank=round(float(last["pct_gap"]) * 100),
                                     dd_pct=round(float(np.expm1(last["dd"])) * 100, 1), dd_rank=round(float(last["pct_dd"]) * 100)),
                          synthetic=L != 1, leverage=L, underlying=cf.CFG[t]["U"],
                          history=[[d.strftime("%Y-%m-%d"), int(s)] for d, s in zip(h["date"], h["score"])], long=_long_note(t),
                          validation=validate(df, nulls.get(t, dict(p=None))))      # 대조 결과가 없으면 통과시키지 않는다(옛 p로 물러서지 않음)
        except Exception as ex:
            out[t] = dict(score=None, reason="계산 실패: " + repr(ex)[:80])
    out = {t: out[t] for t in cf.ORDER if t in out}
    json.dump(out, open(os.path.join(S.OUT, "score.json"), "w"), ensure_ascii=False, indent=1, default=float)
    return out

if __name__ == "__main__":
    o = run()
    for t, v in o.items():
        if v.get("score") is None: print(t, v.get("reason")); continue
        va = v["validation"]
        print("%-5s score %2d (pct %3d) gap %+6.1f%% dd %+6.1f%% | n %s diff %s p %s rho %s -> %s" % (
            t, v["score"], v["pct"], v["parts"]["gap_pct"], v["parts"]["dd_pct"], va.get("n"), va.get("diff_low_high"), va.get("p"), va.get("spearman"), "통과" if va["passed"] else "미통과"))
        for g in va.get("groups", []): print("      %5s n%4d  1y mean %+6.1f med %+6.1f up %3d%% worst10 %+6.1f | 3y mean %s" % (g["label"], g["n"], g["mean1"], g["median1"], g["up1"], g["worst1"], g["mean3"]))
