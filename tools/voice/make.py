"""읽어 주기 녹음 만들기.

  python tools/voice/make.py need lines.json old            → 새로 만들 문장 수를 적는다(무거운 것을 깔기 전에 확인)
  python tools/voice/make.py make lines.json old out        → 없는 문장만 만들고, 받아써서 확인한 것만 out/voice.json 에 싣는다

old 는 지난번 녹음(voice-audio 가지), out 은 새로 올릴 모음이다. 목소리는 tools/voice/VOICE 한 줄로 고른다.
숫자나 이름을 틀리게 읽은 녹음은 버리고 다시 만든다. 끝내 안 되면 싣지 않는다(앱은 휴대폰 목소리로 읽는다).
"""
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from say import Unsayable, heard_ok, say  # noqa: E402

KEEP_DAYS = 10        # 되풀이되는 문장(인사말·맺음말)을 다시 쓰려고 이만큼 남겨 둔다
TRIES = 5
TEMPO = {}            # 목소리마다 빠르기를 조금 바꿀 때: {'qwen-sohee': 1.05}
ASR = os.environ.get('VOICE_ASR', 'large-v3')


def voice_name():
    return open(os.path.join(HERE, 'VOICE'), encoding='utf-8').read().split('#')[0].strip()


def read_old(old, voice):
    """지난 녹음 목록 {문장: {file, seen}}. 목소리가 바뀌었으면 쓰지 않는다."""
    try:
        j = json.load(open(os.path.join(old, 'voice.json'), encoding='utf-8'))
        if j.get('voice') != voice:
            return {}
        seen = j.get('seen') or {}
        return {t: {'file': f, 'seen': seen.get(f, '')} for t, f in j['clips'].items()
                if re.fullmatch(r'[\w-]+\.mp3', f) and os.path.exists(os.path.join(old, f))}
    except (OSError, ValueError, KeyError, AttributeError, TypeError):
        return {}


def keep(have, today, days=KEEP_DAYS):
    lo = (dt.date.fromisoformat(today) - dt.timedelta(days=days)).isoformat()
    return {t: x for t, x in have.items() if x['seen'] >= lo}


def clip_name(voice, text):
    return hashlib.sha1((voice + '|' + say(text)).encode()).hexdigest()[:16] + '.mp3'


def make(lines, have, old, out, voice, today, synth, listen, encode):
    """synth(글, 번호) → (파형, 표본 수), listen(파일) → 받아쓴 글, encode(파형, 표본 수, 파일). 만든 목록과 못 만든 문장을 돌려준다."""
    os.makedirs(out, exist_ok=True)
    clips, failed = {}, []
    for text in lines:
        if text in have:
            clips[text] = {'file': have[text]['file'], 'seen': today}
            continue
        try:
            words, name = say(text), clip_name(voice, text)
        except Unsayable as e:
            failed.append(text)
            print('못 읽음:', e, flush=True)
            continue
        path = os.path.join(out, name)
        for n in range(1, TRIES + 1):
            try:
                w, sr = synth(words, n)
                encode(w, sr, path)
                heard = listen(path)
                ok, e = heard_ok(text, heard)
            except Exception as e2:  # 한 문장의 탈이 다른 문장을 막지 않게
                ok, e, heard = False, 1.0, '(오류) %r' % e2
            print('%s %d번째 %s 글자 차이 %.1f%% | %s' % (name, n, '통과' if ok else '버림', 100 * e, heard), flush=True)
            if ok:
                clips[text] = {'file': name, 'seen': today}
                break
            if os.path.exists(path):
                os.remove(path)
        else:
            failed.append(text)
    for text, x in keep(have, today).items():
        clips.setdefault(text, x)
    for x in clips.values():
        dst = os.path.join(out, x['file'])
        if not os.path.exists(dst):
            shutil.copyfile(os.path.join(old, x['file']), dst)
    return clips, failed


def main():
    mode, src, old = sys.argv[1:4]
    j, voice = json.load(open(src, encoding='utf-8')), voice_name()
    lines, today = list(dict.fromkeys(j['lines'])), dt.datetime.now(dt.timezone.utc).date().isoformat()
    have = read_old(old, voice)
    todo = [t for t in lines if t not in have]
    print('목소리 %s, 문장 %d개 중 새로 만들 것 %d개' % (voice, len(lines), len(todo)), file=sys.stderr)
    if mode == 'need':
        print('need=%d' % len(todo))
        return
    out = sys.argv[4]
    from audio import mp3
    from engines import load
    from faster_whisper import WhisperModel
    f = load(voice)
    asr = WhisperModel(ASR, device='cpu', compute_type='int8', cpu_threads=os.cpu_count() or 4)

    def listen(p):
        seg, _ = asr.transcribe(p, language='ko', beam_size=5, condition_on_previous_text=False, vad_filter=True)
        return ' '.join(s.text.strip() for s in seg)
    clips, failed = make(lines, have, old, out, voice, today, f, listen, lambda w, sr, p: mp3(w, sr, p, TEMPO.get(voice, 1.0)))
    json.dump({'voice': voice, 'asof': j.get('asof'), 'made_at': dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
               'failed': len(failed), 'clips': {t: x['file'] for t, x in clips.items()}, 'seen': {x['file']: x['seen'] for x in clips.values()}},
              open(os.path.join(out, 'voice.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('실은 문장 %d개, 못 만든 문장 %d개' % (len(clips), len(failed)))


if __name__ == '__main__':
    main()
