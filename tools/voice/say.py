"""화면 문장을 소리 내어 읽을 글(한글만)로 바꾼다. 화면 글은 그대로 두고 녹음용 글만 바꾼다.

음성 모델이 숫자·영어·기호를 제멋대로 읽지 않게, 90퍼센트 → '구십 퍼센트', S&P500 → '에스앤피 오백'처럼 미리 풀어 쓴다.
풀지 못한 글자가 남으면 Unsayable 을 던진다. 그 문장은 녹음하지 않고, 앱은 휴대폰 목소리로 읽는다.
"""
import difflib
import re


class Unsayable(ValueError):
    pass


SINO = ['', '일', '이', '삼', '사', '오', '육', '칠', '팔', '구']
ONES = ['', '한', '두', '세', '네', '다섯', '여섯', '일곱', '여덟', '아홉']
TENS = ['', '열', '스물', '서른', '마흔', '쉰', '예순', '일흔', '여든', '아흔']
LETTER = dict(zip('ABCDEFGHIJKLMNOPQRSTUVWXYZ', (
    '에이 비 씨 디 이 에프 지 에이치 아이 제이 케이 엘 엠 엔 오 피 큐 알 에스 티 유 브이 더블유 엑스 와이 지').split()))
WORDS = {'S&P': '에스앤피', 'VIX': '빅스', 'KOSPI': '코스피', 'KOSDAQ': '코스닥', 'NASDAQ': '나스닥', 'FRED': '프레드', 'NASDAQ.COM': '나스닥닷컴'}
# 하나, 둘로 세는 말('개월'은 일, 이로 센다)
NATIVE = r'(?:배|가지|개(?!월)|곳|번(?!째)|명|시간|달|종목)'


def sino(n):
    """0 이상 정수 → 일, 이, 삼 …"""
    n = int(n)
    if n == 0:
        return '영'
    out, man = '', n // 10000
    if man:
        out = ('' if man == 1 else sino(man)) + '만'
        n %= 10000
    for v, name in ((1000, '천'), (100, '백'), (10, '십')):
        d, n = divmod(n, v)
        if d:
            out += ('' if d == 1 else SINO[d]) + name
    return out + SINO[n]


def native(n):
    n = int(n)
    if not 1 <= n <= 99:
        return sino(n)
    if n == 20:
        return '스무'
    return TENS[n // 10] + ONES[n % 10]


def number(s):
    s = s.replace(',', '')
    if '.' in s:
        a, b = s.split('.')
        return sino(a) + ' 점 ' + ''.join('영' if c == '0' else SINO[int(c)] for c in b)
    return sino(s)


def say(text):
    s = str(text)
    s = s.replace('−', '-').replace('％', '%').replace('–', '-').replace('—', ', ')
    s = re.sub(r'%\s*p\b|퍼센트\s*p\b', '퍼센트포인트', s).replace('%', '퍼센트')
    for k in sorted(WORDS, key=len, reverse=True):
        s = re.sub(r'(?<![A-Za-z])' + re.escape(k) + r'(?![A-Za-z])', ' ' + WORDS[k] + ' ', s, flags=re.I)   # 조사는 아래에서 다시 붙인다
    s = re.sub(r'(?<=[가-힣] )(500)(?=\s\d)|(?<=[가-힣])(100)(?=\s\d+배)', lambda m: m.group() + ',', s)   # '나스닥 백 두 배'가 102배로 들리지 않게 쉰다
    s = re.sub(r'(?<![A-Za-z])[A-Za-z]{1,6}(?![A-Za-z])', lambda m: ' ' + ''.join(LETTER[c] for c in m.group().upper()) + ' ', s)
    s = re.sub(r'(?<=[가-힣]) +(이|가|은|는|을|를|의|와|과|로|으로|에|에서|보다)(?=[ .,?!]|$)', r'\1', s)
    s = re.sub(r'(?<![\d가-힣])-\s*(?=\d)', '마이너스 ', s)
    s = re.sub(r'\+\s*(?=\d)', '플러스 ', s)
    s = s.replace('+', ' 플러스 ')
    num = r'\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?'
    s = re.sub(r'(' + num + r')\s*~\s*(?=\d)', lambda m: number(m.group(1)) + '에서 ', s)
    s = re.sub(r'(?<!\d)6월', '유월', s)
    s = re.sub(r'(?<!\d)10월', '시월', s)
    s = re.sub(r'(?<![\d.,])(\d{1,2})\s*(?=' + NATIVE + ')', lambda m: native(m.group(1)) + ' ', s)
    s = re.sub(r'(' + num + r')\s*(?=(?:퍼센트|년|개월))', lambda m: number(m.group(1)) + ' ', s)
    s = re.sub(r'(?<=[가-힣])(?=\d)', ' ', s)
    s = re.sub(num, lambda m: number(m.group()), s)
    s = re.sub(r'(?<=[가-힣])·(?=[가-힣])', ' ', s)
    s = re.sub(r'[·:;/()\[\]"“”\'‘’~]|→|-', ', ', s)
    s = re.sub(r'\s+', ' ', s)
    s = re.sub(r'\s*,(?:\s*,)*\s*', ', ', s)
    s = re.sub(r',\s*([.?!])', r'\1', s)
    s = re.sub(r'\s+([.?!])', r'\1', s)
    s = s.strip(' ,')
    bad = sorted(set(re.findall(r'[^가-힣 .,?!]', s)))
    if bad:
        raise Unsayable('읽는 법을 모르는 글자 ' + ' '.join(bad) + ' : ' + str(text))
    return s


def plain(text):
    """받아쓴 글과 견줄 때 쓰는 모양: 한글만, 띄어쓰기 없이"""
    try:
        s = say(text)
    except Unsayable:
        s = str(text)
    return re.sub(r'[^가-힣]', '', s)


def figures(text):
    """돈 판단에 쓰이는 숫자(퍼센트, 'NN에서', 날짜)만 나온 순서대로"""
    s = str(text).replace('−', '-').replace(',', '')
    s = re.sub(r'마이너스\s*(?=\d)', '-', s)
    return [float(x) for x in re.findall(r'(-?\d+(?:\.\d+)?)\s*(?=퍼센트|프로|%|에서|월|일)', s)]


def cer(a, b):
    """글자 오류율: b 가 a 와 얼마나 다른가"""
    if not a:
        return 0.0 if not b else 1.0
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        prev, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (x != y))
    return row[-1] / len(a)


NUM_WORD = re.compile(r'(?:[영일이삼사오육칠팔구십백천만]+|유|시|(?:열|스물|서른|마흔|쉰|예순|일흔|여든|아흔)?(?:한|두|세|네|다섯|여섯|일곱|여덟|아홉)|열|스무|서른|마흔|쉰|예순|일흔|여든|아흔)'
                      r'(?:월|일|일째|에서|이|가|은|는|을|를|의|보다)?')


def number_spans(text):
    """plain(text) 안에서 숫자를 읽은 자리 [(시작, 끝)]. 바로 앞뒤 한 글자까지 넣어, 앞에 '이'가 붙어 십삼이 이십삼이 되는 것도 잡는다."""
    out, at = [], 0
    for w in say(text).split():
        w = re.sub(r'[^가-힣]', '', w)
        if NUM_WORD.fullmatch(w):
            out.append((max(0, at - 1), at + len(w) + 1))
        at += len(w)
    return [(a, min(b, at)) for a, b in out]


def heard_ok(text, heard, limit=0.12):
    """받아쓴 글이 원문과 맞는가. 숫자는 퍼센트·날짜뿐 아니라 '3배', '13개월', '1가지'까지 하나도 달라선 안 된다."""
    heard = re.sub(r'(나스닥\s*)10([23])\s*배', r'\g<1>100 \2배', str(heard))   # '나스닥 백 두 배'를 받아쓰기가 102배로 적는 것
    a, b = plain(text), plain(heard)
    if a == b:
        return True, 0.0
    e = cer(a, b)
    same = [(m.a, m.a + m.size) for m in difflib.SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks()]
    exact = all(any(x <= s and t <= y for x, y in same) for s, t in number_spans(text))
    return exact and figures(text) == figures(heard) and e <= limit, e
