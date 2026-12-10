"""시장 알림: 새로 켜질 때만 한 번, 다시 울림 선 아래로 내려가야 다음에 또 울림."""
import json
import os
import importlib


def _run(tmp_path, monkeypatch, tickers, asof="2026-12-07", crash=19):
    monkeypatch.setenv("GRIDLAB_SITE_DATA", str(tmp_path))
    json.dump(dict(asof=asof, tickers=tickers), open(tmp_path / "tickers.json", "w"))
    json.dump(dict(items=[dict(id="crash", p=crash, base=14)]), open(tmp_path / "outlook.json", "w"))
    import gridlab.publish.alerts as A
    A = importlib.reload(A)
    return A.build()


def _t(p=None, score=5, check="좋음", ok=True, kind="own", pbig=None):
    return dict(ticker="AAA", name="테스트", check=check, check_kind=kind, p_bottom_q=p, score=score, score_ok=ok, p_bottom_big=pbig)


def test_dedup_and_rearm(tmp_path, monkeypatch):
    assert _run(tmp_path, monkeypatch, [_t(85)])["new"] == ["bot:AAA"]
    assert _run(tmp_path, monkeypatch, [_t(90)])["new"] == []          # 켜진 채로는 다시 안 울림
    assert _run(tmp_path, monkeypatch, [_t(75)])["new"] == []          # 70~80 사이: 상태 유지
    assert _run(tmp_path, monkeypatch, [_t(81)])["new"] == []          # 아직 다시 울림 선 아래로 안 내려감
    assert _run(tmp_path, monkeypatch, [_t(60)])["active"] == []        # 70 밑: 꺼짐
    assert _run(tmp_path, monkeypatch, [_t(82)])["new"] == ["bot:AAA"]  # 다시 켜짐 → 한 번 울림


def test_unvalidated_ignored(tmp_path, monkeypatch):
    r = _run(tmp_path, monkeypatch, [_t(95, score=1, check="주의", ok=False)])
    assert r["new"] == []


def test_weak_pass_counts_as_validated(tmp_path, monkeypatch):
    # 화면 '겨우 통과'와 같은 말(tickers.json check)도 자체 검증 통과로 본다
    assert _run(tmp_path, monkeypatch, [_t(85, check="겨우 통과")])["new"] == ["bot:AAA"]


def test_score_and_crash(tmp_path, monkeypatch):
    r = _run(tmp_path, monkeypatch, [_t(None, score=1)], crash=31)
    assert set(r["new"]) == {"cheap:AAA", "crash"}
    r = _run(tmp_path, monkeypatch, [_t(None, score=2)], crash=27)
    assert r["new"] == [] and len(r["active"]) == 0 and set(r["state"]) == {"cheap:AAA", "crash"}
    r = _run(tmp_path, monkeypatch, [_t(None, score=1)], crash=31)
    assert r["new"] == []


def test_borrowed_calibration_ignored(tmp_path, monkeypatch):
    """검토 B2: S&P500 검증을 빌려 쓰는 종목(INDA 등)은 '좋음'이어도 바닥·고점 징후 알림에서 뺀다."""
    assert _run(tmp_path, monkeypatch, [_t(88, kind="borrow")])["new"] == []
    assert _run(tmp_path, monkeypatch, [_t(88, kind="none")])["new"] == []


def test_cheap_mentions_big_bottom(tmp_path, monkeypatch):
    r = _run(tmp_path, monkeypatch, [_t(None, score=1, pbig=18)])
    a = [x for x in r["active"] if x["key"] == "cheap:AAA"][0]
    assert "바닥 이미 형성 확률은 18%" in a["text"]
