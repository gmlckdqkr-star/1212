'use strict';
const assert=require('node:assert/strict'),sim=require('../site/compound-sim'),data=require('../site/data/growth.json');
let checks=0;function ok(v,msg){checks++;assert.ok(v,msg)}function close(a,b,t=1e-9){ok(Math.abs(a-b)<=t*Math.max(1,Math.abs(b)),a+' != '+b)}
const opt={principal:7e7,cost:.25,inflation:2,tax:true};
close(sim.cash(100,2,.5,{tax:false,cost:.25}),200);
close(sim.cash(1e7,2,.4,{tax:true,cost:0}),2e7-.22*3.5e6);
for(const v of [.2,1,2,100])for(const b of [0,.2,2])for(const p of [1e4,1e7,7e7,1e12])for(const tax of [true,false]){
 const o={...opt,tax};close(sim.required(sim.cash(p,v,b,o),v,b,o),p);
}
function reference(t,mo,key,method) {
 // Independent brute-force month-by-month reference. Raw inputs and state computed independently;
 // no production path, block, pool, cash, quantile or summarize functions used.
 const m=t.monthly,mi=s=>+s.slice(0,4)*12 + +s.slice(5,7)-1,cut=Math.max(0,mi(m.listed)-mi(m.start));
 let hist=[[],[]];
 for(let i=0;i<m.tr.length-2;i++){
   if(i===cut-1)continue;
   const g=m.tr[i+1]/m.tr[i],px=m.px[i+1]/m.px[i],fee=i<cut?Math.exp(Math.log(1-(t.ticker==='QQQ'?.002:.000945))/12):1;
   const d=Math.max(0,g-px),z=[g*fee,(g-.154*d)*fee,.846*d*fee];
   hist[i<cut?0:1].push(z);
 }
 hist=key==='actual'?[hist[1]]:key==='recon'?[hist[0]]:hist;
 let starts=[],groups=[[],[],[]],B=method.b,reg=method.id==='reg',stress=method.id==='stress';
 const state=(a,i)=>{if(i<12)return -1;let p=1;for(let j=i-12;j<i;j++)p*=a[j][0];return p<.9?0:p<1.1?1:2;};
 for(const a of hist)for(let i=reg?12:0;i+B<=a.length;i++){
   let g=1;for(let j=i;j<i+B;j++)g*=a[j][0];
   const s=state(a,i),z={a,i,g,s};starts.push(z);if(reg)groups[s].push(z);
 }
 if(!starts.length)return null;
 // No ties in selected historical windows except rounding; stable chronological tie-break.
 const worst=[...starts].sort((a,b)=>a.g-b.g).slice(0,Math.ceil(starts.length*.1));
 let h=2166136261;for(const ch of t.ticker+'|'+mo+'|'+key+'|'+method.id)h=Math.imul(h^ch.charCodeAt(0),16777619);
 function random(){h=(h+0x6D2B79F5)>>>0;let x=Math.imul(h^(h>>>15),1|h);x=(x+Math.imul(x^(x>>>7),61|x))^x;return ((x^(x>>>14))>>>0)/4294967296;}
 const pick=a=>a[Math.floor(random()*a.length)],vals=[];
 for(let k=0;k<20000;k++){
   let cash=opt.principal*(1-opt.cost/100),basis=opt.principal,left=mo,s=reg?pick(starts).s:-1,first=true;
   while(left){
     const z=pick(stress&&first?worst:reg&&groups[s]?.length?groups[s]:starts),len=Math.min(left,B);
     for(let i=z.i;i<z.i+len;i++){basis+=cash*z.a[i][2];cash*=z.a[i][1];}
     s=state(z.a,z.i+len);left-=len;first=false;
   }
   const sale=cash*(1-opt.cost/100),final=sale-.22*Math.max(0,sale-basis-2500000);
   vals.push((Math.pow(final/opt.principal,12/mo)/1.02-1)*100);
 }
 vals.sort((a,b)=>a-b);
 return [.1,.25,.5].map(p=>vals[Math.floor((vals.length-1)*p)]);
}
for(const t of data.tickers){
 const po=sim.pools(t),m=t.monthly;
 ok(po.actual[0].length+po.recon[0].length===m.tr.length-3,'bridge and final month excluded');
 const tamper=structuredClone(t);tamper.monthly.tr[tamper.monthly.tr.length-1]*=100;assert.deepEqual(sim.pools(tamper),po);checks++;
 const bad=structuredClone(t);bad.monthly.px.pop();ok(sim.pools(bad)===null,'mismatch');
 const no=structuredClone(t);no.monthly.tr[10]=0;ok(sim.pools(no)===null,'nonpositive');
 for(const mo of [60,120,240]){
   const w=sim.simulate(t,mo,opt);ok(w.runs===20000);ok(w.chosen.result.p25===Math.min(...w.sets.actual.rows.filter(x=>x.id!=='stress').map(x=>x.result.p25)));
   const row={ticker:t.ticker,years:mo/12};
   for(const [key,set] of Object.entries(w.sets)){
     row[key]={};
     for(const [i,r] of set.rows.entries()){
       const ref=reference(t,mo,key,sim.methods[i]);ok(!!r.result===!!ref);
       if(!ref)continue;
       const a=r.result;ok(a.p10<=a.p25&&a.p25<=a.p50);close(a.p10,ref[0],1e-8);close(a.p25,ref[1],1e-8);close(a.p50,ref[2],1e-8);
       row[key][r.id]=[a.p10,a.p25,a.p50].map(x=>+x.toFixed(2));
     }
   }
   console.log(JSON.stringify(row));
 }
 const w=sim.simulate(t,120,opt),u=sim.simulate(t,120,{...opt,inflation:3}),v=sim.simulate(t,120,{...opt,tax:false}),z=sim.simulate(t,120,{...opt,target:2e8});
 close((1+w.chosen.result.p25/100)*1.02,(1+u.chosen.result.p25/100)*1.03);
 ok(v.chosen.result.p25>=w.chosen.result.p25);ok(z.need75>0);assert.deepEqual(w,sim.simulate(t,120,opt));checks++;
 for(const n of [1,13,2400])ok(!!sim.simulate(t,n,opt)?.chosen,'valid horizon '+n);
 for(const n of [0,-1,2401,NaN,1.5])ok(sim.simulate(t,n,opt)===null,'invalid horizon');
 for(const o of [{...opt,principal:0},{...opt,cost:10},{...opt,inflation:NaN},{...opt,target:-1}])ok(sim.simulate(t,12,o)===null,'invalid options');
}
console.log('PASS',checks,'checks');
