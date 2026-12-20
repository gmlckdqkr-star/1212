"""주요국 비교: 통화량(OECD 광의통화, 유로존은 ECB로 교차 확인), 정책금리(BIS), 물가(OECD, 유로존 ECB HICP), 실질실효환율(BIS, fxpos.py).
FRED의 해외 통화량 계열은 갱신이 끊겨 쓰지 않는다."""
import json, os
import numpy as np, pandas as pd
from .. import settings as S
from .load import fred
from . import load as L

AREAS = [("USA", "미국", "M2"), ("EA20", "유로존", "M3"), ("JPN", "일본", "M3(광의)"), ("CHN", "중국", "M2"), ("KOR", "한국", "M2(광의)"), ("GBR", "영국", "M4(광의)")]
FX = {"EA20": ("DEXUSEU", True), "JPN": ("DEXJPUS", False), "CHN": ("DEXCHUS", False), "KOR": ("DEXKOUS", False), "GBR": ("DEXUSUK", True)}   # True: 1단위당 달러

def _oecd(name, area, prefer=("XDC", "N")):
    f = os.path.join(S.DATA, f"oecd_{name}.csv")
    if not os.path.exists(f): return None
    d = pd.read_csv(f)
    d = d[d["REF_AREA"] == area]
    if name == "money":
        d = d[(d["UNIT_MEASURE"] == prefer[0])]
        if "ADJUSTMENT" in d:
            dd = d[d["ADJUSTMENT"] == prefer[1]]; d = dd if len(dd) else d
        mult = 10 ** float(d["UNIT_MULT"].iloc[0]) if "UNIT_MULT" in d and len(d) and pd.notna(d["UNIT_MULT"].iloc[0]) else 1.0
    else:
        if "METHODOLOGY" in d:
            dd = d[d["METHODOLOGY"] == "HICP"] if area in ("EA20",) else d[d["METHODOLOGY"] == "N"]
            d = dd if len(dd) else d
        mult = 1.0
    if len(d) == 0: return None
    s = pd.Series(d["OBS_VALUE"].astype(float).values * mult, index=pd.to_datetime(d["TIME_PERIOD"]) + pd.offsets.MonthEnd(0)).sort_index()
    s = s[~s.index.duplicated(keep="last")]
    return s.loc[:S.ASOF]

def _ecb(nm):
    f = os.path.join(S.DATA, f"ecb_{nm}.csv")
    if not os.path.exists(f): return None
    d = pd.read_csv(f); s = pd.Series(d["OBS_VALUE"].astype(float).values, index=pd.to_datetime(d["TIME_PERIOD"]) + pd.offsets.MonthEnd(0)).sort_index()
    return s.loc[:S.ASOF]

def _japan_official_cpi():
    # This cache is for the current comparison screen only, not a historical model input.
    from ..data.japan_cpi import CACHE

    path = os.path.join(S.DATA, CACHE)
    if not os.path.exists(path):
        return None
    frame = pd.read_csv(path, dtype=str)
    if len(frame) != 1:
        return None
    row = frame.iloc[0]
    display_asof = pd.Timestamp(os.environ.get("GRIDLAB_JAPAN_DISPLAY_ASOF", S.ASOF))
    obs = pd.to_datetime(row["month"], format="%Y-%m-%d")
    fetched = pd.to_datetime(row["observed"], format="%Y-%m-%d")
    value = float(row["yoy"])
    if (pd.isna(obs) or pd.isna(fetched) or obs.day != 1 or not np.isfinite(value) or abs(value) > 50
            or obs.to_period("M") >= fetched.to_period("M") or fetched > display_asof
            or (display_asof.year - obs.year) * 12 + display_asof.month - obs.month > 2):
        return None
    return pd.Series([value], index=[obs + pd.offsets.MonthEnd(0)])


def _yoy(s): return L.yoy(s, 4)

def _ds(s):
    """차트용 월별 값. 받아 둔 기간 전체를 솎아 내지 않고 그대로 싣는다(화면에서 넓게 축소해 볼 수 있게)."""
    s = s.dropna()
    return [[d.strftime("%Y-%m"), round(float(v), 2)] for d, v in s.items()]

def build():
    warn = []; money = []; levels = {}; ser = {}
    m2 = fred("M2SL")
    for a, nm, df_ in AREAS:
        try:
            s = (m2.resample("ME").last() * 1e9) if a == "USA" and m2 is not None else _oecd("money", a)
            if s is None or len(s) < 13: money.append(dict(area=nm, def_=df_, missing=True)); continue
            y = _yoy(s); levels[a] = s; ser[nm] = _ds(y)
            money.append(dict(area=nm, code=a, def_=df_, ref=s.index[-1].strftime("%Y-%m"), yoy=round(float(y.iloc[-1]), 1),
                              yoy_6m_ago=round(float(y.iloc[-7]), 1) if len(y) > 7 else None, source="FRED M2SL" if a == "USA" else "OECD"))
        except Exception as e:
            money.append(dict(area=nm, def_=df_, missing=True)); warn.append(f"{nm} 통화량 실패: {type(e).__name__}")
    # 교차 확인: OECD 미국 vs FRED M2SL, OECD 유로존 vs ECB M3
    checks = []
    try:
        o = _oecd("money", "USA")
        if o is not None and m2 is not None:
            a = _yoy(o).iloc[-1]; b = _yoy(m2.resample("ME").last()).reindex([_yoy(o).index[-1]]).iloc[0]
            checks.append(dict(pair="OECD 미국 vs FRED M2SL (전년비)", a=round(float(a), 1), b=round(float(b), 1), ok=bool(abs(a - b) < 1.0)))
        o = _oecd("money", "EA20"); e = _ecb("M3")
        if o is not None and e is not None:
            yo, ye = _yoy(o), _yoy(e); dt = min(yo.index[-1], ye.index[-1])
            a, b = yo.loc[:dt].iloc[-1], ye.loc[:dt].iloc[-1]
            checks.append(dict(pair="OECD 유로존 vs ECB M3 (전년비)", a=round(float(a), 1), b=round(float(b), 1), ok=bool(abs(a - b) < 1.0)))
    except Exception as ex:
        warn.append(f"통화량 교차 확인 실패: {type(ex).__name__}")
    for c in checks:
        if not c["ok"]: warn.append(f"{c['pair']} 차이 큼: {c['a']} vs {c['b']}")
    # 달러 환산 합계
    usd_total = None
    try:
        fxm = {}
        for a, (sid, per_unit) in FX.items():
            f = fred(sid)
            if f is not None: fxm[a] = (f.resample("ME").mean(), per_unit)
        common = None
        for a in levels:
            if a != "USA" and a not in fxm: continue
            idx = levels[a].index; common = idx if common is None else common.intersection(idx)
        common = common[common <= min([fxm[a][0].index[-1] for a in fxm] + [S.ASOF])]
        if len(common) > 13:
            def usd(a, fx_at=None):
                s = levels[a].reindex(common)
                if a == "USA": return s
                f, pu = fxm[a]; f = f.reindex(common).ffill()
                if fx_at is not None: f = pd.Series(f.loc[fx_at], index=common)
                return s * f if pu else s / f
            tot = sum(usd(a) for a in levels if a == "USA" or a in fxm)
            last = common[-1]
            tot_fixed = sum(usd(a, fx_at=last) for a in levels if a == "USA" or a in fxm)
            usd_total = dict(level_tn=round(float(tot.iloc[-1]) / 1e12, 1), yoy=round(float(_yoy(tot).iloc[-1]), 1),
                             yoy_fx_fixed=round(float(_yoy(tot_fixed).iloc[-1]), 1), ref=last.strftime("%Y-%m"),
                             areas=[AREAS[[x[0] for x in AREAS].index(a)][1] for a in levels if a == "USA" or a in fxm],
                             series=_ds(_yoy(tot)), series_fx_fixed=_ds(_yoy(tot_fixed)))
    except Exception as e:
        warn.append(f"달러 환산 합계 실패: {type(e).__name__}")
    # 정책금리
    policy = []
    try:
        b = pd.read_csv(os.path.join(S.DATA, "bis_cbpol.csv"))
        for a, nm, _ in AREAS:
            x = b[b["area"] == a]
            if len(x) == 0: policy.append(dict(area=nm, missing=True)); continue
            s = pd.Series(x["OBS_VALUE"].astype(float).values, index=pd.to_datetime(x["TIME_PERIOD"]) + pd.offsets.MonthEnd(0)).sort_index().loc[:S.ASOF]
            policy.append(dict(area=nm, rate=round(float(s.iloc[-1]), 3), ref=s.index[-1].strftime("%Y-%m"),
                               chg_12m=round(float(s.iloc[-1] - s.iloc[-13]), 2) if len(s) > 13 else None, series=_ds(s)))
    except Exception as e:
        warn.append(f"정책금리 실패: {type(e).__name__}")
    # 물가
    cpi = []
    for a, nm, _ in AREAS:
        try:
            if a == "USA":
                c = fred("CPIAUCSL"); s = _yoy(c.resample("ME").last()) if c is not None else None; src = "FRED CPI"
            elif a == "EA20":
                s = _ecb("HICP"); src = "ECB HICP"
            elif a == "JPN":
                from ..data.japan_cpi import SOURCE
                try:
                    s = _japan_official_cpi()
                except (OSError, ValueError, KeyError, TypeError):
                    s = None
                if s is not None:
                    src = SOURCE
                else:
                    s = _oecd("cpi", a); src = "OECD CPI"
            else:
                s = _oecd("cpi", a); src = "OECD CPI"
            if s is None or len(s) == 0 or (S.ASOF - s.index[-1]).days > 200:
                cpi.append(dict(area=nm, missing=True, note="최신 계열 없음")); continue
            cpi.append(dict(area=nm, yoy=round(float(s.iloc[-1]), 1), ref=s.index[-1].strftime("%Y-%m"), source=src))
        except Exception:
            cpi.append(dict(area=nm, missing=True))
    # 통화가 싼지 비싼지(실질실효환율)와 원화 기준 통화 가격 위치
    reer = None
    try:
        from . import fxpos
        reer = fxpos.build(warn)
    except Exception as e:
        warn.append(f"실질실효환율 실패: {type(e).__name__}")
    out = dict(asof=S.ASOF.strftime("%Y-%m-%d"), money=dict(areas=money, usd_total=usd_total, series=ser, checks=checks,
               def_note="OECD '광의통화'는 나라마다 정의가 다릅니다(미국·중국·한국은 M2, 유로존·일본은 M3 등)."),
               policy=policy, cpi=cpi, reer=reer, relation_note="통화량과 주가의 관계는 시기에 따라 불안정합니다(참고용).", warnings=warn)
    json.dump(out, open(os.path.join(S.OUT, "macro_intl.json"), "w"), ensure_ascii=False, indent=1, default=float)
    return out
