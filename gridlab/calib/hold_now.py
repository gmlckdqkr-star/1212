"""지금 위치의 과거 비율(표)을 매일 다시 만든다 → work/hold_table.json.
어느 묶음이 표를 쓰는지는 docs/state_table_result.json에 고정(계획 docs/state_table_plan.md, 결과 docs/state_table_result.md).
매일 하는 일은 새로 확정된 과거를 표에 더하는 것뿐이고, 통과 여부를 다시 시험하지 않는다.
실행: python -m gridlab.calib.hold_now"""
import os, json
import numpy as np, pandas as pd
from .. import settings as S
from . import hold_table as ht

MAIN = ("SEMI", "NDX", "SPX"); COUNTRY = ("EWJ", "MCHI", "INDA", "VGK", "EWY", "EWT"); SECTOR = ("XLE", "XLV", "XLF")
OWN6 = ("SCHDU", "IWM", "VEA", "SHLD", "GDEU", "RSSTU"); NONEQ = ("TLT", "GLDM", "DBMF")
EQ16 = list(MAIN) + ["SCHDU", "IWM", "VEA"] + list(COUNTRY) + list(SECTOR) + ["SHLD"]
P1 = EQ16 + ["GDEU", "RSSTU"] + list(NONEQ)
CAP = 0.90            # 표시 상한: 걸어가며 예측에서 90% 넘게 낸 날의 실제 비율이 주식 묶음에서 87~90%였다(결과 문서 4절). 결과를 본 뒤 정한 낮추는 쪽 규칙
REF_DEPTH, REF_X = 0.5, 0.20     # 깊이로 나눈 표를 못 쓰는 묶음: 깊은 조정의 낮은 위치는 참고만(계획서 7절)
_V = {}; _H = {}


def verdict():
    if "v" not in _V:
        try: _V["v"] = json.load(open(os.path.join(S.ROOT, "docs", "state_table_result.json"), encoding="utf-8"))
        except Exception: _V["v"] = {}
    return _V["v"]


def group_of(fam, L):
    if fam in MAIN or fam == "USDU": return "T2" if L >= 3 else "T3" if L == 2 else ("T1" if fam in MAIN else None)
    if L != 1: return None
    return "T4" if fam in COUNTRY else "T5" if fam in SECTOR else "T6" if fam in OWN6 else "T7" if fam in NONEQ else None


def _tab(A, name, mode):
    t = A.table(name, mode)
    return None if t is None else dict(curve=[round(float(x), 4) for x in t["curve"]], const=round(float(t["const"]), 4), n_fam=int(t["n_fam"]), n_pool=int(t["n_pool"]))


def build(verbose=True):
    from ..core import gridlib as gl, config as cf, cycles as cyc
    V = verdict(); G = V.get("groups") or {}
    U = gl.build_underlyings(); rf = gl.rf_series(); asof = np.datetime64(S.ASOF.date())
    theta = {c["U"]: c["theta"] for c in cf.CFG.values()}
    cache = {}
    def aggs(L):
        if L not in cache:
            fams = [f for f in (P1 if L == 1 else EQ16 + (["USDU"] if L == 2 else [])) if f in U and f in theta]
            B, T = [], []
            for f in fams:
                b, t = ht.days_q(f if L == 1 else f"{f}x{L}", U[f], theta[f], L, rf, split_f=True); B.append(b); T.append(t)
            B = pd.concat(B, ignore_index=True)
            cache[L] = (ht.Agg(B).advance(asof), ht.Agg(B.assign(mode=B["mode"].str[0])).advance(asof), ht.Agg(pd.concat(T, ignore_index=True)).advance(asof))
        return cache[L]
    out = dict(asof=str(S.ASOF.date()), cap=CAP, tickers={})
    for t, c in cf.CFG.items():
        fam = c["U"]; L = int(cf.LEVN.get(t, 1)); g = group_of(fam, L)
        if g is None or fam not in U: continue
        gv = G.get(g) or {}; split = bool(gv.get("split")); A = aggs(L)[0 if split else 1]; name = fam if L == 1 else f"{fam}x{L}"
        q = {m: _tab(A, name, m) for m in A.modes}
        out["tickers"][t] = dict(group=g, passed=bool(gv.get("passed")), split=split, q={m: v for m, v in q.items() if v},
                                 top=_tab(aggs(1)[2], fam, "F") if (V.get("top") or {}).get("passed") else None)
    # 대단위급
    try:
        tick = [t for t in cf.CFG if t in out["tickers"] or os.path.exists(os.path.join(S.DATA, f"yf_{t}.csv"))]
        BB, BT, now = [], [], {}
        for t in tick:
            try:
                e = cyc.extended_etf(t, cf.CFG[t]["U"], cf.LEVN.get(t, 1), tr_basis=cf.CFG[t].get("tr_basis", False)); d = cf.BIG_D[t]
            except Exception as ex:
                print(f"  hold_now big {t}: {ex!r}", flush=True); continue
            b, tt = ht.days_big(t, e, d); BB.append(b); BT.append(tt)
            ph, ext_i, x, z = ht.track_big(e["Low"].values.astype(float), e["High"].values.astype(float), e["Close"].values.astype(float), d)
            if ph[-1] >= 0: now[t] = dict(phase="down" if ph[-1] == 0 else "up", ext_date=str(e.index[ext_i[-1]].date()), s=float(x[-1] if ph[-1] == 0 else z[-1]))
        AB = ht.Agg(pd.concat(BB, ignore_index=True)).advance(asof); AT = ht.Agg(pd.concat(BT, ignore_index=True)).advance(asof)
        for t, nw in now.items():
            ok = (V.get("big_bottom" if nw["phase"] == "down" else "big_top") or {}).get("passed")
            tab = _tab(AB if nw["phase"] == "down" else AT, t, "C")
            if not ok or tab is None: continue
            raw = float(np.interp(nw["s"], ht.CENTERS, tab["curve"]))
            out["tickers"].setdefault(t, {})["big"] = dict(nw, p=min(raw, CAP), raw=raw, n_fam=tab["n_fam"], n_pool=tab["n_pool"], const=tab["const"])
    except Exception as ex:
        print(f"  hold_now big failed: {ex!r}", flush=True)
    json.dump(out, open(os.path.join(S.OUT, "hold_table.json"), "w"), ensure_ascii=False, indent=1)
    _H.clear()
    if verbose: print("hold_now:", len(out["tickers"]), "tickers,", sum(1 for v in out["tickers"].values() if v.get("passed")), "use the table,", sum(1 for v in out["tickers"].values() if v.get("big")), "big", flush=True)
    return out


def load():
    if "h" not in _H:
        try: _H["h"] = json.load(open(os.path.join(S.OUT, "hold_table.json"), encoding="utf-8"))
        except Exception: _H["h"] = {}
    h = _H["h"]
    return h if h.get("asof") == str(S.ASOF.date()) else {}


def lookup_bottom(ticker, forced, x, dep):
    """분기급 바닥 표 값. 통과한 묶음만. 반환 dict(p 표시값(상한 적용), raw, state, ref_only …) 또는 None."""
    e = (load().get("tickers") or {}).get(ticker)
    if not e or not e.get("passed"): return None
    state = "C" if not forced else ("F%d" % int(ht.depth_class(dep)) if e.get("split") else "F")
    tab = (e.get("q") or {}).get(state)
    if tab is None: return None
    x = float(min(max(x, 0.0), 1.0)); raw = float(np.interp(x, ht.CENTERS, tab["curve"]))
    ref = bool(forced and not e.get("split") and dep >= REF_DEPTH and x < REF_X)
    return dict(p=min(raw, CAP), raw=raw, state=state, x=x, dep=float(dep), n_fam=tab["n_fam"], n_pool=tab["n_pool"], const=tab["const"], group=e["group"], split=bool(e.get("split")), ref_only=ref)


def lookup_top(ticker, z):
    """조정 상태에서 '이 조정이 분기급 하락으로 확정된 과거 비율'. 통과했을 때만."""
    e = (load().get("tickers") or {}).get(ticker)
    if not e or not e.get("top"): return None
    z = float(min(max(z, 0.0), 1.0)); raw = float(np.interp(z, ht.CENTERS, e["top"]["curve"]))
    return dict(p=min(raw, CAP), raw=raw, z=z, n_fam=e["top"]["n_fam"], n_pool=e["top"]["n_pool"])


def big_now(ticker):
    return ((load().get("tickers") or {}).get(ticker) or {}).get("big")


if __name__ == "__main__":
    build()
