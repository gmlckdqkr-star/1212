"""발행 전 검사 (명세 15번).

새 결과 폴더(new)를 검사해서 모두 통과하면 사이트 폴더(site)로 복사한다.
하나라도 실패하면 새 결과를 올리지 않고, 이전 결과를 그대로 두되 meta.json에
경고와 ok=false를 적는다.

검사 항목
  1. 확률 합계 100 (순위 1~3 + 나머지)
  2. 구간 순서 (lo <= med <= hi, 80% 구간 하단 <= 상단)
  3. 날짜가 미래인지 (asof, generated_at이 실행 시각보다 미래면 실패)
  4. 빈 값·비정상 값 (NaN/inf, 음수 가격, 0~100 밖 확률)
  5. 데이터 신선도 (asof가 실행일보다 5일 넘게 지나면 실패)
  6. 원인 없이 전일 대비 20%p 넘게 바뀐 확률
     원인 있음: 가격 5% 넘게 움직임, 파동 상태가 바뀜, 또는 가격이 확률을 설명하는 쪽으로
     1% 이상 움직였고 바뀐 폭이 가격 1%당 12%p 이하(바닥 확률은 오르면 오르고 내리면 내림,
     고점 확률은 그 반대). 직전 저점 바로 위에서는 가격 2~3%만 올라도 '바닥 이미 지남'
     확률이 크게 오른다(2026-12 EWY: 144→147 22→35%, 147→151 35→58%, 1%당 6~9%p).
     거꾸로 가격이 기준선(바닥 확률은 직전 저점, 고점 확률은 이번 상승의 최고가) 쪽으로 다가가면
     남은 거리가 좁을수록 확률이 가파르게 바뀐다. 그래서 남은 거리 중 좁힌 몫이 f이면
     100×f %p까지는 가격으로 설명된다고 본다(2026-12-10 SCHD 35.2→34.3, 직전 저점 33.9,
     거리 71% 좁힘에 76→39%; XLF 56.2→54.7, 저점 54.4, 84% 좁힘에 41→8%).
  7. 대단위급 시나리오: S1~S4 합 100, S1≈H+N1·S2≈N2+N3·S3≈N4+N5, H≈대바닥 이미 형성 확률,
     S1~S4≈앙상블 줄 (차이 각 1 이하)
     (가격이 5% 넘게 움직였거나 파동 상태가 바뀌었으면 원인 있음으로 본다)
  6-1. 과거 비율 표를 쓰는 날끼리(2026-12-14, docs/state_table_result.md): 확률은 가격이 아니라 위치(저점에서 확정선까지 온 정도 x)와
     상태만으로 정해진다. 고점에서 1% 내려온 얕은 조정은 가격이 0.5%만 움직여도 x가 0→80%로 바뀌어 확률이 30%p 넘게 바뀌므로
     가격 규칙으로는 멀쩡한 날이 막힌다. 그래서 상태(조정/확정 하락, 조정 깊이, 직전 저점 날짜)가 같을 때만 견주고,
     x가 바뀐 만큼(1%p당 3%p) + 20%p를 넘거나 x와 반대 방향으로 20%p 넘게 바뀌면 실패로 본다(같은 자리인데 답이 달라진 경우).

사용: python -m gridlab.publish.checks [new_dir] [site_dir]
"""
import datetime as dt
import json
import math
import os
import shutil
import sys

STALE_DAYS = 5
JUMP_PP = 20
CAUSE_PRICE_PCT = 5.0
CAUSE_MIN_MOVE_PCT = 1.0      # 이보다 작은 가격 변화는 원인으로 치지 않는다
CAUSE_MAX_PP_PER_PCT = 12.0   # 가격 1%당 이보다 크게 바뀌면 가격으로 설명되지 않는다
TABLE_PP_PER_X = 3.0          # 과거 비율 표: 위치(x) 1%p당 이보다 크게 바뀌면 위치로 설명되지 않는다(표 곡선의 가장 가파른 곳이 2.6%p)


def _gap_closed(px0, px1, ref):
    """가격이 기준선(ref) 쪽으로 움직였을 때, 처음 남은 거리 중 좁힌 몫(0~1). 멀어졌으면 0."""
    if not ref or ref <= 0 or px0 == px1:
        return 0.0
    gap0 = px0 - ref
    if gap0 == 0 or (px1 - px0) * gap0 > 0:        # 이미 기준선 위치이거나 기준선에서 멀어짐
        return 0.0
    return min(1.0, abs(px1 - px0) / abs(gap0))


def _explained_by_price(kind, pp, p, px0, px1, ref=None):
    """확률 변화가 가격 움직임으로 설명되는지(방향과 크기 모두).
    ref: 바닥 확률이면 직전 저점, 고점 확률이면 이번 상승의 최고가(없으면 거리 규칙은 안 씀)."""
    if not (px0 and px1):
        return False
    mv = (px1 / px0 - 1) * 100
    if abs(mv) < CAUSE_MIN_MOVE_PCT:
        return False
    d = p - pp
    same_dir = (d > 0) == (mv > 0)
    if kind == "top":
        same_dir = not same_dir
    allowed = max(CAUSE_MAX_PP_PER_PCT * abs(mv), 100.0 * _gap_closed(px0, px1, ref))
    return same_dir and abs(d) <= allowed


def _load(d, name):
    f = os.path.join(d, name)
    if not os.path.exists(f):
        return None
    with open(f, encoding="utf-8") as fh:
        return json.load(fh)


def _walk_numbers(x, path=""):
    if isinstance(x, dict):
        for k, v in x.items():
            yield from _walk_numbers(v, f"{path}.{k}")
    elif isinstance(x, list):
        for i, v in enumerate(x):
            yield from _walk_numbers(v, f"{path}[{i}]")
    elif isinstance(x, float):
        yield path, x


def _check_ranks(errs, where, block):
    if not block or "rank" not in block:
        return
    ranks = block["rank"]
    s = sum(r.get("prob") or 0 for r in ranks)
    if s != 100:
        errs.append(f"{where}: 확률 합계 {s} (100이어야 함)")
    for r in ranks:
        p = r.get("prob")
        if p is None or not (0 <= p <= 100):
            errs.append(f"{where}: 확률 값 이상 {p}")
        lo, md, hi = r.get("price_lo"), r.get("price_med"), r.get("price_hi")
        if None not in (lo, md, hi):
            if lo < 0 or not (lo <= md * 1.0001 and md <= hi * 1.0001):
                errs.append(f"{where} {r.get('rank')}순위: 가격 순서 이상 {lo}/{md}/{hi}")
    for key in ("p80_price", "newlow_p80_price", "p50_price", "newlow_p50_price"):
        v = block.get(key)
        if v and len(v) == 2 and v[0] > v[1] * 1.0001:
            errs.append(f"{where}.{key}: 구간 순서 이상 {v}")
    for key in ("p50_hit", "newlow_p50_hit"):                 # 바닥 핵심 범위(docs/range_narrow_plan.md): 합격 기준 아래로 붙으면 안 됨(나라·업종 종목 자기 기록은 15건부터, build_json._core_pass와 같게)
        h = block.get(key)
        if h and (h.get("hit", 0) < 48 or h.get("n", 0) < 15):
            errs.append(f"{where}.{key}: 합격 기준 미달인데 핵심 범위가 붙음 {h}")


def _check_big_scenarios(errs, where, b):
    """대단위급 시나리오(2026-12 외부 검토 A1): S1~S4 합 100, 세부 분류와 앞뒤가 맞는지, 머리 숫자·앙상블 줄과 맞는지."""
    if not b or not b.get("scenarios"):
        return
    sc = {x.get("name", "")[:2]: x.get("prob") for x in b["scenarios"]}
    main = [sc.get(k) for k in ("S1", "S2", "S3", "S4")]
    if None in main or len(b["scenarios"]) != 4:
        errs.append(f"{where}: 시나리오는 S1~S4 네 줄이어야 함 ({[x.get('name') for x in b['scenarios']]})")
        return
    if sum(main) != 100:
        errs.append(f"{where}: 시나리오 S1~S4 합 {sum(main)} (100이어야 함)")
    sub = {x.get("name", "").split()[0]: x.get("prob") for x in b.get("sub_scenarios") or []}
    if sub:
        for s_, parts in (("S1", ("H", "N1")), ("S2", ("N2", "N3")), ("S3", ("N4", "N5"))):
            if any(sub.get(k) is None for k in parts):
                errs.append(f"{where}: 세부 분류 {parts} 없음"); continue
            tot = sum(sub[k] for k in parts)
            if abs(sc[s_] - tot) > 1:
                errs.append(f"{where}: {s_} {sc[s_]} vs {'+'.join(parts)} {tot} (차이 1 넘음)")
        hd = (b.get("p_bottom_in") or {}).get("value")
        if hd is not None and sub.get("H") is not None and abs(hd - sub["H"]) > 1:
            errs.append(f"{where}: 대바닥 이미 형성 확률 {hd} vs 세부 H {sub['H']} (차이 1 넘음)")
    ens = [m for m in (b.get("methods") or []) if "앙상블" in str(m.get("method", ""))]
    if ens:
        for k, v in zip(("S1", "S2", "S3", "S4"), main):
            e = ens[0].get(k)
            if e is not None and abs(v - e) > 1:
                errs.append(f"{where}: 시나리오 {k} {v} vs 앙상블 줄 {e} (차이 1 넘음)")


def check_ticker(doc, prev_doc, now):
    errs = []
    t = doc.get("ticker", "?")
    for path, v in _walk_numbers(doc):
        if math.isnan(v) or math.isinf(v):
            errs.append(f"{t}{path}: 빈 값(NaN/inf)")
    if not doc.get("price") or doc["price"] <= 0:
        errs.append(f"{t}: 가격 이상 {doc.get('price')}")
    q = doc.get("quarterly") or {}
    p = (q.get("p_bottom_in") or q.get("p_top_in") or {}).get("value")
    if p is None or not (0 <= p <= 100):
        errs.append(f"{t}: 분기급 확률 이상 {p}")
    _check_ranks(errs, f"{t} 분기급 바닥", q.get("bottom"))
    _check_ranks(errs, f"{t} 분기급 고점", q.get("top"))
    f = q.get("fair") or {}
    if f and not (f.get("lo", 0) <= f.get("mid", 0) <= f.get("hi", 0)):
        errs.append(f"{t}: 적정가 순서 이상 {f.get('lo')}/{f.get('mid')}/{f.get('hi')}")
    b = doc.get("big")
    if b:
        _check_ranks(errs, f"{t} 대단위급 바닥", b.get("bottom"))
        _check_ranks(errs, f"{t} 대단위급 고점", b.get("top"))
        _check_big_scenarios(errs, f"{t} 대단위급", b)
        for name, ps in (doc.get("presets") or {}).items():
            _check_ranks(errs, f"{t} {name} 바닥", ps.get("bottom"))
            _check_ranks(errs, f"{t} {name} 고점", ps.get("top"))
            _check_big_scenarios(errs, f"{t} {name}", ps)
    asof = doc.get("asof")
    if asof:
        d = dt.date.fromisoformat(asof)
        if d > now.date():
            errs.append(f"{t}: 기준일 {asof}이 미래")
        elif (now.date() - d).days > STALE_DAYS:
            errs.append(f"{t}: 기준일 {asof}이 {(now.date() - d).days}일 전 (신선도 실패)")
    # 원인 없는 급변
    if prev_doc and prev_doc.get("asof") != asof:
        pq = prev_doc.get("quarterly") or {}
        pp = (pq.get("p_bottom_in") or pq.get("p_top_in") or {}).get("value")
        if pq.get("phase", "down") != q.get("phase", "down"): pp = None      # 파동 방향이 바뀌면 비교 대상이 아님
        tb0 = ((pq.get("p_bottom_in") or {}).get("table") or {}).get("used"); tb1 = ((q.get("p_bottom_in") or {}).get("table") or {}).get("used")
        if bool(tb0) != bool(tb1): pp = None                                  # 계산 방식이 바뀐 날(과거 비율 표 ↔ 예전 방식)은 비교 대상이 아님
        tbl0 = (pq.get("p_bottom_in") or {}).get("table") or {}; tbl1 = (q.get("p_bottom_in") or {}).get("table") or {}
        if pp is not None and p is not None and tb0 and tb1 and tbl0.get("x_pct") is not None and tbl1.get("x_pct") is not None:      # 6-1. 표를 쓰는 날끼리는 위치로 견준다
            s0 = pq.get("state") or {}; s1 = q.get("state") or {}
            same = (bool(tbl0.get("forced")) == bool(tbl1.get("forced")) and tbl0.get("depth_pct") == tbl1.get("depth_pct")
                    and s0.get("prior_low_date") == s1.get("prior_low_date"))
            dx = tbl1["x_pct"] - tbl0["x_pct"]; d = p - pp
            if same and abs(d) > JUMP_PP and (abs(d) > JUMP_PP + TABLE_PP_PER_X * abs(dx) or d * dx < 0):
                errs.append(f"{t}: 분기급 바닥 확률 {pp}% → {p}% (위치 {tbl0['x_pct']}% → {tbl1['x_pct']}%로는 설명 안 되고 상태 변화 없이 {JUMP_PP}%p 초과)")
            pp = None
        if pp is not None and p is not None and abs(p - pp) > JUMP_PP:
            kind = "bottom" if q.get("p_bottom_in") else "top"
            px0, px1 = prev_doc.get("price"), doc.get("price")
            moved = px0 and px1 and abs(px1 / px0 - 1) * 100 > CAUSE_PRICE_PCT
            st0 = (pq.get("state") or {}).get("direction")
            st1 = (q.get("state") or {}).get("direction")
            ref = (pq.get("state") or {}).get("prior_low" if kind == "bottom" else "run_high")
            if not moved and st0 == st1 and not _explained_by_price(kind, pp, p, px0, px1, ref):
                name = "바닥" if kind == "bottom" else "고점"
                mv = f"{(px1 / px0 - 1) * 100:+.1f}%" if px0 and px1 else "?"
                errs.append(f"{t}: 분기급 {name} 확률 {pp}% → {p}% (가격 {mv}로는 설명 안 되고 파동 변화 없이 {JUMP_PP}%p 초과)")
    return errs


def check_all(new_dir, site_dir, now=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    errs = []
    meta = _load(new_dir, "meta.json")
    summ = _load(new_dir, "tickers.json")
    if not meta or not summ:
        return ["meta.json 또는 tickers.json 없음"]
    gen = meta.get("generated_at")
    try:
        g = dt.datetime.fromisoformat((gen or "").replace("Z", "+00:00"))
        if g > now + dt.timedelta(minutes=10):
            errs.append(f"생성 시각 {gen}이 미래")
    except (ValueError, TypeError, AttributeError):
        errs.append("생성 시각이 없거나 잘못됨")
    try:
        day = dt.date.fromisoformat(meta.get("asof") or "")
        if day > now.date() or (now.date() - day).days > STALE_DAYS:
            errs.append("전체 기준일이 미래이거나 오래됨")
    except (ValueError, TypeError):
        errs.append("전체 기준일이 없거나 잘못됨")
    if summ.get("asof") != meta.get("asof"):
        errs.append("종목 목록 기준일이 전체 기준일과 다름")
    if not summ.get("tickers"):
        errs.append("종목 목록이 비어 있음")
    for x in summ.get("tickers", []):
        t = x["ticker"]
        doc = _load(new_dir, f"t_{t}.json")
        if not doc:
            errs.append(f"{t}: 종목 파일 없음")
            continue
        if not doc.get("asof") or doc["asof"] != meta.get("asof"):
            errs.append(f"{t}: 실제 기준일이 전체 기준일과 다르거나 없음")
            continue
        errs += check_ticker(doc, _load(site_dir, f"t_{t}.json"), now)
    for nm in ("market.json", "econ.json"):
        m = _load(new_dir, nm)
        if m is None:
            continue
        for path, v in _walk_numbers(m):
            if math.isnan(v) or math.isinf(v):
                errs.append(f"{nm}{path}: 빈 값(NaN/inf)")
    return errs


def _output(accepted):
    target = os.environ.get("GITHUB_OUTPUT")
    if target:
        with open(target, "a", encoding="utf-8") as fh:
            print("accepted=" + str(accepted).lower(), file=fh)


def mark_rejected(site_dir, message):
    os.makedirs(site_dir, exist_ok=True)
    meta = _load(site_dir, "meta.json") or {}
    meta["ok"] = False
    w = [x for x in (meta.get("warnings") or []) if isinstance(x, dict) and not x.get("check")]
    w.insert(0, dict(level="warn", check=True,
                     text=message))
    meta["warnings"] = w
    meta["check_failed_at"] = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    with open(os.path.join(site_dir, "meta.json"), "w", encoding="utf-8") as fh:
        json.dump(meta, fh, ensure_ascii=False, indent=1)


def main(argv):
    new_dir = argv[1] if len(argv) > 1 else os.path.join("work", "site_new")
    site_dir = argv[2] if len(argv) > 2 else os.path.join("site", "data")
    errs = check_all(new_dir, site_dir)
    os.makedirs(site_dir, exist_ok=True)
    if not errs:
        for f in os.listdir(new_dir):
            if f.endswith(".json"):
                shutil.copy2(os.path.join(new_dir, f), os.path.join(site_dir, f))
        for f in os.listdir(site_dir):            # 새 결과에 없는 종목 파일(목록에서 뺀 종목)은 지운다
            if f.startswith("t_") and f.endswith(".json") and not os.path.exists(os.path.join(new_dir, f)):
                os.remove(os.path.join(site_dir, f))
        print("checks passed; published", len(os.listdir(new_dir)), "files")
        _output(True)
        return 0
    print("CHECKS FAILED — keeping previous results")
    for e in errs:
        print(" -", e)
    mark_rejected(site_dir, f"오늘 새 계산이 발행 전 검사를 통과하지 못해 이전 결과를 보여 줍니다 ({len(errs)}건: {errs[0]})")
    _output(False)
    os.makedirs(os.path.join("work", "logs"), exist_ok=True)
    with open(os.path.join("work", "logs", "checks.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(errs))
    return 0  # 실패해도 작업은 이어가서 이전 결과+경고를 커밋·배포한다


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--compute-failed":
        mark_rejected(sys.argv[2], "새 계산이 완료되지 않아 이전 결과를 보여 줍니다. 다음 실행에서 다시 시도합니다.")
    else:
        sys.exit(main(sys.argv))
