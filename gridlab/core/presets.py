"""가정 프리셋(낙관·중립·비관)을 미리 계산. 같은 대사이클 경로에 가중치만 바꿔 계산하므로 빠르다.
데이터 규칙(침체확률 프로빗 등)이 순차 검증을 통과하면 중립 프리셋의 해당 값을 규칙 값으로 바꾼 '규칙 반영' 판도 만든다."""
import json, os
import yaml
from .. import settings as S
from . import integrate as ig

def main():
    A = yaml.safe_load(open(os.path.join(S.ROOT, "config", "assumptions.yaml"), encoding="utf-8"))
    out = {}
    for key, tag in (("neutral", ""), ("optimistic", "_opt"), ("pessimistic", "_pes")):
        p = A["presets"][key]
        ig.run(F=tuple(p["F"]), p_rec=p["p_rec"], hold_share_of_top_bin=p["hold_share_of_top_bin"], w_m4=p["w_m4"], tag=tag, verbose=False)
        out[key] = dict(name=p["name"], tag=tag, F=p["F"], p_rec=p["p_rec"], hold_share_of_top_bin=p["hold_share_of_top_bin"])
    # 규칙 반영: 침체확률 프로빗이 표본외에서 기준(과거 평균)보다 나았으면 중립의 p_rec를 프로빗 값으로
    rules = []
    try:
        from ..macro import recession
        r = recession.run()
        if r is not None:
            used = bool(r["adopted"])
            rules.append(dict(name="침체·신용사건 확률(프로빗)", adopted=used, value=round(r["p_now"], 3), preset_value=A["presets"]["neutral"]["p_rec"],
                              oos=f"표본외 {r['oos_n']}개월 Brier {r['brier']:.3f} vs 과거평균 {r['brier_base']:.3f}",
                              effect=(f"중립 p_rec {A['presets']['neutral']['p_rec']:.2f} → {r['p_now']:.2f}" if used else "통과 못함 → 프리셋 값 유지"),
                              calibration=r["calibration"]))
            if used:
                p = A["presets"]["neutral"]
                ig.run(F=tuple(p["F"]), p_rec=float(r["p_now"]), hold_share_of_top_bin=p["hold_share_of_top_bin"], w_m4=p["w_m4"], tag="_rule", verbose=False)
                out["rule"] = dict(name="중립 + 데이터 규칙", tag="_rule", F=p["F"], p_rec=round(float(r["p_now"]), 3), hold_share_of_top_bin=p["hold_share_of_top_bin"])
    except Exception as e:
        rules.append(dict(name="침체·신용사건 확률(프로빗)", adopted=False, effect=f"계산 실패({type(e).__name__}) → 프리셋 값 유지"))
    json.dump(dict(presets=out, rules=rules), open(os.path.join(S.OUT, "presets.json"), "w"), ensure_ascii=False, indent=1, default=float)

if __name__ == "__main__":
    main()
