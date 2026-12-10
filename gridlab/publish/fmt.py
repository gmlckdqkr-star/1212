"""표시용 숫자 규칙: 확률은 정수 %, 순위표 합계 100, 가격은 유효숫자 2~3자리, 시점은 월·상중하순."""
import math
import pandas as pd

def sig(x, n=3):
    """유효숫자 n자리 (가격). 100 이상은 정수."""
    if x is None or not math.isfinite(x): return None
    if x == 0: return 0.0
    if abs(x) >= 100: return float(round(x))
    d = n - int(math.floor(math.log10(abs(x)))) - 1
    return round(x, max(d, 0))

def num(x, n=3):
    """글귀 속 가격: sig로 반올림하고 화면(app.js fmt)과 같게 적는다. 33.0 → '33', 10875 → '10,900'."""
    v = sig(x, n) if isinstance(x, (int, float)) else x
    if v is None: return "–"
    if isinstance(v, float) and v.is_integer(): v = int(v)
    return f"{v:,}" if abs(v) >= 10000 else str(v)

def zone(label):
    """가격대 이름('$24.61 (직전 저점 유지)', '$26.77~$28.26', '$10875 이상')을 다른 가격과 같은 규칙(유효숫자 3자리)으로.
    2026-12-10: 순위표만 '$24.61'처럼 네 자리라 같은 화면의 '24.6'과 엇갈렸음."""
    import re
    if not isinstance(label, str) or "$" not in label: return label
    out = re.sub(r"\$?(\d[\d,]*(?:\.\d+)?)", lambda m: num(float(m.group(1).replace(",", ""))), label)
    return "$" + out if label.lstrip().startswith("$") else out

def pct_int(parts):
    """확률 목록(합 1 또는 100)을 정수 %로, 합이 정확히 100이 되게 (최대 나머지 방식)."""
    tot = sum(parts)
    if tot <= 0: return [0] * len(parts)
    raw = [p / tot * 100 for p in parts]
    fl = [int(math.floor(r)) for r in raw]
    rem = 100 - sum(fl)
    order = sorted(range(len(raw)), key=lambda i: raw[i] - fl[i], reverse=True)
    for i in order[:rem]: fl[i] += 1
    return fl

def p100(x):
    """단일 확률(0~1)을 정수 %."""
    return None if x is None else int(round(float(x) * 100))

def xun(d):
    """날짜를 'YYYY년 M월 상순/중순/하순'으로."""
    d = pd.Timestamp(d)
    part = "상순" if d.day <= 10 else ("중순" if d.day <= 20 else "하순")
    return f"{d.year}년 {d.month}월 {part}"

def month(d):
    d = pd.Timestamp(d); return f"{d.year}년 {d.month}월"

def span(d1, d2):
    """시점 구간 표기: 같은 달이면 상중하순, 아니면 월 단위."""
    a, b = pd.Timestamp(d1), pd.Timestamp(d2)
    if (a.year, a.month) == (b.year, b.month):
        return xun(a) if xun(a) == xun(b) else f"{xun(a)}~{xun(b).split(' ')[-1]}"
    return f"{month(a)}~{month(b)}"
