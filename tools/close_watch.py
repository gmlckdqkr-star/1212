"""장 마감 지킴이 (2026-12-18, Hee "업데이트가 랜덤하고 느리다").

GitHub 예약 실행은 정한 시각보다 3~9시간 늦게, 그때그때 다르게 도착한다(실제 기록: 12-08 8.5~9.5h, 12-17 3~5.5h).
그래서 예약 시각에 바로 계산하지 않고, 이 지킴이가 먼저 깨어나서 미국 장 마감(뉴욕 16:20)까지 기다렸다가
야후에 그날 마감 가격이 들어온 것을 확인하자마자 계산(daily.yml)을 바로 시작시킨다. 수동 실행(workflow_dispatch)은 늦지 않고 몇 초 만에 시작된다.

판단(뉴욕 시각 기준):
  · 대상 거래일 = 마감 처리 시각(16:20)이 이미 지난 가장 최근 평일.
  · 앱 자료(meta.json)의 asof가 대상 거래일 이상이면 할 일 없음.
  · 계산(daily.yml)이 이미 돌고 있거나 기다리는 중이면 맡기고 끝.
  · SPY의 마감 가격 날짜가 대상 거래일이면 계산 시작. 대상 거래일보다 앞이면 그날은 휴장 → 할 일 없음.
  · 다음 마감이 이 실행의 남은 시간 안에 오면 그때까지 잠들었다가 위를 다시 본다. 너무 멀면 끝낸다(다음 예약이 맡음).
환경 변수: GH_TOKEN, GITHUB_REPOSITORY, BRANCH(기본 브랜치), BUDGET_MIN(이 실행이 쓸 수 있는 분, 기본 330)
"""
import json, os, subprocess, sys, time
import datetime as dt
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def ny_now():
    import pandas as pd
    return pd.Timestamp.now(tz="America/New_York")


def cutoff(day):
    """그 날짜의 마감 처리 시각(뉴욕 16:20)."""
    import pandas as pd
    return pd.Timestamp(day.strftime("%Y-%m-%d") + " 16:20", tz="America/New_York")


def target_day(now):
    """16:20이 이미 지난 가장 최근 평일(날짜, 뉴욕)."""
    d = now.normalize()
    while d.weekday() >= 5 or now < cutoff(d):
        d -= dt.timedelta(days=1)
    return d


def next_cutoff(now):
    d = now.normalize()
    while d.weekday() >= 5 or now >= cutoff(d):
        d += dt.timedelta(days=1)
    return cutoff(d)


def gh(*args):
    r = subprocess.run(["gh", "api", *args], capture_output=True, text=True, timeout=60)
    if r.returncode != 0: raise RuntimeError(r.stderr.strip()[:200])
    return r.stdout


def app_asof(repo, branch):
    """기본 브랜치에 올라간 site/data/meta.json의 asof(자료 기준 거래일)."""
    import base64
    j = json.loads(gh(f"repos/{repo}/contents/site/data/meta.json?ref={branch}"))
    m = json.loads(base64.b64decode(j["content"]))
    return str(m.get("asof", ""))[:10], bool(m.get("ok", True))


def daily_busy(repo):
    for s in ("in_progress", "queued", "waiting", "pending"):
        j = json.loads(gh(f"repos/{repo}/actions/workflows/daily.yml/runs?status={s}&per_page=5"))
        if j.get("total_count", 0): return True
    return False


def spy_close_day():
    """야후 차트 응답 meta로 본 SPY의 '정규장이 끝난' 가장 최근 날짜(뉴욕). 계산(fetch.py)이 빈 종가를 채우는 것과 같은 규칙. 실패하면 None."""
    import pandas as pd
    from gridlab.data.fetch import _quote_meta, _meta_close
    p, ts, end = _meta_close(_quote_meta("SPY"))
    if p is None: return None
    if ts >= end - pd.Timedelta(minutes=1): return ts.normalize()
    return ts.normalize() - dt.timedelta(days=1)          # 장중 시각이면 그날은 아직 안 끝남


def dispatch(repo, branch):
    gh("-X", "POST", f"repos/{repo}/actions/workflows/daily.yml/dispatches", "-f", f"ref={branch}")


def decide(now, asof, busy, spy_day):
    """순수 판단(시험용). 반환: ('run'|'done'|'busy'|'wait_data'|'holiday', 대상 거래일 문자열)"""
    tgt = target_day(now)
    t = tgt.strftime("%Y-%m-%d")
    if asof >= t: return "done", t
    if busy: return "busy", t
    if spy_day is None: return "wait_data", t
    s = spy_day.strftime("%Y-%m-%d")
    if s >= t: return "run", t
    if now >= cutoff(tgt) + dt.timedelta(hours=2): return "holiday", t   # 마감 2시간 뒤에도 그날 가격이 없으면 휴장일
    return "wait_data", t


def main():
    repo, branch = os.environ["GITHUB_REPOSITORY"], os.environ.get("BRANCH", "main")
    budget = dt.timedelta(minutes=float(os.environ.get("BUDGET_MIN", "330")))
    start = ny_now()
    while True:
        now = ny_now()
        left = start + budget - now
        try:
            asof, accepted = app_asof(repo, branch)
            if not accepted: asof = ""
            busy = daily_busy(repo)
        except Exception as e:
            print(f"  github api: {e}", flush=True); asof, busy = "", True
        spy = spy_close_day() if not busy and asof < target_day(now).strftime("%Y-%m-%d") else None
        what, t = decide(now, asof, busy, spy)
        print(f"{now:%Y-%m-%d %H:%M} NY | 대상 {t} | 앱 자료 {asof or '?'} | 계산 중 {busy} | SPY 마감 {spy.strftime('%Y-%m-%d') if spy is not None else '-'} → {what}", flush=True)
        if what == "run":
            dispatch(repo, branch); print("  계산 시작시킴(daily.yml)", flush=True); return
        if what in ("wait_data", "busy") and left > dt.timedelta(minutes=10):
            time.sleep(300); continue                 # 계산 중이면 끝날 때까지 지켜봄(건너뛰기만 하는 40초짜리 예약 실행일 수도 있음)
        # done / holiday / 시간이 모자람 → 다음 마감까지 기다릴 수 있으면 기다림
        nc = next_cutoff(now)
        if nc - now < left - dt.timedelta(minutes=5):
            wait = (nc - now).total_seconds() + 30
            print(f"  다음 마감 처리 시각 {nc:%m-%d %H:%M} NY까지 {wait/60:.0f}분 기다림", flush=True)
            time.sleep(wait); continue
        print("  다음 마감이 이 실행 시간 밖 → 끝(다음 예약이 맡음)", flush=True)
        return


if __name__ == "__main__":
    main()
