"""만든 소리를 받아써서 원문과 견주고(숫자·이름), 자연스러움 추정 점수(UTMOS)와 억양 폭을 잰다: python score.py out"""
import glob
import json
import os
import sys

import librosa
import numpy as np
import torch
from faster_whisper import WhisperModel

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from say import heard_ok, plain  # noqa: E402

asr = WhisperModel('large-v3', device='cpu', compute_type='int8', cpu_threads=os.cpu_count())
try:
    mos = torch.hub.load('tarepan/SpeechMOS:v1.2.0', 'utmos22_strong', trust_repo=True)
except Exception as e:  # 추정 점수는 없어도 된다
    print('UTMOS 없음', e)
    mos = None
for j in sorted(glob.glob(os.path.join(sys.argv[1], '*', 'bench.json'))):
    d, r = os.path.dirname(j), json.load(open(j))
    for it in r['items']:
        p = os.path.join(d, it['file'])
        seg, _ = asr.transcribe(p, language='ko', beam_size=5, condition_on_previous_text=False, vad_filter=True)
        it['heard'] = ' '.join(s.text.strip() for s in seg)
        it['ok'], e = heard_ok(it['text'], it['heard'])
        it['cer'] = round(e, 4)
        w, sr = librosa.load(p, sr=16000)
        if mos is not None:
            with torch.no_grad():
                it['utmos'] = round(float(mos(torch.from_numpy(w)[None], sr)[0]), 3)
        f0 = librosa.yin(w, fmin=70, fmax=500, sr=sr)
        rms = librosa.feature.rms(y=w, frame_length=2048, hop_length=512)[0][:len(f0)]
        v = f0[:len(rms)][rms > 0.1 * rms.max()]
        it['pitch_sd_semitone'] = round(float(np.std(12 * np.log2(v / np.median(v)))), 2)
        it['syll_per_s'] = round(len(plain(it['text'])) / it['audio_s'], 2)
        print(r['voice'], it['file'], it['ok'], it['cer'], it.get('utmos'), it['heard'], flush=True)
    json.dump(r, open(j, 'w'), ensure_ascii=False, indent=1)
