"""다중검정 점검 결과(외부 검토 2차 1번, docs/multitest_plan.md · docs/multitest_result.md)를 매일 계산에 적용.

docs/multitest_result.json의 verdict만 읽는다(같은 자료로 다시 시험하지 않음).
'검증됨' = BH(10%) 통과 + 쓰지 않은 자료 재확인 통과. '참고만' = 둘 중 하나라도 못 넘음 → 화면에서 내린다."""
import json, os
from .. import settings as S

_cache = {}
NOTE = "지금까지 시험한 가설이 많아, 여러 번 시험 걸러 내기(BH)나 다른 자료 재확인을 넘지 못했습니다. 우연일 수 있어 참고만 합니다."

def _load():
    if "v" not in _cache:
        f = os.path.join(S.ROOT, "docs", "multitest_result.json")
        try: _cache["v"] = json.load(open(f, encoding="utf-8")).get("verdict") or {}
        except Exception: _cache["v"] = {}
    return _cache["v"]

def verdict(kind, key):
    """kind: bottom_groups(L1·COUNTRY·SECTOR·L2·L3) / score(종목) / global_risk(신호 id) / sentiment(신호 id). 반환 '검증됨'·'참고만'·None(대상 아님)."""
    return (_load().get(kind) or {}).get(key)

def demoted(kind, key): return verdict(kind, key) == "참고만"
