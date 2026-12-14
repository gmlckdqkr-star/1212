"""복리 계산기용 QQQ·SPY 과거 연 수익률 (2026-12-13 Hee 요청: 정보 탭 복리 계산기, QQQ·SPY 비교).

야후 Adj Close(분할·배당을 반영한 값 = 배당을 다시 넣었을 때)로 연평균 복리 수익률(CAGR)을 낸다.
  전체: 상장 첫날 ~ 마지막 날,  20년·10년: 마지막 날에서 그만큼 거슬러 올라간 첫 거래일 ~ 마지막 날.
  10년 범위: 과거 아무 날에 넣고 10년 들고 있었을 때의 연 수익률 가장 낮은 값·가장 높은 값(매달 첫 거래일 기준).

계산이 가벼워서(1~2초) 전체 계산을 건너뛰는 예약 차례에도 다시 만든다.
사용: python -m gridlab.publish.growth data_raw site/data
"""
import json, os, sys
import pandas as pd

TICKERS = [("QQQ", "나스닥100 (QQQ)"), ("SPY", "S&P500 (SPY)")]
WINDOWS = [("all", "상장 뒤 전체", None), ("20y", "최근 20년", 20), ("10y", "최근 10년", 10)]
ROLL = 10


def _series(raw, t):
    df = pd.read_csv(os.path.join(raw, f"yf_{t}.csv"), index_col=0)
    df.index = pd.to_datetime([str(x)[:10] for x in df.index])      # 야후 날짜는 시간대가 섞여 있어 앞 10글자만 쓴다
    col = "Adj Close" if "Adj Close" in df.columns else "Close"
    s = pd.to_numeric(df[col], errors="coerce").dropna()
    s = s[s > 0]
    return s[~s.index.duplicated(keep="last")].sort_index()


def _cagr(a, b, d0, d1):
    yrs = (d1 - d0).days / 365.25
    return (b / a) ** (1 / yrs) - 1, yrs


def one(s):
    last = s.index[-1]
    out = {}
    for key, name, n in WINDOWS:
        if n is None:
            sub = s
        else:
            sub = s.loc[last - pd.DateOffset(years=n):]
            if (sub.index[0] - (last - pd.DateOffset(years=n))).days > 10:      # 자료가 그만큼 길지 않다
                continue
        r, yrs = _cagr(sub.iloc[0], sub.iloc[-1], sub.index[0], last)
        if not (-0.5 < r < 0.6):
            raise ValueError(f"수익률이 이상함 {key} {r:.3f}")
        out[key] = dict(name=name, rate=round(r * 100, 2), start=str(sub.index[0].date()), end=str(last.date()), years=round(yrs, 1),
                        mult=round(float(sub.iloc[-1] / sub.iloc[0]), 2))
    # 10년씩 들고 있었을 때의 범위(매달 첫 거래일에 넣었다고 본다)
    m = s.groupby(s.index.to_period("M")).head(1)
    rs = []
    for d0, v0 in m.items():
        d1 = d0 + pd.DateOffset(years=ROLL)
        if d1 > last:
            break
        e = s.loc[d1:]
        if not len(e):
            break
        rs.append(((e.iloc[0] / v0) ** (1 / ROLL) - 1, d0))
    rng = None
    if len(rs) >= 12:
        lo = min(rs); hi = max(rs)
        rng = dict(years=ROLL, n=len(rs), lo=round(lo[0] * 100, 1), lo_start=str(lo[1].date()), hi=round(hi[0] * 100, 1), hi_start=str(hi[1].date()))
    return out, rng


def build(raw):
    res = []
    for t, name in TICKERS:
        s = _series(raw, t)
        if len(s) < 252 * 12:
            raise ValueError(f"{t} 자료가 짧음 ({len(s)}일)")
        w, rng = one(s)
        res.append(dict(ticker=t, name=name, windows=w, roll=rng))
    return dict(asof=res[0]["windows"]["all"]["end"], basis="배당을 다시 넣은 값(야후 Adj Close), 세금·환율·수수료는 빼지 않음", tickers=res)


def main(raw, out_dir):
    g = build(raw)
    os.makedirs(out_dir, exist_ok=True)
    json.dump(g, open(os.path.join(out_dir, "growth.json"), "w"), ensure_ascii=False, indent=1)
    for x in g["tickers"]:
        print(x["ticker"], {k: v["rate"] for k, v in x["windows"].items()}, x["roll"])


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "data_raw", sys.argv[2] if len(sys.argv) > 2 else os.path.join("site", "data"))
