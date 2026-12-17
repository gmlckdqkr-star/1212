/* Historical-bootstrap engine. No DOM, network or implicit clock. */
(function (root, factory) {
  var api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.CompoundSim = api;
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';
  var RUNS = 20000, MAX_MONTHS = 2400, DIV = 0.154, CG = 0.22, DED = 2500000;
  var METHODS = [{id:'b12',label:'12개월',b:12},{id:'b36',label:'36개월',b:36},{id:'b60',label:'60개월',b:60},
    {id:'reg',label:'국면별 24개월',b:24},{id:'stress',label:'위기 시작 36개월',b:36}];
  function month(s) {
    if (!/^\d{4}-(0[1-9]|1[0-2])/.test(String(s))) return NaN;
    return +s.slice(0,4)*12 + +s.slice(5,7)-1;
  }
  function rng(seed) {
    return function () {
      seed=(seed+0x6D2B79F5)>>>0;
      var x=Math.imul(seed^(seed>>>15),1|seed);
      x=(x+Math.imul(x^(x>>>7),61|x))^x;
      return ((x^(x>>>14))>>>0)/4294967296;
    };
  }
  function seedFor(s) { var h=2166136261; for(var i=0;i<s.length;i++) h=Math.imul(h^s.charCodeAt(i),16777619);return h>>>0; }
  function pools(t) {
    var m=t && t.monthly, a=m&&m.tr, p=m&&m.px;
    if (!m || !Array.isArray(a) || !Array.isArray(p) || a.length!==p.length ||
        !a.every(function(v){return Number.isFinite(v)&&v>0;}) || !p.every(function(v){return Number.isFinite(v)&&v>0;})) return null;
    var first=month(m.start), end=month(m.end), listed=month(m.listed);
    if (!Number.isFinite(listed)||!Number.isFinite(first)||!Number.isFinite(end)||end-first+1!==a.length||listed>end) return null;
    var cut=Math.max(0,listed-first), r=[], actual=[], recon=[];
    var expense=t.ticker==='QQQ'?0.002:t.ticker==='SPY'?0.000945:null;
    if (expense===null) return null;
    // Always exclude as-of calendar month: no treating a partial month as a whole month.
    for(var i=0;i<a.length-2;i++) {
      var tr=a[i+1]/a[i], px=p[i+1]/p[i], fee=i<cut?Math.pow(1-expense,1/12):1;
      if (!Number.isFinite(tr)||!Number.isFinite(px)||tr<=0||px<=0) return null;
      // TR-PX is an approximation to reinvested distributions; ignore tiny negative rounding noise.
      var d=Math.max(0,tr-px)*fee;
      var v={gross:tr*fee,net:tr*fee-DIV*d,div:d*(1-DIV)};
      if (!Number.isFinite(v.net)||!Number.isFinite(v.div)||v.net<=0) return null;
      // Listing bridge crosses index and ETF; exclude from every sampling pool.
      if(i===cut-1) continue;
      r.push(v); if(i>=cut) actual.push(v); else recon.push(v);
    }
    // Segments remain separate so no block joins the listing bridge.
    return {actual:[actual],recon:[recon],mix:[recon,actual],end:m.end,listed:m.listed,start:m.start};
  }
  function blocks(segments,b,len,reg) {
    var all=[], groups=[[],[],[]];
    segments.forEach(function(a){
      var logs=[0]; for(var i=0;i<a.length;i++) logs.push(logs[i]+Math.log(a[i].gross));
      function state(k){if(k<12)return -1;var x=logs[k]-logs[k-12];return x<Math.log(.9)?0:x<Math.log(1.1)?1:2;}
      for(var i=reg?12:0;i+b<=a.length;i++){
        var gross=1, net=1, basis=0;
        for(var j=i;j<i+len;j++){basis+=net*a[j].div;net*=a[j].net;gross*=a[j].gross;}
        var z={gross:gross,net:net,basis:basis,s:state(i),next:state(i+len),full:logs[i+b]-logs[i]};
        all.push(z);if(reg)groups[z.s].push(z);
      }
    });
    return {all:all,groups:groups};
  }
  function paths(segments,mo,m,seed,runs) {
    var b=m.b, reg=m.id==='reg', stress=m.id==='stress', tail=mo%b;
    var full=blocks(segments,b,b,reg), part=tail?blocks(segments,b,tail,reg):full;
    if(!full.all.length||!part.all.length)return null;
    var worst=function(x){return x.all.slice().sort(function(a,b){return a.full-b.full;}).slice(0,Math.max(1,Math.ceil(x.all.length*.1)));};
    var wf=stress?worst(full):null, wp=stress?worst(part):null, random=rng(seed);
    function pick(a){return a[Math.floor(random()*a.length)];}
    var out=new Float64Array(runs*3);
    for(var k=0;k<runs;k++){
      var g=1,v=1,base=0,left=mo,s=reg?pick(full.all).s:-1,first=true;
      while(left>0){
        var last=left<b,p=last?part:full,list=stress&&first?(last?wp:wf):reg&&p.groups[s]&&p.groups[s].length?p.groups[s]:p.all;
        var z=pick(list);base+=v*z.basis;v*=z.net;g*=z.gross;s=z.next;left-=Math.min(b,left);first=false;
      }
      if(!Number.isFinite(g)||!Number.isFinite(v)||!Number.isFinite(base)||g<=0||v<=0)return null;
      out[k*3]=g;out[k*3+1]=v;out[k*3+2]=base;
    }
    return out;
  }
  // p includes acquisition cost. Reinvested after-tax distributions add to acquisition basis.
  function cash(p,v,b,opt){
    if(!opt.tax)return p*v;
    var c=opt.cost/100,sell=p*(1-c)*(1-c)*v,basis=p+p*(1-c)*b;
    return sell-CG*Math.max(0,sell-basis-DED);
  }
  function required(f,v,b,opt){
    if(!opt.tax)return f/v;
    var c=opt.cost/100,a=(1-c)*(1-c)*v,k=1+(1-c)*b,d=a-k;
    var p=f/a;
    return d*p<=DED?p:(f-CG*DED)/(a-CG*d);
  }
  function summarize(a,mo,opt) {
    var n=a.length/3,real=[],nom=[],need=[],yrs=mo/12,inf=1+opt.inflation/100;
    for(var i=0;i<n;i++){
      var v=a[3*i+(opt.tax?1:0)],b=a[3*i+2],f=cash(opt.principal,v,b,opt);
      nom.push(f);real.push(f/Math.pow(inf,yrs));
      if(opt.target)need.push(required(opt.target,v,b,opt));
    }
    nom.sort(function(a,b){return a-b;});real.sort(function(a,b){return a-b;});need.sort(function(a,b){return a-b;});
    function q(a,p){return a[Math.floor((a.length-1)*p)];}
    function ann(x){return 100*(Math.pow(x/opt.principal,1/yrs)-1);}
    return {p10:ann(q(real,.1)),p25:ann(q(real,.25)),p50:ann(q(real,.5)),nom25:ann(q(nom,.25)),cash25:q(nom,.25),realCash25:q(real,.25),
      // Exact reverse quantile (75% of paths require no more than this principal).
      need75:need.length?need[Math.ceil((need.length-1)*.75)]:null,loss:real.filter(function(x){return x<opt.principal;}).length/n*100};
  }
  function simulate(t,mo,opt) {
    if(!Number.isInteger(mo)||mo<1||mo>MAX_MONTHS||!opt||!Number.isFinite(opt.principal)||opt.principal<=0||
       !Number.isFinite(opt.inflation)||opt.inflation<0||opt.inflation>20||!Number.isFinite(opt.cost)||opt.cost<0||opt.cost>=10||
       (opt.target!=null&&(!Number.isFinite(opt.target)||opt.target<=0)))return null;
    var p=pools(t);if(!p)return null;
    var sets={};
    (opt.headline?['actual']:['actual','recon','mix']).forEach(function(key){   // headline: 화면 큰 숫자에 쓰는 실제 상장 자료만(같은 씨앗이라 값은 같다)
      var seg=p[key],months=seg.reduce(function(s,a){return s+a.length;},0);
      var rows=METHODS.map(function(m){
        var a=paths(seg,mo,m,seedFor(t.ticker+'|'+mo+'|'+key+'|'+m.id),RUNS);
        return {id:m.id,label:m.label,result:a?summarize(a,mo,opt):null};
      });
      sets[key]={months:months,rows:rows};
    });
    var normal=sets.actual.rows.filter(function(x){return x.id!=='stress'&&x.result;});
    var chosen=normal.reduce(function(a,b){return !a||b.result.p25<a.result.p25?b:a;},null);
    return {sets:sets,chosen:chosen,months:mo,runs:RUNS,principal:opt.principal,
      need75:opt.target&&normal.length?Math.max.apply(null,normal.map(function(x){return x.result.need75;})):null};
  }
  return {simulate:simulate,pools:pools,paths:paths,blocks:blocks,seedFor:seedFor,cash:cash,required:required,summarize:summarize,methods:METHODS,runs:RUNS,maxMonths:MAX_MONTHS};
});
