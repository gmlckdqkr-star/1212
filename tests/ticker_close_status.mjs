import { readFileSync } from 'node:fs';

// Run with node tests/ticker_close_status.mjs.
const SAMPLE = {ticker:'XLE', name:'에너지', asof:'2026-12-18', price:60.1, close_check:{status:'stale',primary_date:'2026-12-18',secondary_date:'2026-12-15',fetch_status:'skipped'}};
const ROW = {ticker:'XLE', name:'에너지', price:60.1, check:'좋음'};
async function test(s) {
 const day='2026-12-18', older='2026-12-15';
 const el={addEventListener(){},querySelectorAll(){return[];},classList:{toggle(){}}};
 const doc={getElementById(){return el;},querySelectorAll(){return[];},addEventListener(){}};
 const win={addEventListener(){}}, nav={}, loc={protocol:'file:',search:'',hash:''};
 let active;
 const fakeFetch=async (url)=>({ok:true,headers:{get(key){return key==='X-SW-Fallback' && active.cached ? '1' : null;}},json:async()=>active[url.slice(5,-5)]});
 const variants=[
 ['stale response sample', SAMPLE.close_check, '야후 종가', '다음 계산에서 다시 견줍니다'],
 ['second session unconfirmed', {...SAMPLE.close_check, since:'2026-12-17'}, '종가 미검증', '나스닥 조회 생략'],
 ['match', {status:'matched',primary_date:day,secondary_date:day}, '종가 대조 완료','야후 · 나스닥'],
 ['mismatch', {status:'mismatch',primary_date:day,secondary_date:day}, '종가 불일치','야후 가격 표시'],
 ['failed',{status:'stale',primary_date:day,secondary_date:older,fetch_status:'failed',since:day},'야후 종가','다음 계산에서 다시 견줍니다'],
 ['failed for days',{status:'stale',primary_date:day,secondary_date:older,fetch_status:'failed',since:older},'종가 미검증','나스닥 조회 실패'],
 ['standby match',{status:'matched',primary_date:day,secondary_date:day,provider:'stockanalysis'},'종가 대조 완료','야후 · StockAnalysis'],
 ['missing',null,'종가 미검증','대조 결과 없음'],
 ['wrong primary',{status:'matched',primary_date:older,secondary_date:older},'종가 미검증','대조 결과 없음'],
 ['wrong secondary',{status:'matched',primary_date:day,secondary_date:older},'종가 미검증','대조 결과 없음'],
 ['different snapshot',{status:'matched',primary_date:day,secondary_date:day},'종가 미검증','최신 자료와 기준일이 다름', '2026-12-21'],
 ['missing metadata',{status:'matched',primary_date:day,secondary_date:day},'종가 미검증','최신 자료 기준일 확인 불가',null],
 ['invalid metadata date',{status:'matched',primary_date:day,secondary_date:day},'종가 미검증','최신 자료 기준일 확인 불가','unknown'],
 ['failed publication keeps the checked close of the same day',{status:'matched',primary_date:day,secondary_date:day},'종가 대조 완료','야후 · 나스닥',day,false,false,false],
 ['cached snapshot',{status:'matched',primary_date:day,secondary_date:day},'저장된 종가','인터넷 연결 없이',day,false,false,true,true],
 ['missing detail',null,'종가 미검증','표시 가격 기준일 없음',day,true],
 ['backup match',{status:'matched',primary_date:day,secondary_date:day,provider:'alpaca_sip'},'종가 대조 완료','야후 · Alpaca'],
 ['keyless backup match',{status:'matched',primary_date:day,secondary_date:day,provider:'cnbc',agree:['cnbc','tradingview']},'종가 대조 완료','야후 · CNBC'],
 ['chart host match',{status:'matched',primary_date:day,secondary_date:day,provider:'nasdaq_chart'},'종가 대조 완료','야후 · 나스닥 차트'],
 ['unknown backup match',{status:'matched',primary_date:day,secondary_date:day,provider:'other'},'종가 대조 완료','야후 · 보조 출처'],
 ['no price',{status:'matched',primary_date:day,secondary_date:day},'종가 미검증','표시할 종가 없음',day,false,true]
 ];
 const code=s.replace(/\n  boot\(\);\n\n  if \('serviceWorker'/,'\n  return viewTicker;\n\n  if (\'serviceWorker\'').replace(/\}\)\(\);\s*$/,'})();');
 const make=new Function('document','window','navigator','location','fetch','return '+code.replace(/^\/\*[^]*?\*\/\s*/,''));
 let errors=[];
 for(const [name,check,label,reason,metaDay,noDetail,noPrice,metaOk,cached] of variants){
  active={t_XLE:noDetail?null:{...SAMPLE,close_check:check,price:noPrice?null:SAMPLE.price},meta:metaDay===null?null:{asof:metaDay||day,ok:metaOk},cached,tickers:{tickers:[ROW]}};
  const render=make(doc,win,nav,loc,fakeFetch);
  const html=await render('XLE');
  const header=html.split('</header>')[0];
  if(!header.includes(label)||!header.includes(reason)||!header.includes('과거 확률 검증')||header.indexOf(label)<header.indexOf('class="tprice"')||header.indexOf(label)>header.indexOf('aria-label="과거 확률 검증'))errors.push(name);
  if(label!=='종가 대조 완료'&&header.includes('종가 대조 완료'))errors.push(name+': false positive');
 }
 if(errors.length)throw Error(errors.join(', '));return variants.length;
}
const count = await test(readFileSync(new URL('../site/app.js', import.meta.url), 'utf8'));
console.log(`${count} ticker detail close-status cases passed`);
