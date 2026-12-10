"""바닥 확률(분기급 저점 유지 확률) 구별력 검증. 기준은 docs/bottom_skill_plan.md (결과 보기 전에 적음).

    python -m gridlab.calib.bottom_skill sim [반복수]              # 가짜 자료로 틀린 통과·검정력 점검
    python -m gridlab.calib.bottom_skill run <work 폴더> [결과.json] # 실제 순차 백테스트 사건으로 판정
매일 발행 전(run_all publish 단계)에 build()가 work/bottom_skill.json을 만든다. build_json이 이것으로
종목마다 '바닥 확률'을 보여 줄지(통과) 과거 평균으로 바꿀지(미통과) 정한다.
"""
import glob, json, os, sys
import numpy as np, pandas as pd

COUNTRY = ["EWJ", "EWY", "EWT", "INDA", "MCHI", "VGK"]      # 나라·업종 자체 검증(docs/country_bottom_plan.md): 1배만, 경로모형 그대로
SECTOR = ["XLE", "XLF", "XLV"]
FAMS = ["SEMI", "NDX", "SPX"] + COUNTRY + SECTOR
X0 = {"SEMI": 0.38, "NDX": 0.32, "SPX": 0.33, **{f: 0.33 for f in COUNTRY + SECTOR}}
GROUPS = {"L1": [(f, "L1") for f in ("SEMI", "NDX", "SPX")], "L3": [(f, "L3") for f in ("SEMI", "NDX", "SPX")],
          "COUNTRY": [(f, "L1") for f in COUNTRY], "SECTOR": [(f, "L1") for f in SECTOR]}
GAP_DAYS = 365
MIN_PRIOR = 8
N_SHUF = 1000
SEED = 11
P_MAX = 0.10
RAW = "경로모형 그대로"


def load(work):
    rows = []
    for fam in FAMS:
        fs = sorted(glob.glob(os.path.join(work, f"bt_{fam}_F_part*.csv")))
        if not fs: continue
        d = pd.concat([pd.read_csv(f) for f in fs])
        d = d[d["r_bot_conf"].astype(bool)]
        for _, r in d.iterrows():
            rows.append(dict(fam=fam, lev=r["lev"], t0=pd.Timestamp(r["t0"]), x=float(r["x"]), p=float(r["p_hold_i"]), y=float(bool(r["r_hold_i"]))))
    return pd.DataFrame(rows).sort_values(["lev", "fam", "t0"]).reset_index(drop=True)


def _method(chosen, fam, m1_i, x_i, yP, m1P, xP):
    if chosen == RAW or len(yP) < MIN_PRIOR: return m1_i
    delta = yP.mean() - X0[fam]; emp = np.clip(x_i + delta, 0.02, 0.98); blend = 0.5 * m1_i + 0.5 * emp
    sh = len(yP) / (len(yP) + 20)
    if chosen == "경로모형+과거빈도 반반(이전 분석)": v = blend
    elif chosen == "경로모형 편향 보정": v = m1_i + sh * (yP.mean() - m1P.mean())
    elif chosen == "반반+편향 보정": v = blend + sh * (yP.mean() - (0.5 * m1P + 0.5 * np.clip(xP + delta, 0.02, 0.98)).mean())
    else: raise ValueError(chosen)
    return float(np.clip(v, 0.02, 0.98))


def walk(d, chosen):
    """한 계열·배수의 사건(날짜 순)에 화면 방식과 기준을 걸어가며 붙인다."""
    d = d.sort_values("t0").reset_index(drop=True)
    t = d["t0"].values; m1 = d["p"].values; x = d["x"].values; y = d["y"].values
    model, base = [], []
    for i in range(len(d)):
        P = t <= t[i] - np.timedelta64(GAP_DAYS, "D")
        model.append(_method(chosen, d["fam"].iloc[i], m1[i], x[i], y[P], m1[P], x[P]))
        base.append((y[P].sum() + 1) / (P.sum() + 2))
    return d.assign(model=model, base=base)


def _S(y, pm, pb):
    bm = np.sum((pm - y) ** 2); bb = np.sum((pb - y) ** 2)
    return float(1 - bm / bb) if bb > 0 else float("nan")


def _pairs(g):
    num = den = 0
    for _, h in g.groupby("fam"):
        a = h.loc[h["y"] == 1, "model"].values; b = h.loc[h["y"] == 0, "model"].values
        if len(a) and len(b):
            num += (a[:, None] > b[None, :]).sum() + 0.5 * (a[:, None] == b[None, :]).sum(); den += len(a) * len(b)
    return None if den == 0 else round(100 * num / den, 1)


def judge(g, rng=None, n_shuf=N_SHUF):
    """한 배수 묶음(여러 계열 합침)을 판정. g: fam,t0,y,model,base 열."""
    rng = rng or np.random.default_rng(SEED)
    y = g["y"].values; pm = g["model"].values; pb = g["base"].values
    S = _S(y, pm, pb)
    groups = [np.where(g["fam"].values == f)[0] for f in g["fam"].unique()]
    cnt = 0
    for _ in range(n_shuf):
        q = pm.copy()
        for ix in groups: q[ix] = pm[rng.permutation(ix)]
        cnt += _S(y, q, pb) >= S
    p = (cnt + 1) / (n_shuf + 1)
    med = g["t0"].median(); a = g[g["t0"] <= med]; b = g[g["t0"] > med]
    Sa = _S(a["y"].values, a["model"].values, a["base"].values); Sb = _S(b["y"].values, b["model"].values, b["base"].values)
    ok = bool(S > 0 and p < P_MAX and Sa > 0 and Sb > 0)
    return dict(n=int(len(g)), S=round(S, 4), p=round(p, 4), S_front=round(Sa, 4), S_back=round(Sb, 4), passed=ok)


def run(work, out=None):
    cal = json.load(open(os.path.join(work, "calibration.json"))) if os.path.exists(os.path.join(work, "calibration.json")) else {}
    D = load(work); res = dict(plan="docs/bottom_skill_plan.md", plan_country="docs/country_bottom_plan.md", groups={}, families=[])
    for gname, members in GROUPS.items():
        parts = []
        for fam, lev in members:
            d = D[(D["lev"] == lev) & (D["fam"] == fam)] if len(D) else D
            if d.empty: continue
            chosen = ((cal.get("hold") or {}).get(f"{fam}_{lev}") or {}).get("chosen", RAW) if fam in ("SEMI", "NDX", "SPX") else RAW
            w = walk(d, chosen); parts.append(w)
            hind = np.full(len(w), w["y"].mean())
            res["families"].append(dict(group=gname, fam=fam, lev=lev, n=int(len(w)), chosen=chosen, first=str(w["t0"].min().date()), last=str(w["t0"].max().date()),
                                        real=round(100 * w["y"].mean(), 1), mean_model=round(100 * w["model"].mean(), 1),
                                        S=round(_S(w["y"].values, w["model"].values, w["base"].values), 4),
                                        S_raw=round(_S(w["y"].values, w["p"].values, w["base"].values), 4),
                                        S_vs_hindsight=round(_S(w["y"].values, w["model"].values, hind), 4),
                                        pairs=_pairs(w),
                                        bins=[dict(lo=lo, hi=hi, n=int(m.sum()), pred=round(100 * w["model"][m].mean(), 1), real=round(100 * w["y"][m].mean(), 1))
                                              for lo, hi in ((0, .3), (.3, .45), (.45, .6), (.6, 1.01)) for m in [(w["model"] >= lo) & (w["model"] < hi)] if m.sum()]))
        if not parts: continue
        g = pd.concat(parts).reset_index(drop=True)
        r = judge(g); r["pairs"] = _pairs(g); r["S_raw"] = round(_S(g["y"].values, g["p"].values, g["base"].values), 4)
        r["S_vs_hindsight"] = round(_S(g["y"].values, g["model"].values, g.groupby("fam")["y"].transform("mean").values), 4)
        r["members"] = sorted(g["fam"].unique().tolist())
        if r["n"] < 30: r.update(passed=False, note="표본 부족(30개 미만)")      # docs/country_bottom_plan.md
        from . import multitest as mt                                         # 외부 검토 2차 1번: 통과해도 BH·재확인을 못 넘으면 참고만
        if r["passed"] and mt.demoted("bottom_groups", gname): r.update(passed=False, demoted=True, note=mt.NOTE)
        res["groups"][gname] = r
        res.setdefault("rows", []).extend(g.assign(group=gname, t0=g["t0"].dt.strftime("%Y-%m-%d"))[["group", "fam", "lev", "t0", "x", "p", "model", "base", "y"]].round(4).to_dict("records"))
    if out: json.dump(res, open(out, "w"), ensure_ascii=False, indent=1)
    return res


def sim(reps=500, seed=7, sizes=None):
    """같은 모양의 가짜 자료로 시험을 점검. 화면 방식 = 경로모형 그대로로 둔다(맞춤 없음)."""
    rng = np.random.default_rng(seed); sizes = sizes or {"SEMI": 32, "NDX": 36, "SPX": 48}
    def make(info):
        parts = []
        for fam, n in sizes.items():
            t0 = pd.Timestamp("1960-01-01") + pd.to_timedelta(np.sort(rng.choice(np.arange(0, 365 * 60, 30), n, replace=False)), "D")
            base_rate = rng.uniform(0.3, 0.55)
            if info == 0:
                p = np.clip(rng.beta(8, 10, n), 0.05, 0.95); y = (rng.random(n) < base_rate).astype(float)
            else:
                z = rng.standard_normal(n); truth = 1 / (1 + np.exp(-(np.log(base_rate / (1 - base_rate)) + info * z)))
                y = (rng.random(n) < truth).astype(float); p = np.clip(truth + 0.08 * rng.standard_normal(n), 0.05, 0.95)
            parts.append(walk(pd.DataFrame(dict(fam=fam, lev="L1", t0=t0, x=0.0, p=p, y=y)), RAW))
        return pd.concat(parts).reset_index(drop=True)
    out = {}
    for info, nm in ((0, "관계없음(틀린 통과)"), (0.5, "약한 정보"), (1.0, "중간 정보")):
        ok = sum(judge(make(info), rng, n_shuf=200)["passed"] for _ in range(reps))
        out[nm] = round(100 * ok / reps, 1)
    return out


def build():
    from .. import settings as S
    try:
        r = run(S.OUT, os.path.join(S.OUT, "bottom_skill.json"))
        print("bottom_skill:", {k: (v["passed"], v["S"], v["p"]) for k, v in r["groups"].items()}, flush=True)
    except Exception as e:                      # 실패하면 파일을 남기지 않는다 → build_json은 '검증 준비 중'으로 보고 확률을 내린다
        fp = os.path.join(S.OUT, "bottom_skill.json")
        if os.path.exists(fp): os.remove(fp)
        print("bottom_skill FAILED", repr(e), flush=True)


if __name__ == "__main__":
    if sys.argv[1] == "sim":       # sim [반복수] [이름=개수,이름=개수 ...]
        sz = dict((k, int(v)) for k, v in (x.split("=") for x in sys.argv[3].split(","))) if len(sys.argv) > 3 else None
        print(json.dumps(sim(int(sys.argv[2]) if len(sys.argv) > 2 else 300, sizes=sz), ensure_ascii=False))
    else:
        r = run(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None)
        print(json.dumps({k: v for k, v in r.items() if k != "rows"}, ensure_ascii=False, indent=1))
