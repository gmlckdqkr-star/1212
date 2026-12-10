"""대단위급 시나리오 발행(2026-12 외부 검토 A1): S1~S4만 합 100으로 맞추고 세부(H, N1~N5)는 따로, 발행 전 검사가 어긋남을 잡는지."""
import json, os, importlib, copy

FIX = os.path.join(os.path.dirname(__file__), "fixtures", "integrated_SOXL_2026-12-07.json")


def _bj(tmp_path, monkeypatch):
    monkeypatch.setenv("GRIDLAB_SITE_DATA", str(tmp_path))
    monkeypatch.setenv("GRIDLAB_OUT", str(tmp_path))
    import gridlab.settings as S; importlib.reload(S)
    import gridlab.publish.build_json as bj
    bj = importlib.reload(bj)
    json.dump(json.load(open(FIX, encoding="utf-8")), open(tmp_path / "integrated_SOXL.json", "w"), ensure_ascii=False)
    return bj


def test_scenarios_split(tmp_path, monkeypatch):
    bj = _bj(tmp_path, monkeypatch)
    b = bj.big("SOXL")
    main = [x["prob"] for x in b["scenarios"]]
    assert [x["name"][:2] for x in b["scenarios"]] == ["S1", "S2", "S3", "S4"]
    assert sum(main) == 100 and main == [22, 36, 24, 18]
    sub = {x["name"].split()[0]: x["prob"] for x in b["sub_scenarios"]}
    assert sub == {"H": 17, "N1": 6, "N2": 18, "N3": 17, "N4": 11, "N5": 13}      # 원래 값 반올림(합 100으로 다시 맞추지 않음)
    assert b["p_bottom_in"]["value"] == 17
    from gridlab.publish import checks
    errs = []; checks._check_big_scenarios(errs, "SOXL", b)
    assert errs == []


def test_checks_catch_old_bug(tmp_path, monkeypatch):
    bj = _bj(tmp_path, monkeypatch)
    from gridlab.publish import checks
    b = bj.big("SOXL")
    old = copy.deepcopy(b)                    # 예전 방식: 10줄을 한꺼번에 합 100으로
    g = json.load(open(FIX, encoding="utf-8"))
    ps = bj.pct_int([x["prob"] for x in g["scenarios"]])
    old["scenarios"] = [dict(name=x["scenario"], prob=ps[i]) for i, x in enumerate(g["scenarios"])]
    old.pop("sub_scenarios")
    errs = []; checks._check_big_scenarios(errs, "SOXL", old)
    assert errs, "10줄 합 100 방식은 검사에 걸려야 함"
    bad = copy.deepcopy(b); bad["scenarios"][0]["prob"] -= 3; bad["scenarios"][1]["prob"] += 3
    errs = []; checks._check_big_scenarios(errs, "SOXL", bad)
    assert any("H+N1" in e for e in errs) and any("앙상블" in e for e in errs)
    bad = copy.deepcopy(b); bad["p_bottom_in"]["value"] = 20
    errs = []; checks._check_big_scenarios(errs, "SOXL", bad)
    assert any("이미 형성" in e for e in errs)
