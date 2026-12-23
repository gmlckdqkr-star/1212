"""정보 화면용 자료: 백테스트 성적, 보정 결과, 채택 원칙 결과, 판단값 규칙 성적표, 방법 설명, 한계, 프리셋, 가정 점검 요약문."""
import json, os
import pandas as pd
import yaml
from .. import settings as S

FAMK = {"SEMI": "반도체", "NDX": "나스닥100", "SPX": "S&P500"}
LEVK = {"L3": "3배", "L1": "1배"}

def _j(p):
    p = os.path.join(S.OUT, p); return json.load(open(p)) if os.path.exists(p) else None

METHODS = [
    dict(name="경로 시뮬레이션", text="기초지수의 일일 수익률에 변동성 군집 모형(하락 시 변동성이 더 커지는 성질 포함)을 맞추고, 과거의 표준화된 하루 충격을 다시 뽑아 10년치 경로 20만 개를 만듭니다. 레버리지 ETF는 매일 수익률에 배수를 곱해 복리로 쌓고 비용을 뺍니다. 경로마다 지그재그 저점·고점을 추적합니다. 난수 시드가 고정돼 같은 자료면 같은 결과가 나옵니다."),
    dict(name="과거 사이클 통계", text="같은 급의 과거 하락·상승 다리의 깊이와 기간 분포에서, 지금 진행 정도보다 큰 것만 남겨 다음 저점·고점을 추정합니다."),
    dict(name="유사국면", text="지금처럼 고점 대비 크게 빠진 뒤 저점에서 일정 비율 반등했던 과거 시점들이 그 뒤 저점을 지켰는지, 얼마나 더 빠졌는지, 얼마나 걸렸는지를 셉니다."),
    dict(name="추세채널", text="장기 로그 추세선과 표준편차 띠로 과거 저점·고점이 몇 σ에서 나왔는지를 보고 가격대를 환산합니다(적정가 계산에도 사용)."),
    dict(name="다음 대고점", text="과거 '대바닥에서 대고점까지'의 상승 배수와 기간 분포를 이번 대바닥 후보에 적용합니다."),
    dict(name="지금 위치의 과거 비율", text="분기급 바닥 확률의 큰 숫자를 내는 방법입니다(2026년 12월부터). 저점에서 확정선까지 얼마나 올라왔는지를 11칸으로 나누고, 과거에 같은 칸에 있었던 날들 가운데 그 저점이 끝내 지켜진 비율을 그대로 셉니다. 그 종목 자신의 과거를 쓰고 표본이 적은 칸은 비슷한 종목 모음 쪽으로 당깁니다. 고점에서 내려온 조정은 조정 깊이별로 따로 셉니다(나라·업종 묶음은 나누지 않음). 1년이 지나 결과가 확정된 과거만 쓰고, 90%를 넘는 값은 90%로 보여 줍니다. 2026년 12월 23일부터는 하루 등락에 덜 흔들리도록 오늘 값과 어제까지의 값을 반씩 섞습니다. 새 저점을 찍으면 그날부터 새로 셉니다. 후보 표와 예상 범위는 경로 시뮬레이션이 만들고, 저점이 지켜지는 경우의 비중만 이 숫자에 맞춥니다."),
    dict(name="보정과 채택", text="과거 여러 시점에서 그때까지의 자료로만 예측을 만들고(순차 백테스트) 실제와 비교합니다. 방법별 가중치와 확률 보정은 이 성적으로 정하며, 복잡한 방법이 단순한 방법을 이기지 못하면 단순한 쪽을 씁니다."),
]
LIMITS = [
    "결과는 과거 자료의 통계적 성질이 앞으로도 비슷하다는 가정 위의 계산입니다. 전례 없는 사건은 반영하지 못합니다.",
    "대단위급은 종목마다 과거 대사이클이 5~10개뿐이라 검증 표본이 적습니다. 숫자보다 범위를 보세요.",
    "분기급 바닥 확률(과거 비율)은 저점에서 얼마나 올라왔는지만 보고 낸 숫자입니다. 과거 비율과 잘 맞는다는 검증은 통과했지만, 바닥을 미리 알려 주지는 않습니다. 저점 바로 위에서는 늘 낮게 나오고, 꽤 올라온 뒤에야 높아지며, 새 저점을 찍으면 다시 낮아집니다. '위치만 보는 가장 단순한 계산'과 견준 개선은 작습니다.",
    "뉴스·정책·기업 실적 계획 같은 정보는 확률 계산에 들어가지 않습니다. 뉴스 탭과 주요 기업 화면은 보기용입니다. 한 달에 한 번 '가정 점검'으로 프리셋을 고르세요.",
    "버핏지수는 Wilshire 5000 지수 1포인트를 10억 달러로 근사해 수준에 오차가 있습니다. 백분위와 추세 대비 괴리를 함께 보세요.",
    "상장 전 기간은 기초지수로 합성한 가격이며 표에서 '합성'으로 구분합니다.",
    "출처가 하루 실패하면 마지막 정상값을 쓰고 '며칠 전 값'으로 표시합니다.",
    "VOO·QQQM·GLDM·VEA는 수수료가 낮은 대신 상장이 늦어, 상장 전 기간은 같은(또는 비슷한) 지수를 따르는 SPY·QQQ·GLD·EFA로 연결합니다. 종목 화면에 겹치는 기간의 차이를 적어 둡니다.",
    "나라별 ETF(일본·중국·인도·유럽·한국·대만)는 상장 전 기간을 실제 자료로 잇습니다: 더 오래된 미국 상장 ETF·펀드(중국 FXI, 인도 EPI, 유럽 VEURX), 그 전은 그 나라 대표 지수(닛케이225, 코스피, 가권, 센섹스, 홍콩 상장 중국기업 지수)를 그날 환율로 달러로 바꾼 것입니다. 지수에는 배당이 없어, 겹치는 기간에 ETF와 연평균 수익률이 같아지도록 연 3%p 안에서 보정합니다. 현지 지수는 미국 장과 시간이 어긋나고 구성도 조금 달라 상장 전 기간은 대략적인 참고입니다.",
    "가격 위치 점수의 '검증됨'은 낮은 점수 뒤 1년 수익률이 높은 점수 뒤보다 높았고, 그 차이가 순서만 뒤섞은 가짜 가격 1,000개 가운데 10% 미만에서만 나올 만큼 뚜렷하고, 여러 번 시험 걸러 내기와 다른 자료 재확인까지 넘었다는 뜻입니다. 통과하지 못한 종목의 점수는 '참고만'입니다.",
    "가격 위치 점수 옆의 '과거 적중률'은 점수가 낮았던 달(1~3)과 높았던 달(8~10)을 하나씩 짝지었을 때 낮았던 달 쪽이 1년 뒤 수익이 더 좋았던 비율입니다. 50%면 동전 던지기와 같습니다. '검증됨/참고만'은 이 숫자가 아니라 가짜 가격과 견준 결과로 정합니다.",
    "RSST(S&P500+추세추종)와 SHLD(방산)는 2023년 상장이라, 그 이전은 실제 수익률을 이어 붙인 '합성 이력'입니다(RSST: S&P500과 추세추종 펀드 2개 평균, SHLD: 미국 항공·방산 ETF). 종목 화면에 상장 뒤 실제와의 차이를 적어 둡니다. 실제와 똑같지 않습니다.",
    "뉴스는 시장이 평소의 2배 넘게 움직인 날에 나온 제목만 보여 줍니다. 점수를 매기지 않고 어떤 계산에도 넣지 않습니다. 원인이라고 단정할 수 없습니다.",
    "주요 기업은 후보 약 30곳 가운데 시가총액 상위 10곳을 매일 자동으로 고릅니다. 미국 SEC 공시 원자료와 종가로 계산한 값이며 화면 표시용입니다. 애널리스트 전망은 넣지 않습니다. 해외 기업(TSMC 등)과 버크셔 해서웨이는 후보에 없습니다.",
    "지표의 과거 비교 기간을 늘릴 때는 실제 가격·금리 자료만 이어 붙입니다(달러지수 1971년~, 구리/금 1980년~, Baa-10년 스프레드 1953년~). 모형으로 만든 값은 넣지 않습니다. 순유동성(2002년~)과 실질금리(2003년~)는 그 이전 자료가 없어 짧은 그대로입니다.",
]

def backtest_rows():
    f = os.path.join(S.OUT, "backtest_summary.csv")
    if not os.path.exists(f): return []
    d = pd.read_csv(f); rows = []
    for _, r in d.iterrows():
        rows.append(dict(family=FAMK.get(r["underlying"], r["underlying"]), lev=LEVK.get(r["leverage"], r["leverage"]), frame="분기급", n=int(r["n_instances"]),
                         period=f"{r['first'][:4]}~{r['last'][:4]}", hold_pred=round(r["hold_pred"]), hold_real=round(r["hold_real"]),
                         bottom_rank1_pred=int(r["bottom_rank1_pred"]), bottom_rank1_hit=int(r["bottom_rank1_hit"]),
                         top_rank1_pred=int(r["top_rank1_pred"]), top_rank1_hit=int(r["top_rank1_hit"]),
                         cov80_bottom=int(r["cov80_bottom_price"]), cov80_top=int(r["cov80_top_price_mix"]) if pd.notna(r["cov80_top_price_mix"]) else None))
    f = os.path.join(S.OUT, "backtest_bigframe_toprule.csv")
    return rows

def calib_rows(cal):
    rows = []
    for k, h in (cal.get("hold") or {}).items():
        if not h: continue
        fam, lev = k.split("_")
        c = h["candidates"]; ch = h["chosen"]
        rows.append(dict(family=FAMK[fam], lev=LEVK[lev], n=h["n"], real=h["real"], before=h["pred_M1"], after=c[ch]["mean_pred"], method=ch,
                         logscore_before=c["경로모형 그대로"]["logscore"], logscore_after=c[ch]["logscore"], small_sample=h["n"] < 30))
    for fam, it in (cal.get("intervals") or {}).items():
        for kind, v in it.items():
            rows.append(dict(family=FAMK[fam], lev="", n=v["n"], item=f"80% 구간({kind})", real=None, before=v["coverage_raw80"],
                             after=80, method=f"분위수 {v['levels'][0]:.2f}~{v['levels'][1]:.2f} 사용(필요폭의 절반만 반영)"))
    try:                                                      # 바닥 핵심 범위(docs/range_narrow_plan.md). 주간 보정 파일에 없으면 이번 실행에서 잰 값
        from .build_json import _core_cov
        core = _core_cov()
    except Exception:
        core = {}
    nm = {"bottom": ("바닥 50% 구간", "가운데 0.35~0.65"), "newlow": ("새 저점 50% 구간", "확률 50%를 담는 가장 짧은 구간")}
    for fam, it in core.items():
        for kind, v in (it or {}).items():
            if kind not in nm or "cov_mid50" not in v: continue
            ok = v["n"] >= 20 and v["cov"] >= 48 and min(v["first"], v["second"]) >= 40
            rows.append(dict(family=FAMK.get(fam, "나라·업종 9개"), lev="", n=v["n"], item=nm[kind][0], real=None, before=v["cov_mid50"], after=v["cov"],
                             method=f"{nm[kind][1]}, 폭 약 {v['width_vs_50']}배" + ("" if ok else " (합격 기준 미달 → 쓰지 않음)")))
    return rows

def adoption_rows(cal):
    rows = []
    for fam, w in (cal.get("top_weight") or {}).items():
        if w.get("w_raw") is None: continue
        rows.append(dict(family=FAMK[fam], item="분기급 고점: 과거 사이클 통계 비중", n=w["n"], logscore_M1=w["logscore_M1"], logscore_M4=w["logscore_M4"],
                         best_weight=w["w_raw"], used_weight=w["w"], note="로그 점수 최적값을 동일가중(0.5) 쪽으로 절반 수축"))
    for k, h in (cal.get("hold") or {}).items():
        if not h: continue
        fam, lev = k.split("_")
        for nm, c in h["candidates"].items():
            rows.append(dict(family=FAMK[fam], lev=LEVK[lev], item=f"저점 유지: {nm}", n=h["n"], logscore=c["logscore"], brier=c["brier"], adopted=(nm == h["chosen"])))
    rows.append(dict(family="전체", item="대단위급 일반판: 126거래일보다 짧은 다리를 앞뒤 다리에 합치기", adopted=False,
                     note="2026-12 검토 B1. 합치면 다리 수가 크게 줄고(예: QQQM 25→9개) 2020년 코로나 급락 같은 실제 급락도 사라지며, 다음 대고점 중앙이 크게 바뀐다(TQQQ는 3배 넘게). "
                          "합치면 맞혀야 할 대상(대사이클의 정의) 자체가 바뀌어 같은 잣대의 과거 검증 점수로 견줄 수 없고, 대사이클이 종목마다 5~12개뿐이라 "
                          "'나빠지지 않는다'를 보일 수 없어 채택하지 않음(비교 표: tests/b1_compare.py)"))
    rows.append(dict(family="전체", item="대단위급 방법 가중치", note="과거 대사이클이 7개 안팎이라 가중치를 추정하지 않고 동일가중 유지, 방법 간 최소~최대 범위를 함께 표시"))
    return rows

def summary_text(econ, market, tickers, presets):
    L = [f"[가정 점검용 요약] 기준일 {S.ASOF.date()} (수리적 참고 자료이며 투자 조언이 아님)", ""]
    if econ: L += ["■ 미국 경제 한 줄 총평: " + econ.get("headline", ""), f"  침체 확률(프로빗): {econ.get('regime', {}).get('recession', {}).get('probit')}%"]
    if market:
        L.append("■ 시장 지표: " + ", ".join(f"{c['name']} {c['value']}{c['unit']}({c.get('band')})" for c in market.get("cards", [])))
    if tickers:
        L.append("■ 종목별 바닥 확률(분기급 / 대단위급): " + ", ".join(f"{t['ticker']} {(str(t['p_bottom_q']) + '%') if t.get('p_bottom_q') is not None else ('평균 ' + str(t['p_base_q']) + '%' if t.get('p_base_q') is not None else '-')}/{str(t['p_bottom_big']) + '%' if t.get('p_bottom_big') is not None else '-'}" for t in tickers))
    if presets:
        n = presets["presets"].get("neutral", {}); L.append(f"■ 현재 중립 가정: 반도체 펀더멘털 깊이 F={n.get('F')}, 침체·신용사건 확률 {n.get('p_rec')}, 저점 유지 비중 {n.get('hold_share_of_top_bin')}")
    L += ["", "■ 점검할 질문 (뉴스로만 알 수 있는 것)",
          "1. 대형 반도체·AI 기업들의 설비투자 계획이 지난달보다 늘었나, 줄었나?",
          "2. 연준의 최근 발언은 추가 인상·동결·인하 중 어느 쪽을 시사하나?",
          "3. 반도체 재고·가격(메모리 등)에 대한 업계 발표가 바뀌었나?",
          "4. 관세·수출규제 등 정책 변화가 있었나?",
          "5. 위 답을 보면 낙관·중립·비관 중 어느 프리셋이 지금에 가까운가?"]
    return "\n".join(L)

def build(econ=None, market=None, tickers=None):
    A = yaml.safe_load(open(os.path.join(S.ROOT, "config", "assumptions.yaml"), encoding="utf-8"))
    cal = _j("calibration.json") or {}; pr = _j("presets.json")
    last = pd.Timestamp(str(A.get("last_assumption_check")))
    days = int((S.ASOF - last).days)
    presets = [dict(id=k, name=v["name"], default=(k == A.get("default_preset", "neutral"))) for k, v in A["presets"].items()]
    if pr and "rule" in pr.get("presets", {}): presets.append(dict(id="rule", name=pr["presets"]["rule"]["name"], default=False))
    return dict(backtest=dict(note="순차 백테스트: 과거 각 시점에서 그때까지의 자료로만 예측하고 실제와 비교. 성적이 나쁜 방법도 그대로 보여 줍니다.", rows=backtest_rows()),
                calibration=dict(rows=calib_rows(cal)), adoption=dict(rows=adoption_rows(cal)),
                rules=(pr or {}).get("rules", []), methods=METHODS, limits=LIMITS, presets=presets,
                assumption_check=dict(last=str(last.date()), days=days, due=days > 45, summary_text=summary_text(econ, market, tickers, pr)))
