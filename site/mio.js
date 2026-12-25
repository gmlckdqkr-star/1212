/* 미오 신호: Hee의 시그니처 고양이가 화면의 상태를 몸으로 보여 준다. 앱마다 뜻이 같다.
     nap  잔다            = 지금 볼 것이 없다
     up   일어나 앉는다    = 볼 것이 있다
     rest 눈 뜨고 엎드린다 = 이미 본 그대로이거나, 결과를 기다리는 중
     care 하악 하고 털을 세운 채 있다 = 조심하거나 손볼 것이 있다
     wash 딴청(세수)       = 판단할 자료가 없다
     hide 눈을 감고 발로 가린다 = 안 볼게요(비밀 번호·코드 넣는 동안)
   그림: 블렌더로 만든 미오(game-MOON focus-civ/tools/mio3d)를 폰에 맞게 줄인 것. 좌우로 뒤집지 않는다(흰 고리는 미오의 왼쪽 눈에만).
   필요한 묶음만 받고, 못 받으면 자리를 비워 둔다. 앱과 따로 돌아서 여기서 문제가 나도 앱은 그대로다. */
(function (g) {
  'use strict';
  var M = {nap:{px:2.6,w:274,h:146,col:3,x:-54.88,y:-48.8},lie:{px:2.0,w:216,h:255,col:7,x:-54.56,y:-120.24},wake:{px:2.0,w:233,h:255,col:6,x:-60.31,y:-120.24},mad:{px:2.0,w:227,h:228,col:6,x:-59.25,y:-106.72},wash:{px:2.0,w:171,h:248,col:8,x:-31.06,y:-120.08},sit:{px:2.6,tail:[104,181,17.56,-66.52,9],head:[165,149,-31.75,-121.14,6,549],body:[134,254,-26.19,-94.64,1002]}};
  var FPS = 12, WASH = 56, BOX = { x: -61, y: -123, w: 121, h: 130 }, REST = [2, 4, 6, 8, 10], imgs = {};
  var slow = g.matchMedia ? g.matchMedia('(prefers-reduced-motion: reduce)') : { matches: false };
  function load(base, k) {
    var u = base + k + '.webp';
    if (!imgs[u]) imgs[u] = new Promise(function (ok) {
      var i = new Image();
      i.decoding = 'async';
      i.onload = function () { (i.decode ? i.decode().catch(function () {}) : Promise.resolve()).then(function () { ok(i); }); };
      i.onerror = function () { delete imgs[u]; ok(null); };
      i.src = u;
    });
    return imgs[u];
  }
  /* 한 자세에서 다른 자세로 가는 길: [묶음, 처음, 끝, 초당 장수] */
  var LIE = ['lie', 0, 24, 13], RISE = ['lie', 24, 0, 16], WAKE = ['wake', 0, 28, 12], GLARE = ['mad', 0, 5, 9], CALM = ['mad', 13, 0, 14];
  var HISS = [['mad', 5, 13, 11], ['mad', 14, 17, 14], ['mad', 14, 17, 14], ['mad', 14, 17, 14]];
  var DOWN = ['lie', 0, 15, 12], SIT = ['lie', 15, 0, 14], DOZE = ['lie', 15, 24, 10], PEEK = ['lie', 24, 15, 10], SLOW = [16, 17, 18, 18, 18, 17, 16];
  function road(a, b, quiet) {
    var hiss = quiet ? [HISS[0]] : HISS;
    if (a === b) return [];
    if (a === 'hide') return [['wash', 5, 0, 15]].concat(road('up', b, quiet));
    if (b === 'hide') return road(a, 'up', quiet).concat([['wash', 0, 5, 15]]);
    if (b === 'rest') return a === 'nap' ? [PEEK] : a === 'care' ? [CALM, PEEK] : [DOWN];
    if (b === 'nap') return a === 'care' ? [CALM] : a === 'rest' ? [DOZE] : [LIE];
    if (b === 'care') return (a === 'nap' ? [] : a === 'rest' ? [DOZE] : [LIE]).concat([GLARE], hiss);
    if (a === 'rest') return [SIT];
    return a === 'nap' ? [b === 'up' ? WAKE : RISE] : a === 'care' ? [CALM, RISE] : [];      /* up과 wash는 둘 다 앉은 자세 */
  }
  function need(pose, clips) {
    var k = { nap: ['nap'], rest: ['lie'], up: ['sit'], care: ['mad'], wash: ['sit', 'wash'], hide: ['wash'] }[pose].slice();
    clips.forEach(function (c) { if (k.indexOf(c[0]) < 0) k.push(c[0]); });
    return k;
  }
  /* box: 미오가 설 칸(빈 요소). opt: base 그림 폴더, state 처음 자세, from 그 자세로 오기 전 자세(없으면 바로), look 볼 쪽(-1 왼쪽 ~ 1 오른쪽), paused 참이면 잠깐 쉰다 */
  function Mio(box, opt) {
    opt = opt || {};
    var base = opt.base || 'mio/', cv = document.createElement('canvas'), ctx = cv.getContext('2d'), im = {};
    var pose = opt.from || opt.state || 'nap', want = pose, clips = [], ci = 0, cf = 0, ready = false, dead = false, vis = true, timer = 0, seq = 0;
    var t = 0, tail = 12, dir = 1, rest = 12, look0 = near(6 + (opt.look == null ? -0.8 : opt.look) * 5), hx = look0, lookTo = look0, hold = 30, glance = 40, blink = 40, pat = 0, washT = 0;
    cv.setAttribute('aria-hidden', 'true');
    box.appendChild(cv);
    function near(x) { return REST.reduce(function (a, b) { return Math.abs(b - x) < Math.abs(a - x) ? b : a; }); }
    function rnd(a, b) { return Math.round((a + Math.random() * (b - a)) * FPS); }
    function cel(k, i) {
      var m = M[k], u = 1 / m.px;
      if (im[k]) ctx.drawImage(im[k], i % m.col * m.w, (i / m.col | 0) * m.h, m.w, m.h, m.x, m.y, m.w * u, m.h * u);
    }
    /* 세수 한 차례: 발을 들고(0~5) 여러 번 닦고(6~16) 내린다(17~22) */
    function lick(n) { var i = WASH - n; return i < 6 ? i : i < WASH - 6 ? 6 + (i - 6) % 11 : 22 - (n - 1); }
    function sit() {
      var m = M.sit, a = im.sit, eye = pat > 0 ? 2 : blink === 2 || blink === 0 ? 1 : blink === 1 ? 2 : 0, r = REST.indexOf(hx), i = eye && r >= 0 ? 8 + eye * 5 + r : hx, u = 1 / m.px;
      if (!a) return;
      var p = m.tail, h = m.head, b = m.body;
      ctx.drawImage(a, tail % p[4] * (p[0] + 2), (tail / p[4] | 0) * (p[1] + 2), p[0], p[1], p[2], p[3], p[0] * u, p[1] * u);
      ctx.drawImage(a, b[4], 0, b[0], b[1], b[2], b[3], b[0] * u, b[1] * u);
      ctx.drawImage(a, i % h[4] * (h[0] + 2), h[5] + (i / h[4] | 0) * (h[1] + 2), h[0], h[1], h[2], h[3], h[0] * u, h[1] * u);
    }
    function paint() {
      var d = Math.min(3, g.devicePixelRatio || 1), w = Math.round(box.clientWidth * d), h = Math.round(box.clientHeight * d);
      if (!w || !h) return;
      if (cv.width !== w || cv.height !== h) { cv.width = w; cv.height = h; }
      var s = Math.min(w / BOX.w, h / BOX.h), c = clips[ci], wide = c ? c[0] !== 'wake' || cf < 18 : pose === 'nap' || pose === 'rest' || pose === 'care';
      ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.clearRect(0, 0, w, h);
      ctx.imageSmoothingEnabled = true; ctx.imageSmoothingQuality = 'high';
      ctx.setTransform(s, 0, 0, s, w - (BOX.x + BOX.w) * s, h - (BOX.y + BOX.h) * s);
      ctx.fillStyle = 'rgba(10,14,24,.26)'; ctx.beginPath(); ctx.ellipse(0, 1, wide ? 46 : 28, 3.6, 0, 0, 7); ctx.fill();
      if (c) cel(c[0], c[1] + (c[2] > c[1] ? cf : -cf));
      else if (pose === 'nap') cel('nap', Math.round((1 - Math.cos(t / FPS * 1.25)) / 2 * 8));
      else if (pose === 'rest') cel('lie', blink < 7 && blink >= 0 ? SLOW[6 - blink] : 15);
      else if (pose === 'care') cel('mad', t % 56 > 47 ? 14 + t % 4 : 13);
      else if (pose === 'hide') cel('wash', 5 + (t % 50 > 38 ? 1 : 0));
      else if (pose === 'wash' && slow.matches) cel('wash', 9);
      else if (pose === 'wash' && washT > 0) cel('wash', lick(washT));
      else sit();
    }
    function step() {
      timer = 0;
      if (dead || !ready || !vis || document.hidden) return;
      if (!box.isConnected) { dead = true; return; }
      if (opt.paused && opt.paused()) { timer = setTimeout(step, 500); return; }
      t++;
      var c = clips[ci], fps = FPS;
      if (c) {
        fps = c[3];
        if (cf < Math.abs(c[2] - c[1])) cf++;
        else { ci++; cf = 0; if (ci >= clips.length) { clips = []; ci = 0; pose = want; t = 0; tail = 22; dir = -1; rest = 6; hx = 6; lookTo = look0; hold = rnd(2, 4); washT = pose === 'wash' ? WASH : 0; blink = 40; } else fps = clips[ci][3]; }
      } else if (pose === 'rest') { if (--blink < 0) blink = rnd(3.5, 7); }
      else if (pose === 'up' || pose === 'wash') {
        if (washT > 0) { washT--; if (!washT) { hold = 0; glance = rnd(0.8, 1.4); tail = 22; dir = -1; } }
        else {
          if (rest > 0) rest--; else { tail += dir; if (tail <= 0 || tail >= 24) { dir = -dir; rest = rnd(0.5, 3); } }
          if (hold > 0) hold--; else if (--glance <= 0) { lookTo = lookTo === look0 ? near(6 + (Math.random() * 6 - 3)) : look0; glance = lookTo === look0 ? rnd(4, 8) : rnd(1, 2.2); }
          if (hx !== lookTo && !pat) hx += Math.sign(lookTo - hx);
          if (pat > 0) pat--; else if (--blink < 0 || blink < 3 && hx !== lookTo) blink = blink < 0 ? rnd(2.5, 6) : 3;
          if (pose === 'wash' && glance <= 1 && !pat) { if (hx === 6) washT = WASH; else { lookTo = 6; glance = 3; } }
        }
      }
      paint();
      timer = setTimeout(function () { g.requestAnimationFrame(step); }, 1000 / fps - 4);
    }
    function go() { if (ready && !timer && !dead && vis && !document.hidden) { if (slow.matches) { clips = []; pose = want; hx = look0; paint(); } else timer = setTimeout(step, 0); } }
    function play(list, then) {
      var my = ++seq, ks = need(then, list);
      want = then;
      return Promise.all(ks.map(function (k) { return im[k] || load(base, k).then(function (i) { im[k] = i; return i; }); })).then(function (r) {
        if (my !== seq || dead) return;
        if (r.some(function (i) { return !i; })) list = [];      /* 하나라도 못 받으면 움직임 없이 도착 자세만 */
        clips = list; ci = 0; cf = 0;
        if (!list.length) { pose = then; washT = then === 'wash' ? WASH - 6 : 0; }
        ready = true; box.classList.add('on'); paint(); go();
      });
    }
    this.set = function (s, o) { o = o || {}; if (o.look != null) look0 = lookTo = near(6 + o.look * 5); if (s === want && !o.again) return; play(o.now || slow.matches ? [] : road(clips.length ? want : pose, s, o.quiet), s); };
    /* 건드리면: 자다가 노려보고 다시 잔다 · 앉아서는 눈을 감는다 · 조심 중이면 한 번 더 하악 */
    this.poke = function () {
      if (!ready || clips.length || slow.matches) return;
      if (pose === 'nap') play([GLARE, ['mad', 5, 5, 1], ['mad', 5, 5, 1], ['mad', 5, 0, 9]], 'nap');
      else if (pose === 'rest') blink = 7;
      else if (pose === 'care') play(HISS.slice(1).concat(HISS.slice(1)), 'care');
      else { hx = lookTo = near(hx); pat = rnd(1.3, 1.6); washT = 0; hold = pat + 10; }
    };
    /* 앉아 있을 때 잠깐 그쪽을 본다(-1 왼쪽 ~ 1 오른쪽) */
    this.see = function (x) { if (!clips.length && !pat && !washT) { lookTo = near(6 + Math.max(-1, Math.min(1, x)) * 5); hold = rnd(2, 3); glance = 1; } };
    this.stop = function () { dead = true; clearTimeout(timer); if (io) io.disconnect(); };
    this.pose = function () { return want; };
    var io = 'IntersectionObserver' in g ? new IntersectionObserver(function (e) { vis = e[e.length - 1].isIntersecting; go(); }) : null;
    if (io) io.observe(box);
    document.addEventListener('visibilitychange', go);
    box.addEventListener('click', this.poke);
    var end = opt.state || 'nap';
    play(opt.from && opt.from !== end && !slow.matches ? road(opt.from, end, opt.quiet) : [], end);
  }
  g.Mio = Mio;
})(window);
