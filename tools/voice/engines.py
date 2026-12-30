"""목소리 모델. load('이름') 은 (글, 번호) → (파형, 초당 표본 수) 함수를 돌려준다.

모두 모델에 처음부터 들어 있는 목소리만 쓴다(실제 사람 목소리를 따라 만들지 않는다). 돈이 드는 서비스는 쓰지 않는다.
  melo             MeloTTS 한국어 (MIT)
  supertonic-F1 …  Supertonic 3 의 F1~F5, M1~M5 (모델 OpenRAIL-M)
  qwen-sohee       Qwen3-TTS 1.7B 의 한국어 기본 목소리 Sohee (Apache-2.0)
  qwen-sohee-lite  같은 목소리의 0.6B 판 (Apache-2.0)
"""
import os

STYLE = 'Speak like a warm Korean radio host explaining today\'s market to a friend: natural, clear and conversational, at a slightly brisk pace.'


def _seed(n):
    import random
    import numpy as np
    random.seed(n)
    np.random.seed(n)
    try:
        import torch
        torch.manual_seed(n)
    except ImportError:
        pass


def _melo():
    import soundfile as sf
    from melo.api import TTS
    m = TTS(language='KR', device='cpu')
    sid = m.hps.data.spk2id['KR']

    def f(text, n=0):
        _seed(n)
        m.tts_to_file(text, sid, '_melo.wav', speed=1.0, quiet=True)
        return sf.read('_melo.wav', dtype='float32')
    return f


def _supertonic(voice):
    from supertonic import TTS
    m = TTS(auto_download=True)
    st = m.get_voice_style(voice_name=voice)

    def f(text, n=0):
        _seed(n)
        w, _ = m.synthesize(text, voice_style=st, lang='ko', total_steps=12, speed=1.0)
        return w.reshape(-1).astype('float32'), int(getattr(m, 'sample_rate', 44100))
    return f


def _qwen(size):
    import torch
    from qwen_tts import Qwen3TTSModel
    torch.set_num_threads(os.cpu_count() or 4)
    m = Qwen3TTSModel.from_pretrained('Qwen/Qwen3-TTS-12Hz-%s-CustomVoice' % size, device_map='cpu', dtype=torch.float32)

    def f(text, n=0):
        _seed(n)
        k = {'instruct': STYLE} if size == '1.7B' else {}
        w, sr = m.generate_custom_voice(text=text, language='Korean', speaker='Sohee', max_new_tokens=60 + 6 * len(text), **k)
        return w[0].astype('float32'), sr
    return f


def load(name):
    if name == 'melo':
        return _melo()
    if name.startswith('supertonic-'):
        return _supertonic(name.split('-', 1)[1])
    if name == 'qwen-sohee':
        return _qwen('1.7B')
    if name == 'qwen-sohee-lite':
        return _qwen('0.6B')
    raise SystemExit('모르는 목소리: ' + name)
