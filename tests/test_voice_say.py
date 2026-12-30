"""읽어 주기 녹음: 숫자·종목 이름을 한글로 바르게 풀어 쓰는지, 틀리게 읽은 녹음을 걸러 내는지."""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'tools', 'voice'))
from say import Unsayable, figures, heard_ok, native, say, sino  # noqa: E402


@pytest.mark.parametrize('text, spoken', [
    ('S&P500 1년 전망. 급락 위험 18퍼센트, 평소 14퍼센트보다 높습니다.', '에스앤피 오백, 일 년 전망. 급락 위험 십팔 퍼센트, 평소 십사 퍼센트보다 높습니다.'),
    ('S&P500이 20퍼센트 이상 떨어진 비율은 31.6퍼센트로, 평소 12.4퍼센트보다', '에스앤피 오백이 이십 퍼센트 이상 떨어진 비율은 삼십일 점 육 퍼센트로, 평소 십이 점 사 퍼센트보다'),
    ('금 바닥 확률, 33에서 24퍼센트로 내렸습니다.', '금 바닥 확률, 삼십삼에서 이십사 퍼센트로 내렸습니다.'),
    ('S&P500+추세추종', '에스앤피 오백 플러스 추세추종'),
    ('반도체 3배, 나스닥100 2배', '반도체 세 배, 나스닥 백, 두 배'),
    ('SOXL 46.2퍼센트, QLD 35%', '에스오엑스엘 사십육 점 이 퍼센트, 큐엘디 삼십오 퍼센트'),
    ('VIX 보통입니다.', '빅스 보통입니다.'),
    ('CH바닥탐지 브리핑입니다. 12월 29일', '씨에이치 바닥탐지 브리핑입니다. 십이월 이십구일'),
    ('6월 10일, 10월 6일', '유월 십일, 시월 육일'),
    ('그 밖에 1가지가 더 있습니다.', '그 밖에 한 가지가 더 있습니다.'),
    ('켜진 지 13개월 됐습니다.', '켜진 지 십삼 개월 됐습니다.'),
    ('-3.1%, +2%p', '마이너스 삼 점 일 퍼센트, 플러스 이 퍼센트포인트'),
    ('1,234', '천이백삼십사'),
])
def test_say(text, spoken):
    assert say(text) == spoken


def test_numbers():
    assert [sino(n) for n in (0, 5, 10, 11, 20, 90, 100, 105, 500, 2026, 10000)] == ['영', '오', '십', '십일', '이십', '구십', '백', '백오', '오백', '이천이십육', '만']
    assert [native(n) for n in (1, 2, 12, 20, 21)] == ['한', '두', '열두', '스무', '스물한']


def test_unknown_is_not_recorded():
    with pytest.raises(Unsayable):
        say('😀 90퍼센트')


def test_misread_number_is_rejected():
    line = '인도 70퍼센트, 일본 62퍼센트입니다.'
    assert heard_ok(line, '인도 70%, 일본 62%입니다.')[0]
    assert heard_ok(line, '인도 칠십 퍼센트 일본 육십이 퍼센트입니다')[0]
    assert not heard_ok(line, '인도 70%, 일본 52%입니다.')[0]
    assert not heard_ok(line, '인도 70%입니다.')[0]
    assert figures('66에서 52퍼센트로') == [66.0, 52.0]
