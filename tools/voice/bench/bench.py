"""후보 목소리로 같은 브리핑을 만들고 걸린 시간을 잰다: python bench.py lines.json out 목소리 [목소리 …]"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from audio import mp3  # noqa: E402
from say import say  # noqa: E402

HARD = [
    '알림. 바닥 징후: 방산, 반도체 3배, 나스닥100 2배.',
    '세계 위험 신호. 달러 급등 신호가 켜져 있습니다. 켜진 지 13개월 됐습니다. 과거 이 신호가 켜졌을 때 1년 안에 S&P500이 20퍼센트 이상 떨어진 비율은 31.6퍼센트로, 평소 12.4퍼센트보다 높았습니다.',
    'SOXL 46.2퍼센트, QLD 35퍼센트, TQQQ 8퍼센트, SCHD 71퍼센트입니다.',
]


def main():
    lines = json.load(open(sys.argv[1]))['lines']
    out = sys.argv[2]
    from engines import load
    for name in sys.argv[3:]:
        d = os.path.join(out, name)
        os.makedirs(d, exist_ok=True)
        t0 = time.time()
        f = load(name)
        rep = {'voice': name, 'load_s': round(time.time() - t0, 1), 'items': []}
        for i, text in enumerate(lines + HARD):
            t0 = time.time()
            w, sr = f(say(text), 1)
            took = time.time() - t0
            p = '%02d.mp3' % (i + 1)
            sec = mp3(w, sr, os.path.join(d, p))
            rep['items'].append({'file': p, 'text': text, 'hard': i >= len(lines), 'audio_s': round(sec, 2), 'took_s': round(took, 1)})
            print(name, p, 'audio %.1fs took %.1fs' % (sec, took), flush=True)
            json.dump(rep, open(os.path.join(d, 'bench.json'), 'w'), ensure_ascii=False, indent=1)


main()
