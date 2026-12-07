/* 격자 변곡점 — 정적 PWA. data/*.json 만 읽는다. 외부 API 호출 없음. */
(function () {
  'use strict';

  var app = document.getElementById('app');
  var DISCLAIMER = '수리적 참고 자료이며 투자 조언이 아님';
  var FALLBACK_TICKERS = ['SOXL', 'USD', 'SOXX', 'TQQQ', 'QLD', 'QQQM', 'SPY', 'SCHD', 'GDE'];

  /* ---------------- 자료 불러오기 ---------------- */
  var store = {};
  var offline = false;

  function load(name) {
    if (!store[name]) {
      store[name] = fetch('data/' + name + '.json', { cache: 'no-cache' })
        .then(function (r) {
          if (r.headers.get('X-SW-Fallback')) offline = true;
          if (!r.ok) return null;
          return r.json().then(function (j) { return j && j.sample ? null : j; }, function () { return null; });
        })
        .catch(function () {
          if (navigator.onLine === false) offline = true;
          return null;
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
  function brk(v) { return has(v) ? esc(v).replace(/~/g, '~<wbr>') : '–'; }
  function pct(v) { return has(v) ? fmt(v) + '%' : '–'; }
  function sgn(v) { return typeof v === 'number' && v > 0 ? '+' + fmt(v) : fmt(v); }
  function arrow(v) { return v > 0 ? '▲' : v < 0 ? '▼' : '–'; }
  function dirWord(v) { return v > 0 ? '상승' : v < 0 ? '하락' : '보합'; }
  function chg(v, unit) {
    if (typeof v !== 'number') return '<span class="muted">–</span>';
    return '<span class="chg">' + arrow(v) + ' ' + fmt(Math.abs(v)) + (unit || '') + ' ' + dirWord(v) + '</span>';
  }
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
  function badge(text, kind) { return '<span class="badge ' + (kind || '') + '">' + esc(text) + '</span>'; }
  var BANDS = { '낮음': 1, '보통': 2, '높음': 3, '극단': 4 };
  function band(b) {
    if (!has(b)) return '<span class="muted">–</span>';
    var n = BANDS[b] || 0;
    var cells = '';
    for (var i = 1; i <= 4; i++) cells += '<i class="' + (i <= n ? 'on' : '') + '"></i>';
    return '<span class="band"><span class="meter" aria-hidden="true">' + cells + '</span><span>' + esc(b) + '</span></span>';
  }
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
    '분기급': '몇 주~몇 달짜리 파동의 저점·고점',
    '대단위급': '1~5년짜리 대사이클의 저점·고점(대바닥·대고점)',
    '대바닥': '대단위급 사이클의 바닥(1~5년에 한 번 나오는 큰 저점)',
    '확인선': '저점을 깨기 전에 이 가격을 회복하면 바닥 확정 확률이 이렇게 오릅니다',
    '80% 구간': '과거 검증에서 실제 값이 약 80% 들어온 범위',
    '백분위': '과거 기록 중 지금 값보다 낮았던 비율(높을수록 역사적으로 높은 편)',
    '괴리율': '현재가가 적정가 중간값에서 떨어진 정도'
  };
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
  var state = { frame: 'q', prange: 'all', eopen: {} };
  var LS_PRESET = 'gv_preset';
  function lsGet(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
  function lsSet(k, v) { try { localStorage.setItem(k, v); } catch (e) { /* 사생활 모드 등 */ } }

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
  var charts = {};
  var cidSeq = 0;
  function regChart(pts) { var id = 'c' + (++cidSeq); charts[id] = { pts: pts }; return id; }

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
  function timeTicks(t0, t1, maxN) {
    maxN = maxN || 5;
    var out = [];
    var spanY = (t1 - t0) / (365.25 * 864e5);
    if (spanY >= 2.5) {
      var y0 = new Date(t0).getUTCFullYear() + 1, y1 = new Date(t1).getUTCFullYear();
      var step = Math.max(1, Math.ceil((y1 - y0 + 1) / maxN));
      for (var y = y0; y <= y1; y += step) out.push([Date.UTC(y, 0, 1), String(y)]);
    } else {
      var d = new Date(t0);
      var mStart = d.getUTCFullYear() * 12 + d.getUTCMonth() + 1;
      var e = new Date(t1);
      var mEnd = e.getUTCFullYear() * 12 + e.getUTCMonth();
      var stepM = Math.max(1, Math.ceil((mEnd - mStart + 1) / 4));
      for (var mm = mStart; mm <= mEnd; mm += stepM) {
        var yy = Math.floor(mm / 12), mo = mm % 12;
        out.push([Date.UTC(yy, mo, 1), String(yy).slice(2) + '년 ' + (mo + 1) + '월']);
      }
    }
    return out;
  }
  function crosshair(H, top, bottom) {
    return '<line class="xh" x1="0" x2="0" y1="' + top + '" y2="' + bottom + '" visibility="hidden"/>' +
      '<circle class="xhd" r="3.5" cx="0" cy="0" visibility="hidden"/>';
  }
  function readout(id) {
    return '<p class="readout" id="ro-' + id + '">차트를 누르거나 옆으로 밀면 날짜별 값이 보입니다</p>';
  }

  /* 선 그래프 (선형 또는 로그). series: [{name, pts:[[date,val]]}] */
  function lineChart(opt) {
    var log = !!opt.log;
    var multi = opt.series.length > 1;
    var ser = opt.series.map(function (s) {
      return {
        name: s.name,
        pts: arr(s.pts).filter(function (p) {
          return Array.isArray(p) && typeof p[1] === 'number' && isFinite(p[1]) && (!log || p[1] > 0) && !isNaN(T(p[0]));
        }).map(function (p) { return [T(p[0]), p[1], p[0]]; })
      };
    }).filter(function (s) { return s.pts.length >= 2; });
    if (!ser.length) return null;
    var W = 340, H = opt.H || 190, L = 40, R = multi ? 58 : 12, TP = 10, B = 22;
    var t0 = Infinity, t1 = -Infinity, v0 = Infinity, v1 = -Infinity;
    ser.forEach(function (s) {
      s.pts.forEach(function (p) {
        if (p[0] < t0) t0 = p[0]; if (p[0] > t1) t1 = p[0];
        if (p[1] < v0) v0 = p[1]; if (p[1] > v1) v1 = p[1];
      });
    });
    if (t1 === t0) t1 = t0 + 864e5;
    var yLo, yHi, ticks;
    if (log) {
      yLo = v0 / 1.08; yHi = v1 * 1.08;
      ticks = logTicks(yLo, yHi);
    } else {
      var pad = (v1 - v0) * 0.08 || Math.abs(v1) * 0.05 || 1;
      yLo = v0 - pad; yHi = v1 + pad;
      ticks = linTicks(yLo, yHi, 4);
    }
    var x = function (t) { return L + (t - t0) / (t1 - t0) * (W - L - R); };
    var y = log
      ? function (v) { return TP + (Math.log(yHi) - Math.log(v)) / (Math.log(yHi) - Math.log(yLo)) * (H - B - TP); }
      : function (v) { return TP + (yHi - v) / (yHi - yLo) * (H - B - TP); };
    var g = '';
    ticks.forEach(function (v) {
      var yy = y(v).toFixed(1);
      g += '<line class="grid" x1="' + L + '" x2="' + (W - R) + '" y1="' + yy + '" y2="' + yy + '"/>' +
        '<text class="tick" x="' + (L - 5) + '" y="' + yy + '" dy="0.32em" text-anchor="end">' + tickLabel(v) + '</text>';
    });
    if (!log && yLo < 0 && yHi > 0) {
      g += '<line class="zero" x1="' + L + '" x2="' + (W - R) + '" y1="' + y(0).toFixed(1) + '" y2="' + y(0).toFixed(1) + '"/>';
    }
    timeTicks(t0, t1).forEach(function (tk) {
      if (tk[0] < t0 || tk[0] > t1) return;
      g += '<text class="tick" x="' + x(tk[0]).toFixed(1) + '" y="' + (H - 6) + '" text-anchor="middle">' + tk[1] + '</text>';
    });
    var lines = '', labels = '';
    var labelYs = [];
    ser.forEach(function (s, i) {
      var d = s.pts.map(function (p, j) { return (j ? 'L' : 'M') + x(p[0]).toFixed(1) + ' ' + y(p[1]).toFixed(1); }).join('');
      lines += '<path class="ln s' + (i % 4) + '" d="' + d + '"/>';
      if (multi) {
        var last = s.pts[s.pts.length - 1];
        var ly = y(last[1]);
        labelYs.forEach(function (o) { if (Math.abs(o - ly) < 11) ly = o + (ly >= o ? 11 : -11); });
        labelYs.push(ly);
        labels += '<text class="elabel" x="' + (W - R + 4) + '" y="' + ly.toFixed(1) + '" dy="0.32em">' + esc(s.name) + '</text>';
      }
    });
    var base = ser[0].pts;
    var hpts = base.map(function (p) {
      var parts = [esc(p[2])];
      ser.forEach(function (s) {
        var best = null, bd = Infinity;
        s.pts.forEach(function (q) { var dd = Math.abs(q[0] - p[0]); if (dd < bd) { bd = dd; best = q; } });
        if (best && bd < 40 * 864e5) parts.push((multi ? esc(s.name) + ' ' : '') + fmt(best[1]) + (opt.unit ? esc(opt.unit) : ''));
      });
      return { x: +x(p[0]).toFixed(1), y: +y(p[1]).toFixed(1), label: parts.join(' · ') };
    });
    var id = regChart(hpts);
    var aria = esc(opt.title || '선 그래프');
    return '<figure class="chartwrap"><svg class="chart" data-cid="' + id + '" viewBox="0 0 ' + W + ' ' + H + '" role="img" aria-label="' + aria + '">' +
      g + lines + labels + crosshair(H, TP, H - B) + '</svg>' + readout(id) + '</figure>';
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

  /* ---------------- 공통 조각 ---------------- */
  function footer(meta) {
    var when = meta ? (meta.data_time_note || meta.asof) : null;
    return '<footer class="foot"><p>' + DISCLAIMER + '</p><p>자료 기준: ' + (has(when) ? esc(when) : '자료 없음') + '</p></footer>';
  }
  function section(title, body, extraCls) {
    return '<section class="card ' + (extraCls || '') + '"><h2>' + title + '</h2>' + body + '</section>';
  }
  function details(key, title, body, open) {
    return '<details class="fold" data-k="' + esc(key) + '"' + (open ? ' open' : '') + '><summary><span>' + title + '</span></summary><div class="fold-body">' + body + '</div></details>';
  }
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
      cols = cols.concat(extra.map(function (k) { return { k: k, h: esc(k) }; }));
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
  function marketMini(c) {
    if (!isObj(c)) return '';
    return '<a class="mcard" href="#/market" aria-label="' + esc((c.name || '') + ' ' + (c.value || '') + (c.unit || '') + ' ' + (c.band || '')) + '">' +
      '<span class="mname">' + esc(c.name || '–') + '</span>' +
      '<span class="mval">' + fmt(c.value) + '<small>' + esc(c.unit || '') + '</small></span>' +
      '<span class="mrow">' + band(c.band) + spark(c.spark) + '</span>' +
      (c.stale_days > 0 ? '<span class="mstale">' + esc(c.stale_days) + '일 전 값</span>' : '') +
      '</a>';
  }
  function tickerBtn(t) {
    if (!isObj(t) || !has(t.ticker)) return '';
    var l = isObj(t.lines) ? t.lines : {};
    return '<a class="tbtn" href="#/t/' + encodeURIComponent(t.ticker) + '">' +
      '<span class="trow"><span class="tid"><b>' + esc(t.ticker) + '</b><span class="tname">' + esc(t.name || '') + '</span></span>' +
      '<span class="tpx"><b>' + fmt(t.price) + '</b>' + chg(t.chg_1d, '%') + '</span></span>' +
      '<span class="tline">' + (has(l.quarterly) ? esc(l.quarterly) : '분기급 자료 없음') + '</span>' +
      '<span class="tline">' + (has(l.big) ? esc(l.big) : '대단위급 계산 준비 중') + '</span>' +
      (t.uncertain ? '<span class="tbadges">' + badge('불확실성 큼', 'warn') + '</span>' : '') +
      '</a>';
  }

  async function viewHome() {
    var r = await Promise.all([load('meta'), load('tickers'), load('market'), load('econ')]);
    var meta = r[0], tk = r[1], market = r[2], econ = r[3];
    var h = '<h1 class="sr">홈</h1>';
    h += '<section class="card timecard"><p class="dtime"><span class="muted">자료 기준</span> ' + dataTime(meta, tk) + '</p>';
    if (meta && isObj(meta.stale) && meta.stale.is_stale) {
      h += '<div class="banner warn" role="alert">⚠ 자료가 ' + (has(meta.stale.hours) ? esc(meta.stale.hours) + '시간째 ' : '') + '갱신되지 않았습니다. 마지막 결과입니다.</div>';
    }
    h += '</section>';

    h += section('어제와 달라진 점', safe(function () {
      var c = arr(meta && meta.changes_today).filter(has);
      if (!meta) return null;
      if (!c.length) return '<p class="muted">눈에 띄게 달라진 점이 없습니다.</p>';
      return '<ul class="plain">' + c.map(function (x) { return '<li>' + esc(x) + '</li>'; }).join('') + '</ul>';
    }));
    var warns = arr(meta && meta.warnings).filter(function (w) { return isObj(w) && has(w.text); });
    if (warns.length) {
      h += '<ul class="notes">' + warns.map(function (w) {
        return '<li>' + (w.level === 'warn' || w.level === 'error' ? '⚠ ' : 'ⓘ ') + esc(w.text) + '</li>';
      }).join('') + '</ul>';
    }

    h += section('시장 지표', safe(function () {
      var cards = arr(market && market.cards).filter(isObj);
      if (!cards.length) return null;
      return '<div class="mgrid">' + cards.map(marketMini).join('') + '</div><a class="more" href="#/market">지표 자세히 보기 ›</a>';
    }));

    h += section('미국 경제 한 줄', safe(function () {
      if (!econ || !has(econ.headline)) return null;
      return '<p class="headline">' + esc(econ.headline) + '</p><a class="more" href="#/econ">경제 자세히 보기 ›</a>';
    }));

    h += section('종목', safe(function () {
      var list = arr(tk && tk.tickers).filter(isObj);
      if (!list.length) {
        return na('종목 목록 자료 없음') + '<div class="chiplinks">' + FALLBACK_TICKERS.map(function (s) {
          return '<a href="#/t/' + s + '">' + s + '</a>';
        }).join('') + '</div>';
      }
      return gl('분기급', '대단위급') + '<div class="tlist">' + list.map(tickerBtn).join('') + '</div>';
    }));
    h += footer(meta);
    return h;
  }

  /* ---------------- 종목 ---------------- */
  function rankTable(side, rank) {
    var rows = arr(rank).filter(isObj);
    if (!rows.length) return null;
    var body = rows.map(function (r) {
      var isRest = r.rank == null;
      var label = isRest ? '나머지' : esc(r.rank) + '순위';
      var when = has(r.when) ? brk(r.when) : (isRest ? '' : '–');
      if (has(r.when_detail)) when += '<small>' + brk(r.when_detail) + '</small>';
      var priceTxt = has(r.price) ? (isRest && r.price === '나머지' ? '<span class="muted">그 밖의 경우</span>' : brk(r.price)) : '–';
      var p = typeof r.prob === 'number' ? r.prob : null;
      return '<tr class="' + (isRest ? 'rest' : '') + '">' +
        '<th scope="row">' + label + '</th>' +
        '<td class="pr">' + priceTxt + '' + '</td>' +
        '<td class="wh">' + when + '</td>' +
        '<td class="pb"><span class="pbar" style="--w:' + (p == null ? 0 : Math.max(0, Math.min(100, p))) + '%"></span><b>' + pct(r.prob) + '</b></td></tr>';
    }).join('');
    return '<div class="tw"><table class="rank" aria-label="' + side + ' 순위"><thead><tr><th scope="col"></th><th scope="col">가격대</th><th scope="col">시점</th><th scope="col" class="num">확률</th></tr></thead><tbody>' + body + '</tbody></table></div>';
  }
  function range80(p) {
    return Array.isArray(p) && p.length >= 2 && has(p[0]) && has(p[1]) ? fmt(p[0]) + ' ~ ' + fmt(p[1]) : null;
  }
  function lineItem(label, val) { return has(val) ? '<div><dt>' + label + '</dt><dd>' + val + '</dd></div>' : ''; }

  function bottomBlock(b, kind) {
    if (!isObj(b)) return na();
    var h = rankTable('바닥', b.rank) || na('바닥 순위 자료 없음');
    var li = '';
    li += lineItem('바닥 가격 80% 구간', range80(b.p80_price));
    li += lineItem('새 저점이 나온다면 가격 80% 구간', range80(b.newlow_p80_price));
    li += lineItem('새 저점 시점 80% 구간', has(b.newlow_p80_when) ? brk(b.newlow_p80_when) : null);
    li += lineItem('새 저점 시점 중앙', has(b.newlow_median_when) ? esc(b.newlow_median_when) : null);
    li += lineItem('바닥 확정 시점 80% 구간', has(b.confirm_p80_when) ? brk(b.confirm_p80_when) : null);
    if (li) h += '<dl class="kv facts">' + li + '</dl>';
    h += byDate(b.by_date, kind === 'big' ? '대바닥' : '바닥');
    if (kind === 'big') {
      li = lineItem('대바닥 시점 80% 구간', has(b.p80_when) ? brk(b.p80_when) : null);
      if (has(b.median_price)) li += lineItem('중앙값', fmt(b.median_price) + (has(b.median_when) ? ' (' + esc(b.median_when) + ')' : ''));
      if (li && has(b.p80_when)) h += '<dl class="kv facts">' + li + '</dl>';
    }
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
    li += lineItem('고점 가격 80% 구간', range80(tp.p80_price));
    li += lineItem('고점 시점 80% 구간', has(tp.p80_when) ? brk(tp.p80_when) : null);
    if (has(tp.median_price) || has(tp.median_when)) {
      li += lineItem('중앙값', fmt(tp.median_price) + (has(tp.median_when) ? ' (' + esc(tp.median_when) + ')' : ''));
    }
    if (has(tp.p_above_prior_top)) li += lineItem('직전 고점' + (has(tp.prior_top) ? ' ' + fmt(tp.prior_top) : '') + '을 넘을 확률', pct(tp.p_above_prior_top));
    if (has(tp.p_ge_prior)) li += lineItem('직전 대고점 이상일 확률', pct(tp.p_ge_prior));
    if (has(tp.p_below_now)) li += lineItem('다음 고점이 지금 가격보다 낮을 확률', pct(tp.p_below_now));
    if (li) h += '<dl class="kv facts">' + li + '</dl>';
    h += byDate(tp.by_date, '대고점');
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
      ['방법별 차이', has(f.spread_ratio) ? '최고/최저 ' + fmt(f.spread_ratio) + '배' : null]
    ]) || '';
    h += gl('괴리율');
    if (isObj(f.methods)) {
      var rows = Object.keys(f.methods).map(function (k) { return { m: k, v: f.methods[k] }; });
      h += table([{ k: 'm', h: '방법', f: function (v) { return esc(v); } }, { k: 'v', h: '적정가', cls: 'num' }], rows) || '';
    }
    return h || null;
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
      body += '<tr><th scope="row">' + fmt(r.level) + '</th><td class="num">' + (has(r.vs_now) ? sgn(r.vs_now) + '%' : '–') + '</td>' +
        '<td class="num">' + pct(r.p21) + '</td><td class="num">' + pct(r.p63) + '</td><td class="num">' + pct(r.p252) + '</td></tr>';
    });
    if (!placed && typeof price === 'number') body += '<tr class="nowrow"><th scope="row">' + fmt(price) + '</th><td colspan="4">← 현재가</td></tr>';
    return '<p class="muted small">각 가격에 정해진 기간 안에 한 번이라도 닿을 확률입니다. (1개월≈21거래일, 3개월≈63거래일, 1년≈252거래일)</p>' +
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
        ], cf);
    }
    var td = arr(b.touch_down).filter(isObj);
    if (td.length) {
      h += '<h4>아래로 닿을 확률</h4><p class="muted small">' + (b.phase === 'up' ? '다음 대바닥이 이 가격 이하일 확률입니다.' : '이번 사이클 안에 이 가격까지 내려갈 확률입니다.') + '</p>' +
        table([{ k: 'level', h: '가격' }, { k: 'p', h: '닿을 확률', cls: 'num', f: pct }], td);
    }
    return h || null;
  }
  function cyclesBlock(cy) {
    var rows = arr(cy).filter(isObj);
    if (!rows.length) return null;
    var anySyn = rows.some(function (r) { return r.synthetic; });
    var h = '<ol class="cycles">' + rows.map(function (r) {
      return '<li><div class="cy1">' + (r.synthetic ? badge('합성', 'muted') + ' ' : '') +
        '<span>고점 ' + fmt(r.peak_date) + ' → 바닥 ' + fmt(r.bottom_date) + '</span></div>' +
        '<div class="cy2">하락 <b>' + (has(r.decline) ? fmt(r.decline) + '%' : '–') + '</b> · ' + (has(r.bear_days) ? fmt(r.bear_days) + '일' : '–') + '</div>' +
        '<div class="cy2">' + (has(r.top_date)
          ? '다음 고점 ' + fmt(r.top_date) + ' · 상승 <b>' + (has(r.mult) ? fmt(r.mult) + '배' : '–') + '</b> · ' + (has(r.bull_days) ? fmt(r.bull_days) + '일' : '–')
          : '<span class="muted">다음 고점 아직 없음(진행 중)</span>') + '</div></li>';
    }).join('') + '</ol>';
    if (anySyn) h += '<p class="muted small">합성: ETF 상장 전 구간을 기초지수로 재구성한 값입니다.</p>';
    return h;
  }

  function priceChart(t, range) {
    var ch = isObj(t.chart) ? t.chart : {};
    var w = arr(ch.weekly).filter(function (p) { return Array.isArray(p) && typeof p[1] === 'number' && p[1] > 0 && !isNaN(T(p[0])); })
      .map(function (p) { return [T(p[0]), p[1], p[0]]; });
    if (w.length < 2) return null;
    var tEnd = w[w.length - 1][0];
    if (range === '5y' || range === '2y') {
      var cut = tEnd - (range === '5y' ? 5 : 2) * 365.25 * 864e5;
      var ww = w.filter(function (p) { return p[0] >= cut; });
      if (ww.length >= 2) w = ww;
    }
    var t0 = w[0][0];
    var boxes = arr(ch.boxes).filter(function (b) { return isObj(b) && Array.isArray(b.p) && b.p[0] > 0 && b.p[1] > 0; });
    var pivots = arr(ch.pivots).filter(function (p) { return isObj(p) && p.price > 0 && T(p.date) >= t0 && T(p.date) <= tEnd; });
    var nTop = boxes.filter(function (b) { return b.type === 'top'; }).length;
    var nBot = boxes.length - nTop;
    var W = 340, L = 42, R = 6, TP = 10 + 15 * nTop, B = 22 + 15 * nBot;
    var H = 250 + TP + B;
    var plotR = W - R;
    var fut = boxes.length ? 0.3 : 0;
    var xEnd = L + (plotR - L) * (1 - fut);
    var vs = w.map(function (p) { return p[1]; });
    var dmin = Math.min.apply(null, vs), dmax = Math.max.apply(null, vs);
    var lo = dmin, hi = dmax;
    boxes.forEach(function (b) { lo = Math.min(lo, b.p[0]); hi = Math.max(hi, b.p[1]); });
    lo = Math.max(lo, dmin / 4) / 1.1; hi = Math.min(hi, dmax * 4) * 1.1;
    var x = function (tt) { return L + (tt - t0) / ((tEnd - t0) || 1) * (xEnd - L); };
    var y = function (v) { return TP + (Math.log(hi) - Math.log(v)) / (Math.log(hi) - Math.log(lo)) * (H - B - TP); };
    var cy = function (v) { return Math.max(TP, Math.min(H - B, y(v))); };
    var g = '';
    logTicks(lo, hi).forEach(function (v) {
      var yy = y(v).toFixed(1);
      g += '<line class="grid" x1="' + L + '" x2="' + plotR + '" y1="' + yy + '" y2="' + yy + '"/>' +
        '<text class="tick" x="' + (L - 5) + '" y="' + yy + '" dy="0.32em" text-anchor="end">' + tickLabel(v) + '</text>';
    });
    timeTicks(t0, tEnd, fut ? 4 : 5).forEach(function (tk) {
      if (tk[0] < t0 || tk[0] > tEnd) return;
      g += '<text class="tick" x="' + x(tk[0]).toFixed(1) + '" y="' + (H - B + 14) + '" text-anchor="middle">' + tk[1] + '</text>';
    });
    var futG = '';
    if (fut) {
      futG += '<rect class="futbg" x="' + xEnd.toFixed(1) + '" y="' + TP + '" width="' + (plotR - xEnd).toFixed(1) + '" height="' + (H - B - TP) + '"/>' +
        '<text class="tick" x="' + ((xEnd + plotR) / 2).toFixed(1) + '" y="' + (H - B + 14) + '" text-anchor="middle">앞으로</text>';
      var n = boxes.length;
      var colW = (plotR - xEnd - 4) / n;
      var labels = '';
      var ti = 0, bi = 0;
      boxes.forEach(function (b, i) {
        var y1 = cy(b.p[1]), y0 = cy(b.p[0]);
        var bx = xEnd + 4 + i * colW + 2, bw = Math.max(4, colW - 4);
        var isTop = b.type === 'top';
        var cls = 'box ' + (b.frame === 'big' ? 'bbig' : 'bq');
        futG += '<rect class="' + cls + '" x="' + bx.toFixed(1) + '" y="' + y1.toFixed(1) + '" width="' + bw.toFixed(1) + '" height="' + Math.max(2, y0 - y1).toFixed(1) + '" rx="2"/>';
        var short = (b.frame === 'big' ? '대' : '') + (isTop ? '고점' : '바닥');
        var sy = isTop ? y1 + 13 : y0 - 5;
        if (y0 - y1 > 18) futG += '<text class="boxword" x="' + (bx + bw / 2).toFixed(1) + '" y="' + sy.toFixed(1) + '" text-anchor="middle">' + short + '</text>';
        var word = (b.frame === 'big' ? '대단위급 ' : '분기급 ') + (isTop ? '고점 범위' : '바닥 범위');
        var ly = isTop ? 11 + 15 * (ti++) : H - B + 28 + 15 * (bi++);
        var lead = '<line class="lead" x1="' + (bx + bw / 2).toFixed(1) + '" x2="' + (bx + bw / 2).toFixed(1) + '" y1="' + (isTop ? ly + 3 : ly - 11).toFixed(1) + '" y2="' + (isTop ? y1 : y0).toFixed(1) + '"/>';
        labels += lead + '<text class="boxlabel" x="' + (plotR - 2) + '" y="' + ly.toFixed(1) + '" text-anchor="end">' + esc(word) + (has(b.when) ? ' · ' + esc(b.when) : '') + '</text>';
      });
      futG += labels;
    }
    var d = w.map(function (p, j) { return (j ? 'L' : 'M') + x(p[0]).toFixed(1) + ' ' + y(p[1]).toFixed(1); }).join('');
    var mk = '';
    pivots.forEach(function (p) {
      var px = x(T(p.date)), py = y(p.price);
      var unc = p.confirmed === false ? ' unc' : '';
      if (p.frame === 'big') {
        if (p.type === 'top') {
          mk += '<path class="pv pvbig' + unc + '" d="M' + px.toFixed(1) + ' ' + (py - 8).toFixed(1) + ' l8 8 l-8 8 l-8 -8 z"/>';
        } else {
          mk += '<rect class="pv pvbig' + unc + '" x="' + (px - 7).toFixed(1) + '" y="' + (py - 7).toFixed(1) + '" width="14" height="14"/>';
        }
      } else {
        if (p.type === 'top') {
          mk += '<path class="pv pvq' + unc + '" d="M' + px.toFixed(1) + ' ' + (py - 13).toFixed(1) + ' l5 8 h-10 z"/>';
        } else {
          mk += '<path class="pv pvq' + unc + '" d="M' + px.toFixed(1) + ' ' + (py + 13).toFixed(1) + ' l5 -8 h-10 z"/>';
        }
      }
    });
    var last = w[w.length - 1];
    var lx = x(last[0]), ly2 = y(last[1]);
    var now = '<circle class="nowdot" cx="' + lx.toFixed(1) + '" cy="' + ly2.toFixed(1) + '" r="3.5"/>' +
      '<text class="nowlabel" x="' + (lx - 6).toFixed(1) + '" y="' + (ly2 - 8).toFixed(1) + '" text-anchor="end">' + fmt(last[1]) + '</text>';
    var hpts = w.map(function (p) { return { x: +x(p[0]).toFixed(1), y: +y(p[1]).toFixed(1), label: esc(p[2]) + ' · ' + fmt(p[1]) }; });
    var id = regChart(hpts);
    var hasBig = pivots.some(function (p) { return p.frame === 'big'; });
    var legend = '<p class="legend">▲ 분기급 고점 · ▼ 분기급 저점' + (hasBig ? ' · ◇ 대단위급 고점 · □ 대단위급 저점' : '') +
      '<br>속이 빈 표시는 아직 확정되지 않은 꼭짓점' + (fut ? '<br>오른쪽 상자: 앞으로의 예상 가격 범위(80% 구간)와 시점' : '') + '</p>';
    var boxList = boxes.length ? '<ul class="facts">' + boxes.map(function (b) {
      return '<li><span class="muted">' + (b.frame === 'big' ? '대단위급 ' : '분기급 ') + (b.type === 'top' ? '고점' : '바닥') + ' 범위</span> ' +
        fmt(b.p[0]) + ' ~ ' + fmt(b.p[1]) + (has(b.when) ? ' · ' + esc(b.when) : '') + '</li>';
    }).join('') + '</ul>' : '';
    return '<figure class="chartwrap"><svg class="chart price" data-cid="' + id + '" viewBox="0 0 ' + W + ' ' + H + '" role="img" aria-label="주간 가격 로그축 차트">' +
      '<defs><clipPath id="pclip"><rect x="' + L + '" y="' + TP + '" width="' + (plotR - L) + '" height="' + (H - B - TP) + '"/></clipPath></defs>' +
      g + futG + '<g clip-path="url(#pclip)"><path class="ln s0" d="' + d + '"/>' + mk + '</g>' + now + crosshair(H, TP, H - B) + '</svg>' +
      readout(id) + legend + boxList + '</figure>';
  }
  function chartSection(t) {
    var btns = [['all', '전체'], ['5y', '5년'], ['2y', '2년']].map(function (r) {
      return '<button type="button" data-act="prange" data-v="' + r[0] + '" aria-pressed="' + (state.prange === r[0]) + '">' + r[1] + '</button>';
    }).join('');
    var c = priceChart(t, state.prange);
    if (!c) return null;
    return '<div class="seg small" role="group" aria-label="차트 기간">' + btns + '</div><div id="pchart">' + c + '</div>';
  }

  function methodsQ(q) {
    if (!isObj(q)) return null;
    var m = isObj(q.methods) ? q.methods : {};
    var pb = isObj(q.p_bottom_in) ? q.p_bottom_in : {};
    var h = '';
    h += kv([
      ['바닥 확률 (최종)', has(pb.value) ? pct(pb.value) : null],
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
    if (isObj(q.state)) {
      var s = q.state;
      h += '<h4>현재 파동 상태</h4>' + (kv([
        ['방향', has(s.direction) ? esc(s.direction) : null],
        ['직전 고점', has(s.peak) ? fmt(s.peak) + (has(s.peak_date) ? ' (' + esc(s.peak_date) + ')' : '') : null],
        ['고점 대비', has(s.from_peak_pct) ? sgn(s.from_peak_pct) + '%' : null],
        ['직전 저점', has(s.prior_low) ? fmt(s.prior_low) + (has(s.prior_low_date) ? ' (' + esc(s.prior_low_date) + ')' : '') : null],
        ['저점 대비 반등', has(s.rebound_pct) ? sgn(s.rebound_pct) + '%' : null],
        ['반등 고점', has(s.rebound_high) ? fmt(s.rebound_high) + (has(s.rebound_high_date) ? ' (' + esc(s.rebound_high_date) + ')' : '') : null],
        ['고점 이후 경과', has(s.days_from_peak) ? fmt(s.days_from_peak) + '일' : null],
        ['기초지수 낙폭', has(s.underlying_depth_pct) ? sgn(s.underlying_depth_pct) + '%' : null],
        ['바닥 확정에 필요한 기초지수 반등', has(s.confirm_up_pct) ? '+' + fmt(s.confirm_up_pct) + '%' : null],
        ['이번 하락 깊이 백분위', has(s.decline_pctile) ? fmt(s.decline_pctile) : null]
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

  function heroBlock(fd, kind) {
    var up = kind === 'big' && fd.phase === 'up';
    var p = up ? get(fd, 'p_top_in.value') : get(fd, 'p_bottom_in.value');
    var badges = '';
    if (fd.small_sample) badges += badge('검증 표본 적음', 'warn');
    if (fd.uncertain) badges += badge('불확실성 큼', 'warn');
    var h = '<div class="hero"><p class="hero-label">' + (up ? '고점이 이미 형성됐을 확률' : '바닥이 이미 형성됐을 확률') +
      (kind === 'big' ? ' <span class="muted">(' + (up ? '대고점' : '대바닥') + ' 기준)</span>' : '') + '</p>' +
      '<p class="hero-num">' + (has(p) ? pct(p) : '–') + '</p>' + (badges ? '<p class="badges">' + badges + '</p>' : '') + '</div>';
    if (kind === 'big' && isObj(fd.extreme) && has(fd.extreme.price)) {
      h += '<p class="state">' + (up
        ? '대단위급 상승 중 · 지금까지 최고 ' + fmt(fd.extreme.price) + ' (' + esc(fd.extreme.date) + ')'
        : '대단위급 하락 중 · 지금까지 최저 ' + fmt(fd.extreme.price) + ' (' + esc(fd.extreme.date) + ')') + '</p>';
      if (has(fd.d)) h += '<p class="muted small">기준: ' + (up ? '고점에서 ' + Math.round(fd.d * 100) + '% 떨어지면 대고점 확정'
        : '저점에서 ' + fmt(Math.round(100 / (1 - fd.d)) / 100) + '배 오르면 대바닥 확정') + '</p>';
      if (isObj(fd.d_range) && has(fd.d_range.p_lo)) h += '<p class="muted small">기준 폭을 ±5%p 바꾸면 ' + pct(fd.d_range.p_lo) + '~' + pct(fd.d_range.p_hi) + '</p>';
    }
    if (kind === 'big') h += gl(up ? '대고점' : '대바닥');
    if (kind === 'q' && isObj(fd.state) && has(fd.state.direction)) h += '<p class="state">' + esc(fd.state.direction) + '</p>';
    return h;
  }

  function frameBlock(t, info, meta) {
    var kind = state.frame;
    var q = isObj(t.quarterly) ? t.quarterly : null;
    var fd, h = '', bigNote = '';
    if (kind === 'big') {
      var src = bigSource(t, info, meta);
      fd = isObj(src.d) ? src.d : null;
      bigNote = fd && fd.generic ? '' : src.note;
    } else {
      fd = q;
    }
    if (!fd) {
      h += '<div class="card"><p class="na big">' + (kind === 'big' ? '대단위급 계산 준비 중' : '분기급 자료 없음') + '</p>' +
        (kind === 'big' && has(get(t, 'lines.big')) && t.lines.big !== '대단위급 계산 준비 중' ? '<p class="muted">' + esc(t.lines.big) + '</p>' : '') + '</div>';
    } else {
      h += '<div class="card">' + safe(function () { return heroBlock(fd, kind); }) +
        (kind === 'big' && bigNote ? '<p class="muted small">' + bigNote + ' · <a href="#/info">정보 탭에서 변경</a></p>' : '') +
        (kind === 'big' && fd.generic ? '<p class="muted small">경로모형과 과거 대사이클을 반반 섞은 값입니다 (판단값 가정 없음).</p>' : '') + '</div>';
      if (kind === 'big' && fd.phase === 'up') {
        h += section('대고점 후보 (이번 상승)', safe(function () { return topBlock(fd.top); }));
        h += section('다음 대바닥 후보', safe(function () { return bottomBlock(fd.bottom, kind); }));
      } else {
        h += section(kind === 'big' ? '대바닥 후보' : '바닥 후보', safe(function () { return bottomBlock(fd.bottom, kind); }));
        h += section(kind === 'big' ? '다음 대고점 후보' : '고점 후보', safe(function () { return topBlock(fd.top); }));
      }
      h += gl('80% 구간');
      var rs = arr(fd.reasons).filter(has);
      if (rs.length) h += section('이유', '<ul class="plain reasons">' + rs.map(function (r) { return '<li>' + esc(r) + '</li>'; }).join('') + '</ul>');
    }
    var price = typeof t.price === 'number' ? t.price : null;
    var folds = '';
    folds += details('fair', '적정가와 괴리율', safe(function () { return fairBlock(q && q.fair, price); }));
    folds += details('ladder', '격자 사다리', kind === 'big'
      ? (fd ? safe(function () { return ladderBig(fd); }) : na('대단위급 계산 준비 중'))
      : safe(function () { return ladderQ(q, price); }));
    var cyc = kind === 'big' && fd && arr(fd.cycles).length ? fd.cycles : (q && q.cycles);
    folds += details('cycles', '과거 사이클 표', safe(function () { return cyclesBlock(cyc); }));
    folds += details('chart', '로그축 차트', safe(function () { return chartSection(t); }));
    folds += details('methods', '방법별 결과', kind === 'big'
      ? (fd ? safe(function () { return methodsBig(fd); }) : na('대단위급 계산 준비 중'))
      : safe(function () { return methodsQ(q); }));
    h += '<div class="folds">' + folds + '</div>';
    return h;
  }

  var tickerCtx = null;
  async function viewTicker(sym) {
    var r = await Promise.all([load('t_' + sym), load('meta'), load('info'), load('tickers')]);
    var t = r[0], meta = r[1], info = r[2], tk = r[3];
    var row = arr(tk && tk.tickers).filter(function (x) { return isObj(x) && x.ticker === sym; })[0] || null;
    if (!isObj(t)) t = row ? { ticker: row.ticker, name: row.name, price: row.price, chg_1d: row.chg_1d, lines: row.lines, quarterly: null, big: null } : null;
    var h = '<p class="back"><a href="#/" class="backlink">‹ 홈</a></p>';
    if (!t) {
      h += '<h1>' + esc(sym) + '</h1>' + na('이 종목 자료 없음') + footer(meta);
      return h;
    }
    var unc = (row && row.uncertain) || get(t, 'quarterly.uncertain');
    h += '<header class="thead"><h1>' + esc(t.ticker || sym) + ' <span class="tname">' + esc(t.name || '') + '</span></h1>' +
      '<p class="tprice"><b>' + fmt(t.price) + '</b> ' + chg(t.chg_1d, '%') + (unc ? ' ' + badge('불확실성 큼', 'warn') : '') + '</p>' +
      (has(t.asof) ? '<p class="muted small">' + esc(t.asof) + ' 종가</p>' : '') + '</header>';
    var l = isObj(t.lines) ? t.lines : (row && isObj(row.lines) ? row.lines : {});
    h += '<section class="card summary" aria-label="요약"><ol class="sum3">' +
      '<li>' + (has(l.quarterly) ? esc(l.quarterly) : '분기급 자료 없음') + '</li>' +
      '<li>' + (has(l.big) ? esc(l.big) : '대단위급 계산 준비 중') + '</li>' +
      '<li>' + (has(l.next_top) ? esc(l.next_top) : '다음 고점 자료 없음') + '</li></ol>' +
      gl('분기급', '대단위급', '80% 구간') + '</section>';
    h += '<div class="seg" role="group" aria-label="파동 단위 선택">' +
      '<button type="button" data-act="frame" data-v="q" aria-pressed="' + (state.frame === 'q') + '">분기급</button>' +
      '<button type="button" data-act="frame" data-v="big" aria-pressed="' + (state.frame === 'big') + '">대단위급</button></div>';
    var seenSnap = Object.assign({}, seen);
    tickerCtx = { t: t, info: info, meta: meta, seen: seenSnap };
    h += '<div id="frame">' + frameBlock(t, info, meta) + '</div>';
    h += footer(meta);
    return h;
  }
  function rerenderFrame() {
    if (!tickerCtx) return;
    var box = document.getElementById('frame');
    if (!box) return;
    var open = {};
    box.querySelectorAll('details[open]').forEach(function (d) { open[d.dataset.k] = 1; });
    seen = Object.assign({}, tickerCtx.seen);
    box.innerHTML = frameBlock(tickerCtx.t, tickerCtx.info, tickerCtx.meta);
    box.querySelectorAll('details').forEach(function (d) { if (open[d.dataset.k]) d.open = true; });
  }

  /* ---------------- 경제 ---------------- */
  function econItem(it, key) {
    if (!isObj(it)) return '';
    var meta = [];
    if (has(it.prev)) meta.push('이전 ' + fmt(it.prev));
    if (has(it.change)) meta.push('변화 ' + fmt(it.change));
    if (has(it.pctile)) meta.push('백분위 ' + fmt(it.pctile));
    var canChart = isObj(it.series) && Object.keys(it.series).some(function (k) { return arr(it.series[k]).length >= 2; });
    var head = '<span class="iname">' + esc(it.name || it.id || '–') + '</span>' +
      '<span class="ival">' + fmt(it.value) + '<small>' + esc(it.unit || '') + '</small></span>' +
      '<span class="idir">' + dirArrowWord(it.direction) + '</span>' +
      '<span class="imeta">' + meta.join(' · ') + '</span>' +
      '<span class="iref">' + (has(it.ref_period) ? esc(it.ref_period) + ' 기준' : '') + '</span>';
    if (!canChart) return '<div class="irow"><div class="ihead nochart">' + head + '</div></div>';
    return '<div class="irow"><button type="button" class="ihead" data-act="eitem" data-k="' + esc(key) + '" aria-expanded="false">' + head +
      '<span class="ichev" aria-hidden="true">차트 ›</span></button><div class="ichart" id="ic-' + esc(key) + '" hidden></div></div>';
  }
  var econCtx = null;
  function econChart(key) {
    var it = econCtx && econCtx.items[key];
    if (!it) return na();
    var ser = it.series || {};
    var opts = [['1y', '1년'], ['5y', '5년'], ['all', '전체']].filter(function (o) { return arr(ser[o[0]]).length >= 2; });
    if (!opts.length) return na();
    var cur = state.eopen[key] && opts.some(function (o) { return o[0] === state.eopen[key]; }) ? state.eopen[key] : opts[0][0];
    state.eopen[key] = cur;
    var btns = opts.map(function (o) {
      return '<button type="button" data-act="erange" data-k="' + esc(key) + '" data-v="' + o[0] + '" aria-pressed="' + (o[0] === cur) + '">' + o[1] + '</button>';
    }).join('');
    return '<div class="seg small" role="group" aria-label="기간">' + btns + '</div>' +
      (lineChart({ series: [{ name: it.name, pts: ser[cur] }], unit: it.unit, title: (it.name || '') + ' 추이' }) || na());
  }

  function econSnapshot(e, meta) {
    var h = '';
    h += section('한 줄 요약', safe(function () {
      var parts = arr(e.headline_parts).filter(isObj);
      if (parts.length) {
        return '<div class="chips">' + parts.map(function (p) {
          return '<div class="chip"><span class="ax">' + esc(p.axis || '') + '</span><b>' + esc(p.state || '–') + '</b><span class="ev">' + esc(p.evidence || '') + '</span></div>';
        }).join('') + '</div>';
      }
      return has(e.headline) ? '<p class="headline">' + esc(e.headline) + '</p>' : null;
    }));
    h += section('경기 국면', safe(function () {
      var r = e.regime;
      if (!isObj(r)) return null;
      return kv([
        ['국면', has(r.quadrant) ? '<b>' + esc(r.quadrant) + '</b>' : null],
        ['성장 흐름', has(r.growth_mom) ? dirArrowWord(r.growth_mom) : null],
        ['물가 흐름', has(r.infl_mom) ? dirArrowWord(r.infl_mom) : null],
        ['정책', has(r.policy) ? esc(r.policy) : null],
        ['유동성', has(r.liquidity) ? dirArrowWord(r.liquidity) : null],
        ['신용', has(r.credit) ? esc(r.credit) : null]
      ]);
    }));
    h += section('침체 신호', safe(function () {
      var rc = get(e, 'regime.recession');
      if (!isObj(rc)) return null;
      return (kv([
        ['침체 확률 (프로빗 모형)', has(rc.probit) ? '<b class="numbig">' + pct(rc.probit) + '</b>' : null],
        ['샴 지표 (실업률 변화)', has(rc.sahm) ? fmt(rc.sahm) : null],
        ['10년-3개월 금리차', has(rc.curve_10y3m) ? sgn(rc.curve_10y3m) + '%p' + (rc.curve_10y3m < 0 ? ' <span class="muted small">(역전)</span>' : '') : null]
      ]) || '') + (has(rc.sahm) ? '<p class="muted small">샴 지표는 0.5 이상이면 침체 신호로 봅니다.</p>' : '') + (has(rc.note) ? '<p class="muted small">' + esc(rc.note) + '</p>' : '');
    }));
    h += section('달라진 점', safe(function () {
      var c = arr(e.changes).filter(function (x) { return isObj(x) ? has(x.text) : has(x); });
      if (!c.length) return Array.isArray(e.changes) ? '<p class="muted">크게 달라진 지표가 없습니다.</p>' : null;
      return '<ul class="plain">' + c.map(function (x) { return '<li>' + esc(isObj(x) ? x.text : x) + '</li>'; }).join('') + '</ul>';
    }));
    var groups = arr(e.groups).filter(isObj);
    econCtx = { items: {} };
    h += '<section class="card"><h2>지표 묶음</h2>' + (groups.length ? gl('백분위') + groups.map(function (g, gi) {
      var items = arr(g.items).filter(isObj);
      var body = items.length ? items.map(function (it, ii) {
        var key = gi + '-' + ii;
        econCtx.items[key] = it;
        return econItem(it, key);
      }).join('') : na();
      return details('g' + gi, esc(g.name || g.id || '묶음') + ' <span class="muted small">' + items.length + '개</span>', body, gi === 0);
    }).join('') : na()) + '</section>';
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
    h += section('다가오는 일정', safe(function () {
      var cal = arr(e.calendar).filter(isObj);
      if (!cal.length) return Array.isArray(e.calendar) ? '<p class="muted">등록된 일정이 없습니다.</p>' : null;
      var asof = (meta && meta.asof) || e.asof;
      return '<ul class="cal">' + cal.map(function (c) {
        var past = has(asof) && has(c.date) && String(c.date) < String(asof);
        var stale = c.stale === true || past;
        return '<li><span class="cd">' + fmt(c.date) + '</span><span class="ce">' + esc(c.event || '–') +
          (has(c.source) ? ' <span class="muted small">' + esc(c.source) + '</span>' : '') +
          (stale ? ' ' + badge('일정 갱신 필요', 'warn') : '') + '</span></li>';
      }).join('') + '</ul>';
    }));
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
        var c = lineChart({ series: ser, unit: '%', title: '지역별 통화량 전년비 추이', H: 170 });
        if (c) out += '<h4>추이 (전년비, %)</h4>' + c;
      }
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
      var c = ser.length ? lineChart({ series: ser.slice(0, 4), unit: '%', title: '기준금리 추이', H: 170 }) : null;
      if (c) out += c;
      if (ser.length > 4) out += '<p class="muted small">차트는 앞의 4개 지역만 그립니다.</p>';
      return out;
    }));
    h += section('물가 (CPI 전년비)', safe(function () {
      return table([
        { k: 'area', h: '지역', f: function (v) { return esc(v); } },
        { k: 'yoy', h: '전년비', cls: 'num', f: function (v) { return has(v) ? fmt(v) + '%' : ''; } },
        { k: 'ref', h: '기준월', cls: 'num', f: function (v) { return has(v) ? fmt(v) : ''; } },
        { k: 'series', h: '자료', f: function (v) { return typeof v === 'string' ? esc(v) : ''; } }
      ], it.cpi);
    }));
    if (has(it.relation_note)) h += '<p class="muted note">' + esc(it.relation_note) + '</p>';
    return h;
  }

  async function viewEcon(sub) {
    var r = await Promise.all([load('econ'), load('meta')]);
    var e = r[0], meta = r[1];
    sub = sub === 'intl' ? 'intl' : 'us';
    var h = '<h1>경제</h1><div class="seg" role="tablist" aria-label="경제 화면">' +
      '<a role="tab" href="#/econ" aria-selected="' + (sub === 'us') + '">미국 스냅샷</a>' +
      '<a role="tab" href="#/econ/intl" aria-selected="' + (sub === 'intl') + '">주요국 비교</a></div>';
    if (!isObj(e)) {
      h += section(sub === 'us' ? '미국 스냅샷' : '주요국 비교', na());
    } else {
      if (has(e.asof)) h += '<p class="muted small">경제 자료 기준 ' + esc(e.asof) + '</p>';
      h += sub === 'us' ? econSnapshot(e, meta) : econIntl(e);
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
        if (isObj(c.cross_check)) rows.push(['교차 확인', esc(c.cross_check.name || '') + ' ' + fmt(c.cross_check.value) + (has(c.cross_check.asof) ? ' <span class="muted small">(' + esc(c.cross_check.asof) + ')</span>' : '')]);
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
    if (c.id !== 'feargreed' && has(c.source) && c.source !== 'CNN' && /fear|공포/.test(String(c.name))) {
      rows.push(['출처', badge('자체 계산(근사)', 'warn')]);
    }
    return rows;
  }
  function marketCard(c) {
    if (!isObj(c)) return '';
    var u = chgUnit(c.unit);
    var h = '<article class="card mbig"><header class="mhead"><h2>' + esc(c.name || '–') + '</h2>' + band(c.band) + '</header>' +
      '<div class="mmain"><p class="mval big">' + fmt(c.value) + '<small>' + esc(c.unit || '') + '</small></p>' + spark(c.spark) + '</div>' +
      '<p class="mchg"><span>1주 ' + chg(c.chg_1w, u) + '</span><span>1개월 ' + chg(c.chg_1m, u) + '</span></p>' +
      (has(c.pctile) ? '<p class="mpct">백분위 <b>' + fmt(c.pctile) + '</b>' + (has(c.pctile_period) ? ' <span class="muted small">(' + esc(c.pctile_period) + ' 기준)</span>' : '') + '</p>' : '') +
      (has(c.text) ? '<p class="mtext">' + esc(c.text) + '</p>' : '');
    var ex = kv(marketExtras(c));
    if (ex) h += ex;
    h += '<p class="muted small">' + (has(c.asof) ? esc(c.asof) + ' 기준' : '기준일 자료 없음') +
      (c.stale_days > 0 ? ' · ' + badge(c.stale_days + '일 전 값', 'warn') : '') + '</p></article>';
    return h;
  }
  async function viewMarket() {
    var r = await Promise.all([load('market'), load('meta')]);
    var m = r[0], meta = r[1];
    var h = '<h1>지표</h1>';
    var cards = arr(m && m.cards).filter(isObj);
    if (!cards.length) h += section('시장 지표', na());
    else {
      h += gl('백분위');
      h += cards.map(function (c) { return safe(function () { return marketCard(c); }); }).join('');
    }
    h += footer(meta);
    return h;
  }

  /* ---------------- 정보 ---------------- */
  async function viewInfo() {
    var r = await Promise.all([load('info'), load('meta')]);
    var info = r[0], meta = r[1];
    var h = '<h1>정보</h1>';
    var ip = info || {};
    var sel = currentPreset(info, meta);
    h += section('가정 프리셋', safe(function () {
      var list = presetList(info);
      return '<div class="seg wrap" role="group" aria-label="가정 프리셋">' + list.map(function (p) {
        return '<button type="button" data-act="preset" data-v="' + esc(p.id) + '" aria-pressed="' + (p.id === sel) + '">' + esc(p.name || p.id) + '</button>';
      }).join('') + '</div><p class="muted small">선택한 가정은 이 기기에 저장되고, 종목 화면의 대단위급 숫자에 적용됩니다. 종목 자료에 그 가정의 계산값이 없으면 기본값을 보여 줍니다.</p>';
    }));
    h += section('가정 점검', safe(function () {
      var a = ip.assumption_check;
      if (!isObj(a)) return null;
      var due = a.due === true || (typeof a.days === 'number' && a.days > 45);
      return (due ? '<p>' + badge('가정 점검 필요', 'warn') + '</p>' : '') +
        (kv([
          ['마지막 점검', has(a.last) ? fmt(a.last) : null],
          ['지난 날수', has(a.days) ? fmt(a.days) + '일' : null]
        ]) || '') +
        (has(a.summary_text) ? '<button type="button" class="btn" data-act="copy">가정 점검용 요약문 복사</button>' : na('요약문 자료 없음'));
    }));
    h += section('순차 백테스트 결과', safe(function () {
      var b = ip.backtest;
      if (!isObj(b)) return null;
      var flag = function (r) {
        var w = [];
        if (r.bad === true || r.flag) w.push(typeof r.flag === 'string' ? r.flag : '점검');
        if (typeof r.hold_pred === 'number' && typeof r.hold_real === 'number' && Math.abs(r.hold_pred - r.hold_real) >= 10) w.push('예측·실제 차이 큼');
        if (typeof r.rank1_pred === 'number' && typeof r.rank1_hit === 'number' && Math.abs(r.rank1_pred - r.rank1_hit) >= 10) w.push('1순위 차이 큼');
        if (typeof r.cov80 === 'number' && (r.cov80 < 70 || r.cov80 > 90)) w.push('80% 구간 벗어남');
        if (typeof r.n === 'number' && r.n < 10) w.push('표본 적음');
        return w;
      };
      var t = table([
        { k: 'family', h: '종목군', f: function (v) { return esc(v); } },
        { k: 'lev', h: '배수', f: function (v) { return esc(v); } },
        { k: 'frame', h: '단위', f: function (v) { return esc(v); } },
        { k: 'n', h: '표본', cls: 'num' },
        { k: 'hold_pred', also: ['hold_real'], h: '바닥 유지<br><small>예측/실제</small>', cls: 'num', f: function (v, r) { return pct(v) + ' / ' + pct(r.hold_real); } },
        { k: 'rank1_pred', also: ['rank1_hit'], h: '1순위<br><small>예측/적중</small>', cls: 'num', f: function (v, r) { return pct(v) + ' / ' + pct(r.rank1_hit); } },
        { k: 'cov80', h: '80% 구간<br><small>실제 포함</small>', cls: 'num', f: pct },
        { k: '_flag', h: '점검', f: function (_, r) { var w = flag(r); return w.length ? w.map(function (x) { return badge(x, 'warn'); }).join(' ') : '<span class="muted">양호</span>'; } }
      ], b.rows, { extra: true, skip: ['bad', 'flag'], cls: 'small', rowCls: function (r) { return flag(r).length ? 'badrow' : ''; } });
      return (has(b.note) ? '<p class="muted small">' + esc(b.note) + '</p>' : '') + (t || na()) +
        '<p class="muted small">결과가 나쁜 줄도 숨기지 않고 모두 보여 줍니다. 80% 구간은 실제 포함 비율이 80%에 가까울수록 잘 맞은 것입니다.</p>';
    }));
    h += section('확률 보정', safe(function () {
      var c = ip.calibration;
      if (!isObj(c)) return null;
      return table([
        { k: 'family', h: '종목군', f: function (v) { return esc(v); } },
        { k: 'lev', h: '배수', f: function (v) { return esc(v); } },
        { k: 'before', h: '보정 전', cls: 'num', f: pct },
        { k: 'after', h: '보정 후', cls: 'num', f: pct },
        { k: 'real', h: '실제', cls: 'num', f: pct },
        { k: 'method', h: '방법', f: function (v) { return esc(v); }, cls: 'wide' }
      ], c.rows, { extra: true, cls: 'small' });
    }));
    h += section('방법 채택', safe(function () {
      var a = ip.adoption;
      if (!isObj(a)) return null;
      return table([
        { k: 'family', h: '종목군', f: function (v) { return esc(v); } },
        { k: 'method', h: '방법', f: function (v) { return esc(v); } },
        { k: 'logscore', h: '로그점수', cls: 'num' },
        { k: 'weight', h: '가중치', cls: 'num' },
        { k: 'adopted', h: '채택', f: function (v) { return v === true ? '채택' : v === false ? '<span class="muted">제외</span>' : '–'; } }
      ], a.rows, { extra: true, cls: 'small' }) + '<p class="muted small">로그점수는 0에 가까울수록 과거 예측이 잘 맞았다는 뜻입니다.</p>';
    }));
    h += section('규칙', safe(function () {
      return table([
        { k: 'name', h: '규칙', f: function (v) { return esc(v); } },
        { k: 'status', h: '상태', f: function (v) { return esc(v); } },
        { k: 'oos', h: '표본외 검증', f: function (v) { return esc(v); } },
        { k: 'effect', h: '효과', f: function (v) { return esc(v); } }
      ], ip.rules, { extra: true, cls: 'small' });
    }));
    h += section('자료 출처 상태', safe(function () {
      var s = arr(ip.sources).filter(isObj);
      if (!s.length) return null;
      return '<ul class="src">' + s.map(function (x) {
        return '<li><span class="sn">' + (x.ok ? '● ' : '○ ') + esc(x.name || '–') + '</span><span class="ss">' + (x.ok ? '정상' : badge('문제', 'warn')) +
          ' <span class="muted small">' + (has(x.last) ? '마지막 ' + esc(x.last) : '받은 기록 없음') + '</span></span>' +
          (has(x.note) ? '<span class="muted small sn2">' + esc(x.note) + '</span>' : '') + '</li>';
      }).join('') + '</ul>';
    }));
    h += section('계산 방법', safe(function () {
      var m = arr(ip.methods).filter(isObj);
      if (!m.length) return null;
      return m.map(function (x) { return details('m-' + esc(x.name || ''), esc(x.name || '방법'), '<p>' + esc(x.text || '') + '</p>'); }).join('');
    }));
    h += section('한계', safe(function () {
      var l = arr(ip.limits).filter(has);
      if (!l.length) return null;
      return '<ul class="plain">' + l.map(function (x) { return '<li>' + esc(x) + '</li>'; }).join('') + '</ul>';
    }));
    h += footer(meta);
    return h;
  }

  /* ---------------- 라우터 ---------------- */
  var tabs = document.querySelectorAll('.tabs a');
  var renderSeq = 0;
  async function route() {
    var my = ++renderSeq;
    var hash = location.hash.replace(/^#\/?/, '');
    var parts = hash.split('/').filter(Boolean).map(function (p) { try { return decodeURIComponent(p); } catch (e) { return p; } });
    var name = parts[0] || 'home';
    seen = {};
    charts = {};
    tickerCtx = null;
    var html;
    var tab = name;
    try {
      if (name === 't' && parts[1]) {
        if (state.sym !== parts[1]) { state.sym = parts[1]; state.frame = 'q'; state.prange = 'all'; }
        html = await viewTicker(parts[1].toUpperCase().replace(/[^A-Z0-9.\-]/g, ''));
        tab = 'home';
      } else if (name === 'econ') html = await viewEcon(parts[1]);
      else if (name === 'market') html = await viewMarket();
      else if (name === 'info') html = await viewInfo();
      else { html = await viewHome(); tab = 'home'; }
    } catch (e) {
      if (window.console && console.warn) console.warn(e);
      html = na('화면을 그리지 못했습니다') + footer(null);
    }
    if (my !== renderSeq) return;
    app.innerHTML = html;
    tabs.forEach(function (a) {
      if (a.dataset.tab === tab) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current');
    });
    document.getElementById('netnote').hidden = !offline;
    var titles = { home: '홈', econ: '경제', market: '지표', info: '정보' };
    document.title = (name === 't' && parts[1] ? parts[1].toUpperCase() : (titles[tab] || '홈')) + ' · 격자 변곡점';
  }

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
    if (act === 'frame') {
      if (state.frame === v) return;
      state.frame = v;
      b.parentNode.querySelectorAll('button').forEach(function (x) { x.setAttribute('aria-pressed', String(x.dataset.v === v)); });
      rerenderFrame();
    } else if (act === 'prange') {
      state.prange = v;
      b.parentNode.querySelectorAll('button').forEach(function (x) { x.setAttribute('aria-pressed', String(x.dataset.v === v)); });
      var pc = document.getElementById('pchart');
      if (pc && tickerCtx) pc.innerHTML = priceChart(tickerCtx.t, v) || na();
    } else if (act === 'eitem') {
      var k = b.dataset.k;
      var box = document.getElementById('ic-' + k);
      if (!box) return;
      var open = box.hidden;
      box.hidden = !open;
      b.setAttribute('aria-expanded', String(open));
      if (open) box.innerHTML = econChart(k);
    } else if (act === 'erange') {
      state.eopen[b.dataset.k] = v;
      var bx = document.getElementById('ic-' + b.dataset.k);
      if (bx) bx.innerHTML = econChart(b.dataset.k);
    } else if (act === 'preset') {
      lsSet(LS_PRESET, v);
      b.parentNode.querySelectorAll('button').forEach(function (x) { x.setAttribute('aria-pressed', String(x.dataset.v === v)); });
      toast('가정을 바꿨습니다');
    } else if (act === 'copy') {
      var info = await load('info');
      var txt = get(info, 'assumption_check.summary_text');
      if (!has(txt)) { toast('요약문 자료 없음'); return; }
      toast((await copyText(String(txt))) ? '요약문을 복사했습니다' : '복사하지 못했습니다');
    }
  });

  function onPtr(ev) {
    var svg = ev.target.closest && ev.target.closest('svg[data-cid]');
    if (!svg) return;
    var c = charts[svg.dataset.cid];
    if (!c || !c.pts.length) return;
    var r = svg.getBoundingClientRect();
    var vb = svg.viewBox.baseVal;
    var x = (ev.clientX - r.left) / r.width * vb.width;
    var best = 0, bd = Infinity;
    for (var i = 0; i < c.pts.length; i++) {
      var d = Math.abs(c.pts[i].x - x);
      if (d < bd) { bd = d; best = i; }
    }
    var p = c.pts[best];
    var xh = svg.querySelector('.xh'), dot = svg.querySelector('.xhd');
    if (xh) { xh.setAttribute('x1', p.x); xh.setAttribute('x2', p.x); xh.setAttribute('visibility', 'visible'); }
    if (dot) { dot.setAttribute('cx', p.x); dot.setAttribute('cy', p.y); dot.setAttribute('visibility', 'visible'); }
    var ro = document.getElementById('ro-' + svg.dataset.cid);
    if (ro) ro.innerHTML = p.label;
  }
  app.addEventListener('pointermove', onPtr);
  app.addEventListener('pointerdown', onPtr);

  document.getElementById('refresh').addEventListener('click', function () {
    store = {};
    offline = false;
    route().then(function () { toast('새로 고쳤습니다'); });
  });
  window.addEventListener('hashchange', function () { route().then(function () { window.scrollTo(0, 0); }); });
  window.addEventListener('online', function () { document.getElementById('netnote').hidden = true; });
  window.addEventListener('offline', function () { document.getElementById('netnote').hidden = false; });

  route();

  if ('serviceWorker' in navigator && location.protocol !== 'file:') {
    window.addEventListener('load', function () {
      navigator.serviceWorker.register('sw.js').catch(function () { /* 무시 */ });
    });
  }
})();
