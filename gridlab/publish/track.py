"""실전 기록장 (2026-12-09, Hee 요청 B).

매일 발행한 숫자를 한 줄씩 track/forecasts.csv에 남기고, 결과가 확정되면 채점해 site/data/track.json에 싣는다.
GitHub 실행기가 발행 검사를 통과한 예측과 재계산 증거를 저장한다. 실제 기기에서 열람했는지는 확인하지 않는다.

기록하는 것 (kind)
  bottom  분기급 하락 중의 바닥 확률(계산값 value, 화면 표시 여부 shown, 과거 평균 base). 기준 ref = 직전 저점(종목 가격).
          깨짐(0): 기록일 뒤 종목 일중 저가가 직전 저점 아래로 내려감. 지켜짐(1): 그 전에 분기급 상승 파동으로 바뀜(바닥 확정).
  top     분기급 상승 중의 고점 확률. ref = 이번 상승 최고가. 깨짐(0): 일중 고가가 그 위로. 지켜짐(1): 그 전에 하락 파동으로 바뀜.
  score   가격 위치 점수(1~10, validated). 252거래일 뒤 종가 수익률(%)을 결과로 적는다.
  crash / surge  S&P500 1년 안 −20% / +30% 확률. SPY 일중 저가·고가로 252거래일 안에 닿았는지(닿으면 바로 1, 안 닿고 지나면 0).
          (전망 계산은 배당 포함 지수 기준이라 SPY 가격으로 채점하면 조금 박하다)

2026-12-14(docs/state_table_result.md): 바닥 확률이 '지금 위치의 과거 비율'(표)로 바뀌었다. 그 값으로 낸 줄은 method=table로 적고,
base에는 그 묶음의 평균 비율(늘 평균만 말했을 때의 값)을 적어 실전에서도 평균과 견준다. 채점 요약은 표로 시작한 하락과
그 전에 예전 계산값으로 시작한 하락을 따로 센다(방법이 다른 숫자를 한 성적으로 섞지 않는다).

새 기록에서 같은 날짜·종목·종류는 최초 발행 검사 통과 값을 채점한다. 후속 값은 별도 기록에 남긴다.
이전 정책으로 기록된 줄은 최초 값이라고 가정하지 않는다. 같은 하락을 매일 기록하므로 채점 요약은
하락 하나를 한 번으로 센다(그 하락에서 처음 기록한 날의 값).

사용: python -m gridlab.publish.track site/data data_raw
"""
import csv, json, os, sys
import numpy as np, pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LOG = os.path.join(ROOT, "track", "forecasts.csv")
COLS = ["asof", "ticker", "kind", "value", "shown", "base", "ref", "ref_date", "validated", "y", "resolved", "method", "accepted_at", "snapshot_generated_at", "run_id", "run_attempt", "score_eligibility"]
REVISIONS = os.path.join(ROOT, "track", "forecast_revisions.csv")
H = 252


def _prices(data, t):
    f = os.path.join(data, f"yf_{t}.csv")
    if not os.path.exists(f): return None
    df = pd.read_csv(f, index_col=0)
    df.index = pd.to_datetime([str(x)[:10] for x in df.index])
    return df[~df.index.duplicated(keep="last")].sort_index()


def today_rows(site):
    tk = json.load(open(os.path.join(site, "tickers.json")))
    asof = tk["asof"]; rows = []
    for x in tk.get("tickers", []):
        if x.get("held"): continue                    # 직전 값을 붙들어 둔 종목은 그날의 새 예측이 아니다
        t = x["ticker"]; f = os.path.join(site, f"t_{t}.json")
        q = (json.load(open(f)).get("quarterly") or {}) if os.path.exists(f) else {}
        st = q.get("state") or {}
        if q.get("phase") == "up":
            p = q.get("p_top_in") or {}
            if p.get("value") is not None:
                rows.append(dict(asof=asof, ticker=t, kind="top", value=p["value"], shown=int(not p.get("demoted")), base="",
                                 ref=st.get("run_high"), ref_date=st.get("run_high_date") or "", validated=""))
        elif q:
            p = q.get("p_bottom_in") or {}
            if p.get("value") is not None and st.get("prior_low") is not None:
                tb = p.get("table") or {}; used = bool(tb.get("used")) and not p.get("demoted")      # 큰 숫자가 '지금 위치의 과거 비율'인 날
                base = tb.get("base") if used else p.get("base")
                rows.append(dict(asof=asof, ticker=t, kind="bottom", value=p["value"], shown=int(not p.get("demoted")), base=base if base is not None else "",
                                 ref=st["prior_low"], ref_date=st.get("prior_low_date") or "", validated="", method=("steady" if tb.get("day") is not None else "table") if used else ""))
        if x.get("score") is not None:
            rows.append(dict(asof=asof, ticker=t, kind="score", value=x["score"], shown=1, base="", ref=x.get("price"), ref_date=asof, validated=int(bool(x.get("score_ok")))))
    of = os.path.join(site, "outlook.json")
    if os.path.exists(of):
        o = json.load(open(of))
        for it in o.get("items", []):
            if it.get("id") in ("crash", "surge") and it.get("p") is not None:
                rows.append(dict(asof=it.get("asof") or asof, ticker="SPY", kind=it["id"], value=it["p"], shown=1, base=it.get("base", ""), ref="", ref_date="", validated=""))
    for r in rows: r.update(y="", resolved="")
    return asof, rows


def load_log():
    if not os.path.exists(LOG): return pd.DataFrame(columns=COLS)
    d = pd.read_csv(LOG, dtype=str, keep_default_na=False)
    for c in COLS:                                # 나중에 생긴 칸(method)이 없는 옛 기록
        if c not in d.columns: d[c] = ""
    return d


def save_log(d):
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    d = d[COLS].sort_values(["asof", "kind", "ticker"], kind="stable")
    d.to_csv(LOG, index=False, quoting=csv.QUOTE_MINIMAL)


def _ref_now(r, e, col):
    """기록해 둔 기준가를 지금 이력의 단위로 바꾼다. 분할이 있으면 야후는 이력 전체를 새 단위로 다시 적는데, 기록은 옛 단위로 남는다(2026-12-22)."""
    ref = float(r["ref"]); k = pd.Timestamp(r["ref_date"]) if r.get("ref_date") else None
    if k is None or k not in e.index: return ref
    v = float(e.loc[k, col])
    return v if np.isfinite(v) and v > 0 and abs(v / ref - 1) > 0.3 else ref      # 분할이 아닌 작은 수정에는 기록을 따른다


def _exact_ref(rows, data):
    """화면 값은 세 자리로 반올림돼 있으니, 기준가는 원자료의 그날 일중 저가(바닥)·고가(고점)로 바꾼다."""
    for r in rows:
        if r["kind"] not in ("bottom", "top") or not r["ref_date"]: continue
        e = _prices(data, r["ticker"])
        if e is None: continue
        k = pd.Timestamp(r["ref_date"])
        if k in e.index:
            v = float(e.loc[k, "Low" if r["kind"] == "bottom" else "High"])
            if np.isfinite(v) and abs(v / float(r["ref"]) - 1) < 0.01: r["ref"] = round(v, 4)
    return rows


def forecast_key(row):
    # A revised phase belongs to the same original quarterly prediction.
    return (row["asof"], row["ticker"], "quarterly" if row["kind"] in ("bottom", "top") else row["kind"])


def split_forecasts(prior, incoming):
    keys = {forecast_key(r) for r in prior.to_dict("records")}
    first, revisions = [], []
    for row in incoming:
        key = forecast_key(row)
        if key in keys or row.get("score_eligibility") == "stale_snapshot":
            revisions.append(row)
        else:
            first.append(row)
            keys.add(key)
    return first, revisions


def append_revisions(rows):
    if not rows: return
    previous = (pd.read_csv(REVISIONS, dtype=str, keep_default_na=False)
                if os.path.exists(REVISIONS) else pd.DataFrame(columns=COLS))
    out = pd.concat([previous, pd.DataFrame(rows, columns=COLS)], ignore_index=True)
    out = out.drop_duplicates(["asof", "ticker", "kind", "run_id", "run_attempt", "snapshot_generated_at"], keep="first")
    os.makedirs(os.path.dirname(REVISIONS), exist_ok=True)
    tmp = REVISIONS + ".tmp"
    out.to_csv(tmp, index=False)
    os.replace(tmp, REVISIONS)


def score_eligibility(row_asof, snapshot_asof, accepted):
    from datetime import date, datetime, time, timedelta
    from ..data.us_equity_session import NY, regular_close
    # An outlook carried over from a prior snapshot is not a new forecast of that window.
    if row_asof != snapshot_asof:
        return "stale_snapshot"
    day = date.fromisoformat(row_asof) + timedelta(days=1)
    while regular_close(day) is None:
        day += timedelta(days=1)
    if not 2026 <= day.year <= 2028:
        return "calendar_unconfirmed"
    cutoff = datetime.combine(day, time(9, 30), NY)
    return "eligible" if accepted < cutoff else "late"


def record(site, data):
    from datetime import datetime, timezone
    from pathlib import Path
    asof, rows = today_rows(site)
    meta = json.loads((Path(site) / "meta.json").read_text(encoding="utf-8"))
    stamp = meta.get("generated_at")
    if meta.get("ok") is not True or meta.get("asof") != asof or not stamp:
        raise ValueError("Forecast ledger requires an accepted matching snapshot")
    timestamp = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    if timestamp.utcoffset() is None:
        raise ValueError("Forecast snapshot timestamp needs a timezone")
    run_id, attempt = (os.environ.get(k, "") for k in ("GITHUB_RUN_ID", "GITHUB_RUN_ATTEMPT"))
    accepted = datetime.now(timezone.utc)
    evidence = dict(accepted_at=accepted.isoformat(timespec="seconds"),
                    snapshot_generated_at=stamp, run_id=run_id, run_attempt=attempt)
    for row in _exact_ref(rows, data):
        row.update(evidence, score_eligibility=score_eligibility(row['asof'], asof, max(timestamp, accepted)))
    new = pd.DataFrame(rows, columns=COLS).fillna("").astype(str).replace({"None": "", "nan": ""})
    d = load_log()
    first, revisions = split_forecasts(d, new.to_dict("records"))
    # Re-executing the same job must not add its original prediction to revisions.
    existing = {(forecast_key(r), r["run_id"], r["run_attempt"], r["snapshot_generated_at"])
                for r in d.to_dict("records")}
    append_revisions([r for r in revisions if
                      (forecast_key(r), r["run_id"], r["run_attempt"], r["snapshot_generated_at"]) not in existing])
    return pd.concat([d, pd.DataFrame(first, columns=COLS)], ignore_index=True)


def resolve(d, data):
    """아직 결과가 없는 줄을 원자료 가격으로 채점한다(이미 채점한 줄은 그대로 둔다)."""
    cache = {}
    def px(t):
        if t not in cache: cache[t] = _prices(data, t)
        return cache[t]
    eligible = d["score_eligibility"].fillna("").isin(["", "eligible"]) if "score_eligibility" in d else pd.Series(True, index=d.index)
    phase = {}                                   # 종목별 기록일 → 그날 파동(bottom/top)
    for _, r in d[eligible & d["kind"].isin(["bottom", "top"])].iterrows(): phase.setdefault(r["ticker"], {})[r["asof"]] = r["kind"]
    out = d.copy()
    for i, r in d.iterrows():
        if r["y"] != "" or not eligible.loc[i]: continue
        e = px(r["ticker"])
        if e is None: continue
        a = pd.Timestamp(r["asof"]); fut = e.loc[e.index > a]
        if r["kind"] in ("bottom", "top"):
            ref = _ref_now(r, e, "Low" if r["kind"] == "bottom" else "High"); flip = "top" if r["kind"] == "bottom" else "bottom"
            later = sorted(k for k, v in phase.get(r["ticker"], {}).items() if k > r["asof"] and v == flip)
            brk = fut.index[(fut["Low"] < ref * (1 - 1e-6)) if r["kind"] == "bottom" else (fut["High"] > ref * (1 + 1e-6))]
            b0 = brk[0] if len(brk) else None; f0 = pd.Timestamp(later[0]) if later else None
            if b0 is not None and (f0 is None or b0 <= f0): out.loc[i, ["y", "resolved"]] = ["0", str(b0.date())]
            elif f0 is not None: out.loc[i, ["y", "resolved"]] = ["1", str(f0.date())]
        elif r["kind"] == "score":
            if len(fut) >= H:
                c0 = float(e.loc[:a, "Close"].iloc[-1]); c1 = float(fut["Close"].iloc[H - 1])
                out.loc[i, ["y", "resolved"]] = [f"{(c1 / c0 - 1) * 100:.1f}", str(fut.index[H - 1].date())]
        elif r["kind"] in ("crash", "surge"):
            c0 = float(e.loc[:a, "Close"].iloc[-1]); w = fut.iloc[:H]
            hit = w.index[(w["Low"] <= c0 * 0.8) if r["kind"] == "crash" else (w["High"] >= c0 * 1.3)]
            if len(hit): out.loc[i, ["y", "resolved"]] = ["1", str(hit[0].date())]
            elif len(fut) >= H: out.loc[i, ["y", "resolved"]] = ["0", str(fut.index[H - 1].date())]
    return out


def _f(x):
    try: return float(x)
    except (TypeError, ValueError): return None


def summary(d):
    late_count = 0
    if "score_eligibility" in d:
        eligible = d["score_eligibility"].fillna("").isin(["", "eligible"])
        late_count = int((~eligible).sum())
        d = d[eligible]
    reference_count = int((d["kind"].isin(["bottom", "top"]) & (d["shown"] == "0")).sum())
    s = dict(since=min(d["asof"]) if len(d) else None, last=max(d["asof"]) if len(d) else None,
             days=int(d.loc[d["kind"] == "score", "asof"].nunique()) if len(d) else 0, items=[])
    if not len(d): return s
    if "method" not in d.columns: d = d.assign(method="")
    for kind, name in (("bottom", "바닥 확률"), ("top", "고점 확률")):
        x = d[(d["kind"] == kind) & (d["shown"] == "1")]
        if not len(x): continue
        ep = x.sort_values("asof").groupby(["ticker", "ref_date"], as_index=False).first()      # 하락(상승) 하나 = 처음 기록한 날
        parts = [(name, ep)]
        if kind == "bottom" and ep["method"].isin(["table", "steady"]).any():                    # 방법이 다른 숫자는 따로 채점
            mt = ep["method"]; parts = [(nm, ep[m]) for nm, m in (("바닥 확률 (과거 비율, 반씩 섞은 값)", mt == "steady"), ("바닥 확률 (과거 비율)", mt == "table"),
                                                                  ("바닥 확률 (예전 계산값)", ~mt.isin(["table", "steady"]))) if m.any()]
            since = lambda k: min(x.loc[x["method"].isin(k), "asof"])
            s["notes"] = [f"바닥 확률은 {since(['table', 'steady'])} 기록부터 ‘지금 위치의 과거 비율’입니다. 그 전에 시작된 하락은 처음 기록한 예전 계산값으로 따로 채점합니다."]
            if (x["method"] == "steady").any(): s["notes"].append(f"{since(['steady'])} 기록부터는 하루 등락에 덜 흔들리게 오늘 값과 어제까지의 값을 반씩 섞은 값입니다. 하락마다 처음 기록한 방법으로 채점합니다.")
        for nm, e in parts:
            keys = set(zip(e["ticker"], e["ref_date"]))
            done = e[e["y"] != ""]
            it = dict(kind=kind, name=nm, records=int(sum(k in keys for k in zip(x["ticker"], x["ref_date"]))), episodes=int(len(e)), resolved=int(len(done)))
            if len(done):
                v = done["value"].map(_f) / 100; y = done["y"].map(_f); b = done["base"].map(_f)
                it["held_n"] = int(y.sum())
                it["held_pct"] = round(float(y.mean()) * 100); it["mean_pred"] = round(float(v.mean()) * 100)
                it["bins"] = [dict(label=lb, n=int(m.sum()), held=round(float(y[m].mean()) * 100) if m.sum() else None)
                              for lb, m in (("40% 미만", v < 0.4), ("40~60%", (v >= 0.4) & (v < 0.6)), ("60% 이상", v >= 0.6))]
                if b.notna().sum() >= 1:
                    mb = b.notna(); bm = float(((v[mb] - y[mb]) ** 2).mean()); bb = float(((b[mb] / 100 - y[mb]) ** 2).mean())
                    it["vs_base"] = dict(n=int(mb.sum()), better_pct=round((1 - bm / bb) * 100) if bb > 0 else None)
            s["items"].append(it)
    x = d[(d["kind"] == "score") & (d["y"] != "")]
    it = dict(kind="score", name="가격 위치 점수", records=int((d["kind"] == "score").sum()), resolved=int(len(x)))
    if len(x):
        sc = x["value"].map(_f); y = x["y"].map(_f); ok = x["validated"] == "1"
        for nm, m in (("low_ok", ok & (sc <= 3)), ("high_ok", ok & (sc >= 8)), ("low_all", sc <= 3), ("high_all", sc >= 8)):
            it[nm] = dict(n=int(m.sum()), mean1=round(float(y[m].mean()), 1) if m.sum() else None)
    s["items"].append(it)
    for kind, name in (("crash", "급락 위험(1년 안 −20%)"), ("surge", "급등(1년 안 +30%)")):
        x = d[d["kind"] == kind]
        if not len(x): continue
        done = x[x["y"] != ""]
        it = dict(kind=kind, name=name, records=int(len(x)), resolved=int(len(done)))
        if len(done):
            it["mean_pred"] = round(float(done["value"].map(_f).mean())); it["real_pct"] = round(float(done["y"].map(_f).mean()) * 100)
        s["items"].append(it)
    s["notes"] = s.get("notes", []) + [
        "새 기록은 다음 거래일 개장 전에 검사를 통과한 최초 예측으로 채점합니다. 이전 기록은 기존 방식(마지막 재계산 값)으로 남습니다.",
        f"화면에 표시되지 않은 참고용 바닥·고점 계산 {reference_count}건과 늦거나 거래일을 확인하지 못한 기록 {late_count}건은 집계에서 제외합니다.",
    ]
    return s


def main(site="site/data", data="data_raw"):
    d = record(site, data)
    d = resolve(d, data)
    save_log(d)
    s = summary(d)
    json.dump(s, open(os.path.join(site, "track.json"), "w"), ensure_ascii=False, indent=1)
    print("track:", s.get("since"), "~", s.get("last"), "|", [(i["kind"], i.get("records"), i.get("resolved")) for i in s["items"]])


if __name__ == "__main__":
    main(*sys.argv[1:3])
