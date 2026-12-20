"""2026-12-21 FRED 공식 API: 열쇠(FRED_API_KEY)가 있으면 공식 API로, 없거나 실패하면 예전 그래프 주소로 받는다."""
import json

import pandas as pd

from gridlab.data import fetch as F

ROWS = [{"realtime_start": "2026-12-20", "realtime_end": "2026-12-20", "date": f"2026-12-{d:02d}", "value": v}
        for d, v in ((10, "4.10"), (11, "."), (14, "4.12"), (15, "4.15"), (16, "4.11"), (17, "4.09"), (18, "4.14"))]
CSV = "observation_date,DGS10\n" + "".join(f"2026-12-{d:02d},{v}\n" for d, v in ((10, 4.10), (14, 4.12), (15, 4.15), (16, 4.11), (17, 4.09)))


class Resp:
    def __init__(self, body): self.text = body if isinstance(body, str) else json.dumps(body)
    def json(self): return json.loads(self.text)


class St:
    def __init__(self): self.s = {}
    def ok(self, key, last_obs=None, note=None): self.s[key] = dict(ok=True, last_obs=str(last_obs), note=note)
    def fail(self, key, err): self.s[key] = dict(ok=False, last_error=str(err))


def _run(tmp_path, monkeypatch, key, api):
    calls = []
    def get(url, headers=None, tries=3, timeout=None):
        calls.append(url.split("?")[0])
        if "api.stlouisfed.org" in url:
            assert "api_key=" + "a" * 32 + "&" in url
            if isinstance(api, Exception): raise api
            return Resp(api)
        return Resp(CSV)
    monkeypatch.setattr(F, "_get", get); monkeypatch.setattr(F, "FRED", ["UNRATE", "GDP"]); monkeypatch.setattr(F, "_refresh_treasury_rates", lambda d, st: None)
    if key is None: monkeypatch.delenv("FRED_API_KEY", raising=False)
    else: monkeypatch.setenv("FRED_API_KEY", key)
    st = St(); F.fetch_fred(str(tmp_path), st, workers=1)
    return st, calls


def test_api_answer_becomes_the_same_table_as_the_csv():
    x = F.parse_fred_api({"observations": ROWS})
    assert list(x.columns) == ["date", "value"] and len(x) == 6 and x["value"].iloc[-1] == 4.14 and "2026-12-11" not in set(x["date"])


def test_with_a_key_the_official_api_is_used(tmp_path, monkeypatch):
    st, calls = _run(tmp_path, monkeypatch, " " + "a" * 32 + "\n", {"observations": ROWS})          # 붙여 넣다 섞인 빈칸·줄바꿈은 버린다
    assert all("api.stlouisfed.org" in c for c in calls) and len(calls) == 2
    assert st.s["fred:UNRATE"] == dict(ok=True, last_obs="2026-12-18", note="FRED API")
    assert list(pd.read_csv(tmp_path / "fred_GDP.csv").columns) == ["date", "value"]


def test_without_a_key_nothing_changes(tmp_path, monkeypatch):
    st, calls = _run(tmp_path, monkeypatch, None, {"observations": ROWS})
    assert all("fredgraph.csv" in c for c in calls) and st.s["fred:GDP"] == dict(ok=True, last_obs="2026-12-17", note=None)


def test_a_failing_api_falls_back_to_the_old_address(tmp_path, monkeypatch):
    st, calls = _run(tmp_path, monkeypatch, "a" * 32, RuntimeError("HTTP 400"))
    assert sum("api.stlouisfed.org" in c for c in calls) == 2 and sum("fredgraph.csv" in c for c in calls) == 2
    assert st.s["fred:UNRATE"]["ok"] is True and st.s["fred:UNRATE"]["note"] is None
