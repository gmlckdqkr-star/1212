/* CH바닥탐지 — 정적 PWA. data/*.json 만 읽는다. 외부 API 호출 없음. */
(function () {
  'use strict';

  var app = document.getElementById('app');
  var DISCLAIMER = '수리적 참고 자료이며 투자 조언이 아님';
  var FALLBACK_TICKERS = ['SOXL', 'USD', 'SOXX', 'TQQQ', 'QLD', 'QQQM', 'VOO', 'SCHD', 'IWM', 'VEA', 'EWJ', 'MCHI', 'INDA', 'VGK', 'EWY', 'EWT', 'XLE', 'XLV', 'XLF', 'SHLD', 'TLT', 'GLDM', 'GDE', 'RSST', 'DBMF'];

  /* ---------------- 자료 불러오기 ---------------- */
  var store = {};
  var offline = false;
  var loadState = {};
  var refreshSeq = 0;
  var LOAD_MS = 30000;
  /* 이 화면에 쓴 자료 가운데 받지 못한 것과 날짜가 뒤처진 것. 예전에는 자료가 빠져도 '특별한 것이 없다'고 말하는 칸이 있었고, 늦은 자료라는 말은 홈에만 있었다(2026-12-22) */
  var gaps = {}, used = {};
  var GAP_NAME = { tickers: '종목 목록', outlook: '시장 전망', econ: '경제 지표', market: '시장 지표', news: '뉴스', events: '일정', fundamentals: '기업 실적' };
  function gapBlock(meta, home, skip) {
    var gone = [], old = [];
    if (!home) { var late = lateNote(meta); if (late) old.push(late.text + ' 아래는 마지막 결과입니다.'); }
    Object.keys(GAP_NAME).forEach(function (k) {
      var g = gaps[k];
      if (!g || !used[k] || k === skip) return;
      if (g.gone) gone.push(GAP_NAME[k]);
      else if (k !== 'events' && isObj(meta) && has(g.asof) && has(meta.asof) && String(g.asof).slice(0, 10) < String(meta.asof).slice(0, 10)) old.push(GAP_NAME[k] + ' 자료는 ' + mdKo(g.asof) + ' 것입니다.');
    });
    var tx = (gone.length ? ['받지 못한 자료: ' + gone.join(', ') + '. 이 화면에서 빠져 있으니 잠시 뒤 새로 고침을 눌러 주세요.'] : []).concat(old);
    return tx.length ? '<div class="banner warn gapnote" role="note">⚠ ' + tx.map(esc).join('<br>') + '</div>' : '';
  }
  function mdKo(d) { var p = String(d).slice(0, 10).split('-'); return p.length === 3 ? Number(p[1]) + '월 ' + Number(p[2]) + '일' : String(d); }

  function usableEconData(name, j) {
    if (name === "econ") return isObj(j) && !j.sample && typeof j.asof === "string" && Array.isArray(j.groups);
    if (name === "meta") return isObj(j) && !j.sample && typeof j.asof === "string";
    return !!j && !j.sample;
  }

  function load(name) {
    used[name] = 1;
    if (!store[name]) {
      var states = loadState;
      states[name] = 'missing';
      /* 2026-12-22: 파일 하나가 끝내 답하지 않으면 화면 전체가 '불러오는 중'에 멈춰 있었다. 30초가 지나면 그 자료 없이 그리고, 빠졌다고 적는다 */
      var stop = null, late = new Promise(function (ok) { stop = setTimeout(function () { ok(null); }, LOAD_MS); });
      var got = fetch('data/' + name + '.json', { cache: 'no-cache' })
        .then(function (r) {
          var cached = !!r.headers.get('X-SW-Fallback');
          if (cached && states === loadState && r.headers.get('X-SW-Fallback') !== 'slow') offline = true;
          if (!r.ok) return null;
          return r.json().then(function (j) {
            if (!usableEconData(name, j)) return null;
            states[name] = cached ? 'cached' : 'live';
            return j;
          });
        })
        .catch(function () {
          if (states === loadState && navigator.onLine === false) offline = true;
          return null;
        });
      store[name] = Promise.race([got, late]).then(function (j) {
        clearTimeout(stop);
        if (states === loadState) gaps[name] = j ? { asof: j.asof } : { gone: true };
        return j;
      });
    }
    return store[name];
  }

  /* ---------------- 작은 도우미 ---------------- */
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function has(v) {
    return v !== null && v !== undefined && v !== '' && !(typeof v === 'number' && !isFinite(v));
  }
  function isObj(v) { return !!v && typeof v === 'object' && !Array.isArray(v); }
  function arr(v) { return Array.isArray(v) ? v : []; }
  function get(o, path) {
    var cur = o;
    var ks = path.split('.');
    for (var i = 0; i < ks.length; i++) {
      if (cur == null || typeof cur !== 'object') return undefined;
      cur = cur[ks[i]];
    }
    return cur;
  }
  /* 숫자는 받은 그대로. 큰 수만 천 단위 쉼표. */
  function fmt(v) {
    if (!has(v)) return '–';
    if (typeof v === 'number') {
      return Math.abs(v) >= 10000 ? v.toLocaleString('en-US', { maximumFractionDigits: 8 }) : String(v);
    }
    return esc(v);
  }
  function cnt(v) { return typeof v === 'number' && isFinite(v) ? Math.round(v).toLocaleString('en-US') : fmt(v); }   /* 횟수: 1,000부터 쉼표 */
  function brk(v) { return has(v) ? esc(v).replace(/~/g, '~<wbr>') : '–'; }
  function pct(v) { return has(v) ? fmt(v) + '%' : '–'; }
  function sgn(v) { return typeof v === 'number' && v > 0 ? '+' + fmt(v) : fmt(v); }
  function arrow(v) { return v > 0 ? '▲' : v < 0 ? '▼' : '–'; }
  function dirWord(v) { return v > 0 ? '상승' : v < 0 ? '하락' : '보합'; }
  function chg(v, unit) {
    if (typeof v !== 'number') return '<span class="muted">–</span>';
    return '<span class="chg' + (v > 0 ? ' up' : v < 0 ? ' down' : '') + '">' + arrow(v) + ' ' + fmt(Math.abs(v)) + (unit || '') + ' ' + dirWord(v) + '</span>';
  }
  /* 지표의 오르내림은 회색으로: 빨강·파랑이 좋고 나쁨처럼 읽히지 않게(좋고 나쁨은 우호·부담 색만 쓴다, 2026-12-09) */
  function chgN(v, unit) { return '<span class="chg">' + (typeof v !== 'number' ? '–' : v === 0 ? '변동 없음' : arrow(v) + ' ' + fmt(Math.abs(v)) + (unit || '')) + '</span>'; }
  function chgUnit(u) { return u === '%' ? '%p' : (u || ''); }
  function na(msg) { return '<p class="na">' + esc(msg || '자료 없음') + '</p>'; }
  function safe(fn, msg) {
    try {
      var r = fn();
      return (r === undefined || r === null || r === '') ? na(msg) : r;
    } catch (e) {
      if (window.console && console.warn) console.warn('render', e);
      return na(msg);
    }
  }
  // 발표 주기(일간·주간·월간·분기)의 정상 지연을 넘었을 때만 '몇 거래일 전 값'을 붙인다(stale_late는 계산 쪽에서 정함)
  function isLate(c) { return c.stale_late === true || (c.stale_late == null && c.stale_days > 0); }
  function badge(text, kind) { return '<span class="badge ' + (kind || '') + '">' + esc(text) + '</span>'; }
  /* 수준 칸: 다섯 칸 중 지금 위치 한 칸만 칠한다(왼쪽 = 과거보다 낮음, 오른쪽 = 높음). 2026-12-08 Hee 요청으로 4칸 → 5칸.
     예전 4칸은 '극단'이 낮은 쪽·높은 쪽 모두 네 칸이 다 차서, 극단적으로 낮을 때도 높은 것처럼 보였다. */
  var BAND_KEYS = ['extreme_low', 'low', 'mid', 'high', 'extreme_high'];
  var BAND_WORD = { extreme_low: '극단 낮음', low: '낮음', mid: '보통', high: '높음', extreme_high: '극단 높음' };
  function bandKey(c) {
    if (!isObj(c)) return null;
    if (BAND_KEYS.indexOf(c.band_key) >= 0) return c.band_key;
    var w = String(c.band || '');
    if (w === '낮음') return 'low'; if (w === '보통') return 'mid'; if (w === '높음') return 'high';
    if (/극단/.test(w)) return /낮/.test(w) || (typeof c.pctile === 'number' && c.pctile < 50) ? 'extreme_low' : 'extreme_high';
    return null;
  }
  function band(c) {
    var k = bandKey(c);
    if (!k) return '<span class="muted">–</span>';
    var n = BAND_KEYS.indexOf(k), cells = '';
    for (var i = 0; i < 5; i++) cells += '<i class="' + (i === n ? 'on b' + i : '') + '"></i>';
    return '<span class="band" title="수준 다섯 칸: 왼쪽부터 극단 낮음·낮음·보통·높음·극단 높음 (좋고 나쁨이 아님)"><small class="muted">수준</small><span class="meter" aria-hidden="true">' + cells + '</span><span>' + esc(BAND_WORD[k]) + '</span></span>';
  }
  function bandWord(c) { var k = bandKey(c); return k ? BAND_WORD[k] : (isObj(c) && has(c.band) ? String(c.band) : '–'); }
  function dirArrowWord(w) {
    if (!has(w)) return '–';
    var s = String(w);
    var a = /상승|증가|확대|가속|개선/.test(s) ? '▲' : /하락|감소|축소|감속|악화/.test(s) ? '▼' : '–';
    return a + ' ' + esc(s);
  }
  function T(s) {
    if (typeof s !== 'string') return NaN;
    if (/^\d{4}-\d{2}$/.test(s)) s += '-01';
    return Date.parse(s);
  }

  /* ---------------- 용어 풀이 (화면당 처음 한 번) ---------------- */
  var GLOSS = {
    '세계 위험 신호': '시장을 흔들었던 일(유가·곡물값 급등, 금리차 역전 등)이 숫자로 드러났는지 보는 켜짐/꺼짐 신호',
    '분기급': '종목마다 정한 폭(10~25%)만큼 오르내리는 파동의 저점·고점. 짧으면 몇 주, 길면 몇 년 걸립니다',
    '대단위급': '1~5년짜리 대사이클의 저점·고점(대바닥·대고점)',
    '대바닥': '대단위급 사이클의 바닥(1~5년에 한 번 나오는 큰 저점)',
    '확인선': '저점을 깨기 전에 이 가격을 회복하면 바닥 확정 확률이 이렇게 오릅니다',
    '80% 구간': '앞으로의 값이 10번에 8번쯤 들어오도록 만든 범위. 과거 시험에서 반도체·나스닥100은 10번에 8~9번, S&P500은 7번쯤 들어왔습니다',
    '50% 구간': '실제 값이 절반쯤 들어오는 범위. 바닥은 과거 검증에서 실제로 절반 넘게 들어온 더 좁은 범위',
    '백분위': '과거 기록 중 지금 값보다 낮았던 비율(높을수록 역사적으로 높은 편)',
    '괴리율': '현재가가 적정가 중간값에서 떨어진 정도',
    '위치': '가격 위치 점수. 자기 과거 가격과 견줘 1이면 싼 편, 10이면 비싼 편. 검증됨: 과거에 낮은 점수 뒤 1년 수익이 더 좋았음 · 참고만: 그렇지 않았음'
  };
  /* ---------------- 용어 설명 (정보 탭, 2026-12-08 Hee 요청) ----------------
     앱에 나오는 말을 처음 보는 사람도 알 수 있게 1~2문장으로. 분류마다 접힌 칸. */
  var GLOSSARY = [
    ['표시 읽는 법', [
      ['과거 비율', '바닥(또는 고점)이 "이미 생겼을 확률" 옆에 붙는 표시입니다. 과거에 지금과 같은 위치(저점에서 확정선까지 올라온 정도)에 있었던 날들 가운데, 그 저점이 끝내 지켜진 비율을 그대로 센 숫자입니다. 분기급 바닥은 하루 등락에 덜 흔들리도록 오늘 값과 어제까지의 값을 반씩 섞습니다. 그때그때 알 수 있던 자료만으로 내 본 값이 실제와 맞았는지 검증을 통과했습니다. 얼마나 올라왔는지만 보고 낸 숫자라 바닥을 미리 알려 주지는 않습니다.'],
      ['백분위', '과거 기록 가운데 지금 값보다 낮았던 비율입니다. 90이면 과거의 90%보다 높은, 역사적으로 높은 편이라는 뜻입니다.'],
      ['수준 5칸', '왼쪽부터 극단 낮음(하위 5%)·낮음(5~20%)·보통·높음(80~95%)·극단 높음(상위 5%)이고, 지금 위치 한 칸만 칠합니다. 공포탐욕지수만 CNN 구간(25·45·55·75)을 씁니다.'],
      ['우호 · 중립 · 부담', '그 지표가 지금 주식시장에 좋은 쪽인지 나쁜 쪽인지입니다. 과거에 같은 구간(낮은·가운데·높은 3분의 1)이었을 때 1년 뒤 S&P500(반도체 매출은 반도체지수) 수익률이 근거이고, 과거 기간을 반으로 나눠 봐도 같은 방향일 때만 자료로 정합니다. 막대는 오른쪽일수록 우호적이며, 위의 수준 5칸과는 다른 눈금입니다.'],
      ['통념', '흔히 알려진 해석이지만 과거 자료로는 방향이 뚜렷하지 않거나 시기마다 반대였던 것입니다. 화면에는 우호·부담으로 적지 않고, 지표 카드의 ‘근거’ 칸에만 적습니다.'],
      ['색', '초록은 시장에 우호적, 주황은 부담이라는 뜻입니다. 빨강 ▲·파랑 ▼는 가격이 오르고 내린 방향일 뿐 좋고 나쁨이 아닙니다. 지표 카드의 오르내림은 회색으로 적습니다.'],
      ['자료 짧음', '자료가 30년이 안 돼, 과거 자료로 정한 좋은 쪽·나쁜 쪽이 우연일 수 있다는 표시입니다.'],
      ['스피커 버튼', '맨 위 스피커를 누르면 알림, 검증이 좋은 종목의 바닥·고점 확률, 어제와 달라진 점, 시장 전망, 핵심 지표 여건을 짧게 읽어 줍니다. 검증을 넘지 못한 숫자는 읽지 않습니다. 다시 누르면 멈춥니다. 읽는 동안 스피커 아래에 나오는 −, + 로 속도를 바꿀 수 있고(처음에는 1.5배), 고른 속도는 이 기기에 남습니다.'],
      ['엇갈림', '심플 보기의 한 줄 결론입니다. 우호와 부담의 개수 차이가 2개 미만이라 한쪽으로 기울지 않았다는 뜻입니다.'],
      ['참고만', '미리 정한 과거 검증 기준을 넘지 못한 숫자입니다. 첫 시험은 넘었지만 아래 ‘여러 번 시험 걸러 내기’를 못 넘은 것도 여기에 듭니다. 숨기지는 않지만 판단 근거로는 약합니다.'],
      ['여러 번 시험 걸러 내기', '숫자를 수백 개 시험하면 그중 몇 개는 우연히 좋아 보입니다. 그래서 시험한 개수만큼 기준을 더 엄하게 잡고, 다른 자료로 한 번 더 확인해 둘 다 넘은 것만 ‘검증됨’이라 부릅니다.'],
      ['전년비 · 연율 · %p', '전년비는 1년 전과 견준 변화율, 연율은 한 분기 변화를 1년치로 늘려 본 값입니다. %p는 퍼센트끼리의 차이로, 3%에서 4%가 되면 1%p 오른 것입니다.']
    ]],
    ['종목(ETF) 화면', [
      ['바닥 확률', '최근에 찍은 저점이 깨지지 않고 이번 파동의 바닥으로 남을 가능성입니다. 가격이 싼지 비싼지와는 다른 이야기입니다.'],
      ['조정 · 조정 저점', '고점에서 내려왔지만 분기급 하락이라 할 만큼은 아닌 상태가 조정입니다. 조정 저점 확률은 이번 조정에서 찍은 저점이 깨지지 않고 전고점을 되찾을 가능성입니다.'],
      ['고점 확률', '최근에 찍은 고점이 이번 파동의 꼭대기로 남을 가능성입니다.'],
      ['분기급', '종목마다 정한 폭(10~25%)만큼 오르내리는 파동입니다. 짧으면 몇 주, 길면 몇 년 걸립니다. 분기급 바닥·고점은 이 파동의 저점·고점입니다.'],
      ['대단위급 · 대바닥', '1~5년짜리 큰 사이클입니다. 대바닥·대고점은 몇 년에 한 번 나오는 큰 저점·고점입니다.'],
      ['1순위', '바닥 후보가 여럿일 때 앱이 가장 가능성 높다고 본 후보입니다.'],
      ['확인선', '저점을 깨기 전에 이 가격을 되찾으면 바닥이 굳었을 확률이 더 올라가는 기준 가격입니다.'],
      ['적정가', '이 앱의 계산으로 본 보통 수준의 가격대(중간값과 범위)입니다. 목표 주가가 아닙니다.'],
      ['괴리율', '현재가가 적정가 중간값에서 몇 % 떨어져 있는지입니다. +면 비싼 쪽, −면 싼 쪽입니다.'],
      ['가격 위치 점수(1~10)', '그 종목의 긴 과거 가격과 견줘 1이면 싼 편, 10이면 비싼 편입니다. 기초지수가 자기 추세보다 얼마나 위·아래인지와 3년 고점 대비 하락폭을 섞어 매깁니다. 그래서 \'적정가와 괴리율\' 칸의 숫자와는 다릅니다.'],
      ['80% 구간', '과거 검증에서 실제 값이 약 80% 들어온 범위입니다. 실제 포함 비율이 80%에 가까울수록 잘 맞은 것입니다.'],
      ['50% 구간', '실제 값이 절반쯤 들어오는 범위입니다. 고점은 계산 결과의 가운데 절반(25%~75%)입니다. 바닥은 가운데 절반이 과거 검증에서 실제 바닥을 74~78%나 담을 만큼 넓어서, 더 좁게 잡고도 실제로 절반 넘게(57~63%) 들어온 범위를 씁니다. 옆에 ‘과거 적중’으로 그 비율을 적습니다. 더 넓은 80% 구간은 옆에 작게 적습니다(80% 구간이 50% 구간을 다 담지 못하면 적지 않습니다).'],
      ['과거 확률 검증 통과·겨우 통과·참고만·미통과', '바닥 확률이 과거 비슷한 하락에서, 늘 과거 평균만 말하는 것보다 더 잘 맞았는지 본 등급입니다(구별력 검증, 기준은 결과를 보기 전에 정함). ‘참고만’은 첫 시험은 넘었지만 여러 번 시험 걸러 내기를 못 넘은 것입니다. 통과하지 못한 종목은 큰 숫자 대신 과거 평균을 보여 주고, 계산값은 후보 표에만 작게 남깁니다. 2026년 12월부터 큰 숫자는 ‘과거 비율’(지금 위치를 반영해 센 값)이고, 이 값이 검증을 통과한 종목에 ‘통과’가 붙습니다.'],
      ['과거 평균(저점이 지켜진 비율)', '과거 비슷한 하락(저점에서 처음 반등했을 때)에서 그 저점이 끝내 바닥으로 남은 비율입니다. 지금 상황을 따로 따지지 않은 평균이라, 확률 계산이 평균보다 낫지 않은 종목에 대신 보여 줍니다.'],
      ['실전 기록장', '앱이 매일 낸 숫자를 그날그날 기록해 두고, 결과가 나오면 자동으로 채점한 성적입니다. 새 기록은 다음 거래일 개장 전에 발행 검사를 통과한 최초 예측을 채점합니다. 같은 날 다시 계산한 값은 따로 보관합니다.'],
      ['빌려 씀', '그 종목의 자료가 짧아, 같은 계열 지수로 한 검증 결과를 대신 쓴다는 표시입니다.'],
      ['레버리지 ETF', 'TQQQ·SOXL처럼 기초지수 하루 움직임의 2배·3배로 움직이는 ETF입니다. 오래 들고 있으면 단순히 지수×배수만큼 움직이지 않을 수 있습니다. 배수만큼 돈을 빌리는 비용이 들고 이 비용은 금리를 따라 오르내립니다. 앞날 계산은 이 비용을 오늘 금리로 고정해 씁니다(금리가 내리면 실제 비용은 더 적어집니다).']
    ]],
    ['시장 지표', [
      ['심리 쏠림', '시장 참여자의 생각이 한쪽으로 몰린 정도입니다. 7:3은 값이 70 이상(낙관)·30 이하(비관), 과거 30%·극단 10%는 그때까지 과거 값 가운데 위·아래 끝에 있다는 뜻입니다. 과거 검증으로는 비관 쪽 극단의 업종 폭만 통과했습니다.'],
      ['업종 폭', '49개 업종 가운데 주가가 200거래일 평균보다 위에 있는 업종 비율입니다. 거의 모든 업종이 평균 아래로 내려앉으면(과거 하위 10%) 그 뒤 6개월 성적이 평소보다 좋았습니다.'],
      ['강세:약세 (AAII)', '미국 개인투자자 협회가 매주 묻는 앞으로 6개월 전망에서 오른다·내린다고 답한 사람의 비율입니다. 앱은 중립을 빼고 둘만 견줍니다.'],
      ['풋/콜 비율', '하락에 거는 옵션(풋)과 상승에 거는 옵션(콜)의 거래량 비율입니다. 앱은 콜:풋 비율로 바꿔 보여 줍니다(풋/콜 0.6 → 콜 63 : 풋 37).'],
      ['버핏지수', '미국 주식 전체 시가총액을 GDP로 나눈 값입니다. 높을수록 경제 규모에 비해 주가가 비싼 편입니다.'],
      ['공포탐욕지수', '투자자 심리를 0(극단적 공포)~100(극단적 탐욕)으로 나타낸 값입니다. 2020년 10월부터는 CNN 공식 값, 그 전은 이 앱이 CNN과 비슷한 방식으로 만든 자체 근사값입니다.'],
      ['공포탐욕 점수와 백분위', '점수는 CNN이 매긴 0~100이고, 백분위는 그 점수가 과거(자체 근사값 포함) 기록 중 어디쯤인지입니다. 그래서 두 숫자가 다를 수 있습니다.'],
      ['VIX', 'S&P500이 앞으로 30일 동안 얼마나 출렁일지 옵션 시장이 예상한 값입니다. 흔히 공포 지수라 부르며 높을수록 불안이 큽니다.'],
      ['순유동성', '연준 총자산에서 재무부 현금(TGA)과 역레포를 뺀 값입니다. 늘면 시장에 풀린 돈이 많아지는 쪽입니다.'],
      ['M2 통화량 증가율', '시중에 도는 돈(현금·예금 등)이 1년 전보다 얼마나 늘었는지입니다.'],
      ['하이일드 스프레드', '신용이 낮은 회사의 채권 금리가 국채보다 얼마나 높은지입니다. 벌어지면 돈 빌리기가 어려워지고 불안이 커졌다는 신호입니다.'],
      ['Baa-10년 스프레드', '중간 신용등급(Baa) 회사채 금리에서 10년 국채 금리를 뺀 값입니다. 하이일드 자료가 짧아 긴 과거와 견줄 때 대신 씁니다.'],
      ['10년물 금리', '미국 정부가 10년 동안 돈을 빌릴 때의 금리입니다. 여러 대출 금리와 주식 가치 평가의 기준이 됩니다.'],
      ['실질금리', '금리에서 앞으로 예상되는 물가상승률을 뺀 값입니다. 오르면 성장주와 금에 부담인 경우가 많습니다.'],
      ['S&P500 200일선 이격', 'S&P500이 최근 200거래일 평균 가격보다 몇 % 위나 아래에 있는지입니다.'],
      ['달러지수(DXY)', '유로·엔·파운드 등 주요 6개 통화와 견준 달러의 값입니다. 오르면 해외 매출 비중 큰 기업에 부담입니다.'],
      ['구리/금 비율', '경기에 민감한 구리 가격을 안전자산인 금 가격으로 나눈 값입니다. 오르면 경기 낙관, 내리면 경기 걱정 쪽입니다.'],
      ['반도체 매출 증가율', '전 세계 반도체 월 매출이 1년 전보다 얼마나 늘었는지(3개월 평균)입니다. 증가율이 꺾인 뒤 반도체주가 약해진 경우가 많았습니다.']
    ]],
    ['경제 지표', [
      ['경기 국면', '성장과 물가가 빨라지는지 느려지는지로 나눈 네 가지 상태입니다(예: 성장 가속·물가 가속).'],
      ['삼의 법칙', '실업률 3개월 평균이 지난 12개월 최저보다 0.5%p 이상 오르면 경기침체가 시작됐다고 보는 신호입니다.'],
      ['침체 확률(금리차·신용·실업 모형)', '금리차·회사채 스프레드·실업률 변화·금융여건으로 12개월 안에 경기침체일 확률을 추정한 값입니다.'],
      ['10년-3개월 금리차', '10년 국채 금리에서 3개월 국채 금리를 뺀 값입니다. 마이너스(장단기 역전)가 되면 과거에 침체가 뒤따른 경우가 많았습니다.'],
      ['세계 위험 신호', '유가·곡물값 급등, 금리차 역전처럼 시장을 흔들었던 일이 숫자로 드러났는지 보는 켜짐/꺼짐 신호입니다. 과거에 켜졌을 때 1년 안에 S&P500이 20% 이상 떨어진 비율을 평소와 견줍니다. 미리 정한 기준을 통과한 것만 위에 보입니다.'],
      ['역전 뒤 풀림', '장단기 금리차가 마이너스(역전)였다가 다시 플러스로 돌아온 상태입니다. 흔히 이때가 더 위험하다고 합니다. 이 앱의 검증 결과는 경제 탭 ‘세계 위험 신호’에 있습니다.'],
      ['GDP · GDPNow', 'GDP는 나라 경제 전체가 만든 가치입니다. GDPNow는 애틀랜타 연준이 공식 발표 전에 이번 분기 GDP를 미리 추정한 값입니다.'],
      ['CPI · PCE · 근원', '둘 다 소비자 물가입니다. PCE는 연준이 목표(2%)로 삼는 물가이고, 근원은 값이 크게 출렁이는 식품·에너지를 뺀 것입니다.'],
      ['기대인플레이션', '시장이 예상하는 앞으로 10년 동안의 평균 물가상승률입니다.'],
      ['기준금리', '미국 연준이 정하는 정책 금리입니다. 올리면 돈줄을 죄고, 내리면 푸는 쪽입니다.'],
      ['역레포 · 재무부 일반계정 · 지급준비금', '역레포와 재무부 일반계정(TGA)은 시장 밖에 묶인 돈, 지급준비금은 은행이 연준에 맡긴 돈입니다. 앞의 둘이 줄면 시장에 도는 돈이 늘어나는 쪽입니다.'],
      ['금융여건지수(NFCI)', '시카고 연준이 만든 돈 구하기 쉬운 정도입니다. +면 평소보다 빡빡하고, −면 느슨합니다.'],
      ['금융스트레스', '세인트루이스 연준이 만든 금융시장 긴장도입니다. 0보다 높으면 평소보다 불안합니다.'],
      ['은행 대출태도', '은행이 기업 대출을 깐깐하게 하는지입니다. +면 깐깐해지는 쪽입니다.'],
      ['시카고연준 활동지수', '여러 경제 통계를 묶은 지수입니다. 0이면 평균 성장, 마이너스면 평균보다 약합니다.'],
      ['필라델피아 연준 제조업지수', '필라델피아 지역 제조업체 설문입니다. 0보다 크면 제조업 경기가 좋아지는 쪽입니다(유료인 ISM 대신 씁니다).'],
      ['주택착공 · 건축허가', '새로 짓기 시작한 집과 허가받은 집의 수입니다. 금리에 민감해 경기를 앞서 보여 주는 편입니다.'],
      ['실질실효환율', '물가까지 반영해 그 나라 돈의 값이 교역 상대국들과 견줘 어떤지 보는 숫자입니다. 100보다 높으면 비싼 편, 낮으면 싼 편입니다.'],
      ['원화로 본 통화 가격 위치', '그 통화가 원화에 견줘 자기 과거보다 싼지 비싼지입니다. 가까운 날의 환율 방향은 알려 주지 않습니다.']
    ]],
    ['전망과 검증', [
      ['급락 위험', '앞으로 1년 안에 S&P500이 지금보다 20% 넘게 떨어진 적이 있을 확률입니다.'],
      ['급등', '앞으로 1년 안에 S&P500이 지금보다 30% 넘게 오른 적이 있을 확률입니다.'],
      ['장기 호황', '3년 뒤 S&P500이 지금보다 50% 넘게 올라 있을 확률입니다.'],
      ['평소 빈도', '과거 전체에서 그런 일이 실제로 일어난 비율입니다. 앱의 확률이 이보다 뚜렷이 높거나 낮아야 의미가 있습니다.'],
      ['순차 백테스트', '과거 어느 날에 서서 그날까지의 자료만으로 계산하고, 그 뒤 실제 결과와 맞춰 보기를 날짜를 옮겨 가며 반복한 시험입니다.'],
      ['확률 보정', '계산한 확률이 실제로 일어난 빈도와 맞도록 고치는 일입니다.'],
      ['로그점수', '과거 예측이 얼마나 맞았는지 매긴 점수로, 0에 가까울수록 잘 맞았습니다.'],
      ['표본외 검증', '규칙을 만들 때 쓰지 않은 기간의 자료로 다시 시험해 본 결과입니다.'],
      ['과거 적중률', '가격 위치 점수가 낮았던 달(1~3)과 높았던 달(8~10)을 하나씩 짝지었을 때, 낮았던 달 쪽이 1년 뒤 수익이 더 좋았던 비율입니다. 50%면 동전 던지기와 같고, 높을수록 점수가 과거에 잘 맞았습니다.'],
      ['우연일 가능성', '아무 뜻 없이 움직이는 가짜 가격에서도 그만한 차이가 나오는 비율입니다. 가격 위치 점수는 이 값이 10% 아래이고, 여러 번 시험 걸러 내기와 다른 자료 재확인까지 넘어야 검증됨으로 표시합니다.'],
      ['상장 전 자료 잇기', 'ETF가 생기기 전 기간을 그 나라 지수(달러로 환산)나 먼저 나온 비슷한 ETF의 실제 수익률로 이어 붙인 것입니다. 모형으로 만든 값은 쓰지 않습니다.'],
      ['대단위급 가정', '대단위급 숫자를 계산할 때 넣는 앞날 가정 묶음입니다. 정보 탭 설정에서 고르고, 이 기기에만 저장됩니다.'],
      ['복리', '번 돈에 다시 이자(수익)가 붙어 불어나는 것입니다. 정보 탭 복리 계산기는 1년에 한 번 불어난다고 보고, 시작 금액 × (1 + 연 수익률)^기간 = 최종 금액으로 계산합니다. 기본은 사고팔 때 비용과 양도세(250만 원 넘는 수익의 22%)를 뺀, 손에 쥐는 돈입니다.']
    ]]
  ];
  function glossaryBlock() {
    return '<p class="muted small">앱에 나오는 말을 짧게 풀었습니다. 분류를 눌러 펼치세요.</p>' + GLOSSARY.map(function (g) {
      return details('gl-' + g[0], esc(g[0]) + ' <small class="muted">' + g[1].length + '개</small>',
        '<dl class="glossdl">' + g[1].map(function (t) { return '<dt>' + esc(t[0]) + '</dt><dd>' + esc(t[1]) + '</dd>'; }).join('') + '</dl>', false);
    }).join('');
  }
  var seen = {};
  function gl() {
    var out = [];
    for (var i = 0; i < arguments.length; i++) {
      var k = arguments[i];
      if (seen[k] || !GLOSS[k]) continue;
      seen[k] = true;
      out.push('<li><b>' + esc(k) + '</b> ' + esc(GLOSS[k]) + '</li>');
    }
    return out.length ? '<ul class="gloss" aria-label="용어 풀이">' + out.join('') + '</ul>' : '';
  }

  /* ---------------- 상태 ---------------- */
  var state = { frame: 'q' };
  var LS_PRESET = 'gv_preset';
  function lsGet(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
  function lsSet(k, v) { try { localStorage.setItem(k, v); } catch (e) { /* 사생활 모드 등 */ } }

  /* ---------------- 화면 보기: 심플 / 자세히 ----------------
     심플은 화면마다 가장 중요한 다섯 가지만 그린다. 선택은 이 기기에 저장한다. */
  var LS_MODE = 'gv_mode';
  var SIMPLE = lsGet(LS_MODE) === 'simple';
  var SIMPLE_HIDE = { '어제와 달라진 점': 1, '경제·그 밖의 지표': 1, '과거 같은 국면에서는': 1 };

  /* ---------------- 앱처럼 쓰기 안내 ----------------
     링크를 다른 앱(카카오톡 등) 안에서 열면 홈 화면에 추가할 수 없다. 그 상황을 알아채 어디서 열어야 하는지 알려 준다. */
  var UA_S = navigator.userAgent || '';
  var IS_IOS = /iPhone|iPad|iPod/i.test(UA_S) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
  var IS_ANDROID = /Android/i.test(UA_S);
  var IS_KAKAO = /KAKAOTALK/i.test(UA_S);
  var IN_APK = /GridApp\//.test(UA_S);
  var NATIVE = IN_APK && !!(window.GridApp && window.GridApp.setAlerts);   /* 휴대폰 알림을 띄울 수 있는 새 앱 */
  if (NATIVE) { try { if (window.GridApp.alertsOn() !== alertOn()) window.GridApp.setAlerts(alertOn()); } catch (e) { /* 무시 */ } }          /* 갤럭시용 앱 파일로 열었을 때(앱이 주소 끝에 붙이는 표시) */
  var STANDALONE = IN_APK || !!((window.matchMedia && window.matchMedia('(display-mode: standalone)').matches) || navigator.standalone === true);
  var INAPP = /KAKAOTALK|NAVER\(inapp|Instagram|FBAN|FBAV|FB_IAB|Line\/|DaumApps|BAND\/|everytimeApp|Twitter|Threads|Slack|Claude|GSA\/|; wv\)/i.test(UA_S) && !IN_APK || (IS_IOS && !/Safari\//i.test(UA_S));
  /* 갤럭시(안드로이드)용 앱 파일. 저장소의 android-app 작업이 만들어 올린다. 아이폰용은 없다. */
  var APK_URL = 'https://github.com/gmlckdqkr-star/1212/releases/download/apk/etf-app.apk';
  var LS_HINT = 'gv_install_hint';
  var installEvt = null;      /* 안드로이드 Chrome이 주는 설치 창 */
  window.addEventListener('beforeinstallprompt', function (e) {
    e.preventDefault(); installEvt = e;
    document.querySelectorAll('[data-act="install"]').forEach(function (b) { b.hidden = false; });
  });
  function appLink() { var c = lsGet('gv_code'); return location.origin + location.pathname + (c ? '#c=' + c : ''); }
  function installSteps() {
    var copy = '<button type="button" class="hintbtn" data-act="copylink">주소 복사</button>';
    if (INAPP) {
      var open = IS_KAKAO ? '<a class="hintbtn main" href="kakaotalk://web/openExternal?url=' + encodeURIComponent(appLink()) + '">다른 브라우저로 열기</a>'
        : IS_ANDROID ? '<a class="hintbtn main" href="intent://' + esc(location.host + location.pathname) + '#Intent;scheme=https;package=com.android.chrome;end">Chrome으로 열기</a>' : '';
      return '<p>지금은 다른 앱 안에서 열려 있습니다. ' + (IS_IOS ? 'Safari에서 열면 홈 화면에 추가해 앱처럼 쓸 수 있습니다.' : 'Chrome에서 열면 앱 파일을 받아 설치할 수 있습니다.') + '</p><ol class="hintol">' +
        (IS_IOS ? '<li>화면 구석의 나침반 모양이나 ⋯ 메뉴에서 "Safari로 열기"를 누릅니다. 없으면 주소를 복사해 Safari에 붙여 넣습니다.</li><li>Safari 아래쪽 공유 버튼(네모에서 화살표가 나오는 모양)을 누르고 "홈 화면에 추가"를 고릅니다.</li>'
          : '<li>아래 버튼으로 Chrome에서 엽니다. 안 되면 주소를 복사해 Chrome에 붙여 넣습니다.</li><li>Chrome에서 이 안내의 "앱 파일 받기"를 누릅니다.</li>') +
        '</ol><p class="hintrow">' + open + copy + '</p>';
    }
    if (IS_IOS) {
      return '<p>홈 화면에 추가하면 앱처럼 쓸 수 있습니다.</p><ol class="hintol"><li>공유 버튼(네모에서 화살표가 나오는 모양)을 누릅니다.</li><li>아래로 내려 "홈 화면에 추가"를 고르고 "추가"를 누릅니다.</li><li>홈 화면에 생긴 아이콘으로 엽니다.</li></ol>' +
        '<p class="muted small">Safari에서 하는 것이 가장 확실합니다. 홈 화면에 생긴 아이콘으로 처음 열 때 초대 코드를 한 번 다시 묻습니다.</p>' +
        (lsGet('gv_code') ? '<p class="hintrow"><button type="button" class="hintbtn" data-act="copycode">초대 코드 복사</button></p>' : '');
    }
    if (IS_ANDROID) {
      return '<p>갤럭시는 앱 파일을 받아 설치하면 됩니다.</p>' +
        '<p class="hintrow"><a class="hintbtn main" href="' + APK_URL + '">앱 파일 받기</a>' + (lsGet('gv_code') ? '<button type="button" class="hintbtn" data-act="copycode">초대 코드 복사</button>' : '') + '</p>' +
        '<ol class="hintol"><li>받은 파일(etf-app.apk)을 엽니다.</li><li>"출처를 알 수 없는 앱" 안내가 나오면 "설정"을 눌러 허용한 뒤 "설치"를 누릅니다.</li><li>앱을 처음 열 때 초대 코드를 한 번 넣습니다.</li></ol>' +
        '<p class="muted small">설치가 막히면 휴대폰 설정에서 "보안 위험 자동 차단"을 잠시 끄고 설치한 뒤 다시 켜 주세요. 파일 설치가 어려우면 Chrome 오른쪽 위 ⋮ 메뉴의 "홈 화면에 추가"로도 쓸 수 있습니다.</p>';
    }
    return '<p>휴대폰의 Safari(아이폰)나 Chrome(안드로이드)에서 이 주소를 열고 홈 화면에 추가하면 앱처럼 쓸 수 있습니다.</p><p class="hintrow">' + copy + '</p>';
  }
  /* 홈 화면 맨 위 안내: 이미 앱으로 열었거나, 닫았거나, 컴퓨터면 보이지 않는다 */
  function installHint() {
    if (STANDALONE || !(IS_IOS || IS_ANDROID) || lsGet(LS_HINT) === '1') return '';
    return '<section class="card hintcard" aria-label="앱처럼 쓰기"><h2>' + (INAPP ? '앱처럼 쓰려면 ' + (IS_IOS ? 'Safari' : 'Chrome') + '에서 여세요' : IS_ANDROID ? '갤럭시 앱으로 설치하기' : '홈 화면에 추가하기') + '</h2>' + installSteps() +
      '<p class="hintrow end"><button type="button" class="linkbtn" data-act="hintclose">다시 보지 않기</button></p></section>';
  }
  var SIMPLE_IND = ['buffett', 'feargreed', 'netliq', 'hy', 'vix'];   /* 가치·심리·유동성·신용·변동성에서 하나씩 */
  function simpleCards(list) {
    var pick = SIMPLE_IND.map(function (id) { return list.filter(function (c) { return String(c.id) === id; })[0]; }).filter(Boolean);
    return pick.length >= 3 ? pick : list.slice(0, 5);
  }
  function simpleNote() {
    return SIMPLE ? '<p class="simplenote">심플 보기: 가장 중요한 다섯 가지만 보여 줍니다. <button type="button" class="linkbtn" data-act="mode" data-v="detail">자세히 보기로 바꾸기</button></p>' : '';
  }
  function syncMode() {
    document.body.classList.toggle('simple', SIMPLE);
    document.querySelectorAll('[data-mode]').forEach(function (b) { b.setAttribute('aria-pressed', String((b.dataset.mode === 'simple') === SIMPLE)); });
  }
  function setMode(v) {
    var s = v === 'simple';
    if (s === SIMPLE) return;
    SIMPLE = s;
    lsSet(LS_MODE, s ? 'simple' : 'detail');
    syncMode();
    if (!lock) route().then(function (done) { if (done) window.scrollTo(0, 0); });
  }

  /* ---------------- 초대 코드 (서버 없는 가벼운 잠금) ----------------
     access.json 에는 코드 원문이 아니라 섞은 값(PBKDF2)만 있다. 맞는 코드를 한 번 넣으면 이 기기에 저장해 다음부터 묻지 않는다.
     코드를 끄거나 기간이 지나면 다음에 열 때 잠긴다. 저장소가 공개라 결과 파일 자체는 막지 못한다(링크가 다시 퍼지는 것을 막는 용도). */
  var LS_CODE = 'gv_code', LS_PASS = 'gv_pass';
  var lock = null;        /* null = 열림. 잠겼으면 { why, n, exp, val } */
  var passInfo = null;    /* 확인된 코드 { code, n, exp } — 정보 탭 표시용 */
  var booted = false;
  function normCode(s) { return String(s == null ? '' : s).toUpperCase().replace(/[^A-Z0-9]/g, ''); }
  function todayStr() {
    var d = new Date();
    return d.getFullYear() + '-' + ('0' + (d.getMonth() + 1)).slice(-2) + '-' + ('0' + d.getDate()).slice(-2);
  }
  function readPass() {
    try { var p = JSON.parse(lsGet(LS_PASS) || 'null'); return isObj(p) && has(p.code) ? p : null; } catch (e) { return null; }
  }
  function passValid(p, code) { return !!p && !!code && p.code === code && !(has(p.exp) && todayStr() > String(p.exp)); }
  function fetchAccess() {
    return fetch('access.json', { cache: 'no-cache' }).then(function (r) {
      if (r.status === 404) return { st: 'none' };
      if (!r.ok) return { st: 'offline' };
      return r.json().then(function (a) {
        if (!isObj(a)) return { st: 'offline' };
        if (a.enabled === false || !Array.isArray(a.codes)) return { st: 'none' };
        return { st: 'ok', acc: a };
      }, function () { return { st: 'offline' }; });
    }, function () { return { st: 'offline' }; });
  }
  async function codeHash(code, acc) {
    var k = isObj(acc.kdf) ? acc.kdf : {};
    var hex = String(k.salt || '');
    var salt = new Uint8Array(hex.length >> 1);
    for (var i = 0; i < salt.length; i++) salt[i] = parseInt(hex.substr(i * 2, 2), 16);
    var key = await crypto.subtle.importKey('raw', new TextEncoder().encode(code), 'PBKDF2', false, ['deriveBits']);
    var bits = await crypto.subtle.deriveBits({ name: 'PBKDF2', hash: 'SHA-256', salt: salt, iterations: +k.iter || 100000 }, key, 256);
    return Array.prototype.map.call(new Uint8Array(bits), function (b) { return ('0' + b.toString(16)).slice(-2); }).join('');
  }
  async function verify(code) {
    var a = await fetchAccess();
    if (a.st === 'none') return { ok: true, open: true };
    if (a.st === 'offline') {
      var p = readPass();
      if (passValid(p, code)) return { ok: true, cached: true, n: p.n, exp: has(p.exp) ? p.exp : null };
      return { ok: false, why: code ? 'offline' : 'need' };
    }
    if (!code) return { ok: false, why: 'need' };
    if (!(window.crypto && crypto.subtle && window.TextEncoder)) return { ok: false, why: 'nocrypto' };
    var h;
    try { h = await codeHash(code, a.acc); } catch (e) { return { ok: false, why: 'nocrypto' }; }
    var hit = a.acc.codes.filter(function (c) { return isObj(c) && c.h === h; })[0];
    if (!hit) return { ok: false, why: 'bad' };
    if (hit.on === false) return { ok: false, why: 'off', n: hit.n };
    if (has(hit.exp) && todayStr() > String(hit.exp)) return { ok: false, why: 'expired', n: hit.n, exp: String(hit.exp) };
    return { ok: true, n: hit.n, exp: has(hit.exp) ? String(hit.exp) : null };
  }
  function startApp() {
    booted = true;
    document.body.classList.remove('locked');
    return route().then(afterRoute);
  }
  function applyVerify(res, code, val) {
    if (res.ok) {
      if (res.open) passInfo = null;
      else {
        passInfo = { code: code, n: res.n, exp: res.exp || null };
        if (!res.cached) { lsSet(LS_CODE, code); lsSet(LS_PASS, JSON.stringify(passInfo)); }
      }
      if (lock || !booted) { lock = null; startApp(); }
      return;
    }
    if (res.why === 'bad' || res.why === 'off' || res.why === 'expired') lsSet(LS_PASS, '');
    passInfo = null;
    lock = { why: res.why, n: res.n, exp: res.exp, val: val || '' };
    booted = true;
    document.body.classList.add('locked');
    route();
  }
  function recheck() {
    var code = normCode(lsGet(LS_CODE));
    return verify(code).then(function (res) { applyVerify(res, code, ''); });
  }
  function boot() {
    syncMode();
    var m = /^#c=([^&]*)/i.exec(location.hash), link = '';
    if (m) {
      try { link = normCode(decodeURIComponent(m[1])); } catch (e) { link = normCode(m[1]); }
      try { history.replaceState(null, '', location.pathname + location.search + '#/'); } catch (e) { location.hash = '#/'; }
    }
    var code = link || normCode(lsGet(LS_CODE));
    var p = readPass();
    if (!link && passValid(p, code)) { passInfo = p; startApp(); }   /* 이미 확인된 기기: 바로 열고 뒤에서 다시 확인 */
    return verify(code).then(function (res) { applyVerify(res, code, ''); });
  }
  function lockView() {
    var L = lock || {};
    var num = has(L.n) ? fmt(L.n) + '번 ' : '';
    var msg = {
      bad: '코드가 맞지 않습니다. 글자와 숫자를 다시 확인해 주세요.',
      off: num + '코드는 사용이 중지됐습니다. 코드를 준 사람에게 물어봐 주세요.',
      expired: num + '코드는 ' + (has(L.exp) ? esc(L.exp) + '까지였습니다.' : '기간이 끝났습니다.') + ' 코드를 준 사람에게 물어봐 주세요.',
      offline: '인터넷에 연결된 상태에서 한 번 확인해야 합니다. 연결한 뒤 다시 눌러 주세요.',
      nocrypto: '이 브라우저에서는 코드를 확인할 수 없습니다. 크롬이나 사파리 최신 버전으로 열어 주세요.',
      empty: '코드를 넣어 주세요.',
      wait: '확인하는 중…'
    }[L.why] || '';
    return '<section class="card lockcard"><div class="lockmio" aria-hidden="true"><div class="miobox" data-mio="lock" data-st="' + ({ bad: 'care', off: 'care', expired: 'care', wait: 'wash', offline: 'wash' }[L.why] || 'up') + '"></div></div>' +
      '<h1>초대 코드를 넣어 주세요</h1>' +
      '<p class="muted">초대받은 사람만 보는 화면입니다. 코드를 한 번 넣으면 이 기기에서는 다시 묻지 않습니다.</p>' +
      '<form id="lockform" autocomplete="off" novalidate><label class="sr" for="lockcode">초대 코드</label>' +
      '<input id="lockcode" name="code" type="text" inputmode="text" enterkeyhint="done" autocapitalize="characters" autocorrect="off" spellcheck="false" placeholder="예: 3-ABCD-EFGH" value="' + esc(L.val || '') + '">' +
      '<button type="submit" class="lockbtn"' + (L.why === 'wait' ? ' disabled' : '') + '>확인</button></form>' +
      '<p class="lockmsg' + (L.why === 'wait' ? ' wait' : '') + '" role="alert">' + msg + '</p>' +
      '<p class="muted small">대문자·소문자와 줄표(-)는 상관없습니다. 아이폰은 홈 화면에 추가한 앱에서 처음 한 번 코드를 다시 묻습니다.</p></section>' +
      '<footer class="foot"><p>' + DISCLAIMER + '</p></footer>';
  }
  /* 설정 한 칸(2026-12-10 단순화): 화면 보기 · 시장 알림 · 대단위급 가정 · 초대 코드 · 앱처럼 쓰기를 한곳에 */
  function settingsBlock(al, info, meta) {
    var code = passInfo
      ? (has(passInfo.n) ? fmt(passInfo.n) + '번 코드' : '확인됨') + ' · ' + (has(passInfo.exp) ? esc(passInfo.exp) + '까지' : '기간 없음')
      : '잠금 없음';
    var sel = currentPreset(info, meta);
    var body = '<p class="setlab">화면 보기</p>' +
      '<div class="seg" role="group" aria-label="화면 보기">' +
      '<button type="button" data-act="mode" data-v="simple" aria-pressed="' + SIMPLE + '">심플</button>' +
      '<button type="button" data-act="mode" data-v="detail" aria-pressed="' + !SIMPLE + '">자세히</button></div>' +
      '<p class="muted small">심플은 한 화면에 오늘의 결론과 핵심 다섯 가지만 보여 줍니다. 맨 위 단추로도 바꿀 수 있습니다.</p>' +
      '<p class="setlab" id="set-alert">시장 알림</p>' + alertSettings(al) +
      '<p class="setlab" id="set-preset">대단위급 가정</p>' +
      '<div class="seg wrap" role="group" aria-label="대단위급 가정">' + presetList(info).map(function (p) {
        return '<button type="button" data-act="preset" data-v="' + esc(p.id) + '" aria-pressed="' + (p.id === sel) + '">' + esc(p.name || p.id) + '</button>';
      }).join('') + '</div><p class="muted small">종목 화면의 대단위급 숫자에 쓰는 앞날 가정입니다(SOXL처럼 가정을 쓰는 종목만). 그 가정의 계산값이 없으면 기본값을 보여 줍니다.</p>' +
      kv([['초대 코드', code]]) +
      subFold('install', '앱처럼 쓰기 (홈 화면에 추가·갤럭시 앱)', STANDALONE ? '<p class="muted">' + (IN_APK ? '지금 설치한 앱으로 열려 있습니다.' : '지금 홈 화면 앱으로 열려 있습니다.') + '</p>' : '<div class="hintbody">' + installSteps() + '</div>');
    return section('설정', body, '', 'set');
  }

  function presetList(info) {
    var p = arr(info && info.presets).filter(function (x) { return isObj(x) && has(x.id); });
    if (!p.length) p = [{ id: 'neutral', name: '중립', 'default': true }];
    return p;
  }
  function currentPreset(info, meta) {
    var list = presetList(info);
    var saved = lsGet(LS_PRESET);
    if (saved && list.some(function (p) { return p.id === saved; })) return saved;
    var def = list.filter(function (p) { return p['default']; })[0];
    if (def) return def.id;
    if (meta && has(meta.preset)) return meta.preset;
    return list[0].id;
  }
  function presetName(info, id) {
    var p = presetList(info).filter(function (x) { return x.id === id; })[0];
    return p ? (p.name || p.id) : id;
  }
  function isDefaultPreset(info, id) {
    var p = presetList(info).filter(function (x) { return x.id === id; })[0];
    return !!(p && p['default']);
  }

  /* ---------------- 차트 공통 ---------------- */

  function logTicks(lo, hi) {
    var sets = [[1], [1, 3], [1, 2, 5], [1, 1.5, 2, 3, 5, 7]];
    var best = [];
    for (var s = 0; s < sets.length; s++) {
      var t = [];
      for (var k = Math.floor(Math.log10(lo)) - 1; k <= Math.ceil(Math.log10(hi)); k++) {
        for (var m = 0; m < sets[s].length; m++) {
          var v = +(sets[s][m] * Math.pow(10, k)).toPrecision(6);
          if (v >= lo && v <= hi) t.push(v);
        }
      }
      best = t;
      if (t.length >= 3) break;
    }
    while (best.length > 6) best = best.filter(function (_, i) { return i % 2 === 0; });
    return best;
  }
  function linTicks(lo, hi, n) {
    n = n || 4;
    var span = hi - lo || 1;
    var mag = Math.pow(10, Math.floor(Math.log10(span / n)));
    var steps = [1, 2, 2.5, 5, 10].map(function (m) { return m * mag; });
    var st = steps.filter(function (s) { return span / s <= n + 1; })[0] || steps[4];
    var out = [];
    for (var v = Math.ceil(lo / st) * st; v <= hi + st * 1e-6; v += st) out.push(+v.toPrecision(10));
    return out;
  }
  function tickLabel(v) {
    if (Math.abs(v) >= 1000) return v.toLocaleString('en-US', { maximumFractionDigits: 0 });
    return String(+v.toPrecision(4));
  }
  function spark(pts) {
    var p = arr(pts).filter(function (q) { return Array.isArray(q) && typeof q[1] === 'number' && isFinite(q[1]); });
    if (p.length < 2) return '';
    var w = 96, h = 28;
    var vs = p.map(function (q) { return q[1]; });
    var mn = Math.min.apply(null, vs), mx = Math.max.apply(null, vs), r = (mx - mn) || 1;
    var xy = p.map(function (q, i) {
      return [(i / (p.length - 1) * (w - 6) + 2), (h - 3 - (q[1] - mn) / r * (h - 6))];
    });
    var last = xy[xy.length - 1];
    return '<svg class="spark" viewBox="0 0 ' + w + ' ' + h + '" width="' + w + '" height="' + h + '" aria-hidden="true" focusable="false">' +
      '<polyline points="' + xy.map(function (a) { return a[0].toFixed(1) + ',' + a[1].toFixed(1); }).join(' ') + '"/>' +
      '<circle cx="' + last[0].toFixed(1) + '" cy="' + last[1].toFixed(1) + '" r="2.2"/></svg>';
  }

  /* ---------------- 손가락으로 움직이는 시계열 차트 ----------------
     누르기/누르고 있기: 십자선 + 값 상자, 누른 채 옆으로: 십자선 이동
     두 손가락 벌리기/모으기: 기간 확대/축소, 확대한 뒤 옆으로 밀기: 이동, 두 번 누르기: 원래대로
     세로로 밀면 화면이 그대로 스크롤된다(touch-action: pan-y). */
  var DAY = 864e5, YEAR = 365.25 * DAY;
  var PINCH_POW = 1.5;      /* 두 손가락 확대·축소 빠르기: 1이면 손가락과 똑같이, 클수록 빨리(긴 기간을 한 번에 오갈 수 있게) */
  var LS_PER = { price: 'gv_per_price', ind: 'gv_per_ind', out: 'gv_per_out', pos: 'gv_per_pos', multi: 'gv_per_multi2', co: 'gv_per_co2' };
  var PRICE_PERS = [['1m', '1M', 30.5 * DAY], ['3m', '3M', 91.5 * DAY], ['6m', '6M', 183 * DAY], ['1y', '1Y', YEAR],
    ['3y', '3Y', 3 * YEAR], ['5y', '5Y', 5 * YEAR], ['all', '전체', 0]];
  var IND_PERS = [['1y', '1년', YEAR], ['5y', '5년', 5 * YEAR], ['all', '전체', 0]];
  var OUT_PERS = [['1y', '1년', YEAR], ['5y', '5년', 5 * YEAR], ['10y', '10년', 10 * YEAR], ['all', '전체', 0]];
  var WEEK = ['일', '월', '화', '수', '목', '금', '토'];
  var ics = {};
  var icSeq = 0;

  function lb(P, t) {
    var lo = 0, hi = P.length;
    while (lo < hi) { var m = (lo + hi) >> 1; if (P[m][0] < t) lo = m + 1; else hi = m; }
    return lo;
  }
  /* [날짜, 값(, 저가, 고가)] → [시각, 값, 저가, 고가, 날짜 글자] (시간순, 같은 날짜는 하나만) */
  function tsPts(a, positive) {
    var out = [];
    arr(a).forEach(function (p) {
      if (!Array.isArray(p) || typeof p[1] !== 'number' || !isFinite(p[1]) || (positive && p[1] <= 0)) return;
      var t = T(p[0]);
      if (isNaN(t)) return;
      var lh = typeof p[2] === 'number' && typeof p[3] === 'number' && isFinite(p[2]) && isFinite(p[3]);
      out.push([t, p[1], lh ? p[2] : null, lh ? p[3] : null, String(p[0])]);
    });
    out.sort(function (x, y) { return x[0] - y[0]; });
    return out.filter(function (p, i) { return !i || p[0] !== out[i - 1][0]; });
  }
  function mkSrc(pts, daily) {
    if (pts.length < 2) return null;
    var st = [];
    for (var i = Math.max(1, pts.length - 60); i < pts.length; i++) st.push(pts[i][0] - pts[i - 1][0]);
    st.sort(function (x, y) { return x - y; });
    /* fine: 거의 매일 값이 있는 자료(날짜에 요일을 붙인다) */
    return { pts: pts, t0: pts[0][0], t1: pts[pts.length - 1][0], daily: !!daily, fine: st[st.length >> 1] <= 4 * DAY };
  }
  function decs(v) {
    var s = String(v), i = s.indexOf('.');
    return i < 0 || /e/i.test(s) ? 0 : Math.min(4, s.length - i - 1);
  }
  function pctTxt(a, b) {
    if (!(a > 0) || typeof b !== 'number') return null;
    var p = (b / a - 1) * 100;
    var r = +Math.abs(p).toFixed(Math.abs(p) >= 100 ? 0 : 1);     /* '−23.0%' → '−23%' (다른 화면 숫자와 같은 모양) */
    return { v: p, s: (r && p > 0 ? '+' : r && p < 0 ? '−' : '') + r + '%' };
  }
  function dateLabel(s, withDay) {
    var m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(s);
    if (!m || !withDay) return s;
    return s + ' (' + WEEK[new Date(Date.UTC(+m[1], +m[2] - 1, +m[3])).getUTCDay()] + ')';
  }
  /* 2026-12-15 점검: 1900년대가 '60.01.18'처럼 두 자리로 나와 2060년으로 읽혔다 → 2000년 전은 네 자리 */
  function shortDate(s, full) {
    var m = /^(\d{4})-(\d{2})(?:-(\d{2}))?/.exec(s || '');
    if (!m) return esc(s);
    return (full || +m[1] < 2000 ? m[1] : m[1].slice(2)) + '.' + m[2] + (m[3] ? '.' + m[3] : '');
  }
  function rangeTxt(a, b) {
    var full = /^1\d{3}-/.test(a || '') || /^1\d{3}-/.test(b || '');      /* 한쪽이라도 2000년 전이면 둘 다 네 자리 */
    return shortDate(a, full) + ' ~ ' + shortDate(b, full);
  }
  /* 화면 폭에 맞춘 시간 눈금 */
  function tTicks(a, b, maxN) {
    var out = [], span = b - a, y, d;
    maxN = Math.max(2, maxN);
    if (span > 2.5 * YEAR) {
      var ys = [1, 2, 5, 10, 20, 50].filter(function (s) { return span / YEAR / s <= maxN; })[0] || 50;
      for (y = Math.ceil(new Date(a).getUTCFullYear() / ys) * ys; Date.UTC(y, 0, 1) <= b; y += ys) {
        if (Date.UTC(y, 0, 1) >= a) out.push([Date.UTC(y, 0, 1), String(y)]);
      }
    } else if (span > 70 * DAY) {
      var ms = [1, 2, 3, 6, 12].filter(function (s) { return span / (30.44 * DAY) / s <= maxN; })[0] || 12;
      d = new Date(a);
      var m0 = d.getUTCFullYear() * 12 + d.getUTCMonth() + 1;
      var first = true;
      for (var mm = Math.ceil(m0 / ms) * ms; ; mm += ms) {
        var tt = Date.UTC(Math.floor(mm / 12), mm % 12, 1);
        if (tt > b) break;
        if (tt < a) continue;
        out.push([tt, (first || mm % 12 === 0) ? String(Math.floor(mm / 12)).slice(2) + '년 ' + (mm % 12 + 1) + '월' : (mm % 12 + 1) + '월']);
        first = false;
      }
    } else {
      var ds = [1, 2, 7, 14].filter(function (s) { return span / DAY / s <= maxN; })[0] || 14;
      for (var t = Math.ceil(a / DAY) * DAY; t <= b; t += DAY) {
        d = new Date(t);
        var ok = ds >= 7 ? d.getUTCDay() === 1 && (ds === 7 || Math.floor(t / (7 * DAY)) % 2 === 0) : Math.round(t / DAY) % ds === 0;
        if (!ok) continue;
        out.push([t, (d.getUTCMonth() + 1) + '/' + d.getUTCDate()]);
      }
    }
    return out;
  }

  /* o: {kind:'price'|'ind', srcs:[촘촘한 것부터], pers:[[코드,이름,길이]], def, unit, name, pivots, boxes} */
  function icCreate(o) {
    var srcs = o.multi ? o.multi.map(function (m) { return m.src; }) : arr(o.srcs).filter(Boolean);
    if (!srcs.length) return null;
    var e0 = Infinity, e1 = -Infinity;
    srcs.forEach(function (s) { if (s.t0 < e0) e0 = s.t0; if (s.t1 > e1) e1 = s.t1; });
    if (!(e1 > e0)) return null;
    var full = e1 - e0;
    var pers = [], fullP = null;
    o.pers.forEach(function (p) { if (p[2] && p[2] < full * 0.97) pers.push(p); else fullP = [p[0], p[1], 0]; });
    if (fullP) pers.push(fullP);
    var f = srcs[0].pts, steps = [];
    for (var i = Math.max(1, f.length - 120); i < f.length; i++) steps.push(f[i][0] - f[i - 1][0]);
    steps.sort(function (x, y) { return x - y; });
    var med = steps[steps.length >> 1] || DAY;
    var minSpan = Math.min(full, Math.max(o.kind === 'price' ? 14 * DAY : 10 * DAY, med * 6));
    var hasP = function (c) { return pers.some(function (p) { return p[0] === c; }); };
    var saved = lsGet(LS_PER[o.kind]);
    var per = hasP(saved) ? saved : (fullP && o.pers.some(function (p) { return p[0] === saved; }) ? fullP[0] : (hasP(o.def) ? o.def : pers[0][0]));
    var id = 'ic' + (++icSeq);
    var ic = { id: id, o: o, srcs: srcs, e0: e0, e1: e1, full: full, pers: pers, per: per, minSpan: minSpan, crossT: null, raf: 0, sel: null };
    ic.dom = icPerDom(ic, per);
    ics[id] = ic;
    var btns = pers.map(function (p) {
      return '<button type="button" data-act="icper" data-ic="' + id + '" data-v="' + p[0] + '" aria-pressed="' + (p[0] === per) + '">' + p[1] + '</button>';
    }).join('');
    var hint = '';
    if (!seen._ichint) {
      seen._ichint = true;
      hint = '<p class="ichint">누르면 그날 값 · 옆으로 밀면 앞뒤 날짜로 이동 · 꾹 누른 채 밀면 값이 따라감 · 두 손가락으로 벌리면 확대 · 두 번 누르면 원래대로</p>';
    }
    var leg = '';
    if (o.multi && o.multi.length > 1) {
      leg = '<div class="icleg" role="group" aria-label="크게 볼 선 고르기">' +
        '<button type="button" class="iclg" data-act="icser" data-ic="' + id + '" data-v="-1" aria-pressed="true">모두</button>' +
        o.multi.map(function (m, i) {
          return '<button type="button" class="iclg" data-act="icser" data-ic="' + id + '" data-v="' + i + '" aria-pressed="false"><i class="sw k' + m.slot + '"></i>' + esc(m.name) + '</button>';
        }).join('') + '</div>';
    }
    return '<div class="ic' + (o.kind === 'price' ? ' icprice' : '') + (o.multi ? ' icmulti' : '') + '" id="' + id + '">' +
      (pers.length > 1 ? '<div class="seg small per" role="group" aria-label="기간">' + btns + '</div>' : '') + leg +
      '<div class="icplot"><svg class="chart icsvg" role="img" aria-label="' + esc((o.name || '') + ' 추이 차트') + '"></svg>' +
      '<div class="ictip" aria-hidden="true" hidden></div></div>' +
      '<div class="icbar"><p class="icsum" aria-live="polite"></p>' +
      '<button type="button" class="icreset" data-act="icreset" data-ic="' + id + '" hidden>↺ 원래대로</button></div>' + hint + '</div>';
  }
  function icPerDom(ic, code) {
    var p = ic.pers.filter(function (x) { return x[0] === code; })[0];
    var span = p ? p[2] : 0;
    return span ? icClamp(ic, ic.e1 - span, ic.e1) : [ic.e0, ic.e1];
  }
  function icClamp(ic, a, b) {
    var span = Math.max(ic.minSpan, b - a);
    if (span >= ic.full) return [ic.e0, ic.e1];
    if (a < ic.e0) { a = ic.e0; b = a + span; }
    if (b > ic.e1) { b = ic.e1; a = b - span; }
    return [a, b];
  }
  function icSrc(ic, a, b) {
    var tol = (b - a) * 0.03 + 3 * DAY;
    for (var i = 0; i < ic.srcs.length; i++) if (ic.srcs[i].t0 <= a + tol) return ic.srcs[i];
    return ic.srcs[ic.srcs.length - 1];
  }
  function icIsDefault(ic) {
    var d = icPerDom(ic, ic.per);
    var tol = (d[1] - d[0]) * 0.005;
    return Math.abs(d[0] - ic.dom[0]) <= tol && Math.abs(d[1] - ic.dom[1]) <= tol;
  }
  function icSched(ic) {
    if (!ic.raf) ic.raf = requestAnimationFrame(function () { ic.raf = 0; icDraw(ic); });
  }
  function icSetDom(ic, a, b) {
    var d = icClamp(ic, a, b);
    if (d[0] === ic.dom[0] && d[1] === ic.dom[1]) return;
    ic.dom = d;
    icSched(ic);
  }
  function icSetPer(ic, code) {
    ic.per = code;
    lsSet(LS_PER[ic.o.kind], code);
    ic.dom = icPerDom(ic, code);
    ic.crossT = null;
    if (ic.root) {
      ic.root.querySelectorAll('[data-act="icper"]').forEach(function (x) { x.setAttribute('aria-pressed', String(x.dataset.v === code)); });
    }
    icSched(ic);
  }
  function icReset(ic) {
    ic.dom = icPerDom(ic, ic.per);
    ic.crossT = null;
    icSched(ic);
  }

  function icDraw(ic) {
    if (!ic.root || !ic.root.isConnected) return;
    if (ic.o.multi) { icDrawMulti(ic); return; }
    var o = ic.o, price = o.kind === 'price';
    var W = Math.round(ic.plot.clientWidth) || 340;
    var a = ic.dom[0], b = ic.dom[1];
    var src = icSrc(ic, a, b), P = src.pts;
    var i0 = lb(P, a), i1 = lb(P, b + 1);
    var inner = P.slice(i0, i1);
    var vis = P.slice(Math.max(0, i0 - 1), Math.min(P.length, i1 + 1));
    var ys = inner.length ? inner : vis;
    var v0 = Infinity, v1 = -Infinity;
    ys.forEach(function (p) { if (p[1] < v0) v0 = p[1]; if (p[1] > v1) v1 = p[1]; });
    var boxes = price ? arr(o.boxes) : [];
    var lo = v0, hi = v1;
    if (boxes.length) {
      var fac = b - a > 1.5 * YEAR ? 4 : 1.6;
      boxes.forEach(function (x) { lo = Math.min(lo, Math.max(x.p[0], v0 / fac)); hi = Math.max(hi, Math.min(x.p[1], v1 * fac)); });
    }
    var log = price && lo > 0 && hi / lo > 1.8;
    var yLo, yHi, ticks;
    if (log) {
      yLo = lo / 1.06; yHi = hi * 1.06;
      ticks = logTicks(yLo, yHi);
      if (ticks.length < 2) ticks = linTicks(yLo, yHi, 4);
    } else if (Array.isArray(o.yFix)) {
      /* 고정 세로축 (예: 위치 점수 1~10) */
      yLo = o.yFix[0]; yHi = o.yFix[1];
      ticks = arr(o.yTicks).length ? o.yTicks : linTicks(yLo, yHi, 4);
    } else {
      var pad = (hi - lo) * 0.1 || Math.abs(hi) * 0.05 || 1;
      yLo = lo - pad; yHi = hi + pad;
      if ((price || o.pos) && yLo < 0 && lo >= 0) yLo = 0;
      ticks = linTicks(yLo, yHi, 4);
    }
    var nTop = boxes.filter(function (x) { return x.type === 'top'; }).length, nBot = boxes.length - nTop;
    var TP = price ? 12 + 15 * nTop : 12, B = price ? 22 + 15 * nBot : 22;
    var PH = price ? 220 : 170;
    var H = TP + PH + B;
    var maxLab = 0;
    ticks.forEach(function (v) { maxLab = Math.max(maxLab, tickLabel(v).length); });
    var L = Math.max(30, Math.round(maxLab * 6.4 + 10)), plotR = W - 6;
    var fut = boxes.length ? 0.28 : 0;
    var xEnd = L + (plotR - L) * (1 - fut);
    var pw = xEnd - L;
    var x = function (t) { return L + (t - a) / (b - a) * pw; };
    var y = log
      ? function (v) { return TP + (Math.log(yHi) - Math.log(v)) / (Math.log(yHi) - Math.log(yLo)) * PH; }
      : function (v) { return TP + (yHi - v) / (yHi - yLo) * PH; };
    var cy = function (v) { return Math.max(TP, Math.min(TP + PH, y(v))); };
    ic.g = { L: L, xEnd: xEnd, TP: TP, PB: TP + PH, a: a, b: b, src: src, i0: i0, i1: i1, x: x, y: y, W: W, H: H, first: inner[0] || null, log: log };

    var g = '';
    ticks.forEach(function (v) {
      var yy = y(v);
      if (yy < TP - 1 || yy > TP + PH + 1) return;
      g += '<line class="grid" x1="' + L + '" x2="' + plotR + '" y1="' + yy.toFixed(1) + '" y2="' + yy.toFixed(1) + '"/>' +
        '<text class="tick" x="' + (L - 5) + '" y="' + yy.toFixed(1) + '" dy="0.32em" text-anchor="end">' + tickLabel(v) + '</text>';
    });
    if (!log && yLo < 0 && yHi > 0) g += '<line class="zero" x1="' + L + '" x2="' + xEnd.toFixed(1) + '" y1="' + y(0).toFixed(1) + '" y2="' + y(0).toFixed(1) + '"/>';
    tTicks(a, b, Math.floor(pw / 64)).forEach(function (tk) {
      var tx = x(tk[0]);
      if (tx < L + 12 || tx > xEnd - 12) return;
      g += '<text class="tick" x="' + tx.toFixed(1) + '" y="' + (TP + PH + 15) + '" text-anchor="middle">' + tk[1] + '</text>';
    });

    /* 선: 화면 픽셀당 최소·최대만 남겨 가볍게 */
    var pts = vis;
    if (vis.length > pw * 2) {
      pts = [];
      var col = -1, mn = null, mx = null;
      var flush = function () { if (mn) { if (mn[0] <= mx[0]) { pts.push(mn); if (mx !== mn) pts.push(mx); } else { pts.push(mx); pts.push(mn); } } };
      vis.forEach(function (p) {
        var c = Math.floor(x(p[0]));
        if (c !== col) { flush(); col = c; mn = mx = p; }
        else { if (p[1] < mn[1]) mn = p; if (p[1] > mx[1]) mx = p; }
      });
      flush();
    }
    var d = '';
    for (var k = 0; k < pts.length; k++) {
      if (o.step && k) d += 'L' + x(pts[k][0]).toFixed(1) + ' ' + y(pts[k - 1][1]).toFixed(1);
      d += (k ? 'L' : 'M') + x(pts[k][0]).toFixed(1) + ' ' + y(pts[k][1]).toFixed(1);
    }

    var mk = '';
    arr(o.pivots).forEach(function (p) {
      if (p.t < a || p.t > b) return;
      var px = x(p.t), py = y(p.price);
      var unc = p.confirmed === false ? ' unc' : '';
      if (p.frame === 'big') {
        mk += p.type === 'top'
          ? '<path class="pv pvbig' + unc + '" d="M' + px.toFixed(1) + ' ' + (py - 8).toFixed(1) + ' l8 8 l-8 8 l-8 -8 z"/>'
          : '<rect class="pv pvbig' + unc + '" x="' + (px - 7).toFixed(1) + '" y="' + (py - 7).toFixed(1) + '" width="14" height="14"/>';
      } else {
        mk += p.type === 'top'
          ? '<path class="pv pvq' + unc + '" d="M' + px.toFixed(1) + ' ' + (py - 13).toFixed(1) + ' l5 8 h-10 z"/>'
          : '<path class="pv pvq' + unc + '" d="M' + px.toFixed(1) + ' ' + (py + 13).toFixed(1) + ' l5 -8 h-10 z"/>';
      }
    });

    var futG = '';
    if (fut) {
      futG += '<rect class="futbg" x="' + xEnd.toFixed(1) + '" y="' + TP + '" width="' + (plotR - xEnd).toFixed(1) + '" height="' + PH + '"/>' +
        '<text class="tick" x="' + ((xEnd + plotR) / 2).toFixed(1) + '" y="' + (TP + PH + 15) + '" text-anchor="middle">앞으로</text>';
      var colW = (plotR - xEnd - 4) / boxes.length;
      var ti = 0, bi = 0, labels = '';
      boxes.forEach(function (bx0, i) {
        var y1 = cy(bx0.p[1]), y0 = cy(bx0.p[0]);
        var bx = xEnd + 4 + i * colW + 2, bw = Math.max(4, colW - 4);
        var isTop = bx0.type === 'top';
        futG += '<rect class="box ' + (bx0.frame === 'big' ? 'bbig' : 'bq') + '" x="' + bx.toFixed(1) + '" y="' + y1.toFixed(1) + '" width="' + bw.toFixed(1) + '" height="' + Math.max(2, y0 - y1).toFixed(1) + '" rx="2"/>';
        if (y0 - y1 > 18) {
          futG += '<text class="boxword" x="' + (bx + bw / 2).toFixed(1) + '" y="' + (isTop ? y1 + 13 : y0 - 5).toFixed(1) + '" text-anchor="middle">' +
            (bx0.frame === 'big' ? '대' : '') + (isTop ? '고점' : '바닥') + '</text>';
        }
        var ly = isTop ? 11 + 15 * (ti++) : TP + PH + 29 + 15 * (bi++);
        labels += '<line class="lead" x1="' + (bx + bw / 2).toFixed(1) + '" x2="' + (bx + bw / 2).toFixed(1) + '" y1="' + (isTop ? ly + 3 : ly - 11).toFixed(1) + '" y2="' + (isTop ? y1 : y0).toFixed(1) + '"/>' +
          '<text class="boxlabel" x="' + (plotR - 2) + '" y="' + ly.toFixed(1) + '" text-anchor="end">' + (bx0.frame === 'big' ? '대단위급 ' : '분기급 ') +
          (isTop ? '고점 범위' : bx0.newlow ? '새 저점 범위' : '바닥 범위') + (has(bx0.when) ? ' · ' + esc(bx0.when) : '') + '</text>';
      });
      futG += labels;
    }
    var now = '';
    var lastP = P[P.length - 1];
    if (lastP[0] >= a && lastP[0] <= b + DAY) {
      var lx = x(lastP[0]), lyy = y(lastP[1]);
      now = '<circle class="nowdot" cx="' + lx.toFixed(1) + '" cy="' + lyy.toFixed(1) + '" r="3.5"/>' +
        (price ? '<text class="nowlabel" x="' + (lx - 6).toFixed(1) + '" y="' + (lyy - 8).toFixed(1) + '" text-anchor="end">' + fmt(lastP[1]) + '</text>' : '');
    }
    var cid = ic.id + 'c';
    var svg = '<defs><clipPath id="' + cid + '"><rect x="' + L + '" y="' + (TP - 14) + '" width="' + (pw + 1) + '" height="' + (PH + 28) + '"/></clipPath></defs>' +
      g + futG + '<g clip-path="url(#' + cid + ')"><path class="ln s0" d="' + d + '"/>' + mk + now + '</g>' +
      '<line class="xh" x1="0" x2="0" y1="' + TP + '" y2="' + (TP + PH) + '" visibility="hidden"/>' +
      '<circle class="xhd" r="4" cx="0" cy="0" visibility="hidden"/>';
    ic.svg.setAttribute('viewBox', '0 0 ' + W + ' ' + H);
    ic.svg.setAttribute('width', W);
    ic.svg.setAttribute('height', H);
    ic.svg.innerHTML = svg;

    /* 아래 요약: 보이는 구간 처음→끝 */
    var s = '';
    if (inner.length >= 2) {
      var f0 = inner[0], f1 = inner[inner.length - 1];
      var mxv = -Infinity, mnv = Infinity;
      inner.forEach(function (p) { if (p[1] > mxv) mxv = p[1]; if (p[1] < mnv) mnv = p[1]; });
      s += '<span class="icrng">' + rangeTxt(f0[4], f1[4]) + '</span> ';
      if (price) {
        var pc = pctTxt(f0[1], f1[1]);
        if (pc) s += '처음보다 <b class="' + (pc.v > 0 ? 'up' : pc.v < 0 ? 'down' : '') + '">' + pc.s + '</b>';
        s += ' · 종가 최고 ' + fmt(mxv) + ' · 최저 ' + fmt(mnv) + (log ? ' · <span class="muted">로그축</span>' : '');
      } else {
        var dd = +(f1[1] - f0[1]).toFixed(Math.max(decs(f0[1]), decs(f1[1])));
        s += '처음보다 <b>' + (dd > 0 ? '▲ ' : dd < 0 ? '▼ ' : '') + fmt(Math.abs(dd)) + esc(chgUnit(o.unit)) + '</b>' +
          ' · 최고 ' + fmt(mxv) + ' · 최저 ' + fmt(mnv);
      }
    } else {
      s = '<span class="muted">이 구간에는 자료가 적습니다</span>';
    }
    ic.sum.innerHTML = s;
    if (ic.rst) ic.rst.hidden = icIsDefault(ic);
    icPlaceCross(ic);
  }

  function icShowAt(ic, px) {
    var G = ic.g;
    if (G && G.multi) { icShowAtMulti(ic, px); return; }
    if (!G || G.i1 <= G.i0) return;
    var t = G.a + (Math.max(G.L, Math.min(G.xEnd, px)) - G.L) / (G.xEnd - G.L) * (G.b - G.a);
    var P = G.src.pts;
    var i = Math.max(G.i0, Math.min(G.i1 - 1, lb(P, t)));
    if (i > G.i0 && Math.abs(P[i - 1][0] - t) < Math.abs(P[i][0] - t)) i--;
    ic.crossT = P[i][0];
    icPlaceCross(ic);
  }
  function icHideTip(ic) {
    ic.crossT = null;
    icPlaceCross(ic);
  }
  function icPlaceCross(ic) {
    var G = ic.g, svg = ic.svg;
    if (!G || !svg) return;
    if (G.multi) { icPlaceCrossMulti(ic); return; }
    var xh = svg.querySelector('.xh'), dot = svg.querySelector('.xhd');
    var P = G.src.pts, p = null;
    if (ic.crossT != null && G.i1 > G.i0) {
      var i = Math.max(G.i0, Math.min(G.i1 - 1, lb(P, ic.crossT)));
      if (i > G.i0 && Math.abs(P[i - 1][0] - ic.crossT) < Math.abs(P[i][0] - ic.crossT)) i--;
      if (Math.abs(P[i][0] - ic.crossT) <= Math.max(10 * DAY, (G.b - G.a) * 0.02)) p = P[i];
    }
    if (!p) {
      if (xh) xh.setAttribute('visibility', 'hidden');
      if (dot) dot.setAttribute('visibility', 'hidden');
      ic.tip.hidden = true;
      return;
    }
    var px = G.x(p[0]), py = G.y(p[1]);
    if (xh) { xh.setAttribute('x1', px.toFixed(1)); xh.setAttribute('x2', px.toFixed(1)); xh.setAttribute('visibility', 'visible'); }
    if (dot) { dot.setAttribute('cx', px.toFixed(1)); dot.setAttribute('cy', py.toFixed(1)); dot.setAttribute('visibility', 'visible'); }
    var o = ic.o, price = o.kind === 'price';
    var h = '<b>' + esc(dateLabel(p[4], G.src.fine)) + '</b>';
    h += '<span class="tv">' + (price ? (p[2] != null ? '종가 ' : '주간 종가 ') : '') + fmt(p[1]) + (o.unit ? '<small>' + esc(o.unit) + '</small>' : '') + '</span>';
    if (price && p[2] != null) h += '<span>저가 ' + fmt(p[2]) + ' · 고가 ' + fmt(p[3]) + '</span>';
    var f = G.first;
    if (f && f !== p && f[0] < p[0]) {
      if (price) {
        var pc = pctTxt(f[1], p[1]);
        if (pc) h += '<span class="muted">' + shortDate(f[4]) + '보다 ' + pc.s + '</span>';
      } else {
        var dd = +(p[1] - f[1]).toFixed(Math.max(decs(f[1]), decs(p[1])));
        h += '<span class="muted">' + shortDate(f[4]) + '보다 ' + (dd > 0 ? '▲ ' : dd < 0 ? '▼ ' : '') + fmt(Math.abs(dd)) + esc(chgUnit(o.unit)) + '</span>';
      }
    }
    var tip = ic.tip;
    tip.innerHTML = h;
    tip.hidden = false;
    var scale = (ic.svg.getBoundingClientRect().width || G.W) / G.W;
    var tw = tip.offsetWidth, th = tip.offsetHeight, cw = ic.plot.clientWidth;
    var left = Math.max(0, Math.min(cw - tw, px * scale - tw / 2));
    var top = py * scale < th + 18 ? (G.PB * scale - th - 2) : 0;
    tip.style.left = left + 'px';
    tip.style.top = Math.max(0, top) + 'px';
  }

  function icBind(ic) {
    var svg = ic.svg;
    var ptrs = {}, g = null, lastTap = null;
    function rel(e) {
      var r = svg.getBoundingClientRect();
      var k = ic.g ? ic.g.W / (r.width || ic.g.W) : 1;
      return { x: (e.clientX - r.left) * k, y: (e.clientY - r.top) * k };
    }
    function keys() { return Object.keys(ptrs); }
    function dist(p, q) { return Math.sqrt((p.x - q.x) * (p.x - q.x) + (p.y - q.y) * (p.y - q.y)); }
    function tAt(px) { var G = ic.g; return G.a + (px - G.L) / (G.xEnd - G.L) * (G.b - G.a); }
    function pannable() { return ic.dom[1] - ic.dom[0] < ic.full * 0.995; }
    function startPinch() {
      var k = keys(), p1 = ptrs[k[0]], p2 = ptrs[k[1]];
      if (g) clearTimeout(g.timer);
      g = { mode: 'pinch', d0: Math.max(30, dist(p1, p2)), tA: tAt((p1.x + p2.x) / 2), span0: ic.dom[1] - ic.dom[0] };
      icHideTip(ic);
    }
    svg.addEventListener('pointerdown', function (e) {
      if (!ic.g || (e.pointerType === 'mouse' && e.button !== 0)) return;
      /* 첫 손가락(새 동작)이면 지난 동작에서 떼는 신호를 못 받은 손가락을 지운다.
         남아 있으면 다음 한 손가락 밀기가 두 손가락 확대로 잘못 처리된다. */
      if (e.isPrimary) { if (g) clearTimeout(g.timer); ptrs = {}; g = null; }
      var p = rel(e);
      ptrs[e.pointerId] = p;
      /* 손가락이 차트 밖으로 나가도 떼는 신호가 이 차트로 오게 붙잡아 둔다 */
      try { svg.setPointerCapture(e.pointerId); } catch (er) { /* 무시 */ }
      if (keys().length >= 2) { startPinch(); return; }
      g = { mode: 'pending', x0: p.x, y0: p.y, dom0: ic.dom.slice(), touch: e.pointerType !== 'mouse' };
      var gg = g;
      g.timer = setTimeout(function () { if (g === gg && g.mode === 'pending') { g.mode = 'scrub'; icShowAt(ic, g.x0); } }, 280);
    });
    svg.addEventListener('pointermove', function (e) {
      if (!ptrs[e.pointerId]) {
        if (e.pointerType === 'mouse' && !g && ic.g) icShowAt(ic, rel(e).x);
        return;
      }
      var p = rel(e);
      ptrs[e.pointerId] = p;
      if (!g) return;
      if (g.mode === 'pinch') {
        var k = keys();
        if (k.length < 2) return;
        var p1 = ptrs[k[0]], p2 = ptrs[k[1]];
        var span = g.span0 * Math.pow(g.d0 / Math.max(30, dist(p1, p2)), PINCH_POW);
        span = Math.max(ic.minSpan, Math.min(ic.full, span));
        var G = ic.g, c = (p1.x + p2.x) / 2;
        var a = g.tA - (c - G.L) / (G.xEnd - G.L) * span;
        icSetDom(ic, a, a + span);
        return;
      }
      var dx = p.x - g.x0, dy = p.y - g.y0;
      if (g.mode === 'pending') {
        if (Math.abs(dx) < 8 && Math.abs(dy) < 8) return;
        clearTimeout(g.timer);
        if (g.touch && Math.abs(dy) > Math.abs(dx)) { g = null; return; }
        g.mode = pannable() ? 'pan' : 'scrub';
        if (g.mode === 'pan') icHideTip(ic);
      }
      if (g.mode === 'pan') {
        var G2 = ic.g, sp = g.dom0[1] - g.dom0[0];
        var sh = -dx / (G2.xEnd - G2.L) * sp;
        icSetDom(ic, g.dom0[0] + sh, g.dom0[1] + sh);
      } else if (g.mode === 'scrub') {
        icShowAt(ic, p.x);
      }
    });
    function end(e) {
      if (!ptrs[e.pointerId]) return;
      delete ptrs[e.pointerId];
      if (!g) return;
      var k = keys();
      if (g.mode === 'pinch') {
        if (k.length === 1) { var r = ptrs[k[0]]; g = { mode: 'pan', x0: r.x, y0: r.y, dom0: ic.dom.slice(), touch: true }; }
        else if (!k.length) g = null;
        return;
      }
      if (k.length) return;
      clearTimeout(g.timer);
      if (g.mode === 'pending' && e.type === 'pointerup') {
        var now = Date.now();
        if (lastTap && now - lastTap.t < 350 && Math.abs(lastTap.x - g.x0) < 40) {
          lastTap = null;
          icReset(ic);
        } else {
          lastTap = { t: now, x: g.x0 };
          icShowAt(ic, g.x0);
        }
      }
      g = null;
    }
    svg.addEventListener('pointerup', end);
    svg.addEventListener('pointercancel', end);
    svg.addEventListener('lostpointercapture', end);
    /* iOS: 두 손가락은 화면 확대 대신 차트 확대, 누른 채 끌 때는 화면이 움직이지 않게 */
    svg.addEventListener('touchstart', function (e) { if (e.touches.length > 1) e.preventDefault(); }, { passive: false });
    svg.addEventListener('touchmove', function (e) { if (e.touches.length > 1 || (g && g.mode !== 'pending')) e.preventDefault(); }, { passive: false });
    svg.addEventListener('contextmenu', function (e) { e.preventDefault(); });
    svg.addEventListener('wheel', function (e) {
      if (!ic.g) return;
      var horiz = Math.abs(e.deltaX) > Math.abs(e.deltaY);
      if (!e.ctrlKey && !horiz) return;
      e.preventDefault();
      var a = ic.dom[0], b = ic.dom[1];
      if (horiz && !e.ctrlKey) {
        var sh = e.deltaX / (ic.g.xEnd - ic.g.L) * (b - a);
        icSetDom(ic, a + sh, b + sh);
      } else {
        var span = Math.max(ic.minSpan, Math.min(ic.full, (b - a) * Math.exp(e.deltaY * 0.01)));
        var px = rel(e).x, tA = tAt(px);
        var na0 = tA - (px - ic.g.L) / (ic.g.xEnd - ic.g.L) * span;
        icSetDom(ic, na0, na0 + span);
      }
    }, { passive: false });
  }

  function mountIcs() {
    Object.keys(ics).forEach(function (id) {
      var ic = ics[id];
      if (ic.root && !ic.root.isConnected) { delete ics[id]; return; }
      if (ic.root) return;
      var root = document.getElementById(id);
      if (!root) return;
      ic.root = root;
      ic.plot = root.querySelector('.icplot');
      ic.svg = root.querySelector('svg');
      ic.tip = root.querySelector('.ictip');
      ic.sum = root.querySelector('.icsum');
      ic.rst = root.querySelector('.icreset');
      icBind(ic);
      icDraw(ic);
    });
  }

  /* ---------------- 여러 선을 함께 그리는 차트 (나라별 비교 등) ----------------
     색은 이름을 따라간다(순서가 바뀌어도 같은 나라는 같은 색). 8개를 넘으면 그리지 않는다(색을 돌려 쓰지 않음).
     범례의 이름을 누르면 그 선만 진하게, 나머지는 흐리게 남긴다(세로축은 그대로라 선이 움직이지 않는다). 다시 누르면 모두. */
  var SER_ORDER = ['미국', '유로존', '일본', '중국', '한국', '영국'];
  var MULTI_PERS = [['1y', '1년', YEAR], ['5y', '5년', 5 * YEAR], ['10y', '10년', 10 * YEAR], ['all', '전체', 0]];
  function serSlots(names) {
    var used = {}, nx = 0;
    var out = names.map(function (n) { var i = SER_ORDER.indexOf(n); if (i >= 0 && !used[i]) { used[i] = 1; return i; } return -1; });
    return out.map(function (s) { if (s >= 0) return s; while (used[nx]) nx++; used[nx] = 1; return nx; });
  }
  function multiChart(opt) {
    var list = arr(opt.series).map(function (s) {
      var src = mkSrc(tsPts(s.pts), false);
      return src ? { name: String(s.name), src: src, avg: typeof s.avg === 'number' && isFinite(s.avg) ? s.avg : null } : null;
    }).filter(Boolean);
    if (!list.length) return null;
    var extra = Math.max(0, list.length - 8);
    list = list.slice(0, 8);
    var slots = serSlots(list.map(function (m) { return m.name; }));
    list.forEach(function (m, i) { m.slot = slots[i]; });
    var ref = isObj(opt.ref) && typeof opt.ref.v === 'number' && isFinite(opt.ref.v) ? { v: opt.ref.v, label: String(opt.ref.label || fmt(opt.ref.v)) } : null;
    var h = icCreate({ kind: 'multi', multi: list, pers: MULTI_PERS, def: '10y', unit: opt.unit || '', name: opt.name || '', ref: ref });
    return h ? h + (extra ? '<p class="muted small">차트는 앞의 8개만 그립니다. 나머지는 위 표에서 볼 수 있습니다.</p>' : '') : null;
  }
  function nearIdx(P, t, i0, i1) {
    var i = Math.max(i0, Math.min(i1 - 1, lb(P, t)));
    if (i > i0 && Math.abs(P[i - 1][0] - t) < Math.abs(P[i][0] - t)) i--;
    return i;
  }
  function icDrawMulti(ic) {
    var o = ic.o, M = o.multi, sel = ic.sel;
    var W = Math.round(ic.plot.clientWidth) || 340;
    var a = ic.dom[0], b = ic.dom[1];
    var segs = M.map(function (m) {
      var P = m.src.pts, i0 = lb(P, a), i1 = lb(P, b + 1);
      return { P: P, i0: i0, i1: i1, vis: P.slice(Math.max(0, i0 - 1), Math.min(P.length, i1 + 1)) };
    });
    var lo = Infinity, hi = -Infinity;
    var span = function (only) {
      segs.forEach(function (s, i) {
        if (only != null && i !== only) return;
        (s.i1 > s.i0 ? s.P.slice(s.i0, s.i1) : s.vis).forEach(function (p) { if (p[1] < lo) lo = p[1]; if (p[1] > hi) hi = p[1]; });
      });
    };
    span(null);
    if (o.ref) { lo = Math.min(lo, o.ref.v); hi = Math.max(hi, o.ref.v); }
    if (sel != null && M[sel].avg != null) { lo = Math.min(lo, M[sel].avg); hi = Math.max(hi, M[sel].avg); }
    if (!(hi >= lo)) { lo = 0; hi = 1; }
    var pad = (hi - lo) * 0.1 || Math.abs(hi) * 0.05 || 1;
    var yLo = lo - pad, yHi = hi + pad;
    var ticks = linTicks(yLo, yHi, 4);
    var TP = 12, PH = 190, B = 22, H = TP + PH + B;
    var maxLab = 0;
    ticks.forEach(function (v) { maxLab = Math.max(maxLab, tickLabel(v).length); });
    var L = Math.max(30, Math.round(maxLab * 6.4 + 10)), xEnd = W - 10, pw = xEnd - L;
    var x = function (t) { return L + (t - a) / (b - a) * pw; };
    var y = function (v) { return TP + (yHi - v) / (yHi - yLo) * PH; };
    ic.g = { L: L, xEnd: xEnd, TP: TP, PB: TP + PH, a: a, b: b, x: x, y: y, W: W, H: H, multi: true, segs: segs };

    var g = '';
    ticks.forEach(function (v) {
      var yy = y(v);
      if (yy < TP - 1 || yy > TP + PH + 1) return;
      g += '<line class="grid" x1="' + L + '" x2="' + xEnd + '" y1="' + yy.toFixed(1) + '" y2="' + yy.toFixed(1) + '"/>' +
        '<text class="tick" x="' + (L - 5) + '" y="' + yy.toFixed(1) + '" dy="0.32em" text-anchor="end">' + tickLabel(v) + '</text>';
    });
    if (yLo < 0 && yHi > 0) g += '<line class="zero" x1="' + L + '" x2="' + xEnd + '" y1="' + y(0).toFixed(1) + '" y2="' + y(0).toFixed(1) + '"/>';
    tTicks(a, b, Math.floor(pw / 64)).forEach(function (tk) {
      var tx = x(tk[0]);
      if (tx < L + 12 || tx > xEnd - 12) return;
      g += '<text class="tick" x="' + tx.toFixed(1) + '" y="' + (TP + PH + 15) + '" text-anchor="middle">' + tk[1] + '</text>';
    });
    /* 기준선(예: 100)은 늘, 고른 선의 장기 평균은 그 선을 골랐을 때만 */
    var refs = '';
    var hline = function (v, cls, label, left) {
      var yy = y(v);
      if (yy < TP - 1 || yy > TP + PH + 1) return '';
      return '<line class="' + cls + '" x1="' + L + '" x2="' + xEnd + '" y1="' + yy.toFixed(1) + '" y2="' + yy.toFixed(1) + '"/>' +
        '<text class="reflab" x="' + (left ? L + 4 : xEnd - 3) + '" y="' + (yy < TP + 14 ? yy + 12 : yy - 4).toFixed(1) + '" text-anchor="' + (left ? 'start' : 'end') + '">' + esc(label) + '</text>';
    };
    if (o.ref) refs += hline(o.ref.v, 'refl', o.ref.label, false);
    if (sel != null && M[sel].avg != null) refs += hline(M[sel].avg, 'avgl k' + M[sel].slot, M[sel].name + ' 평균 ' + fmt(M[sel].avg), true);
    var path = function (i) {
      var d = '';
      segs[i].vis.forEach(function (p, k) { d += (k ? 'L' : 'M') + x(p[0]).toFixed(1) + ' ' + y(p[1]).toFixed(1); });
      return '<path class="ln mk k' + M[i].slot + (sel == null ? '' : i === sel ? ' on' : ' dim') + '" d="' + d + '"/>';
    };
    var lines = '', ends = '', dots = '';
    M.forEach(function (m, i) { if (i !== sel) lines += path(i); });
    if (sel != null) lines += path(sel);          /* 고른 선은 맨 위에 */
    M.forEach(function (m, i) {
      var s = segs[i];
      dots += '<circle class="mkd k' + m.slot + '" data-i="' + i + '" r="4" cx="0" cy="0" visibility="hidden"/>';
      if (s.i1 <= s.i0 || (sel != null && i !== sel)) return;
      var e = s.P[s.i1 - 1], ex = x(e[0]), ey = y(e[1]);
      ends += '<circle class="mke k' + m.slot + '" cx="' + ex.toFixed(1) + '" cy="' + ey.toFixed(1) + '" r="' + (i === sel ? 3.5 : 2.6) + '"/>';
      if (i === sel) {
        ends += '<text class="nowlabel" x="' + (ex - 6).toFixed(1) + '" y="' + (ey < TP + 22 ? ey + 16 : ey - 8).toFixed(1) + '" text-anchor="end">' +
          esc(m.name) + ' ' + fmt(e[1]) + esc(o.unit || '') + '</text>';
      }
    });
    var cid = ic.id + 'c';
    ic.svg.setAttribute('viewBox', '0 0 ' + W + ' ' + H);
    ic.svg.setAttribute('width', W);
    ic.svg.setAttribute('height', H);
    ic.svg.innerHTML = '<defs><clipPath id="' + cid + '"><rect x="' + L + '" y="' + (TP - 6) + '" width="' + (pw + 6) + '" height="' + (PH + 12) + '"/></clipPath></defs>' +
      g + refs + '<g clip-path="url(#' + cid + ')">' + lines + ends + '</g>' +
      '<line class="xh" x1="0" x2="0" y1="' + TP + '" y2="' + (TP + PH) + '" visibility="hidden"/>' + dots;

    var s = '', t0 = Infinity, t1 = -Infinity, d0 = '', d1 = '';
    segs.forEach(function (sg, i) {
      if (sg.i1 <= sg.i0 || (sel != null && i !== sel)) return;
      var f = sg.P[sg.i0], l = sg.P[sg.i1 - 1];
      if (f[0] < t0) { t0 = f[0]; d0 = f[4]; }
      if (l[0] > t1) { t1 = l[0]; d1 = l[4]; }
    });
    if (d0) s += '<span class="icrng">' + rangeTxt(d0, d1) + '</span> ';
    if (sel != null && segs[sel].i1 - segs[sel].i0 >= 2) {
      var sg2 = segs[sel], f0 = sg2.P[sg2.i0], f1 = sg2.P[sg2.i1 - 1], mx = -Infinity, mn = Infinity;
      for (var k = sg2.i0; k < sg2.i1; k++) { mx = Math.max(mx, sg2.P[k][1]); mn = Math.min(mn, sg2.P[k][1]); }
      var dd = +(f1[1] - f0[1]).toFixed(Math.max(decs(f0[1]), decs(f1[1])));
      s += esc(M[sel].name) + ' · 처음보다 <b>' + (dd > 0 ? '▲ ' : dd < 0 ? '▼ ' : '') + fmt(Math.abs(dd)) + esc(chgUnit(o.unit)) + '</b> · 최고 ' + fmt(mx) + ' · 최저 ' + fmt(mn);
    } else if (sel != null) {
      s += '<span class="muted">이 구간에는 자료가 적습니다</span>';
    } else if (M.length > 1) {
      s += '<span class="muted">이름을 누르면 그 선만 진하게 보입니다</span>';
    }
    ic.sum.innerHTML = s;
    if (ic.rst) ic.rst.hidden = icIsDefault(ic);
    icPlaceCross(ic);
  }
  function icShowAtMulti(ic, px) {
    var G = ic.g;
    var t = G.a + (Math.max(G.L, Math.min(G.xEnd, px)) - G.L) / (G.xEnd - G.L) * (G.b - G.a);
    var best = null, bd = Infinity;
    G.segs.forEach(function (s, i) {
      if (s.i1 <= s.i0 || (ic.sel != null && i !== ic.sel)) return;
      var p = s.P[nearIdx(s.P, t, s.i0, s.i1)], d = Math.abs(p[0] - t);
      if (d < bd) { bd = d; best = p[0]; }
    });
    ic.crossT = best;
    icPlaceCross(ic);
  }
  function icPlaceCrossMulti(ic) {
    var G = ic.g, svg = ic.svg, o = ic.o, M = o.multi;
    var xh = svg.querySelector('.xh'), dots = svg.querySelectorAll('.mkd');
    var rows = [], lab = '';
    if (ic.crossT != null) {
      var tol = Math.max(45 * DAY, (G.b - G.a) * 0.02);
      G.segs.forEach(function (s, i) {
        if (s.i1 <= s.i0) return;
        var p = s.P[nearIdx(s.P, ic.crossT, s.i0, s.i1)];
        if (Math.abs(p[0] - ic.crossT) > tol) return;
        rows.push({ i: i, p: p });
        if (!lab || p[0] === ic.crossT) lab = p[4];
      });
    }
    dots.forEach(function (d) { d.setAttribute('visibility', 'hidden'); });
    if (!rows.length) {
      if (xh) xh.setAttribute('visibility', 'hidden');
      ic.tip.hidden = true;
      return;
    }
    var px = G.x(ic.crossT);
    if (xh) { xh.setAttribute('x1', px.toFixed(1)); xh.setAttribute('x2', px.toFixed(1)); xh.setAttribute('visibility', 'visible'); }
    var h = '<b>' + esc(dateLabel(lab, false)) + '</b>';
    rows.forEach(function (r) {
      var on = ic.sel === r.i, py = G.y(r.p[1]);
      var d = dots[r.i];
      if (d && (ic.sel == null || on) && py >= G.TP - 1 && py <= G.PB + 1) {
        d.setAttribute('cx', G.x(r.p[0]).toFixed(1)); d.setAttribute('cy', py.toFixed(1)); d.setAttribute('visibility', 'visible');
      }
      h += '<span class="tvr' + (on ? ' on' : ic.sel != null ? ' off' : '') + '"><i class="sw k' + M[r.i].slot + '"></i><span>' + esc(M[r.i].name) + '</span><b>' +
        fmt(r.p[1]) + esc(o.unit || '') + '</b></span>';
    });
    var tip = ic.tip;
    tip.innerHTML = h;
    tip.hidden = false;
    var scale = (svg.getBoundingClientRect().width || G.W) / G.W;
    var tw = tip.offsetWidth, cw = ic.plot.clientWidth, cx = px * scale;
    var left = cx > cw / 2 ? cx - tw - 12 : cx + 12;
    tip.style.left = Math.max(0, Math.min(cw - tw, left)) + 'px';
    tip.style.top = '0px';
  }

  /* 지표 하나(series = {1y, 5y, all}) → 차트 */
  function indChart(it) {
    var ser = isObj(it && it.series) ? it.series : null;
    if (!ser) return null;
    var keys = IND_PERS.map(function (p) { return p[0]; }).filter(function (k) { return tsPts(ser[k]).length >= 2; });
    if (!keys.length) return null;
    var srcs = keys.map(function (k) { return mkSrc(tsPts(ser[k]), false); });
    var pers = IND_PERS.filter(function (p) { return keys.indexOf(p[0]) >= 0; });
    return icCreate({ kind: 'ind', srcs: srcs, pers: pers, def: '1y', unit: it.unit || '', name: it.name || '' });
  }
  function sparkPts(it) {
    var s = isObj(it.series) ? it.series : {};
    if (arr(it.spark).length >= 2) return it.spark;
    return arr(s['1y']).length >= 2 ? s['1y'] : arr(s['5y']).length >= 2 ? s['5y'] : s.all;
  }

  /* ---------------- 공통 조각 ---------------- */
  function footer(meta) {
    var when = meta ? (meta.data_time_note || meta.asof) : null;
    return '<footer class="foot"><p>' + DISCLAIMER + '</p><p>자료 기준: ' + (has(when) ? esc(when) : '자료 없음') + '</p></footer>';
  }
  var APP_VER = '1.77';   /* 화면 버전: site/sw.js의 SHELL_CACHE 숫자(shell-v77)와 같이 올린다 */
  var FOLD_ALL = false;   /* 정보 탭: 모든 칸을 접힌 채로 보여 준다 (2026-12-08 Hee 요청) */
  function section(title, body, extraCls, id) {
    if (FOLD_ALL) return details(id || 'i-' + String(title).replace(/<[^>]*>/g, ''), title, body, false);
    return '<section class="card ' + (extraCls || '') + (SIMPLE_HIDE[title] ? ' x-detail' : '') + '"' + (id ? ' id="' + esc(id) + '"' : '') + '><h2>' + title + '</h2>' + body + '</section>';
  }
  /* 카드 안의 작은 접힘(자세한 숫자·근거). 큰 칸 제목처럼 보이지 않게 작고 흐린 글씨 */
  function subFold(key, title, body) {
    return '<details class="fold sub" data-k="' + esc(key) + '"><summary><span>' + title + '</span></summary><div class="fold-body">' + body + '</div></details>';
  }
  function details(key, title, body, open) {
    return '<details class="fold" data-k="' + esc(key) + '"' + (open ? ' open' : '') + '><summary><span>' + title + '</span></summary><div class="fold-body">' + body + '</div></details>';
  }
  /* ---------------- 시장 알림 (alerts.json) ----------------
     조건이 새로 켜질 때만 한 번 생기고(계산 쪽에서 중복 제거), 닫은 알림은 이 기기에서 다시 뜨지 않는다.
     같은 조건이 꺼졌다가 다시 켜지면 since 날짜가 바뀌어 새 알림으로 다시 뜬다. */
  var LS_ALERT = 'gv_alert', LS_ALERT_SEEN = 'gv_alert_seen';
  var ALERT_CLS = { move: 'hot', crash: 'hot', bot: 'bot', cheap: 'bot', top: 'top', dear: 'top' };
  var ALERT_ICON = { move: '⚡', crash: '⚠', bot: '▼', cheap: '▼', top: '▲', dear: '▲' };
  function alertOn() { return lsGet(LS_ALERT) !== 'off'; }
  function alertSeen() { try { return JSON.parse(lsGet(LS_ALERT_SEEN) || '[]') || []; } catch (e) { return []; } }
  function alertId(a) { return a.key + '@' + a.since; }
  /* 알림을 누르면 그 종목 화면의 해당 칸으로: 바닥·고점 징후는 확률 칸, 싼·비싼 구간은 가격 위치 칸 */
  var ALERT_SPOT = { bot: 'both', top: 'both', cheap: 'pos', dear: 'pos' };
  function alertHref(a) {
    var h = String(a.href || '#/');
    return /^#\/t\/[^@]+$/.test(h) && ALERT_SPOT[a.kind] ? h + '@' + ALERT_SPOT[a.kind] : h;
  }
  function alertBlock(al) {
    if (!alertOn() || !isObj(al)) return '';
    var seen = alertSeen();
    /* 조건이 오래 이어지면 카드가 계속 자리를 차지하지 않게, 생긴 지 7일이 지난 알림은 설정의 '최근 알림'에만 남긴다 */
    var base = Date.parse(al.asof);
    var list = arr(al.active).filter(function (a) {
      if (!isObj(a) || !has(a.key) || a.kind === 'late' || seen.indexOf(alertId(a)) >= 0) return false;      /* 'late'(자료 멈춤)는 폰 알림용. 화면에는 늦음 안내가 따로 뜬다 */
      var t = Date.parse(a.since);
      return !(isFinite(base) && isFinite(t) && base - t > 7 * 86400000);
    });
    if (!list.length) return '';
    /* 같은 종류가 여러 종목이면 카드 하나로 묶는다 (화면을 덮지 않게) */
    var names = {}, groups = [], byKind = {};
    arr(al.rules).forEach(function (r) { if (isObj(r)) names[r.id] = r.name; });
    list.forEach(function (a) {
      if (!byKind[a.kind]) { byKind[a.kind] = []; groups.push(byKind[a.kind]); }
      byKind[a.kind].push(a);
    });
    return '<section class="alerts" role="alert" aria-label="시장 알림">' + groups.map(function (g) {
      var a = g[0], many = g.length > 1;
      var title = many ? (names[a.kind] || a.title) + ': ' + g.map(function (x) { return String(x.key).split(':')[1]; }).join(' · ') : a.title;
      var text = g.map(function (x) { return '<span class="alertx">' + esc(x.text) + '</span>'; }).join('');
      /* 제목만 보이고 긴 설명은 접는다(화면 맨 위를 덮지 않게, 2026-12-08 중요도 정리) */
      return '<div class="alertc ' + (ALERT_CLS[a.kind] || 'hot') + '"><button type="button" class="alertgo" data-act="godetail" data-v="' + esc(alertHref(a)) + '">' +
        '<span class="alertt">' + (ALERT_ICON[a.kind] || '⚠') + ' ' + esc(title) + '</span></button>' +
        /* 날짜·안내 줄도 '내용 보기' 안으로(알림 카드 높이를 절반쯤으로, 2026-12-10 단순화) */
        '<details class="alertmore"><summary>내용 보기 · ' + esc(String(a.since).slice(5).replace('-', '/')) + '부터</summary>' + text +
        '<span class="alerts2 muted small">' + esc(a.since) + '부터 · 수리적 참고 자료이며 투자 조언이 아님</span></details>' +
        '<button type="button" class="alertclose" data-act="alertclose" data-v="' + esc(g.map(alertId).join('|')) + '" aria-label="이 알림 닫기">닫기 ✕</button></div>';
    }).join('') + '<p class="alertfoot"><button type="button" class="linkbtn" data-act="alert" data-v="off">시장 알림 끄기</button> <span class="muted small">· <a href="#/info@set">설정</a>에서 다시 켤 수 있습니다</span></p></section>';
  }
  var INFO_TK = null;
  /* 2026-12-10 점검: 외부 검토 2차 뒤 조건을 넘는 종목이 없으면 알림이 안 뜨는 까닭을 밝힌다 */
  function alertIdleNote() {
    var list = arr(INFO_TK && INFO_TK.tickers).filter(isObj);
    if (!list.length) return '';
    var noQ = !list.some(function (t) { return ownOk(t.check); }), noPos = !list.some(function (t) { return t.score_ok; });
    if (!noQ && !noPos) return '';
    return '<p class="muted small">지금은 ' + (noQ && noPos ? '바닥·고점 징후와 가격 위치 알림을 볼 수 있는 종목(검증 통과)이 없어 이 네 알림은' : noQ ? '바닥·고점 징후를 볼 수 있는 종목(자기 자료 검증 통과)이 없어 이 두 알림은' : '가격 위치 검증을 통과한 종목이 없어 가격 위치 알림은') + ' 뜨지 않습니다.</p>';
  }
  function alertSettings(al) {
    var on = alertOn();
    var h = '<div class="seg" role="group" aria-label="시장 알림">' +
      '<button type="button" data-act="alert" data-v="on" aria-pressed="' + on + '">켜기</button>' +
      '<button type="button" data-act="alert" data-v="off" aria-pressed="' + !on + '">끄기</button></div>' +
      '<p class="muted small">켜 두면 새 알림이 생길 때 홈 맨 위에 한 번 띄웁니다. 닫으면 이 기기에서는 다시 뜨지 않습니다. 평일 아침(미국 장 마감 뒤)에 계산하므로 장중 실시간 알림은 아닙니다.</p>';
    var rules = arr(al && al.rules).filter(isObj);
    var log = arr(al && al.log).filter(isObj).slice(0, 10);
    var more = (rules.length ? '<ul class="plain small">' + rules.map(function (r) { return '<li><b>' + esc(r.name) + '</b>: ' + esc(r.text) + '</li>'; }).join('') + '</ul>' + alertIdleNote() : '') +
      '<p class="setlab">최근 알림</p>' + (log.length ? '<ul class="plain small">' + log.map(function (a) { return '<li>' + esc(a.since) + ' · ' + esc(a.title) + '</li>'; }).join('') + '</ul>' : '<p class="muted small">아직 없습니다.</p>');
    h += subFold('alertrules', '알림 조건과 최근 알림', more);
    if (seenCount()) h += '<p><button type="button" class="linkbtn" data-act="alertreset">닫은 알림 다시 보기</button></p>';
    h += '<p class="setlab small">휴대폰 알림 (앱을 닫아 둬도 받기)</p>';
    if (NATIVE) {
      var perm = 'granted';
      try { perm = window.GridApp.notifyPermission(); } catch (e) { /* 예전 앱 */ }
      h += '<p class="muted small">이 앱이 몇 시간마다 확인해서, 새 알림이 생기면 휴대폰 알림(소리·팝업)으로 한 번 알려 드립니다. 위에서 끄기를 누르면 휴대폰 알림도 꺼집니다.</p>' +
        (on && perm === 'denied' ? '<p class="onewarn">⚠ 휴대폰에서 이 앱의 알림이 꺼져 있습니다. <button type="button" class="linkbtn" data-act="notifyset">알림 허용하러 가기</button></p>' : '');
    } else if (IN_APK) {
      h += '<p class="muted small">지금 깔린 앱은 예전 판이라 휴대폰 알림을 못 띄웁니다. 앱을 지우고 새 앱 파일을 받아 다시 깔면 됩니다(초대 코드는 다시 넣어야 합니다).</p><p><a class="btn" href="' + APK_URL + '">새 앱 파일 받기</a></p>';
    } else {
      h += '<p class="muted small">휴대폰 알림은 갤럭시용 CH바닥탐지 앱에서만 됩니다. 앱이 아닌 브라우저나 아이폰에서는 이 화면을 열 때 홈 맨 위 카드로만 보입니다.</p>' +
        (IS_IOS ? '' : '<p><a class="btn" href="' + APK_URL + '">갤럭시용 앱 파일 받기</a></p>');
    }
    return h;
    function seenCount() { return alertSeen().length; }
  }
  var COLKO = { period: '기간', note: '설명', item: '항목', value: '현재 값', preset_value: '프리셋 값' };
  function table(cols, rows, opt) {
    opt = opt || {};
    rows = arr(rows).filter(isObj);
    if (!rows.length) return null;
    if (opt.extra) {
      var known = {};
      cols.forEach(function (c) { known[c.k] = 1; (c.also || []).forEach(function (a) { known[a] = 1; }); });
      (opt.skip || []).forEach(function (k) { known[k] = 1; });
      var extra = [];
      rows.forEach(function (r) {
        Object.keys(r).forEach(function (k) {
          if (!known[k] && extra.indexOf(k) < 0 && (typeof r[k] !== 'object' || r[k] === null)) extra.push(k);
        });
      });
      // 표 정의에 없는 키는 한글 이름 사전(COLKO)에 있는 것만 열로 붙이고, 나머지(내부 이름)는 숨긴다
      cols = cols.concat(extra.filter(function (k) { return COLKO.hasOwnProperty(k); }).map(function (k) { return { k: k, h: COLKO[k] }; }));
    }
    var th = cols.map(function (c) { return '<th scope="col" class="' + (c.cls || '') + '">' + c.h + '</th>'; }).join('');
    var tb = rows.map(function (r) {
      var rc = opt.rowCls ? opt.rowCls(r) : '';
      return '<tr' + (rc ? ' class="' + rc + '"' : '') + '>' + cols.map(function (c) {
        var v = c.f ? c.f(r[c.k], r) : fmt(r[c.k]);
        return '<td class="' + (c.cls || '') + '">' + v + '</td>';
      }).join('') + '</tr>';
    }).join('');
    return '<div class="tw"><table class="' + (opt.cls || '') + '"><thead><tr>' + th + '</tr></thead><tbody>' + tb + '</tbody></table></div>';
  }
  function kv(rows) {
    var items = rows.filter(function (r) { return r && has(r[1]); });
    if (!items.length) return null;
    return '<dl class="kv">' + items.map(function (r) { return '<div><dt>' + r[0] + '</dt><dd>' + r[1] + '</dd></div>'; }).join('') + '</dl>';
  }
  function dataTime(meta, tickers) {
    var w = meta && (meta.data_time_note || meta.asof);
    if (!has(w) && tickers) w = tickers.asof;
    return has(w) ? esc(w) : '자료 없음';
  }

  /* ---------------- 홈 ---------------- */
  function sortCards(cards) {
    var list = arr(cards).filter(isObj);
    if (list.some(function (c) { return typeof c.rank === 'number'; })) {
      list = list.map(function (c, i) { return [c, i]; }).sort(function (x, y) {
        var rx = typeof x[0].rank === 'number' ? x[0].rank : 1e9, ry = typeof y[0].rank === 'number' ? y[0].rank : 1e9;
        return rx - ry || x[1] - y[1];
      }).map(function (x) { return x[0]; });
    }
    return list;
  }
  function splitCore(cards) {
    var list = sortCards(cards);
    var core = list.filter(function (c) { return c.core === true; });
    if (!core.length && !list.some(function (c) { return 'core' in c; })) core = list.slice(0, 6);
    return { core: core, rest: list.filter(function (c) { return core.indexOf(c) < 0; }) };
  }
  function cardHref(c) { return '#/market' + (has(c.id) ? '/' + encodeURIComponent(c.id) : ''); }
  /* 같은 방향 눈금: 오른쪽일수록 시장에 우호적, 왼쪽일수록 부담 */
  var TONE = { '우호적': 'good', '부담': 'bad', '중립': 'mid' };
  function dirOk(c) { var r = isObj(c) && isObj(c.reading) ? c.reading : null; return !!r && r.basis === 'data' && typeof r.fav === 'number'; }
  function favBar(c, full) {
    var r = isObj(c) && isObj(c.reading) ? c.reading : null;
    if (!r) return '';
    /* 2026-12-22: 과거 자료로 확인된 방향(basis 'data')만 '우호·부담'이라 적는다. 전에는 흔한 해석(통념)도 같은 막대로 그리고 '통념' 딱지를 붙여,
       핵심 지표 6개 가운데 4개에 '믿기 어렵다'는 표시가 붙었다. 이제 그런 지표는 수준만 보이고, 흔한 해석은 자세히 보기의 '근거' 칸에 있다 */
    var hasFav = dirOk(c);
    if (!hasFav && !full) return '';
    var cls = hasFav ? (TONE[r.tone] || 'mid') : 'none';
    var lab = hasFav ? '<b class="favword ' + cls + '">' + esc(r.tone || '') + '</b>' : '';
    /* 방향이 없으면 빈 막대를 그리지 않는다(2026-12-09 단순하게) */
    var bar = hasFav ? '<span class="favtrack" aria-hidden="true"><i class="' + cls + '" style="left:' + Math.max(0, Math.min(100, r.fav)) + '%"></i></span>' : '';
    if (!full) return '<span class="fav' + (hasFav ? '' : ' nofav') + '" title="' + esc(r.note || '') + '">' + bar + lab + '</span>';
    /* 자료로 정한 방향이면, 지금 값이 과거 어느 구간(3분의 1)인지와 그 구간의 1년 뒤 평균을 한 줄로 이어 준다.
       통념·방향 없음은 이 줄 대신 왜 그런지(r.note)를 바로 보인다. 숫자가 '우호/부담' 글과 어긋나 보이지 않게(2026-12-09 Hee 질문). */
    var zs = arr(r.zones), p = c.pctile, now = '';
    if ((r.basis === 'data' || r.basis === 'data_short') && zs.length === 3 && typeof p === 'number') {
      var zi = p < 100 / 3 ? 0 : p > 200 / 3 ? 2 : 1, z = zs[zi];
      if (isObj(z) && typeof z.mean === 'number') now = '<p class="favnote">지금은 과거 기록의 ' + (p <= 50 ? '하위 ' + fmt(p) : '상위 ' + fmt(100 - p)) + '%로 <b>' + esc(z.label) + '</b>입니다. 과거 이 구간일 때 ' + esc(r.target || 'S&P500') + ' 1년 뒤 평균 <b>' + sgn(z.mean) + '%</b>' + (typeof r.all_mean === 'number' ? ' (전체 평균 ' + sgn(r.all_mean) + '%)' : '') + '.</p>';
    }
    if (!now) {          // 통념·방향 없음: 한 줄로 줄이고, 숫자가 든 긴 글은 접힌 '근거'에
      now = r.basis === 'none' || r.basis === 'convention' ? '높낮이와 1년 뒤 수익률 사이에 뚜렷한 관계가 없던 지표라, 좋고 나쁨 없이 수준만 보여 줍니다.' : (has(r.note) ? esc(r.note) : '');
      now = now ? '<p class="favnote">' + now + '</p>' : '';
    }
    return '<div class="favfull">' + (hasFav ? '<div class="favends"><span>부담</span><span>시장에 우호적</span></div>' : '') +
      (hasFav ? '<div class="fav">' + bar + lab + '</div>' : '') + now + '</div>';
  }
  function marketMini(c) {
    if (!isObj(c)) return '';
    var u = chgUnit(c.unit);
    return '<a class="mcard" href="' + cardHref(c) + '" aria-label="' + esc((c.name || '') + ' ' + (has(c.value) ? c.value : '자료 없음') + (c.unit || '') + ' ' + bandWord(c)) + ' 추이 보기">' +
      '<span class="mname">' + esc(c.name || '–') + '</span>' +
      '<span class="mval">' + fmt(c.value) + '<small>' + esc(c.unit || '') + '</small></span>' +
      '<span class="mrow">' + (isObj(c.reading) ? '<span class="lvl">수준 <b>' + esc(bandWord(c)) + '</b></span>' : band(c)) + spark(sparkPts(c)) + '</span>' +
      favBar(c) +
      (typeof c.chg_1m === 'number' ? '<span class="msub">1개월 ' + chgN(c.chg_1m, u) + '</span>' : '') +
      (isLate(c) ? '<span class="mstale">' + esc(c.stale_days) + '거래일 전 값</span>' : '') +
      '</a>';
  }
  function marketRow(c) {
    if (!isObj(c)) return '';
    return '<a class="mrowlink" href="' + cardHref(c) + '"><span class="mrn">' + esc(c.name || '–') + '</span>' + spark(sparkPts(c)) +
      '<span class="mrv">' + fmt(c.value) + '<small>' + esc(c.unit || '') + '</small></span>' +
      '<span class="mrb">' + (dirOk(c) ? '<b class="favword ' + (TONE[c.reading.tone] || 'mid') + '">' + esc(c.reading.tone) + '</b>' : esc(bandWord(c))) + '</span></a>';
  }
  /* 2026-12-09: '좋음' = 자기 자료로 구별력 검증 통과(늘 과거 평균만 말하는 것보다 나음). 빌림·미통과·없음은 흐리게(docs/bottom_skill_plan.md) */
  var CHECK = { '좋음': ['과거 확률 검증 통과', 'good'], '겨우 통과': ['과거 확률 검증 겨우 통과', 'mid'], '빌림': ['과거 확률 검증 빌려 씀', 'muted'], '미통과': ['과거 확률 검증 미통과', 'warn'], '참고만': ['바닥 확률 없음 · 시험 미통과', 'muted'], '보통': ['과거 확률 검증 보통', 'mid'], '주의': ['과거 확률 검증 주의', 'warn'], 'none': ['과거 확률 검증 없음', 'muted'], 'pending': ['과거 확률 검증 준비 중', 'muted'] };
  /* 자기 자료로 과거 확률 검증 통과(겨우 통과 포함). 2026-12-10: 목록 값도 화면 등급과 같은 말('겨우 통과')로 맞춤 */
  function ownOk(c) { return c === '좋음' || c === '겨우 통과'; }
  function checkBadge(v, weak) {
    if (!has(v)) return '';
    var c = v === '좋음' && weak ? ['과거 확률 검증 겨우 통과', 'mid'] : (CHECK[v] || ['검증 ' + v, 'muted']);
    return badge(c[0], c[1]);
  }
  /* 분기급 확률: 하락 파동이면 '바닥이 이미 형성됐을 확률', 상승 파동이면 '고점이 이미 형성됐을 확률' */
  function qProb(t) {
    if (!isObj(t)) return null;
    if (typeof t.p_bottom_q === 'number') return { v: t.p_bottom_q, kind: 'bot', word: t.q_forced === true ? '조정 저점' : '바닥 형성' };   /* 분기급 하락이 확정되지 않은 조정은 '바닥'이라 부르지 않는다 */
    if (typeof t.p_top_q === 'number') return { v: t.p_top_q, kind: 'top', word: '고점 형성' };
    return null;
  }
  /* 막대가 확률을 이미 보여 주므로, 줄 글에서 같은 확률 문구는 뺀다 */
  function qLineText(line, p) {
    var s = String(line).replace(/^분기급\s*/, '');
    if (p) s = s.replace(/,?\s*(바닥|고점 형성) 확률\s*\d+%\s*$/, '');
    return s || '–';
  }
  function tmeter(p) {
    if (!p) return '';
    var w = Math.max(0, Math.min(100, p.v));
    return '<span class="tmeter ' + p.kind + '"><span class="tmbar"><i style="width:' + w + '%"></i></span>' +
      '<span class="tmlab">' + esc(p.word) + ' <b>' + fmt(p.v) + '%</b></span></span>';
  }
  function tickerBtn(t) {
    if (!isObj(t) || !has(t.ticker)) return '';
    var l = isObj(t.lines) ? t.lines : {};
    /* 2026-12-22: 대부분 통과라 '통과'는 적지 않고 예외만 적는다. 검증 안 된 가격 위치 점수는 종목 화면에서만 보인다 */
    var badges = ((ownOk(t.check) && !t.check_weak) || nearLow(t) ? '' : checkBadge(t.check, t.check_weak)) + (t.score_ok ? posPill(t.score, t.score_ok, false, t.score_hit) : '') + (t.synth ? badge('합성 이력', 'warn') : '') + (has(t.short_years) ? badge('자료 ' + fmt(t.short_years) + '년뿐', 'warn') : '') + (t.held === true ? badge(mdKo(t.asof) + ' 값', 'warn') : '');
    return '<a class="tbtn" href="#/t/' + encodeURIComponent(t.ticker) + '">' +
      '<span class="trow"><span class="tid"><b>' + esc(t.ticker) + '</b><span class="tname">' + esc(t.name || '') + '</span></span>' +
      '<span class="tpx"><b>' + fmt(t.price) + '</b>' + chg(t.chg_1d, '%') + '</span></span>' +
      tmeter(qProb(t)) +
      '<span class="tline"><i>분기급</i><span>' + (has(l.quarterly) ? esc(qLineText(l.quarterly, qProb(t))) : '자료 없음') + '</span></span>' +
      '<span class="tline"><i>대단위급</i><span>' + (has(l.big) ? esc(String(l.big).replace(/^대단위급\s*/, '')) : '계산 준비 중') + '</span></span>' +
      (badges ? '<span class="tbadges">' + badges + '</span>' : '') +
      '</a>';
  }
  /* 마지막 계산 뒤 지난 시간. 평일마다 계산하므로 주말을 넘겨도 약 3일. 100시간을 넘으면 멈춘 것으로 본다.
     계산이 멈추면 자료 파일도 그대로라서, 멈췄는지는 화면에서 지금 시각과 비교해 판단한다. */
  /* 홈에 띄울 경고. '발행 전 검사에 걸려 이전 결과를 둔다'(check)는 화면 숫자가 아직 최신 거래일 것이면 달라지는 것이 없어 띄우지 않고,
     새 거래일 자료가 12시간 넘게 막혀 있을 때만 띄운다(12-10에 네 번 떴는데 모두 몇 시간 안에 저절로 풀렸음). 정보 탭의 출처 상태에는 늘 적는다. */
  function homeWarns(meta) {
    var due = Date.parse(meta && meta.next_due);
    return arr(meta && meta.warnings).filter(function (w) {
      return isObj(w) && has(w.text) && w.level !== 'info' && !(w.check && isFinite(due) && Date.now() - due < 12 * 3600000);
    });
  }
  function keyDataWarning(meta) {
    if (!meta) return '최신 자료 상태를 확인하지 못했습니다.';
    return homeWarns(meta).filter(function (w) { return w.check || w.kind === 'close_health' || w.kind === 'held' || w.kind === 'macro'; }).map(function (w) { return w.text; }).join(' ');
  }

  /* 늦었으면 { text: 화면 문장, say: 읽어 주기 문장 }, 아니면 null.
     2026-12-22: 예전에는 마지막 계산 뒤 100시간이 지나야 알렸다. 그래서 평일 계산이 멈춰도 나흘 동안 몰랐고, 휴장일이 낀 연휴에는 멀쩡한데도 뜰 수 있었다.
     이제 계산이 '거래일 하나를 통째로 놓친 때'(meta.late_after, 공식 휴장일·일찍 마감 반영)를 함께 적고, 그때가 지나도 그대로면 알린다.
     몇 시간 늦는 것은 하루 아홉 번 예약된 다시 받기가 스스로 고치므로 알리지 않는다(화면 위 '자료 기준' 날짜로 알 수 있음). */
  function lateNote(meta) {
    if (!isObj(meta)) return null;
    var now = Date.now(), due = Date.parse(meta.next_due), late = Date.parse(meta.late_after), forced = isObj(meta.stale) && meta.stale.is_stale;
    if (!forced && isFinite(due) && isFinite(late)) {
      if (now <= late) return null;
      var d = String(meta.next_due).slice(5, 10).split('-');
      var t = Number(d[0]) + '월 ' + Number(d[1]) + '일 미국 장 마감 자료부터 ' + Math.max(2, Math.ceil((now - due) / 86400000)) + '일째 들어오지 않았습니다.';
      return { text: t, say: t };
    }
    var g = Date.parse(meta.generated_at), hrs = forced ? Number(meta.stale.hours) || 100 : isFinite(g) ? (now - g) / 3600000 : 0;
    if (hrs <= 100 && !forced) return null;
    var w = '자료가 ' + (hrs >= 48 ? Math.floor(hrs / 24) + '일째' : Math.round(hrs) + '시간째') + ' 갱신되지 않았습니다.';
    return { text: w, say: w };
  }

  /* ---------------- 지금 상황 한눈에 (2026-12-10 Hee 5번 목표: 여러 정보를 합친 상황별 통찰) ----------------
     과거 검증을 통과한 숫자만 모아 한 문장으로 잇는다. 각 숫자는 따로 검증됐지만 '합친 판단'은 검증하지 않았다는 것을 늘 밝힌다.
     쓰는 것: 시장 전망 중 예측 검증 good(급락·급등), 세계 위험 신호 중 통과+켜짐, 가격 위치 score_ok, 분기급 확률 check '좋음'.
     글귀 기준(검증 기준이 아니라 읽기 구간): 평소보다 2%p 이상 = 높음(outLevelText와 같음), 위치 3 이하 싼 쪽·8 이상 비싼 쪽(focusBlock과 같음),
     분기급 확률 70% 이상 높음·40% 미만 아직일 수 있음. */
  var SIT_HI = 70, SIT_LO = 40;
  function sitMarket(outlook, econ, market) {
    var good = outItems(outlook).filter(function (it) { return isObj(it.verdict) && it.verdict.key === 'good' && has(it.p) && has(it.base); });
    var crash = good.filter(function (it) { return it.id === 'crash'; })[0] || null;
    var surge = good.filter(function (it) { return it.id === 'surge'; })[0] || null;
    var grOn = grOnNow(isObj(econ) && econ.global_risk);
    var stOn = sentOnNow(isObj(market) && market.sentiment);       /* 검증 통과한 심리 쏠림 신호가 켜져 있을 때만(docs/sentiment_plan.md) */
    if (!crash && !surge && !grOn.length && !stOn.length) return null;
    var stUp = stOn.some(function (x) { return x.sig.side === 'lo'; }), stDn = stOn.some(function (x) { return x.sig.side === 'hi'; });
    var dn = (crash && outDiff(crash) >= 2) || grOn.length > 0 || stDn, up = (surge && outDiff(surge) >= 2) || stUp;
    var calm = crash && outDiff(crash) <= -2 && !grOn.length && !up;
    var facts = [];
    if (crash) facts.push({ t: '급락(1년 안 −20%) ' + fmt(crash.p) + '%', s: '평소 ' + fmt(crash.base) + '%', href: '#/outlook/crash' });
    if (surge) facts.push({ t: '급등(1년 안 +30%) ' + fmt(surge.p) + '%', s: '평소 ' + fmt(surge.base) + '%', href: '#/outlook/surge' });
    grOn.forEach(function (it) {
      facts.push({ t: String(it.name || it.id).replace(/\(.*$/, '').trim() + ' 신호 켜짐' + (grAge(it) ? ' · ' + grAge(it) : ''), s: has(it.rate_on) && has(it.base) ? '과거 켜졌을 때 1년 안 급락 ' + fmt(it.rate_on) + '%, 평소 ' + fmt(it.base) + '%' : '', href: '#/econ@gr' });
    });
    stOn.forEach(function (x) {
      facts.push({ t: sentSigTitle(x.it, x.sig) + ' 켜짐', s: has(x.sig.mean_on) && has(x.sig.mean_off) ? '과거 켜진 뒤 6개월 S&P500 평균 ' + sgn(x.sig.mean_on) + '%, 평소 ' + sgn(x.sig.mean_off) + '%' : '', href: '#/market@sent' });
    });
    var v = dn && up ? ['위·아래 모두 크게 움직일 가능성이 평소보다 높은 때', 'warn', '오를지 내릴지가 아니라, 흔들림이 커질 수 있다는 뜻입니다.']
      : dn ? ['큰 하락 위험이 평소보다 높은 때', 'warn', '떨어진다는 예언이 아니라, 평소보다 조심할 이유가 하나 더 있다는 뜻입니다.']
      : up ? ['큰 상승 가능성이 평소보다 높은 때', 'mid', '오른다는 약속이 아니라, 평소보다 조금 높은 확률입니다.']
      : calm ? ['큰 하락 위험이 평소보다 낮은 때', 'mid', '위험이 없다는 뜻은 아닙니다.']
      : ['큰 움직임 가능성은 평소와 비슷한 때', 'mid', ''];
    return { word: v[0], cls: v[1], note: v[2], facts: facts, dn: !!dn, up: !!up };
  }
  /* 한 종목: 검증된 가격 위치(길게 본 싸고 비쌈)와 자기 자료로 검증된 분기급 확률(몇 달 흐름)을 잇는다 */
  function sitTicker(t) {
    if (!isObj(t)) return null;
    var pos = t.score_ok && typeof t.score === 'number' ? (t.score <= 3 ? 'cheap' : t.score >= 8 ? 'dear' : 'mid') : null;
    var own = ownOk(t.check);
    var bp = own && typeof t.p_bottom_q === 'number' ? t.p_bottom_q : null;
    var tp = own && bp == null && typeof t.p_top_q === 'number' ? t.p_top_q : null;
    /* 2026-12-14: 고점에서 조금 내려온 조정(분기급 하락 미확정)의 저점은 '분기급 바닥'이 아니다 → 말을 달리하고, 한쪽 끝 신호로 세지 않는다 */
    var fz = t.q_forced === true, botw = fz ? '이번 조정의 저점' : '몇 달 흐름의 바닥';
    var parts = [], tone = 'mid', agree = null;
    var hit = typeof t.score_hit === 'number' ? ', 과거 적중 ' + fmt(t.score_hit) + '%' : '';
    if (pos) parts.push('가격 위치 ' + fmt(t.score) + '/10' + (pos === 'cheap' ? ' → 길게 보면 <b>싼 쪽</b>' : pos === 'dear' ? ' → 길게 보면 <b>비싼 쪽</b>' : ' → 중간') + '<small class="muted">' + hit + '</small>');
    var weak = t.check_weak ? '<small class="muted"> (검증 겨우 통과)</small>' : '';
    if (bp != null) parts.push((fz ? '이번 조정의 저점이 이미 났을 확률 ' : '분기급 바닥이 이미 났을 확률 ') + fmt(bp) + '%' + (bp >= SIT_HI ? ' → <b>높음</b>' : bp < SIT_LO ? ' → <b>아직일 수 있음</b>' : bp >= 60 ? ' → 반반보다 높은 편' : ' → 반반') + weak +
      (fz ? '<small class="muted"> (고점에서 내려온 조정 중 · 분기급 하락은 아직 아님)</small>' : ''));
    if (tp != null) parts.push('분기급 고점이 이미 났을 확률 ' + fmt(tp) + '%' + (tp >= SIT_HI ? ' → <b>높음</b>' : tp < SIT_LO ? ' → 아직 오르는 중일 수 있음' : tp >= 60 ? ' → 반반보다 높은 편' : ' → 반반') + weak);
    if (!parts.length) return { parts: [], read: noProbWord(t) === '상승 중' ? '오늘이 이번 상승의 최고가입니다. 고점이 났는지의 확률은 과거 시험을 하지 못해 여기 적지 않습니다.' :
      noProbWord(t) === '낮음' ? '깊이 내려와 새 저점 근처입니다. 과거 이런 위치에서 저점이 그대로 지켜진 경우는 적었습니다.' : '이 종목은 바닥 확률이 과거 시험을 통과하지 못해 적지 않습니다. 아래 가격 범위로 보세요(과거에 실제로 얼마나 들어왔는지 함께 적었습니다).', tone: 'none', agree: null, strong: false };
    var read = '';
    if (pos === 'cheap') {
      if (bp != null && bp >= SIT_HI) { read = '두 신호가 같은 쪽입니다: 싸고, ' + botw + '도 이미 났을 가능성이 높습니다.'; agree = true; tone = 'good'; }
      else if (bp != null && bp < SIT_LO) { read = '엇갈립니다: 길게 보면 싸지만, 몇 달 흐름으로는 아직 떨어지는 중일 수 있습니다. 싸다고 곧 오른다는 뜻은 아닙니다.'; agree = false; }
      else if (tp != null) { read = '길게 보면 싼 쪽이고, 지금은 몇 달 흐름의 상승 중입니다.'; }
      else read = '길게 보면 싼 쪽입니다.' + (bp == null ? ' 몇 달 흐름의 바닥 확률은 검증이 약해 넣지 않았습니다.' : ' ' + botw + (fz ? '이 났는지는 뚜렷하지 않습니다.' : '은 뚜렷하지 않습니다.'));
    } else if (pos === 'dear') {
      if (tp != null && tp >= SIT_HI) { read = '두 신호가 같은 쪽입니다: 비싸고, 몇 달 흐름의 고점도 이미 났을 가능성이 높습니다.'; agree = true; tone = 'warn'; }
      else if (bp != null && bp >= SIT_HI) { read = '엇갈립니다: 길게 보면 비싸지만, ' + botw + '은 이미 났을 가능성이 높습니다.'; agree = false; }
      else { read = '길게 보면 비싼 쪽입니다. 과거에 이런 구간은 1년 뒤 성적이 평소보다 낮은 편이었습니다.'; tone = 'warn'; }
    } else if (bp != null && bp >= SIT_HI) {
      read = botw + '이 이미 났을 가능성이 높습니다.' + (fz ? ' 고점에서 내려온 조정이 끝났을 수 있다는 뜻이고, 분기급 하락이 있었던 것은 아닙니다.' : '') + (pos === 'mid' ? ' 가격은 길게 보면 중간입니다(싸지도 비싸지도 않음).' :
        ' 바닥이 났다는 뜻이지 싸다는 뜻은 아닙니다.');
    } else if (bp != null && bp < SIT_LO && pos !== 'mid') {      /* 40% 미만은 '뚜렷하지 않음'이 아니라 깨진 쪽이 더 많았던 위치다(2026-12-22) */
      read = botw + '은 아직일 수 있습니다. 과거 같은 위치에서는 그 저점이 지켜진 때보다 깨진 때가 더 많았습니다.';
    } else if (tp != null && tp >= SIT_HI) {
      read = '몇 달 흐름의 고점이 이미 났을 가능성이 높습니다.' + (pos === 'mid' ? ' 가격은 길게 보면 중간입니다.' : '');
    } else {
      read = pos === 'mid' ? '가격은 길게 보면 중간이고, 몇 달 흐름도 한쪽으로 뚜렷하지 않습니다.' : '검증된 숫자가 한쪽으로 뚜렷하지 않습니다.';
    }
    var strong = pos === 'cheap' || pos === 'dear' || (bp != null && bp >= SIT_HI && !fz) || (tp != null && tp >= SIT_HI);
    return { parts: parts, read: read, tone: tone, agree: agree, strong: strong };
  }
  function sitHow() {
    return subFold('sit-how', '이 칸은 어떻게 만들었나',
      '<ul class="plain small sithow">' +
      '<li>미오: 자고 있으면 한쪽으로 뚜렷한 신호가 없는 것, 일어나 있으면 볼 종목이 있는 것, 털을 세우면 조심할 것이 있는 것, 딴청이면 판단할 숫자가 없는 것입니다. 이 칸과 같은 숫자와 기준으로 움직이고, 사거나 팔라는 뜻이 아닙니다.</li>' +
      '<li>과거 검증을 통과한 숫자만 씁니다: S&amp;P500 급락·급등 전망(예측 검증 ‘조금 나은 편’), 세계 위험 신호 가운데 통과한 것, 심리 쏠림 신호 가운데 통과한 것(업종 폭 극단), 가격 위치 ‘검증됨’, 자기 자료로 검증을 통과한 종목의 분기급 바닥·고점 확률.</li>' +
      '<li>넣지 않은 것: 경기침체·장기 호황 전망, ‘통념’ 지표, ‘참고만’ 점수, 빌려 쓴 검증, 대단위급 숫자.</li>' +
      '<li>읽는 구간: 평소보다 2%p 이상이면 ‘높음’. 가격 위치 3 이하는 싼 쪽, 8 이상은 비싼 쪽. 분기급 확률 ' + SIT_HI + '% 이상은 ‘높음’, ' + SIT_LO + '% 미만은 ‘아직일 수 있음’.</li>' +
      '<li>숫자 하나하나는 따로 검증했지만, <b>둘을 합친 판단이 과거에 더 잘 맞았는지는 검증하지 않았습니다.</b> 사고팔 신호가 아니라 읽기 도움입니다.</li></ul>');
  }
  function sitFacts(m) {
    return '<ul class="sitfacts">' + m.facts.map(function (f) {
      return '<li><a href="' + f.href + '">' + esc(f.t) + (f.s ? ' <span class="muted">(' + esc(f.s) + ')</span>' : '') + ' ›</a></li>';
    }).join('') + '</ul>';
  }
  /* ---------------- 미오 신호 (2026-12-25 Hee "특징이 있는 게 아니라 그냥 들어가기만 했네?") ----------------
     미오가 이 화면의 숫자에 반응한다. 뜻은 어디서나 같다: 자면 볼 것 없음 · 일어나 앉으면 볼 것 있음 · 털을 세우면 조심 · 딴청(세수)이면 판단할 숫자가 없음.
     새 판단을 만들지 않는다. 숫자와 문턱은 바로 아래 '지금 상황' 칸(sitTicker·sitMarket)과 같다. 움직임은 mio.js. */
  var LS_MIO = 'gv_mio';
  /* f = 굵게 보일 사실(숫자), p = 왜 그 자세인지. 사실이 먼저고 미오 말은 작게 */
  function mioTicker(t) {
    var s = sitTicker(t);
    if (!s) return null;
    if (t.held === true) return { st: 'wash', f: '판단하지 않습니다', p: '직전 값을 보여 주는 중이라 미오가 딴청을 부립니다.' };
    if (!s.parts.length) return { st: 'wash', f: '판단하지 않습니다', p: '검증된 숫자가 없는 종목이라 미오가 딴청을 부립니다.' };
    var own = ownOk(t.check), bp = own && typeof t.p_bottom_q === 'number' ? t.p_bottom_q : null, tp = own && bp == null && typeof t.p_top_q === 'number' ? t.p_top_q : null, fz = t.q_forced === true;
    var pb = bp != null ? (fz ? '조정의 저점이 이미 났을 확률\u00a0' : '바닥이 이미 났을 확률\u00a0') + fmt(bp) + '%' : '', pt = tp != null ? '고점이 이미 났을 확률\u00a0' + fmt(tp) + '%' : '';
    if (s.agree === false) return { st: 'care', f: '두 신호가 엇갈립니다', p: '그래서 미오가 털을 세웠습니다.' };
    if (tp != null && tp >= SIT_HI) return { st: 'care', f: pt, p: SIT_HI + '% 이상이라 미오가 털을 세웠습니다.' };
    if (s.tone === 'warn') return { st: 'care', f: '길게 보면 비싼 쪽입니다', p: '그래서 미오가 털을 세웠습니다.' };
    if (bp != null && bp < SIT_LO) return { st: 'care', f: pb, p: '아직 떨어지는 중일 수 있어 미오가 털을 세웠습니다.' };
    if (s.strong) return bp != null && bp >= SIT_HI ? { st: 'up', f: pb, p: SIT_HI + '% 이상이라 미오가 일어났습니다. ' + (t.synth ? '상장 전 기간은 대략치이고, ' : '') + '매수\u00a0신호는\u00a0아닙니다.', b: bp } : { st: 'up', f: '길게 보면 싼 쪽입니다', p: '그래서 미오가 일어났습니다. 매수\u00a0신호는\u00a0아닙니다.' };
    if (bp != null && bp >= SIT_HI) return { st: 'nap', f: pb, p: '크게 떨어진 것이 아니라서 미오는 자고 있습니다.' };
    return { st: 'nap', f: pb || pt || '한쪽으로 뚜렷하지 않습니다', p: fz || !(pb || pt) ? '뚜렷한 신호가 없어 미오는 자고 있습니다.' : pb ? SIT_HI + '% 이상이면 미오가 일어납니다.' : SIT_HI + '% 이상이면 미오가 털을 세웁니다.' };
  }
  /* 홈: 큰 하락 위험만 높을 때는 조심이 먼저, 그다음 한쪽 끝에 있는 종목. 어제와 달라졌으면 '새로'라고 말한다 */
  function mioHome(meta, tk, m) {
    var list = arr(tk && tk.tickers).filter(function (t) { return isObj(t) && has(t.ticker) && t.held !== true; });
    if (!list.length || !meta || lateNote(meta)) return { st: 'wash', key: '', f: !list.length || !meta ? '자료를 받지 못했습니다' : '새 자료가 늦어집니다', p: '그래서 미오가 딴청을 부립니다.' };
    var got = list.map(function (t) { return { t: t, s: sitTicker(t), v: mioTicker(t) }; }).filter(function (x) { return x.s && x.s.strong && x.v; });
    got.sort(function (a, b) { return (b.s.agree === true) - (a.s.agree === true) || (b.t.p_bottom_q || 0) - (a.t.p_bottom_q || 0); });
    var ups = got.filter(function (x) { return x.v.st === 'up'; }), bad = got.filter(function (x) { return x.v.st === 'care'; });
    var nm = function (l) { return l.slice(0, 2).map(function (x) { return x.t.ticker + (x.v.b != null ? (x.t.synth ? '\u00a0약' : '') + '\u00a0' + fmt(x.v.b) + '%' : ''); }).join(' · ') + (l.length > 2 ? ' 외 ' + (l.length - 2) + '개' : ''); };
    var to = function (x) { return '#/t/' + encodeURIComponent(x.t.ticker) + '@sitt'; };
    var keys = function (l) { return l.map(function (x) { return x.t.ticker; }).sort().join(); }, risk = m && m.facts.length ? m.facts[0].href : '', o;
    if (m && m.dn && !m.up) o = { st: 'care', key: 'dn', f: '큰 하락 위험이 평소보다 높습니다', p: '그래서 {미오}.' + (ups.length ? ' 바닥 쪽 종목: ' + nm(ups) : ''), href: risk };
    else if (ups.length) o = { st: 'up', key: 'up:' + keys(ups), f: nm(ups), p: ups.every(function (x) { return x.v.b != null; }) ? '바닥이 이미 났을 확률이 ' + SIT_HI + '%\u00a0이상이라 {미오}. 매수\u00a0신호는\u00a0아닙니다.' : '숫자가 싼 쪽이나 바닥 쪽에 있어 {미오}. 매수\u00a0신호는\u00a0아닙니다.', href: to(ups[0]) };
    else if (bad.length) o = { st: 'care', key: 'bad:' + keys(bad), f: nm(bad), p: '신호가 고점 쪽이거나 엇갈려 {미오}.', href: to(bad[0]) };
    else if (m && m.dn && m.up) o = { st: 'care', key: 'both', f: '시장이 크게 흔들릴 수 있는 때입니다', p: '그래서 {미오}.', href: risk };
    else o = { st: 'nap', key: 'nap', f: '뚜렷한 신호가 없습니다', p: '그래서 {미오}.' };
    /* 지난번과 견주기: 같은 자료 날짜 안에서는 처음 본 말이 유지된다 */
    var day = String((meta && meta.asof) || '').slice(0, 10), rec = null;
    try { rec = JSON.parse(lsGet(LS_MIO) || 'null'); } catch (e) { rec = null; }
    if (!isObj(rec) || typeof rec.k !== 'string') rec = { k: o.key, was: '', day: day };
    else if (rec.k !== o.key) rec = { k: o.key, was: rec.k, day: day };
    else if (rec.day !== day) rec = { k: o.key, was: o.key, day: day };
    rec.st = o.st; lsSet(LS_MIO, JSON.stringify(rec));
    var fresh = rec.was && rec.was !== rec.k;
    o.p = o.p.replace('{미오}', o.st === 'up' ? (fresh ? '미오가 새로 일어났습니다' : rec.was ? '미오가 계속 보고 있습니다' : '미오가 일어났습니다') : o.st === 'care' ? (fresh ? '미오가 새로 털을 세웠습니다' : '미오가 털을 세웠습니다') : fresh ? '미오가 다시 잠들었습니다' : '미오는 자고 있습니다');
    return o;
  }
  function mioBox(key, st) { return '<div class="miobox" data-mio="' + esc(key) + '" data-st="' + st + '" aria-hidden="true"></div>'; }
  /* head: 띠 안 맨 위에 둘 것(칸 제목, 종목 화면에서는 이름과 값). 말을 누르면 까닭이 있는 자리로 간다 */
  function mioBand(o, key, head, cls) {
    if (!o) return head;
    var say = '<b>' + esc(o.f) + (o.href || o.go ? ' ›' : '') + '</b><span class="miowhy">' + esc(o.p) + '</span>';
    return '<div class="mioband ' + o.st + (cls ? ' ' + cls : '') + '"><div class="miotext">' + head +
      (o.go ? '<button type="button" class="miosay" data-act="goto" data-v="' + esc(o.go) + '">' + say + '</button>' :
        o.href ? '<button type="button" class="miosay" data-act="godetail" data-v="' + esc(o.href) + '">' + say + '</button>' : '<p class="miosay">' + say + '</p>') +
      '</div>' + mioBox(key, o.st) + '</div>';
  }
  /* 화면을 그린 뒤 미오를 세운다. 처음 보는 화면에서는 자다가 반응하고, 다시 온 화면에서는 바로 그 자세로 있다 */
  var mioNow = null, mioSeen = {};
  function mountMio() {
    var b = app.querySelector('[data-mio]'), k = b && b.getAttribute('data-mio'), st = b && b.getAttribute('data-st');
    if (mioNow && (!b || mioNow.k !== k)) { mioNow.m.stop(); mioNow = null; }
    mioLight();
    if (!b || !window.Mio) return;
    if (mioNow) { b.parentNode.replaceChild(mioNow.box, b); mioNow.m.set(st); return; }
    try {
      mioNow = { k: k, box: b, m: new window.Mio(b, { base: 'mio/', state: st, from: k === 'lock' || mioSeen[k] === st ? null : 'nap', look: -0.8 }) };
      mioSeen[k] = st;
    } catch (e) { mioNow = null; if (window.console && console.warn) console.warn('mio', e); }
  }
  /* 머리글의 미오 얼굴은 홈 신호를 어느 화면에서나 보여 주는 표시등이다 */
  function mioLight() {
    var a = document.querySelector('.brand'), i = a && a.querySelector('.mioface'), st = '';
    if (!i) return;
    try { st = lock ? '' : (JSON.parse(lsGet(LS_MIO) || '{}') || {}).st || ''; } catch (e) { st = ''; }
    i.className = 'mioface ' + ({ up: 'up', care: 'care', nap: 'nap', wash: 'nap' }[st] || 'up');
    a.setAttribute('aria-label', 'CH바닥탐지 홈' + ({ up: ', 미오가 보고 있는 종목 있음', care: ', 미오가 조심하는 중', nap: ', 미오는 자는 중' }[st] || ''));
  }

  function situationBlock(tk, outlook, econ, market, meta) {
    var m = sitMarket(outlook, econ, market);
    var list = arr(tk && tk.tickers).filter(function (t) { return isObj(t) && has(t.ticker) && t.held !== true; });      /* 직전 값을 붙들어 둔 종목은 '지금 상황'에 넣지 않는다 */
    var rows = list.map(function (t) { return { t: t, s: sitTicker(t) }; }).filter(function (x) { return x.s && x.s.strong; });
    rows.sort(function (a, b) { return (b.s.agree === true) - (a.s.agree === true) || (a.t.score || 5) - (b.t.score || 5); });
    var nVal = list.filter(function (t) { return t.score_ok && typeof t.score === 'number'; }).length;
    if (!m && !rows.length) return '';
    var h = '<section class="card lead-sec sit" id="sit">' + mioBand(mioHome(meta, tk, m), 'home', '<h2 class="miokick">지금 상황 한눈에</h2>');
    if (m) h += '<p class="sitkick muted small">시장 전체(S&amp;P500)</p><p class="sitverd ' + m.cls + '">' + esc(m.word) + '</p>' + (m.note ? '<p class="small sitnote">' + esc(m.note) + '</p>' : '') + sitFacts(m);
    h += '<p class="sitkick muted small">종목 (검증된 숫자가 한쪽 끝에 있는 곳)</p>';
    if (rows.length) {
      h += '<ul class="sitrows">' + rows.map(function (x) {
        var chip = x.s.agree === true ? badge('같은 쪽', x.s.tone === 'warn' ? 'warn' : 'good') : x.s.agree === false ? badge('엇갈림', 'mid') : '';
        return '<li><a href="#/t/' + encodeURIComponent(x.t.ticker) + '@sitt"><p class="sithead"><b>' + esc(x.t.ticker) + '</b> <span class="muted">' + esc(x.t.name || '') + '</span> ' + chip + '</p>' +
          '<p class="small sitread">' + esc(x.s.read) + (x.t.synth ? ' <span class="muted">상장한 지 짧아 그 전 이력은 비슷한 ETF로 이어 붙였습니다.</span>' : '') + '</p></a></li>';
      }).join('') + '</ul>';
    } else {
      h += !list.length ? '<p class="small">종목 자료를 받지 못했습니다.</p>' : '<p class="small">검증된 숫자가 한쪽 끝에 있는 종목은 지금 없습니다' + (nVal ? ' (가격 위치 검증 통과 ' + nVal + '개 모두 중간)' : '') + '.</p>';
    }
    if (m && m.dn && rows.some(function (x) { return x.s.agree === false; })) {
      h += '<p class="small sitmix">시장 전체의 하락 위험이 평소보다 높은 때라, ‘싸지만 아직 떨어지는 중일 수 있음’인 종목은 더 내려갈 여지도 함께 보세요.</p>';
    }
    return h + sitHow() + '</section>';
  }
  /* 종목 화면 머리: 이 종목의 검증된 숫자를 한 칸에 */
  function sitTickerBlock(row, m) {
    var s = sitTicker(row);
    if (!s) return '';
    var h = '<section class="card sit sitt" id="sitt"><h2>이 종목 지금 상황 <small class="muted">검증된 숫자만</small></h2>';
    if (s.parts.length) h += '<ul class="plain small sitparts">' + s.parts.map(function (p) { return '<li>' + p + '</li>'; }).join('') + '</ul>';
    h += '<p class="sitread ' + (s.tone === 'none' ? 'muted' : '') + '">' + (s.agree === true ? badge('같은 쪽', s.tone === 'warn' ? 'warn' : 'good') + ' ' : s.agree === false ? badge('엇갈림', 'mid') + ' ' : '') + esc(s.read) + '</p>';
    if (m) h += '<p class="small sitmk"><span class="muted">시장 전체:</span> <a href="#/@sit">' + esc(m.word) + ' ›</a></p>';
    /* 검증된 숫자가 없는 종목에는 '어떻게 만들었나' 긴 설명을 붙이지 않는다(2026-12-10 점검: 25종목 모두 같은 긴 글이 되풀이됨) */
    return h + (s.parts.length ? sitHow() : '') + '</section>';
  }

  /* 맨 위 '지금 눈여겨볼 것': 분기급 확률이 높은 종목과 극단 구간 지표 */
  function focusBlock(tk, market, opt) {
    var list = arr(tk && tk.tickers).filter(function (t) { return isObj(t) && has(t.ticker) && t.held !== true && qProb(t); });
    var byKind = function (k) {
      /* 검증 '좋음'을 먼저, 그 안에서 확률 순(빌린 검증이 확률만 높다고 맨 위에 오지 않게: 화면 중요도 규칙, 2026-12-10 최종 점검) */
      return list.filter(function (t) { return qProb(t).kind === k; })
        .sort(function (a, b) { return ((ownOk(b.check)) - (ownOk(a.check))) || ((a.q_forced === true) - (b.q_forced === true)) || (qProb(b).v - qProb(a).v); }).slice(0, 3);
    };
    var row = function (t) {
      var p = qProb(t), w = Math.max(0, Math.min(100, p.v));
      return '<li' + (ownOk(t.check) ? '' : ' class="refonly"') + '><a href="#/t/' + encodeURIComponent(t.ticker) + '@both">' +
        '<span class="fnm"><b>' + esc(t.ticker) + '</b> <span class="muted">' + esc(t.name || '') + '</span>' + (p.kind === 'bot' && t.q_forced === true ? '<small class="fref">조정 중</small>' : '') + (ownOk(t.check) ? '' : '<small class="fref">' + (t.check === '빌림' ? '빌린 검증' : t.check === '미통과' ? '검증 미통과' : t.check === '참고만' ? '참고만' : '검증 없음') + '</small>') + '</span>' +
        '<span class="fbar ' + p.kind + '"><i style="width:' + w + '%"></i></span>' +
        '<b class="fpc">' + fmt(p.v) + '%</b></a></li>';
    };
    var h = '', bot = byKind('bot'), top = byKind('top');
    /* 2026-12-09(C): 가장 엄하게 검증된 가격 위치 점수(가짜 가격 시험 통과)의 낮은·높은 쪽을 먼저 */
    var all = arr(tk && tk.tickers).filter(function (t) { return isObj(t) && has(t.ticker) && t.held !== true && t.score_ok && typeof t.score === 'number'; });
    var posRow = function (t) {
      return '<li><a href="#/t/' + encodeURIComponent(t.ticker) + '@pos"><span class="fnm"><b>' + esc(t.ticker) + '</b> <span class="muted">' + esc(t.name || '') + '</span></span><b class="fpc">' + fmt(t.score) + '/10</b></a></li>';
    };
    var lowP = all.filter(function (t) { return t.score <= 3; }).sort(function (a, b) { return a.score - b.score; });
    var highP = all.filter(function (t) { return t.score >= 8; }).sort(function (a, b) { return b.score - a.score; });
    /* 2026-12-10: 검증된 가격 위치의 싼·비싼 쪽은 '지금 상황 한눈에'가 바닥 확률과 이어서 보여 주므로 여기서는 뺀다(같은 목록 두 번 방지) */
    if (!opt || !opt.noPos) {
      if (lowP.length) h += '<p class="fcap">검증된 가격 위치가 <b>낮은 편</b>(긴 과거와 견줘 싼 쪽)</p><ol class="flist">' + lowP.map(posRow).join('') + '</ol>';
      if (highP.length) h += '<p class="fcap">검증된 가격 위치가 <b>높은 편</b>(비싼 쪽)</p><ol class="flist">' + highP.map(posRow).join('') + '</ol>';
    }
    if (bot.length) h += '<p class="fcap">분기급 <b>바닥이 이미 형성됐을</b> 확률이 높은 순 <small class="muted">(' + (bot.some(function (t) { return !ownOk(t.check); }) ? '과거 검증 좋은 종목 먼저' : '분기급 하락이 확정된 종목 먼저') + ') · 싸다는 뜻은 아님</small></p><ol class="flist">' + bot.map(row).join('') + '</ol>';
    if (top.length) h += '<p class="fcap">분기급 <b>고점이 이미 형성됐을</b> 확률이 높은 순 <small class="muted">(과거 검증 좋은 종목 먼저)</small></p><ol class="flist">' + top.map(row).join('') + '</ol>';
    var ext = sortCards(market && market.cards).filter(function (c) { return /extreme/.test(String(bandKey(c) || '')); });
    if (ext.length) {
      h += '<p class="fext"><span class="muted">극단 구간 지표</span> ' + ext.map(function (c) {
        return '<a href="' + cardHref(c) + '">' + esc(c.name || '–') + '</a>';
      }).join('<span class="sep">·</span>') + '</p>';
    }
    return h || null;
  }

  /* ---------------- 시장 전망 (outlook.json) ---------------- */
  /* 딱지는 '이 확률이 과거에 얼마나 잘 맞았나'(검증)이지 위험이 크고 작음이 아니다.
     위험 카드에 초록 '평소보다 나음'이 붙어 위험이 낮다는 뜻으로 읽혔다(2026-12-08 Hee) → 글귀에 '예측 검증'을 넣고 초록을 쓰지 않는다.
     지금 확률이 평소보다 높은지 낮은지는 outLevel이 따로 적는다. */
  var VERD = { good: 'mid', same: 'muted', worse: 'warn', none: 'muted' };
  var VERD_TXT = { good: '예측 검증: 조금 나은 편', same: '예측 검증: 평소 빈도 수준', worse: '예측 검증: 평소 빈도 우선 참고', none: '예측 검증 없음' };
  function verdLabel(v) { return (v && VERD_TXT[v.key]) || null; }
  function vChip(v) {
    if (!isObj(v) || !has(v.key)) return '';
    return badge(VERD_TXT[v.key] || '예측 검증', VERD[v.key] || 'muted');
  }
  var OUT_BAD = { crash: 1, recession: 1 };          /* 높을수록 나쁜 쪽인 전망 */
  function outDiff(it) { return has(it.p) && has(it.base) ? Math.round(it.p - it.base) : null; }
  function outLevelText(it) {
    var d = outDiff(it);
    if (d === null) return '';
    return Math.abs(d) < 2 ? '평소와 비슷' : '평소보다 ' + Math.abs(d) + '%p ' + (d > 0 ? '높음' : '낮음');
  }
  function outLevel(it) {
    var t = outLevelText(it);
    return t ? '<span class="olevel' + (outDiff(it) >= 2 && OUT_BAD[it.id] ? ' warn' : '') + '">' + t + '</span>' : '';
  }
  function outItems(o) { return arr(o && o.items).filter(function (it) { return isObj(it) && has(it.id); }); }
  function outSpark(it) {
    var s = isObj(it.series) ? it.series : {};
    var k = ['10y', '5y', '1y', 'all'].filter(function (k) { return arr(s[k]).length >= 2; })[0];
    return k ? spark(s[k]) : '';
  }
  function outCard(it) {
    var base = has(it.base) ? it.base + '%' : '–';
    return '<a class="ocard' + (isObj(it.verdict) && it.verdict.key === 'good' ? '' : ' refonly') + '" href="#/outlook/' + encodeURIComponent(it.id) + '" aria-label="' +
      esc((it.name || '') + ' ' + (has(it.p) ? it.p + '%' : '자료 없음') + ', 평소 ' + base + (outLevelText(it) ? ', ' + outLevelText(it) : '') + ', 자세히 보기') + '">' +
      '<span class="oname">' + esc(it.name || '–') + '</span>' +
      '<span class="oval">' + (has(it.p) ? fmt(it.p) + '<small>%</small>' : '–') + '</span>' +
      '<span class="oshort">' + esc(it.short || '') + '</span>' +
      '<span class="orow"><span class="obase">평소 ' + esc(base) + '</span>' + outSpark(it) + '</span>' +
      outLevel(it) +
      '<span class="ochip">' + vChip(it.verdict) + '</span></a>';
  }
  function outlookBlock(o) {
    var items = outItems(o);
    if (!items.length) return '';
    /* 2026-12-22: 평소 비율보다 잘 맞힌 전망만 앞에. 나머지는 접어 둔다 */
    var ok = items.filter(function (it) { return isObj(it.verdict) && it.verdict.key === 'good'; }), rest = items.filter(function (it) { return ok.indexOf(it) < 0; });
    var grid = function (l) { return '<div class="ogrid">' + l.map(outCard).join('') + '</div>'; };
    return '<section class="card lead-sec outlook"><h2>시장 전망</h2>' + (ok.length ? grid(ok) : '') +
      (rest.length ? subFold('out-rest', (ok.length ? '그 밖의 전망 ' : '전망 ') + rest.length + '개', '<p class="muted small">과거 시험에서 늘 평소 비율만 말하는 것보다 잘 맞히지 못한 전망입니다. 숫자보다 ‘평소’를 먼저 보세요.</p>' + grid(rest)) : '') +
      '<p class="muted small tapnote">‘평소’는 과거 아무 때나 골랐을 때의 빈도입니다.</p></section>';
  }

  /* ---------------- 종목 묶음 (분야별 목차) ---------------- */
  function grpName(t) { return has(t.group) ? String(t.group) : '그 밖의 종목'; }
  function groupsOf(list) {
    var order = [], by = {};
    list.forEach(function (t) {
      var g = grpName(t);
      if (!by[g]) { by[g] = []; order.push(g); }
      by[g].push(t);
    });
    list.forEach(function (t) {          // 종목 설정의 bundle: 원래 묶음과 별개로 한 번 더 묶어 보여 준다
      if (!has(t.bundle)) return;
      var g = String(t.bundle);
      if (!by[g]) { by[g] = []; order.push(g); }
      if (by[g].indexOf(t) < 0) by[g].push(t);
    });
    return { order: order, by: by };
  }
  /* 2026-12-22: 목록의 숫자를 바꿨다. 예전에는 가격 위치 점수만 있었는데, 그 점수는 25종목 모두 과거 검증을 넘지 못했고
     (대부분 적중 50% 안팎) 정작 검증을 통과한 바닥 확률과 오늘 가격은 종목을 하나씩 열어야 보였다. 가격 위치는 종목 화면에 그대로 있다. */
  /* 확률을 적지 않는 까닭은 셋이라 갈라 적는다: 오늘이 이번 상승의 최고가(고점 확률은 시험한 적 없음) / 깊은 조정의 새 저점 근처(종목 화면도 '낮음') / 과거 시험 미통과.
     2026-12-22: 새 저점 근처인 종목(그날 VGK·XLV)이 목록에서는 시험에 떨어진 종목처럼 보였다. 며칠 뒤 저점에서 벗어나면 숫자가 다시 나온다 */
  function nearLow(t) { return isObj(t) && (t.q_near === true || (t.q_near == null && t.q_phase !== 'up' && !qProb(t) && /새 저점 근처/.test(String(isObj(t.lines) ? t.lines.quarterly : '')))); }
  function noProbWord(t) { return t.q_phase === 'up' ? '상승 중' : nearLow(t) ? '낮음' : '–'; }
  function tkRow(t) {
    var p = qProb(t), forced = !!p && p.kind === 'bot' && t.q_forced === true, v = t.chg_1d;
    var lab = !p ? '' : p.kind === 'top' ? '고점' : forced ? '조정' : '바닥';
    return '<a class="tkrow" href="#/t/' + encodeURIComponent(t.ticker) + '">' +
      '<span class="tkn"><b>' + esc(t.ticker) + '</b><small>' + esc(t.name || '') + '</small></span>' +
      '<span class="tkp"><b>' + fmt(t.price) + '</b>' + (t.held === true ? '<span class="chg">' + esc(mdKo(t.asof)) + '</span>' : typeof v === 'number' ? '<span class="chg' + (v > 0 ? ' up' : v < 0 ? ' down' : '') + '">' + arrow(v) + ' ' + fmt(Math.abs(v)) + '%</span>' : '<span class="chg">–</span>') + '</span>' +
      '<span class="tkq ' + (p ? p.kind : 'none') + (p && !ownOk(t.check) ? ' refonly' : '') + '">' + (p ? '<small>' + lab + '</small> <b>' + fmt(p.v) + '%</b>' : '<small>' + noProbWord(t) + '</small>') + '</span></a>';
  }
  function sectorRows(list) {
    var g = groupsOf(list), no = function (w) { return list.filter(function (t) { return !qProb(t) && noProbWord(t) === w; }).map(function (t) { return t.ticker; }); }, noP = no('–');
    return '<div class="slist">' + g.order.map(function (name) {
      var ts = g.by[name], again = ts.every(function (t) { return grpName(t) !== name; });       /* 한 번 더 묶은 것(bundle)은 줄을 되풀이하지 않고 이름만 */
      return '<div class="sgrp"><a class="shead" href="#/g/' + encodeURIComponent(name) + '"><b>' + esc(name) + '</b><span class="muted">' +
        (again ? esc(ts.map(function (t) { return t.ticker; }).join(' · ')) : ts.length + '개') + '</span><span class="schev" aria-hidden="true">›</span></a>' +
        (again ? '' : ts.map(tkRow).join('')) + '</div>';
    }).join('') + '</div>' +
      '<p class="muted small tapnote"><b>바닥</b>: 이번 하락의 저점이 이미 났을 확률. <b>조정</b>: 고점에서 내려왔지만 분기급 하락이라 할 만큼은 아닌 종목으로, 이번 조정의 저점이 이미 났을 확률.' +
      (list.some(function (t) { var p = qProb(t); return p && p.kind === 'top'; }) ? ' <b>고점</b>: 이번 상승의 고점이 이미 났을 확률.' : '') +
      ' 싸다는 뜻은 아닙니다.' + (no('상승 중').length ? ' <b>상승 중</b>: 오늘이 이번 상승의 최고가라 아직 내려온 적이 없는 종목(고점 확률은 과거 시험을 하지 못해 적지 않음).' : '') +
      (no('낮음').length ? ' <b>낮음</b>: 깊이 내려와 새 저점 근처라, 저점이 이미 났을 확률이 낮은 종목.' : '') + (noP.length ? ' –는 과거 시험을 통과하지 못해 확률을 적지 않은 종목입니다(' + esc(noP.join(', ')) + ').' : '') + '</p>';
  }

  /* ---------------- 심플 보기: 스크롤 없는 한 화면 ----------------
     맨 위 한 줄 결론 + 핵심 지표 5줄 + 종목 한 줄. 차트·표·설명은 없다. 줄을 누르면 자세히 보기의 그 화면으로 넘어간다.
     한 줄 결론은 고정 규칙: 5개 가운데 우호가 부담보다 2개 이상 많으면 '우호적인 쪽', 반대면 '부담스러운 쪽', 아니면 '엇갈림'. */
  var SIMPLE_LAB = { buffett: '가치', feargreed: '심리', netliq: '유동성', hy: '신용', vix: '변동성' };

  /* ---------------- 심플 보기 '그래서 지금은' (2026-12-10 Hee: "심플 누르면 그래서 지금 어떡하라고, 결론이 나오면 좋겠어") ----------------
     검증을 통과한 숫자 가운데 지금 평소와 뚜렷하게 다른 것만, 강한 순으로 한 줄씩. 큰 숫자는 늘 실제로 잰 비율·확률이고 무엇의 %인지 이름을 붙인다.
     가격 위치 점수(1~10)는 확률이 아니므로 큰 숫자는 과거 적중률(score_hit: 싼 점수 달이 비싼 점수 달보다 1년 뒤 성적이 좋았던 비율)을 쓴다.
     2026-12-10 docs/combo_result.md: 점수대별 '1년 뒤 오른 비율'(groups up1)을 그때그때 확률로 쓰면 17종목 모두 처음 보는 자료에서 종목 평소 비율보다 못 맞혔다.
     그래서 그 비율은 작은 글씨로만, 그렇다는 말과 함께 보인다(검증된 것은 '싼 쪽이 비싼 쪽보다 나았다'는 순서이지 확률값이 아님).
     순서: 1단 엄한 검증(가짜 자료 시험)을 통과한 것: 가격 위치 '검증됨', 세계 위험 신호, 심리 쏠림 신호
           2단 S&P500 급락·급등 전망(예측 검증 '조금 나은 편', 차이가 작음)
           3단 분기급 바닥·고점 확률(자기 자료 검증 '좋음', 대부분 겨우 통과)
           같은 단 안에서는 평소와의 차이(%p)가 큰 순. 들어가는 문턱은 '지금 상황 한눈에'(sitMarket·sitTicker)와 같다.
     사고팔 지시가 아니라 '과거에 이럴 때 어땠나'를 결론으로 말한다. 합친 판단은 검증하지 않았다는 것도 밝힌다. */
  var CON_MAX = 6;
  function conBucket(sc, s) {
    var gs = arr(isObj(sc) && isObj(sc.validation) && sc.validation.groups).filter(function (g) { return isObj(g) && typeof g.up1 === 'number' && g.n > 0; });
    var g = gs.filter(function (g) { var m = String(g.label).match(/(\d+)\D+(\d+)/); return m && s >= +m[1] && s <= +m[2]; })[0];
    if (!g) return null;
    var N = 0, S = 0;
    gs.forEach(function (x) { N += x.n; S += x.up1 * x.n; });
    return { up: g.up1, n: g.n, avg: Math.round(S / N) };
  }
  function conPos(list, tf) {
    var rows = [];
    list.forEach(function (t) {
      if (!t.score_ok || typeof t.score !== 'number' || (t.score > 3 && t.score < 8)) return;
      var d = tf[t.ticker], sc = isObj(d) ? d.score : null, b = conBucket(sc, t.score);
      if (!b) return;
      var cheap = t.score <= 3, lift = cheap ? b.up - b.avg : b.avg - b.up;
      if (lift < 3) return;                        /* 그 점수 구간이 평소와 거의 같았으면 뚜렷하지 않음 */
      rows.push({ t: t, b: b, cheap: cheap, lift: lift, lev: typeof sc.leverage === 'number' ? sc.leverage : 1 });
    });
    /* 같은 묶음·같은 쪽(예: 반도체 1·2·3배)은 한 줄로. 배율이 가장 낮은 것을 대표로, 나머지는 '같은 흐름' */
    var by = {}, order = [];
    rows.forEach(function (r) { var k = (r.t.group || r.t.ticker) + (r.cheap ? '+c' : '+d'); if (!by[k]) { by[k] = []; order.push(k); } by[k].push(r); });
    return order.map(function (k) {
      var g = by[k].sort(function (a, b) { return a.lev - b.lev || b.lift - a.lift; }), r = g[0], t = r.t;
      var side = r.cheap ? (t.score <= 1 ? '아주 싼 쪽' : '싼 쪽') : (t.score >= 10 ? '아주 비싼 쪽' : '비싼 쪽');
      var hit = typeof t.score_hit === 'number' ? t.score_hit : null;
      var sub = '이 점수대였던 달 ' + r.b.n + '번 중 1년 뒤 오른 비율 ' + r.b.up + '%(평소 ' + r.b.avg + '%). 이 비율을 그대로 오를 확률로 쓰면 과거 시험에서 평소 비율보다 못 맞혔습니다';
      var mean = r.cheap ? '과거엔 이렇게 싼 점수일 때가 비싼 점수일 때보다 1년 뒤 성적이 좋은 편이었습니다.' : '과거엔 이렇게 비싼 점수일 때가 싼 점수일 때보다 1년 뒤 성적이 낮은 편이었습니다.';
      if (ownOk(t.check) && typeof t.p_bottom_q === 'number') {
        var fz = t.q_forced === true;              /* 고점에서 조금 내려온 조정: '분기급 바닥'이라 부르지 않는다(2026-12-14) */
        if (t.p_bottom_q < SIT_LO) mean += ' 다만 몇 달 흐름으로는 아직 떨어지는 중일 수 있습니다(' + (fz ? '이번 조정의 저점이 났을 확률 ' : '분기급 바닥 확률 ') + t.p_bottom_q + '%).';
        else if (t.p_bottom_q >= SIT_HI && !fz) mean += ' 몇 달 흐름의 바닥도 이미 났을 가능성이 높습니다(분기급 바닥 확률 ' + t.p_bottom_q + '%).';
      }
      var sib = g.slice(1).map(function (x) { return x.t.ticker + (x.lev > 1 ? '(' + x.lev + '배)' : '') + ' ' + x.b.up + '%'; });
      var mix = ownOk(t.check) && typeof t.p_bottom_q === 'number' ? (t.p_bottom_q < SIT_LO ? 'notyet' : t.p_bottom_q >= SIT_HI && t.q_forced !== true ? 'done' : null) : null;
      return { kind: 'pos', cheap: r.cheap, mix: mix, nm: conName(t), tier: 1, lift: r.lift, tk: [t.ticker].concat(g.slice(1).map(function (x) { return x.t.ticker; })), cls: r.cheap ? 'good' : 'bad',
        big: hit !== null ? hit + '%' : '–', lab: '점수 과거 적중률', title: t.ticker + ' ' + (t.name || '') + ': 길게 보면 ' + side + ' (가격 위치 ' + t.score + '/10)',
        sub: sub + (sib.length ? ' · 같은 흐름: ' + sib.join(', ') : ''), mean: mean, href: '#/t/' + encodeURIComponent(t.ticker) + '@pos' };
    });
  }
  function conMarket(outlook, econ, market) {
    var rows = [];
    grOnNow(isObj(econ) && econ.global_risk).forEach(function (it) {
      if (!has(it.rate_on) || !has(it.base)) return;
      rows.push({ kind: 'gr', nm: String(it.name || it.id).replace(/\(.*$/, '').trim(), tier: 1, lift: it.rate_on - it.base, cls: 'bad', big: fmt(it.rate_on) + '%', lab: '과거 켜졌을 때 1년 안 큰 하락 비율',
        title: String(it.name || it.id).replace(/\(.*$/, '').trim() + ' 신호 켜짐' + (grAge(it) ? ' · ' + grAge(it) : ''),
        sub: '평소 ' + fmt(it.base) + '% · 과거 켜진 달 ' + fmt(it.n_on) + '번' + (has(it.since) ? '(' + it.since + '년~)' : ''),
        mean: '과거 이 신호가 켜지면 1년 안에 S&P500이 20% 넘게 떨어진 경우가 평소보다 잦았습니다.', href: '#/econ@gr' });
    });
    sentOnNow(isObj(market) && market.sentiment).forEach(function (x) {
      var g = x.sig;
      if (!has(g.mean_on) || !has(g.mean_off)) return;
      var lo = g.side === 'lo';
      rows.push({ kind: 'sent', lo: lo, nm: sentSigTitle(x.it, g), tier: 1, lift: Math.abs(g.mean_on - g.mean_off), cls: lo ? 'good' : 'bad', big: sgn(g.mean_on) + '%', lab: '과거 6개월 뒤 S&P500 평균',
        title: sentSigTitle(x.it, g) + ' 켜짐', sub: '평소 ' + sgn(g.mean_off) + '%' + (has(g.n_on) ? ' · 과거 켜진 달 ' + fmt(g.n_on) + '번' : ''),
        mean: lo ? '과거엔 이렇게 비관이 극단일 때 그 뒤 6개월 성적이 평소보다 좋았습니다.' : '과거엔 이렇게 낙관이 극단일 때 그 뒤 6개월 성적이 평소보다 나빴습니다.', href: '#/market@sent' });
    });
    outItems(outlook).forEach(function (it) {
      if (!isObj(it.verdict) || it.verdict.key !== 'good' || (it.id !== 'crash' && it.id !== 'surge')) return;
      var d = outDiff(it);
      if (d === null || Math.abs(d) < 2) return;
      var crash = it.id === 'crash', b = isObj(it.my_bin) ? it.my_bin : null;
      rows.push({ tier: 2, lift: Math.abs(d), cls: crash ? (d > 0 ? 'bad' : 'good') : (d > 0 ? 'good' : 'mid'),
        big: fmt(it.p) + '%', lab: crash ? '1년 안 −20% 급락 확률' : '1년 안 +30% 급등 확률',
        title: 'S&P500 ' + (crash ? '급락 위험' : '큰 상승 가능성') + ' 평소보다 ' + (d > 0 ? '높음' : '낮음'),
        sub: '평소 ' + fmt(it.base) + '%' + (b && has(b.real) && has(b.n) ? ' · 과거 이 확률(' + b.bin + ')로 냈을 때 실제 ' + fmt(b.real) + '%, ' + fmt(b.n) + '번' : ''),
        mean: crash ? (d > 0 ? '떨어진다는 예언이 아니라, 평소보다 조심할 이유가 하나 더 있다는 뜻입니다.' : '위험이 없다는 뜻은 아닙니다.') : (d > 0 ? '오른다는 약속이 아니라, 평소보다 조금 높은 확률입니다.' : '큰 상승이 나올 확률이 평소보다 조금 낮습니다.'),
        href: '#/outlook/' + it.id });
    });
    return rows;
  }
  function conQuarter(list, tf, used) {
    var rows = [];
    list.forEach(function (t) {
      if (!ownOk(t.check) || used[t.ticker]) return;
      var bot = typeof t.p_bottom_q === 'number', p = bot ? t.p_bottom_q : t.p_top_q;
      if (typeof p !== 'number' || p < SIT_HI) return;
      if (bot && t.q_forced === true) return;      /* 고점에서 조금 내려온 조정의 저점은 '분기급 바닥'이 아니다(2026-12-14) */
      var d = tf[t.ticker], scd = isObj(d) && isObj(d.scorecard) ? d.scorecard : {}, sk = isObj(scd.skill) ? scd.skill : {};
      var sub = (t.check_weak ? '검증 겨우 통과' : '검증 통과') + (has(sk.pairs) ? ' · 과거 가려낸 비율 ' + fmt(Math.round(sk.pairs)) + '%' : '') +
        (t.synth ? ' · 상장한 지 짧아 그 전 이력은 비슷한 ETF로 이어 붙임' : '') +
        (sk.table === true ? ' · 과거에 지금과 같은 위치였던 날들 가운데 저점이 지켜진 비율(저점에서 꽤 올라온 뒤의 숫자)' : '');
      if (has(scd.hold_pred) && has(scd.hold_real) && scd.hold_pred - scd.hold_real >= 5) sub += ' · 과거엔 실제보다 높게 나온 편(평균 ' + fmt(scd.hold_pred) + '%로 냈고 실제 ' + fmt(scd.hold_real) + '%)';
      var mean = bot ? '몇 달 단위 흐름에서 이번 하락의 바닥이 이미 지났을 가능성이 높다는 계산입니다.' : '몇 달 단위 흐름에서 이번 상승의 고점이 이미 났을 가능성이 높다는 계산입니다.';
      if (t.score_ok && typeof t.score === 'number') mean += ' 길게 보면 가격은 ' + posWord(t.score) + '(가격 위치 ' + fmt(t.score) + '/10, 검증됨)입니다.';
      else if (bot) mean += ' 바닥이 났다는 뜻이지 싸다는 뜻은 아닙니다.';
      rows.push({ kind: 'q', bot: bot, weak: !!t.check_weak, nm: conName(t), tier: 3, lift: p, tk: [t.ticker], cls: bot ? 'good' : 'bad', big: p + '%', lab: bot ? '분기급 바닥이 이미 났을 확률' : '분기급 고점이 이미 났을 확률',
        title: t.ticker + ' ' + (t.name || '') + ': 몇 달 흐름의 ' + (bot ? '바닥' : '고점') + '이 지났을 가능성 높음', sub: sub, mean: mean,
        href: '#/t/' + encodeURIComponent(t.ticker) + '@both' });
    });
    return rows;
  }
  /* 사람이 읽는 이름: '반도체(SOXX)' */
  function conName(t) { var n = String(t.name || '').replace(/\s*\d배$/, '').trim(); return n ? n + '(' + t.ticker + ')' : t.ticker; }
  function joinNm(a) { return a.join('·'); }
  /* 조사: 이름 끝(괄호 앞) 글자의 받침으로 은/는, 으로/로를 고른다 */
  function josa(nm, a, b, ro) {
    var w = String(nm).replace(/\([^)]*\)\s*$/, '').trim(), c = w.charCodeAt(w.length - 1);
    if (!(c >= 0xAC00 && c <= 0xD7A3)) return nm + b;
    var jong = (c - 0xAC00) % 28;
    return nm + (jong === 0 || (ro && jong === 8) ? b : a);
  }
  function nmTopic(list) { return josa(joinNm(list.map(function (r) { return r.nm; })), '은', '는'); }
  /* 맨 위 종합 결론: 켜진 검증 신호를 이어 한두 문장으로. 문장 틀은 정해져 있고 무엇이 들어갈지는 매일 자료가 정한다.
     합친 판단 자체는 검증하지 않았으므로 바로 밑에 늘 밝힌다. 사고팔 말투는 쓰지 않는다. */
  function conSynth(rows, sm) {
    var out = [];
    var gr = rows.filter(function (r) { return r.kind === 'gr'; }).map(function (r) { return r.nm + ' 신호'; });
    var se = rows.filter(function (r) { return r.kind === 'sent'; });
    var extra = gr.concat(se.map(function (r) { return r.lo ? '극단 비관 신호' : '극단 낙관 신호'; }));
    var mk = !sm ? '' : sm.dn && sm.up ? '시장 전체는 위·아래로 크게 흔들릴 수 있는 때입니다'
      : sm.dn ? '시장 전체는 큰 하락 위험이 평소보다 높은 때입니다'
      : sm.up ? '시장 전체는 큰 상승 가능성이 평소보다 조금 높은 때입니다'
      : /낮은/.test(sm.word) ? '시장 전체는 큰 하락 위험이 평소보다 낮은 때입니다' : '시장 전체는 평소와 크게 다르지 않은 때입니다';
    if (mk) out.push(mk + (extra.length ? '(' + extra.join(', ') + ' 켜짐)' : '') + '.');
    var cheap = rows.filter(function (r) { return r.kind === 'pos' && r.cheap; }), dear = rows.filter(function (r) { return r.kind === 'pos' && !r.cheap; });
    if (cheap.length) {
      var ny = cheap.filter(function (r) { return r.mix === 'notyet'; }), dn = cheap.filter(function (r) { return r.mix === 'done'; });
      var s1 = '길게 보면 싼 쪽은 ' + joinNm(cheap.map(function (r) { return r.nm; }));
      if (ny.length && ny.length === cheap.length) s1 += '이지만, ' + (cheap.length > 1 ? '모두 ' : '') + '몇 달 흐름으로는 아직 내려가는 중일 수 있어 ‘싸지만 바닥 확인 전’입니다';
      else if (ny.length) s1 += '입니다. 이 가운데 ' + nmTopic(ny) + ' 몇 달 흐름으로는 아직 내려가는 중일 수 있습니다';
      else s1 += '입니다';
      if (dn.length) s1 += '. ' + nmTopic(dn) + ' 몇 달 흐름의 바닥도 이미 났을 가능성이 높아 두 신호가 같은 쪽입니다';
      if (ny.length && sm && sm.dn) s1 += '. 시장이 흔들리면 더 내려갈 여지도 있습니다';
      out.push(s1 + '.');
    }
    if (dear.length) out.push('길게 보면 비싼 쪽은 ' + josa(joinNm(dear.map(function (r) { return r.nm; })), '으로', '로', true) + ', 과거엔 이럴 때 1년 뒤 성적이 평소보다 낮은 편이었습니다.');
    var qb = rows.filter(function (r) { return r.kind === 'q' && r.bot; }), qt = rows.filter(function (r) { return r.kind === 'q' && !r.bot; });
    if (qb.length) out.push(nmTopic(qb) + ' 몇 달 흐름의 바닥이 지났을 가능성이 높다는 계산' + (qb.some(function (r) { return r.weak; }) ? '인데, 검증이 약한 편입니다.' : '입니다.'));
    if (qt.length) out.push(nmTopic(qt) + ' 몇 달 흐름의 고점이 이미 났을 가능성이 높다는 계산' + (qt.some(function (r) { return r.weak; }) ? '인데, 검증이 약한 편입니다.' : '입니다.'));
    return out;
  }
  function conclusions(tk, outlook, econ, market, tf) {
    var list = arr(tk && tk.tickers).filter(function (t) { return isObj(t) && has(t.ticker) && t.held !== true; });
    var pos = conPos(list, tf), used = {};
    pos.forEach(function (r) { r.tk.forEach(function (x) { used[x] = 1; }); });
    var rows = pos.concat(conMarket(outlook, econ, market), conQuarter(list, tf, used));
    rows.sort(function (a, b) { return a.tier - b.tier || b.lift - a.lift; });
    return rows;
  }
  /* 결론에 쓸 종목 상세 파일: 가격 위치 구간 비율(검증됨+끝쪽)과 분기급 검증 기록(좋음+70% 이상)만 */
  function conNeedFiles(tk) {
    return arr(tk && tk.tickers).filter(function (t) {
      if (!isObj(t) || !has(t.ticker)) return false;
      var pos = t.score_ok && typeof t.score === 'number' && (t.score <= 3 || t.score >= 8);
      var q = ownOk(t.check) && ((typeof t.p_bottom_q === 'number' && t.p_bottom_q >= SIT_HI) || (typeof t.p_top_q === 'number' && t.p_top_q >= SIT_HI));
      return pos || q;
    }).map(function (t) { return t.ticker; });
  }
  function conclusionBlock(rows, sm, lack, mio) {
    var h = '<section class="card concard" id="con">' + mioBand(mio, 'home', '<p class="onekick miokick">그래서 지금은</p>');
    var syn = rows.length ? conSynth(rows, sm) : [];
    if (syn.length) h += '<p class="consyn">' + syn.map(esc).join(' ') + '</p><p class="muted small consynnote">위 종합은 아래 검증된 숫자들을 이어 읽은 것이고, 이렇게 합친 판단 자체는 따로 검증하지 않았습니다.</p>';
    if (!rows.length && lack) {
      h += '<p class="connone">자료를 다 받지 못해 지금은 결론을 낼 수 없습니다.</p><p class="muted small">받지 못한 자료: ' + esc(lack) + '. 잠시 뒤 새로 고침을 눌러 주세요.</p>';
    } else if (!rows.length) {
      h += '<p class="connone">검증된 신호 가운데 지금 평소와 뚜렷하게 다른 것은 없습니다.</p><p class="muted small">과거 기준으로는 특별히 다르게 볼 이유가 적은 때입니다.</p>';
    } else {
      var more = rows.length - CON_MAX;
      h += '<ol class="conlist">' + rows.slice(0, CON_MAX).map(function (r) {
        return '<li><button type="button" class="conrow" data-act="godetail" data-v="' + esc(r.href) + '">' +
          '<span class="conbig ' + r.cls + '"><b>' + esc(r.big) + '</b><small>' + esc(r.lab) + '</small></span>' +
          '<span class="contxt"><span class="contit">' + esc(r.title) + '</span><span class="conmean">' + esc(r.mean) + '</span><span class="consub">' + esc(r.sub) + '</span></span></button></li>';
      }).join('') + '</ol>' + (more > 0 ? '<p class="muted small">그 밖에 ' + more + '개는 자세히 보기 홈의 ‘지금 상황 한눈에’에 있습니다.</p>' : '');
    }
    h += subFold('con-how', '이 결론은 어떻게 골랐나',
      '<ul class="plain small sithow">' +
      '<li>과거 검증을 통과한 숫자 가운데, 지금 평소와 뚜렷하게 다른 것만 골랐습니다. 장기 호황·경기침체 전망, ‘통념’ 지표, ‘참고만’ 점수, 빌려 쓴 검증은 넣지 않습니다.</li>' +
      '<li>순서: 가짜 자료 시험까지 통과한 것(가격 위치 ‘검증됨’, 세계 위험·심리 신호)이 먼저, S&amp;P500 급락·급등 전망이 다음, 몇 달 흐름의 바닥 확률(분기급 하락이 확정된 종목의 ‘과거 비율’ 70% 이상)이 마지막. 같은 단에서는 평소와 차이가 큰 순입니다.</li>' +
      '<li>가격 위치 점수 자체는 확률이 아닙니다. 그래서 큰 숫자는 과거 적중률(싼 점수였던 달이 비싼 점수였던 달보다 1년 뒤 성적이 좋았던 비율, 50%면 동전 던지기)입니다. 점수대별 ‘1년 뒤 오른 비율’은 그대로 오를 확률로 쓰면 과거 시험에서 평소 비율보다 못 맞혀 작게만 적습니다.</li>' +
      '<li>숫자 하나하나는 따로 검증했지만, 여러 개를 합친 판단이 과거에 더 잘 맞았는지는 검증하지 않았습니다. 사고팔 신호가 아니라 ‘과거에 이럴 때 어땠나’입니다.</li>' +
      '<li>지표 여러 개(유가·금리차·신용·업종 폭·흔들림·고점 대비 위치)를 한 계산에 합쳐 매달 확률을 내 보는 시험도 했습니다. 과거 처음 보는 자료에서 오히려 ‘평소 비율’보다 못 맞혀 넣지 않았습니다(2026-12-10). 지표를 더한다고 확률이 더 확실해지지는 않았습니다.</li></ul>');
    return h + '</section>';
  }

  async function viewSimple() {
    var r = await Promise.all([load('meta'), load('tickers'), load('market'), load('news'), load('alerts'), load('econ'), load('outlook'), load('events')]);
    var meta = r[0], tk = r[1], market = r[2], news = r[3], alerts = r[4], grOn = grOnNow(isObj(r[5]) && r[5].global_risk);
    var sm = null;
    try { sm = sitMarket(r[6], r[5], r[2]); } catch (e) { sm = null; }
    /* 2026-12-10 '그래서 지금은': 결론에 필요한 종목 상세 파일만 더 읽는다 */
    var con = null, need = conNeedFiles(tk), tf = {};
    try {
      var tr = await Promise.all(need.map(function (x) { return load('t_' + x); }));
      need.forEach(function (x, i) { tf[x] = tr[i]; });
      con = conclusions(tk, r[6], r[5], r[2], tf);
    } catch (e) { con = null; }
    var conTk = {};
    arr(con).forEach(function (c) { arr(c.tk).forEach(function (x) { conTk[x] = 1; }); });
    var cards = arr(market && market.cards).filter(isObj);
    var nData = 0;
    var n = { good: 0, mid: 0, bad: 0, none: 0 };
    var WORD = { good: '우호', mid: '중립', bad: '부담' };
    var rows = SIMPLE_IND.map(function (id) {
      var c = cards.filter(function (x) { return x.id === id; })[0] || null;
      var rd = c && isObj(c.reading) ? c.reading : null;
      var cls = dirOk(c) ? (TONE[rd.tone] || 'mid') : 'none';
      n[cls]++;
      if (dirOk(c)) nData++;
      return '<button type="button" class="onerow" data-act="godetail" data-v="' + (c ? cardHref(c) : '#/market') + '">' +
        '<i class="onedot ' + cls + '" aria-hidden="true"></i><span class="onelab">' + SIMPLE_LAB[id] + '</span>' +
        '<span class="onenm">' + esc(c ? String(c.name || id).replace(/\(.*$/, '') : id) + '</span>' +
        '<b class="oneword ' + cls + '">' + (c ? (WORD[cls] || esc(bandWord(c))) : '자료 없음') + '</b></button>';
    }).join('');
    var verdict = simpleVerdict(n);
    var lack = ['tickers', 'outlook', 'econ', 'market'].filter(function (k, i) { return !isObj([tk, r[6], r[5], market][i]); }).map(function (k) { return GAP_NAME[k]; })
      .concat(need.some(function (x) { return !tf[x]; }) ? ['종목 자료'] : []).join(', ');
    var late = lateNote(meta);
    /* 2026-12-22: 다섯 가운데 셋 이상이 과거 자료로 방향이 확인된 날에만 '우호적·부담' 한 줄 결론을 낸다. 아니면 결론 없이 지금 수준만 적는다
       (전에는 '통념 기준'이라는 딱지를 붙이고도 결론을 크게 보였다) */
    var h = '<h1 class="sr">홈</h1>' +
      (keyDataWarning(meta) ? '<p class="onewarn">' + esc(keyDataWarning(meta)) + '</p>' : '') + (late ? '<p class="onewarn">⚠ ' + esc(late.text) + '</p>' : '') +
      alertBlock(alerts) + (con ? conclusionBlock(con, sm, lack, mioHome(meta, tk, sm)) : '') +
      (nData >= 3 ? '<section class="card onehead ' + verdict[1] + '"><p class="onekick">오늘 시장 여건</p><p class="oneverd">' + verdict[0] + '</p>' +
        '<p class="muted small">과거 자료로 방향이 확인된 지표 ' + nData + '개 가운데 우호 ' + n.good + ' · 중립 ' + n.mid + ' · 부담 ' + n.bad + '</p></section>' : '') +
      (sm && !con ? '<section class="card"><p class="onesit"><span class="muted small">검증된 신호</span> <b class="' + sm.cls + '">' + esc(sm.word) + '</b></p></section>' : '');
    h += '<section class="card onelist"><p class="onekick">핵심 지표 지금 수준</p>' + rows;
    /* 종목 한 줄: 분기급 바닥(없으면 고점) 형성 확률이 가장 높은 종목 */
    var list = arr(tk && tk.tickers).filter(function (t) { return isObj(t) && has(t.ticker) && t.held !== true && qProb(t); });
    /* 2026-12-10: 자기 자료로 검증을 통과한 종목(check '좋음')을 먼저 고른다. 빌린 검증 종목이 한 줄 대표로 뜨던 것 고침 */
    var own = list.filter(function (t) { return ownOk(t.check); });
    if (own.length) list = own;
    var pick = function (k) { return list.filter(function (t) { return qProb(t).kind === k; }).sort(function (a, b) { return qProb(b).v - qProb(a).v; })[0]; };
    var best = pick('bot') || pick('top');
    if (best && conTk[best.ticker]) best = null;      /* 위 결론에 이미 나온 종목이면 되풀이하지 않고 종목 보기로 */
    h += '<button type="button" class="onerow" data-act="godetail" data-v="' + (best ? '#/t/' + encodeURIComponent(best.ticker) + '@both' : '#/') + '"><i class="onedot none" aria-hidden="true"></i><span class="onelab">종목</span>' +
      '<span class="onenm">' + (best ? esc(best.ticker) + ' ' + qProb(best).word + ' 확률' : '종목 보기') + '</span><b class="oneword">' + (best ? fmt(qProb(best).v) + '%' : '›') + '</b></button>';
    if (grOn.length && !con) h += '<button type="button" class="onerow" data-act="godetail" data-v="#/econ@gr"><i class="onedot bad" aria-hidden="true"></i><span class="onelab">위험</span><span class="onenm">' + esc(grOn.map(function (it) { return it.name + (grAge(it) ? ' ' + grAge(it) : ' 켜짐'); }).join(', ')) + '</span><b class="oneword">›</b></button>';
    var nd = isObj(news) ? arr(news.days).filter(isObj)[0] : null;
    if (nd && nd.big) h += '<button type="button" class="onerow" data-act="godetail" data-v="#/news"><i class="onedot bad" aria-hidden="true"></i><span class="onelab">뉴스</span><span class="onenm">' + esc(String(nd.date || '').slice(5)) + ' 시장이 크게 움직임</span><b class="oneword">›</b></button>';
    /* 다음 일정 한 줄(2026-12-11): 7일 안 가장 가까운 일정, 없으면 가장 가까운 큰 일정(금리·물가·고용) */
    try {
      var evl = evItems(r[7], r[5]);
      var nx = evl.filter(function (x) { return evWhen(x).n <= 7; })[0] || evl.filter(function (x) { return x.big; })[0];
      if (nx) {
        var nw = evWhen(nx);
        h += '<button type="button" class="onerow" data-act="godetail" data-v="#/econ/cal"><i class="onedot none" aria-hidden="true"></i><span class="onelab">일정</span>' +
          '<span class="onenm">' + esc(nx.title || '') + ' <small class="muted">' + nw.when.replace(/<[^>]*>/g, '') + '</small></span><b class="oneword">' + esc(nw.dd) + '</b></button>';
      }
    } catch (e) { if (window.console && console.warn) console.warn('events', e); }
    h += '</section><p class="onehint muted small">줄을 누르면 자세히 보기로 넘어갑니다.</p>';
    return h + footer(meta);
  }

  async function viewHome() {
    var r = await Promise.all([load('meta'), load('tickers'), load('market'), load('econ'), load('outlook'), load('news'), load('alerts'), load('events')]);
    var meta = r[0], tk = r[1], market = r[2], econ = r[3], outlook = r[4], news = r[5], events = r[7];
    var h = '<h1 class="sr">홈</h1>' + alertBlock(r[6]);
    /* 1. 자료 시각과 경고 — 경고가 없으면 한 줄로만 */
    var late = lateNote(meta);
    /* 안내(level info)는 숫자와 상관없는 말이라 홈에 띄우지 않는다. 지금은 실적 발표 시간대 안내뿐이고, 일정 화면에 적는다(2026-12-22) */
    var warns = homeWarns(meta);
    var hasWarn = !meta || !!late || warns.length > 0;
    h += '<section class="' + (hasWarn ? 'card timecard' : 'timeline') + '" aria-label="자료 기준"><p class="dtime"><span class="muted">자료 기준</span> <b>' + dataTime(meta, tk) + '</b></p>';
    if (late) h += '<div class="banner warn" role="alert">⚠ ' + esc(late.text) + ' 마지막 결과를 보여 드립니다. 자동 실행이 늦거나 멈췄을 수 있습니다.</div>';
    if (!meta) h += '<p class="muted small">자료 기준 정보(meta)를 받지 못했습니다.</p>';
    if (warns.length) {
      /* 발행 전 검사 경고는 뒤에 붙는 기술 내용(검사 항목 이름 등)을 작은 글씨로 내린다(초보자는 앞 문장만 읽으면 되게) */
      var wli = function (w) {
        var tx = String(w.text), cut = w.check ? tx.indexOf(' (') : -1;
        var body = cut > 0 ? esc(tx.slice(0, cut)) + ' <span class="muted small">' + esc(tx.slice(cut + 1)) + '</span>' : esc(tx);
        return '<li>' + (w.level === 'warn' || w.level === 'error' ? '⚠ ' : 'ⓘ ') + body + '</li>';
      };
      h += '<ul class="notes">' + warns.slice(0, 2).map(wli).join('') + '</ul>';
      if (warns.length > 2) h += details('warns', '알림 ' + (warns.length - 2) + '건 더', '<ul class="notes">' + warns.slice(2).map(wli).join('') + '</ul>');
    }
    h += '</section>';

    h += installHint();

    /* 1-0. 가장 최근 거래일에 시장이 크게 움직였으면 뉴스로 가는 한 줄 */
    try {
      var nd = isObj(news) ? arr(news.days).filter(isObj)[0] : null;
      if (nd && nd.big) {
        var bigM = arr(nd.moves).filter(function (m) { return isObj(m) && m.x >= 2; }).map(function (m) { return esc(m.name || '') + ' ' + sgn(m.chg) + esc(m.unit || ''); });
        h += '<a class="newsline" href="#/news"><span>' + esc(nd.date || '') + ' 시장이 평소보다 크게 움직였습니다' + (bigM.length ? ' (' + bigM.join(', ') + ')' : '') + '</span><b>뉴스 보기 ›</b></a>';
      }
    } catch (e) { if (window.console && console.warn) console.warn('newsline', e); }

    /* 중요도 순서(2026-12-08 Hee): 검증이 좋은 바닥·고점 확률 → 달라진 점(있을 때) → 종목 → 시장 전망(검증 약함) → 지표.
       검증이 약하거나 없는 것은 아래로, 흐리게(.refonly). 크기는 키우지 않는다. */
    /* 1. 지금 눈여겨볼 것 — 바닥·고점 확률 (25종목 중 대부분 과거 검증 '좋음') */
    var sitH = '';
    try { sitH = situationBlock(tk, outlook, econ, market, meta); } catch (e) { if (window.console && console.warn) console.warn('situation', e); }
    h += sitH;
    var fb = focusBlock(tk, market, { noPos: !!sitH });
    var grOn = grOnNow(isObj(econ) && econ.global_risk);          /* 검증 통과한 세계 위험 신호가 켜져 있을 때만 한 줄 */
    if (grOn.length && !sitH) fb = (fb || '') + '<p class="fext"><span class="muted">세계 위험 신호 켜짐</span> ' + grOn.map(function (it) {
      return '<a href="#/econ@gr">' + esc(it.name || it.id) + '</a>' + (grAge(it) ? ' <span class="small">' + grAge(it) + '</span>' : '') + (has(it.rate_on) && has(it.base) ? ' <span class="muted small">과거 1년 안 급락 ' + fmt(it.rate_on) + '% (평소 ' + fmt(it.base) + '%)</span>' : '');
    }).join('<span class="sep">·</span>') + '</p>';
    if (fb) h += '<section class="card lead-sec focus"><h2>지금 눈여겨볼 것</h2>' + fb + '</section>';

    /* 2. 어제와 달라진 점 — 있을 때만 위에, 없으면 맨 아래 한 줄 */
    var chgList = arr(meta && meta.changes_today).filter(has);
    if (chgList.length) h += section('어제와 달라진 점', '<ul class="plain chglist">' + chgList.map(function (x) {
      /* 'EWY 분기급 바닥 확률 …'처럼 종목으로 시작하면 그 종목의 확률 칸으로 바로 간다 */
      var m = /^([A-Z][A-Z0-9.\-]{1,6})\s/.exec(String(x)), tks = arr(tk && tk.tickers);
      var known = m && tks.some(function (t) { return isObj(t) && t.ticker === m[1]; });
      return '<li>' + (known ? '<a href="#/t/' + encodeURIComponent(m[1]) + '@both">' + esc(x) + ' ›</a>' : esc(x)) + '</li>';
    }).join('') + '</ul>');

    /* 3. 종목 (분야별 목차) */
    h += '<section class="card lead-sec"><h2>종목</h2>' + safe(function () {
      var list = arr(tk && tk.tickers).filter(isObj);
      if (!list.length) {
        return na('종목 목록 자료 없음') + '<div class="chiplinks">' + FALLBACK_TICKERS.map(function (s) {
          return '<a href="#/t/' + s + '">' + s + '</a>';
        }).join('') + '</div>';
      }
      return sectorRows(list);
    }) + '</section>';

    /* 3-1. 다가오는 일정(7일 안, 최대 4개) — 2026-12-11 Hee: 지난 일정 말고 앞으로의 일정을 빨리 */
    try { h += evHomeBlock(events, econ); } catch (e) { if (window.console && console.warn) console.warn('events', e); }

    /* 4. 시장 전망 — 예측 검증이 '평소 빈도 수준'인 카드는 흐리게 */
    try { h += outlookBlock(outlook); } catch (e) { if (window.console && console.warn) console.warn('outlook', e); }

    /* 5. 핵심 지표 */
    var sp = splitCore(market && market.cards);
    h += '<section class="card lead-sec"><h2>핵심 지표</h2>' + safe(function () {
      if (!sp.core.length) return null;
      return '<div class="mgrid">' + (SIMPLE ? simpleCards(sp.core.concat(sp.rest)).slice(0, 4) : sp.core).map(marketMini).join('') + '</div><p class="muted small tapnote">수준은 자기 과거와 견준 높낮이입니다.' + (sp.core.some(dirOk) ? ' 막대가 있는 지표는 높낮이에 따라 1년 뒤 성적이 달랐던 것으로, 오른쪽일수록 시장에 우호적(초록), 왼쪽일수록 부담(주황)입니다.' : '') + '</p>';
    }) + '</section>';

    /* 6. 그 밖의 것: 경제 한 줄과 나머지 지표를 한 칸에(2026-12-10 단순화) */
    var ecoLine = econ && has(econ.headline) ? '<p class="headline">' + esc(econ.headline) + '</p><a class="more" href="#/econ">경제 자세히 보기 ›</a>' : '';
    var restRows = sp.rest.length ? '<div class="mrows">' + sp.rest.map(marketRow).join('') + '</div><a class="more" href="#/market@rest">그 밖의 지표 모두 보기 ›</a>' : '';
    if (ecoLine || restRows) h += section('경제·그 밖의 지표', ecoLine + (ecoLine && restRows ? '<hr class="thin">' : '') + restRows, 'quiet');
    if (meta && !chgList.length) h += '<p class="muted small nochg">어제와 달라진 점: 눈에 띄는 변화 없음</p>';
    h += simpleNote();
    h += footer(meta);
    return h;
  }

  /* ---------------- 종목 ---------------- */
  function rankTable(side, rank) {
    var rows = arr(rank).filter(isObj);
    if (!rows.length) return null;
    var seen = {}, dupZone = false;
    rows.forEach(function (r) { if (r.rank != null && has(r.price)) { if (seen[r.price]) dupZone = true; seen[r.price] = 1; } });
    var body = rows.map(function (r) {
      var isRest = r.rank == null;
      var label = isRest ? '나머지' : esc(r.rank) + '순위';
      var when = has(r.when) ? brk(r.when) : (isRest ? '' : '–');
      if (has(r.when_detail)) when += '<small>' + brk(r.when_detail) + '</small>';
      var priceTxt = has(r.price) ? (isRest && r.price === '나머지' ? '<span class="muted">그 밖의 경우</span>' : brk(r.price)) : '–';
      /* 2026-12-10 Hee "SOXL 분기 바닥 후보 2·3순위 가격이 같다": 후보 칸은 가격대×시점이라 같은 가격대가 시점만 달리 두 번 나올 수 있다.
         가격대 이름 대신 그 후보 안의 가운데 가격을 크게, 가격대는 작게 적는다. 이미 생긴 저점·10년 뒤 미확정·끝이 열린 가격대(미만·이상)는 그대로. */
      if (!isRest && !r.held && !r.unconfirmed && typeof r.price_med === 'number' && /\$/.test(String(r.price || '')) && !/미만|이상/.test(String(r.price))) {
        priceTxt = '약 ' + fmt(r.price_med) + '<small>' + brk(r.price) + ' 가격대</small>';
      }
      var p = typeof r.prob === 'number' ? r.prob : null;
      return '<tr class="' + (isRest ? 'rest' : '') + '">' +
        '<th scope="row">' + label + '</th>' +
        '<td class="pr">' + priceTxt + '' + '</td>' +
        '<td class="wh">' + when + '</td>' +
        '<td class="pb"><span class="pbar" style="--w:' + (p == null ? 0 : Math.max(0, Math.min(100, p))) + '%"></span><b>' + pct(r.prob) + '</b></td></tr>';
    }).join('');
    return '<div class="tw"><table class="rank" aria-label="' + side + ' 순위"><thead><tr><th scope="col"></th><th scope="col">가격</th><th scope="col">시점</th><th scope="col" class="num">확률</th></tr></thead><tbody>' + body + '</tbody></table></div>' +
      (typeof rows[0].prob === 'number' && rows[0].prob < 20 ? '<p class="muted small">1순위도 ' + pct(rows[0].prob) + '뿐입니다. 여기로 간다는 예상이 아니라, 잘게 나눈 칸 가운데 그나마 큰 칸입니다' +
        (rows.some(function (r) { return /이상|미만/.test(String(r.price)); }) ? '(‘이상’·‘미만’은 끝이 열린 넓은 칸이라 크게 나올 수 있음)' : '') + '. 가격은 아래 ‘자세히’의 50% 구간으로 보세요.</p>' : '') +
      (dupZone ? '<p class="muted small">가격대가 같은 후보는 시점이 다른 경우입니다.</p>' : '');
  }
  function range80(p) {
    if (!(Array.isArray(p) && p.length >= 2 && has(p[0]) && has(p[1]))) return null;
    /* 2026-12-10: 지금 저점이 그대로 바닥일 몫이 커서 50% 구간이 한 점이 되면 '45.2 ~ 45.2' 대신 한 숫자만 */
    return p[0] === p[1] ? fmt(p[0]) + ' <small class="muted">(지금 저점 그대로)</small>' : fmt(p[0]) + ' ~ ' + fmt(p[1]);
  }
  // 범위: 50% 구간을 먼저, 80% 구간은 옆에 작게 (2026-12 검토 B5-3)
  /* hit: 바닥 핵심 범위의 과거 적중(2026-12-10 Hee "범위가 너무 넓어", docs/range_narrow_plan.md) */
  function rangeItem(label, p50, p80, hit) {
    var a = range80(p50), b = range80(p80);
    /* 2026-12-10 점검: '새 저점' 50% 구간(가장 짧은 구간)이 80% 구간(10~90% 자리)보다 위로 튀어나오는 종목이 많았다.
       80%가 50%를 다 담지 못하면 숫자끼리 어긋나 보이니 옆의 80%는 적지 않는다 */
    if (a && b && !(p80[0] <= p50[0] && p80[1] >= p50[1])) b = null;
    var h = isObj(hit) && has(hit.hit) ? ' <small class="muted">과거 적중 ' + esc(hit.hit) + '%</small>' : '';
    if (a) return lineItem(label + ' 50% 구간', a + h + (b ? ' <small class="muted">(80%: ' + b + ')</small>' : ''));
    return lineItem(label + ' 80% 구간', b);
  }
  function lineItem(label, val) { return has(val) ? '<div><dt>' + label + '</dt><dd>' + val + '</dd></div>' : ''; }

  function bottomBlock(b, kind) {
    if (!isObj(b)) return na();
    var h = rankTable('바닥', b.rank) || na('바닥 순위 자료 없음');
    var li = '';
    li += rangeItem('바닥 가격', b.p50_price, b.p80_price, b.p50_hit);
    li += rangeItem('새 저점이 나온다면 가격', b.newlow_p50_price, b.newlow_p80_price, b.newlow_p50_hit);
    li += lineItem('새 저점 시점 80% 구간', has(b.newlow_p80_when) ? brk(b.newlow_p80_when) : null);
    li += lineItem('새 저점 시점 중앙', has(b.newlow_median_when) ? esc(b.newlow_median_when) : null);
    li += lineItem('바닥 확정 시점 80% 구간', has(b.confirm_p80_when) ? brk(b.confirm_p80_when) : null);
    /* 순위 표만 펼쳐 두고, 가격·시점 범위 숫자는 접는다(2026-12-09 단순하게) */
    var more = li ? '<dl class="kv facts">' + li + '</dl>' : '';
    more += byDate(b.by_date, kind === 'big' ? '대바닥' : '바닥');
    if (has(b.p80_when)) {
      li = lineItem((kind === 'big' ? '대바닥' : '바닥') + ' 시점 80% 구간', brk(b.p80_when));
      if (has(b.median_price)) li += lineItem('중앙값', fmt(b.median_price) + (has(b.median_when) ? ' (' + esc(b.median_when) + ')' : ''));
      more += '<dl class="kv facts">' + li + '</dl>';
    }
    if (more) h += subFold('bmore', '가격·시점 범위 자세히', more);
    return h;
  }
  function byDate(rows, word) {
    var bd = arr(rows).filter(function (x) { return isObj(x) && has(x.date); });
    if (!bd.length) return '';
    return '<h4>날짜별: 그때까지 ' + word + '이 형성됐을 확률</h4><ul class="bars">' + bd.map(function (x) {
      var p = typeof x.p === 'number' ? Math.max(0, Math.min(100, x.p)) : 0;
      return '<li><span class="bl">' + esc(x.date) + '</span><span class="bt"><span style="width:' + p + '%"></span></span><b>' + pct(x.p) + '</b></li>';
    }).join('') + '</ul>';
  }
  function topBlock(tp) {
    if (!isObj(tp)) return na();
    var h = rankTable('고점', tp.rank) || na('고점 순위 자료 없음');
    var li = '';
    li += rangeItem('고점 가격', tp.p50_price, tp.p80_price);
    li += lineItem('고점 시점 80% 구간', has(tp.p80_when) ? brk(tp.p80_when) : null);
    if (has(tp.median_price) || has(tp.median_when)) {
      li += lineItem('중앙값', fmt(tp.median_price) + (has(tp.median_when) ? ' (' + esc(tp.median_when) + ')' : ''));
    }
    if (has(tp.p_above_prior_top)) li += lineItem('다음 고점이 직전 고점' + (has(tp.prior_top) ? '(' + fmt(tp.prior_top) + ')' : '') + '보다 높을 확률 <small class="muted">(몇 년 뒤일 수도 있음)</small>', pct(tp.p_above_prior_top));
    if (has(tp.p_ge_prior)) li += lineItem('직전 대고점 이상일 확률', pct(tp.p_ge_prior));
    if (has(tp.p_below_now)) li += lineItem('다음 고점이 지금 가격보다 낮을 확률', pct(tp.p_below_now));
    var more = (li ? '<dl class="kv facts">' + li + '</dl>' : '') + byDate(tp.by_date, '대고점');
    if (has(tp.pooled_note)) h += '<p class="small">' + esc(tp.pooled_note) + '</p>';     /* 외부 검토 2차 6번: 판단값 대신 여러 지수 기록 */
    if (more) h += subFold('tmore', '가격·시점 범위 자세히', more);
    return h;
  }

  function fairBlock(f, price) {
    if (!isObj(f)) return null;
    var h = '';
    var lo = f.lo, mid = f.mid, hi = f.hi;
    if ([lo, mid, hi].every(function (v) { return typeof v === 'number' && v > 0; })) {
      var pts = [lo, hi].concat(typeof price === 'number' && price > 0 ? [price] : []);
      var mn = Math.min.apply(null, pts) / 1.15, mx = Math.max.apply(null, pts) * 1.15;
      var W = 340, X0 = 16, X1 = 324;
      var x = function (v) { return X0 + (Math.log(v) - Math.log(mn)) / (Math.log(mx) - Math.log(mn)) * (X1 - X0); };
      var svg = '<svg class="chart fairbar" viewBox="0 0 ' + W + ' 74" role="img" aria-label="적정가 범위와 현재가">' +
        '<line class="grid" x1="' + X0 + '" x2="' + X1 + '" y1="40" y2="40"/>' +
        '<rect class="fairrng" x="' + x(lo).toFixed(1) + '" y="33" width="' + (x(hi) - x(lo)).toFixed(1) + '" height="14" rx="3"/>' +
        '<line class="fairmid" x1="' + x(mid).toFixed(1) + '" x2="' + x(mid).toFixed(1) + '" y1="29" y2="51"/>' +
        '<text class="tick" x="' + x(lo).toFixed(1) + '" y="64" text-anchor="middle">' + fmt(lo) + '</text>' +
        '<text class="tick" x="' + x(hi).toFixed(1) + '" y="64" text-anchor="middle">' + fmt(hi) + '</text>' +
        '<text class="tick" x="' + x(mid).toFixed(1) + '" y="24" text-anchor="middle">중간 ' + fmt(mid) + '</text>';
      if (typeof price === 'number' && price > 0) {
        var px = x(price);
        svg += '<path class="nowmark" d="M' + px.toFixed(1) + ' 52 l-5 9 h10 z"/>' +
          '<text class="tick strong" x="' + px.toFixed(1) + '" y="73" text-anchor="middle">현재 ' + fmt(price) + '</text>';
      }
      svg += '</svg>';
      h += svg;
    }
    h += kv([
      ['적정가 범위', has(lo) || has(hi) ? fmt(lo) + ' ~ ' + fmt(hi) : null],
      ['중간값', has(mid) ? fmt(mid) : null],
      ['괴리율', has(f.gap_pct) ? sgn(f.gap_pct) + '%' : null],
      ['변동성 밴드', range80(f.vol_band)],
      ['방법별 차이', has(f.spread_ratio) ? '최고/최저 ' + fmt(f.spread_ratio) + '배' + (f.spread_ratio > 4 ? ' <span class="muted small">방법마다 크게 달라 이 종목의 적정가는 맞는 값으로 보기 어렵습니다</span>' : '') : null]
    ]) || '';
    h += gl('괴리율');
    if (isObj(f.methods)) {
      var rows = Object.keys(f.methods).map(function (k) { return { m: k, v: f.methods[k] }; });
      h += table([{ k: 'm', h: '방법', f: function (v) { return esc(v); } }, { k: 'v', h: '적정가', cls: 'num' }], rows) || '';
    }
    return h || null;
  }

  // 확률 칸 색칠(2D 열지도): 진할수록 닿을 가능성이 높다. 위로는 빨강, 아래로는 파랑(가격 오르내림 색 규칙).
  // 3D 그래프 대신 쓴다(Hee 2026-12-10): 돌리지 않고 읽히고, 가볍고, '최적점'처럼 보이는 봉우리를 만들지 않는다.
  function heatTd(v, side) {
    if (!has(v) || typeof v !== 'number') return '<td class="num">' + pct(v) + '</td>';
    var a = Math.max(0, Math.min(100, v)) / 100;
    return '<td class="num heat ' + (side === 'up' ? 'hu' : 'hd') + '" style="--h:' + a.toFixed(2) + '">' + pct(v) + '</td>';
  }
  function heatKey() {
    return '<p class="muted small heatkey"><span class="hsw hu"></span>위로 닿을 확률 <span class="hsw hd"></span>아래로 닿을 확률 · 색이 진할수록 가능성이 높다는 뜻이고, 언제 사고팔지 정해 주는 신호는 아닙니다.</p>' +
      '<p class="muted small">바닥 확률과 더해 100%가 되지 않습니다. 이번 하락의 바닥으로 굳은 저점도, 몇 달 뒤 새로 시작된 하락에서 다시 닿을 수 있습니다.</p>';
  }
  function ladderQ(q, price) {
    var rows = arr(q && q.ladder).filter(function (r) { return isObj(r) && typeof r.level === 'number'; });
    if (!rows.length) return null;
    rows = rows.slice().sort(function (a, b) { return b.level - a.level; });
    var body = '';
    var placed = false;
    rows.forEach(function (r) {
      if (!placed && typeof price === 'number' && r.level < price) {
        body += '<tr class="nowrow"><th scope="row">' + fmt(price) + '</th><td colspan="4">← 현재가</td></tr>';
        placed = true;
      }
      var sd = r.side === 'up' ? 'up' : 'down';
      body += '<tr><th scope="row">' + fmt(r.level) + '</th><td class="num">' + (has(r.vs_now) ? sgn(r.vs_now) + '%' : '–') + '</td>' +
        heatTd(r.p21, sd) + heatTd(r.p63, sd) + heatTd(r.p252, sd) + '</tr>';
    });
    if (!placed && typeof price === 'number') body += '<tr class="nowrow"><th scope="row">' + fmt(price) + '</th><td colspan="4">← 현재가</td></tr>';
    return '<p class="muted small">각 가격에 정해진 기간 안에 한 번이라도 닿을 확률입니다. (1개월≈21거래일, 3개월≈63거래일, 1년≈252거래일)</p>' +
      heatKey() +
      '<div class="tw"><table class="ladder"><thead><tr><th scope="col">가격</th><th scope="col" class="num">현재 대비</th><th scope="col" class="num">1개월</th><th scope="col" class="num">3개월</th><th scope="col" class="num">1년</th></tr></thead><tbody>' + body + '</tbody></table></div>';
  }
  function ladderBig(b) {
    if (!isObj(b)) return null;
    var h = '';
    var cf = arr(b.confirm).filter(isObj);
    if (cf.length) {
      seen['확인선'] = true;
      var upc = b.phase === 'up';
      h += '<h4>확인선</h4><p class="muted small">ⓘ <b>확인선</b>: ' + (upc ? '고점을 넘기 전에 이 가격까지 내려오면 대고점 확정 확률이 이렇게 오릅니다.' : '저점을 깨기 전에 이 가격을 회복하면 바닥 확정 확률이 이렇게 오릅니다.') + '</p>' +
        table([
          { k: 'level', h: '확인선 가격' },
          { k: 'p_reach', h: '먼저 닿을 확률', cls: 'num', f: pct },
          { k: 'p_hold_if_reached', h: upc ? '닿으면 고점 확정 확률' : '닿으면 바닥 확정 확률', cls: 'num', f: pct }
        ], cf) + (has(b.confirm_now) ? '<p class="muted small">지금까지의 반등 고가 ' + fmt(b.confirm_now) + '는 이미 닿아서 표에서 뺐습니다.</p>' : '');
    }
    var td = arr(b.touch_down).filter(isObj);
    if (td.length) {
      h += '<h4>아래로 닿을 확률</h4><p class="muted small">' + (b.phase === 'up' ? '다음 대바닥이 이 가격 이하일 확률입니다.' : '이번 사이클 안에 이 가격까지 내려갈 확률입니다.') + '</p>' +
        '<div class="tw"><table class="ladder"><thead><tr><th scope="col">가격</th><th scope="col" class="num">닿을 확률</th></tr></thead><tbody>' +
        td.map(function (r) { return '<tr><th scope="row">' + fmt(r.level) + '</th>' + heatTd(r.p, 'down') + '</tr>'; }).join('') +
        '</tbody></table></div>';
    }
    return h || null;
  }
  function cyclesBlock(cy) {
    var rows = arr(cy).filter(isObj);
    if (!rows.length) return null;
    var anySyn = rows.some(function (r) { return r.synthetic; });
    var h = '<ol class="cycles">' + rows.map(function (r) {
      return '<li><div class="cy1">' + (r.synthetic ? badge('합성', 'muted') + ' ' : '') +
        '<span>고점 ' + fmt(r.peak_date) + ' → 바닥 ' + fmt(r.bottom_date) + (r.bottom_confirmed === false ? ' <span class="muted">(미확정)</span>' : '') + '</span></div>' +
        '<div class="cy2">하락 <b>' + (has(r.decline) ? fmt(r.decline) + '%' : '–') + '</b> · ' + (has(r.bear_days) ? '거래일 ' + fmt(r.bear_days) + '일' : '–') + '</div>' +
        '<div class="cy2">' + (has(r.top_date)
          ? '다음 고점 ' + fmt(r.top_date) + (r.top_confirmed === false ? ' <span class="muted">(미확정)</span>' : '') + ' · 상승 <b>' + (has(r.mult) ? fmt(r.mult) + '배' : '–') + '</b> · ' + (has(r.bull_days) ? '거래일 ' + fmt(r.bull_days) + '일' : '–')
          : '<span class="muted">다음 고점 아직 없음(진행 중)</span>') + '</div></li>';
    }).join('') + '</ol>';
    if (anySyn) h += '<p class="muted small">합성: ETF 상장 전 구간을 기초지수로 재구성한 값입니다.</p>';
    return h;
  }

  /* 가격 차트: 3년 이내는 일간(종가·저가·고가), 그보다 길면 주간 종가 */
  function priceChart(t) {
    var ch = isObj(t.chart) ? t.chart : {};
    var daily = mkSrc(tsPts(ch.daily, true), true);
    var weekly = mkSrc(tsPts(ch.weekly, true), false);
    var srcs = [daily, weekly].filter(Boolean);
    if (!srcs.length) return null;
    var boxes = arr(ch.boxes).filter(function (b) { return isObj(b) && Array.isArray(b.p) && b.p[0] > 0 && b.p[1] > 0; });
    var pivots = arr(ch.pivots).filter(function (p) { return isObj(p) && p.price > 0 && !isNaN(T(p.date)); })
      .map(function (p) { return { t: T(p.date), price: p.price, type: p.type, frame: p.frame, confirmed: p.confirmed }; });
    var c = icCreate({ kind: 'price', srcs: srcs, pers: PRICE_PERS, def: '1y', unit: '', name: (t.ticker || '') + ' 가격', pivots: pivots, boxes: boxes });
    if (!c) return null;
    var hasBig = pivots.some(function (p) { return p.frame === 'big'; });
    var legend = '<p class="legend">' + (pivots.length ? '▲ 분기급 고점 · ▼ 분기급 저점' + (hasBig ? ' · ◇ 대단위급 고점 · □ 대단위급 저점' : '') +
      '<br>속이 빈 표시는 아직 확정되지 않은 꼭짓점' : '') +
      (boxes.length ? (pivots.length ? '<br>' : '') + '오른쪽 상자: 앞으로의 예상 가격 범위(50% 구간, 절반쯤 들어오는 범위)와 시점(80% 구간)' : '') +
      (!daily ? (pivots.length || boxes.length ? '<br>' : '') + '일간 자료가 없어 주간 종가로 그립니다' : '') + '</p>';
    var boxList = boxes.length ? '<ul class="facts">' + boxes.map(function (b) {
      return '<li><span class="muted">' + (b.frame === 'big' ? '대단위급 ' : '분기급 ') + (b.type === 'top' ? '고점' : b.newlow ? '새 저점이 나온다면 바닥' : '바닥') + ' 범위</span> ' +
        fmt(b.p[0]) + ' ~ ' + fmt(b.p[1]) + (has(b.when) ? ' · 시점(80% 구간) ' + esc(b.when) : '') + '</li>';
    }).join('') + '</ul>' : '';
    return c + legend + boxList;
  }

  /* 가격 위치 점수: 1 = 자기 과거 중 싼 편, 10 = 비싼 편 (사고팔 신호 아님) */
  /* hit = 과거 적중률(%): 낮은 점수였던 달이 높은 점수였던 달보다 1년 뒤 수익이 좋았던 비율. 50이면 동전 던지기 */
  /* 2026-12-15 Hee "싸다는 건 무슨 문구로 알 수 있나": 싼지 비싼지는 가격 위치로만 말한다(바닥 확률과 다름). 끊는 점은 sitTicker와 같다 */
  function posWord(n) { return typeof n !== 'number' ? '' : n <= 3 ? '싼 편' : n >= 8 ? '비싼 편' : '중간'; }
  function posPill(score, ok, btn, hit) {
    if (typeof score !== 'number') return '';
    var ht = typeof hit === 'number' ? ' · 적중 ' + fmt(hit) + '%' : '';
    var inner = '가격 위치 <b>' + fmt(score) + '</b>/10 ' + posWord(score) + ' <small>' + (ok ? '검증됨' : '참고만') + ht + '</small>';
    var cls = 'ppill ' + (ok ? 'ok' : 'ref');
    return btn ? '<button type="button" class="' + cls + '" data-act="topos" aria-label="가격 위치 ' + esc(score) + '/10, ' + (ok ? '검증됨' : '참고만') + (ht ? ', 과거 적중률 ' + esc(hit) + '%' : '') + ', 설명으로 이동">' + inner + '</button>'
      : '<span class="' + cls + '">' + inner + '</span>';
  }
  function sgnM(v) { return typeof v !== 'number' ? '–' : (v > 0 ? '+' : v < 0 ? '−' : '') + fmt(Math.abs(v)); }
  function rankWord(r) {
    if (typeof r !== 'number') return '';
    return ' <span class="muted">(자기 과거 중 ' + (r <= 50 ? '하위 ' + fmt(r) : '상위 ' + fmt(Math.round((100 - r) * 10) / 10)) + '%)</span>';
  }
  function posScale(n) {
    var cells = '';
    for (var i = 1; i <= 10; i++) cells += '<i class="' + (i === n ? 'on' : '') + '">' + (i === n ? fmt(n) : '') + '</i>';
    return '<div class="pscale" role="img" aria-label="1(쌈)부터 10(비쌈) 가운데 ' + esc(n) + '"><div class="pcells">' + cells + '</div>' +
      '<div class="pends"><span>1 쌈</span><span>10 비쌈</span></div></div>';
  }
  function bandHas(label, n) {
    var m = /^(\d+)\s*~\s*(\d+)$/.exec(String(label || ''));
    return !!m && typeof n === 'number' && n >= +m[1] && n <= +m[2];
  }
  function posBlock(sc) {
    if (!isObj(sc)) return null;
    if (typeof sc.score !== 'number') return '<p class="muted">' + esc(has(sc.reason) ? sc.reason : '자료 없음') + '</p>';
    var ok = !!sc.validated;
    var h = '<p class="phead"><b class="pnum">' + fmt(sc.score) + '<small>/10</small></b>' +
      (has(sc.label) ? ' <span class="plab">' + esc(sc.label) + '</span>' : '') + ' ' + (ok ? badge('검증됨', 'good') : badge('참고만', 'mid')) + '</p>';
    var v = isObj(sc.validation) ? sc.validation : null;
    if (v && typeof v.hit === 'number') {
      h += '<p class="phit">과거 적중률 <b>' + fmt(v.hit) + '%</b> <span class="muted small">점수가 낮았던 달이 높았던 달보다 1년 뒤 수익이 좋았던 비율입니다. 50%면 동전 던지기와 같습니다' +
        /* 2026-12-13 점검: 49%처럼 50과 거의 같은 값에 '오히려 반대'라고 적어, 아래 표(낮은 점수 쪽 평균이 더 높음)와 어긋났다 */
        (v.hit <= 45 ? '. 50%보다 뚜렷이 낮으니 과거에는 오히려 반대였습니다.' : !ok && v.hit < 55 ? '. 이 종목은 50%와 거의 같아 동전 던지기 수준입니다.' : '.') + '</span></p>';
    }
    h += posScale(sc.score);
    if (has(sc.text)) h += '<p class="sctext">' + esc(sc.text) + '</p>';
    if (SIMPLE) return h;
    /* 2026-12-10 단순화: 점수·적중률·한 줄 풀이만 펼쳐 두고, 계산 근거·점수대별 표·점수 흐름은 한 번 눌러 보게 접는다 */
    var mh = '';
    var pt = isObj(sc.parts) ? sc.parts : {};
    mh += '<ul class="facts pparts">' +
      /* 이 점수의 '적정가'는 기초지수의 추세(여러 평균의 가운데)라서, 위 '적정가와 괴리율' 칸(그 종목 가격, 8가지 방법)과 숫자가 다르다(2026-12-09 점검) */
      '<li>기초지수 추세 대비 <b>' + (typeof pt.gap_pct === 'number' ? sgnM(pt.gap_pct) + '%' : '–') + '</b>' + rankWord(pt.gap_rank) + '</li>' +
      '<li>3년 고점 대비 <b>' + (typeof pt.dd_pct === 'number' ? sgnM(pt.dd_pct) + '%' : '–') + '</b>' + rankWord(pt.dd_rank) + '</li>' +
      (typeof sc.pct === 'number' ? '<li>두 가지를 합쳐 다시 비교한 위치 <b>' + (sc.pct <= 50 ? '하위 ' + fmt(sc.pct) : '상위 ' + fmt(100 - sc.pct)) + '%</b> <span class="muted">→ ' + fmt(sc.score) + '점</span></li>' : '') + '</ul>';
    var groups = v ? arr(v.groups).filter(isObj) : [];
    if (groups.length) {
      var pc = function (x) { return typeof x === 'number' ? sgnM(Math.abs(x) >= 100 ? Math.round(x) : x) + '%' : '–'; };
      mh += '<h4>점수대별로 실제 그 뒤에는</h4>' + table([
        { k: 'label', h: '점수대', f: function (x) { return has(x) ? esc(x) : '–'; } },
        { k: 'n', h: '횟수<small>(월)</small>', cls: 'num' },
        { k: 'mean1', h: '1년 뒤 평균', cls: 'num', f: pc },
        { k: 'median1', h: '중앙', cls: 'num', f: pc },
        { k: 'up1', h: '오른 비율', cls: 'num', f: function (x) { return pct(x); } },
        { k: 'worst1', h: '나쁜 경우<small>(하위 10%)</small>', cls: 'num', f: pc },
        { k: 'mean3', h: '3년 뒤 평균', cls: 'num', f: pc }
      ], groups, { cls: 'small ptable', rowCls: function (r) { return bandHas(r.label, sc.score) ? 'nowrow' : ''; } });
      var cap = [];
      if (has(v.first)) cap.push('검증 기간 ' + esc(v.first) + '~' + esc(v.last || ''));
      if (has(v.n)) cap.push(fmt(v.n) + '개월');
      if (typeof v.p === 'number' && has(v.diff_low_high)) cap.push('낮은 점수와 높은 점수의 차이 ' + sgn(v.diff_low_high) + '%p, 우연일 가능성 ' + (v.p < 0.01 ? '1% 미만' : fmt(Math.round(v.p * 100)) + '%'));
      cap.push('색칠한 줄이 지금 점수대');
      cap.push('‘오른 비율’은 지난 기록입니다. 그대로 앞으로 오를 확률로 쓰면 과거 시험에서 종목 평소 비율보다 못 맞혔습니다');
      mh += '<p class="muted small">' + cap.join(' · ') + '</p>';
      if (sc.synthetic) mh += '<p class="muted small">ⓘ 레버리지 ETF는 기초지수로 만든 비슷한 가격 흐름으로 검증했습니다.</p>';
      /* 가격 위치 점수에만 쓰는 더 옛 구간(docs/history_ext_plan.md). 바닥 확률·적정가·차트는 원래 자료 그대로 */
      if (isObj(sc.long) && sc.long.used && has(sc.long.until)) mh += '<p class="muted small">ⓘ ' + esc(String(sc.long.until).slice(0, 4)) + '년 전은 ' + esc(sc.long.name || '') +
        '로 ' + esc(String(sc.long.start || '').slice(0, 4)) + '년까지 이어 검증했습니다' + (typeof sc.long.corr_m === 'number' ? '(겹친 기간 월별 움직임 일치도 ' + fmt(Math.round(sc.long.corr_m * 100)) + '%)' : '') + '. 이 점수에만 쓰고 다른 계산은 원래 자료 그대로입니다.</p>';
      if (!ok && has(v.reason) && String(sc.text || '').indexOf(v.reason) < 0) h += '<p class="muted small">' + esc(v.reason) + '</p>';
    }
    var hp = tsPts(sc.history);
    if (hp.length >= 2) {
      var ic = icCreate({ kind: 'pos', srcs: [mkSrc(hp, false)], pers: [['5y', '5년', 5 * YEAR], ['10y', '10년', 10 * YEAR], ['all', '전체', 0]],
        def: '10y', unit: '점', name: '가격 위치 점수', yFix: [0.5, 10.5], yTicks: [1, 5, 10], step: true });
      if (ic) mh += '<h4>점수 흐름 (월말)</h4>' + ic;
    }
    if (mh) h += subFold('posmore', '어떻게 나온 점수인지 · 점수대별 과거 결과 · 점수 흐름', mh);
    return h;
  }

  /* 과거 검증 성적표 */
  var GRADE = { '통과': 'good', '겨우 통과': 'mid', '미통과': 'warn', '참고만': 'muted', '준비 중': 'muted', '좋음': 'good', '보통': 'mid', '주의': 'warn' };
  function scorePill(sc) {
    if (!isObj(sc)) return '';
    var txt = has(sc.grade) && (sc.kind === 'own' || sc.kind === 'borrow') ? '과거 검증 ' + sc.grade + (sc.kind === 'borrow' ? ' (빌려 씀)' : '')
      : sc.kind === 'none' ? '과거 검증 없음' : sc.kind === 'pending' ? '과거 검증 준비 중' : null;
    if (!txt) return '';
    return '<a class="scpill ' + (GRADE[sc.grade] || 'muted') + '" href="#sc" data-act="toscore">' + esc(txt) + ' ›</a>';
  }
  function scoreBlock(sc, q) {
    if (!isObj(sc)) return null;
    var h = '';
    var head = (has(sc.grade) && (sc.kind === 'own' || sc.kind === 'borrow') ? badge(sc.grade, GRADE[sc.grade] || 'muted') + ' ' : '') +
      '<b>' + (has(sc.title) ? esc(sc.title) : '자료 없음') + '</b>';
    h += '<p class="schead">' + head + '</p>';
    if (has(sc.text)) h += '<p class="sctext">' + esc(sc.text) + '</p>';
    if (sc.kind === 'own' || sc.kind === 'borrow') {
      var pr = function (a) { return Array.isArray(a) && a.length >= 2 ? a : [null, null]; };
      var rows = [];
      rows.push(['바닥 확률 평균', sc.hold_pred, sc.hold_real]);
      /* 분기급 바닥 1순위는 거의 늘 '직전 저점 유지'라 위 줄과 같은 숫자가 된다 → 같으면 한 줄만(2026-12-10) */
      if (Array.isArray(sc.bottom_rank1) && !(pr(sc.bottom_rank1)[1] === sc.hold_pred && pr(sc.bottom_rank1)[0] === sc.hold_real)) rows.push(['바닥 1순위가 맞은 비율', pr(sc.bottom_rank1)[1], pr(sc.bottom_rank1)[0]]);
      if (sc.table === true) {
        /* 과거 비율(2026-12-14): 순위·가격 구간 검증은 이 숫자와 상관없어 빈 줄이 됐다 → 낮게·중간·높게 낸 날로 나눠 예측과 실제를 견준다 */
        arr(sc.calib).forEach(function (c) { if (isObj(c) && has(c.pred) && has(c.real)) rows.push([c.label, c.pred, c.real]); });
      } else {
      rows.push(['바닥 1~3순위 안에 든 비율', pr(sc.bottom_top3)[1], pr(sc.bottom_top3)[0]]);
      rows.push(['고점 1~3순위 안에 든 비율', pr(sc.top_top3)[1], pr(sc.top_top3)[0]]);
      rows.push(['바닥 80% 가격 구간' + (sc.widened ? ' (보정 전)' : '') + '에 실제 바닥이 든 비율', 80, sc.cov80_bottom]);
      }
      if (has(sc.cov80_top)) rows.push(['고점 80% 가격 구간에 실제 고점이 든 비율', 80, sc.cov80_top]);
      if (has(sc.cov80_1y)) rows.push(['1년 뒤 가격 80% 구간에 실제 가격이 든 비율', 80, sc.cov80_1y]);
      var body = rows.map(function (r) {
        var gap = typeof r[1] === 'number' && typeof r[2] === 'number' ? Math.abs(r[1] - r[2]) : null;
        return '<tr><th scope="row">' + esc(r[0]) + '</th><td class="num">' + pct(r[1]) + '</td><td class="num"><b>' + pct(r[2]) + '</b></td>' +
          '<td class="num">' + (gap == null ? '–' : '<span class="gap ' + (gap <= 5 ? 'good' : gap <= 10 ? 'mid' : 'warn') + '">' + gap + '%p</span>') + '</td></tr>';
      }).join('');
      var tbl = '<div class="tw"><table class="score"><thead><tr><th scope="col"></th><th scope="col" class="num">예측' + (sc.table === true ? '' : '<small>(구간은 목표)</small>') + '</th><th scope="col" class="num">실제</th><th scope="col" class="num">차이</th></tr></thead><tbody>' + body + '</tbody></table></div>';
      var foot = [];
      if (has(sc.n)) foot.push('표본 ' + cnt(sc.n) + '번');
      if (Array.isArray(sc.period) && has(sc.period[0])) foot.push(esc(sc.period[0]) + '~' + esc(sc.period[1] || '') + '년');
      if (has(sc.family) && sc.kind === 'borrow') foot.push(esc(sc.family) + ' 계열 값');
      if (foot.length) tbl += '<p class="muted small">' + foot.join(' · ') + ' · 차이가 작을수록 잘 맞은 것입니다.</p>';
      h += subFold('sctbl', '예측과 실제 견준 표', tbl);          // 등급과 한 줄 풀이만 펼쳐 둔다(2026-12-09 단순하게)
    }
    if (has(sc.note)) h += '<p class="muted small">' + esc(sc.note) + '</p>';
    if (isObj(q) && q.phase === 'up') h += '<p class="muted small">ⓘ 지금은 분기급 상승 파동이라, 위의 고점 확률은 이 검증을 거치지 않은 값입니다.</p>';
    return h;
  }

  function methodsQ(q) {
    if (!isObj(q)) return null;
    var m = isObj(q.methods) ? q.methods : {};
    var up = q.phase === 'up';
    var pb = isObj(up ? q.p_top_in : q.p_bottom_in) ? (up ? q.p_top_in : q.p_bottom_in) : {};
    var h = '';
    h += kv([
      [(up ? '고점' : '바닥') + ' 확률 (최종' + (pb.demoted ? ' 계산값, 참고만' : '') + ')', has(pb.value) ? pct(pb.value) : null],
      ['· 과거 비슷한 하락에서 저점이 지켜진 비율', has(pb.base) ? pct(pb.base) : null],
      ['· 경로 시뮬레이션', has(pb.path_model) ? pct(pb.path_model) : (pb.hasOwnProperty('path_model') ? '–' : null)],
      ['· 과거 같은 반등 국면의 실제 빈도', has(pb.history) ? pct(pb.history) : (pb.hasOwnProperty('history') ? '자료 부족' : null)],
      ['· 종가 기준', has(pb.close_basis) ? pct(pb.close_basis) : null]
    ]) || '';
    var pm = isObj(m.path_model) ? m.path_model : null, chh = isObj(m.cycle_history) ? m.cycle_history : null;
    h += kv([
      ['경로 시뮬레이션: 다음 고점 중앙', pm && has(pm.top_median) ? fmt(pm.top_median) + (has(pm.top_when) ? ' (' + esc(pm.top_when) + ')' : '') : null],
      ['과거 사이클' + (chh && has(chh.n_legs) ? '(' + fmt(chh.n_legs) + '개 구간)' : '') + ': 다음 고점 중앙', chh && has(chh.top_median) ? fmt(chh.top_median) + (has(chh.top_when) ? ' (' + esc(chh.top_when) + ')' : '') : null],
      ['과거 사이클 가중치', has(m.weight_cycle_history) ? fmt(m.weight_cycle_history) : null]
    ]) || '';
    if (pm && has(pm.note)) h += '<p class="muted small">' + esc(pm.note) + '</p>';
    if (isObj(q.state)) {
      var s = q.state;
      h += '<h4>현재 파동 상태</h4>' + (kv([
        ['방향', has(s.direction) ? esc(s.direction) : null],
        ['이번 상승 최고', has(s.run_high) ? fmt(s.run_high) + (has(s.run_high_date) ? ' (' + esc(s.run_high_date) + ')' : '') : null],
        ['기초지수 상승' + (has(s.since) ? ' (' + esc(s.since) + ' 저점 이후)' : ''), has(s.rise_pct) ? sgn(s.rise_pct) + '%' : null],
        ['고점 확정에 필요한 기초지수 하락', has(s.confirm_down_pct) ? '−' + fmt(Math.abs(s.confirm_down_pct)) + '%' : null],
        ['이번 조정의 고점', has(s.pull_peak) ? fmt(s.pull_peak) + (has(s.pull_peak_date) ? ' (' + esc(s.pull_peak_date) + ')' : '') : null],
        ['이번 조정의 고점 대비', has(s.pull_from_peak_pct) ? sgn(s.pull_from_peak_pct) + '%' : null],
        [has(s.leg_peak_date) || has(s.pull_peak_date) ? '최근 2년 고점' : '직전 고점', has(s.peak) ? fmt(s.peak) + (has(s.peak_date) ? ' (' + esc(s.peak_date) + ')' : '') : null],
        [has(s.pull_peak_date) ? '최근 2년 고점 대비' : '고점 대비', has(s.from_peak_pct) ? sgn(s.from_peak_pct) + '%' : null],
        ['직전 저점', has(s.prior_low) ? fmt(s.prior_low) + (has(s.prior_low_date) ? ' (' + esc(s.prior_low_date) + ')' : '') : null],
        ['저점 대비 반등', has(s.rebound_pct) ? sgn(s.rebound_pct) + '%' : null],
        ['반등 고점', has(s.rebound_high) ? fmt(s.rebound_high) + (has(s.rebound_high_date) ? ' (' + esc(s.rebound_high_date) + ')' : '') : null],
        ['고점 이후 경과', has(s.days_from_peak) ? '거래일로 ' + fmt(s.days_from_peak) + '일' : null],
        ['기초지수 낙폭', has(s.underlying_depth_pct) ? sgn(s.underlying_depth_pct) + '%' : null],
        ['바닥 확정까지 기초지수가 더 올라야 하는 폭', has(s.confirm_up_pct) ? '+' + fmt(s.confirm_up_pct) + '%' : null],
        ['과거 분기급 하락과 비교', has(s.decline_n) && has(s.decline_deeper_than) ?
          (has(s.leg_peak_date) ? '이번 하락 파동(' + esc(s.leg_peak_date) + ' 고점 대비 ' + sgn(s.leg_from_peak_pct) + '%)은 ' : has(s.pull_peak_date) ? '이번 조정(' + esc(s.pull_peak_date) + ' 고점 대비 ' + sgn(s.pull_from_peak_pct) + '%)은 ' : '') +
          '끝난 하락 ' + fmt(s.decline_n) + '번 중 ' + fmt(s.decline_deeper_than) + '번보다 깊음' : null]
      ]) || '');
    }
    return h || null;
  }
  function methodsBig(b) {
    if (!isObj(b)) return null;
    var h = '';
    var votes = arr(b.method_votes).length ? b.method_votes : (Array.isArray(b.methods) ? b.methods : []);
    votes = votes.filter(isObj);
    var scen = arr(b.scenarios).filter(isObj);
    if (votes.length) {
      var keys = [];
      votes.forEach(function (r) { Object.keys(r).forEach(function (k) { if (k !== 'method' && k !== 'name' && keys.indexOf(k) < 0) keys.push(k); }); });
      var cols = [{ k: 'method', h: '방법', f: function (v, r) { return esc(has(v) ? v : r.name); }, cls: 'wide' }]
        .concat(keys.map(function (k) { return { k: k, h: esc(k), cls: 'num' }; }));
      h += '<h4>방법별 시나리오 표 (%)</h4>' + table(cols, votes, { cls: 'votes', rowCls: function (r) { return /앙상블/.test(r.method || '') ? 'sum' : ''; } });
      var legendS = keys.map(function (k) {
        var s = scen.filter(function (x) { return typeof x.name === 'string' && x.name.indexOf(k + ' ') === 0; })[0];
        return s ? esc(s.name) : null;
      }).filter(Boolean);
      if (legendS.length) h += '<p class="muted small">' + legendS.join(' · ') + '</p>';
    }
    if (scen.length) {
      h += '<h4>시나리오</h4><ul class="scen">' + scen.map(function (s) {
        return '<li><div class="sc1"><span>' + esc(s.name || '–') + '</span><b>' + pct(s.prob) + '</b></div>' +
          '<div class="sc2">바닥 ' + fmt(s.bottom_med) + (has(s.bottom_when) ? ' (' + esc(s.bottom_when) + ')' : '') +
          ' → 고점 ' + fmt(s.top_med) + (has(s.top_when) ? ' (' + esc(s.top_when) + ')' : '') + '</div></li>';
      }).join('') + '</ul>';
      var sub = arr(b.sub_scenarios).filter(isObj);
      if (sub.length) {
        h += '<details class="synthd"><summary>세부 분류 보기 (S1~S3를 더 잘게 나눈 것)</summary><ul class="scen">' + sub.map(function (s) {
          return '<li><div class="sc1"><span>' + esc(s.name || '–') + '</span><b>' + pct(s.prob) + '</b></div>' +
            '<div class="sc2">바닥 ' + fmt(s.bottom_med) + (has(s.bottom_when) ? ' (' + esc(s.bottom_when) + ')' : '') +
            ' → 고점 ' + fmt(s.top_med) + (has(s.top_when) ? ' (' + esc(s.top_when) + ')' : '') + '</div></li>';
        }).join('') + '</ul><p class="muted small">위 S1~S4 안을 다시 나눈 값이라 따로 더하면 100이 넘습니다. S1 = H + N1, S2 = N2 + N3, S3 = N4 + N5.</p></details>';
      }
    }
    var sens = arr(b.sensitivity).filter(isObj);
    if (sens.length && b.generic) {
      h += '<h4>민감도: 대사이클 기준 폭 d를 ±5%p 바꾸면</h4>' + table([
        { k: 'variant', h: '기준 폭', f: function (v) { return esc(v); } },
        { k: 'state', h: '그 기준의 지금 상태', f: function (v) { return esc(v); }, cls: 'wide' },
        { k: 'p_hold', h: '이미 형성 확률', cls: 'num', f: pct },
        { k: 'next_med', h: '다음 극점 중앙', cls: 'num' }
      ], sens, { rowCls: function (r) { return /기준/.test(r.variant || '') ? 'sum' : ''; } });
      if (has(b.n_cycles_since_1990)) h += '<p class="muted small">1990년 이후 대사이클 ' + fmt(b.n_cycles_since_1990) + '회 (상장 전은 기초지수로 합성). 표본이 적어 검증이 약합니다.</p>';
    } else if (sens.length) {
      h += '<h4>민감도: 가정을 바꾸면</h4>' + table([
        { k: 'variant', h: '바꾼 가정', f: function (v) { return esc(v); }, cls: 'wide' },
        { k: 'p_hold', h: '저점 유지 확률', cls: 'num', f: pct },
        { k: 'top_med', h: '대고점 중앙', cls: 'num' }
      ], sens, { rowCls: function (r) { return r.variant === '기준' ? 'sum' : ''; } });
    }
    if (isObj(b.assumptions)) {
      var a = b.assumptions;
      h += '<h4>가정</h4>' + (kv([
        ['펀더멘털 시나리오 비중 F', Array.isArray(a.F) ? a.F.map(fmt).join(', ') : null],
        ['침체 확률', has(a.p_rec) ? fmt(a.p_rec) : null],
        ['최상단 구간의 저점 유지 비중', has(a.hold_share_of_top_bin) ? fmt(a.hold_share_of_top_bin) : null],
        ['판단값', has(a.preset) ? esc(a.preset) : null]
      ]) || '');
    }
    return h || null;
  }

  function bigSource(t, info, meta) {
    var sel = currentPreset(info, meta);
    var name = presetName(info, sel);
    if (isObj(t.presets) && isObj(t.presets[sel])) {
      return { d: t.presets[sel], note: '가정: ' + esc(name) };
    }
    var note = '가정: ' + esc(presetName(info, presetList(info).filter(function (p) { return p['default']; }).map(function (p) { return p.id; })[0] || sel));
    if (!isDefaultPreset(info, sel)) {
      note = '선택한 가정 "' + esc(name) + '"의 계산값이 아직 없어 기본값을 표시합니다';
    }
    return { d: t.big, note: note };
  }

  /* 파동 방향: 대단위급 SOXL처럼 phase가 비어 있으면 바닥 확률만 있는 것으로 하락 중이라 본다 */
  function phaseOf(fd) {
    if (!isObj(fd)) return null;
    if (has(fd.phase)) return fd.phase;
    if (isObj(fd.p_bottom_in) && !isObj(fd.p_top_in)) return 'down';
    if (isObj(fd.p_top_in) && !isObj(fd.p_bottom_in)) return 'up';
    return null;
  }
  /* 2026-12-10 Hee "큰 틀을 고정하고 정보가 모두 나오게": 분기급·대단위급을 한 칸에 나란히. 버튼과 상관없이 늘 같은 모양 */
  /* 2026-12-10 Hee: 분기급·대단위급 각각 고점·바닥이 다 필요 → 2×2 고정 칸(열: 분기급·대단위급, 줄: 고점·바닥).
     지금 파동 쪽(하락이면 바닥, 상승이면 고점)은 '이미 생겼을 확률', 반대쪽은 '다음 예상 범위(50%)' */
  function cellCur(fd, kind, up) {
    var pin = isObj(up ? fd.p_top_in : fd.p_bottom_in) ? (up ? fd.p_top_in : fd.p_bottom_in) : {};
    var p = pin.value, demoted = pin.demoted === true, base = demoted && has(pin.base) ? pin.base : null;
    var tb = isObj(pin.table) && pin.table.used === true;   /* 신뢰도 높이기 3차: 지금 위치의 과거 비율(검증 통과) */
    var num, lab, bdg = '';
    if (demoted && base != null) { num = pct(base); lab = '이미 생겼을 확률'; bdg = badge(tb ? '과거 비율' : '과거 평균', tb ? 'good' : 'muted'); if (tb && fd.small_sample) lab += '<br><small>10%p쯤 어긋날 수 있음</small>'; }
    else if (demoted && pin.near_low === true) { num = '낮음'; lab = '이미 생겼을 가능성<br><small>새 저점 근처</small>'; }   /* 깊은 조정의 새 저점 근처: 믿을 숫자가 없다(2026-12-14) */
    else if (demoted) { num = '–'; lab = up && kind === 'q' ? '아직 오르는 중' : '과거 시험을 통과하지 못해<br>적지 않음'; }
    else {
      num = has(p) ? pct(p) : '–'; lab = '이미 생겼을 확률';
      if (kind === 'q' && tb) bdg = badge('과거 비율', 'good');
      /* 2026-12-23 Hee "하루 등락에 오르락내리락": 큰 숫자는 오늘 값과 어제까지의 값을 반씩 섞은 것. 섞느라 늦는 부분을 숨기지 않게 오늘 값도 적는다 */
      if (kind === 'q' && tb && has(pin.table.day)) lab += '<br><small class="daynow">오늘 가격만 보면 ' + pct(pin.table.day) + '</small>';
      if (kind === 'big') bdg = badge('참고만', 'muted');
      if (fd.small_sample) bdg += badge('표본 적음', 'warn');
    }
    return '<div class="gcell cur"><p class="bnum">' + num + '</p><p class="blab">' + lab + '</p>' + (bdg ? '<p class="badges">' + bdg + '</p>' : '') + '</div>';
  }
  function cellNext(fd, up) {
    var side = isObj(up ? fd.bottom : fd.top) ? (up ? fd.bottom : fd.top) : {};
    var r = arr(side.p50_price).length === 2 ? side.p50_price : arr(side.p80_price).length === 2 ? side.p80_price : null;
    var w = has(side.median_when) ? side.median_when : has(side.newlow_median_when) ? side.newlow_median_when : null;
    return '<div class="gcell nxt"><p class="brng">' + (r ? fmt(r[0]) + '~' + fmt(r[1]) : '–') + '</p><p class="blab">다음 가격 범위' + (r && side.p50_price !== r ? '(80%)' : '') + '</p>' +
      (w ? '<p class="blab small">' + esc(String(w).replace(/\s*(상순|중순|하순)$/, '')) + '쯤</p>' : '') + '</div>';
  }
  function gridCol(fd, kind) {
    /* 한 열의 세 칸: 방향, 고점, 바닥 */
    if (!isObj(fd)) { var none = '<div class="gcell"><p class="blab">' + (kind === 'big' ? '계산 준비 중' : '자료 없음') + '</p></div>'; return ['<div class="gcell"></div>', none, '<div class="gcell"></div>']; }
    var ph = phaseOf(fd), up = ph === 'up', st = isObj(fd.state) ? fd.state : {};
    var tag = kind === 'q' && st.forced === true ? '조정 중' : ph ? (up ? '상승 중' : '하락 중') : '';
    return ['<div class="gcell">' + (tag ? '<p class="phase ' + (up ? 'pup' : 'pdown') + '">' + tag + '</p>' : '') + '</div>',
      up ? cellCur(fd, kind, true) : cellNext(fd, false),
      up ? cellNext(fd, true) : cellCur(fd, kind, false)];
  }
  function bothBlock(t, info, meta) {
    var q = isObj(t.quarterly) ? t.quarterly : null;
    var src = bigSource(t, info, meta), b = isObj(src.d) ? src.d : null;
    var cq = gridCol(q, 'q'), cb = gridCol(b, 'big');
    var h = '<section class="card bothcard" id="both" aria-label="분기급과 대단위급의 고점과 바닥"><div class="fgrid">' +
      '<div></div><p class="bname">분기급<br><small class="muted">몇 주~몇 달</small></p><p class="bname refonly">대단위급<br><small class="muted">1~5년</small></p>' +
      '<div></div>' + cq[0] + cb[0].replace('class="gcell', 'class="gcell refonly') +
      '<p class="grow">고점</p>' + cq[1] + cb[1].replace('class="gcell', 'class="gcell refonly') +
      '<p class="grow">바닥</p>' + cq[2] + cb[2].replace('class="gcell', 'class="gcell refonly') + '</div>';
    var pq = q ? phaseOf(q) : null, pb = b ? phaseOf(b) : null;
    if (pq && pb) {
      var qd = pq !== 'up' ? '내려오는 중' : '오르는 중', bd = pb !== 'up' ? '내려오는 흐름' : '오르는 흐름';
      h += '<p class="muted small center bsum">' + ((pq === 'up') !== (pb === 'up') ? '짧게 보면 ' + qd + ', 길게 보면 ' + bd + '입니다. 서로 틀린 게 아니라 보는 기간이 다릅니다.'
        : '짧게 봐도 길게 봐도 ' + bd + '입니다.') + '</p>';
    }
    h += '<p class="muted small center">지금 파동 쪽은 확률, 반대쪽은 다음 가격 범위(절반 확률로 들어올 구간)입니다. ' +
      '바닥 확률은 이번 하락이 끝났는지를 보는 숫자라 <b>싸다는 뜻이 아닙니다</b>. ' + (isObj(t.score) && t.score.validated === true ? '싼지 비싼지는 위의 ‘가격 위치’(1 싼 편 ~ 10 비싼 편)로 봅니다.' : '') + '</p>';
    if (b && isObj(b.top) && has(b.top.pooled_note) && pb !== 'up') h += '<p class="muted small center refonly">대단위급 ' + esc(b.top.pooled_note) + '</p>';
    return h + '</section>';
  }

  function heroBlock(fd, kind, sc, pos, noHero) {
    var up = phaseOf(fd) === 'up';
    var p = up ? get(fd, 'p_top_in.value') : get(fd, 'p_bottom_in.value');
    var pin = isObj(up ? fd.p_top_in : fd.p_bottom_in) ? (up ? fd.p_top_in : fd.p_bottom_in) : {};
    var demoted = pin.demoted === true, base = demoted && has(pin.base) ? pin.base : null;   /* 대단위급(SOXL)도 검증 미통과면 과거 비율(외부 검토 2차 6번) */
    var ptb = isObj(pin.table) ? pin.table : null, tbUsed = !!(ptb && ptb.used === true);
    var near = demoted && !up && pin.near_low === true;      /* 깊은 조정의 새 저점 근처: 과거 비율도 과거 평균도 큰 숫자로 쓰지 않는다(2026-12-14) */
    var calcWhy = near ? '이 위치에서는 검증된 숫자가 없어 참고만 합니다' : tbUsed ? '과거와 견줘 검증된 적이 없어 참고만 합니다' : base != null ? '과거에 늘 평균만 말하는 것보다 낫지 않아 크게 보이지 않습니다' : up ? '상승 중 고점 확률은 과거 검증을 거친 적이 없습니다' : '검증할 긴 과거 자료가 없습니다';
    var st = isObj(fd.state) ? fd.state : {};
    var forced = kind === 'q' && st.forced === true;
    var tag = null;
    if (kind === 'big' && phaseOf(fd)) tag = up ? '대단위급 상승 중' : '대단위급 하락 중';
    else if (kind === 'q' && (has(fd.phase) || forced)) tag = forced ? '고점 대비 조정 중' : up ? '분기급 상승 중' : '분기급 하락 중';
    var badges = '';
    if (fd.small_sample) badges += badge('검증 표본 적음', 'warn');
    if (fd.uncertain) badges += badge('불확실성 큼', 'warn');
    var h;
    if (demoted) {
      /* 구별력 검증 미통과·검증 없음(2026-12-09): 큰 숫자는 과거 평균, 계산값은 작게 '참고만' */
      h = '<div class="hero">' + (tag ? '<p class="phase ' + (up ? 'pup' : 'pdown') + '">' + tag + '</p>' : '') +
        (base != null ? '<p class="hero-label">' + esc(pin.base_label || '과거 비슷한 하락에서 저점이 지켜진 비율') + '</p><p class="hero-num">' + pct(base) + '</p><p class="badges">' + badge(tbUsed ? '과거 비율' : '과거 평균', tbUsed ? 'good' : 'muted') + '</p>'
          : near ? '<p class="hero-label">바닥이 이미 생겼을 가능성</p><p class="hero-num">낮음</p><p class="badges">' + badge('새 저점 근처', 'muted') + badge('참고만', 'muted') + '</p>'
          : '<p class="hero-label">' + (up ? '고점' : '바닥') + ' 확률은 검증되지 않아 참고만</p>') +
        '<p class="muted small center refonly">' + (tbUsed ? '경로 계산값 ' : '지금 상황에 맞춘 계산값 ') + (has(p) ? pct(p) : '–') + ' · ' + calcWhy + '</p>' +
        (has(pin.base_note) ? '<p class="muted small center">' + esc(pin.base_note) + '</p>' : '') + '</div>';
    } else {
      h = '<div class="hero' + (kind === 'big' ? ' refonly' : '') + '">' + (tag ? '<p class="phase ' + (up ? 'pup' : 'pdown') + '">' + tag + '</p>' : '') +
        '<p class="hero-label">' + (up ? '고점이 이미 형성됐을 확률' : '바닥이 이미 형성됐을 확률') +
        (kind === 'big' ? ' <span class="muted">(' + (up ? '대고점' : '대바닥') + ' 기준 · 참고만)</span>' : '') + '</p>' +
        '<p class="hero-num">' + (has(p) ? pct(p) : '–') + '</p>' + (badges ? '<p class="badges">' + badges + '</p>' : '') + '</div>';
    }
    /* 큰 숫자는 위의 나란히 칸(bothBlock)이 보여 주므로, 여기서는 그 숫자의 설명만 남긴다 */
    if (noHero) h = '<p class="dethead">' + (kind === 'big' ? '대단위급' : '분기급') + ' 자세히 · ' + (near ? '바닥이 이미 생겼을 가능성 낮음 (새 저점 근처)</p>' : (up ? (kind === 'big' ? '대고점' : '고점') : (kind === 'big' ? '대바닥' : '바닥')) + ' 확률 ' +
      (demoted ? (base != null ? pct(base) + (tbUsed ? ' (과거 비율)' : ' (과거 평균)') : '없음') : (has(p) ? pct(p) + (tbUsed ? ' (과거 비율)' : '') : '–')) + '</p>') +
      /* 2026-12-22: 시험을 통과하지 못한 계산값은 여기 세우지 않는다('방법별 결과' 칸에는 그대로 있음) */
      (demoted ? (base == null && !near ? '<p class="muted small center">' + (up ? '고점 확률은 과거 시험을 하지 못해 적지 않습니다.' : '과거 시험을 통과하지 못해 확률을 적지 않습니다.') + '</p>' : '') +
        (tbUsed && has(pin.base_note) ? '<p class="muted small center">' + esc(pin.base_note) + '</p>' : '') : '');
    if (kind === 'big' && isObj(fd.extreme) && has(fd.extreme.price)) {
      h += '<p class="state">' + (up ? '지금까지 최고 ' : '지금까지 최저 ') + fmt(fd.extreme.price) + (has(fd.extreme.date) ? ' (' + esc(fd.extreme.date) + ')' : '') + '</p>';
      if (has(fd.d)) h += '<p class="muted small center">기준: ' + (up ? '고점에서 ' + Math.round(fd.d * 100) + '% 떨어지면 대고점 확정'
        : '저점에서 ' + fmt(Math.round(100 / (1 - fd.d)) / 100) + '배 오르면 대바닥 확정') + '</p>';
      if (isObj(fd.d_range) && has(fd.d_range.p_lo) && !demoted) h += '<p class="muted small center">기준 폭을 ±5%p 바꾸면 ' + pct(fd.d_range.p_lo) + '~' + pct(fd.d_range.p_hi) + '</p>';
    }
    if (kind === 'big') h += gl(up ? '대고점' : '대바닥');
    if (kind === 'q') {
      var parts = [];
      if (up) {
        if (has(st.run_high)) parts.push('이번 상승 최고 ' + fmt(st.run_high) + (has(st.run_high_date) ? ' (' + esc(st.run_high_date) + ')' : ''));
        if (has(st.rise_pct)) parts.push('기초지수 저점 대비 ' + sgn(st.rise_pct) + '%');
      } else {
        /* 2026-12-14 점검: 조정 중인데 '고점'(최근 2년 고점)이 이번 조정이 시작된 고점과 다르면(EWY: 2년 고점 대비 -36%, 이번 조정은 -8%) 이번 조정의 고점으로 적는다 */
        var pull = has(st.pull_peak) && has(st.pull_from_peak_pct);
        if (pull) parts.push('이번 조정의 고점 ' + fmt(st.pull_peak) + ' 대비 ' + sgn(st.pull_from_peak_pct) + '%');
        else if (has(st.peak) && has(st.from_peak_pct)) parts.push('고점 ' + fmt(st.peak) + ' 대비 ' + sgn(st.from_peak_pct) + '%');
        if (has(st.prior_low) && has(st.rebound_pct)) parts.push((pull ? '조정 저점 ' : '직전 저점 ') + fmt(st.prior_low) + ' 대비 ' + sgn(st.rebound_pct) + '%');
        if (pull && has(st.peak) && has(st.from_peak_pct)) parts.push('<span class="muted">최근 2년 고점 ' + fmt(st.peak) + ' 대비 ' + sgn(st.from_peak_pct) + '%</span>');
      }
      if (parts.length) h += '<p class="state">' + parts.join(' · ') + '</p>';
      if (has(st.direction)) h += '<p class="muted small center">' + esc(st.direction) + '</p>';
      if (!up && has(st.down_confirm_p)) h += '<p class="muted small center">과거에 고점에서 이만큼 내려온 조정 가운데 분기급 하락으로 이어진 비율 ' + pct(st.down_confirm_p) + '</p>';
      /* 이 확률(몇 주~몇 달 파동)과 가격 위치(긴 과거와 견준 수준)는 보는 기간이 다르다는 점을 밝힌다 */
      var scn = isObj(pos) && typeof pos.score === 'number' ? pos.score : null;
      h += '<p class="muted small center">' + (tbUsed && !demoted && !up ? (forced
          ? '고점에서 내려온 조정 중입니다. 과거에 지금과 같은 위치(조정 저점에서 전고점까지 ' + (has(ptb.x_pct) ? fmt(ptb.x_pct) + '% ' : '') + '되돌아온 상태' + (ptb.split === true ? ', 조정 깊이도 비슷한 경우' : '') + ')였던 날들 가운데 그 저점이 깨지지 않고 전고점을 되찾은 비율입니다. 얼마나 되돌아왔는지만 보고 낸 숫자라 조정이 끝났는지를 미리 알려 주지는 않고, 새 저점을 찍으면 다시 낮아집니다.'
          : '과거에 지금과 같은 위치(저점에서 확정선까지 ' + (has(ptb.x_pct) ? fmt(ptb.x_pct) + '% ' : '') + '올라온 상태)였던 날들 가운데 그 저점이 끝내 바닥으로 남은 비율입니다. 얼마나 올라왔는지만 보고 낸 숫자라 바닥을 미리 알려 주지는 않고, 새 저점을 찍으면 다시 낮아집니다.') + (has(ptb.day) ? ' 하루 등락에 덜 흔들리도록 오늘 값과 어제까지의 값을 반씩 섞었습니다(오늘 가격만 보면 ' + pct(ptb.day) + '). 새 저점을 찍으면 그날부터 새로 셉니다.' : '') + (ptb.capped ? ' 90%를 넘는 값은 90%로 보여 줍니다.' : '')
        : near ? '고점에서 깊이 내려온 조정에서 새 저점 근처에 있습니다' + (ptb && has(ptb.x_pct) ? '(조정 저점에서 전고점까지 ' + fmt(ptb.x_pct) + '% 되돌아옴)' : '') + '. 과거에 이런 위치에서 그 저점이 그대로 지켜진 경우는 적었습니다(대략 10번에 1~3번). 이 위치는 과거 검증에서 숫자가 실제와 10%p 넘게 어긋난 칸이 있어 큰 숫자를 싣지 않습니다' +
          (ptb && has(ptb.value) ? '(같은 위치의 과거 비율로는 ' + pct(ptb.value) + ')' : '') + '. 전고점 쪽으로 20% 넘게 되돌아오면 과거 비율을 다시 보여 줍니다.'
        : demoted && base != null ? '과거 비슷한 하락(저점에서 처음 반등했을 때)에서 그 저점이 끝내 바닥으로 남은 비율입니다. 지금 이 종목 상황을 따로 따진 숫자는 아닙니다.'
        : up ? '이번 상승의 최고가가 고점으로 굳었을 가능성입니다.'
        : '직전 저점' + (has(st.prior_low) ? '(' + fmt(st.prior_low) + ')' : '') + '이 이번 하락의 바닥으로 굳었을 가능성입니다.') +
        ' 짧으면 몇 주, 길면 몇 년 가는 파동을 보는 숫자이고, 싸다는 뜻은 아닙니다.</p>';
      if (!demoted && has(p) && scn != null && p >= 60 && (up ? scn <= 3 : scn >= 8)) {
        h += '<p class="small center">' + (up
          ? '가격 위치는 낮은 편(' + fmt(scn) + '/10)인데 고점 확률이 높게 나옵니다. 낮은 수준에서 생긴 반등이 끝났을 가능성이 높다는 뜻이라 서로 어긋나지 않습니다.'
          : '가격 위치는 높은 편(' + fmt(scn) + '/10)인데 바닥 확률도 높게 나옵니다. 비싼 수준에서 생긴 작은 조정이 끝났을 가능성이 높다는 뜻이라 서로 어긋나지 않습니다.') + '</p>';
      }
      var pill = SIMPLE || near ? '' : scorePill(sc);
      if (pill) h += '<p class="center pillrow">' + pill + '</p>';
    }
    return h;
  }

  /* 2026-12-10 점검: 큰 숫자는 과거 평균(예: INDA 37%)인데 후보 표 1순위는 계산값(79%)이라 서로 다른 숫자로 보였다 → 표 위에 한 줄 */
  function rankNote(fd, up) {
    var pin = up ? fd.p_top_in : fd.p_bottom_in;
    if (!isObj(pin) || pin.demoted !== true) return '';
    return '<p class="muted small">표의 확률은 지금 상황에 맞춘 계산값이라 참고만 하세요' + (has(pin.base) ? '. 위 큰 숫자(' + (isObj(pin.table) && pin.table.used === true ? '과거 비율 ' : '과거 평균 ') + pct(pin.base) + ')와 다를 수 있습니다' : '') + '.</p>';
  }
  function frameBlock(t, info, meta) {
    var kind = state.frame;
    var q = isObj(t.quarterly) ? t.quarterly : null;
    var fd, h = '', top = '', bigNote = '';
    if (kind === 'big') {
      var src = bigSource(t, info, meta);
      fd = isObj(src.d) ? src.d : null;
      bigNote = fd && fd.generic ? '' : src.note;
    } else {
      fd = q;
    }
    if (!fd) {
      top += '<div class="card"><p class="na big">' + (kind === 'big' ? '대단위급 계산 준비 중' : '분기급 자료 없음') + '</p>' +
        (kind === 'big' && has(get(t, 'lines.big')) && t.lines.big !== '대단위급 계산 준비 중' ? '<p class="muted">' + esc(t.lines.big) + '</p>' : '') + '</div>';
    } else {
      top += '<div class="card herocard">' + safe(function () { return heroBlock(fd, kind, t.scorecard, t.score, true); }) +
        (kind === 'big' && bigNote ? '<p class="muted small">' + bigNote + ' · <a href="#/info@set-preset">설정에서 바꾸기</a></p>' : '') +
        (kind === 'big' && fd.generic ? '<p class="muted small">앞날 가격 흐름을 여러 번 그려 본 값과 과거 대사이클을 반반 섞은 값입니다(따로 넣은 가정 없음).</p>' : '') + '</div>';
      if (SIMPLE) {
        /* 심플: 후보 표는 그리지 않는다(예상 범위는 가격 차트 아래에 있다) */
      } else if (kind === 'big' && isObj(phaseOf(fd) === 'up' ? fd.p_top_in : fd.p_bottom_in) && (phaseOf(fd) === 'up' ? fd.p_top_in : fd.p_bottom_in).demoted === true) {
        /* 2026-12-23: 위에는 '대고점 확률 32%'(과거 비율), 바로 아래 표에는 같은 것이 47%(계산값)로 나와 한 화면이 서로 어긋나 보였다. 계산값은 다른 방법이라 밝히고 한 칸에 접는다 */
        var bu = phaseOf(fd) === 'up', bp0 = bu ? fd.p_top_in : fd.p_bottom_in;
        h += section('다른 방법으로 그려 본 후보 <small class="muted">참고만</small>', '<p class="small">위의 숫자' + (has(bp0.base) ? '(' + pct(bp0.base) + ')' : '') + '는 과거를 센 비율이고, 아래는 앞날의 가격을 여러 번 그려 본 계산입니다. 방법이 달라 답도 다르고, 과거에 맞았는지 시험을 통과하지 못했습니다.' +
          (isObj(fd.d_range) && has(fd.d_range.p_lo) ? ' 이 계산은 기준 폭만 ±5%p 바꿔도 ' + pct(fd.d_range.p_lo) + '~' + pct(fd.d_range.p_hi) + '로 움직입니다.' : '') + '</p>' +
          subFold('bigcalc1', bu ? '대고점 후보 (이번 상승)' : '대바닥 후보', safe(function () { return bu ? topBlock(fd.top) : bottomBlock(fd.bottom, kind); })) +
          subFold('bigcalc2', bu ? '다음 대바닥 후보' : '다음 대고점 후보', safe(function () { return bu ? bottomBlock(fd.bottom, kind) : topBlock(fd.top); })));
      } else if (phaseOf(fd) === 'up') {
        h += section(kind === 'big' ? '대고점 후보 (이번 상승)' : '고점 후보 (이번 상승)', rankNote(fd, true) + safe(function () { return topBlock(fd.top); }));
        h += section(kind === 'big' ? '다음 대바닥 후보' : '다음 바닥 후보', safe(function () { return bottomBlock(fd.bottom, kind); }));
      } else {
        h += section(kind === 'big' ? '대바닥 후보' : '바닥 후보', rankNote(fd, false) + safe(function () { return bottomBlock(fd.bottom, kind); }));
        h += section(kind === 'big' ? '다음 대고점 후보' : '고점 후보', safe(function () { return topBlock(fd.top); }));
      }
      if (!SIMPLE) h += gl('80% 구간');
      var rs = arr(fd.reasons).filter(has);
      if (rs.length) h += section('이유', '<ul class="plain reasons">' + rs.map(function (r) { return '<li>' + esc(r) + '</li>'; }).join('') + '</ul>');
    }
    if (kind === 'q' && !SIMPLE) {
      h += '<section class="card scorecard" id="sc"><h2>이 숫자, 과거에 얼마나 맞았나</h2>' +
        safe(function () { return scoreBlock(t.scorecard, q); }, '과거 검증 자료 없음') + '</section>';
    }
    return { top: top, rest: h };
  }
  function foldsBlock(t, info, meta) {
    var kind = state.frame;
    var q = isObj(t.quarterly) ? t.quarterly : null;
    var fd = kind === 'big' ? bigSource(t, info, meta).d : q;
    if (!isObj(fd)) fd = null;
    var price = typeof t.price === 'number' ? t.price : null;
    var folds = '';
    folds += details('fair', '적정가와 괴리율', safe(function () { return fairBlock(q && q.fair, price); }));
    folds += details('ladder', '가격대별 닿을 확률 (격자 사다리)', kind === 'big'
      ? (fd ? safe(function () { return ladderBig(fd); }) : na('대단위급 계산 준비 중'))
      : safe(function () { return ladderQ(q, price); }));
    var cyc = kind === 'big' ? (fd && fd.cycles) : (q && q.cycles);
    folds += details('cycles', kind === 'big' ? '과거 대사이클 표' : '과거 사이클 표 (분기급)', safe(function () { return cyclesBlock(cyc); }));
    folds += details('methods', '방법별 결과', kind === 'big'
      ? (fd ? safe(function () { return methodsBig(fd); }) : na('대단위급 계산 준비 중'))
      : safe(function () { return methodsQ(q); }));
    return '<div class="folds"><p class="foldcap muted small">자세한 계산 · 필요할 때만 펼쳐 보세요</p>' + folds + '</div>';
  }

  // Close verification is separate from the historical probability grade.
  function tickerCloseBadge(t, meta) {
    var q = isObj(t.close_check) ? t.close_check : null;
    var day = typeof t.asof === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(t.asof) ? t.asof : null;
    var label = '종가 미검증', detail = '대조 결과 없음', tone = 'warn';
    if (typeof t.price !== 'number' || !isFinite(t.price)) {
      detail = '표시할 종가 없음';
    } else if (!day) {
      detail = '표시 가격 기준일 없음';
    } else if (!meta || typeof meta.asof !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(meta.asof) ) {
      detail = '최신 자료 기준일 확인 불가';
    } else if (t.held === true && meta.asof !== day) {
      label = mdKo(day) + ' 값'; detail = '이번 종가나 계산을 믿을 수 없어 앞선 결과를 그대로 보여 줍니다. 다음 계산에서 다시 확인합니다';
    } else if (offline) {
      label = '저장된 종가'; tone = 'muted'; detail = '인터넷 연결 없이 보는 지난 자료';
    } else if (meta.asof !== day) {
      detail = '최신 자료와 기준일이 다름';
    } else if (q && q.primary_date === day) {
      var source = q.provider === 'alpaca_sip' ? 'Alpaca' : !q.provider || q.provider === 'nasdaq' ? '나스닥' : ({ cnbc: 'CNBC', nasdaq_chart: '나스닥 차트', tradingview: 'TradingView', stockanalysis: 'StockAnalysis' })[q.provider] || '보조 출처';
      var pair = '야후 · ' + source;
      if (q.secondary_date === day && (q.status === 'matched' || q.status === 'mismatch')) {
        label = q.status === 'matched' ? '종가 대조 완료' : '종가 불일치';
        tone = q.status === 'matched' ? 'good' : 'warn';
        detail = pair + (q.status === 'mismatch' ? ' (야후 가격 표시)' : '');
      } else if (q.status !== 'matched' && q.status !== 'mismatch' && !(typeof q.since === 'string' && q.since < day)) {
        /* 둘째 출처가 하루 답하지 않은 것. 가격이 틀렸다는 뜻이 아니라 아직 견주지 못한 것이고, 예약 실행이 다시 견준다 */
        label = '야후 종가'; tone = 'muted'; detail = '다른 곳과는 다음 계산에서 다시 견줍니다';
      } else if (q.fetch_status === 'failed') {
        detail = source + ' 조회 실패';
      } else if (q.fetch_status === 'skipped') {
        detail = source + ' 조회 생략';
      } else if (q.status === 'stale') {
        detail = source + ' 이전 거래일 자료';
      } else if (q.status === 'unavailable' || q.status === 'invalid') {
        detail = source + ' 당일 자료 확인 불가';
      }
    }
    return '<p class="tbadges close-status">' + badge(label, tone) + ' <span class="muted small">' +
      esc((day ? day + ' · ' : '') + detail) + '</span></p>';
  }

  var tickerCtx = null;
  async function viewTicker(sym) {
    var r = await Promise.all([load('t_' + sym), load('meta'), load('info'), load('tickers'), load('outlook'), load('econ'), load('market')]);
    var t = r[0], meta = r[1], info = r[2], tk = r[3], outlook = r[4], econ = r[5], mkt = r[6];
    var row = arr(tk && tk.tickers).filter(function (x) { return isObj(x) && x.ticker === sym; })[0] || null;
    if (!isObj(t)) t = row ? { ticker: row.ticker, name: row.name, price: row.price, chg_1d: row.chg_1d, lines: row.lines, quarterly: null, big: null } : null;
    var h = '<p class="back"><a href="#/" class="backlink">‹ 홈</a></p>';
    if (!t) {
      h += '<h1>' + esc(sym) + '</h1>' + na('이 종목 자료 없음') + footer(meta);
      return h;
    }
    /* 과거 확률 검증 딱지를 누르면 '이 숫자, 과거에 얼마나 맞았나' 칸으로 */
    var chk = row && has(row.check) ? '<button type="button" class="badgebtn" data-act="goto" data-v="sc" aria-label="과거 확률 검증 설명으로 이동">' + (nearLow(row) ? badge('새 저점 근처', 'muted') : checkBadge(row.check, row.check_weak)) + '</button>' : '';
    var psc = isObj(t.score) ? t.score : null;
    /* 2026-12-22 Hee "신뢰도 부족이 자주 뜬다": 시험을 통과하지 못한 점수를 머리에 세우고 '참고만'을 붙이던 것을 그만둔다. 통과한 것만 머리에 두고, 못 한 것은 맨 아래 접힌 칸에 */
    if (psc && psc.validated) chk += posPill(psc.score, true, true, isObj(psc.validation) ? psc.validation.hit : null);
    var mio = null;
    try { mio = row ? mioTicker(row) : null; if (mio) mio.go = 'sitt'; } catch (e) { mio = null; }
    h += '<header class="thead">' + mioBand(mio, 't-' + sym, '<h1>' + esc(t.ticker || sym) + ' <span class="tname">' + esc(t.name || '') + '</span></h1>' +
      '<p class="tprice"><b>' + fmt(t.price) + '</b> ' + chg(t.chg_1d, '%') + '</p>', 'miotk') +
      tickerCloseBadge(t, meta) +
      (chk ? '<p class="tbadges">' + chk + '</p>' : '') +
      (isObj(t.history) && t.history.synthetic ? '<div class="warnline">' + badge('합성 이력', 'warn') + ' ' + synthText(t.history) + '</div>' : '') +
      (isObj(t.history) && has(t.history.link) && !t.history.synthetic ? '<div class="linkline">' + linkText(t.history) + '</div>' : '') +
      (isObj(t.history) && t.history.short && !t.history.synthetic ? '<p class="warnline">' + badge('자료 짧음', 'warn') + ' ' + esc(t.history.since) + '년부터의 자료 ' + fmt(t.history.years) + '년치로만 계산했습니다. 겪어 본 사이클이 몇 번 안 되니 아래 숫자는 참고만 하세요.</p>' : '') +
      '<p class="muted small">' + (has(t.asof) ? esc(t.asof) + ' 종가' : '종가 기준일 자료 없음') + ' · 자료 기준 ' + dataTime(meta, tk) + '</p></header>';
    /* 요약 3줄은 아래 분기급·대단위급 칸과 같은 말이라 뺐다(2026-12-10 단순화). 두 말의 풀이만 머리글 아래 작게 */
    h += '<div class="tgloss">' + gl('분기급', '대단위급') + '</div>';
    /* 2026-12-10: 이 종목의 검증된 숫자(가격 위치·자기 검증 분기급 확률)와 시장 전체 신호를 한 칸에 */
    if (row) h += safe(function () { return sitTickerBlock(row, sitMarket(outlook, econ, mkt)); });
    var seenSnap = Object.assign({}, seen);
    tickerCtx = { t: t, info: info, meta: meta, seen: seenSnap };
    var fb = frameBlock(t, info, meta);
    /* 2026-12-09(C): 검증된 가격 위치 점수가 가장 엄하게 검증된 숫자라 맨 위로. 참고만이면 예전처럼 아래에 접어 둔다 */
    if (psc && psc.validated) h += '<section class="card possec" id="pos"><h2>가격 위치 점수 <small class="muted">검증됨</small></h2>' + safe(function () { return posBlock(psc); }) + '</section>';
    /* 2026-12-10 Hee: 분기급·대단위급 큰 숫자는 늘 나란히 보이고, 버튼은 그 아래 자세한 설명·후보·표만 바꾼다 */
    h += safe(function () { return bothBlock(t, info, meta); });
    h += '<div class="seg segframe" role="group" aria-label="파동 단위 선택">' +
      '<button type="button" data-act="frame" data-v="q" aria-pressed="' + (state.frame === 'q') + '">분기급</button>' +
      '<button type="button" data-act="frame" data-v="big" aria-pressed="' + (state.frame === 'big') + '">대단위급</button></div>' +
      '<p class="muted small segnote">아래 자세한 설명·후보·표를 어느 쪽으로 볼지 고릅니다</p>';
    h += '<div id="frametop">' + fb.top + '</div>';
    h += '<section class="card" id="pricesec"><h2>가격 차트</h2>' + safe(function () { return priceChart(t); }, '가격 차트 자료 없음') + '</section>';
    h += '<div id="frame">' + fb.rest + '</div>';
    /* 가격 위치 점수는 바닥·고점 확률 뒤에 둔다. 검증을 통과하지 못한 종목은 접어서 흐리게(2026-12-08 Hee: 중요도 순) */
    if (psc) {
      h += psc.validated ? ''
        : '<details class="fold possec refonly" id="pos" data-k="pos"><summary><span>과거에 견준 가격 높낮이 <small class="muted">' + (typeof psc.score === 'number' ? fmt(psc.score) + '/10 ' + posWord(psc.score) : '') + '</small></span></summary><div class="fold-body">' + safe(function () { return posBlock(psc); }) + '</div></details>';
    }
    h += '<div id="folds">' + (SIMPLE ? '' : foldsBlock(t, info, meta)) + '</div>' + simpleNote();
    h += footer(meta);
    return h;
  }
  function rerenderFrame() {
    if (!tickerCtx) return;
    var box = document.getElementById('frame'), fb = document.getElementById('folds');
    if (!box) return;
    var open = {};
    if (fb) fb.querySelectorAll('details[open]').forEach(function (d) { open[d.dataset.k] = 1; });
    seen = Object.assign({}, tickerCtx.seen, { _ichint: seen._ichint });
    var fbk = frameBlock(tickerCtx.t, tickerCtx.info, tickerCtx.meta);
    var topEl = document.getElementById('frametop');
    if (topEl) topEl.innerHTML = fbk.top;
    box.innerHTML = fbk.rest;
    /* 바뀐 것이 눈에 보이게: 바뀐 칸을 잠깐 밝히고, 화면 밖이면 그쪽으로 옮긴다 */
    [topEl, box].forEach(function (el) {
      if (!el) return;
      el.classList.remove('flash'); void el.offsetWidth; el.classList.add('flash');
    });
    if (topEl) {
      var rc = topEl.getBoundingClientRect();
      if (rc.top < 0 || rc.top > window.innerHeight * 0.7) topEl.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
    if (fb && !SIMPLE) {
      fb.innerHTML = foldsBlock(tickerCtx.t, tickerCtx.info, tickerCtx.meta);
      fb.querySelectorAll('details').forEach(function (d) { if (open[d.dataset.k]) d.open = true; });
    }
    markTw();
  }

  /* ---------------- 시장 전망 자세히 ---------------- */
  async function viewOutlook(id) {
    var r = await Promise.all([load('outlook'), load('meta')]);
    var o = r[0], meta = r[1];
    var it = outItems(o).filter(function (x) { return String(x.id) === id; })[0];
    var h = '<p class="back"><a href="#/" class="backlink">‹ 홈</a></p>';
    if (!it) return h + '<h1>시장 전망</h1>' + na('이 전망 자료 없음') + footer(meta);
    h += '<header class="thead"><h1>' + esc(it.name || id) + (has(it.short) ? ' <span class="tname">' + esc(it.short) + '</span>' : '') + '</h1>' +
      '<p class="muted small">' + (has(it.asof) ? esc(it.asof) + ' 기준' : '기준일 자료 없음') + ' · 자료 기준 ' + dataTime(meta, o) + '</p></header>';
    var v = isObj(it.verdict) ? it.verdict : {};
    h += '<section class="card ohero">' + (has(it.definition) ? '<p class="odef">' + esc(it.definition) + '</p>' : '') +
      '<div class="ovs"><div><span class="muted">모형 확률</span><b>' + (has(it.p) ? fmt(it.p) + '<small>%</small>' : '–') + '</b></div>' +
      '<div><span class="muted">평소 빈도</span><b class="obase2">' + (has(it.base) ? fmt(it.base) + '<small>%</small>' : '–') + '</b></div></div>' +
      (outLevelText(it) ? '<p class="olevelp">지금 확률: ' + outLevel(it) + '</p>' : '') +
      (has(v.key) ? '<p class="overd">' + badge(verdLabel(v) || '예측 검증', VERD[v.key] || 'muted') + '</p>' : '') +
      (has(v.text) ? '<p class="sctext">' + esc(v.text) + '</p>' : '') + '</section>';
    h += section('과거에 이렇게 예측했을 때 실제로는', safe(function () {
      var my = isObj(it.my_bin) ? it.my_bin.bin : it.my_bin;
      var isMy = function (row) { return has(my) && row.bin === my; };
      var tb = table([
        { k: 'bin', h: '예측 구간', f: function (x, row) { return brk(x) + (isMy(row) ? ' ' + badge('지금', 'good') : ''); } },
        { k: 'n', h: '횟수', cls: 'num' },
        { k: 'pred', h: '평균 예측', cls: 'num', f: function (x) { return pct(x); } },
        { k: 'real', h: '실제 빈도', cls: 'num', f: function (x) { return '<b>' + pct(x) + '</b>'; } }
      ], it.calibration, { cls: 'score', rowCls: function (row) { return isMy(row) ? 'nowrow' : ''; } });
      if (!tb) return null;
      var cap = [];
      var pr = arr(it.period);
      if (has(pr[0])) cap.push('검증 기간 ' + esc(pr[0]) + '~' + esc(pr[1] || '') + '년');
      if (has(it.n)) cap.push(fmt(it.n) + '번 검증');
      cap.push('평균 예측과 실제 빈도가 가까울수록 잘 맞은 것');
      return tb + '<p class="muted small">' + cap.join(' · ') + '</p>';
    }, '검증 표 자료 없음'));
    h += section('지난 흐름', safe(function () {
      var ser = isObj(it.series) ? it.series : {};
      var keys = OUT_PERS.map(function (p) { return p[0]; }).filter(function (k) { return tsPts(ser[k]).length >= 2; });
      if (!keys.length) return null;
      var srcs = keys.map(function (k) { return mkSrc(tsPts(ser[k]), false); });
      var pers = OUT_PERS.filter(function (p) { return keys.indexOf(p[0]) >= 0; });
      return icCreate({ kind: 'out', srcs: srcs, pers: pers, def: keys[0], unit: '%', name: it.name || '', pos: true });
    }, '추이 자료 없음'));
    var foot = (has(it.basis) ? '<p class="small">' + esc(it.basis) + '</p>' : '') + (has(o.note) ? '<p class="muted small">' + esc(o.note) + '</p>' : '');
    if (foot) h += section('계산 방법', foot, 'quiet');
    h += footer(meta);
    return h;
  }

  /* ---------------- 종목 묶음 화면 ---------------- */
  function overlapList(o) {
    var yrs = typeof o.n_days === 'number' ? Math.round(o.n_days / 252 * 10) / 10 : null;
    return '<ul class="plain">' +
      '<li>견준 기간: 상장 뒤 ' + (yrs !== null ? '약 ' + fmt(yrs) + '년' : '') + ' (' + esc(o.start || '') + '부터)</li>' +
      corrLine(o) +
      '<li>연 오차 약 ' + fmt(o.te_ann) + '%p</li>' +
      '<li>같은 기간 수익: 실제 ' + sgn(o.cum_actual) + '%, 연결한 자료 ' + sgn(o.cum_synth) + '%</li>' +
      '<li>연 변동성: 실제 ' + fmt(o.vol_actual) + '%, 연결한 자료 ' + fmt(o.vol_synth) + '%</li></ul>';
  }
  /* 현지 지수를 달러로 바꿔 이은 자료는 날짜가 하루 가까이 어긋나서 주간이 아니라 월간 상관으로 잰다(corr_m) */
  function corrLine(o) {
    return typeof o.corr_m === 'number' ? '<li>월간 수익률 상관 ' + fmt(o.corr_m) + ' (1에 가까울수록 같이 움직임)</li>'
      : '<li>주간 수익률 상관 ' + fmt(o.corr_w) + ' (1에 가까울수록 같이 움직임)</li>';
  }
  /* 같은(비슷한) 지수를 따르는 긴 이력의 ETF로 연결한 종목: 조용한 한 줄 + 접힌 비교 */
  function linkText(hh) {
    var o = isObj(hh.overlap) ? hh.overlap : null;
    var weak = !!o && ((typeof o.corr_w === 'number' && o.corr_w < 0.95) || (typeof o.corr_m === 'number' && o.corr_m < 0.95) || (typeof o.cum_actual === 'number' && typeof o.cum_synth === 'number' && Math.abs(o.cum_actual - o.cum_synth) > 30));
    return 'ⓘ 상장' + (has(hh.listed) ? '(' + esc(String(hh.listed).slice(0, 7)) + ')' : '') + ' 전 기간은 ' + esc(hh.parts || hh.link) + '로 연결했습니다.' +
      (weak ? ' 겹치는 기간에 차이가 있었으니 상장 전 기간은 참고로만 보세요.' : '') +
      (o ? '<details class="synthd"><summary>실제와 얼마나 비슷했나</summary>' + overlapList(o) + '</details>' : '');
  }
  function synthText(hh) {
    var o = isObj(hh.overlap) ? hh.overlap : null;
    var weak = !!o && ((typeof o.corr_w === 'number' && o.corr_w < 0.85) || (typeof o.corr_m === 'number' && o.corr_m < 0.90) || (typeof o.cum_actual === 'number' && typeof o.cum_synth === 'number' && Math.abs(o.cum_actual - o.cum_synth) > 30));
    var yrs = o && typeof o.n_days === 'number' ? Math.round(o.n_days / 252 * 10) / 10 : null;
    return '상장' + (has(hh.listed) ? '(' + esc(String(hh.listed).slice(0, 7)) + ')' : '') + ' 전 기간은 ' + esc(hh.parts || '다른 자료') + '의 실제 수익률로 이어 붙였습니다(' + esc(hh.since) + '년부터). ' +
      (weak ? '겹치는 기간에 실제와 차이가 컸습니다. 상장 전 기간은 대략적인 참고로만 보세요.' : '실제와 똑같지 않으니 숫자보다 범위를 보세요.') +
      (o ? '<details class="synthd"><summary>실제와 얼마나 비슷했나</summary><ul class="plain">' +
        '<li>견준 기간: 상장 뒤 ' + (yrs !== null ? '약 ' + fmt(yrs) + '년' : '') + ' (' + esc(o.start || '') + '부터)</li>' +
        corrLine(o) +
        '<li>연 오차 약 ' + fmt(o.te_ann) + '%p</li>' +
        '<li>같은 기간 수익: 실제 ' + sgn(o.cum_actual) + '%, 합성 ' + sgn(o.cum_synth) + '%</li>' +
        '<li>연 변동성: 실제 ' + fmt(o.vol_actual) + '%, 합성 ' + fmt(o.vol_synth) + '%</li></ul></details>' : '');
  }
  /* 묶음 화면 아래에 붙는 한 줄. 한 번 계산한 검증 결과(docs/country_validation_result.md의 C2)라 날짜를 적는다. 매일 다시 계산하지 않는다. */
  var GROUP_NOTE = {
    '나라별': '미국에 상장된 나라별 ETF 19개를 함께 보면, 2010~2025년에 가격 위치 점수가 낮았던 달(1~3) 뒤 1년 수익률이 높았던 달(8~10) 뒤보다 평균 13.7%p 높았습니다(18개가 같은 방향, 우연일 가능성 7%). 2026년 12월에 한 번 계산한 값이고, 나라 ETF 전체로 본 결과라 나라마다는 달랐습니다.'
  };
  async function viewGroup(name) {
    var r = await Promise.all([load('tickers'), load('meta')]);
    var tk = r[0], meta = r[1];
    var list = arr(tk && tk.tickers).filter(function (t) { return isObj(t) && has(t.ticker) && (grpName(t) === name || (has(t.bundle) && String(t.bundle) === name)); });
    var h = '<p class="back"><a href="#/" class="backlink">‹ 홈</a></p>';
    h += '<header class="thead"><h1>' + esc(name || '종목') + (list.length ? ' <span class="tname">' + list.length + '개</span>' : '') + '</h1>' +
      '<p class="muted small">자료 기준 ' + dataTime(meta, tk) + '</p></header>';
    if (!list.length) return h + na('이 묶음 자료 없음') + footer(meta);
    h += '<section class="card lead-sec">' + (list.some(function (t) { return t.score_ok; }) ? gl('분기급', '대단위급', '위치') : gl('분기급', '대단위급')) + '<div class="tlist">' + list.map(tickerBtn).join('') + '</div>' +
      (GROUP_NOTE[name] ? '<p class="muted small tapnote">ⓘ ' + esc(GROUP_NOTE[name]) + '</p>' : '') + '</section>';
    h += footer(meta);
    return h;
  }

  /* ---------------- 경제 ---------------- */
  /* 2026-12-15 점검: 기준금리가 '▲ 상승 · 이전 4.25 · 변화 0'으로 나와 틀린 것처럼 보였다. 화살표는 몇 칸 전(일별 21일·주별 4주·월별 3달·분기 3분기)과,
     '이전·변화'는 바로 앞 값과 견준 것이라 → 화살표에 견준 기간을 붙이고, 범위는 소수 자리를 맞춘다(4~4.25 → 4.00~4.25) */
  function econBack(it) {
    var P = tsPts(isObj(it.series) ? it.series['1y'] : null), st = [];
    for (var i = Math.max(1, P.length - 30); i < P.length; i++) st.push(P[i][0] - P[i - 1][0]);
    if (!st.length) return '';
    st.sort(function (x, y) { return x - y; });
    var d = st[st.length >> 1] / DAY;
    return d <= 4 ? '한 달 전보다' : d <= 10 ? '4주 전보다' : d <= 45 ? '3개월 전보다' : '3분기 전보다';
  }
  function econItem(it, key) {
    if (!isObj(it)) return '';
    var meta = [];
    if (has(it.prev)) meta.push('직전 ' + fmt(it.prev));
    if (has(it.change)) meta.push('직전보다 ' + fmt(it.change));
    if (has(it.change_1y)) meta.push('1년 변화 ' + fmt(it.change_1y));
    if (has(it.pctile)) meta.push('백분위 ' + fmt(it.pctile));
    var canChart = isObj(it.series) && Object.keys(it.series).some(function (k) { return tsPts(it.series[k]).length >= 2; });
    var head = '<span class="iname">' + esc(it.name || it.id || '–') + '</span>' +
      '<span class="ival">' + (Array.isArray(it.range) && it.range.length === 2 && typeof it.range[0] === 'number' && typeof it.range[1] === 'number'
        ? (function (r) { var n = Math.max(decs(r[0]), decs(r[1])); return r[0].toFixed(n) + '~' + r[1].toFixed(n); })(it.range) : fmt(it.value)) + '<small>' + esc(it.unit || '') + '</small></span>' +
      '<span class="idir">' + dirArrowWord(it.direction) + (has(it.direction) && econBack(it) ? ' <small class="muted">' + econBack(it) + '</small>' : '') + '</span>' +
      '<span class="ispark">' + spark(sparkPts(it)) + '</span>' +
      '<span class="imeta">' + meta.join(' · ') + '</span>' +
      '<span class="iref">' + (has(it.ref_period) ? esc(it.ref_period) + ' 기준' : '') + '</span>';
    if (!canChart) return '<div class="irow"><div class="ihead nochart">' + head + '</div></div>';
    return '<div class="irow"><button type="button" class="ihead" data-act="eitem" data-k="' + esc(key) + '" aria-expanded="false">' + head +
      '<span class="ichev" aria-hidden="true">추이 차트 ▾</span></button><div class="ichart" id="ec-' + esc(key) + '" hidden></div></div>';
  }
  var econCtx = null;
  function econChart(key) {
    var it = econCtx && econCtx.items[key];
    if (!it) return na();
    return (indChart(it) || na('추이 자료 없음')) + (has(it.note) ? '<p class="muted small">ⓘ ' + esc(it.note) + '</p>' : '');
  }

  /* ---------------- 심리 쏠림·반도체 업황 (market.json sentiment, docs/sentiment_plan.md → sentiment_result.md) ----------------
     기준은 결과를 보기 전에 정했다(2026-12-10). 통과한 신호만 보통 글씨·홈 요약에, 나머지는 접어서 흐리게(참고만). */
  var SENT_KIND = { fix: '7:3', q30: '과거 30%', q10: '극단 10%' };
  function sentOnNow(sm) {
    var out = [];
    arr(isObj(sm) && sm.items).forEach(function (it) {
      if (!isObj(it)) return;
      arr(it.sigs).forEach(function (g) { if (isObj(g) && g.passed === true && g.on === true) out.push({ it: it, sig: g }); });
    });
    return out;
  }
  function sentSigTitle(it, g) {
    var side = g.side === 'lo' ? '비관' : '낙관';
    var k = g.kind === 'fix' ? side + ' 7:3' : g.kind === 'q10' ? '극단 ' + side + '(과거 ' + (g.side === 'lo' ? '하위' : '상위') + ' 10%)' : side + ' 쪽(과거 ' + (g.side === 'lo' ? '하위' : '상위') + ' 30%)';
    return String(it.name || it.id).replace(/\(.*$/, '').trim() + ' ' + k;
  }
  /* 지금 어느 쪽으로 쏠렸나: 7:3(고정) → 극단 10% → 과거 30% 순으로 켜진 것 하나 */
  function sentLean(it) {
    var sg = arr(it.sigs).filter(isObj), pick = null;
    ['fix', 'q10', 'q30'].some(function (k) { pick = sg.filter(function (g) { return g.kind === k && g.on === true; })[0] || null; return !!pick; });
    if (!pick) return { word: '쏠림 없음', cls: 'muted' };
    var side = pick.side === 'lo' ? '비관' : '낙관';
    return { word: pick.kind === 'fix' ? side + ' 7:3 넘음' : pick.kind === 'q10' ? '극단 ' + side : side + ' 쪽', cls: 'mid' };
  }
  /* 2026-12-14 점검: 하나뿐인 '검증됨' 신호(업종 폭)가 6주 전 자료, 운용사 비중은 넉 달 전 자료인데 날짜만 작게 적혀 있었다 → 5주 넘게 늦으면 밝힌다 */
  function sentStaleWeeks(it, ref) {
    var a = String(it.asof || ''), b = String(ref || '');
    if (a.length < 10 || b.length < 10) return 0;
    var d = Math.round((Date.parse(b.slice(0, 10)) - Date.parse(a.slice(0, 10))) / 86400000);
    return isFinite(d) && d >= 35 ? Math.round(d / 7) : 0;
  }
  function sentRow(it, ref) {
    var ln = it.missing ? { word: '자료 없음', cls: 'muted' } : sentLean(it);
    var stw = sentStaleWeeks(it, ref);
    var ok = arr(it.sigs).filter(function (g) { return isObj(g) && g.passed === true; });
    var h = '<li class="grrow"><p class="grhead"><b>' + esc(it.name || it.id) + '</b> ' + badge(ln.word, ln.cls) + '</p>';
    if (has(it.text)) h += '<p class="muted small">' + esc(it.text) + (has(it.asof) && ['naaim', 'fg', 'breadth', 'pc'].indexOf(it.id) >= 0 ? ' <span class="muted">(' + esc(String(it.asof).slice(0, 10)) + ')</span>' : '') + '</p>';
    if (it.id === 'fg') h += '<p class="muted small">위 카드의 공포탐욕지수(CNN 발표)와 다른 숫자입니다. CNN 값이 없는 옛날과 견주려고 이 앱이 따로 계산한 근사값입니다.</p>';
    if (stw) h += '<p class="small warnline">약 ' + stw + '주 전 자료입니다.' + (it.lag >= 1 ? ' 이 자료는 한두 달 늦게 나옵니다.' : ' 새 자료를 받지 못하고 있습니다.') + ' 그 사이 시장이 크게 움직였다면 지금 상태는 다를 수 있습니다.</p>';
    if (ok.length) h += ok.map(function (g) {
      return '<p class="small">' + esc(sentSigTitle(it, g).replace(String(it.name || it.id).replace(/\(.*$/, '').trim() + ' ', '')) + (has(g.thr) ? ' <span class="muted">(지금 기준 ' + fmt(g.thr) + ' 이하)</span>' : '') + ': ' + (g.on ? badge('켜짐', 'good') : badge('꺼짐', 'muted')) +
        ' 과거 켜진 뒤 6개월 S&amp;P500 평균 <b>' + sgn(g.mean_on) + '%</b> <span class="muted">(평소 ' + sgn(g.mean_off) + '%' + (has(g.since) ? ', ' + esc(String(g.since).slice(0, 4)) + '년~' : '') + ')</span></p>';
    }).join('');
    return h + '</li>';
  }
  function sentBlock(sm) {
    var items = arr(isObj(sm) && sm.items).filter(isObj);
    if (!items.length) return '';
    /* 2026-12-22: 새 값이 더 나오지 않는 참고용 자료는 몇 달 전 값을 '지금 심리'로 보이지 않게 뺀다(운용사 비중은 2026-08부터 유료, 개인투자자 조사는 공개 파일이 2026-09에 멈춤).
       원래 한두 달 늦게 나오는 자료(lag 1 이상)와 검증된 신호는 그대로 두고 몇 주 전 자료인지 적는다. 새 값이 다시 들어오면 저절로 다시 보인다. */
    var dead = items.filter(function (it) { return it.passed !== true && !(it.lag >= 1) && sentStaleWeeks(it, sm.asof) > 0; });
    var ok = items.filter(function (it) { return it.passed === true; }), ref = items.filter(function (it) { return it.passed !== true && dead.indexOf(it) < 0; });
    var h = '';
    if (has(sm.answer)) h += '<p class="small sitnote"><b>“7:3이면 반전하나?”</b> 과거 자료로 본 답: ' + esc(sm.answer) + '</p>';
    var sref = function (it) { return sentRow(it, sm.asof); };
    h += ok.length ? '<ul class="plain grlist">' + ok.map(sref).join('') + '</ul>' : '<p class="muted">과거 검증을 통과한 심리 신호가 없습니다.</p>';
    if (ref.length) h += '<details class="fold sub refonly" data-k="sentref"><summary><span>지금 심리 값 ' + ref.length + '개 더 보기</span></summary><div class="fold-body"><p class="small muted">아래 값은 7:3·과거 30%·극단 10% 모두 과거 검증을 통과하지 못했습니다(쏠린 뒤 6개월이 평소와 뚜렷하게 다르지 않았거나 횟수가 적었음). 지금 어느 쪽인지만 보세요.</p><ul class="plain grlist">' + ref.map(sref).join('') + '</ul>' +
      (dead.length ? '<p class="small muted">새 자료가 끊겨 뺀 것: ' + dead.map(function (it) { return esc(it.name || it.id) + '(마지막 ' + esc(String(it.asof).slice(0, 10)) + ')'; }).join(', ') + '</p>' : '') + '</div></details>';
    var se = arr(sm.semis).filter(isObj);
    if (se.length) {
      var sp = se.filter(function (x) { return x.passed === true; }).length;
      h += '<details class="fold sub refonly" data-k="semiref"><summary><span>반도체 가격·업황 신호 ' + se.length + '개' + (sp ? ' (통과 ' + sp + '개)' : ' 더 보기') + '</span></summary><div class="fold-body"><ul class="plain grlist">' + se.map(function (x) {
        var on = arr(x.sigs).filter(function (g) { return isObj(g) && g.on === true; }).map(function (g) { return g.name; });
        return '<li class="grrow"><p class="grhead"><b>' + esc(x.name || x.id) + '</b>' + (has(x.value) ? ' <span class="muted small">' + (x.id === 'cu' ? fmt(x.value) + '%' : sgn(x.value) + '%') + (has(x.asof) ? ' (' + esc(x.asof) + ')' : '') + '</span>' : '') + '</p>' +
          (on.length ? '' : '<p class="small muted">지금 켜진 신호 없음</p>') +
          arr(x.sigs).filter(function (g) { return isObj(g) && g.on === true && has(g.mean_on); }).map(function (g) {
            return '<p class="small muted">지금 ' + esc(g.name) + ': 과거 이럴 때 6개월 뒤 반도체지수 평균 ' + sgn(g.mean_on) + '% (그 밖 ' + sgn(g.mean_off) + '%)' + (g.passed ? ' ' + badge('통과', 'good') : '') + '</p>';
          }).join('') + '</li>';
      }).join('') + '</ul><p class="muted small">메모리(D램·낸드) 가격은 무료로 받을 수 있는 긴 과거 자료가 없어 검증하지 못했습니다. 차이가 커 보여도 우연과 구별되지 않은 것은 참고만 하세요.</p></div></details>';
    }
    h += '<p class="muted small">쏠림 문턱 세 가지(7:3 고정, 과거 상위·하위 30%, 극단 10%)와 통과 기준은 결과를 보기 전에 정했습니다. 켜졌다고 꼭 오르거나 내리는 것은 아니고, 평균이 그랬다는 뜻입니다.</p>';
    return section('심리 쏠림 <small class="muted">다수가 한쪽으로 쏠렸나</small>', h, '', 'sent');
  }
  /* ---------------- 세계 위험 신호 (econ.json global_risk, docs/global_risk_plan.md) ----------------
     기준은 결과를 보기 전에 정했다. 통과한 신호만 위에, 못 한 신호는 접어서 흐리게(참고만). 사건 자체는 미리 알 수 없다. */
  var GR_WHY = { sample: '자료·횟수 부족', null: '우연과 구별되지 않음', halves: '시기마다 달랐음', size: '차이가 작음' };
  function grWhy(it) {
    var c = isObj(it.checks) ? it.checks : null;
    if (!c) return '자료 없음';
    var k = ['sample', 'null', 'halves', 'size'].filter(function (x) { return c[x] === false; })[0];
    return k ? GR_WHY[k] : '';
  }
  function grOnNow(g) {
    return arr(isObj(g) && g.items).filter(function (it) { return isObj(it) && it.passed === true && it.on === true; });
  }
  /* 켜진 지 몇 개월(docs/signal_age_plan.md). 과거 검증에서 오래 켜져 있어도 위험이 줄지 않아(판정 A) 비중은 그대로, 날짜만 알린다. */
  function grAge(it) {
    if (!isObj(it) || it.on !== true || !has(it.age_m)) return '';
    return it.age_m === 0 ? '이번 달 새로 켜짐' : '켜진 지 ' + fmt(it.age_m) + '개월';
  }
  function grAgeLine(it) {
    var a = isObj(it.age_check) ? it.age_check : null;
    if (!a || !has(a.early) || !has(a.late)) return '';
    if (a.verdict === 'A') return '과거엔 켜진 지 6개월이 넘어도 급락 위험이 줄지 않았어요 <span class="muted">(켜진 지 0~5개월 ' + fmt(a.early) + '%, 6개월 이상 ' + fmt(a.late) + '%)</span>';
    if (a.verdict === 'C') return '<span class="muted">켜진 지 오래되면 약해지는지는 표본이 적어 확인하지 못했어요</span>';
    return '';
  }
  function grRow(it) {
    var st = it.on === true ? badge('켜짐', 'warn') : it.on === false ? badge('꺼짐', 'muted') : badge('자료 없음', 'muted');
    var past = has(it.rate_on) && has(it.base) ? '과거 켜졌을 때 1년 안에 S&P500 20% 이상 하락 <b>' + fmt(it.rate_on) + '%</b> <span class="muted">(평소 ' + fmt(it.base) + '%' + (has(it.since) ? ', ' + esc(it.since) + '년~' : '') + ')</span>' : '';
    return '<li class="grrow"><p class="grhead"><b>' + esc(it.name || it.id) + '</b> ' + st + '</p>' +
      (has(it.now) ? '<p class="muted small">' + esc(it.now) + '</p>' : '') +
      (has(it.on_since) && grAge(it) ? '<p class="small">켜진 때: <b>' + esc(it.on_since) + '부터</b> (' + grAge(it) + ')</p>' : '') +
      (past ? '<p class="small">' + past + (it.passed ? '' : it.demoted ? ' <span class="muted">· 기준은 넘었지만 여러 번 시험 걸러 내기를 못 넘어 우연일 수 있음</span>' : ' <span class="muted">· 검증 미통과: ' + esc(grWhy(it)) + '</span>') + '</p>' : '') +
      (it.passed && grAgeLine(it) ? '<p class="small">' + grAgeLine(it) + '</p>' : '') + '</li>';
  }
  function globalRiskBlock(g) {
    var items = arr(isObj(g) && g.items).filter(isObj);
    if (!items.length) return '';
    var ok = items.filter(function (it) { return it.passed === true; }), ref = items.filter(function (it) { return it.passed !== true; });
    var h = gl('세계 위험 신호');
    h += ok.length ? '<ul class="plain grlist">' + ok.map(grRow).join('') + '</ul>' : '';
    if (ref.length) h += '<details class="fold sub refonly" data-k="grref"><summary><span>지켜보기만 하는 신호 ' + ref.length + '개</span></summary><div class="fold-body"><p class="small muted">과거 시험을 통과하지 못해 이 앱의 판단에는 쓰지 않습니다. 켜짐·꺼짐만 보세요.</p><ul class="plain grlist">' + ref.map(grRow).join('') + '</ul></div></details>';
    h += '<p class="muted small">전쟁·파산 같은 사건 자체는 미리 알 수 없습니다. 사건이 유가·곡물값·금리 같은 숫자로 드러난 뒤에 켜지는 신호입니다. 통과 기준은 결과를 보기 전에 정했고, 켜졌다고 꼭 떨어지는 것은 아닙니다.</p>';
    return section('세계 위험 신호', h, '', 'gr');
  }
  function econSnapshot(e, meta) {
    var h = '';
    /* 한 줄 요약과 경기 국면이 같은 말을 두 번 해서 한 칸으로 합침(2026-12-10 단순화) */
    h += section('한 줄 요약', safe(function () {
      var parts = arr(e.headline_parts).filter(isObj), r = isObj(e.regime) ? e.regime : null;
      var body = parts.length ? '<div class="chips">' + parts.map(function (p) {
        return '<div class="chip"><span class="ax">' + esc(p.axis || '') + '</span><b>' + esc(p.state || '–') + '</b><span class="ev">' + esc(p.evidence || '') + '</span></div>';
      }).join('') + '</div>' : has(e.headline) ? '<p class="headline">' + esc(e.headline) + '</p>' : '';
      if (r && has(r.quadrant)) body += '<p class="regline"><span class="muted">경기 국면</span> <b>' + esc(r.quadrant) + '</b>' +
        (has(r.growth_mom) || has(r.infl_mom) ? ' <span class="muted small">(석 달 전보다 성장 ' + (has(r.growth_mom) ? esc(r.growth_mom) : '–') + ', 물가 ' + (has(r.infl_mom) ? esc(r.infl_mom) : '–') + ')</span>' : '') + '</p>';
      return body || null;
    }));
    /* 통과한 신호가 하나도 없으면 위에 세우지 않고 아래로 내린다(2026-12-22) */
    var grH = safe(function () { return globalRiskBlock(e.global_risk); }) || '', grTop = arr(isObj(e.global_risk) && e.global_risk.items).some(function (it) { return isObj(it) && it.passed === true; });
    if (grTop) h += grH;
    h += section('달라진 점', safe(function () {
      var c = arr(e.changes).filter(function (x) { return isObj(x) ? has(x.text) : has(x); });
      if (!c.length) return Array.isArray(e.changes) ? '<p class="muted">크게 달라진 지표가 없습니다.</p>' : null;
      return '<ul class="plain">' + c.map(function (x) { return '<li>' + esc(isObj(x) ? x.text : x) + '</li>'; }).join('') + '</ul>';
    }));
    var groups = arr(e.groups).filter(isObj);
    econCtx = { items: {} };
    h += '<section class="card x-detail"><h2>지표 묶음</h2>' + (groups.length ? gl('백분위') + '<p class="muted small">묶음을 누르면 펼쳐집니다. ▲▼는 석 달 전(주간 자료는 4주, 일간 자료는 약 한 달 전)과 견준 방향이고, ‘변화’는 바로 앞 값과의 차이라 둘이 다를 수 있습니다.</p>' + groups.map(function (g, gi) {
      var items = arr(g.items).filter(isObj);
      var body = items.length ? items.map(function (it, ii) {
        var key = gi + '-' + ii;
        econCtx.items[key] = it;
        return econItem(it, key);
      }).join('') : na();
      return details('g' + gi, esc(g.name || g.id || '묶음') + ' <span class="muted small">' + items.length + '개</span>', body, false);
    }).join('') : na()) + '</section>';
    /* 침체 신호: 모형이 검증을 통과하지 못했으면 지표 묶음 아래로, 흐리게 */
    var rcx = get(e, 'regime.recession');
    var recH = section('침체 신호', safe(function () {
      var rc = get(e, 'regime.recession');
      if (!isObj(rc)) return null;
      var cov = rc.input_coverage;
      var obs = isObj(cov) ? cov.observation_through : null;
      var cutoff = isObj(obs) ? [['금리차', 'T10Y3M'], ['Baa 신용', 'BAA10Y'], ['금융여건', 'NFCI'], ['실업률', 'UNRATE']].filter(function (p) {
        return typeof obs[p[1]] === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(obs[p[1]]);
      }).map(function (p) { return p[0] + ' ' + esc(obs[p[1]]); }).join(' · ') : '';
      var coverageNote = isObj(cov) && typeof cov.month === 'string' && /^\d{4}-\d{2}$/.test(cov.month) ?
        '<p class="muted small">' + esc(cov.month) + (cov.partial_month === true ? ' 월중 잠정 추정' : ' 관측월') +
        (cutoff ? ' · 입력 관측일: ' + cutoff : '') + '.</p>' : '';
      return (kv([
        ['침체 확률 (금리차·신용·실업 모형)', !has(rc.probit) || rc.probit_adopted === false ? null :
          '<b class="numbig">' + pct(rc.probit) + '</b>' + (rc.probit_adopted === true ? ' <span class="muted small">검증 통과, 계산에 사용</span>' : '')],
        ['실업률 경고 지표 (삼의 법칙)', has(rc.sahm) ? fmt(rc.sahm) : null],
        ['10년-3개월 금리차', has(rc.curve_10y3m) ? sgn(rc.curve_10y3m) + '%p' + (rc.curve_10y3m < 0 ? ' <span class="muted small">(역전)</span>' : '') : null]
      ]) || '') + coverageNote + (rc.probit_adopted === false && has(rc.brier) && has(rc.brier_base) ? '<p class="muted small">침체 확률 모형(지금 ' + pct(rc.probit) + ')은 과거로 시험했을 때 늘 평균만 말하는 것보다 잘 맞히지 못했습니다. 그래서 SOXL 대단위급 계산에는 미리 정한 값' + (has(rc.preset_p_rec) ? '(' + pct(rc.preset_p_rec) + ')' : '') + '을 쓰고, 나중에 시험을 통과하면 자동으로 이 값을 씁니다.</p>' : '') + (has(rc.sahm) && !has(rc.note) ? '<p class="muted small">실업률 경고 지표는 0.5 이상이면 침체 신호로 봅니다.</p>' : '') + (has(rc.note) ? '<p class="muted small">' + esc(rc.note) + '</p>' : '');
    }), isObj(rcx) && rcx.probit_adopted === false ? 'quiet refonly' : '');
    var recLow = isObj(rcx) && rcx.probit_adopted === false;
    if (!recLow) h += recH;
    h += section('과거 같은 국면에서는', safe(function () {
      var pr = e.past_regimes;
      if (!isObj(pr)) return null;
      var rows = arr(pr.rows).filter(isObj);
      var cell = function (c) {
        if (!isObj(c)) return '<span class="muted">–</span>';
        var small = typeof c.n === 'number' && c.n < 5;
        return '<span class="cellv"><b>' + (has(c.median) ? sgn(c.median) + '%' : '–') + '</b><small>오른 비율 ' + pct(c.up) + '</small><small>표본 ' + fmt(c.n) + '</small>' +
          (small ? badge('표본 적음', 'warn') : '') + '</span>';
      };
      var tb = rows.length ? table([
        { k: 'asset', h: '자산', f: function (v) { return esc(v); } },
        { k: 'h3', h: '3개월 뒤', f: cell },
        { k: 'h6', h: '6개월 뒤', f: cell },
        { k: 'h12', h: '12개월 뒤', f: cell }
      ], rows, { cls: 'past' }) : na();
      return (has(pr.note) ? '<p class="muted small">' + esc(pr.note) + '</p>' : '') +
        (has(pr.n) ? '<p>같은 국면이었던 달: <b>' + fmt(pr.n) + '개월</b>' + (pr.n < 5 ? ' ' + badge('표본 적음', 'warn') : '') + '</p>' : '') +
        tb + '<p class="muted small">숫자는 수익률 중앙값입니다.</p>';
    }));
    h += '<a class="more evlink" href="#/econ/cal">다가오는 경제 발표·실적 발표 일정 보기 ›</a>';
    if (!grTop) h += grH;
    if (recLow) h += recH;          /* 검증 못 넘은 침체 확률은 맨 아래, 흐리게 */
    return h;
  }

  function econIntl(e) {
    var it = isObj(e.intl) ? e.intl : null;
    if (!it) return section('주요국 비교', na());
    var h = '';
    h += section('통화량 증가율 (전년 대비)', safe(function () {
      var m = isObj(it.money) ? it.money : null;
      if (!m) return null;
      var out = '';
      out += table([
        { k: 'area', h: '지역', f: function (v) { return esc(v); } },
        { k: 'def_', h: '정의', f: function (v) { return has(v) ? esc(v) : '–'; } },
        { k: 'yoy', h: '전년비', cls: 'num', f: function (v) { return has(v) ? sgn(v) + '%' : '–'; } },
        { k: 'ref', h: '기준월', cls: 'num' }
      ], m.areas) || na('지역별 자료 없음');
      var u = m.usd_total;
      if (isObj(u)) {
        out += '<h4>달러 환산 합계</h4>' + (kv([
          ['수준', has(u.level_tn) ? fmt(u.level_tn) + '조 달러' : null],
          ['전년비', has(u.yoy) ? sgn(u.yoy) + '%' : null],
          ['환율 고정 전년비', has(u.yoy_fx_fixed) ? sgn(u.yoy_fx_fixed) + '%' : null],
          ['기준월', has(u.ref) ? fmt(u.ref) : null]
        ]) || na());
      }
      if (isObj(m.series)) {
        var ser = Object.keys(m.series).map(function (k) { return { name: k, pts: m.series[k] }; });
        var c = multiChart({ series: ser, unit: '%', name: '지역별 통화량 전년비' });
        if (c) out += '<h4>추이 (전년비, %)</h4>' + c;
      }
      return out;
    }));
    h += section('통화가 싼지 비싼지', safe(function () {
      var r = isObj(it.reer) ? it.reer : null;
      if (!r) return null;
      var rows = arr(r.areas).filter(function (x) { return isObj(x) && has(x.v); });
      if (!rows.length) return null;
      var out = '<p class="muted small">실질실효환율입니다. 물가까지 반영해 그 나라 돈의 값이 다른 나라들에 견줘 어떤지 보는 숫자이고, <b>100보다 높으면 비싼 편, 낮으면 싼 편</b>입니다.</p>';
      out += table([
        { k: 'area', h: '통화', f: function (v, x) { return esc(v) + (has(x.cur) ? ' <small class="muted">' + esc(x.cur) + '</small>' : ''); } },
        { k: 'v', h: '지금', cls: 'num', f: function (v) { return '<b>' + fmt(v) + '</b>'; } },
        { k: 'label', h: '100 기준', f: function (v, x) { return badge(v, 'mid') + (has(x.vs100) ? ' <small class="muted">' + sgn(x.vs100) + '</small>' : ''); } },
        { k: 'vs_avg', h: '평균 대비', cls: 'num', f: function (v, x) { return has(v) ? sgn(v) + '%' + (has(x.avg) ? '<br><small class="muted">평균 ' + fmt(x.avg) + '</small>' : '') : '–'; } }
      ], rows) || '';
      var since = rows[0].since, ref = rows[0].ref;
      out += '<p class="muted small">100은 2020년 평균을 100으로 둔 기준일 뿐, 알맞은 값이라는 뜻은 아닙니다. 그래서 ' + (has(since) ? esc(since) + '년부터의 ' : '') + '평균과도 견줘 보여 줍니다. 100에서 ' + fmt(has(r.near) ? r.near : 2) + ' 안쪽이면 "100 근처"로 적습니다.' + (has(ref) ? ' 기준월 ' + esc(ref) + '.' : '') + '</p>';
      var ser = rows.filter(function (x) { return arr(x.series).length >= 2; }).map(function (x) { return { name: x.area, pts: x.series, avg: x.avg }; });
      var c = ser.length ? multiChart({ series: ser, unit: '', name: '실질실효환율', ref: { v: 100, label: '기준 100' } }) : null;
      if (c) out += '<h4>추이 (2020년 평균 = 100)</h4>' + c + '<p class="muted small">나라 이름을 누르면 그 나라의 평균선이 점선으로 함께 나옵니다.</p>';
      var pos = arr(r.pos).filter(isObj);
      if (pos.length) {
        out += '<h4>원화로 본 통화 가격 위치 <small class="muted">1 쌈 ~ 10 비쌈</small></h4><ul class="fxpos">';
        pos.forEach(function (x) {
          var va = isObj(x.validation) ? x.validation : {}, ok = va.passed === true && has(x.score);
          var u = x.krw_unit > 1 ? fmt(x.krw_unit) : '1';
          out += '<li><div class="fxh"><b>' + esc(x.cur || '') + '</b> <small class="muted">' + esc(x.area || '') + '</small><span class="fxs">' +
            (ok ? '위치 <b>' + fmt(x.score) + '</b>/10' : '') + '</span></div>' +
            '<p class="muted small">' + (has(x.rel_vs_avg) ? '원화에 견준 실질 가치가 ' + (has(x.since) ? esc(x.since) + '년부터의 ' : '') + '평균보다 <b>' + fmt(Math.abs(x.rel_vs_avg)) + '% ' + (x.rel_vs_avg >= 0 ? '높음' : '낮음') + '</b>' : esc(x.reason || '계산할 수 없음')) +
            (has(x.krw) ? ' · ' + u + esc(x.cur || '') + ' = ' + fmt(x.krw) + '원' + (has(x.krw_ref) ? ' (' + shortDate(x.krw_ref) + ')' : '') : '') + '</p>' +
            (ok && isObj(x.cur_group) && has(x.cur_group.mean3) ? '<p class="muted small">과거에 ' + esc(x.cur_group.label) + '이던 달 뒤 3년: 원화 기준 평균 <b>' + sgn(x.cur_group.mean3) + '%</b>' + (has(x.cur_group.up3) ? ', 오른 경우 ' + fmt(x.cur_group.up3) + '%' : '') + '</p>' : '') +
            (!ok && has(x.score) ? '<p class="muted small">첫 시험도 통과하지 못해 점수는 싣지 않습니다' + (has(va.reason) ? ' (' + esc(va.reason) + ')' : '') + '.</p>' : '') + '</li>';
        });
        out += '</ul>';
        /* 2026-12-14 표시 점검: 이 점수는 첫 시험(우연일 가능성 10% 미만)만 거쳤다. 앱 전체의 '검증됨' 기준(여러 번 시험 걸러 내기 + 다른 자료 재확인)과 맞추려고 '참고만'으로 적는다 */
        var fxok = pos.filter(function (x) { return isObj(x.validation) && x.validation.passed === true && has(x.score); }).map(function (x) { return x.cur; });
        if (fxok.length) out += '<p class="muted small">' + esc(fxok.join('·')) + ' 점수는 미리 정한 첫 시험(우연일 가능성 10% 미만)은 넘었습니다. 다만 원화 환율의 역사는 하나뿐이라 다른 자료로 다시 확인할 수 없어, 이 앱의 ‘검증됨’ 기준(여러 번 시험 걸러 내기와 다른 자료 재확인)에는 미치지 못합니다. 그래서 참고만 하세요.</p>';
        out += '<p class="muted small">점수는 그 통화가 <b>원화에 견줘 자기 과거보다 싼지 비싼지</b>만 나타냅니다. 실질실효환율이 평균 쪽으로 돌아가는 데는 보통 몇 년이 걸리고, 돌아가지 않을 수도 있습니다. 가까운 날의 환율 방향은 알려 주지 않습니다.</p>';
        var vt = '';
        pos.forEach(function (x) {
          var va = isObj(x.validation) ? x.validation : null;
          if (!va || !arr(va.groups).length) return;
          vt += '<h5>' + esc(x.cur || '') + ' <small class="muted">' + esc(va.first || '') + ' ~ ' + esc(va.last || '') + ', ' + fmt(va.n) + '개월 · ' + (va.passed ? '첫 시험 통과' : '미통과') + '</small></h5>' +
            (table([
              { k: 'label', h: '점수대' },
              { k: 'n', h: '개월 수', cls: 'num' },
              { k: 'mean3', h: '3년 뒤 평균', cls: 'num', f: function (v) { return has(v) ? sgn(v) + '%' : '–'; } },
              { k: 'up3', h: '오른 비율', cls: 'num', f: function (v) { return has(v) ? fmt(v) + '%' : '–'; } }
            ], va.groups) || '') +
            '<p class="muted small">낮은 점수(1~3)와 높은 점수(8~10)의 3년 뒤 차이 ' + (has(va.diff_low_high) ? sgn(va.diff_low_high) + '%p' : '–') + ', 우연일 가능성 ' + (has(va.p) ? (va.p < 0.01 ? '1% 미만' : fmt(Math.round(va.p * 100)) + '%') : '–') + '</p>';
        });
        if (vt) out += '<details class="synthd"><summary>과거 검증 결과 보기</summary>' +
          '<p class="muted small">매달의 점수와, 그 뒤 그 통화의 원화 값이 얼마나 변했는지를 짝지었습니다. 통과 기준은 결과를 보기 전에 정했습니다: 낮은 점수 뒤 3년 변화가 높은 점수 뒤보다 크고, 우연일 가능성이 10% 미만. 검증 기간에 큰 사건은 1998년 외환위기 뒤와 2008년 금융위기 정도뿐이라, 통과했더라도 믿을 수 있는 정도는 낮게 보아야 합니다. 다섯 통화 모두 원화가 공통이라 서로 독립된 검증도 아닙니다.</p>' + vt + '</details>';
      }
      if (has(r.source)) out += '<p class="muted small">자료: ' + esc(r.source) + ', 환율은 FRED.</p>';
      return out;
    }));
    h += section('기준금리', safe(function () {
      var p = arr(it.policy).filter(isObj);
      if (!p.length) return null;
      var out = table([
        { k: 'area', h: '지역', f: function (v) { return esc(v); } },
        { k: 'rate', h: '금리', cls: 'num', f: function (v) { return has(v) ? fmt(v) + '%' : '–'; } },
        { k: 'ref', h: '기준월', cls: 'num' }
      ], p);
      var ser = p.filter(function (x) { return arr(x.series).length >= 2; }).map(function (x) { return { name: x.area, pts: x.series }; });
      var c = ser.length ? multiChart({ series: ser, unit: '%', name: '기준금리' }) : null;
      if (c) out += '<h4>추이 (%)</h4>' + c;
      out += '<p class="muted small">미국은 목표 범위의 가운데 값입니다(BIS 집계 기준). 미국 탭의 ‘기준금리 상단’은 범위의 위쪽 끝이라 0.125%p 높게 보입니다.</p>';
      return out;
    }));
    h += section('물가 (CPI 전년비)', safe(function () {
      return table([
        { k: 'area', h: '지역', f: function (v) { return esc(v); } },
        { k: 'yoy', h: '전년비', cls: 'num', f: function (v, x) { return has(v) ? fmt(v) + '%' : '<span class="muted">' + esc(has(x.note) ? x.note : '자료 없음') + '</span>'; } },
        { k: 'ref', h: '기준월', cls: 'num', f: function (v) { return has(v) ? fmt(v) : ''; } },
        { k: 'source', h: '자료', f: function (v) { return has(v) ? '<small class="muted">' + esc(v) + '</small>' : ''; } }
      ], it.cpi);
    }));
    if (has(it.relation_note)) h += '<p class="muted note">' + esc(it.relation_note) + '</p>';
    return h;
  }

  /* ---------------- 뉴스 (제목만, 점수 없음) ---------------- */
  function kstTime(iso) {
    var d = new Date(iso);
    if (isNaN(d)) return '';
    var k = new Date(d.getTime() + 9 * 3600e3), p2 = function (n) { return (n < 10 ? '0' : '') + n; };
    return (k.getUTCMonth() + 1) + '/' + k.getUTCDate() + ' ' + p2(k.getUTCHours()) + ':' + p2(k.getUTCMinutes());
  }
  function newsItem(x, feeds) {
    if (!isObj(x) || !/^https:\/\//.test(String(x.u || '')) || !has(x.t)) return '';
    var src = has(x.s) ? x.s : (isObj(feeds) && has(feeds[x.f]) ? feeds[x.f] : '');
    return '<li><a class="nitem" href="' + esc(x.u) + '" target="_blank" rel="noopener noreferrer">' +
      '<span class="ntitle">' + esc(x.t) + '</span>' +
      '<span class="nmeta">' + esc(src) + (has(x.ts) ? (src ? ' · ' : '') + kstTime(x.ts) : '') + '</span></a></li>';
  }
  function moveChips(mv) {
    return arr(mv).filter(isObj).map(function (m) {
      var big = m.x >= 2;
      return '<span class="mvchip' + (big ? ' big' : '') + '">' + esc(m.name || '') + ' ' + sgn(m.chg) + esc(m.unit || '') +
        (big ? ' <b>평소의 ' + fmt(m.x) + '배</b>' : '') + '</span>';
    }).join('');
  }
  async function viewNews() {
    var r = await Promise.all([load('news'), load('meta')]);
    var n = r[0], meta = r[1];
    var h = '<h1>뉴스</h1>';
    var days = isObj(n) ? arr(n.days).filter(isObj) : [];
    if (!days.length) return h + na('뉴스 자료가 아직 없습니다. 다음 자동 실행 뒤에 채워집니다.') + footer(meta);
    h += '<p class="muted small">시장이 평소보다 크게 움직인 날에 나온 뉴스 제목만 모았습니다. 점수는 매기지 않고, 그날 나온 뉴스일 뿐 원인이라고 단정하지 않습니다.</p>';
    var d0 = days[0];
    var mx = arr(d0.moves).filter(isObj).reduce(function (a, m) { return typeof m.x === 'number' && m.x > a ? m.x : a; }, 0);
    if (!(d0.big && arr(d0.items).length)) {
      h += '<section class="card"><h2>가장 최근 거래일 <span class="tname">' + esc(d0.date || '') + '</span></h2>' +
        '<p class="mvrow">' + moveChips(d0.moves) + '</p>' +
        '<p class="muted small">' + (d0.big ? '평소보다 크게 움직인 날인데, 그날 받은 뉴스 제목이 없습니다.'
          : '최근 60거래일 움직임에 견주면 평소 범위 안입니다' + (mx > 0 ? '(가장 큰 것이 평소의 ' + fmt(mx) + '배)' : '') + '. 핵심으로 고른 뉴스가 없습니다.') + '</p></section>';
    }
    var big = days.filter(function (d, i) { return d.big && (arr(d.items).length || i > 0); }).slice(0, SIMPLE ? 3 : 6);
    if (big.length) {
      h += big.map(function (d) {
        var it = arr(d.items).slice(0, SIMPLE ? 5 : 8);
        return '<section class="card"><h2>' + esc(d.date || '') + ' ' + badge('크게 움직인 날', 'warn') + '</h2><p class="mvrow">' + moveChips(d.moves) + '</p>' +
          (it.length ? '<ul class="nlist">' + it.map(function (x) { return newsItem(x, n.feeds); }).join('') + '</ul>'
            : '<p class="muted small">이날 모아 둔 뉴스 제목이 없습니다.</p>') + '</section>';
      }).join('');
    } else if (!d0.big) {
      h += '<section class="card"><p class="muted">최근 ' + days.length + '거래일 동안 크게 움직인 날의 뉴스가 없습니다.</p></section>';
    }
    if (arr(n.latest).length) {
      h += '<details class="fold"><summary>그 밖의 최근 뉴스 (참고)</summary><ul class="nlist">' +
        arr(n.latest).slice(0, SIMPLE ? 5 : 10).map(function (x) { return newsItem(x, n.feeds); }).join('') + '</ul></details>';
    }
    h += '<p class="muted small outlink">더 많은 실시간 뉴스는 <a href="https://www.saveticker.com/news" target="_blank" rel="noopener noreferrer">세이브티커</a>에서 볼 수 있습니다. 바깥 사이트이며, 자동 수집을 막아 두어 이 앱이 가져오지는 못합니다.</p>';
    if (isObj(n.rule)) {
      h += '<section class="card quiet x-detail"><h2>고르는 규칙과 한계</h2><p class="small">' + esc(n.rule.text || '') + '</p><ul class="small muted plain">' +
        arr(n.rule.limits).map(function (x) { return '<li>' + esc(x) + '</li>'; }).join('') + '</ul></section>';
    }
    return h + simpleNote() + footer(meta);
  }

  /* ---------------- 다가오는 일정 (events.json, 2026-12-11 Hee "다 지난 내용") ----------------
     시각은 휴대폰 시각으로 바꿔 보여 주고, 이미 지난 일정은 자료를 새로 받기 전이라도 여기서 바로 뺀다. */
  var EV_KIND = { fomc: '금리', cpi: '물가', pce: '물가', jobs: '고용', jolts: '고용', gdp: '성장', earn: '실적', holiday: '휴장', early: '휴장' };
  var WD = '일월화수목금토';
  function evItems(ev, econ) {
    var now = Date.now();
    var list = isObj(ev) ? arr(ev.items).filter(isObj) : [];
    if (!list.length && isObj(econ)) {       /* events.json이 아직 없을 때(첫 배포 직후): 예전 경제 일정 목록 */
      list = arr(econ.calendar).filter(isObj).map(function (c) { return { date: c.date, title: c.event, src: c.source, kind: '' }; });
    }
    return list.filter(function (x) {
      if (!has(x.date)) return false;
      var end = has(x.end) ? Date.parse(x.end) : Date.parse(x.date + 'T23:59:00-05:00');
      return !(end < now);
    }).map(function (x, i) { return { x: x, i: i, n: evWhen(x).n }; }).sort(function (a, b) { return a.n - b.n || a.i - b.i; }).map(function (o) { return o.x; });
  }
  function evDayDiff(d) {          /* 휴대폰 날짜로 오늘부터 며칠 뒤인가 */
    var t = new Date(); t.setHours(0, 0, 0, 0);
    var x = new Date(d.getFullYear(), d.getMonth(), d.getDate());
    return Math.round((x - t) / 86400000);
  }
  function evDday(n) { return n <= 0 ? '오늘' : n === 1 ? '내일' : n === 2 ? '모레' : n + '일 뒤'; }
  function evClock(d) {
    var h = d.getHours(), m = d.getMinutes();
    if (h === 0) return '0시' + (m ? ' ' + m + '분' : '');      /* '밤 12시'는 어느 날 밤인지 헷갈려서 */
    var part = h < 6 ? '새벽' : h < 12 ? '오전' : h < 18 ? '오후' : '밤';
    var hh = h % 12 === 0 ? 12 : h % 12;
    return part + ' ' + hh + '시' + (m ? ' ' + m + '분' : '');
  }
  function evDate(d) { return (d.getMonth() + 1) + '월 ' + d.getDate() + '일(' + WD[d.getDay()] + ')'; }
  /* → { when: '12월 17일(목) 새벽 4시', dd: '6일 뒤', n: 6 } */
  function evWhen(x) {
    if (has(x.at)) {
      var d = new Date(x.at);
      if (!isNaN(d)) { var n = evDayDiff(d); return { when: evDate(d) + ' ' + evClock(d) + (x.approx ? '쯤' : ''), dd: evDday(n), n: n }; }
    }
    var p = String(x.date).split('-'), u = new Date(+p[0], +p[1] - 1, +p[2]);
    var n2 = evDayDiff(u);
    return { when: evDate(u) + ' <span class="muted small">미국 날짜</span>', dd: n2 < 0 ? '오늘' : evDday(n2), n: n2 };
  }
  function evLine(x, opt) {
    var w = evWhen(x), kind = EV_KIND[x.kind] || '';
    var near = w.n <= 1;
    return '<li class="ev' + (x.big ? ' big' : '') + (near ? ' near' : '') + '"><span class="evdd">' + esc(w.dd) + '</span><span class="evb">' +
      '<b class="evt">' + (kind ? '<span class="evk ' + esc(x.kind) + '">' + kind + '</span> ' : '') + esc(x.title || '–') +
      (x.est ? ' ' + badge('날짜 추정', 'warn') : '') + '</b>' +
      '<span class="evw">' + w.when + (has(x.when) ? ' · ' + esc(x.when) : '') + '</span>' +
      (opt && opt.note && has(x.note) ? '<span class="evn muted small">' + esc(x.note) + '</span>' : '') + '</span></li>';
  }
  /* 홈: 7일 안 일정(최대 max개). 3개가 안 되면 가까운 순으로 3개까지 채운다 */
  function evSoon(list, max) {
    var soon = list.filter(function (x) { return evWhen(x).n <= 7; });
    return (soon.length >= 3 ? soon : list.slice(0, 3)).slice(0, max);
  }
  function evHomeBlock(ev, econ) {
    var list = evItems(ev, econ);
    if (!list.length) return '';
    var pick = evSoon(list, 4);
    return '<section class="card evcard"><h2>다가오는 일정</h2><ul class="evlist">' + pick.map(function (x) { return evLine(x); }).join('') + '</ul>' +
      '<a class="more" href="#/econ/cal">일정 모두 보기 ›</a></section>';
  }
  function evView(ev, econ, infos) {
    var list = evItems(ev, econ);
    var h = '<p class="muted small">이미 지난 일정은 자동으로 빠집니다. 시각은 이 휴대폰 시각(한국이면 한국 시각)입니다.</p>';
    if (!list.length) return h + na('다가오는 일정 자료가 아직 없습니다. 다음 자동 실행 뒤에 채워집니다.');
    /* 2026-12-22: 시각이 있는 일정(한국 날짜)과 날짜만 있는 일정(미국 날짜)이 섞이면 순서가 어긋나, 앞에서부터 세어 자르면 금리 결정이 빠지고 같은 실적이 두 번 나올 수 있었다 */
    var wk = list.filter(function (x) { return evWhen(x).n <= 7; });
    var later = list.filter(function (x) { return evWhen(x).n > 7; });
    if (wk.length) h += section('이번 주 (7일 안)', '<ul class="evlist">' + wk.map(function (x) { return evLine(x, { note: true }); }).join('') + '</ul>');
    if (later.length) {
      var first = later.slice(0, wk.length ? 6 : 10), rest = later.slice(first.length);
      h += section(wk.length ? '그 뒤' : '다가오는 일정', '<ul class="evlist">' + first.map(function (x) { return evLine(x, { note: !SIMPLE }); }).join('') + '</ul>' +
        (rest.length ? subFold('evmore', '더 뒤의 일정 ' + rest.length + '개', '<ul class="evlist">' + rest.map(function (x) { return evLine(x); }).join('') + '</ul>') : ''));
    }
    if (isObj(ev)) {
      var warn = [];
      if (ev.econ_stale) warn.push('경제 발표 일정(BLS)이 얼마 남지 않았고, 새 날짜를 아직 받지 못했습니다.');
      if (ev.earn_old) warn.push('이번에 실적 발표일을 새로 받지 못해 이전에 받은 날짜를 보여 줍니다.');
      if (warn.length) h += '<ul class="notes">' + warn.map(function (w) { return '<li>⚠ ' + esc(w) + '</li>'; }).join('') + '</ul>';
      if (arr(infos).length) h += '<ul class="notes">' + infos.map(function (w) { return '<li>ⓘ ' + esc(w.text) + '</li>'; }).join('') + '</ul>';
      h += '<p class="muted small">' + (has(ev.note) ? esc(ev.note) + ' ' : '') + (has(ev.generated_at) ? '일정 확인 ' + esc(fmtUtcLocal(ev.generated_at)) : '') + '</p>';
    }
    return h;
  }
  function fmtUtcLocal(iso) {
    var d = new Date(iso);
    return isNaN(d) ? String(iso) : evDate(d) + ' ' + evClock(d);
  }
  /* 기업 카드: 다음 실적 발표 / 막 발표했는데 공시 자료에 아직 없음 */
  function coJustReported(c, ev) {
    var rec = isObj(ev) && isObj(ev.recent_earn) ? ev.recent_earn[String(c.ticker || '')] : null;
    return has(rec) && (!has(c.filed) || String(rec) > String(c.filed));
  }
  function coEarnLine(c, ev) {
    if (!isObj(ev)) return '';
    var tk = String(c.ticker || ''), out = '';
    var rec = isObj(ev.recent_earn) ? ev.recent_earn[tk] : null;
    if (coJustReported(c, ev)) {
      var p = String(rec).split('-');
      out += '<p class="warnline">' + (+p[1]) + '월 ' + (+p[2]) + '일(미국 날짜)에 새 실적을 발표했습니다. 아래 숫자는 정식 보고서가 공시 자료에 올라오면(보통 며칠~몇 주) 바뀝니다.</p>';
    }
    var nx = evItems(ev).filter(function (x) { return x.kind === 'earn' && x.tk === tk; })[0];
    if (nx) { var w = evWhen(nx); out += '<p class="coearn"><span class="muted">다음 실적 발표</span> <b>' + w.when + '</b> <span class="muted small">' + esc(w.dd) + (nx.est ? ' · 날짜 추정' : '') + '</span></p>'; }
    return out;
  }

  /* ---------------- 주요 기업 재무 (표시 전용) ---------------- */
  var coCtx = null;      /* 종목 기호 → 기업 자료 (칸을 눌러 차트를 열 때 쓴다) */
  var CO_MET = { rev_yoy: ['매출 성장률', '%'], op_margin: ['영업이익률', '%'], net_margin: ['순이익률', '%'], per: ['후행 PER', '배'] };
  var CO_PERS = [['5y', '5년', 5 * YEAR], ['10y', '10년', 10 * YEAR], ['all', '전체', 0]];
  function coCell(label, val, sub, pts, tk, key) {
    var inner = '<span class="colab">' + esc(label) + '</span><b class="coval">' + val + '</b>' +
      (SIMPLE ? '' : '<span class="cospk">' + spark(pts) + '</span>') + (sub ? '<span class="cosub">' + esc(sub) + '</span>' : '');
    if (SIMPLE || !tk || tsPts(pts).length < 2) return '<div class="cocell">' + inner + '</div>';
    return '<button type="button" class="cocell cobtn" data-act="cotrend" data-k="' + esc(tk) + '" data-v="' + key + '" aria-expanded="false">' + inner + '</button>';
  }
  function coChart(c, key) {
    var m = CO_MET[key];
    if (!m) return na();
    var src = mkSrc(tsPts(isObj(c.series) ? c.series[key] : null), false);
    var h = src ? icCreate({ kind: 'co', srcs: [src], pers: CO_PERS, def: 'all', unit: m[1], name: (c.name || c.ticker || '') + ' ' + m[0] }) : null;
    return '<h4>' + esc(m[0]) + ' 추이' + (m[1] ? ' (' + esc(m[1]) + ')' : '') + '</h4>' + (h || na('추이 자료 없음'));
  }
  function companiesView(f, ev) {
    var list = isObj(f) ? arr(f.companies).filter(isObj) : [];
    if (!list.length) return na('기업 재무 자료가 아직 없습니다. 다음 자동 실행 뒤에 채워집니다.');
    var capTxt = function (v) { return typeof v !== 'number' ? '' : (v >= 1000 ? '약 ' + fmt(Math.round(v / 100) / 10) + '조 달러' : '약 ' + fmt(Math.round(v / 10) * 100) + '억 달러'); };
    var h = '<p class="muted small">' + (has(f.rule) ? esc(f.rule) + ' ' : '') + '공시된 실적으로 계산한 값이며 전망치는 없습니다.' + (SIMPLE ? '' : ' 칸을 누르면 지난 추이를 큰 차트로 볼 수 있습니다.') + '</p>';
    coCtx = {};
    var coCard = function (c) {
      var s = isObj(c.series) ? c.series : {};
      var tk = String(c.ticker || '');
      if (tk) coCtx[tk] = c;
      var per = has(c.per) ? fmt(c.per) + '<small>배</small>' : (typeof c.eps_ttm === 'number' && c.eps_ttm <= 0 ? '적자' : '–');
      var pr = isObj(c.per_range) ? c.per_range : null;
      return '<article class="card co"><header class="mhead"><h2>' + esc(c.name || c.ticker || '') + ' <span class="tname">' + esc(c.ticker || '') + '</span></h2>' +
        (has(c.price) ? '<span class="muted small">' + fmt(c.price) + '달러</span>' : '') + '</header>' +
        (typeof c.mcap_bn === 'number' ? '<p class="muted small corank">' + (typeof c.rank === 'number' ? '<b>' + c.rank + '위</b> · ' : '') + '시가총액 ' + capTxt(c.mcap_bn) + '</p>' : '') + '<div class="cogrid">' +
        coCell('매출 성장률', has(c.rev_yoy_ttm) ? sgn(c.rev_yoy_ttm) + '<small>%</small>' : '–', '1년 전 대비', s.rev_yoy, tk, 'rev_yoy') +
        (SIMPLE ? '' : coCell('영업이익률', has(c.op_margin) ? fmt(c.op_margin) + '<small>%</small>' : '–', '', s.op_margin, tk, 'op_margin')) +
        (SIMPLE ? '' : coCell('순이익률', has(c.net_margin) ? fmt(c.net_margin) + '<small>%</small>' : '–', '', s.net_margin, tk, 'net_margin')) +
        coCell('후행 PER', per, has(c.per_pctile) ? (pr && has(pr.since) ? esc(pr.since) + '년 이후 ' : '') + '백분위 ' + fmt(c.per_pctile) : '', s.per, tk, 'per') + '</div>' +
        (SIMPLE || !tk ? '' : '<div class="cochart" id="cc-' + esc(tk) + '" hidden></div>') +
        coEarnLine(c, ev) +
        (typeof c.lag_days === 'number' && c.lag_days > 120 && !coJustReported(c, ev) ? '<p class="warnline">다음 분기 보고서가 공시 자료에 아직 없습니다. 아래는 ' + esc(c.period || '') + ' 분기까지의 값입니다.</p>' : '') +
        '<p class="muted small">' + (has(c.period) ? esc(c.period) + ' 분기까지' : '') + (has(c.filed) ? ' · 공시 ' + esc(c.filed) : '') +
        (pr && !SIMPLE ? ' · PER ' + esc(pr.since || '') + '년부터 보통 ' + fmt(pr.low) + '~' + fmt(pr.high) + '배(가운데 ' + fmt(pr.mid) + ')' : '') + '</p></article>';
    };
    h += list.map(coCard).join('');
    var semis = arr(f.semis).filter(isObj);
    if (!SIMPLE && semis.length) h += '<h2 class="cosub2">반도체 <span class="tname">상위 10곳 밖에서 큰 순서</span></h2>' + semis.map(coCard).join('');
    var oth = arr(f.others).filter(isObj);
    if (!SIMPLE && oth.length) h += '<p class="muted small">그다음 순위: ' + oth.map(function (o) { return (typeof o.rank === 'number' ? o.rank + '위 ' : '') + esc(o.name || o.ticker || ''); }).join(', ') + '</p>';
    if (has(f.note)) h += '<p class="muted small x-detail">ⓘ ' + esc(f.note) + '</p>';
    if (arr(f.missing).length) h += '<p class="muted small">자료를 받지 못한 후보: ' + esc(arr(f.missing).join(', ')) + '</p>';
    return h + simpleNote();
  }

  async function viewEcon(sub) {
    var r = await Promise.all([load('econ'), load('meta')]);
    var e = r[0], meta = r[1];
    sub = sub === 'intl' ? 'intl' : sub === 'co' ? 'co' : sub === 'cal' ? 'cal' : 'us';
    var h = '<h1>경제</h1><div class="seg" role="tablist" aria-label="경제 화면">' +
      '<a role="tab" href="#/econ" aria-selected="' + (sub === 'us') + '">미국</a>' +
      '<a role="tab" href="#/econ/cal" aria-selected="' + (sub === 'cal') + '">일정</a>' +
      '<a role="tab" href="#/econ/intl" aria-selected="' + (sub === 'intl') + '">주요국</a>' +
      '<a role="tab" href="#/econ/co" aria-selected="' + (sub === 'co') + '">주요 기업</a></div>';
    if (sub === 'co') { var rc = await Promise.all([load('fundamentals'), load('events')]); return h + companiesView(rc[0], rc[1]) + footer(meta); }
    if (sub === 'cal') return h + evView(await load('events'), e, arr(meta && meta.warnings).filter(function (w) { return isObj(w) && w.level === 'info' && has(w.text); })) + footer(meta);
    if (!isObj(e)) {
      h += section(sub === 'us' ? '미국 스냅샷' : '주요국 비교', na());
    } else {
      if (has(e.asof)) h += '<p class="muted small">경제 자료 기준 ' + esc(e.asof) + '</p>';
      h += sub === 'us' ? econSnapshot(e, meta) + simpleNote() : econIntl(e);
    }
    h += footer(meta);
    return h;
  }

  /* ---------------- 지표 ---------------- */
  function marketExtras(c) {
    var rows = [];
    switch (c.id) {
      case 'buffett':
        if (has(c.trend_gap_pct)) rows.push(['장기 추세선 대비', sgn(c.trend_gap_pct) + '%']);
        break;
      case 'feargreed':
        if (has(c.source) && c.source !== 'CNN') {
          rows.push(['출처', badge('자체 계산(근사)', 'warn') + ' <span class="muted small">CNN 값을 받지 못해 자체 계산함</span>']);
        } else if (has(c.source)) {
          rows.push(['출처', esc(c.source)]);
          if (has(c.own_note)) rows.push(['비교', esc(c.own_note)]);
          else if (has(c.own_calc)) rows.push(['비교', '자체 계산(근사) ' + fmt(c.own_calc) + '점']);
        }
        break;
      case 'vix':
        if (has(c.ratio_vix3m)) rows.push(['VIX/VIX3M', fmt(c.ratio_vix3m) + ' <span class="muted small">(1보다 크면 단기 공포가 더 큼)</span>']);
        break;
      case 'hy':
        if (has(c.baa10y)) rows.push(['Baa-10년 금리차', fmt(c.baa10y) + '%p']);
        break;
      case 'rates':
        if (has(c.t10y2y)) rows.push(['10년-2년 금리차', sgn(c.t10y2y) + '%p']);
        break;
      case 'trend':
        if (has(c.above200)) rows.push(['200일선 위 종목', fmt(c.above200) + (has(c.of) ? ' / ' + fmt(c.of) : '') + '개']);
        break;
    }
    if (isObj(c.cross_check)) {
      var x = c.cross_check;
      rows.push(['교차 확인', esc(x.name || '') + ' ' + fmt(x.value) +
        (has(x.pctile) ? ' · 백분위 ' + fmt(x.pctile) + (has(x.period) ? ' <span class="muted small">(' + esc(x.period) + ' 기준)</span>' : '') : '') +
        (has(x.asof) ? ' <span class="muted small">(' + esc(x.asof) + ')</span>' : '')]);
    }
    if (c.id !== 'feargreed' && has(c.source) && c.source !== 'CNN' && /fear|공포/.test(String(c.name))) {
      rows.push(['출처', badge('자체 계산(근사)', 'warn')]);
    }
    return rows;
  }
  var marketCtx = null;
  function cardSeries(c) {
    return isObj(c.series) && Object.keys(c.series).some(function (k) { return tsPts(c.series[k]).length >= 2; });
  }
  function marketChart(i) {
    var c = marketCtx && marketCtx.cards[i];
    if (!c) return na();
    /* 두 번째 계열: 통화량은 잔액, 공포탐욕·하이일드는 더 긴 다른 계열(섞지 않고 버튼으로 바꿔 봄) */
    var okSer = function (s) { return isObj(s) && Object.keys(s).some(function (k) { return tsPts(s[k]).length >= 2; }); };
    var lvl = okSer(c.level_series), gen = !lvl && okSer(c.alt_series);
    var labs = gen && arr(c.alt_labels).length === 2 ? c.alt_labels : ['증가율', '잔액(조 달러)'];
    var alt = (lvl || gen) && marketCtx.alt[i] === 'level';
    var h = '';
    if (lvl || gen) {
      h += '<div class="seg small" role="group" aria-label="무엇을 볼지">' +
        '<button type="button" data-act="malt" data-k="' + i + '" data-v="rate" aria-pressed="' + !alt + '">' + esc(labs[0]) + '</button>' +
        '<button type="button" data-act="malt" data-k="' + i + '" data-v="level" aria-pressed="' + alt + '">' + esc(labs[1]) + '</button></div>';
    }
    var it = !alt ? c : lvl ? { name: c.name + ' 잔액', unit: '조$', series: c.level_series } : { name: c.name + ' ' + labs[1], unit: c.alt_unit || c.unit || '', series: c.alt_series };
    return h + (indChart(it) || na('추이 자료 없음'));
  }
  function marketCard(c, i, open) {
    if (!isObj(c)) return '';
    var u = chgUnit(c.unit);
    var can = cardSeries(c);
    var main = '<p class="mval big">' + fmt(c.value) + '<small>' + esc(c.unit || '') + '</small></p>' +
      '<span class="mspk">' + spark(sparkPts(c)) + (can ? '<span class="mopen">' + (open ? '접기 ▴' : '추이 보기 ▾') + '</span>' : '') + '</span>';
    var h = '<article class="card mbig' + (c.core ? ' core' : '') + '" id="m-' + esc(c.id || i) + '"><header class="mhead"><h2>' + esc(c.name || '–') + '</h2>' + band(c) + '</header>' +
      (can ? '<button type="button" class="mmain" data-act="mtrend" data-k="' + i + '" aria-expanded="' + !!open + '">' + main + '</button>' +
        '<div class="mchart" id="mc-' + i + '"' + (open ? '' : ' hidden') + '>' + (open ? marketChart(i) : '') + '</div>'
        : '<div class="mmain">' + main + '</div>') +
      (has(c.text) ? '<p class="mtext">' + esc(c.text) + '</p>' : '') +
      favBar(c, true) +
      /* 월간 자료는 1주 변화가 곧 1개월 변화(같은 숫자 두 번) → 1주는 뺀다(2026-12-10) */
      '<p class="mchg">' + (c.freq === '월간' ? '' : '<span>1주 ' + chgN(c.chg_1w, u) + '</span>') + '<span>1개월 ' + chgN(c.chg_1m, u) + '</span>' +
      (typeof c.chg_3m === 'number' ? '<span>3개월 ' + chgN(c.chg_3m, u) + '</span>' : '') +
      (typeof c.chg_1y === 'number' ? '<span>1년 ' + chgN(c.chg_1y, u) + '</span>' : '') + '</p>';
    /* 백분위 풀이·출처·교차 확인·계산 메모·근거 글은 접어 둔다(2026-12-09 Hee: 점점 복잡해짐 → 단순하게) */
    var more = '';
    var rd = isObj(c.reading) ? c.reading : null;
    if (rd && has(rd.note)) more += '<p class="favnote">' + esc(rd.note) + '</p>';
    if (has(c.pctile)) more += '<p class="mpct">백분위 <b>' + fmt(c.pctile) + '</b>' + (c.id === 'feargreed' && c.source === 'CNN'
        /* 공포탐욕: 위 점수(CNN)와 백분위(앱 자체 근사 점수들과 견줌)가 다른 숫자라 헷갈리지 않게 풀어 쓴다 (2026-12-08 Hee 질문) */
        ? ' <span class="muted small">(지금 CNN ' + fmt(c.value) + '점이 ' + (rd && has(rd.since) ? esc(rd.since) + '년부터 ' : '과거 ') + '앱이 계산한 근사 점수들 중 몇 % 위치인지. 점수 자체가 아님)</span>'
        : (has(c.pctile_period) ? ' <span class="muted small">(' + esc(c.pctile_period) + ' 기준)</span>' : '')) + '</p>';
    more += kv(marketExtras(c)) || '';
    if (has(c.note)) more += '<p class="muted small">ⓘ ' + esc(c.note) + '</p>';
    if (more) h += subFold('m-more-' + esc(c.id || i), '근거·백분위·출처', more);
    h += '<p class="muted small">' + (has(c.asof) ? esc(c.asof) + ' 기준' : '기준일 자료 없음') +
      (has(c.ref_period) ? ' · ' + esc(c.ref_period) + ' 값' : '') +
      (isLate(c) ? ' · ' + badge(c.stale_days + '거래일 전 값', 'warn') : '') + '</p></article>';
    return h;
  }
  async function viewMarket(focus) {
    var r = await Promise.all([load('market'), load('meta')]);
    var m = r[0], meta = r[1];
    var h = '<h1>지표</h1>';
    var sp = splitCore(m && m.cards);
    var all = sp.core.concat(sp.rest);
    marketCtx = { cards: all, alt: {} };
    if (!all.length) h += section('시장 지표', na());
    else {
      h += '<p class="muted small">자료 기준 ' + dataTime(meta, m) + ' · 카드의 숫자나 작은 선을 누르면 기간별 추이 차트가 열립니다.</p>';
      var card = function (c, i) {
        var open = has(focus) && String(c.id) === focus;
        if (open) scrollTarget = 'm-' + c.id;
        return safe(function () { return marketCard(c, i, open); });
      };
      var stb = safe(function () { return sentBlock(m.sentiment); }) || '';
      var stOk = isObj(m.sentiment) && arr(m.sentiment.items).some(function (it) { return isObj(it) && it.passed === true; });
      if (SIMPLE) {
        var pick = simpleCards(all);
        var foc = all.filter(function (c) { return has(focus) && String(c.id) === focus && pick.indexOf(c) < 0; });
        h += '<h2 class="secttl">가장 중요한 지표 ' + pick.length + '가지</h2>' + pick.concat(foc).map(function (c) { return card(c, all.indexOf(c)); }).join('') + simpleNote();
        if (stOk && sentOnNow(m.sentiment).length) h += stb;
      } else {
        if (sp.core.length) h += '<h2 class="secttl">핵심 지표</h2>' + sp.core.map(function (c, i) { return card(c, i); }).join('');
        h += stb;          /* 심리 쏠림: 통과 신호(업종 폭 극단)가 있어 핵심 지표 바로 아래. 나머지 값은 칸 안에서 접힘·흐림 */
        /* 그 밖의 지표는 한 줄씩 접어 둔다(이름·값·우호/부담만 보이고 누르면 카드 전체). 홈에서 눌러 온 지표는 펼쳐진다 */
        if (sp.rest.length) h += '<h2 class="secttl" id="rest">그 밖의 지표 <small class="muted">누르면 펼쳐집니다</small></h2>' + sp.rest.map(function (c, i) {
          var rd = isObj(c.reading) ? c.reading : null, hf = dirOk(c);
          var open = has(focus) && String(c.id) === focus;
          return '<details class="fold mfold"' + (open ? ' open' : '') + '><summary><span class="mfs"><span class="mfn">' + esc(c.name || '–') + '</span>' +
            '<b class="mfv">' + fmt(c.value) + '<small>' + esc(c.unit || '') + '</small></b>' +
            '<b class="favword ' + (hf ? (TONE[rd.tone] || 'mid') : 'none') + '">' + (hf ? esc(rd.tone) : esc(bandWord(c))) + '</b></span></summary>' +
            card(c, sp.core.length + i) + '</details>';
        }).join('');
      }
    }
    h += footer(meta);
    return h;
  }

  /* ---------------- 복리 계산기 (2026-12-13 Hee 요청) ----------------
     시작 금액 × (1 + 연 수익률)^기간 = 최종 금액. 네 칸 중 세 칸을 넣으면 남은 한 칸을 계산한다.
     QQQ·SPY 비교: 내가 넣은 수익률 대신 두 종목의 실제 과거 연 수익률(growth.json)을 넣고 같은 계산을 한다.
     2026-12-14 Hee "세금, 수수료 빼고로 계산": 기본은 세금·수수료를 뺀, 손에 쥐는 돈.
       사고팔 때 비용(수수료+환전) 한 번에 CALC.cost%(기본 0.25%), 판 해에 해외주식 양도세 22%(수익에서 250만 원 공제, 수수료는 수익에서 뺌),
       QQQ·SPY는 배당 몫(rate − price_rate)에 배당세 15.4%. 운용 보수는 이미 가격에 빠져 있다. 내가 넣은 수익률은 배당 몫을 몰라 배당세를 따로 빼지 않는다. */
  var LS_CALC = 'gv_calc';
  var CALC_KEYS = ['p', 'r', 'n', 'f'];
  var CALC_NAME = { p: '시작 금액', r: '연 수익률', n: '기간', f: '최종 금액' };
  var TAX_CG = 0.22, TAX_DED = 2500000, TAX_DIV = 0.154;
  var CALC = (function () {
    var c = null;
    try { c = JSON.parse(lsGet(LS_CALC) || 'null'); } catch (e) { c = null; }
    if (!isObj(c) || !isObj(c.v)) c = { v: {}, auto: null };
    if (typeof c.tax !== 'boolean') c.tax = true;
    if (!(typeof c.cost === 'number' && c.cost >= 0 && c.cost < 10)) c.cost = 0.25;
    if (!(typeof c.inflation === 'number' && c.inflation >= 0 && c.inflation <= 20)) c.inflation = 2;
    c.hold = null;   /* 자동 답을 지운 칸(다시 열면 풀린다) */
    return c;
  })();
  var GROWTH = null;
  function calcSave() { lsSet(LS_CALC, JSON.stringify({ v: CALC.v, auto: CALC.auto, tax: CALC.tax, cost: CALC.cost, inflation: CALC.inflation })); }
  /* '1,000만', '1억 2000만', '5000000' 모두 받는다 */
  function calcNum(key, s) {
    s = String(s == null ? '' : s).replace(/[,\s원%년]/g, '');
    if (s === '') return null;
    if (key === 'p' || key === 'f') {
      /* '1000만'뿐 아니라 '1천만', '3백만', '1억 5천만'도 읽는다(2026-12-23) */
      var PART = '(?:\\d+(?:\\.\\d+)?[천백십]?|[천백십])+', m = s.match(new RegExp('^(?:(' + PART + ')조)?(?:(' + PART + ')억)?(?:(' + PART + ')만)?(' + PART + ')?$'));
      if (!m || !(m[1] || m[2] || m[3] || m[4])) return NaN;
      var part = function (w) {
        var sum = 0;
        String(w || '').replace(/(\d+(?:\.\d+)?)?([천백십])|(\d+(?:\.\d+)?)/g, function (_, n, u, one) { sum += u ? (n ? +n : 1) * { '천': 1000, '백': 100, '십': 10 }[u] : +one; return ''; });
        return sum;
      };
      return part(m[1]) * 1e12 + part(m[2]) * 1e8 + part(m[3]) * 1e4 + part(m[4]);
    }
    return /^-?\d+(?:\.\d+)?$|^-?\.\d+$/.test(s) ? +s : NaN;
  }
  /* 원 읽기: 123456789 → '1억 2,346만 원' */
  function korWon(x) {
    if (!isFinite(x)) return '–';
    var neg = x < 0; x = Math.abs(Math.round(x));
    var jo = Math.floor(x / 1e12), eok = Math.floor((x % 1e12) / 1e8), man = Math.round((x % 1e8) / 1e4), won = x % 1e4;
    if (man === 10000) { man = 0; eok += 1; }
    if (eok === 10000) { eok = 0; jo += 1; }
    var p = [];
    if (jo) p.push(jo.toLocaleString('ko-KR') + '조');
    if (eok) p.push(eok.toLocaleString('ko-KR') + '억');
    if (man) p.push(man.toLocaleString('ko-KR') + '만');
    if (!p.length) p.push(won.toLocaleString('ko-KR'));
    return (neg ? '-' : '') + p.join(' ') + ' 원';
  }
  function calcShow(key, x) {
    if (key === 'p' || key === 'f') return Math.round(x).toLocaleString('ko-KR');
    if (key === 'r') return String(+x.toFixed(2));
    return String(+x.toFixed(1));
  }
  function calcRate(x) { return String(+x.toFixed(2)) + '%'; }
  function calcYears(n) {
    var y = Math.floor(n + 1e-9), mo = Math.round((n - y) * 12);
    if (mo === 12) { y += 1; mo = 0; }
    return (y ? y + '년' : '') + (mo ? (y ? ' ' : '') + mo + '개월' : '') || '0년';
  }
  /* 1년에 불어나는 배수. QQQ·SPY는 배당 몫에만 배당세를 뺀다 */
  function calcG(rate, priceRate) {
    if (!CALC.tax || typeof priceRate !== 'number') return 1 + rate / 100;
    var gp = 1 + priceRate / 100, div = (1 + rate / 100) / gp - 1;
    return gp * (1 + div * (1 - TAX_DIV));
  }
  /* 시작 금액 p를 배수 g로 n년 → 손에 쥐는 돈과 그 내역 */
  function calcF(p, g, n) {
    var gross = p * Math.pow(g, n);
    if (!CALC.tax) return { f: gross, gross: gross, fee: 0, tax: 0 };
    var c = CALC.cost / 100, v = p * (1 - c) * Math.pow(g, n), sell = v * (1 - c);
    var tax = Math.max(0, sell - p - TAX_DED) * TAX_CG;
    /* 비용은 '낸 돈'이 아니라 비용 때문에 줄어든 돈 전체로 적는다. 살 때 낸 비용이 불어났을 몫까지 들어가야 내역을 더해 맞는다(2026-12-23) */
    return { f: sell - tax, gross: gross, fee: gross - sell, tax: tax };
  }
  /* 세 값으로 남은 하나를 푼다(세금·수수료를 빼면 식이 꺾여서 나눠 찾기로). 답이 없으면 { err } */
  function calcSolve(miss, v, g) {
    if (g == null && v.r != null) g = 1 + v.r / 100;
    if (miss === 'f') return { x: calcF(v.p, g, v.n).f };
    var fn, lo, hi;
    if (miss === 'p') {
      if (!CALC.tax) return { x: v.f / Math.pow(g, v.n) };
      fn = function (x) { return calcF(x, g, v.n).f; }; lo = 0; hi = Math.max(v.f, 1);
      for (var i = 0; i < 200 && fn(hi) < v.f; i++) hi *= 2;
      if (fn(hi) < v.f) return { err: '이 수익률과 기간으로는 그 금액을 만들 수 없습니다.' };
    } else if (miss === 'r') {
      if (!CALC.tax) return { x: (Math.pow(v.f / v.p, 1 / v.n) - 1) * 100 };
      fn = function (x) { return calcF(v.p, 1 + x / 100, v.n).f; }; lo = -99.99; hi = 1000;
      if (fn(hi) < v.f) return { err: '연 1,000%로도 닿지 않습니다.' };
      if (fn(lo) > v.f) return { err: '그 금액은 시작 금액에서 수수료만 빼도 더 큽니다.' };
    } else {
      var f0 = calcF(v.p, g, 0).f, f1 = calcF(v.p, g, 1000).f;
      if (Math.abs(g - 1) < 1e-12) return { err: '수익률이 0%면 금액이 늘지도 줄지도 않아 그 금액에 닿지 않습니다.' };
      var up = f1 > f0;
      if (up ? v.f <= f0 : v.f >= f0) return { err: up ? (CALC.tax ? '최종 금액이 시작 금액에서 사고팔 때 비용을 뺀 것보다 작아 기간이 나오지 않습니다.' : '최종 금액이 시작 금액보다 작은데 수익률이 플러스라 닿을 수 없습니다.') : '수익률이 마이너스면 시작 금액보다 커질 수 없습니다.' };
      if (up ? v.f > f1 : v.f < f1) return { err: '1,000년이 넘게 걸려 계산하지 않습니다.' };
      if (!CALC.tax) return { x: Math.log(v.f / v.p) / Math.log(g) };
      fn = function (x) { var y = calcF(v.p, g, x).f; return up ? y : -y; }; lo = 0; hi = 1000;
      var t = up ? v.f : -v.f;
      for (var k = 0; k < 200; k++) { var m2 = (lo + hi) / 2; if (fn(m2) < t) lo = m2; else hi = m2; }
      return { x: (lo + hi) / 2 };
    }
    for (var j = 0; j < 200; j++) { var m = (lo + hi) / 2; if (fn(m) < v.f) lo = m; else hi = m; }
    return { x: (lo + hi) / 2 };
  }
  function calcCheck(key, x) {
    if (x == null) return null;
    if (isNaN(x)) return key === 'p' || key === 'f' ? '숫자로 넣어 주세요 (예: 10000000 또는 1000만)' : '숫자로 넣어 주세요';
    if ((key === 'p' || key === 'f') && !(x > 0)) return '0보다 큰 금액을 넣어 주세요';
    if (key === 'r' && !(x > -100)) return '-100%보다 커야 합니다';
    if (key === 'r' && x > 1000) return '1,000% 아래로 넣어 주세요';
    if (key === 'n' && !(x > 0)) return '0보다 큰 기간을 넣어 주세요';
    if (key === 'n' && x > 200) return '200년 아래로 넣어 주세요';
    return null;
  }
  function calcBlock() {
    var row = function (k, unit, ph) {
      var auto = CALC.auto === k;
      return '<div class="cf' + (auto ? ' auto' : '') + '" data-k="' + k + '"><label for="cf-' + k + '">' + CALC_NAME[k] + ' <small class="muted">' + unit + '</small></label>' +
        '<input id="cf-' + k + '" data-calc="' + k + '" type="text" inputmode="decimal" enterkeyhint="done" autocomplete="off" placeholder="' + ph + '" value="' + esc(CALC.v[k] || '') + '">' +
        '<span class="cfnote" id="cfn-' + k + '"></span></div>';
    };
    var tax = '<div class="seg small" role="group" aria-label="세금·수수료">' +
      '<button type="button" data-act="calctax" data-v="on" aria-pressed="' + CALC.tax + '">세금·수수료 빼고</button>' +
      '<button type="button" data-act="calctax" data-v="off" aria-pressed="' + !CALC.tax + '">빼기 전</button></div>';
    var how = subFold('calctaxhow', '무엇을 빼나요', '<ul class="plain small">' +
      '<li><b>사고팔 때 비용</b>: 살 때와 팔 때 한 번씩 증권사 수수료와 환전 비용을 합쳐 ' +
      '<input class="cfcost" id="cf-cost" data-calccost="1" type="text" inputmode="decimal" value="' + esc(String(CALC.cost)) + '" aria-label="사고팔 때 비용 %">% 뺍니다. 증권사마다 달라 고칠 수 있습니다.</li>' +
      '<li><b>양도소득세</b>: 미국 상장 ETF를 판 해에 수익(수수료를 뺀 값)에서 250만 원을 뺀 나머지의 22%. 끝에 한 해에 다 판다고 봅니다. 여러 해에 나눠 팔면 해마다 250만 원씩 빠져 세금이 줄 수 있습니다.</li>' +
      '<li><b>배당소득세</b>: QQQ·SPY는 실제 배당 몫에 15.4%를 뺍니다. 내가 넣은 수익률은 배당 몫을 몰라 따로 빼지 않습니다.</li>' +
      '<li><b>운용 보수</b>(QQQ 0.20%, SPY 0.09%)는 이미 가격에 빠져 있어 다시 빼지 않습니다.</li>' +
      '<li>국내 상장 ETF, ISA·연금 계좌, 금융소득 종합과세(한 해 이자·배당 2천만 원 넘을 때)는 방식이 달라 반영하지 않습니다.</li></ul>');
    return '<p class="muted small">아는 칸만 넣으세요. 세 칸을 넣으면 남은 한 칸을 계산해 <b class="autotag">자동</b> 표시로 채웁니다. 금액은 10000000처럼 숫자로, 또는 1000만처럼 넣어도 됩니다.</p>' +
      tax + how +
      '<p class="small">시뮬레이션 물가상승률(연): <input class="cfcost" id="cf-inflation" data-calcinflation="1" type="text" inputmode="decimal" value="' + esc(String(CALC.inflation)) + '" aria-label="연 물가상승률 %">% <span id="cf-inflation-note" class="muted"></span></p>' +
      '<div class="calc" id="calcform">' +
      row('p', '원', '예: 1000만') + row('r', '% (세금 전)', '예: 7') + row('n', '년', '예: 10') + row('f', '원', '예: 2000만') +
      '</div><div class="calcout" id="calcout" aria-live="polite"></div>' +
      '<p class="setlab calcsub">QQQ·SPY 실제 과거 수익률로 하면</p>' +
      '<div id="calccmp" aria-live="polite"></div>' +
      '<p><button type="button" class="linkbtn" data-act="calcclear">모두 지우기</button></p>' +
      '<p class="muted small">1년에 한 번 불어나는 연 복리로 계산하고, 중간에 더 넣거나 빼는 돈은 없다고 봅니다. QQQ·SPY 수익률은 배당을 다시 넣은 달러 기준 값이라 환율 변화는 빠져 있습니다. ‘상장 전부터’와 ‘상장 뒤’는 시작일부터 가장 최근 종가까지이고 물가는 빼지 않았습니다.</p>' +
      '<p class="muted small"><b>가상 시뮬레이션</b>은 특정 시기의 운에 휘둘리지 않도록, 상장 뒤 실제 자료(QQQ 1999년~, SPY 1993년~)를 몇 년씩 무작위로 떼어 이어 붙여 같은 기간을 2만 번 만들어 본 결과입니다. 4번 중 3번은 이보다 나았던 <b>보수적인 수치</b>를 크게 보여 주고, 여러 방식 가운데 가장 낮은 값을 고릅니다. 위 줄들과 달리 <b>물가를 뺀</b> 값이고, 닷컴 거품 꼭대기부터의 자료라 위 줄보다 꽤 낮게 나옵니다. 세금·수수료를 켜면 배당세, 사고팔 때 비용, 판 해 양도세까지 뺍니다. 과거가 앞으로도 같다는 뜻은 아닙니다.</p>';
  }
  /* 1.62(2026-12-17 Hee 검수): 1.61은 글자 하나 칠 때마다 20,000번×5방식×3자료×2종목을 새로 돌려 폰에서 화면이 10초 넘게 굳었다.
     그래서 ① 입력이 0.5초 멈춘 뒤 한 번만 계산하고(그동안 줄에 '계산 중') ② 큰 숫자에 쓰는 실제 상장 자료만 먼저 돌리고,
     복원·혼합 자료는 '자세히'를 펼칠 때 계산한다. 씨앗이 같아 값은 1.61과 똑같다. */
  var SIM_CACHE = new Map(), SIM_TIMER = null, SIM_PENDING = false, SIM_OPEN = {}, SIM_LAST = null;
  function calcSimKey(t, mo, principal, target, full) {
    return JSON.stringify([t.ticker, t.monthly && t.monthly.end, mo, principal, target, CALC.tax, CALC.cost, CALC.inflation, !!full]);
  }
  function calcSim(t, n, principal, target, now) {
    var mo = Math.round(n * 12);
    if (!window.CompoundSim || n == null || !Number.isFinite(mo) || mo < 1 || mo > window.CompoundSim.maxMonths) return null;
    var full = !!SIM_OPEN[t.ticker], kf = calcSimKey(t, mo, principal, target, true), kh = calcSimKey(t, mo, principal, target, false);
    if (SIM_CACHE.has(kf)) return SIM_CACHE.get(kf) || null;
    if (!full && SIM_CACHE.has(kh)) return SIM_CACHE.get(kh) || null;
    if (!now) {   /* '자세히'를 막 펼쳤으면 큰 숫자는 그대로 두고 자세한 것만 뒤에서 계산 */
      if (full && SIM_CACHE.get(kh)) { SIM_PENDING = true; return SIM_CACHE.get(kh); }
      return { wait: true };
    }
    var w = window.CompoundSim.simulate(t, mo, { principal: principal, target: target, tax: CALC.tax, cost: CALC.cost, inflation: CALC.inflation, headline: !full });
    if (!w || !w.chosen) w = false;   /* 자료 부족도 기억해 두어 다시 기다리지 않게 */
    if (SIM_CACHE.size >= 12) SIM_CACHE.delete(SIM_CACHE.keys().next().value);
    SIM_CACHE.set(full ? kf : kh, w);
    return w || null;
  }
  var SIM_COL = { p10: '나쁜 경우', p25: '보수적', p50: '가운데' };
  function calcSimDetail(w, tk) {
    if (!w) return '';
    /* 계산을 기다리는 동안에도 같은 자리에 칸을 둔다: 뒤로 가기·새로 고침은 펼친 칸을 순서(번호)로 되살리므로,
       칸이 잠깐 빠지면 아래 칸들이 두 칸씩 밀려 엉뚱한 칸이 열린다(Codex 검토, PR #74) */
    var open = !!SIM_OPEN[tk], ready = !w.wait && w.sets && w.sets.recon;
    var labels = {actual:'실제 상장 자료',recon:'상장 전 복원 자료',mix:'실제+복원 혼합 자료'};
    var body = !ready ? '<p class="muted small">' + (open || w.wait ? '계산 중…' : '펼치면 자료·방식별로 계산합니다.') + '</p>' :
      ['actual','recon','mix'].map(function(k){
        var set=w.sets[k];
        return '<p class="small"><b>'+labels[k]+'</b> · '+set.months+'개월'+(set.months<w.months?' · 기간보다 짧아 같은 시기를 되풀이':'')+'</p>'+
          '<div class="tw"><table class="small cmptbl"><thead><tr><th>방법</th><th class="num">'+SIM_COL.p10+'</th><th class="num">'+SIM_COL.p25+'</th><th class="num">'+SIM_COL.p50+'</th></tr></thead><tbody>'+
          set.rows.map(function(r){var v=r.result;return '<tr><th scope="row">'+esc(r.label)+'</th>'+(v?'<td class="num">'+calcRate(v.p10)+'</td><td class="num">'+calcRate(v.p25)+'</td><td class="num">'+calcRate(v.p50)+'</td>':'<td colspan="3">자료 부족</td>')+'</tr>';}).join('')+
          '</tbody></table></div>';
      }).join('') + '<p class="muted small">모두 물가(연 '+calcRate(CALC.inflation)+')를 뺀 연 수익률이고, '+korWon(w.principal)+'을 넣었다고 본 값입니다. '+
        '<b>나쁜 경우</b>는 10번 중 1번만 이보다 나빴던 값, <b>보수적</b>은 4번 중 1번만 이보다 나빴던 값, <b>가운데</b>는 딱 중간 값입니다. '+
        '방법의 개월 수는 과거에서 한 번에 떼어 오는 묶음 길이입니다(길수록 오르내림의 흐름이 그대로 남습니다). '+
        '국면별은 지난 1년이 −10% 아래, −10~10%, 10% 위였는지에 맞춰 다음 묶음을 고릅니다. '+
        '위기 시작은 과거 가장 나빴던 10% 시기로 시작했다고 본 스트레스 시험이라 확률이 아닙니다. 복원 자료에는 운용 보수(QQQ 연 0.20%, SPY 0.0945%)를 뺐습니다.</p>';
    return '<details class="simdetail" data-tk="'+esc(tk)+'"'+(open?' open':'')+'><summary>시뮬레이션 자세히 (자료·방식별 비교)</summary>' + body + '</details>';
  }
  function calcSimToggle(d) {   /* app의 toggle 듣기에서 부른다 */
    var tk = d.dataset.tk;
    if (!tk) return;
    if (!d.open) { SIM_OPEN[tk] = false; return; }
    if (SIM_OPEN[tk]) return;    /* 다시 그린 칸이 열린 채로 생길 때 또 부르지 않게 */
    SIM_OPEN[tk] = true;
    if (SIM_LAST) { calcCmp(SIM_LAST.vals, SIM_LAST.nAuto); }
  }
  function calcTk(n, principal, target, now) {
    var g = GROWTH;
    if (!isObj(g)) return [];
    return arr(g.tickers).filter(isObj).map(function (t) {
      var W = isObj(t.windows) ? t.windows : {};
      var rows = [['pre', W.pre], ['all', W.all], ['10y', W['10y']], ['same', calcSim(t, n, principal, target, now)]].map(function (x) {
        var w = x[1];
        if (w && !w.short && typeof w.rate === 'number') w.g = calcG(w.rate, w.price_rate);
        return { k: x[0], w: w };
      });
      return W.all ? { t: t, rows: rows } : null;
    }).filter(Boolean);
  }
  /* 세금·수수료 내역 한 줄 */
  function calcBreak(p, o, n) {
    if (!CALC.tax) return '';
    var net = Math.pow(o.f / p, 1 / n) - 1;
    return '세금·수수료 전 ' + korWon(o.gross) + '에서 사고팔 때 비용 때문에 줄어든 돈 ' + korWon(o.fee) + ', 양도세 ' + korWon(o.tax) + (o.tax === 0 ? '(수익이 250만 원 이하)' : '') + '을 뺐습니다. 세금·수수료를 뺀 연 수익률은 ' + calcRate(net * 100) + '입니다.';
  }
  function calcRun() {
    var form = document.getElementById('calcform');
    if (!form) return;
    var vals = {}, bad = false;
    CALC_KEYS.forEach(function (k) {
      var inp = document.getElementById('cf-' + k);
      var x = k === CALC.auto ? null : calcNum(k, inp ? inp.value : '');
      var e = calcCheck(k, x);
      var note = document.getElementById('cfn-' + k);
      if (e) { bad = true; vals[k] = null; if (note) { note.textContent = e; note.className = 'cfnote err'; } }
      else {
        vals[k] = x;
        if (note) { note.className = 'cfnote'; note.textContent = x != null && (k === 'p' || k === 'f') && x >= 1e4 ? '= ' + korWon(x) : ''; }
      }
    });
    var given = CALC_KEYS.filter(function (k) { return vals[k] != null; });
    var out = document.getElementById('calcout');
    var setAuto = function (k, x) {
      CALC_KEYS.forEach(function (q) { var d = form.querySelector('.cf[data-k="' + q + '"]'); if (d) d.classList.toggle('auto', q === k && x != null); });
      if (!k) return;
      var inp = document.getElementById('cf-' + k), note = document.getElementById('cfn-' + k);
      if (inp) inp.value = x == null ? '' : calcShow(k, x);
      if (note) { note.className = 'cfnote'; note.textContent = x == null ? '' : (k === 'p' || k === 'f') ? '= ' + korWon(x) : k === 'n' ? '= ' + calcYears(x) : ''; }
    };
    var msg = '', fname = CALC.tax ? '손에 쥐는 돈' : '최종 금액', nAuto = null;
    if (CALC.auto && given.length < 3) { setAuto(CALC.auto, null); CALC.v[CALC.auto] = ''; CALC.auto = null; }
    if (bad) msg = '<p class="muted">노란 글씨로 표시된 칸을 고치면 계산합니다.</p>';
    else if (given.length === 4) {
      msg = '<p>네 칸이 모두 찼습니다. 계산할 칸 하나를 지워 비워 주세요.</p>';
    } else if (given.length === 3 && CALC_KEYS.filter(function (k) { return vals[k] == null; })[0] === CALC.hold) {
      msg = '<p class="muted">' + CALC_NAME[CALC.hold] + ' 계산 결과를 지웠습니다. 다른 칸을 고치면 다시 계산합니다. 이 칸에 직접 넣고 다른 칸 하나를 비우면 그 칸을 계산합니다.</p>';
    } else if (given.length === 3) {
      var miss = CALC_KEYS.filter(function (k) { return vals[k] == null; })[0];
      var s = calcSolve(miss, vals);
      if (s.err) { setAuto(miss, null); CALC.auto = null; msg = '<p class="cferr">' + esc(s.err) + '</p>'; }
      else {
        CALC.auto = miss; CALC.v[miss] = calcShow(miss, s.x);
        setAuto(miss, s.x);
        if (miss === 'n') nAuto = s.x;   /* 기간을 계산해 채웠을 때도 아래 가상 시뮬레이션 줄이 그 기간으로 나온다 */
        var all = {}; CALC_KEYS.forEach(function (k) { all[k] = k === miss ? s.x : vals[k]; });
        var o = calcF(all.p, 1 + all.r / 100, all.n), mult = o.f / all.p;
        msg = '<p class="calcres"><span class="muted">' + (miss === 'f' ? fname : miss === 'r' ? '연 수익률(세금 전)' : CALC_NAME[miss]) + '</span> <b>' + (miss === 'r' ? '연 ' + calcRate(s.x) : miss === 'n' ? calcYears(s.x) : korWon(s.x)) + '</b></p>' +
          '<p class="muted small">' + korWon(all.p) + '을 연 ' + calcRate(all.r) + '로 ' + calcYears(all.n) + ' 두면 ' + (CALC.tax ? '세금·수수료 빼고 ' : '') + korWon(o.f) + ' (' + (+mult.toFixed(2)) + '배)' + (mult >= 1 ? ', 늘어난 돈 ' + korWon(o.f - all.p) : '') + '. ' + calcBreak(all.p, o, all.n) + '</p>';
      }
    } else {
      if (!given.length) msg = '<p class="muted">세 칸을 넣으면 남은 한 칸이 나옵니다.</p>';
      else {
        var need = CALC_KEYS.filter(function (k) { return vals[k] == null; }).map(function (k) { return CALC_NAME[k]; });
        msg = '<p class="muted">' + (given.length === 2 ? need.join('이나 ') + ' 중 하나를 더 넣으면 나머지가 나옵니다.' : '두 칸을 더 넣어 주세요. 비어 있는 칸: ' + need.join(', ') + '.') + '</p>';
        if (vals.r != null && vals.p != null && given.length === 2) {
          msg += '<p class="muted small">참고로 연 ' + calcRate(vals.r) + '면 ' + (CALC.tax ? '세금·수수료 빼고 ' : '') + [10, 20, 30].map(function (y) { return y + '년 뒤 ' + korWon(calcF(vals.p, 1 + vals.r / 100, y).f); }).join(', ') + '입니다.</p>';
        }
      }
    }
    if (out) out.innerHTML = msg;
    calcCmp(bad ? {} : vals, bad ? null : nAuto);
    calcSave();
  }
  /* QQQ·SPY 수익률을 넣고 같은 계산: 시작+기간 → 최종, 시작+최종 → 기간, 기간+최종 → 필요한 시작 금액 */
  function calcCmp(vals, nAuto, now) {
    var box = document.getElementById('calccmp');
    if (SIM_TIMER) { clearTimeout(SIM_TIMER); SIM_TIMER = null; }
    if (!box) return;
    SIM_LAST = { vals: vals, nAuto: nAuto };
    SIM_PENDING = false;
    var p = vals.p, n = vals.n, f = vals.f, mode, tx = CALC.tax ? '세금·수수료 빼고 ' : '';
    var nSim = n != null ? n : nAuto;
    var tk = calcTk(nSim, p != null ? p : 10000000, p == null && f != null ? f : null, now), waiting = false;
    if (!tk.length) { box.innerHTML = '<p class="muted small">QQQ·SPY 과거 수익률은 다음 자동 계산 때 만들어집니다. 잠시 뒤 다시 열어 보세요.</p>'; return; }
    if (p != null && n != null) mode = 'f';
    else if (p != null && f != null) mode = 'n';
    else if (n != null && f != null) mode = 'p';
    else if (n != null) mode = 'mult';
    var head = mode === 'f' ? korWon(p) + '을 ' + calcYears(n) + ' 두면 ' + tx : mode === 'n' ? korWon(p) + '이 ' + tx + korWon(f) + '이 되려면' :
      mode === 'p' ? calcYears(n) + ' 뒤 ' + tx + korWon(f) + '을 만들려면 처음에' : mode === 'mult' ? calcYears(n) + ' 두면 돈이 ' + tx + '(1,000만 원 기준)' : '';
    var base = 10000000;   /* 시작 금액이 없을 때 배수를 셀 기준(양도세 250만 원 공제 때문에 배수가 금액마다 조금 다르다) */
    var ymd = function (s) { return esc(String(s || '').slice(0, 7)); };
    var notes = [];
    var tables = tk.map(function (o) {
      var trs = o.rows.map(function (x) {
        var w = x.w, lab, res = '', rate = '';
        if (x.k === 'pre') lab = '상장 전부터';
        else if (x.k === 'all') lab = '상장 뒤';
        else if (x.k === '10y') lab = '최근 10년';
        else lab = '가상 시뮬레이션 ' + (nSim != null ? calcYears(nSim) : '기간');
        if (w && w.wait) {
          waiting = true;
          return '<tr class="simwait muted"><th scope="row">' + lab + '</th><td colspan="2" class="small">계산 중…</td></tr>';
        }
        if (!w) {
          var why = x.k === 'same' ? (nSim == null ? '기간을 넣거나 계산하면 나옵니다' : '자료 부족 또는 지원 기간(1개월~200년) 밖') : '자료 없음';
          return '<tr class="muted"><th scope="row">' + lab + '</th><td colspan="2" class="small">' + why + '</td></tr>';
        }
        if (w.short) return '<tr class="muted"><th scope="row">' + lab + '</th><td colspan="2" class="small">자료가 ' + ymd(w.start) + '부터 ' + fmt(Math.floor(w.years)) + '년뿐입니다</td></tr>';
        if (x.k === 'same') {
          var z=w.chosen.result;
          var label='<b>보수적인 수치</b> · 상장 뒤 자료로 ' + w.runs.toLocaleString('ko-KR') + '번';
          rate='<b>연 '+calcRate(z.p25)+'</b><br><small class="muted">물가 뺀 값<br>빼기 전 연 '+calcRate(z.nom25)+'<br>가운데 값 연 '+calcRate(z.p50)+'</small>';
          if (mode === 'f' || mode === 'n') res='<b>'+korWon(z.cash25)+'</b><br><small class="muted">'+(mode==='n'?'그 기간 뒤<br>':'')+'지금 돈 가치로<br>'+korWon(z.realCash25)+'</small>';
          else if (mode === 'p') res='<b>'+korWon(w.need75)+'</b><br><small class="muted">4번 중 3번은 목표에 닿는 금액</small>';
          else if (mode === 'mult') res='<b>'+((z.cash25/base).toFixed(2))+'배</b><br><small class="muted">물가 빼면 '+((z.realCash25/base).toFixed(2))+'배</small>';
          return '<tr class="simrow"><th scope="row">'+lab+'<br><small class="muted">'+label+'</small></th><td class="num">'+rate+'</td>'+(mode?'<td class="num">'+res+'</td>':'')+'</tr>';
        }
        var sub = ymd(w.start) + '부터 · ' + fmt(+(+w.years).toFixed(1)) + '년' + (w.synth ? ' · 이은 자료' : '');
        rate = '연 ' + calcRate(w.rate) + (CALC.tax && typeof w.price_rate === 'number' ? '<br><small class="muted">배당세 빼면 ' + calcRate((w.g - 1) * 100) + '</small>' : '');
        var g = w.g;
        if (mode === 'f') { var r = calcF(p, g, n); res = '<b>' + korWon(r.f) + '</b><br><small class="muted">' + (+(r.f / p).toFixed(2)) + '배</small>'; }
        else if (mode === 'n') { var s = calcSolve('n', { p: p, f: f }, g); res = s.err ? '<small class="muted">닿지 않음</small>' : '<b>' + calcYears(s.x) + '</b>'; }
        else if (mode === 'p') { var s2 = calcSolve('p', { n: n, f: f }, g); res = s2.err ? '<small class="muted">–</small>' : '<b>' + korWon(s2.x) + '</b>'; }
        else if (mode === 'mult') res = '<b>' + (+(calcF(base, g, n).f / base).toFixed(2)) + '배</b>';
        return '<tr' + (w.synth ? ' class="synth"' : '') + '><th scope="row">' + lab + '<br><small class="muted">' + sub + '</small></th><td class="num">' + rate + '</td>' + (mode ? '<td class="num">' + res + '</td>' : '') + '</tr>';
      }).join('');
      var pre = o.rows[0].w;
      if (pre && pre.note) notes.push(esc(o.t.ticker) + ' 상장(' + esc(String(pre.listed || '').slice(0, 7)) + ') 전은 ' + esc(pre.note));
      var rg = isObj(o.t.roll) ? '<p class="muted small cmpnote">상장 뒤 아무 달에 넣고 ' + fmt(o.t.roll.years) + '년 들고 있었다면 연 ' + calcRate(o.t.roll.lo) + ' ~ ' + calcRate(o.t.roll.hi) + ' (세금 전, ' + fmt(o.t.roll.n) + '번)</p>' : '';
      return '<p class="cmphd"><b>' + esc(o.t.ticker) + '</b> <small class="muted">' + esc(String(o.t.name || '').replace(/\s*\(.*\)$/, '')) + '</small></p>' +
        '<div class="tw"><table class="small cmptbl"><thead><tr><th scope="col">기간</th><th scope="col" class="num">연 수익률</th>' + (mode ? '<th scope="col" class="num">' + (mode === 'f' ? '최종 금액' : mode === 'n' ? '걸리는 기간' : mode === 'p' ? '처음에 필요' : '배수') + '</th>' : '') + '</tr></thead><tbody>' + trs + '</tbody></table></div>' + rg + calcSimDetail(o.rows[3].w, o.t.ticker);
    });
    var mine = '';
    if (vals.r != null && mode === 'f') mine = '<p class="small mine">내가 넣은 연 ' + calcRate(vals.r) + '면 <b>' + korWon(calcF(p, 1 + vals.r / 100, n).f) + '</b></p>';
    box.innerHTML = (head ? '<p class="small">' + head + '</p>' : '<p class="muted small">시작 금액과 기간 같은 두 칸을 넣으면 두 종목으로 같은 계산을 해 보여 줍니다.</p>') +
      tables.join('') + mine +
      (notes.length ? '<p class="muted small">이은 자료: ' + notes.join('. ') + '로 이었습니다. 지수 값은 실제이고 배당만 어림이며, 앱의 다른 계산과 같은 방식입니다. 과거 평균 행의 복원 구간은 운용 보수를 빼지 않았고, 시뮬레이션에서는 차감합니다.</p>' : '');
    if (waiting || SIM_PENDING) SIM_TIMER = setTimeout(function () { SIM_TIMER = null; calcCmp(vals, nAuto, true); }, 500);
    if (typeof markTw === 'function') markTw();
  }
  function calcInput(ev) {
    var t = ev.target;
    if (t && t.dataset && t.dataset.calccost) {
      var c = calcNum('r', t.value);
      if (c != null && !isNaN(c) && c >= 0 && c < 10) { CALC.cost = c; calcRun(); }
      return;
    }
    if (t && t.dataset && t.dataset.calcinflation) {
      var v = calcNum('r', t.value), note = document.getElementById('cf-inflation-note');
      if (v != null && Number.isFinite(v) && v >= 0 && v <= 20) { CALC.inflation = v; if (note) note.textContent=''; calcRun(); }
      else if (note) note.textContent='0~20% 입력 (기존 설정 유지)';
      return;
    }
    var k = t && t.dataset && t.dataset.calc;
    if (!k) return;
    /* 자동으로 채운 칸을 고치면 그 칸은 내가 넣은 값이 된다. 그 칸을 다 지우면 답을 다시 채우지 않고 비워 둔다(2026-12-15 Hee).
       다른 칸을 고치면 다시 계산한다 */
    if (CALC.auto === k) { CALC.auto = null; CALC.hold = k; }
    else if (CALC.hold !== k) CALC.hold = null;
    CALC.v[k] = t.value;
    var d = t.closest('.cf'); if (d) d.classList.remove('auto');
    calcRun();
  }

  /* ---------------- 정보 ---------------- */
  async function viewInfo() {
    var r = await Promise.all([load('info'), load('meta'), load('alerts'), load('track'), load('tickers').catch(function () { return null; }), load('growth').catch(function () { return null; })]);
    var info = r[0], meta = r[1];
    INFO_TK = r[4];
    GROWTH = r[5];
    FOLD_ALL = true;
    try { return viewInfoBody(info, meta, r[2], r[3]); } finally { FOLD_ALL = false; }
  }
  /* 2026-12-14 점검: 하락 1번의 결과로 '과거 평균보다 95% 나음'이라고 적혀 있었다 → 평균과 견준 성적은 확정된 하락이 이만큼 쌓인 뒤에만 */
  var TRACK_MIN_N = 20;
  function trackBlock(tr) {
    if (!isObj(tr) || !has(tr.since)) return null;
    var h = '<p>' + esc(tr.since) + '부터 매일 기록 중' + (has(tr.days) ? ' (' + fmt(tr.days) + '일)' : '') + '. 결과가 나온 것부터 자동으로 채점합니다.</p>';
    var rows = arr(tr.items).filter(isObj).map(function (it) {
      var res;
      if (!it.resolved) res = it.episodes ? '아직 지켜지는 중 ' + fmt(it.episodes) + '번' : '아직 결과 없음';
      else if (it.kind === 'score') {
        var lo = it.low_ok || {}, hi = it.high_ok || {};
        res = '1년 뒤: 낮은 점수 ' + (has(lo.mean1) ? sgn(lo.mean1) + '%' : '–') + ' (' + fmt(lo.n || 0) + '건), 높은 점수 ' + (has(hi.mean1) ? sgn(hi.mean1) + '%' : '–') + ' (' + fmt(hi.n || 0) + '건)';
      } else if (it.kind === 'bottom' || it.kind === 'top') {
        /* 2026-12-22: 깨진 하락은 그날 확정되고 지켜진 하락은 몇 주~몇 달 뒤에야 확정된다. 초반에 '실제 0%'라고만 적으면 다 틀린 것처럼 읽혀,
           확정이 충분히 쌓이기 전에는 %로 견주지 않고 깨짐·지켜짐·아직 지켜지는 중을 그대로 센다 */
        if (it.resolved < TRACK_MIN_N && has(it.held_n)) res = (it.kind === 'top' ? '고점 넘어섬 ' : '저점 깨짐 ') + fmt(it.resolved - it.held_n) + '번 · 끝까지 지켜짐 ' + fmt(it.held_n) + '번 · 아직 지켜지는 중 ' + fmt(it.episodes - it.resolved) + '번';
        else res = '확정 ' + fmt(it.resolved) + '번: 평균 ' + fmt(it.mean_pred) + '%로 냈고 실제 ' + fmt(it.held_pct) + '%' + (isObj(it.vs_base) && has(it.vs_base.better_pct) && it.vs_base.n >= TRACK_MIN_N ? ', 늘 평균만 말한 것보다 ' + (it.vs_base.better_pct >= 0 ? fmt(it.vs_base.better_pct) + '% 나음' : fmt(-it.vs_base.better_pct) + '% 못함') : isObj(it.vs_base) ? ' (평균과 견주기엔 아직 적음)' : '');
      } else res = '확정 ' + fmt(it.resolved) + '번: 평균 ' + fmt(it.mean_pred) + '%로 냈고 실제 ' + fmt(it.real_pct) + '%';
      return [esc(it.name || it.kind), fmt(it.records) + (has(it.episodes) ? ' (하락 ' + fmt(it.episodes) + '번)' : ''), esc(res)];
    });
    if (rows.length) h += '<div class="tw"><table><thead><tr><th scope="col">숫자</th><th scope="col" class="num">기록</th><th scope="col">채점</th></tr></thead><tbody>' + rows.map(function (r) { return '<tr><td>' + r[0] + '</td><td class="num">' + r[1] + '</td><td>' + r[2] + '</td></tr>'; }).join('') + '</tbody></table></div>';
    arr(tr.notes).filter(has).forEach(function (x) { h += '<p class="muted small">' + esc(x) + '</p>'; });
    return h + '<p class="muted small">바닥 확률은 하락 하나를 한 번으로 셉니다(그 하락에서 처음 표시 대상으로 기록한 값). 저점이 깨지면 그날 바로 확정되지만, 지켜진 것은 몇 주에서 몇 달 뒤에야 확정됩니다. 그래서 초반에는 깨진 것이 먼저 쌓입니다. 예측과 실제를 %로 견주는 성적은 확정된 하락이 ' + TRACK_MIN_N + '번 이상 쌓인 뒤에 적습니다. 가격 위치는 1년, 급락·급등은 1년이 지나야 결과가 나옵니다. 기록 원본: 저장소의 track/forecasts.csv</p>';
  }
  function viewInfoBody(info, meta, al, tr) {
    /* 2026-12-10 단순화: 14칸 → 5칸. 자주 쓰는 것(설정·용어·기록장·한계)만 위에, 전문 표들은 맨 아래 한 칸에 모아 접는다 */
    var h = '<h1>정보 <small class="appver">v' + APP_VER + '</small></h1>' + settingsBlock(al, info, meta);
    h += details('calc', '복리 계산기 <small class="muted">QQQ·SPY 비교</small>', calcBlock(), true);
    h += section('용어 설명', glossaryBlock(), '', 'glossary');
    h += section('실전 기록장 (발행 예측 채점)', safe(function () { return trackBlock(tr); }), '', 'track');
    var ip = info || {};
    h += section('한계', safe(function () {
      var l = arr(ip.limits).filter(has);
      if (!l.length) return null;
      return '<ul class="plain">' + l.map(function (x) { return '<li>' + esc(x) + '</li>'; }).join('') + '</ul>';
    }), '', 'limits');
    var xp = [];          /* [칸 이름, 내용] — 내용이 없으면 빼고, 한 칸 안에 작은 접힘으로 */
    var addX = function (key, title, fn) { var b = null; try { b = fn(); } catch (e) { b = null; } if (has(b) && b !== '') xp.push(subFold(key, title, b)); };
    addX('x-assume', '가정 다시 보기', function () {
      var a = ip.assumption_check;
      if (!isObj(a)) return null;
      /* 2026-12-22: 45일마다 사람이 다시 봐야 꺼지는 '점검 필요' 딱지를 뺐다. 볼 사람이 정해져 있지 않아 2027년 1월 19일부터 영영 켜져 있을 뻔했다. 날짜는 그대로 적는다 */
      return (kv([
          ['대단위급 가정을 마지막으로 살펴본 날', has(a.last) ? fmt(a.last) : null]
        ]) || '') +
        (has(a.summary_text) ? '<button type="button" class="btn" data-act="copy">가정 점검용 요약문 복사</button>' : na('요약문 자료 없음'));
    });
    addX('x-bt', '과거로 시험한 결과 (순차 백테스트)', function () {
      var b = ip.backtest;
      if (!isObj(b)) return null;
      var flag = function (r) {
        var w = [];
        if (r.bad === true || r.flag) w.push(typeof r.flag === 'string' ? r.flag : '점검');
        if (typeof r.hold_pred === 'number' && typeof r.hold_real === 'number' && Math.abs(r.hold_pred - r.hold_real) >= 10) w.push('예측·실제 차이 큼');
        if (typeof r.bottom_rank1_pred === 'number' && typeof r.bottom_rank1_hit === 'number' && Math.abs(r.bottom_rank1_pred - r.bottom_rank1_hit) >= 10) w.push('1순위 차이 큼');
        if (typeof r.cov80_bottom === 'number' && (r.cov80_bottom < 70 || r.cov80_bottom > 90)) w.push('80% 구간 벗어남');
        if (typeof r.n === 'number' && r.n < 10) w.push('표본 적음');
        return w;
      };
      var t = table([
        { k: 'family', h: '종목군', f: function (v) { return esc(v); } },
        { k: 'lev', h: '배수', f: function (v) { return esc(v); } },
        { k: 'frame', h: '단위', f: function (v) { return esc(v); } },
        { k: 'n', h: '표본', cls: 'num' },
        { k: 'period', h: '기간', f: function (v) { return esc(v); } },
        { k: 'hold_pred', also: ['hold_real'], h: '바닥 유지<br><small>예측/실제</small>', cls: 'num', f: function (v, r) { return pct(v) + ' / ' + pct(r.hold_real); } },
        { k: 'bottom_rank1_pred', also: ['bottom_rank1_hit'], h: '바닥 1순위<br><small>예측/적중</small>', cls: 'num', f: function (v, r) { return pct(v) + ' / ' + pct(r.bottom_rank1_hit); } },
        { k: 'top_rank1_pred', also: ['top_rank1_hit'], h: '고점 1순위<br><small>예측/적중</small>', cls: 'num', f: function (v, r) { return pct(v) + ' / ' + pct(r.top_rank1_hit); } },
        { k: 'cov80_bottom', also: ['cov80_top'], h: '80% 구간 실제 포함<br><small>바닥/고점</small>', cls: 'num', f: function (v, r) { return pct(v) + ' / ' + pct(r.cov80_top); } },
        { k: '_flag', h: '점검', f: function (_, r) { var w = flag(r); return w.length ? w.map(function (x) { return badge(x, 'warn'); }).join(' ') : '<span class="muted">양호</span>'; } }
      ], b.rows, { extra: true, skip: ['bad', 'flag'], cls: 'small', rowCls: function (r) { return flag(r).length ? 'badrow' : ''; } });
      return (has(b.note) ? '<p class="muted small">' + esc(b.note) + '</p>' : '') + (t || na()) +
        '<p class="muted small">결과가 나쁜 줄도 숨기지 않고 모두 보여 줍니다. 80% 구간은 실제 포함 비율이 80%에 가까울수록 잘 맞은 것입니다.</p>';
    });
    addX('x-cal', '확률 맞추기 (보정)', function () {
      var c = ip.calibration;
      if (!isObj(c)) return null;
      return table([
        { k: 'family', h: '종목군', f: function (v) { return esc(v); } },
        { k: 'lev', h: '배수', f: function (v, r) { return esc(has(r.item) ? r.item : v); } },
        { k: 'n', h: '표본', cls: 'num', f: function (v, r) { return fmt(v) + (r.small_sample ? ' ' + badge('표본 적음', 'warn') : ''); } },
        { k: 'before', h: '보정 전', cls: 'num', f: pct },
        { k: 'after', h: '보정 후', cls: 'num', f: pct },
        { k: 'real', h: '실제', cls: 'num', f: pct },
        { k: 'logscore_before', also: ['logscore_after'], h: '로그점수<br><small>전/후</small>', cls: 'num', f: function (v, r) { return has(v) ? fmt(v) + ' / ' + fmt(r.logscore_after) : '–'; } },
        { k: 'method', h: '방법', f: function (v) { return esc(v); }, cls: 'wide' }
      ], c.rows, { extra: true, skip: ['item', 'small_sample'], cls: 'small' });
    });
    addX('x-adopt', '어떤 방법을 쓰는지 (방법 채택)', function () {
      var a = ip.adoption;
      if (!isObj(a)) return null;
      return table([
        { k: 'family', h: '종목군', f: function (v) { return esc(v); } },
        { k: 'item', also: ['lev'], h: '항목', f: function (v, r) { return esc(v) + (has(r.lev) ? ' <small class="muted">' + esc(r.lev) + '</small>' : ''); }, cls: 'wide' },
        { k: 'n', h: '표본', cls: 'num' },
        { k: 'logscore', also: ['logscore_M1', 'logscore_M4'], h: '로그점수', cls: 'num', f: function (v, r) { return has(v) ? fmt(v) : has(r.logscore_M1) ? '경로 ' + fmt(r.logscore_M1) + '<br>과거 ' + fmt(r.logscore_M4) : '–'; } },
        { k: 'brier', h: 'Brier', cls: 'num' },
        { k: 'used_weight', also: ['best_weight'], h: '가중치<br><small>사용(최적)</small>', cls: 'num', f: function (v, r) { return has(v) ? fmt(v) + (has(r.best_weight) ? ' (' + fmt(r.best_weight) + ')' : '') : '–'; } },
        { k: 'adopted', h: '채택', f: function (v) { return v === true ? '채택' : v === false ? '<span class="muted">제외</span>' : '–'; } },
        { k: 'note', h: '설명', f: function (v) { return has(v) ? esc(v) : ''; }, cls: 'wide' }
      ], a.rows, { extra: true, cls: 'small' }) + '<p class="muted small">로그점수는 0에 가까울수록 과거 예측이 잘 맞았다는 뜻입니다.</p>';
    });
    addX('x-rules', '판단 규칙', function () {
      return table([
        { k: 'name', h: '규칙', f: function (v) { return esc(v); } },
        { k: 'adopted', also: ['status'], h: '상태', f: function (v, r) { return has(r.status) ? esc(r.status) : v === true ? '채택' : v === false ? '<span class="muted">미채택</span>' : '–'; } },
        { k: 'value', h: '현재 값', cls: 'num', f: function (v) { return typeof v === 'number' && v <= 1 ? pct(Math.round(v * 100)) : fmt(v); } },
        { k: 'preset_value', h: '프리셋 값', cls: 'num', f: function (v) { return typeof v === 'number' && v <= 1 ? pct(Math.round(v * 100)) : fmt(v); } },
        { k: 'oos', h: '표본외 검증', f: function (v) { return esc(v); } },
        { k: 'effect', h: '효과', f: function (v) { return esc(v); } }
      ], ip.rules, { extra: true, cls: 'small' });
    });
    addX('x-src', '자료 출처 상태', function () {
      var s = arr(ip.sources).filter(isObj);
      if (!s.length) return null;
      var held = arr(meta && meta.warnings).filter(function (w) { return isObj(w) && w.check && has(w.text); })[0];      /* 홈에 띄우지 않는 짧은 멈춤도 여기에는 늘 적는다 */
      return (held ? '<p class="small">ⓘ ' + esc(held.text) + '</p>' : '') + '<p class="muted small">한 번 못 받아도 마지막으로 받은 값을 쓰고, 다음 계산에서 다시 받습니다. 정해 둔 날수보다 오래 못 받으면 홈에 알립니다.</p><ul class="src">' + s.map(function (x) {
        return '<li><span class="sn">' + (x.ok && !has(x.stopped) ? '● ' : '○ ') + esc(x.name || '–') + '</span><span class="ss">' + (has(x.stopped) ? badge(x.stopped, 'muted') : x.ok ? '정상' : badge('이번에 못 받음', 'muted')) +
          ' <span class="muted small">' + (has(x.last) ? '마지막 ' + esc(x.last) : x.ok ? '' : '받은 기록 없음') + '</span></span>' +
          (has(x.note) ? '<span class="muted small sn2">' + esc(x.note) + '</span>' : '') + '</li>';
      }).join('') + '</ul>';
    });
    addX('x-methods', '계산 방법', function () {
      var m = arr(ip.methods).filter(isObj);
      if (!m.length) return null;
      return m.map(function (x) { return '<p><b>' + esc(x.name || '방법') + '</b><br>' + esc(x.text || '') + '</p>'; }).join('');
    });
    if (xp.length) h += section('자세한 계산 자료 <small class="muted">전문 표 ' + xp.length + '개</small>', '<p class="muted small">계산이 어떻게 시험됐는지 보여 주는 표들입니다. 평소에는 안 봐도 됩니다.</p>' + xp.join(''), '', 'expert');
    h += footer(meta);
    return h;
  }

  /* ---------------- 라우터 ---------------- */
  var tabs = document.querySelectorAll('.tabs a');
  var renderSeq = 0;
  async function route(result) {
    var my = ++renderSeq;
    var states = loadState, viewFailed = false;
    if (lock) {
      app.innerHTML = lockView();
      mountMio();
      document.title = '초대 코드 · CH바닥탐지';
      return false;
    }
    var hash = location.hash.replace(/^#\/?/, '');
    /* '#/t/SOXL@pos' 처럼 @ 뒤에 칸 이름이 붙으면, 화면을 그린 뒤 그 칸까지 가서 펼치고 잠깐 밝힌다(2026-12-10 Hee: 버튼은 그 내용으로) */
    var at = hash.indexOf('@'), anchor = null;
    if (at >= 0) { anchor = hash.slice(at + 1) || null; hash = hash.slice(0, at); }
    var parts = hash.split('/').filter(Boolean).map(function (p) { try { return decodeURIComponent(p); } catch (e) { return p; } });
    var name = parts[0] || 'home';
    seen = {};
    used = {};
    ics = {};
    scrollTarget = null;
    tickerCtx = null;
    marketCtx = null;
    var html;
    var tab = name;
    try {
      if (SIMPLE) { html = await viewSimple(); tab = 'home'; name = 'home'; }
      else if (name === 't' && parts[1]) {
        if (state.sym !== parts[1]) { state.sym = parts[1]; state.frame = 'q'; }
        html = await viewTicker(parts[1].toUpperCase().replace(/[^A-Z0-9.\-]/g, ''));
        tab = 'home';
      } else if (name === 'outlook' && parts[1]) { html = await viewOutlook(parts[1]); tab = 'home'; }
      else if (name === 'g' && parts[1]) { html = await viewGroup(parts[1]); tab = 'home'; }
      else if (name === 'econ') html = await viewEcon(parts[1]);
      else if (name === 'market') html = await viewMarket(parts[1]);
      else if (name === 'news') html = await viewNews();
      else if (name === 'info') html = await viewInfo();
      else { html = await viewHome(); tab = 'home'; }
    } catch (e) {
      if (window.console && console.warn) console.warn(e);
      viewFailed = true;
      html = na('화면을 그리지 못했습니다') + footer(null);
    }
    if (my !== renderSeq || states !== loadState) return false;
    if (result) { result.tab = tab; result.viewFailed = viewFailed; }
    if (tab === 'econ' && states.econ !== 'live') {
      html = '<p class="muted" role="status">' + (states.econ === 'cached' ? '이전 경제 자료를 표시합니다' : '경제 자료를 불러오지 못했습니다') + '</p>' + html;
    }
    if (!viewFailed) html = gapBlock(await load('meta'), tab === 'home' && name === 'home', tab === 'econ' ? 'econ' : null) + html;
    if (my !== renderSeq || states !== loadState) return false;
    if (anchor) { try { scrollTarget = decodeURIComponent(anchor); } catch (e) { scrollTarget = anchor; } }
    app.innerHTML = html;
    mountMio();
    mountIcs();
    calcRun();
    markTw();
    tabs.forEach(function (a) {
      if (a.dataset.tab === tab) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current');
    });
    document.getElementById('netnote').hidden = !offline;
    var titles = { home: '홈', econ: '경제', market: '지표', news: '뉴스', info: '정보' };
    document.title = ((name === 't' || name === 'g') && parts[1] ? (name === 't' ? parts[1].toUpperCase() : parts[1]) : name === 'outlook' && parts[1] ? '시장 전망' : (titles[tab] || '홈')) + ' · CH바닥탐지';
    return true;
  }
  /* 화면보다 넓은 표에는 '옆으로 밀기' 안내를 붙인다 */
  function markTw() {
    app.querySelectorAll('.tw').forEach(function (e) { e.classList.toggle('ovf', e.scrollWidth > e.clientWidth + 2); });
  }
  var scrollTarget = null;
  /* 뒤로 가기로 돌아온 화면은 떠날 때의 자리(스크롤 위치·펼친 칸)로 돌려놓는다(2026-12-15 점검: 늘 맨 위로 가 있었다).
     화면마다 history.state에 열쇠를 붙여 두고, 그 열쇠로 기억한 자리를 찾는다. 새로 연 화면은 맨 위(또는 @칸)부터. */
  var SPOT = (function () { try { var x = JSON.parse(sessionStorage.getItem('gv_spot') || '{}'); return isObj(x) ? x : {}; } catch (e) { return {}; } })();
  var spotKey = null, spotSeq = 0;
  /* 새로 고침·앱 전환 뒤에도 자리를 기억하도록 화면을 떠날 때 이 탭의 저장소에 적는다(최근 60개만) */
  function spotKeep() {
    try {
      var ks = Object.keys(SPOT);
      ks.slice(0, Math.max(0, ks.length - 60)).forEach(function (k) { delete SPOT[k]; });
      sessionStorage.setItem('gv_spot', JSON.stringify(SPOT));
    } catch (e) { /* 무시 */ }
  }
  window.addEventListener('pagehide', spotKeep);
  document.addEventListener('visibilitychange', function () { if (document.hidden) spotKeep(); });
  try { if ('scrollRestoration' in history) history.scrollRestoration = 'manual'; } catch (e) { /* 무시 */ }
  function spotOpen() {
    var out = [];
    app.querySelectorAll('details').forEach(function (d, i) { if (d.open) out.push(i); });
    return out;
  }
  function spotSave() {
    if (spotKey) SPOT[spotKey] = { y: window.pageYOffset, open: spotOpen() };
  }
  function spotRestore(m) {
    var ds = app.querySelectorAll('details'), y = m.y;
    m.open.forEach(function (i) { if (ds[i]) ds[i].open = true; });
    window.scrollTo(0, y);
  }
  function afterRoute(done) {
    if (!done) return;
    var k = history.state && history.state.gk, m = k ? SPOT[k] : null;
    if (m) {
      spotKey = k;
      spotRestore(m);
      return;
    }
    if (!k) {
      k = 'g' + Date.now().toString(36) + '_' + (++spotSeq);
      try { history.replaceState({ gk: k }, '', location.href); } catch (e) { k = null; }
    }
    spotKey = k;
    if (!goTo(scrollTarget, false)) window.scrollTo(0, 0);
  }
  window.addEventListener('scroll', function () {        /* 스크롤 때는 위치만(펼친 칸은 접고 펼 때 적는다) */
    if (!spotKey) return;
    var m = SPOT[spotKey] || (SPOT[spotKey] = { y: 0, open: spotOpen() });
    m.y = window.pageYOffset;
  }, { passive: true });
  /* 칸 찾기: id가 먼저, 없으면 접힌 칸 이름(data-k). 접혀 있으면 그 칸과 바깥 칸까지 모두 펼친다 */
  function findSpot(key) {
    if (!key) return null;
    var el = document.getElementById(key);
    if (!el) { try { el = app.querySelector('[data-k="' + String(key).replace(/["\\]/g, '') + '"]'); } catch (e) { el = null; } }
    return el;
  }
  function goTo(key, smooth) {
    var el = findSpot(key);
    if (!el) return false;
    for (var d = el; d && d !== app; d = d.parentElement) if (d.tagName === 'DETAILS') d.open = true;
    var top = el.getBoundingClientRect().top + window.pageYOffset - 64;
    window.scrollTo(smooth ? { top: Math.max(0, top), behavior: 'smooth' } : { top: Math.max(0, top) });
    el.classList.remove('flash'); void el.offsetWidth; el.classList.add('flash');
    return true;
  }

  /* ---------------- 브리핑 읽어 주기 (머리글 스피커 버튼) ----------------
     주요 사항을 30초 안팎으로 소리 내어 읽는다(2026-12-09 Hee 요청). 읽는 순서는 화면 중요도 규칙과 같다:
     자료 기준 → 알림 → 검증 '좋음' 종목의 바닥·고점 확률 → 어제와 달라진 점 → 시장 전망(예측 검증이 나은 카드만)
     → 핵심 지표 여건 → 맺음말. 검증 미통과 숫자(가격 위치 '참고만', 과거 확률 검증 '주의'·없음, 침체 확률 등)는 읽지 않는다.
     목소리는 세 갈래이고 앞에 있는 것을 먼저 쓴다.
       1) 녹음 목소리: 계산이 끝날 때마다 .github/workflows/voice.yml 이 문장마다 만들어 voice/voice.json 에 적어 둔다(목소리 고르기: tools/voice/VOICE).
          { "clips": { "읽을 문장 그대로": "조각.mp3", … } }
          지금 읽을 문장이 하나도 빠짐없이 '글자 그대로' 있을 때만 튼다. 날짜가 같아도 숫자가 한 자라도 다르면 쓰지 않는다(옛 숫자를 읽지 않게).
          녹음이 없거나 늦거나 틀 수 없으면 휴대폰 목소리로 읽는다.
          { "intro": "voice/intro.mp3" } → 인사말 녹음만 먼저 틀고, 나머지는 휴대폰 목소리로
       2) 갤럭시 앱: 앱 안 화면은 브라우저 음성 기능이 없어 앱의 휴대폰 목소리(GridApp.speak)를 쓴다.
       3) 브라우저(크롬·사파리): speechSynthesis, 한국어 목소리. */
  var SPK = { on: false, gen: 0, audio: null, poll: 0, el: null, blob: null, run: 0, tts: null, rated: false };
  var CLIP_MS = 10000;   /* 녹음을 이 안에 못 받으면 휴대폰 목소리로 */
  /* 0.05초짜리 빈 소리. 갤럭시 앱과 아이폰은 '손으로 누른 그 순간'에 튼 소리 상자만 나중에도 소리를 낼 수 있어, 누르자마자 이것을 틀어 둔다. */
  var HUSH = 'data:audio/wav;base64,UklGRrQBAABXQVZFZm10IBAAAAABAAEAQB8AAEAfAAABAAgAZGF0YZABAACA' + new Array(134).join('gICA');
  function spkUnlock() {
    try {
      if (!SPK.el) SPK.el = new Audio();
      SPK.el.onended = SPK.el.onerror = null;
      SPK.el.src = HUSH;
      var p = SPK.el.play();
      if (p && p.catch) p.catch(function () { /* 못 열면 휴대폰 목소리로 읽는다 */ });
    } catch (e) { SPK.el = null; }
  }
  function spkBtn() { return document.getElementById('speak'); }
  function spkUi(on) {
    SPK.on = on;
    var b = spkBtn();
    if (!b) return;
    b.setAttribute('aria-pressed', String(on));
    b.setAttribute('aria-label', on ? '읽기 멈추기' : '주요 사항 읽어 주기');
    b.title = on ? '읽기 멈추기' : '주요 사항 읽어 주기';
    if (!on) { SPK.rated = false; SPK.tts = null; }
    rateUi();
  }
  /* 읽는 속도(2026-12-30 요청: 처음부터 1.5배, 조절기). 조절기는 소리가 나는 동안에만 보인다.
     녹음은 다시 만들지 않고 틀 때 빠르게 한다. 목소리 높이는 그대로 둔다(preservesPitch).
     휴대폰 목소리는 예전 빠르기(1.05)를 1배로 삼는다. 빠르기 단추가 없는 예전 갤럭시 앱의 휴대폰 목소리는 바꿀 수 없어, 그때는 조절기를 숨긴다. */
  var LS_RATE = 'gv_spk_rate', RATES = [1, 1.25, 1.5, 1.75, 2], RATE0 = 1.5, PHONE_RATE = 1.05;
  function spkRate() {
    var v = Number(lsGet(LS_RATE));
    return RATES.indexOf(v) >= 0 ? v : RATE0;
  }
  function rateUi() {
    var bar = document.getElementById('spkbar'), r = spkRate();
    if (!bar) return;
    bar.hidden = !(SPK.on && SPK.rated);
    document.getElementById('spkrate').textContent = r + '배';
    document.getElementById('spkslow').disabled = r === RATES[0];
    document.getElementById('spkfast').disabled = r === RATES[RATES.length - 1];
  }
  function clipRate(a) {
    a.preservesPitch = a.webkitPreservesPitch = a.mozPreservesPitch = true;
    a.defaultPlaybackRate = a.playbackRate = spkRate();   /* 새 소리를 넣으면 playbackRate 가 default 값으로 돌아간다 */
  }
  function rateStep(d) {
    var i = RATES.indexOf(spkRate()) + d;
    if (i < 0 || i >= RATES.length) return;
    lsSet(LS_RATE, String(RATES[i]));
    rateUi();
    if (!SPK.on) return;
    if (SPK.audio) clipRate(SPK.audio);                    /* 녹음: 듣던 자리에서 바로 */
    else if (SPK.tts) speakTts(SPK.tts.lines.slice(SPK.tts.at), SPK.gen);   /* 브라우저 음성은 도중에 못 바꿔, 읽던 문장부터 다시 */
    else if (window.GridApp && window.GridApp.speakRate) { try { window.GridApp.speakRate(PHONE_RATE * spkRate()); } catch (e) { /* 무시 */ } }
  }
  function say(v) { return fmt(v) + '퍼센트'; }
  function spkDate(s) {
    var m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(s || ''));
    return m ? Number(m[2]) + '월 ' + Number(m[3]) + '일' : null;
  }
  /* 핵심 지표 5개(심플 보기와 같은 것)의 우호·중립·부담 개수와 한 줄 결론 */
  function simpleTally(cards) {
    var n = { good: 0, mid: 0, bad: 0, none: 0 };
    SIMPLE_IND.forEach(function (id) {
      var c = arr(cards).filter(function (x) { return isObj(x) && x.id === id; })[0];
      var rd = c && isObj(c.reading) ? c.reading : null;
      n[dirOk(c) ? (TONE[rd.tone] || 'mid') : 'none']++;
    });
    return n;
  }
  function simpleVerdict(n) {
    return n.good + n.mid + n.bad < 3 ? ['자료가 부족합니다', 'none'] : n.good - n.bad >= 2 ? ['우호적인 쪽', 'good'] : n.bad - n.good >= 2 ? ['부담스러운 쪽', 'bad'] : ['엇갈림', 'mid'];
  }
  /* 'EWY 분기급 바닥 확률 22% → 39% (가격 144.0 → 147.0)' → '한국 바닥 확률, 22에서 39퍼센트로 올랐습니다' */
  function sayChange(s, nameOf) {
    s = String(s).replace(/\s*\([^)]*\)/g, '').replace(/^([A-Z][A-Z0-9]{1,5})\b/, function (t) { return nameOf[t] || t; }).replace(/분기급\s*/, '');
    var m = /^(.*?)\s*(\d+(?:\.\d+)?)%\s*→\s*(\d+(?:\.\d+)?)%\s*$/.exec(s);
    if (m) return m[1] + ', ' + m[2] + '에서 ' + m[3] + '퍼센트로 ' + (Number(m[3]) >= Number(m[2]) ? '올랐습니다.' : '내렸습니다.');
    return s.replace(/\s*→\s*/g, '에서 ').replace(/%/g, '퍼센트') + '.';
  }
  async function briefLines() {
    var r = await Promise.all([load('meta'), load('tickers'), load('market'), load('outlook'), load('alerts'), load('econ')]);
    var meta = r[0], tk = r[1], market = r[2], outlook = r[3], al = r[4], grOn = grOnNow(isObj(r[5]) && r[5].global_risk);
    var list = arr(tk && tk.tickers).filter(function (t) { return isObj(t) && has(t.ticker); });
    var nameOf = {};
    list.forEach(function (t) { nameOf[t.ticker] = has(t.name) ? String(t.name) : t.ticker; });
    var L = [];
    if (keyDataWarning(meta)) L.push('주의. ' + keyDataWarning(meta));
    var d = spkDate(meta && meta.asof);
    L.push('CH바닥탐지 브리핑입니다.' + (d ? ' ' + d + ' 장 마감 자료 기준입니다.' : ''));
    var late = lateNote(meta);
    if (late) L.push('주의. ' + late.say);

    /* 2026-12-10: 검증된 신호로 본 시장 전체 상황 한 문장 */
    try {
      var sm = sitMarket(outlook, r[5], market);
      if (sm) L.push('검증된 신호로 본 시장 전체는, ' + sm.word.replace(/ 때$/, ' 때입니다.') + (sm.note ? ' ' + sm.note : ''));
    } catch (e) { /* 무시 */ }

    /* 알림: 홈 카드와 같이 7일 안에 생긴 것만, 같은 종류는 한 문장으로. 닫은 알림도 브리핑에서는 읽는다. */
    if (alertOn() && isObj(al)) {
      var base = Date.parse(al.asof), names = {}, kinds = [], byKind = {};
      arr(al.rules).forEach(function (x) { if (isObj(x)) names[x.id] = x.name; });
      arr(al.active).forEach(function (a) {
        if (!isObj(a) || !has(a.key)) return;
        var t = Date.parse(a.since);
        if (isFinite(base) && isFinite(t) && base - t > 7 * 86400000) return;
        if (!byKind[a.kind]) { byKind[a.kind] = []; kinds.push(a.kind); }
        byKind[a.kind].push(a);
      });
      kinds.forEach(function (k) {
        var g = byKind[k];
        var who = g.map(function (a) { var s = String(a.key).split(':')[1]; return s ? (nameOf[s] || s) : ''; }).filter(Boolean);
        var s = who.length ? '알림. ' + (names[k] || g[0].title) + ': ' + who.join(', ') + '.'
          : '알림. ' + String(g[0].title || names[k] || '').replace(/^([A-Z][A-Z0-9]{1,5})\b/, function (t) { return nameOf[t] || t; }) + '.';
        if (k === 'cheap') s += ' 싸다는 것과 바닥이 났다는 것은 다릅니다.';
        L.push(s.replace(/%/g, '퍼센트'));
      });
    }

    /* 검증 '좋음' 종목만: 분기급 바닥·고점이 이미 형성됐을 확률이 높은 순 세 곳 */
    var good = list.filter(function (t) { return ownOk(t.check) && qProb(t); });
    [['bot', '바닥'], ['top', '고점']].forEach(function (k) {
      /* 2026-12-14: 바닥은 분기급 하락이 확정된 종목만 읽는다(고점에서 조금 내려온 조정의 저점은 '분기급 바닥'이 아니다) */
      var top3 = good.filter(function (t) { return qProb(t).kind === k[0] && !(k[0] === 'bot' && t.q_forced === true); }).sort(function (a, b) { return qProb(b).v - qProb(a).v; }).slice(0, 3);
      /* '높은 곳'이라 하면 50%대도 높게 들리므로, 높은 순서로 읽기만 한다(2026-12-10 최종 점검) */
      if (top3.length) L.push((k[0] === 'bot' ? '분기급 하락이 확정된 종목 가운데 바닥' : '과거 검증이 좋은 종목 가운데 분기급 ' + k[1]) + '이 이미 형성됐을 확률을 높은 순으로 보면 ' +
        top3.map(function (t) { return nameOf[t.ticker] + ' ' + say(qProb(t).v); }).join(', ') + '입니다.');
    });

    /* 어제와 달라진 점: 세 가지까지 */
    var ch = arr(meta && meta.changes_today).filter(has);
    if (ch.length) L.push('어제와 달라진 점. ' + ch.slice(0, 3).map(function (x) { return sayChange(x, nameOf); }).join(' ') + (ch.length > 3 ? ' 그 밖에 ' + (ch.length - 3) + '가지가 더 있습니다.' : ''));
    if (grOn.length) L.push('세계 위험 신호. ' + grOn.map(function (it) {          /* 검증 통과한 신호가 켜져 있을 때만 읽는다 */
      return it.name.replace(/\(.*$/, '') + ' 신호가 켜져 있습니다.' + (has(it.age_m) && it.age_m > 0 ? ' 켜진 지 ' + it.age_m + '개월 됐습니다.' + (isObj(it.age_check) && it.age_check.verdict === 'A' ? ' 과거에는 오래 켜져 있어도 위험이 줄지 않았습니다.' : '') : '') + (has(it.rate_on) && has(it.base) ? ' 과거 이 신호가 켜졌을 때 1년 안에 S&P500이 20퍼센트 이상 떨어진 비율은 ' + it.rate_on + '퍼센트로, 평소 ' + it.base + '퍼센트보다 높았습니다.' : '');
    }).join(' '));

    /* 시장 전망: 예측 검증이 '조금 나은 편'인 카드만, 평소 빈도와 견줘서 */
    var outs = outItems(outlook).filter(function (it) { return isObj(it.verdict) && it.verdict.key === 'good' && has(it.p); });
    if (outs.length) L.push('S&P500 1년 전망. ' + outs.map(function (it) {
      var diff = outDiff(it);
      return String(it.name || it.id) + ' ' + say(it.p) + (has(it.base) ? (diff > 0 ? ', 평소 ' + say(it.base) + '보다 높습니다' : diff < 0 ? ', 평소 ' + say(it.base) + '보다 낮습니다' : ', 평소와 비슷합니다') : '');
    }).join('. ') + '.');

    /* 핵심 지표 5개 여건 */
    var n = simpleTally(market && market.cards), v = simpleVerdict(n);
    var KN = ['없음', '하나', '둘', '셋', '넷', '다섯'];   /* '1'을 '일'로 읽지 않게 */
    if (v[1] !== 'none') L.push('방향이 확인된 핵심 지표는 우호 ' + KN[n.good] + ', 중립 ' + KN[n.mid] + ', 부담 ' + KN[n.bad] + (v[1] === 'mid' ? '로 엇갈립니다.' : '로 ' + v[0] + '입니다.'));
    else {
      var lv = SIMPLE_IND.map(function (id) { return arr(market && market.cards).filter(function (x) { return isObj(x) && x.id === id; })[0]; }).filter(function (c) { return c && has(c.value); })
        .map(function (c) { return String(c.name || c.id).replace(/\(.*$/, '') + ' ' + bandWord(c); });
      if (lv.length) L.push('핵심 지표의 지금 수준은 ' + lv.join(', ') + '입니다.');
    }

    L.push('수리적 참고 자료이며 투자 조언이 아닙니다.');
    return L;
  }
  function spkStop() {
    SPK.gen++;
    clearInterval(SPK.poll);
    if (SPK.audio) { try { SPK.audio.pause(); } catch (e) { /* 무시 */ } SPK.audio = null; }
    if (SPK.blob) { URL.revokeObjectURL(SPK.blob); SPK.blob = null; }
    if (window.GridApp && window.GridApp.stopSpeak) { try { window.GridApp.stopSpeak(); } catch (e) { /* 무시 */ } }
    if (window.speechSynthesis) { try { window.speechSynthesis.cancel(); } catch (e) { /* 무시 */ } }
    spkUi(false);
  }
  /* 갤럭시 앱이 다 읽었거나 읽지 못했을 때 부른다: 'done' | 'nokorean' | 'error' */
  window.gvSpeakEnd = function (code) {
    if (!SPK.on) return;
    spkUi(false);
    if (code === 'nokorean') toast('휴대폰에 한국어 음성이 없습니다. 설정 > 일반 > 글자 읽어주기에서 받아 주세요');
    else if (code === 'error') toast('읽어 주기를 시작하지 못했습니다');
  };
  function webVoice() {
    var vs = [];
    try { vs = window.speechSynthesis.getVoices() || []; } catch (e) { /* 무시 */ }
    var ko = vs.filter(function (v) { return /^ko/i.test(v.lang || ''); });
    return ko.filter(function (v) { return /google|samsung|yuna|sora/i.test(v.name || ''); })[0] || ko[0] || null;
  }
  /* 갤럭시 앱에서 소리를 못 낼 때: 까닭과 바로 할 일을 화면 맨 위에 띄운다(토스트는 금방 사라져서).
     '크롬에서 열어 듣기'는 주소 끝 / 를 뺀 주소라 예전 앱도 앱 밖(크롬)으로 넘긴다(앱은 /1212/ 로 시작하는 주소만 안에서 연다). */
  function spkHelp(kind) {
    var old = document.getElementById('spkhelp');
    if (old) old.remove();
    var tt = document.getElementById('toast');
    if (tt) tt.hidden = true;
    var code = lsGet('gv_code');
    var chrome = location.origin + location.pathname.replace(/\/(index\.html)?$/, '') + (code ? '#c=' + encodeURIComponent(code) : '');
    var why = kind === 'old'
      ? '지금 휴대폰에 깔린 CH바닥탐지 앱이 <b>예전 판</b>이라 소리를 낼 수 없습니다. 새 앱은 서명이 달라 덮어 깔리지 않으니, <b>앱을 먼저 지운 뒤</b> 새 앱 파일을 깔아 주세요(초대 코드는 다시 넣어야 합니다).'
      : '휴대폰 읽어주기 기능을 부르지 못했습니다.';
    var d = document.createElement('div');
    d.id = 'spkhelp';
    d.className = 'banner warn spkhelp';
    d.setAttribute('role', 'alert');
    d.innerHTML = '<p>🔈 ' + why + '</p><p class="hintrow"><a class="hintbtn main" href="' + esc(chrome) + '">크롬에서 열어 바로 듣기</a>' +
      (kind === 'old' ? '<a class="hintbtn" href="' + APK_URL + '">새 앱 파일 받기</a>' : '') +
      '<button type="button" class="hintbtn" data-act="spkhelpclose">닫기</button></p>';
    app.insertBefore(d, app.firstChild);
    window.scrollTo(0, 0);
  }
  function speakTts(lines, gen) {
    if (gen !== SPK.gen) return;
    SPK.audio = null;                                      /* 앞서 튼 인사말 녹음이 남아 있으면 속도 조절이 그쪽으로 간다 */
    if (window.GridApp && window.GridApp.speak) {          /* 갤럭시 앱 */
      SPK.rated = !!window.GridApp.speakRate;
      rateUi();
      try { if (SPK.rated) window.GridApp.speakRate(PHONE_RATE * spkRate()); window.GridApp.speak(lines.join('\n')); return; } catch (e) { spkUi(false); spkHelp('fail'); return; }
    }
    var ss = window.speechSynthesis;
    if (IN_APK) { spkUi(false); spkHelp('old'); return; }  /* 예전 앱: 앱 안 화면에는 브라우저 음성 기능이 없다 */
    if (!ss || !window.SpeechSynthesisUtterance) {
      spkUi(false);
      toast('이 브라우저는 읽어 주기를 지원하지 않습니다');
      return;
    }
    var voice = webVoice(), run = ++SPK.run, now = SPK.tts = { lines: lines, at: 0 };   /* run: 속도를 바꿔 다시 시작하면 앞 것의 끝 신호를 무시 */
    SPK.rated = true;
    rateUi();
    ss.cancel();
    lines.forEach(function (s, i) {                       /* 문장마다 따로: 긴 글은 안드로이드 크롬에서 중간에 끊긴다 */
      var u = new SpeechSynthesisUtterance(s);
      u.lang = 'ko-KR'; u.rate = PHONE_RATE * spkRate();
      u.onstart = function () { now.at = i; };
      if (voice) u.voice = voice;
      if (i === lines.length - 1) u.onend = function () { if (gen === SPK.gen && run === SPK.run) spkUi(false); };
      u.onerror = function (e) { if (gen === SPK.gen && run === SPK.run && e && e.error !== 'interrupted' && e.error !== 'canceled') { spkUi(false); toast('읽어 주기를 시작하지 못했습니다'); } };
      ss.speak(u);
    });
    /* 끝 신호가 오지 않는 기기가 있어, 말이 멈췄는지 따로 살핀다 */
    var quiet = 0;
    clearInterval(SPK.poll);
    SPK.poll = setInterval(function () {
      if (gen !== SPK.gen) { clearInterval(SPK.poll); return; }
      quiet = ss.speaking || ss.pending ? 0 : quiet + 1;
      if (quiet >= 3) { clearInterval(SPK.poll); spkUi(false); }
    }, 1000);
  }
  function playClip(url, gen) {
    return new Promise(function (res) {
      if (gen !== SPK.gen) return res(false);
      var a = SPK.el || new Audio();                        /* 누를 때 열어 둔 소리 상자 */
      SPK.audio = a;
      a.onended = function () { res(true); };
      a.onerror = function () { SPK.audio = null; SPK.rated = false; res(false); };
      clipRate(a);
      a.src = url;
      clipRate(a);
      SPK.rated = true;
      rateUi();
      var p = a.play();
      if (p && p.catch) p.catch(function () { SPK.audio = null; SPK.rated = false; rateUi(); res(false); });
    });
  }
  function loadVoice() {                                    /* 화면을 밤새 켜 둬도 새 녹음을 쓰게 누를 때마다 확인한다 */
    return fetch('voice/voice.json', { cache: 'no-cache' })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (j) { return isObj(j) ? j : null; }, function () { return null; });
  }
  /* 읽을 문장이 모두 녹음돼 있으면 조각들을 한 덩어리로 이어 그 주소를, 아니면 null */
  function clipsUrl(vc, lines) {
    var c = vc && isObj(vc.clips) ? vc.clips : null;
    var files = c ? lines.map(function (s) { return Object.prototype.hasOwnProperty.call(c, s) ? c[s] : null; }) : [];
    if (!files.length || !files.every(function (f) { return /^[\w-]+\.mp3$/.test(f); })) return Promise.resolve(null);
    var got = Promise.all(files.map(function (f) {
      return fetch('voice/' + f).then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.arrayBuffer(); });
    })).then(function (parts) { return new Blob(parts, { type: 'audio/mpeg' }); });
    return Promise.race([got, new Promise(function (ok) { setTimeout(ok, CLIP_MS, null); })])
      .then(function (b) { return b && b.size > 1000 ? URL.createObjectURL(b) : null; }, function () { return null; });
  }
  async function spkStart() {
    if (lock) { toast('초대 코드를 먼저 넣어 주세요'); return; }
    var gen = ++SPK.gen;
    spkUnlock();
    spkUi(true);
    toast('주요 사항을 읽어 드립니다. 다시 누르면 멈춥니다');
    if (window.speechSynthesis && !IN_APK) { try { window.speechSynthesis.getVoices(); } catch (e) { /* 목소리 목록 미리 깨우기 */ } }
    var r = await Promise.all([briefLines().catch(function () { return null; }), loadVoice()]);
    if (gen !== SPK.gen) return;
    var lines = r[0], vc = r[1];
    if (!lines || !lines.length) { spkUi(false); toast('읽을 자료를 받지 못했습니다'); return; }
    var url = await clipsUrl(vc, lines);
    if (gen !== SPK.gen) { if (url) URL.revokeObjectURL(url); return; }
    if (url) {
      SPK.blob = url;
      if (await playClip(url, gen)) { if (gen === SPK.gen) spkStop(); return; }
      if (gen !== SPK.gen) return;
    } else if (vc && has(vc.intro)) {
      if (await playClip(String(vc.intro), gen)) lines = lines.slice(1);   /* 녹음 인사말이 첫 문장을 대신한다 */
    }
    speakTts(lines, gen);
  }
  [['spkslow', -1], ['spkfast', 1]].forEach(function (x) {   /* 저장된 옛 화면 틀(index.html)과 섞여 단추가 없을 때도 앱은 열려야 한다 */
    var b = document.getElementById(x[0]);
    if (b) b.addEventListener('click', function () { rateStep(x[1]); });
  });
  document.getElementById('speak').addEventListener('click', function () {
    if (SPK.on) spkStop(); else spkStart();
  });
  /* 다른 앱으로 넘어가도 끊지 않는다. 화면을 닫으면 브라우저가 알아서 멈춘다. */

  /* ---------------- 이벤트 ---------------- */
  function toast(msg) {
    var t = document.getElementById('toast');
    t.textContent = msg;
    t.hidden = false;
    clearTimeout(toast._t);
    toast._t = setTimeout(function () { t.hidden = true; }, 2200);
  }
  async function copyText(s) {
    try {
      if (navigator.clipboard && window.isSecureContext) { await navigator.clipboard.writeText(s); return true; }
    } catch (e) { /* 아래 방식으로 */ }
    var ta = document.createElement('textarea');
    ta.value = s; ta.setAttribute('readonly', ''); ta.style.position = 'fixed'; ta.style.opacity = '0';
    document.body.appendChild(ta); ta.select();
    var ok = false;
    try { ok = document.execCommand('copy'); } catch (e) { ok = false; }
    ta.remove();
    return ok;
  }

  app.addEventListener('click', async function (ev) {
    var b = ev.target.closest('[data-act]');
    if (!b) return;
    var act = b.dataset.act, v = b.dataset.v;
    if ((act === 'toscore' || act === 'goto') && b.tagName === 'A') ev.preventDefault();   /* '#sc' 같은 주소로 홈에 튕기지 않게 */
    if (act === 'frame') {
      if (state.frame === v) return;
      state.frame = v;
      b.parentNode.querySelectorAll('button').forEach(function (x) { x.setAttribute('aria-pressed', String(x.dataset.v === v)); });
      rerenderFrame();
    } else if (act === 'icper' || act === 'icreset') {
      var ic = ics[b.dataset.ic];
      if (!ic) return;
      if (act === 'icper') icSetPer(ic, v); else icReset(ic);
    } else if (act === 'icser') {
      var icm = ics[b.dataset.ic];
      if (!icm) return;
      var nv = v === '-1' || icm.sel === +v ? null : +v;
      icm.sel = nv;
      icm.crossT = null;
      b.parentNode.querySelectorAll('button').forEach(function (x) { x.setAttribute('aria-pressed', String(nv == null ? x.dataset.v === '-1' : +x.dataset.v === nv)); });
      icSched(icm);
    } else if (act === 'cotrend') {
      var cbx = document.getElementById('cc-' + b.dataset.k);
      var co = coCtx && coCtx[b.dataset.k];
      if (!cbx || !co) return;
      var same = !cbx.hidden && cbx.dataset.v === v;
      b.parentNode.querySelectorAll('[data-act="cotrend"]').forEach(function (x) { x.setAttribute('aria-expanded', String(!same && x === b)); });
      cbx.hidden = same;
      cbx.dataset.v = same ? '' : v;
      cbx.innerHTML = same ? '' : coChart(co, v);
      mountIcs();
    } else if (act === 'eitem' || act === 'mtrend') {
      var k = b.dataset.k;
      var box = document.getElementById((act === 'eitem' ? 'ec-' : 'mc-') + k);
      if (!box) return;
      var open = box.hidden;
      box.hidden = !open;
      b.setAttribute('aria-expanded', String(open));
      var lab = b.querySelector('.mopen');
      if (lab) lab.textContent = open ? '접기 ▴' : '추이 보기 ▾';
      box.innerHTML = open ? (act === 'eitem' ? econChart(k) : marketChart(k)) : '';
      mountIcs();
    } else if (act === 'malt') {
      if (!marketCtx) return;
      marketCtx.alt[b.dataset.k] = v;
      var mb = document.getElementById('mc-' + b.dataset.k);
      if (mb) { mb.innerHTML = marketChart(b.dataset.k); mountIcs(); }
    } else if (act === 'topos') {
      goTo('pos', true);
    } else if (act === 'toscore') {
      goTo('sc', true);
    } else if (act === 'goto') {
      goTo(v, true);
    } else if (act === 'mode') {
      setMode(v);
    } else if (act === 'spkhelpclose') {
      var sh = document.getElementById('spkhelp');
      if (sh) sh.remove();
    } else if (act === 'godetail') {
      SIMPLE = false; lsSet(LS_MODE, 'detail'); syncMode();
      if (location.hash === v) route().then(afterRoute); else location.hash = v;
    } else if (act === 'alertclose') {
      var ids = String(v).split('|');
      var sn = alertSeen().filter(function (x) { return ids.indexOf(x) < 0; }); sn = ids.concat(sn);
      lsSet(LS_ALERT_SEEN, JSON.stringify(sn.slice(0, 200)));
      var ac = b.closest('.alertc'), box = b.closest('.alerts');
      if (ac) ac.remove();
      if (box && !box.querySelector('.alertc')) box.remove();
    } else if (act === 'alert') {
      lsSet(LS_ALERT, v === 'off' ? 'off' : 'on');
      if (NATIVE) { try { window.GridApp.setAlerts(v !== 'off'); } catch (e) { /* 무시 */ } }
      toast(v === 'off' ? '시장 알림을 껐습니다' : '시장 알림을 켰습니다');
      route();
    } else if (act === 'notifyset') {
      try { window.GridApp.openNotifySettings(); } catch (e) { /* 무시 */ }
    } else if (act === 'alertreset') {
      lsSet(LS_ALERT_SEEN, '[]');
      toast('닫은 알림을 다시 보여 줍니다');
      route();
    } else if (act === 'hintclose') {
      lsSet(LS_HINT, '1');
      var hc = b.closest('.hintcard'); if (hc) hc.remove();
    } else if (act === 'install') {
      if (installEvt) { try { installEvt.prompt(); } catch (e) { /* 무시 */ } installEvt = null; b.hidden = true; }
    } else if (act === 'copylink' || act === 'copycode') {
      var url = act === 'copycode' ? (lsGet('gv_code') || '') : appLink(), okc = false;
      try { if (navigator.clipboard && window.isSecureContext) { await navigator.clipboard.writeText(url); okc = true; } } catch (e) { okc = false; }
      if (!okc) {
        try {
          var ta = document.createElement('textarea'); ta.value = url; ta.setAttribute('readonly', ''); ta.style.position = 'fixed'; ta.style.opacity = '0';
          document.body.appendChild(ta); ta.select(); ta.setSelectionRange(0, url.length); okc = document.execCommand('copy'); ta.remove();
        } catch (e) { okc = false; }
      }
      if (okc) toast(act === 'copycode' ? '초대 코드를 복사했습니다' : '주소를 복사했습니다');
      else if (!b.parentNode.querySelector('.hinturl')) b.parentNode.insertAdjacentHTML('afterend', '<p class="hinturl small">' + esc(url) + '</p>');
    } else if (act === 'preset') {
      lsSet(LS_PRESET, v);
      b.parentNode.querySelectorAll('button').forEach(function (x) { x.setAttribute('aria-pressed', String(x.dataset.v === v)); });
      toast('가정을 바꿨습니다');
    } else if (act === 'calctax') {
      CALC.tax = v === 'on';
      b.parentNode.querySelectorAll('button').forEach(function (x) { x.setAttribute('aria-pressed', String(x.dataset.v === v)); });
      calcRun();
    } else if (act === 'calcclear') {
      CALC.v = {}; CALC.auto = null; CALC.hold = null;
      CALC_KEYS.forEach(function (k) { var i = document.getElementById('cf-' + k); if (i) i.value = ''; });
      calcRun();
    } else if (act === 'copy') {
      var info = await load('info');
      var txt = get(info, 'assumption_check.summary_text');
      if (!has(txt)) { toast('요약문 자료 없음'); return; }
      toast((await copyText(String(txt))) ? '요약문을 복사했습니다' : '복사하지 못했습니다');
    }
  });


  async function refreshData(showToast) {
    var my = ++refreshSeq, result = {};
    store = {};
    loadState = {};
    gaps = {};
    offline = navigator.onLine === false;
    var meta = await load('meta');
    if (my !== refreshSeq) return;
    if (!meta) offline = true;
    var rendered = await route(result);
    if (!showToast || !rendered || my !== refreshSeq) return rendered;
    if (result.viewFailed) toast('화면을 새로 고치지 못했습니다');
    else if (result.tab === 'econ' && loadState.econ !== 'live') toast(loadState.econ === 'cached' ?
      '이전 경제 자료를 표시합니다' : '경제 자료를 불러오지 못했습니다');
    else toast(offline || !meta ? '최신 자료를 가져오지 못했습니다' :
      meta.ok === false ? '새 계산이 완료되지 않아 이전 결과를 표시합니다' : '새로 고쳤습니다');
  }

  document.getElementById('refresh').addEventListener('click', function () {
    refreshData(true);
    recheck();
  });
  /* 2026-12-22: 앱을 띄워 둔 채 다른 일을 하다 돌아오면 어제 숫자가 그대로 있었다(갤럭시 앱은 30분 넘게 쉬면 스스로 다시 불러온다. 브라우저·홈 화면 앱에는 그 장치가 없음).
     10분 넘게 지나 돌아오면 자료 시각만 살짝 확인하고, 새 자료가 올라와 있을 때만 보던 자리 그대로 바꾼다. */
  var lastLook = Date.now(), LOOK_MS = 10 * 60000;
  async function lookForNew() {
    if (document.hidden || lock || !booted || Date.now() - lastLook < LOOK_MS) return;
    var ae = document.activeElement;
    if (ae && /^(INPUT|TEXTAREA)$/.test(ae.tagName)) return;          /* 계산기에 쓰는 중이면 건드리지 않는다 */
    lastLook = Date.now();
    var shown = await load('meta'), fresh = null;
    try {
      var r = await fetch('data/meta.json', { cache: 'no-cache' });
      if (r.ok && !r.headers.get('X-SW-Fallback')) fresh = await r.json();
    } catch (e) { return; }
    if (!usableEconData('meta', fresh) || (shown && shown.generated_at === fresh.generated_at)) return;
    spotSave();
    var m = spotKey ? SPOT[spotKey] : null;
    if (!(await refreshData(false))) return;
    if (m) spotRestore(m);
    toast('새 자료로 바꿨습니다');
  }
  document.addEventListener('visibilitychange', lookForNew);
  window.addEventListener('focus', lookForNew);

  document.addEventListener('click', function (ev) {
    var b = ev.target.closest && ev.target.closest('[data-mode]');
    if (b) setMode(b.dataset.mode);
  });
  app.addEventListener('toggle', function (ev) {
    markTw();
    spotSave();
    var d = ev.target;          /* 접힌 칸 안의 차트는 펼칠 때 폭에 맞춰 다시 그린다 */
    if (d && d.classList && d.classList.contains('simdetail')) calcSimToggle(d);
    if (d && d.open) Object.keys(ics).forEach(function (id) { var ic = ics[id]; if (ic.root && d.contains(ic.root)) icSched(ic); });
  }, true);
  app.addEventListener('input', calcInput);
  /* 초대 코드를 넣는 동안 미오는 눈을 감는다 */
  app.addEventListener('input', function (ev) { if (lock && mioNow && ev.target && ev.target.id === 'lockcode') mioNow.m.set(ev.target.value ? 'hide' : 'up'); });
  app.addEventListener('change', function (ev) {      /* 금액 칸은 입력을 마치면 1,000,000처럼 쉼표를 넣어 다시 보여 준다 */
    var t = ev.target, k = t && t.dataset && t.dataset.calc;
    if (!k || (k !== 'p' && k !== 'f')) return;
    var x = calcNum(k, t.value);
    if (x != null && isFinite(x) && x > 0) { t.value = calcShow(k, x); CALC.v[k] = t.value; calcSave(); }
  });
  app.addEventListener('submit', function (ev) {
    if (!ev.target || ev.target.id !== 'lockform') return;
    ev.preventDefault();
    var inp = document.getElementById('lockcode');
    var raw = inp ? inp.value : '';
    var code = normCode(raw);
    lock = { why: code ? 'wait' : 'empty', val: raw };
    route();
    if (!code) return;
    verify(code).then(function (res) { applyVerify(res, code, raw); });
  });
  window.addEventListener('hashchange', function () {
    if (/^#c=/i.test(location.hash)) {          /* 열려 있는 화면에서 초대 링크를 다시 누른 경우 */
      boot().then(function () { if (!lock) route().then(afterRoute); });
      return;
    }
    route().then(afterRoute);
  });
  window.addEventListener('resize', function () {
    Object.keys(ics).forEach(function (id) { if (ics[id].root) icSched(ics[id]); });
  });
  /* 차트 밖을 누르면 값 상자를 닫는다 */
  document.addEventListener('pointerdown', function (e) {
    var inside = e.target.closest && e.target.closest('.ic');
    Object.keys(ics).forEach(function (id) {
      var ic = ics[id];
      if (ic.root && ic.root !== inside && ic.crossT != null) icHideTip(ic);
    });
  });
  window.addEventListener('online', function () { if (!lock) refreshData(false); });
  window.addEventListener('offline', function () { document.getElementById('netnote').hidden = false; });

  boot();

  if ('serviceWorker' in navigator && location.protocol !== 'file:') {
    window.addEventListener('load', function () {
      navigator.serviceWorker.register('sw.js').catch(function () { /* 무시 */ });
    });
  }
})();
