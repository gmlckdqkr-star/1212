"""파형 → 이어 붙일 수 있는 mp3 조각"""
import subprocess

import numpy as np

RATE = 24000


def trim(w, sr, floor=0.01, keep=0.04):
    """앞뒤 빈 소리를 잘라 낸다"""
    loud = np.flatnonzero(np.abs(w) > floor * max(1e-6, float(np.abs(w).max())))
    if not len(loud):
        return w[:0]
    k = int(keep * sr)
    return w[max(0, loud[0] - k):loud[-1] + k]


def mp3(w, sr, path, tempo=1.0, gap=0.45):
    """크기를 고르게 하고 끝에 쉼을 붙여 24kHz 모노 64kbps mp3로. 조각끼리 그대로 이어 붙일 수 있게 머리말(ID3·Xing)을 넣지 않는다."""
    w = trim(np.asarray(w, dtype='float32').reshape(-1), sr)
    if not len(w):
        raise ValueError('빈 소리')
    af = ('atempo=%.3f,' % tempo if abs(tempo - 1) > 0.005 else '') + 'loudnorm=I=-17:TP=-1.5:LRA=11,aresample=%d,apad=pad_dur=%.2f' % (RATE, gap)
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-f', 'f32le', '-ar', str(sr), '-ac', '1', '-i', 'pipe:0', '-af', af,
                    '-c:a', 'libmp3lame', '-b:a', '64k', '-ar', str(RATE), '-ac', '1', '-write_xing', '0', '-id3v2_version', '0', '-map_metadata', '-1', path],
                   input=w.tobytes(), check=True)
    return len(w) / sr / tempo
