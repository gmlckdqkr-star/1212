"""격자 변곡점 대시보드 — 전체 실행.

    python run_all.py                          # 오늘 기준, 원자료 받기부터 화면용 JSON까지
    python run_all.py --asof 2026-12-04 --data reference/data --no-fetch   # 기준선 재현
    python run_all.py --steps sims,finalize    # 일부 단계만

모든 계산은 --asof 날짜까지의 자료만 쓴다(미래 정보 차단)."""
import argparse, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.abspath(__file__))
import yaml
TICKERS = list(yaml.safe_load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "config", "tickers.yaml"), encoding="utf-8")).keys())
# walk-forward backtests: family, theta, bounce level x0, bust drift, number of parts (as in the 2026-12 analysis)
BACKTESTS = [("SEMI", 0.25, 0.38, -0.50, 2), ("NDX", 0.20, 0.32, -0.35, 2), ("SPX", 0.15, 0.33, -0.25, 3)]
# 나라·업종 바닥 확률 자체 검증(docs/country_bottom_plan.md): 자기 계열로 1배만, x0 = 0.33, theta·bust는 tickers.yaml 그대로
_TKY = yaml.safe_load(open(os.path.join(ROOT, "config", "tickers.yaml"), encoding="utf-8"))
BACKTESTS_OWN = [(t, _TKY[t]["theta"], 0.33, _TKY[t]["bust"]) for t in ("EWJ", "EWY", "EWT", "INDA", "MCHI", "VGK", "XLE", "XLF", "XLV") if t in _TKY]
STEPS = ["fetch", "macro", "grid", "sims", "backtest", "analogs", "btsum", "calib", "finalize", "touch", "sensitivity", "report", "big", "outlook", "score", "publish"]

PROGRESS = None
def note(msg):
    print(msg, flush=True)
    if PROGRESS:
        with open(PROGRESS, "a") as f: f.write(time.strftime("%H:%M:%S ") + msg + "\n")

def sh(mod, *args, log=None):
    cmd = [sys.executable, "-m", f"gridlab.core.{mod}", *map(str, args)]
    t = time.time(); note(f"  start {mod} {' '.join(map(str, args))}")
    with open(log, "w") if log else open(os.devnull, "w") as fh:
        r = subprocess.run(cmd, cwd=ROOT, stdout=fh, stderr=subprocess.STDOUT)
    note(f"  {mod} {' '.join(map(str, args))} -> {'ok' if r.returncode == 0 else 'FAILED'} ({time.time()-t:.0f}s)")
    if r.returncode != 0:
        raise SystemExit(f"step failed: {mod} {args} (log: {log})")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--asof", default=None, help="기준일 YYYY-MM-DD (기본: 자료의 마지막 거래일)")
    ap.add_argument("--data", default=os.path.join(ROOT, "data_raw"))
    ap.add_argument("--out", default=os.path.join(ROOT, "work"))
    ap.add_argument("--paths", type=int, default=200000)
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 2)
    ap.add_argument("--steps", default=",".join(STEPS))
    ap.add_argument("--no-fetch", action="store_true")
    ap.add_argument("--no-calib", action="store_true", help="보정 없이 이전 분석 방식 그대로(기준선 회귀용)")
    ap.add_argument("--skip-backtest", action="store_true", help="이번 주 백테스트·보정 결과를 재사용")
    a = ap.parse_args()
    steps = [s for s in a.steps.split(",") if s]
    if a.no_fetch and "fetch" in steps: steps.remove("fetch")
    if "fetch" in steps:
        from gridlab.data import fetch
        fetch.fetch_all(a.data)
    # Keep model and market dates on the last US session. Only the live Japan CPI
    # comparison may show an official release collected after that session.
    live_publish = a.asof is None and "publish" in steps
    if a.asof is None:
        import pandas as pd
        a.asof = str(pd.read_csv(os.path.join(a.data, "yf_SPY.csv"), index_col=0).index[-1])[:10]
    if a.no_calib: os.environ["GRIDLAB_CALIB"] = "0"
    os.environ.update(GRIDLAB_ASOF=a.asof, GRIDLAB_DATA=os.path.abspath(a.data), GRIDLAB_OUT=os.path.abspath(a.out), GRIDLAB_PATHS=str(a.paths))
    if live_publish:
        import pandas as pd
        os.environ["GRIDLAB_JAPAN_DISPLAY_ASOF"] = pd.Timestamp.now(tz="UTC").date().isoformat()
    else:
        os.environ.pop("GRIDLAB_JAPAN_DISPLAY_ASOF", None)
    os.makedirs(a.out, exist_ok=True); logs = os.path.join(a.out, "logs"); os.makedirs(logs, exist_ok=True)
    global PROGRESS; PROGRESS = os.path.join(logs, "progress.txt")
    for nm in ("big_failed.txt", "ticker_failed.txt"):
        bf = os.path.join(a.out, nm)
        if os.path.exists(bf): os.remove(bf)
    for nm in ("outlook.json", "score.json"):       # 오늘 계산이 실패하면 어제 값이 남지 않게
        fp = os.path.join(a.out, nm)
        if os.path.exists(fp) and ("outlook" in steps if nm == "outlook.json" else "score" in steps): os.remove(fp)
    if a.skip_backtest:
        steps = [s for s in steps if s not in ("backtest", "analogs", "btsum", "calib")]
        note("  backtest reused from cache (weekly refresh)")
    global TICKERS
    miss = [t for t in TICKERS if not os.path.exists(os.path.join(a.data, f"yf_{t}.csv"))]
    if miss:
        note(f"  no price file for {miss}: skipped"); TICKERS = [t for t in TICKERS if t not in miss]
    print(f"as-of {a.asof} | data {a.data} | out {a.out} | paths {a.paths} | jobs {a.jobs}", flush=True)
    pool = ThreadPoolExecutor(a.jobs)
    def run1(c):
        if c[0][0] != "big_generic": return sh(*c[0], log=c[1])
        try: sh(*c[0], log=c[1])   # 대단위급 일반판 실패는 그 종목만 빼고 계속
        except SystemExit as e:
            with open(os.path.join(a.out, "big_failed.txt"), "a") as fh: fh.write(f"{c[0][1]}: {e}\n")
    def par(calls):
        list(pool.map(run1, calls))
    if "macro" in steps:
        for nm in ("macro_market.json", "macro_econ.json", "macro_intl.json", "macro_global.json", "macro_sent.json"):      # 이번에 실패하면 지난 계산이 오늘 것처럼 남지 않게
            fp = os.path.join(a.out, nm)
            if os.path.exists(fp): os.remove(fp)
        r = subprocess.run([sys.executable, "-c", "from gridlab.macro import market, snapshot, intl, global_risk, sentiment\nfor m in (market, snapshot, intl, global_risk, sentiment):\n    try: m.build(); print('ok', m.__name__)\n    except Exception as e: print('FAILED', m.__name__, repr(e))"],
                           cwd=ROOT, capture_output=True, text=True)
        print("  macro:", r.stdout.strip().replace("\n", " | "), r.stderr.strip()[-300:], flush=True)
    if "grid" in steps: sh("grid_fair", log=f"{logs}/grid.txt")
    if "sims" in steps or "backtest" in steps:
        calls = []
        if "sims" in steps: calls += [(("run_sim", tk, a.paths), f"{logs}/sim_{tk}.txt") for tk in TICKERS]
        if "backtest" in steps:
            for fam, th, x0, bust, k in BACKTESTS:
                calls += [(("backtest", fam, th, x0, bust, p, k, "_F", 0.15, 0.5, 0.15), f"{logs}/bt_{fam}_{p}.txt") for p in range(k)]
            calls += [(("backtest", t, th, x0, bust, 0, 1, "_F", 0.15, 0.5, 0.15, "L1"), f"{logs}/bt_{t}_0.txt") for t, th, x0, bust in BACKTESTS_OWN
                      if os.path.exists(os.path.join(a.data, f"yf_{t}.csv"))]
        if "big" in steps:
            calls += [(("run_big",), f"{logs}/run_big.txt")]
            calls += [(("big_generic", tk), f"{logs}/big_{tk}.txt") for tk in TICKERS if tk != "SOXL"]
        par(calls)
    if "analogs" in steps: par([(("analog2", u), f"{logs}/analog_{u}.txt") for u in ("SEMI", "NDX")])
    if "btsum" in steps:
        sh("bt_analysis", "SEMI", "NDX", "SPX", log=f"{logs}/bt_analysis.txt"); sh("bt_summary_final", log=f"{logs}/bt_summary.txt")
    if "calib" in steps and os.environ.get("GRIDLAB_CALIB", "1") != "0":
        r = subprocess.run([sys.executable, "-m", "gridlab.calib.calibrate"], cwd=ROOT, stdout=open(f"{logs}/calib.txt", "w"), stderr=subprocess.STDOUT)
        bad = os.path.join(a.out, "calib_failed.txt")
        if r.returncode != 0 or not os.path.exists(os.path.join(a.out, "calibration.json")):
            note("  calib FAILED"); open(bad, "w").write(str(r.returncode))      # 화면에 밝히고, 이번 주 캐시로 저장하지 않는다(daily.yml)
        else:
            if os.path.exists(bad): os.remove(bad)
            print("  calib -> done", flush=True)
    if "finalize" in steps:
        try:  # 지금 위치의 과거 비율 표(docs/state_table_plan.md) → work/hold_table.json. 실패하면 표 없이(예전 방식) 계속
            subprocess.run([sys.executable, "-m", "gridlab.calib.hold_now"], cwd=ROOT, stdout=open(f"{logs}/hold_now.txt", "w"), stderr=subprocess.STDOUT, check=True)
            print("  hold_now -> done", flush=True)
        except Exception as e:
            note(f"  hold table failed, continuing without it: {e}")
        sh("finalize", *TICKERS, log=f"{logs}/finalize.txt")
    if "touch" in steps: sh("touch_tables", log=f"{logs}/touch.txt")
    if "sensitivity" in steps: sh("sensitivity", log=f"{logs}/sensitivity.txt")
    if "report" in steps: sh("build_report", log=f"{logs}/report.txt")
    if "big" in steps:
        if "sims" not in steps and "backtest" not in steps:
            par([(("run_big",), f"{logs}/run_big.txt")] + [(("big_generic", tk), f"{logs}/big_{tk}.txt") for tk in TICKERS if tk != "SOXL"])
        try:  # 대단위급이 실패해도 분기급·지표는 발행한다 (화면에 경고 표시)
            for m in ("big2", "big3", "components", "sent_events", "integrate"): sh(m, log=f"{logs}/{m}.txt")
            if os.environ.get("GRIDLAB_CALIB", "1") != "0": sh("presets", log=f"{logs}/presets.txt")
        except SystemExit as e:
            note(f"  big frame failed, continuing without it: {e}")
            with open(os.path.join(os.environ["GRIDLAB_OUT"], "big_failed.txt"), "a") as fh: fh.write(f"SOXL: {e}\n")
    for m in ("outlook", "score"):          # 실패해도 나머지는 발행한다(화면에 '자료 없음')
        if m in steps:
            try: sh(m, log=f"{logs}/{m}.txt")
            except SystemExit as e: note(f"  {m} failed, continuing without it: {e}")
    if "publish" in steps:
        from gridlab.calib import bottom_skill      # 바닥 확률 구별력 검증(docs/bottom_skill_plan.md) → work/bottom_skill.json
        bottom_skill.build()
        from gridlab.publish import build_json
        build_json.main()
        try:                                  # 알림 판정이 실패해도 발행은 그대로
            from gridlab.publish import alerts
            alerts.build()
        except Exception as e:
            note(f"  alerts failed, continuing without it: {e}")
    print("done", flush=True)

if __name__ == "__main__":
    main()
