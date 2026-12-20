const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const http = require('node:http');
const path = require('node:path');

const root = path.resolve(__dirname, '../../site');
const day = '2026-12-18';
let mode = 'missing', requests = 0, responses = 0, release;
const server = http.createServer((req,res) => {
 const p = new URL(req.url,'http://localhost').pathname;
 const send = (status, type, data) => { res.writeHead(status, {'Content-Type':type,'Cache-Control':'no-store'}); res.end(data); };
 const json = (obj,status=200) => send(status,'application/json',JSON.stringify(obj));
 if (p === '/access.json') return json({enabled:false});
 if (p === '/data/meta.json') return json({asof:day,ok:true});
 if (p === '/data/econ.json') {
  requests++;
  res.once('finish',()=>responses++);
  if (mode === 'delayed-bad') {
   release = () => send(200,'application/json','{bogus');
   return;
  }
  if (mode === 'missing') return json(null,503);
  if (mode === 'bad') return send(200,'application/json','{bogus');
  if (mode === 'wrong') return json({asof:day});
  return json({asof:day,groups:[],headline:'economy-'+mode});
 }
 if (p.startsWith('/data/')) return json(null,404);
 const f = path.resolve(root,'.'+(p === '/' ? '/index.html' : p));
 if (!f.startsWith(root+path.sep)||!fs.existsSync(f)||!fs.statSync(f).isFile()) return send(404,'text/plain','');
 const mime={'.js':'text/javascript','.html':'text/html','.css':'text/css','.svg':'image/svg+xml','.png':'image/png','.webmanifest':'application/manifest+json'};
 return send(200,mime[path.extname(f)]||'application/octet-stream',fs.readFileSync(f));
});
(async () => {
 await new Promise(r=>server.listen(0,'127.0.0.1',r));
 const browser = await chromium.launch();
 try {
  const ctx = await browser.newContext({viewport:{width:390,height:840}});
  await ctx.addInitScript(()=>localStorage.setItem('gv_mode','detail'));
  const page = await ctx.newPage(), errors=[];
  page.on('pageerror',error=>errors.push(String(error)));
  await page.goto('http://127.0.0.1:'+server.address().port+'/#/econ');
  await page.waitForFunction(()=>!!navigator.serviceWorker.controller);
  const note=page.locator('#app > [role=status]');
  await note.waitFor();
  const refresh=async (next,toast,noteText) => {
    mode=next;
    console.log('refresh case:',next);
    const count=requests, finished=responses;
    await page.evaluate((expected) => {
      const el=document.getElementById('toast');
      el.dataset.expected=expected;
      window.refreshedToast=null;
      const observer=new MutationObserver(()=>{
        window.refreshedToast=el.textContent;
        if(window.refreshedToast===document.getElementById('toast').dataset.expected) observer.disconnect();
      });
      observer.observe(el,{childList:true,characterData:true,subtree:true});
    },toast);
    await page.locator('#refresh').click();
    if(next==='delayed-bad') {
      const deadline=Date.now()+5000;
      while(!release && Date.now()<deadline) await new Promise(r=>setTimeout(r,10));
      assert.ok(release,'worker requested the held response');
      try { assert.equal(await page.evaluate(()=>window.refreshedToast),null,'prior toast cannot complete this refresh'); }
      finally { release(); release=undefined; }
    }
    try { await page.waitForFunction(s=>window.refreshedToast===s,toast,{timeout:8000}); }
    catch(e) {
      console.error('refresh did not complete as expected',next,{requests,responses,errors,
        state:await page.evaluate(()=>({current:document.getElementById('toast').textContent,observed:window.refreshedToast,hash:location.hash,entry:document.querySelector('#app > [role=status]')?.textContent}))});
      throw e;
    }
    assert.ok(responses>finished,'server finished this refresh response');
    if(noteText) assert.equal(await note.textContent(),noteText);
    else assert.equal(await note.count(),0);
    assert.ok(requests>count);
  };
  await refresh('missing','경제 자료를 불러오지 못했습니다','경제 자료를 불러오지 못했습니다');
  await refresh('first','새로 고쳤습니다');
  for(const next of ['bad','delayed-bad','wrong','missing']) {
   await refresh(next,'이전 경제 자료를 표시합니다','이전 경제 자료를 표시합니다');
   assert.equal(await page.evaluate(async ()=> (await (await caches.match('/data/econ.json')).json()).headline),'economy-first');
  }
  await refresh('new','새로 고쳤습니다');
  assert.equal(await page.evaluate(async ()=> (await (await caches.match('/data/econ.json')).json()).headline),'economy-new');
  assert.deepEqual(errors,[]);
  console.log('Chromium mobile viewport: worker-controlled 503, malformed and wrong-schema 200, last-good data, and recovery passed');
 } finally { await browser.close(); server.close(); }
})().catch(e=>{console.error(e);server.close();process.exitCode=1;});
