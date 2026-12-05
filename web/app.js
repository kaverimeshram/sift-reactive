'use strict';
const BASE='https://sepolia.base.org', LASNA='https://lasna-rpc.rnk.dev/';
const BSCAN='https://sepolia.basescan.org', LSCAN='https://lasna.reactscan.net';
const SEL={marketCount:'0xec979082',supplied:'0xee538a08',freeLiquidity:'0x794c51d7',totalAssets:'0x01e1d114',features:'0xab288b13',states:'0x017a9105',danger:'0x35be8d95',drift:'0x2770dd5d',infer:'0x62a6e745',morphoMarket:'0x5c60e39a'};
const T={Rebalanced:'0xe88da7c696cedc639e186d869baa15857cdb13d78e588459b801b18fe8840e98',Deposit:'0x90890809c654f11d6e72a28fa60149770a0d11ec6c92319d6ceb2bb0a4ea1a15',Withdraw:'0xf279e6a1f5e320cca91135676d9cb6e44ca8a08c0b88342bcdb1144f6511b568',Scored:'0x2f6f6cd22498b9c6065e076fb3a2b5895095d26cc53b7db655082a0a98b9061e',Move:'0x3caf317c9e53ebe5e0ce3b8f6a8b69d66cd49be6a0dc77f843064f8948a3932a'};
const NAMES=['tWETH','tSTETH','tUSR'];
const ORACLE=['push oracle','push oracle','fixed at $1'];
const D0=-4e8, D1=6e8;
const $=(s,r=document)=>r.querySelector(s);
const el=(h)=>{const t=document.createElement('template');t.innerHTML=h.trim();return t.content.firstChild};

let DEP, W, MET, EV;
const S={exit:null,drift:null,head:{b:0,l:0},m:[],sel:2,jsOk:[],fed:{b:new Map(),l:new Map()}};

async function rpc(url,method,params){
  for(let a=0;;a++){
    try{
      const r=await fetch(url,{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({jsonrpc:'2.0',id:1,method,params})});
      const j=await r.json(); if(j.error) throw new Error(j.error.message); return j.result;
    }catch(e){ if(a>=2) throw e; await new Promise(r=>setTimeout(r,300*(a+1))); }
  }
}
const word=(h,i)=>h.slice(2+64*i,2+64*(i+1));
const U=(h,i)=>BigInt('0x'+word(h,i));
const I=(h,i)=>BigInt.asIntN(256,U(h,i));
const enc=(sel,...a)=>sel+a.map(x=>BigInt.asUintN(256,BigInt(x)).toString(16).padStart(64,'0')).join('');
const call=(url,to,data)=>rpc(url,'eth_call',[{to,data},'latest']);
const num=(h)=>parseInt(h,16);
const hex=(n)=>'0x'+n.toString(16);

const f18=(v)=>(Number(BigInt(v)/10n**14n)/1e4).toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2});
const fE8=(v)=>{const n=Number(v)/1e8;return (n>0?'+':'')+n.toFixed(2)};
const fInt=(v)=>Number(v).toLocaleString('en-US');
const sh=(h,a=8,b=6)=>h.slice(0,a)+'…'+h.slice(-b);
const pct=(v)=>(Math.min(D1,Math.max(D0,Number(v)))-D0)/(D1-D0)*100;

async function loadStatic(){
  [DEP,W,MET,EV]=await Promise.all(['all','weights','metrics','evidence'].map(n=>fetch('data/'+n+'.json').then(r=>r.json())));
}

/* ---------- cards ---------- */
function buildCards(){
  const feats=[['util_bps','borrow / supply'],['util_delta_bps','vs 24h snapshot'],['oracle_premium_bps','oracle vs swap price'],['lltv_bps','liquidation LTV']];
  $('#cards').append(...[0,1,2].map(i=>el(
  '<article class="panel card" data-i="'+i+'"><h2>Market '+i+' <em>'+sh(DEP['marketId'+i],6,4)+' / '+ORACLE[i]+'</em></h2>'+
  '<div class="head"><div><h3>'+NAMES[i]+' / tUSD</h3><small id="sub'+i+'">reading</small></div><div class="verdict" id="v'+i+'">...</div></div>'+
  '<div class="score"><div class="big"><span id="s'+i+'">-</span><small>live model score, x1e8</small></div>'+
  '<div class="track"><div class="zone" id="z'+i+'"></div><div class="fill" id="f'+i+'"></div><div class="line" id="l'+i+'"></div></div>'+
  '<div class="ticks" id="t'+i+'"></div></div>'+
  '<div class="feat">'+feats.map((f,k)=>'<div class="f"><div class="n">'+f[0]+'<small>'+f[1]+'</small></div><div class="mini"><span class="z" id="z'+i+k+'"></span><i id="m'+i+k+'"></i></div><div class="v" id="x'+i+k+'">-</div></div>').join('')+'</div>'+
  '<div class="kv"><div>vault supplied<b id="k'+i+'0">-</b></div><div>vault share of market<b id="k'+i+'1">-</b></div><div>Morpho supply / borrow<b id="k'+i+'2">-</b></div><div>oracle / swap price<b id="k'+i+'3">-</b></div></div></article>')));
  document.querySelectorAll('.card').forEach(c=>c.onclick=()=>select(+c.dataset.i));
}
function ticks(i){
  const t=$('#t'+i); if(t.dataset.done) return; t.dataset.done=1;
  for(let v=-4;v<=6;v++) t.append(el('<span style="left:'+pct(v*1e8)+'%">'+(v>0?'+':'')+v+'</span>'));
  if(!$('#l'+i).nextElementSibling) $('#l'+i).after(el('<div class="exitlab" style="left:'+pct(S.exit)+'%">exit line '+fE8(S.exit)+'</div>'));
}
function setMini(id,v,lo,hi){
  const z=(0-lo)/(hi-lo)*100, p=(Math.min(hi,Math.max(lo,v))-lo)/(hi-lo)*100;
  const e=$(id); e.style.left=Math.min(z,p)+'%'; e.style.width=Math.abs(p-z)+'%'; e.classList.toggle('neg',v<0);
}
function paintCards(){
  S.m.forEach((m,i)=>{
    ticks(i);
    const hot=m.score>=S.exit;
    $('#s'+i).textContent=fE8(m.score);
    $('#f'+i).style.width=pct(m.score)+'%'; $('#f'+i).classList.toggle('hot',hot);
    $('#l'+i).style.left='calc('+pct(S.exit)+'% - 1px)';
    $('#z'+i).style.left=pct(S.exit)+'%';
    const v=$('#v'+i); v.textContent=hot?'PAST EXIT LINE':'HOLD'; v.classList.toggle('hot',hot);
    $('#sub'+i).textContent='stored '+fE8(m.lastRisk)+(m.lastBlock>0n?' / move at #'+fInt(m.lastBlock):' / no move sent');
    const [u,d,p,l]=m.x.map(Number);
    $('#x'+i+'0').textContent=fInt(u); $('#x'+i+'1').textContent=(d>0?'+':'')+fInt(d); $('#x'+i+'2').textContent=(p>0?'+':'')+fInt(p); $('#x'+i+'3').textContent=fInt(l);
    setMini('#m'+i+'0',u,0,10000); setMini('#m'+i+'1',d,-10000,10000); setMini('#m'+i+'2',p,-5000,50000); setMini('#m'+i+'3',l,0,10000);
    ['0','1','2','3'].forEach((k,n)=>{ $('#z'+i+k).style.left=([0,50,5000/55000*100,0][n])+'%'; });
    $('#k'+i+'0').textContent=f18(m.supplied)+' tUSD';
    const share=m.mSupply>0n?Number(m.supplied*10000n/m.mSupply)/100:0;
    $('#k'+i+'1').textContent=share.toFixed(2)+'%';
    $('#k'+i+'2').textContent=f18(m.mSupply).replace(/\.\d+$/,'')+' / '+f18(m.mBorrow).replace(/\.\d+$/,'');
    $('#k'+i+'3').textContent=m.ref>0n?(Number(m.oracle/10n**28n)/1e8).toFixed(4)+' / '+(Number(m.ref/10n**28n)/1e8).toFixed(4):(Number(m.oracle/10n**28n)/1e8).toFixed(4)+' / n/a';
  });
}

/* ---------- network ---------- */
function jsInfer(x){
  let out=0n; const acts=[];
  for(let j=0;j<8;j++){
    let acc=BigInt(W.B1[j]);
    for(let i=0;i<4;i++) acc+=BigInt(W.W1[j][i])*BigInt(x[i]);
    acc=acc/10000n; const a=acc>0n?acc:0n; acts.push(a); out+=BigInt(W.W2[j])*a;
  }
  return {out:out+BigInt(W.B2),acts};
}
const IN_LAB=['util_bps','util_delta_bps','oracle_premium_bps','lltv_bps'];
const nx={i:150,h:390,o:595}, iy=(i)=>45+i*70, hy=(j)=>28+j*35, oy=150;
function buildNet(){
  const svg=$('#net'); const maxW=Math.max(...W.W1.flat().map(Math.abs)), maxO=Math.max(...W.W2.map(Math.abs));
  const dead=(j)=>W.W2[j]===0||W.W1[j].every(v=>v===0);
  let s='';
  for(let j=0;j<8;j++)for(let i=0;i<4;i++){const w=W.W1[j][i];
    s+=w===0?'<line x1="'+nx.i+'" y1="'+iy(i)+'" x2="'+nx.h+'" y2="'+hy(j)+'" stroke="#a9acaa" stroke-width=".5" stroke-dasharray="1 4"/>'
     :'<line x1="'+nx.i+'" y1="'+iy(i)+'" x2="'+nx.h+'" y2="'+hy(j)+'" stroke="'+(w<0?'#e0451b':'#14171a')+'" stroke-width="'+(.7+2.6*Math.sqrt(Math.abs(w)/maxW)).toFixed(2)+'" opacity=".7"/>';}
  for(let j=0;j<8;j++){const w=W.W2[j];
    s+=w===0?'<line x1="'+nx.h+'" y1="'+hy(j)+'" x2="'+nx.o+'" y2="'+oy+'" stroke="#a9acaa" stroke-width=".5" stroke-dasharray="1 4"/>'
     :'<line x1="'+nx.h+'" y1="'+hy(j)+'" x2="'+nx.o+'" y2="'+oy+'" stroke="'+(w<0?'#e0451b':'#14171a')+'" stroke-width="'+(.7+3.2*Math.sqrt(Math.abs(w)/maxO)).toFixed(2)+'" opacity=".7"/>';}
  for(let i=0;i<4;i++) s+='<circle cx="'+nx.i+'" cy="'+iy(i)+'" r="9" fill="#f1f1ee" stroke="#14171a" stroke-width="1.5"/><text x="'+(nx.i-15)+'" y="'+(iy(i)+3)+'" text-anchor="end" font-family="Martian Mono" font-size="9.5" fill="#14171a">'+IN_LAB[i]+'</text><text id="in'+i+'" x="'+nx.i+'" y="'+(iy(i)+22)+'" text-anchor="middle" font-family="Martian Mono" font-size="9" fill="#5d6266"></text>';
  for(let j=0;j<8;j++) s+='<circle id="h'+j+'" cx="'+nx.h+'" cy="'+hy(j)+'" r="10" fill="#14171a" fill-opacity="0" stroke="'+(dead(j)?'#a9acaa':'#14171a')+'" stroke-width="1.5"'+(dead(j)?' stroke-dasharray="2 2"':'')+'/><text x="'+nx.h+'" y="'+(hy(j)+3)+'" text-anchor="middle" font-family="Martian Mono" font-size="8.5" fill="'+(dead(j)?'#a9acaa':'#5d6266')+'" pointer-events="none" id="ht'+j+'">'+j+'</text>';
  s+='<circle id="ho" cx="'+nx.o+'" cy="'+oy+'" r="16" fill="#f1f1ee" stroke="#14171a" stroke-width="2"/><text id="hov" x="'+nx.o+'" y="'+(oy+4)+'" text-anchor="middle" font-family="Martian Mono" font-size="9" font-weight="700" fill="#14171a"></text><text x="'+nx.o+'" y="'+(oy+34)+'" text-anchor="middle" font-family="Martian Mono" font-size="9" fill="#5d6266">risk score</text>';
  s+='<text x="'+nx.i+'" y="12" text-anchor="middle" font-family="Martian Mono" font-size="9" fill="#5d6266">4 inputs, bps</text><text x="'+nx.h+'" y="12" text-anchor="middle" font-family="Martian Mono" font-size="9" fill="#5d6266">8 hidden, ReLU (dashed = unused)</text><text x="'+nx.o+'" y="12" text-anchor="middle" font-family="Martian Mono" font-size="9" fill="#5d6266">1 output</text>';
  s+='<text x="8" y="292" font-family="Martian Mono" font-size="8.5" fill="#5d6266">edge width ~ sqrt|w|, orange = negative weight, dotted = zero weight</text>';
  svg.innerHTML=s;
  const w1=(k)=>W.W1.map(r=>r[k]);
  const rows=[['W1 util',w1(0)],['W1 util_delta',w1(1)],['W1 premium',w1(2)],['W1 lltv',w1(3)],['B1',W.B1],['W2',W.W2]];
  $('#wt').innerHTML='<tr><th></th>'+[0,1,2,3,4,5,6,7].map(j=>'<th>h'+j+'</th>').join('')+'<th>B2</th></tr>'+
    rows.map(([n,a],r)=>'<tr><td>'+n+'</td>'+a.map(v=>'<td class="'+(v===0?'z':v<0?'n':'')+'">'+fInt(v)+'</td>').join('')+'<td>'+(n==='W2'?fInt(W.B2):'')+'</td></tr>').join('')+
    '<tr><td>activation</td>'+[0,1,2,3,4,5,6,7].map(j=>'<td id="a'+j+'">-</td>').join('')+'<td id="aout"></td></tr>';
  $('#tabs').append(...[0,1,2].map(i=>{const b=el('<button data-i="'+i+'">M'+i+' '+NAMES[i]+'</button>'); b.onclick=()=>select(i); return b;}));
}
function paintNet(){
  const m=S.m[S.sel]; if(!m) return;
  const r=jsInfer(m.x); const mx=r.acts.reduce((a,b)=>b>a?b:a,1n);
  r.acts.forEach((a,j)=>{ const op=Number(a*100n/mx)/100*.9; $('#h'+j).setAttribute('fill-opacity',op.toFixed(2)); if(a>0n) $('#ht'+j).setAttribute('fill',op>.45?'#fff':'#14171a'); $('#a'+j).textContent=fInt(a); $('#a'+j).className=a===0n?'z':''; });
  m.x.forEach((v,i)=>$('#in'+i).textContent=fInt(v));
  $('#hov').textContent=fE8(r.out); $('#aout').textContent=fE8(r.out);
  document.querySelectorAll('#tabs button').forEach(b=>b.classList.toggle('on',+b.dataset.i===S.sel));
  document.querySelectorAll('.card').forEach(c=>c.classList.toggle('sel',+c.dataset.i===S.sel));
  const ok=S.m.every(m=>jsInfer(m.x).out===m.score), n=S.m.filter(m=>jsInfer(m.x).out===m.score).length;
  $('#chk').innerHTML='replica check: this page recomputes the network from weights.json in integer math and compares with <b class="mono">SiftReactive.infer()</b> on Lasna for each market: <b class="'+(ok?'ok':'bad')+'">'+n+' of 3 match</b>'+(ok?', so the deployed weights are these weights.':'. Mismatch means the deployed weights differ.');
}
function select(i){S.sel=i;paintNet();}

/* ---------- metrics ---------- */
function paintMetrics(){
  const b=(l,v,us)=>'<div class="metric'+(us?' us':'')+'"><span>'+l+'</span><div class="m"><i style="width:'+((v-.5)/.5*100)+'%"></i></div><span>'+v.toFixed(4)+'</span></div>';
  const cv=MET.cv5_auc_by_group;
  $('#metrics').innerHTML=
   '<div class="mhead">AUC, TRAP DAYS VS HEALTHY DAYS (HELD-OUT TEST)</div>'+b('Sift, integer weights',MET.test_auc_int,1)+b('Utilization alone',MET.baseline_auc_util_only_test)+b('Oracle premium alone',MET.baseline_auc_premium_only_test)+
   '<div class="mhead">AUC, THE 7 DAYS BEFORE A MARKET GOT STUCK</div>'+b('Sift, integer weights',MET.test_auc_prestuck_vs_neg,1)+b('Utilization alone',MET.baseline_auc_util_only_prestuck)+
   '<div class="mhead">FIVE-FOLD GROUP CROSS-VALIDATION AUC</div>'+b('Mean of five folds',MET.cv5_auc_mean,1)+'<div class="lab" style="margin:2px 0 0;line-height:1.7">folds '+cv.map(v=>v.toFixed(4)).join(' / ')+'</div>'+
   '<div class="mhead">HELD-OUT TEST, VALIDATION-TUNED CUT</div><div class="metric"><span>precision / recall</span><div class="m"><i style="width:'+(MET.test_precision*100)+'%;background:var(--ink)"></i></div><span>'+(MET.test_precision*100).toFixed(1)+' / '+(MET.test_recall*100).toFixed(1)+'</span></div>'+
   '<div class="lab" style="margin-top:6px;line-height:1.7">on-chain exit line, all 4,241 market-days: recall 97.2%, precision 77.6%. Float and integer models agree: '+MET.test_auc_float.toFixed(4)+' vs '+MET.test_auc_int.toFixed(4)+'.</div>';
  const c=MET.counts.all;
  $('#stats').innerHTML=[[fInt(c.rows_pos+c.rows_neg),'market-days of real Morpho history'],[408,'markets, Ethereum and Base'],[c.markets_pos,'markets that got stuck'],[MET.counts.test.groups,'held-out collateral groups']].map(([n,l])=>'<div><b>'+n+'</b>'+l+'</div>').join('');
}

/* ---------- live state ---------- */
async function refresh(){
  try{
    const [bb,lb,exit,drift]=await Promise.all([rpc(BASE,'eth_blockNumber',[]),rpc(LASNA,'eth_blockNumber',[]),call(LASNA,DEP.reactive,SEL.danger),call(LASNA,DEP.reactive,SEL.drift)]);
    S.head={b:num(bb),l:num(lb)}; S.exit=Number(I(exit,0)); S.drift=Number(I(drift,0));
    $('#bBlk').textContent=fInt(S.head.b); $('#lBlk').textContent=fInt(S.head.l);
    S.m=await Promise.all([0,1,2].map(async i=>{
      const [feat,st,sup,mk]=await Promise.all([call(LASNA,DEP.reactive,enc(SEL.features,i)),call(LASNA,DEP.reactive,enc(SEL.states,i)),call(BASE,DEP.vault,enc(SEL.supplied,i)),call(BASE,DEP.morpho,SEL.morphoMarket+DEP['marketId'+i].slice(2))]);
      const x=[0,1,2,3].map(k=>I(feat,k));
      const sc=await call(LASNA,DEP.reactive,enc(SEL.infer,...x));
      return {x,score:I(sc,0),supplied:U(sup,0),mSupply:U(mk,0),mBorrow:U(mk,2),ref:U(st,3),oracle:U(st,4),lastRisk:I(st,7),lastBlock:U(st,8)};
    }));
    paintCards(); paintNet(); paintPos();
    const d=$('#dot'); d.classList.remove('err'); d.classList.remove('tick'); void d.offsetWidth; d.classList.add('tick');
    S.t=Date.now();
  }catch(e){ $('#dot').classList.add('err'); $('#age').textContent='rpc error, retrying'; console.warn(e); }
}
setInterval(()=>{ if(S.t) $('#age').textContent='updated '+Math.round((Date.now()-S.t)/1000)+'s ago'; },1000);

/* ---------- evidence ---------- */
function paintPos(){
  const max=27000; const lab=(i)=>'M'+i+' '+NAMES[i];
  $('#pos').innerHTML=[0,1,2].map(i=>{
    const row=(cls,v)=>'<div class="b"><i class="'+cls+'" style="width:'+(v/max*100)+'%"></i><em style="--w:'+(v/max*100)+'%">'+v.toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2})+'</em></div>';
    const now=S.m[i]?Number(S.m[i].supplied/10n**14n)/1e4:0;
    return '<div class="pos"><div>'+lab(i)+'</div><div class="stack">'+row('pre',EV.before[i])+row('',EV.after[i])+row('now',now)+'</div></div>';
  }).join('');
}
async function buildEvidence(){
  const rows=EV.steps.map(s=>({...s,url:(s.chain==='base'?BSCAN:LSCAN)+'/tx/'+s.tx}));
  const draw=()=>{ $('#ev').innerHTML='<tr><th>Step</th><th>Chain</th><th>Transaction</th><th>Block</th><th>Live read</th></tr>'+rows.map(r=>
    '<tr class="'+(r.k==='origin'||r.k==='react'||r.k==='callback'?'key':'')+'"><td>'+r.label+'</td><td><span class="tag '+r.chain+'">'+(r.chain==='base'?'BASE':'LASNA')+'</span></td><td><a href="'+r.url+'" target="_blank" rel="noopener">'+sh(r.tx,10,6)+'</a></td><td>'+(r.live?fInt(r.live.block):r.block?fInt(r.block):'')+'</td><td class="'+(r.live&&r.live.ok?'v-ok':'v-na')+'">'+(r.live?(r.live.ok?'status 1 ok':'status '+r.live.status):'reading')+'</td></tr>').join(''); };
  draw();
  await Promise.all(rows.map(async r=>{
    try{ const rc=await rpc(r.chain==='base'?BASE:LASNA,'eth_getTransactionReceipt',[r.tx]);
      if(rc) r.live={block:num(rc.blockNumber),status:rc.status,ok:rc.status==='0x1',bh:rc.blockHash,logs:rc.logs};
      else r.live={block:r.block||0,status:'not found',ok:false}; }
    catch(e){ r.live={block:r.block||0,status:'rpc error',ok:false}; }
    draw();
  }));
  const key=(k)=>rows.find(r=>r.k===k);
  const blk=async(r)=>{ const b=await rpc(r.chain==='base'?BASE:LASNA,'eth_getBlockByNumber',[hex(r.live.block),false]); return num(b.timestamp); };
  try{
    const o=key('origin'),c=key('callback'),re=key('react');
    const [to,tc,tr]=await Promise.all([blk(o),blk(c),blk(re)]);
    $('#latBlocks').textContent=(c.live.block-o.live.block)+' blocks'; $('#latSec').textContent=(tc-to)+' s';
    $('#latSrc').textContent='drain @'+fInt(o.live.block)+' t='+to+', react @'+fInt(re.live.block)+' t='+tr+', callback @'+fInt(c.live.block)+' t='+tc+' (block timestamps, read live)';
  }catch(e){ $('#latSrc').textContent='recorded in evidence/demo.md'; }
  globalThis.__rows=rows; return rows;
}

/* ---------- feeds ---------- */
const topicNum=(t)=>Number(BigInt(t));
function decode(chain,l){
  const t0=l.topics[0], d=l.data, o={chain,block:num(l.blockNumber),tx:l.transactionHash,li:num(l.logIndex)};
  if(t0===T.Rebalanced){ o.t='REBALANCED'; o.hot=1; o.d='<b>M'+topicNum(l.topics[1])+' to M'+topicNum(l.topics[2])+'</b> moved '+f18(U(d,0))+' tUSD, risk '+fE8(I(d,1))+' to '+fE8(I(d,2))+', origin #'+fInt(U(d,3)); }
  else if(t0===T.Deposit){ o.t='DEPOSIT'; o.d='<b>'+sh('0x'+l.topics[1].slice(26),6,4)+'</b> '+f18(U(d,0))+' tUSD for '+f18(U(d,1))+' shares'; }
  else if(t0===T.Withdraw){ o.t='WITHDRAW'; o.d='<b>'+sh('0x'+l.topics[1].slice(26),6,4)+'</b> '+f18(U(d,1))+' tUSD out'; }
  else if(t0===T.Scored){ const r=I(d,3); o.t='SCORED'; o.hot=r>=BigInt(S.exit??-250000000); o.d='<b>M'+topicNum(l.topics[1])+'</b> util '+fInt(I(d,0))+' delta '+fInt(I(d,1))+' premium '+fInt(I(d,2))+', risk <b>'+fE8(r)+'</b>, origin #'+fInt(U(d,4)); }
  else if(t0===T.Move){ o.t='MOVE REQUESTED'; o.hot=1; o.d='<b>M'+topicNum(l.topics[1])+' to M'+topicNum(l.topics[2])+'</b> '+(Number(U(d,0))/100)+'% of position, risk '+fE8(I(d,1))+' to '+fE8(I(d,2))+', origin #'+fInt(U(d,3)); }
  else return null;
  return o;
}
function paintFeed(chain,fresh){
  const map=S.fed[chain], box=$(chain==='b'?'#feedB':'#feedL'), head=chain==='b'?S.head.b:S.head.l, scan=chain==='b'?BSCAN:LSCAN;
  const arr=[...map.values()].sort((a,b)=>b.block-a.block||b.li-a.li).slice(0,60);
  box.innerHTML=arr.length?arr.map(e=>'<div class="e'+(fresh&&fresh.has(e.key)?' new':'')+'"><div class="t'+(e.hot?' hot':'')+'">'+e.t+'</div><div class="blk"><a href="'+scan+'/tx/'+e.tx+'" target="_blank" rel="noopener">#'+fInt(e.block)+'</a><small>'+fInt(Math.max(0,head-e.block))+' blocks ago</small></div><div class="d">'+e.d+'</div></div>').join(''):'<div class="e"><div class="d">no events in the scanned window</div></div>';
  $(chain==='b'?'#fbN':'#flN').textContent=arr.length+(arr.length===1?' event':' events');
}
async function logs(url,addr,from,to){
  return rpc(url,'eth_getLogs',[{address:addr,fromBlock:hex(from),toBlock:hex(to),topics:[Object.values(T)]}]);
}
function addLogs(chain,ls,fresh){
  for(const l of ls){ const o=decode(chain==='b'?'base':'lasna',l); if(!o) continue; o.key=o.tx+':'+o.li; if(!S.fed[chain].has(o.key)){S.fed[chain].set(o.key,o); fresh&&fresh.add(o.key);} }
}
async function feeds(){
  await refreshHeadOnce();
  const seed=(chain,k,addr)=>{ const r=(globalThis.__rows||[]).find(x=>x.k===k); if(r&&r.live&&r.live.logs) addLogs(chain,r.live.logs.filter(l=>l.address.toLowerCase()===addr.toLowerCase())); };
  seed('b','callback',DEP.vault); seed('l','react',DEP.reactive);
  const runScan=async(chain,url,addr,span,maxChunks,conc,need)=>{
    const meta=$(chain==='b'?'#metaB':'#metaL');
    let to=chain==='b'?S.head.b:S.head.l, scanned=0, chunks=0, fail=0;
    S.last=S.last||{}; S.last[chain]=to;
    while(chunks<maxChunks && S.fed[chain].size<need){
      const batch=[]; for(let k=0;k<conc&&chunks+k<maxChunks;k++){ const hi=to-k*span, lo=Math.max(0,hi-span+1); batch.push([lo,hi]); }
      const res=await Promise.allSettled(batch.map(([lo,hi])=>logs(url,addr,lo,hi)));
      res.forEach(r=>{ if(r.status==='fulfilled') addLogs(chain,r.value); else fail++; });
      chunks+=batch.length; to-=batch.length*span; scanned+=batch.length*span;
      paintFeed(chain);
      meta.textContent='scanned the newest '+fInt(scanned)+' blocks of '+(chain==='b'?'Base Sepolia':'Lasna')+' for '+sh(addr,6,4)+(fail?', '+fail+' ranges skipped (rpc limits)':'')+'. Rows older than the window come from the recorded run receipts.';
    }
  };
  await Promise.all([runScan('b',BASE,DEP.vault,190,120,6,12), runScan('l',LASNA,DEP.reactive,29000,4,2,14)]);
  setInterval(async()=>{ // incremental tail
    for(const [c,url,addr,span] of [['b',BASE,DEP.vault,190],['l',LASNA,DEP.reactive,29000]]){
      try{ const head=num(await rpc(url,'eth_blockNumber',[])); let from=S.last[c]+1; const fresh=new Set();
        while(from<=head){ const hi=Math.min(head,from+span-1); addLogs(c,await logs(url,addr,from,hi),fresh); from=hi+1; }
        S.last[c]=head; paintFeed(c,fresh); }catch(e){}
    }
  },15000);
}
async function refreshHeadOnce(){ while(!S.head.b) await new Promise(r=>setTimeout(r,200)); }

/* ---------- contracts ---------- */
function paintAddr(){
  const rows=[['SiftReactive (Lasna)',DEP.reactive,'l'],['SiftVault',DEP.vault],['Sift Test USD',DEP.tUSD],['Morpho Blue',DEP.morpho],
   ['collateral tWETH',DEP.collateral0],['collateral tSTETH',DEP.collateral1],['collateral tUSR',DEP.collateral2],['callback proxy','0x476F44b11F5C942c58f4c8E3d0300E5710743585'],
   ['oracle M0, pushes',DEP.oracle0],['oracle M1, pushes',DEP.oracle1],['oracle M2, fixed $1',DEP.oracle2],['pool M0',DEP.pool0],['pool M1',DEP.pool1],['pool M2',DEP.pool2]];
  $('#addr').innerHTML=rows.map(([n,a,c])=>'<div><b>'+n+'</b><a href="'+(c==='l'?LSCAN:BSCAN)+'/address/'+a+'" target="_blank" rel="noopener">'+a.slice(0,10)+'…'+a.slice(-6)+'</a></div>').join('');
  $('#lnReactive').href=LSCAN+'/address/'+DEP.reactive; $('#lnReactive').textContent=sh(DEP.reactive,8,6);
  $('#lnVault').href=BSCAN+'/address/'+DEP.vault; $('#lnVault').textContent=sh(DEP.vault,8,6);
}

(async()=>{
  await loadStatic(); buildCards(); buildNet(); paintMetrics(); paintAddr();
  const ev=buildEvidence();
  await refresh(); setInterval(refresh,10000);
  await ev; feeds();
})();
