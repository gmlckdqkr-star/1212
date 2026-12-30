"""읽어 주기 녹음 만들기: 틀린 녹음은 싣지 않고, 그대로인 문장은 다시 만들지 않는지."""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'tools', 'voice'))
import make as M  # noqa: E402


def enc(w, sr, p):
    open(p, 'w').write(w)


def hear(p):
    return open(p).read()


def test_wrong_number_is_retried_then_dropped(tmp_path):
    calls = []

    def synth(words, n):          # 첫 문장은 두 번째에 바르게, 둘째 문장은 늘 틀리게 읽는 모델
        calls.append((words, n))
        return ('인도 70%입니다.' if '인도' in words and n == 2 else '인도 71%입니다.' if '인도' in words else '일본 26%입니다.'), 1
    clips, failed = M.make(['인도 70퍼센트입니다.', '일본 62퍼센트입니다.', '😀'], {}, str(tmp_path), str(tmp_path / 'o'), 'v', '2026-12-30', synth, hear, enc)
    assert list(clips) == ['인도 70퍼센트입니다.'] and failed == ['일본 62퍼센트입니다.', '😀']
    assert len(calls) == 2 + M.TRIES
    assert os.listdir(tmp_path / 'o') == [clips['인도 70퍼센트입니다.']['file']]     # 틀린 녹음 파일은 남지 않는다


def test_reuse_and_expiry(tmp_path):
    old, out = tmp_path / 'old', tmp_path / 'out'
    old.mkdir()
    for f in ('a.mp3', 'b.mp3', 'c.mp3'):
        (old / f).write_text(f)
    (old / 'voice.json').write_text(json.dumps({'voice': 'v', 'clips': {'인사': 'a.mp3', '어제': 'b.mp3', '오래된 것': 'c.mp3', '파일 없음': 'd.mp3', '나쁜 이름': '../x.mp3'},
                                                'seen': {'a.mp3': '2026-12-01', 'b.mp3': '2026-12-29', 'c.mp3': '2026-12-01'}}))
    have = M.read_old(str(old), 'v')
    assert set(have) == {'인사', '어제', '오래된 것'}
    assert M.read_old(str(old), '다른 목소리') == {} and M.read_old(str(tmp_path / 'none'), 'v') == {}
    clips, failed = M.make(['인사'], have, str(old), str(out), 'v', '2026-12-30', None, None, None)
    assert not failed and set(clips) == {'인사', '어제'} and clips['인사']['seen'] == '2026-12-30'
    assert sorted(os.listdir(out)) == ['a.mp3', 'b.mp3']
