"""복리 계산기용 QQQ·SPY 과거 연 수익률 (2026-12-13 Hee 요청: 정보 탭 복리 계산기, QQQ·SPY 비교).

배당을 다시 넣은 값(TR)과 가격만(PX) 두 줄을 만든다. 둘의 차이가 배당 몫이고, 화면은 그 몫에만 배당세를 뺀다.
  상장 뒤: 야후 Adj Close(TR, 운용 보수는 이미 빠짐), Close(PX, 분할만 반영).
  상장 전(2026-12-14 Hee "상장 전 최대 기간, 실제에 가까운 합성"): 같은 지수의 실제 가격에 배당을 연 몇 %로 더해 잇는다.
    앱의 다른 계산(gridlab/core/gridlib.py NDX·SPX)과 같은 규칙: QQQ 앞은 ^NDX 가격 + 연 0.3%(1985-10~),
    SPY 앞은 ^GSPC 가격 + 연 3.5%(1950~). 운용 보수는 빼지 않는다.
창: pre(이은 자료 전체), all(상장 뒤 전체), 20y, 10y — 마지막 날에서 거슬러 올라간 첫 거래일 ~ 마지막 날.
화면의 '위 계산과 같은 기간'은 월말 값(monthly)으로 화면에서 계산한다.
10년 범위: 상장 뒤 아무 달 첫 거래일에 넣고 10년 들고 있었을 때의 연 수익률 가장 낮은 값·가장 높은 값.

계산이 가벼워서(1~2초) 전체 계산을 건너뛰는 예약 차례에도 다시 만든다.
사용: python -m gridlab.publish.growth data_raw site/data
"""
import json, os, sys
import pandas as pd

# (티커, 이름, 앞 지수, 앞 지수 시작, 앞 구간 배당 연 가산율, 앞 구간 설명)
TICKERS = [("QQQ", "나스닥100 (QQQ)", "^NDX", "1985-01-01", 0.003, "나스닥100 지수 가격 + 배당 연 0.3%"),
           ("SPY", "S&P500 (SPY)", "^GSPC", "1950-01-01", 0.035, "S&P500 지수 가격 + 배당 연 3.5%")]
WINDOWS = [("all", "상장 뒤 전체", None), ("20y", "최근 20년", 20), ("10y", "최근 10년", 10)]
ROLL = 10


def _series(raw, t, col="Adj Close"):
    df = pd.read_csv(os.path.join(raw, f"yf_{t.replace('^', '_').replace('=', '_')}.csv"), index_col=0)
    df.index = pd.to_datetime([str(x)[:10] for x in df.index])      # 야후 날짜는 시간대가 섞여 있어 앞 10글자만 쓴다
    if col not in df.columns:
        col = "Close"
    s = pd.to_numeric(df[col], errors="coerce").dropna()
    s = s[s > 0]
    return s[~s.index.duplicated(keep="last")].sort_index()


def _cagr(a, b, d0, d1):
    yrs = (d1 - d0).days / 365.25
    return (b / a) ** (1 / yrs) - 1, yrs


def _win(tr, px, d0, last, key, name):
    a = tr.loc[d0:last]
    r, yrs = _cagr(a.iloc[0], a.iloc[-1], a.index[0], last)
    if not (-0.5 < r < 0.6):
        raise ValueError(f"수익률이 이상함 {key} {r:.3f}")
    w = dict(name=name, rate=round(r * 100, 2), start=str(a.index[0].date()), end=str(last.date()), years=round(yrs, 1),
             mult=round(float(a.iloc[-1] / a.iloc[0]), 2))
    if px is not None:
        q = px.loc[a.index[0]:last]
        if len(q) and q.index[0] == a.index[0] and q.index[-1] == last:
            pr, _ = _cagr(q.iloc[0], q.iloc[-1], q.index[0], last)
            if -0.5 < pr <= r + 1e-9 and r - pr < 0.06:          # 배당 몫은 0 이상, 연 6% 아래여야 정상
                w["price_rate"] = round(pr * 100, 2)
    return w


def splice(tr, px, idx, add):
    """상장 전 구간: 지수 가격 수익률(PX), 거기에 배당 연 add를 더한 것(TR). 상장 첫날 값에 이어 붙인 두 줄을 돌려준다."""
    cut = tr.index[0]
    pre = idx.loc[:cut]
    if len(pre) < 2:
        return None, None
    if pre.index[-1] != cut:                              # 상장 첫날 지수 값이 없으면 바로 앞 값을 그날 값으로 본다
        pre = pd.concat([pre, pd.Series([pre.iloc[-1]], index=[cut])])
    rp = pre.pct_change().dropna()
    gap = pd.Series(rp.index, index=rp.index).diff().dt.days.fillna(1).clip(lower=1)
    rt = (1 + rp) * (1 + add) ** (gap / 365.25) - 1        # 달력 날수만큼 배당을 더한다(1년이면 연 add)

    def chain(r, v_cut):
        """r: pre.index[1:]의 하루 수익률. 상장 첫날 값이 v_cut이 되도록 거꾸로 쌓은 pre.index[:-1]의 값."""
        lv = (1 + r).cumprod()                             # pre.index[1:]에서의 누적(처음 값 = 1)
        lv = lv / lv.iloc[-1] * v_cut                     # 마지막(상장 첫날) = v_cut
        first = pd.Series([lv.iloc[0] / (1 + r.iloc[0])], index=[pre.index[0]])
        return pd.concat([first, lv.iloc[:-1]])
    tr2 = pd.concat([chain(rt, tr.iloc[0]), tr])
    px2 = pd.concat([chain(rp, px.iloc[0]), px]) if px is not None else None
    return tr2, px2


def one(tr, px=None, syn=None):
    last = tr.index[-1]
    out = {}
    if syn:
        w = _win(syn[0], syn[1], syn[0].index[0], last, "pre", "상장 전부터 이은 자료")
        w.update(synth=True, listed=str(tr.index[0].date()), note=syn[2])
        out["pre"] = w
    for key, name, n in WINDOWS:
        if n is None:
            d0 = tr.index[0]
        else:
            d0 = last - pd.DateOffset(years=n)
            if (tr.index[0] - d0).days > 10:      # 상장 뒤 자료가 그만큼 길지 않다
                continue
        out[key] = _win(tr, px, d0, last, key, name)
    m = tr.groupby(tr.index.to_period("M")).head(1)
    rs = []
    for d0, v0 in m.items():
        d1 = d0 + pd.DateOffset(years=ROLL)
        if d1 > last:
            break
        e = tr.loc[d1:]
        if not len(e):
            break
        rs.append(((e.iloc[0] / v0) ** (1 / ROLL) - 1, d0))
    rng = None
    if len(rs) >= 12:
        lo = min(rs); hi = max(rs)
        rng = dict(years=ROLL, n=len(rs), lo=round(lo[0] * 100, 1), lo_start=str(lo[1].date()), hi=round(hi[0] * 100, 1), hi_start=str(hi[1].date()))
    return out, rng


def monthly(tr, px, listed):
    """화면의 '위 계산과 같은 기간'용 월말 값(마지막 값은 마지막 날 종가). 유효숫자 7자리."""
    g = lambda s: s.groupby(s.index.to_period("M")).last()
    a = g(tr)
    sig = lambda v: float(f"{v:.7g}")
    out = dict(start=str(a.index[0]), end=str(tr.index[-1].date()), listed=listed, tr=[sig(v) for v in a.values])
    if px is not None:
        b = g(px).reindex(a.index)
        if b.notna().all():
            out["px"] = [sig(v) for v in b.values]
    return out


def build(raw):
    res = []
    for t, name, ix, ix_from, add, note in TICKERS:
        tr = _series(raw, t)
        if len(tr) < 252 * 12:
            raise ValueError(f"{t} 자료가 짧음 ({len(tr)}일)")
        try:
            px = _series(raw, t, "Close")
        except Exception:
            px = None
        syn = None
        try:
            idx = _series(raw, ix, "Close").loc[ix_from:]
            s_tr, s_px = splice(tr, px, idx, add)
            if s_tr is not None and s_tr.index[0] < tr.index[0] - pd.Timedelta(days=365):
                syn = (s_tr, s_px, note)
        except Exception as e:
            print(f"  {t} 상장 전 잇기 실패: {e!r}", flush=True)
        w, rng = one(tr, px, syn)
        row = dict(ticker=t, name=name, windows=w, roll=rng)
        row["monthly"] = monthly(syn[0] if syn else tr, syn[1] if syn else px, str(tr.index[0].date()))
        if syn:
            row["monthly"]["note"] = note
        res.append(row)
    return dict(asof=res[0]["windows"]["all"]["end"], basis="배당을 다시 넣은 값(야후 Adj Close, 운용 보수는 이미 빠짐). price_rate는 가격만(Close)", tickers=res)


def main(raw, out_dir):
    g = build(raw)
    os.makedirs(out_dir, exist_ok=True)
    json.dump(g, open(os.path.join(out_dir, "growth.json"), "w"), ensure_ascii=False, separators=(",", ":"))
    for x in g["tickers"]:
        print(x["ticker"], {k: (v["rate"], v.get("price_rate"), v["start"]) for k, v in x["windows"].items()}, x["roll"], len(x["monthly"]["tr"]), "months")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "data_raw", sys.argv[2] if len(sys.argv) > 2 else os.path.join("site", "data"))
