"""SOXL 대단위급 검사 3종 (2026-12 외부 검토 A3). 고정된 가격·날짜가 남아 있으면 깨지도록 만든 검사다.

  (가) scale  : SOXL·SOXX 가격 전체(시가·고가·저가·종가·수정종가·배당)에 0.9를 곱한 자료 사본으로 다시 돌린다.
                확률(대바닥 확률, S1~S4·세부, 방법별 줄, 날짜별 누적, 고점 시기, 연도별 고점)은 그대로,
                가격 분위수(바닥·고점·신저가)는 0.9배여야 한다. 달러 값이 정해진 표(터치·확인선·초과)는 뺀다.
  (나) newlow : 마지막 거래일 다음 날에 '반도체 지수 -13%, SOXL -39%(저가 20달러)'를 덧붙인 사본으로 돌린다.
                오류 없이 돌고, 사이클 저점·'유지' 줄·날짜별 표 첫 줄이 새 저가·새 기준일로 바뀌고, A1 검사를 통과해야 한다.
  (다) ref    : 참고값(fixture JSON)과 비교한다. 확률 ±1.5%p, 가격 ±5%. 벗어나도 실패로 끝내지 않고 차이를 보고한다.

    python tests/bigframe_checks.py --data <원자료> --asof YYYY-MM-DD --work <작업 폴더> [--paths N] [--tests scale,newlow,ref]
                                    [--fixture tests/fixtures/integrated_SOXL_2026-12-07.json] [--report 결과.md]
"""
import argparse, json, os, shutil, subprocess, sys, time
import numpy as np, pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
MODS = ["run_big", "big2", "big3", "components", "sent_events", "integrate"]
rows = []


def run_big(data, asof, out, paths):
    os.makedirs(out, exist_ok=True)
    f = os.path.join(out, "integrated_SOXL.json")
    if os.environ.get("BFC_REUSE") == "1" and os.path.exists(f):        # 시험 중 다시 돌리지 않기
        return json.load(open(f, encoding="utf-8"))
    env = dict(os.environ, GRIDLAB_ASOF=asof, GRIDLAB_DATA=os.path.abspath(data), GRIDLAB_OUT=os.path.abspath(out), GRIDLAB_PATHS=str(paths), GRIDLAB_CALIB="0")
    for m in MODS:
        t = time.time()
        r = subprocess.run([sys.executable, "-m", f"gridlab.core.{m}"], cwd=ROOT, env=env, capture_output=True, text=True)
        open(os.path.join(out, f"log_{m}.txt"), "w").write(r.stdout + r.stderr)
        print(f"  {os.path.basename(out)}: {m} {'ok' if r.returncode == 0 else 'FAILED'} ({time.time()-t:.0f}s)", flush=True)
        if r.returncode != 0:
            raise SystemExit(f"{m} failed in {out}:\n{(r.stdout + r.stderr)[-2000:]}")
    return json.load(open(os.path.join(out, "integrated_SOXL.json"), encoding="utf-8"))


def chk(test, item, ok, new, ref, diff=""):
    rows.append(dict(test=test, item=item, ok=bool(ok), new=new, ref=ref, diff=diff))


def _csv_rw(src, dst, fn):
    df = pd.read_csv(src, index_col=0)
    df = fn(df)
    df.to_csv(dst)


def copy_data(src, dst):
    if os.path.exists(dst): shutil.rmtree(dst)
    shutil.copytree(src, dst)


# ---------------- (가) 가격 척도 ----------------
def scaled_data(src, dst, f=0.9):
    copy_data(src, dst)
    for t in ("SOXL", "SOXX"):
        p = os.path.join(dst, f"yf_{t}.csv")
        def sc(df):
            for c in ("Open", "High", "Low", "Close", "Adj Close", "Dividends"):
                if c in df.columns: df[c] = df[c]*f
            return df
        _csv_rw(p, p, sc)


def _probs(g):
    """가격 척도에 영향받지 않아야 하는 값들(확률·날짜)."""
    d = {"p_hold": g["p_hold"]}
    for x in g["scenarios"]: d["scenario " + x["scenario"]] = x["prob"]
    for x in g["method_votes"]:
        for k in ("S1", "S2", "S3", "S4"): d[f"{x['method'][:2]} {k}"] = x[k]
    for x in g["bottom_by_date"][1:]: d["bottom_by_date " + x["date"]] = x["p"]
    for x in g["top_by_date"]: d["top_by_date " + x["date"]] = x["p"]
    for x in g["top_year_marg"]: d["top_year " + x["label"]] = round(x["prob"]*100, 2)
    for k in ("p_top_ge302", "p_top_lt_now"): d[k] = g[k]
    for i, v in enumerate(g["level_ensemble"].values()): d[f"수준 앙상블 {i+1}구간"] = v      # 이름표는 경계 가격이라 척도에 따라 바뀐다
    for i, v in enumerate(g["date_ensemble"].values()): d[f"시점 앙상블 {i+1}구간"] = v
    for k in ("bottom_date_q", "top_date_q", "newlow_date_q"):
        for q, v in g[k].items(): d[f"{k}[{q}]"] = v
    return d


def _prices(g):
    d = {}
    for k in ("bottom_all_q", "top_all_q", "newlow_q"):
        for q, v in g[k].items(): d[f"{k}[{q}]"] = v
    for x in g["scenarios"]:
        for k in ("bot_q50", "top_q50"): d[f"{x['scenario']} {k}"] = x[k]
    return d


def test_scale(base, scaled, f=0.9):
    a, b = _probs(base), _probs(scaled)
    for k in a:
        if isinstance(a[k], str):
            chk("가 척도", k, a[k] == b.get(k), b.get(k), a[k])
        else:
            dd = abs(float(b.get(k, np.nan)) - float(a[k])); chk("가 척도", k, dd <= 0.11, b.get(k), a[k], f"{dd:.2f}%p")
    pa, pb = _prices(base), _prices(scaled)
    for k in pa:
        exp = f*float(pa[k]); got = float(pb.get(k, np.nan))
        r = (0.05 if k.startswith("top") or "top_q" in k else 0.005)*(1 + f) + 1e-9   # 결과 파일 반올림(고점 소수 첫째, 바닥 둘째 자리)이 두 번 들어간다
        # + 상대 0.01%: 경로 안에서 값이 딱 같아지는 경우(예: 하루 저가가 종가와 같게 잘린 날)는 0.9를 곱하면 부동소수 반올림에 따라
        #   비교 결과가 갈릴 수 있다. 20만 경로 중 몇 개라 확률은 0.01%p, 가격 분위수는 0.01% 안팎만 움직인다(고정 가격이면 수 % 어긋난다).
        ok = abs(got - exp) <= r + 1e-4*abs(exp)
        chk("가 척도", k + " ×0.9", ok, got, round(exp, 4), f"{(got/exp-1)*100 if exp else 0:.2f}%")
    cs_a, cs_b = base.get("cycle_state"), scaled.get("cycle_state")
    for k in [] if cs_a is None else ("low", "top", "rebound_high", "soxl_close", "soxx_close"):
        chk("가 척도", f"사이클 상태 {k} ×0.9", abs(cs_b[k] - f*cs_a[k]) <= 1e-4*abs(cs_a[k]), cs_b[k], f*cs_a[k])


# ---------------- (나) 저점 갱신 ----------------
def newlow_data(src, dst, asof, idx_drop=0.13, etf_drop=0.39, etf_low=20.0):
    copy_data(src, dst)
    nd = (pd.Timestamp(asof) + pd.offsets.BDay(1)).strftime("%Y-%m-%d")
    for fn in os.listdir(dst):
        if not (fn.startswith("yf_") and fn.endswith(".csv")): continue
        p = os.path.join(dst, fn)
        df = pd.read_csv(p, index_col=0)
        keep = [i for i, x in enumerate(df.index.astype(str)) if x[:10] <= asof]
        df = df.iloc[keep]
        if not len(df): continue
        last = df.iloc[-1].copy(); c0 = float(last["Close"]); r = last.copy()
        for c in ("Open", "High", "Low", "Close"): r[c] = c0
        if "Adj Close" in r: r["Adj Close"] = float(last["Adj Close"])
        for c in ("Volume", "Dividends", "Stock Splits", "Capital Gains"):
            if c in r: r[c] = 0.0
        t = fn[3:-4]
        if t in ("SOXX", "_SOX", "_ICESEMI", "SMH", "SOXQ"):
            r["Close"] = r["Low"] = c0*(1 - idx_drop)
            if "Adj Close" in r: r["Adj Close"] = float(last["Adj Close"])*(1 - idx_drop)
        if t == "SOXL":
            r["Close"] = c0*(1 - etf_drop); r["Low"] = min(etf_low, r["Close"])
            if "Adj Close" in r: r["Adj Close"] = float(last["Adj Close"])*(1 - etf_drop)
        li = str(df.index[-1]); r.name = nd + li[10:]          # 원자료와 같은 날짜 모양(시간대 붙은 것은 그대로)
        df = pd.concat([df, r.to_frame().T]); df.index.name = "Date"
        df.to_csv(p)
    return nd


def test_newlow(g, nd, out, data):
    cs = g["cycle_state"]
    chk("나 저점 갱신", "오류 없이 계산", True, "ok", "ok")
    chk("나 저점 갱신", "사이클 상태 기준일", cs["asof"] == nd, cs["asof"], nd)
    chk("나 저점 갱신", "사이클 저점 = 새 저가 20", abs(cs["low"] - 20.0) < 1e-6, cs["low"], 20.0)
    chk("나 저점 갱신", "사이클 저점 날짜", cs["low_date"] == nd, cs["low_date"], nd)
    chk("나 저점 갱신", "하락 국면 가정 유지(valid)", cs["valid"], cs["valid"], True, "; ".join(cs["reasons"]))
    chk("나 저점 갱신", "'유지' 줄(터치 표 첫 줄) 가격", abs(g["touch_bottom"][0]["level"] - 20.0) < 1e-6, g["touch_bottom"][0]["level"], 20.0)
    chk("나 저점 갱신", "터치 표의 다른 줄은 모두 새 저점 아래", all(x["level"] < 20.0 for x in g["touch_bottom"][1:]), [x["level"] for x in g["touch_bottom"][1:4]], "<20")
    chk("나 저점 갱신", "순위표 '유지' 칸 이름", g["bottom_band_marg"][0]["label"].startswith("$20.00"), g["bottom_band_marg"][0]["label"], "$20.00 (유지)")
    chk("나 저점 갱신", "날짜별 표 첫 줄 = 새 기준일", g["bottom_by_date"][0]["date"] == nd, g["bottom_by_date"][0]["date"], nd)
    chk("나 저점 갱신", "확인선 표 끝 줄 = 새 저점×5", abs(g["trigger_up"][-1]["level"] - 100.0) < 1e-6, g["trigger_up"][-1]["level"], 100.0)
    old_low = [x for x in json.dumps(g, ensure_ascii=False).split('"') if "24.61" in x]
    chk("나 저점 갱신", "결과에 옛 저점(24.61) 이름표 없음", not old_low, old_low[:3], "[]")
    # A1 검사(발행 형식으로 바꿔서)
    os.environ["GRIDLAB_OUT"] = os.path.abspath(out); os.environ["GRIDLAB_ASOF"] = nd; os.environ["GRIDLAB_DATA"] = os.path.abspath(data)
    import importlib, gridlab.settings as S; importlib.reload(S)
    from gridlab.publish import build_json as bj, checks; importlib.reload(bj)
    b = bj.big("SOXL"); errs = []
    checks._check_big_scenarios(errs, "SOXL", b)
    chk("나 저점 갱신", "A1 검사(S1~S4 합 100, 세부·머리 숫자·앙상블)", not errs, errs, "[]")


# ---------------- (다) 참고값 비교 ----------------
def test_ref(g, ref, tag="다 참고값"):
    def prob(item, a, b, tol=1.5):
        d = abs(float(a) - float(b)); chk(tag, item, d <= tol, round(float(a), 1), b, f"{d:.1f}%p")
    def price(item, a, b, tol=5.0):
        d = abs(float(a)/float(b) - 1)*100; chk(tag, item, d <= tol, round(float(a), 2), b, f"{d:.1f}%")
    rm = ref.get("_meta", {})
    cs = g["cycle_state"]
    for k, rk in (("soxl_close", "soxl_close"), ("soxx_close", "soxx_close"), ("low", "cycle_low"), ("rebound_high", "rebound_high")):
        if rk in rm: price(f"입력 {k}", cs[k], rm[rk], 0.05)
    prob("대바닥 이미 형성 확률", g["p_hold"], ref["p_hold"])
    sa = {x["scenario"].split()[0]: x["prob"] for x in g["scenarios"]}; sb = {x["scenario"].split()[0]: x["prob"] for x in ref["scenarios"]}
    for k in sb: prob(f"시나리오 {k}", sa[k], sb[k])
    ma = {x["method"][:1]: x for x in g["method_votes"]}; mb = {x["method"][:1]: x for x in ref["method_votes"]}
    for k in mb:
        for s in ("S1", "S2", "S3", "S4"): prob(f"방법 {k} {s}", ma[k][s], mb[k][s])
    ta = {round(x["level"], 2): x for x in g["trigger_up"]}; tb = {round(x["level"], 2): x for x in ref["trigger_up"]}
    for K in (50.0, 60.0, 75.0, 100.0):
        if K in ta and K in tb:
            prob(f"확인선 {K:.0f}달러 도달", ta[K]["p_reach"], tb[K]["p_reach"]); prob(f"확인선 {K:.0f}달러 도달 시 유지", ta[K]["p_hold_given"], tb[K]["p_hold_given"])
    da = {round(x["level"], 2): x["p_le"] for x in g["touch_bottom"]}; db = {round(x["level"], 2): x["p_le"] for x in ref["touch_bottom"]}
    for K in sorted(db, reverse=True):
        if K in (24.61, 18.0, 12.0, 7.0, 4.0, 1.0) and K in da: prob(f"하방 터치 {K}달러", da[K], db[K])
    ba = g["bottom_by_date"]; bb = ref["bottom_by_date"]
    prob("날짜별 바닥 누적: 기준일", ba[0]["p"], bb[0]["p"])
    xa = {x["date"]: x["p"] for x in ba}
    for x in bb[1:6]:
        if x["date"] in xa: prob(f"날짜별 바닥 누적: {x['date']}", xa[x["date"]], x["p"])
    price("다음 대고점 중앙(달러)", g["top_all_q"]["50"], ref["top_all_q"]["50"])
    d = abs(np.busday_count(pd.Timestamp(ref["top_date_q"]["50"]).date(), pd.Timestamp(g["top_date_q"]["50"]).date()))
    chk(tag, "다음 대고점 시기 중앙", d <= 21, g["top_date_q"]["50"], ref["top_date_q"]["50"], f"{d}거래일")
    prob("다음 대고점 302달러(직전 대고점) 이상", g["p_top_ge302"], ref["p_top_ge302"])
    prob("다음 대고점 100달러 이상", g["p_top_ge100"], ref["p_top_ge100"])
    ya = {x["label"]: x["prob"]*100 for x in g["top_year_marg"]}; yb = {x["label"]: x["prob"]*100 for x in ref["top_year_marg"]}
    if "2028년" in yb: prob("다음 대고점이 2028년일 확률", ya.get("2028년", 0), yb["2028년"])


def report(path, title):
    R = pd.DataFrame(rows)
    L = [f"# {title}", ""]
    for t, grp in R.groupby("test", sort=False):
        L.append(f"- {t}: {len(grp)}개 중 {int(grp['ok'].sum())}개 통과")
    L += ["", "| 검사 | 항목 | 새 값 | 기준 | 차이 | 통과 |", "|---|---|---|---|---|---|"]
    for r in rows:
        L.append(f"| {r['test']} | {r['item']} | {r['new']} | {r['ref']} | {r['diff']} | {'✓' if r['ok'] else '✗'} |")
    txt = "\n".join(L) + "\n"
    if path: open(path, "w", encoding="utf-8").write(txt)
    return R, txt


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True); ap.add_argument("--asof", required=True); ap.add_argument("--work", required=True)
    ap.add_argument("--paths", type=int, default=50000); ap.add_argument("--tests", default="scale,newlow")
    ap.add_argument("--fixture", default=None); ap.add_argument("--report", default=None); ap.add_argument("--base", default=None, help="이미 계산한 기준 결과 폴더(있으면 다시 돌리지 않음)")
    a = ap.parse_args(); tests = a.tests.split(",")
    os.makedirs(a.work, exist_ok=True)
    base_out = a.base or os.path.join(a.work, "base")
    base = json.load(open(os.path.join(base_out, "integrated_SOXL.json"), encoding="utf-8")) if a.base else run_big(a.data, a.asof, base_out, a.paths)
    if "ref" in tests and a.fixture:
        test_ref(base, json.load(open(a.fixture, encoding="utf-8")))
    if "scale" in tests:
        d = os.path.join(a.work, "data_scaled")
        if not (os.environ.get("BFC_REUSE") == "1" and os.path.exists(d)): scaled_data(a.data, d)
        test_scale(base, run_big(d, a.asof, os.path.join(a.work, "scaled"), a.paths))
    if "newlow" in tests:
        d = os.path.join(a.work, "data_newlow"); nd = newlow_data(a.data, d, a.asof)       # 빠르다(파일 복사)
        try: g = run_big(d, nd, os.path.join(a.work, "newlow"), a.paths)
        except SystemExit as e:
            chk("나 저점 갱신", "오류 없이 계산", False, str(e)[-300:], "ok"); g = None
        if g: test_newlow(g, nd, os.path.join(a.work, "newlow"), d)
    R, txt = report(a.report, f"SOXL 대단위급 검사 (기준일 {a.asof}, 경로 {a.paths})")
    print(txt)
    must = R[R["test"] != "다 참고값"]
    print(f"필수 검사(가·나): {len(must)}개 중 실패 {int((~must['ok']).sum())}개 / 참고값 비교(다): 벗어남 {int((~R[R['test'] == '다 참고값']['ok']).sum())}개")
    sys.exit(1 if (~must["ok"]).any() else 0)


if __name__ == "__main__":
    main()
