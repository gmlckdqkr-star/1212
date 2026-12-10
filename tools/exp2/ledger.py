"""실험 장부(docs/experiments.md 표, docs/experiments_pvalues.json)를 지난 결과 문서에서 모은다. 외부 검토 2차 1번(docs/multitest_plan.md).

    python tools/exp2/ledger.py [거인들의_규칙_결과.txt]

거인들의 규칙(닫힌 PR #24) 결과는 기본 브랜치에 없어서, 그 브랜치의 docs/legends_validation_v2_result.txt를 인자로 받는다(이미 만든 json이 있으면 그것을 씀)."""
import glob, json, os, re, sys
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
D = os.path.join(ROOT, "docs")
OUT = os.path.join(D, "experiments_pvalues.json")

def rows():
    R = []
    add = lambda fam, hid, name, p, passed, doc, note=None: R.append(dict(family=fam, id=hid, name=name, p=p, passed=passed, doc=doc, note=note))
    g = json.load(open(os.path.join(D, "global_risk_result.json")))
    for i in g["items"]:
        add("세계 위험 신호", "gr_" + i["id"], i["name"], i["p"], i["passed"], "global_risk_result.md")
    add("세계 위험 신호(켜진 지 몇 달째)", "age_oil_late", "유가 급등 후기(6개월째+)", 0.007, True, "signal_age_result.md", "판정 A, 화면엔 켜진 때만")
    add("세계 위험 신호(켜진 지 몇 달째)", "age_grain_late", "곡물값 급등 후기(6개월째+)", 0.004, True, "signal_age_result.md", "판정 A, 화면엔 켜진 때만")
    for k, p in (("P1 작은 흔들림이 잦아짐", 0.003), ("P2 고점 근처 중간 충격", 0.216), ("P3 변동성 갑자기 커짐", 0.302), ("P4 주가 고점인데 신용 악화", 0.805), ("P5 전조 둘 이상 겹침", 0.111)):
        add("큰 하락 전조", "pre_" + k[:2], k, p, False, "precursor_result.md")
    add("시장 국면", "reg_rate", "금리 국면", 0.923, False, "regime_result.md")
    add("시장 국면", "reg_5y", "5년 큰 흐름", 0.037, False, "regime_result.md", "기준은 넘었지만 2종목뿐이라 넣지 않음")
    add("시장 국면", "reg_mom", "모멘텀 넣은 새 점수", 0.153, False, "regime_result.md")
    s = json.load(open(os.path.join(D, "sentiment_result.json")))
    for k, v in s["sent"].items():
        add("심리 쏠림", "sent_" + k, k, v.get("p"), v.get("passed"), "sentiment_result.md")
    for k, v in s["semi"].items():
        add("반도체 가격·업황", k, k, v.get("p"), v.get("passed"), "sentiment_result.md")
    add("여러 지표 합치기", "combo_A", "시장 종합 급락 확률", 0.16, False, "combo_result.md")
    add("여러 지표 합치기", "combo_B", "종목 1년 뒤 오를 확률", 0.21, False, "combo_result.md")
    b = json.load(open(os.path.join(D, "country_bottom_result.json")))["groups"]
    nm = dict(L1="바닥 확률 1배 묶음(반도체·나스닥100·S&P500)", L3="바닥 확률 3배 묶음", COUNTRY="바닥 확률 나라 묶음(6개)", SECTOR="바닥 확률 업종 묶음(3개)")
    for k in ("L1", "L3", "COUNTRY", "SECTOR"):
        add("바닥 확률 구별력", "bot_" + k, nm[k], b[k]["p"], b[k]["passed"], "bottom_skill_result.md / country_bottom_result.md", "S %+.3f, %d건" % (b[k]["S"], b[k]["n"]))
    for f in sorted(glob.glob(os.path.join(ROOT, "site", "data", "t_*.json"))):
        d = json.load(open(f)); v = (d.get("score") or {}).get("validation") or {}; nu = v.get("null") or {}
        if nu.get("p") is None: continue
        add("가격 위치 점수", "score_" + d["ticker"], "%s 가격 위치(싼 점수 뒤 1년 수익 > 비싼 점수)" % d["ticker"], nu["p"], bool(v.get("passed")), "country_validation_result.md / history_ext_result.md",
            "차이 %+.1f%%p" % v["diff_low_high"] if v.get("diff_low_high") is not None else None)
    add("가격 위치 점수", "score_country20", "나라 ETF 20개 묶음 가격 위치", 0.072, True, "country_validation_result.md")
    # 거인들의 규칙(앱에 넣지 않음): 1차(다음 21거래일 수익 차이) 87칸, 2차(쉬어 가기 샤프) 88칸
    lj = os.path.join(D, "experiments_legends.json")
    if len(sys.argv) > 1 and os.path.exists(sys.argv[1]):
        L = []; tk = None
        for ln in open(sys.argv[1], encoding="utf-8"):
            m = re.match(r"^(\S+) \d{4}-\d{2}-\d{2}$", ln.strip())
            if m and not ln.startswith(" "): tk = m.group(1); continue
            m = re.match(r"^\s+(\w+)\s+\S+\s+수익 --\s+diff (\S+) p (\S+)", ln)
            if m and tk:
                rule = m.group(1)
                if m.group(3) != "None": L.append(dict(t=tk, rule=rule, kind="ret", p=float(m.group(3))))
                continue
            m = re.match(r"^\s+쉬어가기 --\s+p (\S+)", ln)
            if m and tk and m.group(1) != "None": L.append(dict(t=tk, rule=rule, kind="aside", p=float(m.group(1))))
        json.dump(L, open(lj, "w"), ensure_ascii=False)
    for x in json.load(open(lj)):
        add("거인들의 규칙(앱에 안 넣음)", "leg_%s_%s_%s" % (x["kind"], x["t"], x["rule"]), "%s %s %s" % (x["t"], x["rule"], "1차 수익" if x["kind"] == "ret" else "2차 쉬어 가기"), x["p"], False, "PR #24(닫힘) legends_validation_v2")
    # p가 없는 시험(개수만 밝힘)
    nop = ["시장 전망 급락·급등·호황·침체(평소 빈도 대비, p 없음)", "침체 확률 프로빗(채택 안 됨)", "바닥·고점 범위 좁히기(구간 적중률)", "합성 짧은 다리 합치기 B1(정의 비교)",
           "점수대 '1년 뒤 오른 비율'을 확률로 쓰기(S −0.081)", "지표 방향 읽기(지표마다 부트스트랩 5%, 화면 방향 정하기)"]
    return R, nop

if __name__ == "__main__":
    R, nop = rows()
    json.dump(dict(rows=R, no_p=nop), open(OUT, "w"), ensure_ascii=False, indent=0)
    fam = {}
    for r in R:
        f = fam.setdefault(r["family"], dict(n=0, n_p=0, passed=[], minp=None))
        f["n"] += 1
        if r["p"] is not None:
            f["n_p"] += 1; f["minp"] = r["p"] if f["minp"] is None else min(f["minp"], r["p"])
        if r["passed"]: f["passed"].append("%s (p %s)" % (r["name"], r["p"]))
    print("| 묶음 | 가설 수 | p 있는 수 | 가장 작은 p | 통과(당시 기준) |\n|---|---|---|---|---|")
    for k, f in fam.items():
        print("| %s | %d | %d | %s | %s |" % (k, f["n"], f["n_p"], f["minp"], "; ".join(f["passed"]) or "없음"))
    print("| **합계** | **%d** | **%d** | | |" % (len(R), sum(r["p"] is not None for r in R)))
    print("\np가 없어 BH 개수에서 뺀 시험: " + "; ".join(nop))
