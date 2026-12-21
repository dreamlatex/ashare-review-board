'use strict';
const $ = id => document.getElementById(id);
const esc = s => String(s ?? '—').replace(/[&<>"']/g, ch =>
  ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
const num = (x,d=2,s='') => Number.isFinite(x) ? x.toFixed(d)+s : '—';
const pct = x => (x > 0 ? '+' : '') + num(x,2,'%');
const color = x => x > 0 ? 'up' : x < 0 ? 'down' : 'flat';
const tag = (s,c) => `<span class="tag ${c}">${esc(s)}</span>`;
const isDay = d => typeof d === 'string' && /^\d{4}-\d\d-\d\d$/.test(d);
const demoRequested=new URLSearchParams(location.search).get('demo')==='1' && !window.PRIVATE_LOCAL;
const sample = demoRequested ? window.SAMPLE : null;
const state = {view:'limit', tab:'detail', filter:'all', q:'', sort:'boards', order:-1,
  expanded:new Set(), focus:'', source:'', auto:true, picked:'', next:0};
let data=null, model=null, busy=false, lastError='', controller, requestId=0;
function clock() {
  const t=new Date(Date.now()+8*3600000);
  const iso=t.toISOString();
  return {today:iso.slice(0,10), hm:iso.slice(11,16), time:iso.slice(11,19), work:t.getUTCDay()>0 && t.getUTCDay()<6};
}
function interval(){
  const t=clock();
  return t.work && ((t.hm>='09:25' && t.hm<='11:50') || (t.hm>='13:00' && t.hm<='15:40')) ? 60000 : 300000;
}

// 快照是单次发布的最小单位。历史和当日数据都走同一组检查。
function calculate(s) {
  if (s?.version!==1 || !isDay(s.date) || s.limit?.date!==s.date || s.hots?.date!==s.date ||
      !['close','intraday'].includes(s.phase) || !Array.isArray(s.limit.items) ||
      !Array.isArray(s.hots.lists) || !Array.isArray(s.hots.plates) || !Array.isArray(s.warnings) ||
      typeof s.capturedAt!=='string' || !Number.isFinite(Date.parse(s.capturedAt)) ||
      (!sample && s.demo) || !s.limit.items.length) throw Error('快照字段或交易日校验失败');
  const lists=s.hots.lists.filter(L=>Array.isArray(L.items) && L.items.length>0 && Number.isFinite(L.weight) && L.weight>0);
  if(new Set(lists.map(L=>L.key)).size!==lists.length)throw Error('人气榜重复');
  for (const n of [s.limit.floorCount,s.limit.brokenCount]) {
    if(n!=null && (!Number.isInteger(n)||n<0))throw Error('股池家数不符');
  }
  const sumWeight=lists.reduce((n,L)=>n+L.weight,0);
  const limMap=new Map(), hotMap=new Map(), floor=new Set(s.limit.floorCodes||[]);
  const validCode=c=>/^(SH|SZ|BJ)\d{6}$/.test(c);
  for(const x of s.limit.items) {
    if(!validCode(x.code) || limMap.has(x.code) || floor.has(x.code)) throw Error('涨停池代码异常');
    if(typeof x.firstTime!=='string'||typeof x.lastTime!=='string'||!Array.isArray(x.concepts)||
      [x.openCount,x.boards,x.pct,x.sealAmt,x.totalCap,x.circCap].some(n=>n!=null&&!Number.isFinite(n)))throw Error('涨停字段异常');
    const isFlat=x.openCount===0 && x.firstTime==='09:25:00' && x.lastTime==='09:25:00';
    const names=x.concepts.map(c=>c.name);
    limMap.set(x.code,{...x,isFlat,opened:x.openCount>0, names, topics:names.join(' / ') || x.industry || '',
      ratio:x.circCap>0 && x.sealAmt!=null ? 100*x.sealAmt/x.circCap : null});
  }
  for(const L of lists){
    const seen=new Set();
    for (const it of L.items) {
      if (!validCode(it.code) || seen.has(it.code) || !Number.isInteger(it.rank) ||
        it.rank<1 || it.rank>L.items.length) throw Error('人气榜代码或名次异常');
      seen.add(it.code);
      let u=hotMap.get(it.code);
      if(!u) {
        u={code:it.code,name:it.name,limit:limMap.get(it.code),floor:floor.has(it.code),
           positions:new Map(), raw:0, names:new Set()};
        hotMap.set(it.code,u);
      }
      u.positions.set(L.key,it);
      for(const c of it.concepts||[]) u.names.add(c);
      u.raw+=100*L.weight*(1-(it.rank-1)/L.items.length)/sumWeight;
    }
  }
  const hot=[...hotMap.values()].sort((a,b)=>b.raw-a.raw);
  hot.forEach((u,i)=>{
    const items=[...u.positions.values()], ranks=items.map(x=>x.rank);
    u.rank=i+1; u.score=Math.round(u.raw*10)/10; u.appear=ranks.length;
    u.best=Math.min(...ranks); u.avg=ranks.reduce((n,r)=>n+r,0)/u.appear;
    u.sd=u.appear>1 ? Math.sqrt(ranks.reduce((n,r)=>n+(r-u.avg)**2,0)/u.appear) : null;
    u.consensus=u.sd==null ? null : Math.round(100/(1+u.sd/7));
    u.boards=u.limit?.boards; u.industry=u.limit?.industry;
    u.names=[...new Set([...u.names,...(u.limit?.names||[])])]; u.topics=u.names.join(' / ') || u.industry || '';
    const ps=items.map(x=>x.pct).filter(Number.isFinite).sort((a,b)=>a-b);
    u.pct=u.limit?.pct ?? (ps.length ? (ps[Math.floor(ps.length/2)]+ps[Math.floor((ps.length-1)/2)])/2 : null);
  });
  const limits=[...limMap.values()];
  for (const x of limits) { x.hot=hotMap.get(x.code); x.score=x.hot?.score; }
  return {lists,limits,hot,limMap,hotMap,hasTopics:limits.some(x=>x.names.length>0),N:lists.length,threshold:Math.max(2,lists.length-1),
          plates:s.hots.plates.map(p=>({...p,strength:Math.abs(p.pct)}))};
}
const tabs={limit:{detail:'涨停明细',industry:'行业梯队',ladder:'概念梯队'},
  hot:{comp:'综合热度榜',reson:'多榜共振',diverge:'榜单分歧',plate:'概念板块',each:'分榜明细',about:'口径说明'}};
function visibleTabs(){
  const current={...tabs[state.view]};
  if (state.view==='limit') {
    if(!model.hasTopics)delete current.ladder;
    if(!model.limits.some(x=>x.industry))delete current.industry;
  } else {
    if(model.N<2){
      current.comp='个股人气榜';
      for(const key of ['diverge','reson','each'])delete current[key];
    }
    if(!model.plates.length)delete current.plate;
  }
  return current;
}
function summary(){
  const k=data.limit, rows=model.limits, n=rows.length, N=model.N, all=model.hot;
  const card=(title,val,sub,cls='')=>`<div class="kpi ${cls}"><div class="k">${title}</div><div class="v">${val}</div><div class="x">${sub}</div></div>`;
  const overlap=rows.filter(x=>x.hot).length;
  const rate=k.brokenCount!=null && n+k.brokenCount>0 ? n*100/(n+k.brokenCount) : null;
  const boardsKnown=rows.every(x=>x.boards!=null);
  const flatKnown=rows.every(x=>x.openCount!=null && x.firstTime!=='—' && x.lastTime!=='—');
  if(state.view==='limit') {
    const total=rows.every(x=>x.sealAmt!=null) ? rows.reduce((n,x)=>n+x.sealAmt,0) : null;
    return card('涨停 / 跌停',`<span style="color:var(--up)">${n}</span> / <span style="color:var(--down)">${k.floorCount??'—'}</span>`,'按本次股池统计')+
      card('封板率',num(rate,1,'%'),'涨停 ÷ 触板家数')+
      card('连板家数',boardsKnown?rows.filter(x=>x.boards>=2).length:'—','连续涨停至少两天','up')+
      card('最高连板',boardsKnown && n ? Math.max(...rows.map(x=>x.boards))+' 板':'—','以连续板数计算','up')+
      card('疑似一字板',flatKnown?rows.filter(x=>x.isFlat).length:'—','09:25 首末封且未开板')+
      card('炸板家数',k.brokenCount??'—','触板后当前未封住','down')+
      card('封单合计',num(total,2,' 亿'),'按封板资金汇总','up')+
      card('涨停 × 人气',N?overlap+' 只':'—',N?`覆盖涨停池 ${num(100*overlap/n,1,'%')}`:'人气榜未取得','link-card');
  }
  const ps=all.map(x=>x.pct).filter(Number.isFinite), m=ps.length;
  const avg=m?ps.reduce((a,b)=>a+b,0)/m:null;
  return card('人气标的',N?all.length:'—',`${N} 份有效榜单去重`)+
    card('人气股涨停',N?overlap:'—','与涨停池匹配','up')+
    card('人气股跌停',N && k.floorCodes ? all.filter(x=>x.floor).length:'—','与跌停池匹配','down')+
    card('上涨 / 下跌',m?ps.filter(x=>x>0).length+' / '+ps.filter(x=>x<0).length:'—',`平盘 ${ps.filter(x=>x===0).length} · 缺值 ${all.length-m}`)+
    card('平均涨幅',pct(avg),`按 ${m} 只有效值计算`,color(avg))+
    (N>1?card('双榜及以上',all.filter(x=>x.appear>1).length,'至少两份有效榜单')+
    card('全榜覆盖',all.filter(x=>x.appear===N).length,`${N} 份榜单全部上榜`,'link-card')+
    card('多榜共振',all.filter(x=>x.appear>=model.threshold).length,`至少 ${model.threshold} 份榜单上榜`):'');
}
const fmtBoard=x=>tag(x.boardText,x.boards>=3?'board-hi':'board');
const sub=s=>`<span class="sub-val">${s}</span>`;
const empty=s=>`<div class="empty">${esc(s)}</div>`;
const bar=n=>Number.isFinite(n)?`<div class="barcell"><span class="bar"><i style="width:${Math.max(0,Math.min(100,n))}%"></i></span><span class="score">${num(n,1)}</span></div>`:'—';
function stockName(x){
  const lim=model.limMap.get(x.code), h=model.hotMap.get(x.code);
  const label=state.view==='limit' ? ((h?tag('热','hot'):'')+(lim?.isFlat?tag('疑似一字','yizi'):'')) :
     (lim?tag('涨停','limit'):h?.floor?tag('跌停','floor'):'');
  const title=[x.name,lim?.boardText,...model.lists.map(L=>L.name+' '+(h?.positions.get(L.key)?.rank??'未上榜'))].filter(Boolean).join(' · ');
  return `<button class="name" title="${esc(title)}" data-open="${x.code}">${esc(x.name)}</button>${label}${sub(x.code)}`;
}
function detail(code,cols) {
  const y=model.limMap.get(code), h=model.hotMap.get(code);
  const cards=model.lists.map(L=>{
    const it=h?.positions.get(L.key);
    return `<div class="lcell ${it?'':'miss'}"><div class="ln">${esc(L.name)}</div>
      <div class="lr">${it?'第 '+it.rank+' 名':'未上榜'}</div>
      ${it?`<div class="lp">${pct(it.pct)} ${it.heat!=null?' · 热度 '+esc(it.heat):''} ${it.chg!=null?' · 名次变化 '+esc(it.chg):''}</div>`:''}</div>`;
  }).join('');
  const link=y && h ? `<button class="jump-btn" data-jump="${code}">查看${state.view==='limit'?'人气排名':'涨停明细'} →</button>`:'';
  const tips=y?`<div class="limit-summary-bar"><b>${esc(y.boardText)} ${esc(y.stat||'')}</b><span>最新 ${num(y.price)} 元</span>
    <span>首封 ${esc(y.firstTime)} · 末封 ${esc(y.lastTime)}</span><span>开板 ${y.openCount??'—'} 次</span>
    <span>封单 ${num(y.sealAmt,2,' 亿')} · 占流通市值 ${num(y.ratio,2,'%')}</span><span>${esc(y.industry||'')}</span></div>`:'';
  const concepts=y?y.concepts.map(c=>c.name+' '+pct(c.pct)):h.names;
  return `<tr class="detail-row"><td colspan="${cols}"><div class="dwrap">
    <div class="dhead"><b>${esc((y||h).name)}　${code}</b>${link}</div>${tips}
    <div class="grid4">${cards||'本次没有可用的人气榜。'}</div>
    <div class="cptlist">${concepts.map(c=>`<span>${esc(c)}</span>`).join('')}</div></div></td></tr>`;
}

function selects(){
  const groups=state.view==='limit'?{all:'全部',cont:'仅看连板',yizi:'疑似一字板',opened:'曾开板',both:'人气 ≥2 榜'}:
     {all:'全部',limit:'涨停池重合',up:'上涨',down:'下跌',reson:'多榜共振'};
  if(model.N<2) {delete groups.both;delete groups.reson}
  if(!(state.filter in groups)) state.filter='all';
  $('filterGroup').innerHTML=state.tab==='plate'?'':Object.entries(groups).map(([k,v])=>
    `<button class="fbtn ${state.filter===k?'on':''}" data-filter="${k}">${v}</button>`).join('');
}
function filtered(list){
  const q=state.q.toLowerCase();
  const tests={all:x=>true,cont:x=>x.boards>=2,yizi:x=>x.isFlat,opened:x=>x.opened,both:x=>x.hot?.appear>=2,
    limit:x=>x.limit,up:x=>x.pct>0,down:x=>x.pct<0,reson:x=>x.appear>=model.threshold};
  return list.filter(x=>tests[state.filter](x) && (!q ||
    [x.name,x.code,x.industry,x.topics,...(x.names||[])].join(' ').toLowerCase().includes(q)));
}
function sortRows(rows){
  const k=state.sort,d=state.order;
  return rows.sort((x,y)=>{
    const a=x[k],b=y[k];
    if(a==null||a==='—')return b==null||b==='—'?0:1;
    if(b==null||b==='—')return -1;
    return d*(typeof a==='string'?a.localeCompare(b,'zh-CN'):a-b);
  });
}
function groups(rows){
  const industry=state.tab==='industry', map=new Map();
  for (const x of rows) {
    for(const c of (industry?(x.industry?[{name:x.industry}]:[]):x.concepts)){
      if(!map.has(c.name))map.set(c.name,{...c,stocks:[]});
      map.get(c.name).stocks.push(x);
    }
  }
  const items=[...map.values()].sort((a,b)=>b.stocks.length-a.stocks.length||b.pct-a.pct);
  $('rowHint').textContent=`共 ${items.length} 组`;
  if(!items.length) return empty(rows.length?'本次没有可用的分组资料，请查看涨停明细。':'没有符合筛选条件的标的。');
  return '<div class="ladder-grid">'+items.map(g=>`<div class="ladder-card">
    <div class="ladder-head"><span class="ladder-title">${esc(g.name)}</span><span class="pct ${color(g.pct)}">${industry?'':pct(g.pct)}</span><b>${g.stocks.length} 家</b></div>
    <div class="ladder-stocks">${g.stocks.sort((a,b)=>b.boards-a.boards||a.firstTime.localeCompare(b.firstTime)).map(x=>{
      return `<div class="ladder-item"><div>${fmtBoard(x)} <button class="name" data-goto="${x.code}">${esc(x.name)}</button>${x.hot?tag('热','hot'):''}</div>
        <span>${esc(x.firstTime.slice(0,5))} · ${num(x.sealAmt,2,' 亿')}</span></div>`;
    }).join('')}</div></div>`).join('')+'</div>';
}
const notes={
  score:'按实际可用榜单及权重计算，详见口径说明。', consensus:'至少两份榜单才计算。名次越接近，分数越高。',
  topics:'采集范围内的关联板块或所属行业，不能据此推定涨停原因。', boards:'连板为连续涨停天数。几天几板另列。',
  firstTime:'依次展示首次及最后封板时间。曾开板按炸板次数判断。',sealAmt:'封单占比为封板资金与流通市值之比。',
  rank:'固定为原始榜单名次或综合名次。',pct:'人气榜优先取当日涨停池涨幅，其次取有效榜单涨幅中位数。分榜保留原始值。'
};
function table(rows,cols,stocks=true){
  sortRows(rows);
  $('rowHint').textContent=`共 ${rows.length} ${stocks?'只':'个板块'}`;
  if(!rows.length) return empty('暂无符合条件的记录。');
  const headings=cols.map(([key,label,fmt,cls=''])=>`<th class="${cls} ${key===state.sort?'act':''}" title="${esc(notes[key]||'点击排序')}" data-sort="${key}">${label}<span class="ar">${key!==state.sort?'↕':state.order>0?'▲':'▼'}</span></th>`).join('');
  return `<table><thead><tr>${headings}</tr></thead><tbody>${rows.map(x=>{
    return `<tr class="data-row ${x.code===state.focus?'highlight-row':''}" id="row-${esc(x.code)}">${cols.map(([k,l,f,c])=>`<td class="${c||''}">${f?f(x):esc(x[k])}</td>`).join('')}</tr>`+
       (stocks && state.expanded.has(x.code)?detail(x.code,cols.length):'');
  }).join('')}</tbody></table>`;
}
function explanatory(){
  return `<div class="note"><h4>股池与时间</h4><p>时间按北京时间显示，采集时间为本次任务开始时间。多个接口依次请求，各字段可能存在时间差。收盘归档只记录该交易日的一次盘后快照。${sample?'当前为模拟演示。':'盘中按约 10 分钟的目标间隔采集，任务排队和数据源延迟可能拉长实际间隔。'}</p>
  <p>涨跌停标志以同一交易日的对应股池为准。封板率为涨停家数除以涨停与炸板家数之和。缺失或无法确认的值显示为“—”。疑似一字板需要首封和末封均为 09:25，且开板次数为 0。仅凭这些字段无法确认全天最低价。</p>
  <h4>榜单和热度</h4>
  <p>有效榜单及权重　${model.lists.map(L=>esc(L.name)+' '+num(100*L.weight/model.lists.reduce((n,l)=>n+l.weight,0),0,'%')).join('　')||'无'}</p>
  <p>热度分按有效榜单权重计算。每份榜单得分为 100 × [1 − (名次 − 1) ÷ 榜单长度]，未上榜计 0。可用来源变化时不宜跨日直接比较。上榜数统计榜单份数，同一平台可有多份榜单。</p>
  <p>共识度取 100 ÷ (1 + 名次总体标准差 ÷ 7) 四舍五入。分歧视图按名次标准差降序排列，仅展示上榜至少两次的标的。共振要求上榜至少两次，且最多缺席一份有效榜单。</p>
  <h4>板块范围</h4><p>${sample?'板块、个股与行业均为演示样例。':window.PRIVATE_LOCAL?'本机采集以实际获取的板块和成分为准。':'行业梯队按东方财富涨停池的所属行业汇总。新浪概念榜提供板块行情，不用于推断股票所属概念。'}关联板块不代表涨停原因。</p>
  <p>本页用于数据展示与学习，不提供买卖信号。</p></div>`;
}
function content(){
  const tab=state.tab;
  const name=['name','名称 / 代码',stockName,'l stockcol'];
  const change=['pct','涨跌幅',x=>`<b class="pct ${color(x.pct)}">${pct(x.pct)}</b>`];
  const rank=['rank','名次',x=>`<span class="rank top${Number.isInteger(x.rank)?x.rank:0}">${esc(x.rank)}</span>`,'l'];
  const heat=['score','热度分',x=>bar(x.score)];
  const appear=['appear','上榜数',x=>`<span class="dots">${model.lists.map(L=>`<i title="${esc(L.name)}" class="dot ${x.positions.has(L.key)?'ok':''}"></i>`).join('')}</span>　${x.appear}`];
  const linked=['boards','涨停 / 封单',x=>x.limit?fmtBoard(x.limit)+sub(esc(x.limit.firstTime)+' · '+num(x.limit.sealAmt,2,' 亿')):'—','l'];
  if(state.view==='limit'){
    const rows=filtered(model.limits);
    if(tab!=='detail')return groups(rows);
    return table(rows,[['boards','连板 / 统计',x=>fmtBoard(x)+sub(esc(x.stat||'')),'l'],
      name,change,['price','最新价',x=>num(x.price)],
      ['totalCap','总 / 流通市值',x=>num(x.totalCap,1,' 亿')+sub(num(x.circCap,1,' 亿'))],
      ['topics',model.hasTopics?'关联概念 / 行业':'所属行业',x=>!model.hasTopics?esc(x.industry||'—'):`<div class="reason-cell" title="${esc(x.topics)}">${x.names.slice(0,3).map(n=>`<span class="reason-pill">${esc(n)}</span>`).join('')||'—'}</div>${sub(esc(x.industry||''))}`,'l'],
      ['firstTime','首封 / 末封',x=>esc(x.firstTime)+sub(esc(x.lastTime)+(x.opened?tag('开板 '+x.openCount+' 次','open'):''))],
      ['sealAmt','封单 / 占比',x=>'<b>'+num(x.sealAmt,2,' 亿')+'</b>'+sub(num(x.ratio,2,'%'))],
      ...(model.N?[['score','人气热度',x=>x.hot?bar(x.hot.score)+sub(model.N===1?'第 '+x.hot.best+' 名':`${x.hot.appear} 榜 · 最佳 #${x.hot.best}`):'—']]:[])]);
  }
  if(tab==='about')return explanatory();
  if(tab==='plate')return table(filtered(model.plates),[rank,['name','概念板块',x=>'<b>'+esc(x.name)+'</b>'+sub(esc(x.code)),'l'],change,
    ...(model.plates.some(x=>x.hot_tag)?[['hot_tag','热度标记',x=>esc(x.hot_tag||'—')]]:[]),
    ...(model.plates.some(x=>x.tag)?[['tag','涨停家数',x=>esc(x.tag||'—')]]:[]),
    ['strength','相对强度',x=>bar(x.strength*100/Math.max(...model.plates.map(p=>p.strength),0.001))]],false);
  if(!model.N)return empty('该快照没有可用的人气榜，涨停明细仍可查看。');
  if((tab==='diverge'||tab==='reson') && model.N<2)return empty('只有一份有效榜单，无法比较多榜共振与分歧。');
  if(tab==='each'){
    const L=model.lists.find(l=>l.key===state.source)||model.lists[0];
    const chips=model.lists.map(l=>`<button class="fbtn ${l===L?'on':''}" data-list="${esc(l.key)}">${esc(l.name)}（${l.items.length}）</button>`).join('');
    const rows=L.items.map(x=>({...model.hotMap.get(x.code),rank:x.rank,pct:x.pct}));
    return `<div class="chips">${chips}</div>`+table(filtered(rows),[rank,name,change,appear,heat,linked]);
  }
  const rows=filtered(model.hot).filter(x=>tab==='reson'?x.appear>=model.threshold:tab==='diverge'?x.appear>=2:true);
  if(model.N===1)return table(rows,[rank,name,change,heat,linked,
    ...(model.hot.some(x=>x.industry)?[['industry','涨停股行业',x=>esc(x.industry||'—'),'l']]:[])]);
  return table(rows,[rank,name,heat,appear,['best','最佳'],['avg','均位',x=>num(x.avg,1)],
    ['consensus','共识度'],...(tab==='diverge'?[['sd','名次标准差',x=>num(x.sd,2)]]:[]),change,linked,
    ['topics','概念 / 行业',x=>`<span class="cpt" title="${esc(x.topics)}">${esc(x.topics||'—')}</span>`,'l']]);
}


let toastTimer, playing=false, frame=-1, playTimer;
const times=['09:35','10:15','11:30','13:30','14:15','15:10'];
const latestDemo=sample?Object.keys(sample).sort().at(-1):'';
function flash(text){
  clearTimeout(toastTimer);
  $('toast').textContent=text; $('toast').className='toast show';
  toastTimer=setTimeout(()=>$('toast').className='toast',2400);
}
function demoFrame(i) {
  const s=structuredClone(sample[latestDemo]);
  if(i<0 || i===times.length-1)return s;
  const stamp=times[i]+':00';
  s.capturedAt=s.date+'T'+stamp+'+08:00';s.phase='intraday';
  s.limit.items=s.limit.items.filter(x=>x.lastTime<=stamp);
  s.limit.brokenCount=[2,5,7,8,10][i];
  s.limit.floorCount=[1,2,2,3,4][i];
  s.limit.floorCodes=s.limit.floorCodes.slice(0,s.limit.floorCount);
  const pool=new Set(s.limit.items.map(x=>x.code));
  s.limit.items.forEach((x,j)=>x.sealAmt*=0.5+(i+j%3)*0.13);
  for(const [j,L] of s.hots.lists.entries()){
    const n=(5-i+j)%L.items.length;
    L.items=L.items.slice(n).concat(L.items.slice(0,n));
    L.items.forEach((x,k)=>{x.rank=k+1;if(!pool.has(x.code)&&x.pct>9)x.pct-=5-i;});
  }
  return s;
}
function paintStatus(){
  const pill=$('modePill'),hint=$('notice'),now=clock();
  const warns=lastError?[lastError]:[];
  if(data) {
    const t=data.capturedAt.slice(11,19), historic=!!state.picked, atClose=data.phase==='close';
    const behind=!sample && !historic && data.date!==now.today;
    const stale=!sample && !historic && !atClose &&
      (Date.now()-Date.parse(data.capturedAt)>20*60000) && !(now.hm>='11:30'&&now.hm<'13:15'&&t>='11:15'&&!behind);
    pill.textContent=sample?'模拟演示':lastError?'读取失败':historic?'历史回看':behind?'最近快照':stale?'可能延迟':atClose?'收盘归档':'盘中快照';
    pill.classList.toggle('live',!sample&&!behind&&!stale&&!lastError&&!historic);
    $('updateTime').textContent=data.date+' · '+(atClose?'收盘':'盘中')+' '+t;
    const names=model.lists.map(x=>x.name).join('、')||'没有可用榜单';
    $('context').innerHTML=`<span><b>${sample?'模拟数据 · 非真实行情':esc(data.source)}</b>　${sample?'可播放分时变化或切换日期':'采集于 '+esc(data.capturedAt.slice(0,19).replace('T',' '))+' 北京时间'}</span>
      <span>有效榜单 ${model.N} 份　${esc(names)}</span>`;
    if(behind)warns.push('最近快照为 '+data.date+'，请留意休市及数据延迟。');
    if(stale)warns.push('盘中快照超过 20 分钟未更新，请检查采集进程。');
    warns.push(...data.warnings);
  } else {
    pill.textContent=busy?'正在读取':'暂无快照';
    $('context').textContent='';$('updateTime').textContent='';
  }
  hint.textContent=warns.join('　');hint.hidden=!warns.length;
}
function render() {
  if(!model)return;
  $('setup').hidden=true;$('dashboard').hidden=false;
  $('badgeLimit').textContent=model.limits.length;
  $('badgeHot').textContent=model.N?model.hot.length:'—';
  document.querySelectorAll('[data-view]').forEach(b=>b.classList.toggle('active',b.dataset.view===state.view));
  const visible=visibleTabs();
  if(!Object.hasOwn(visible,state.tab))reset(state.view);
  $('kpiGrid').classList.toggle('compact',state.view==='hot'&&model.N<2);
  $('subtabs').innerHTML=Object.entries(visible).map(([k,v])=>
    `<button class="subtab ${state.tab===k?'on':''}" data-tab="${k}">${v}</button>`).join('');
  $('kpiGrid').innerHTML=summary();
  $('toolbar').hidden=state.tab==='about';
  $('rowHint').textContent='';
  selects();
  const box=$('viewContainer'),top=box.scrollTop,left=box.scrollLeft;
  box.innerHTML=content();
  box.scrollTop=top;box.scrollLeft=left;
  $('legendBar').textContent=state.tab==='about'?'所有时间均为北京时间。':
   (state.tab==='ladder'||state.tab==='industry'?'点击股票名称查看明细。分组统计仅覆盖有对应标签的股票。':
   state.tab==='plate'?'相对强度按板块涨跌幅绝对值与榜内最大值之比计算。':'点击表头排序，点击股票名称展开详情。红涨绿跌，短横线代表缺失。')+
   (sample?'　当前为模拟演示。':'　快照有延迟。');
  paintStatus();
}
function showFrame(i) {
  frame=i; data=demoFrame(i);model=calculate(data);render();
  document.querySelectorAll('[data-frame]').forEach(el=>el.classList.toggle('current',Number(el.dataset.frame)===i));
}
function pause(){
  clearInterval(playTimer);playing=false;
  if(sample)$('autoBtn').textContent=frame===times.length-1?'▶ 盘中回放':'▶ 继续回放';
}
function play(){
  if(playing){pause();return}
  if(frame>=times.length-1 || frame<0)showFrame(0);
  playing=true;$('autoBtn').textContent='Ⅱ 暂停回放';
  playTimer=setInterval(()=>{showFrame(frame+1);if(frame===times.length-1)pause()},4500);
}
function menu(dates) {
  const pick=$('datePicker');
  pick.innerHTML=`<option value="">${sample?latestDemo+' · 回放':'跟随最新'}</option>`+
    dates.filter(d=>isDay(d) && (!sample||d!==latestDemo)).map(d=>`<option value="${d}">${d} · 收盘</option>`).join('');
  pick.value=state.picked;
}
function initDemo(){
  const strip=document.createElement('div');strip.id='strip';
  strip.innerHTML='<b>盘中回放</b>'+times.map((t,i)=>`<button data-frame="${i}">${i===5?'收盘':t}</button>`).join('');
  $('context').after(strip);
  $('refreshBtn').textContent='回到收盘';$('refreshBtn').title='查看当日模拟收盘快照';
  $('autoBtn').title='每 4.5 秒切换一个模拟时点';
  menu(Object.keys(sample).sort().reverse());
}
async function json(path,signal){
  if(!/^(?:latest|index|history\/\d{4}-\d\d-\d\d)\.json$/.test(path))throw Error('无效日期');
  const res=await fetch('./data/'+path+'?t='+Date.now(),{signal,mode:'same-origin',cache:'no-store',credentials:'omit',redirect:'error'});
  if(!res.ok)throw Error('行情读取失败（HTTP '+res.status+'）');
  return res.json();
}
async function refresh(manual=false) {
  const picked=state.picked;
  if(sample) {
    pause();$('strip').hidden=!!picked;$('autoBtn').hidden=!!picked;$('refreshBtn').hidden=!!picked;
    if(!picked){showFrame(times.length-1);pause()}
    else { data=sample[picked];model=calculate(data);render(); }
    return;
  }
  const id=++requestId;controller?.abort();controller=new AbortController();
  const ctl=controller,timeout=setTimeout(()=>ctl.abort(),9000);
  busy=true;$('refreshBtn').disabled=true;$('refreshBtn').classList.add('loading');
  try{
    const [snapshot,archive]=await Promise.allSettled([json(picked?'history/'+picked+'.json':'latest.json',ctl.signal),
      json('index.json',ctl.signal)]);
    if(id!==requestId)return;
    const dates=archive.value?.dates;
    if(Array.isArray(dates))menu([...new Set([...dates,picked].filter(isDay))].sort().reverse());
    if(snapshot.status==='rejected')throw snapshot.reason;
    const s=snapshot.value;
    if(picked && (picked!==s.date || s.phase!=='close'))throw Error('请求日期与归档不符');
    if(!picked && data && (s.date<data.date || s.date===data.date && s.capturedAt<data.capturedAt)) throw Error('忽略较旧的快照');
    const calc=calculate(s);
    if(data?.date!==s.date)state.expanded.clear();
    const unchanged=data?.capturedAt===s.capturedAt;
    model=calc;data=s;lastError='';render();
    if(!Array.isArray(dates))flash('暂时无法刷新历史日期列表');
    if(manual)flash(unchanged?'暂时没有更新的快照':'已读取快照');
  } catch(err) {
    if(id!==requestId)return;
    lastError=(err.name==='AbortError'?'读取超时':'无法取得有效快照')+(data?'，保留上次成功的数据。':'。');
    if(!data) {
      $('dashboard').hidden=true;$('setup').hidden=false;
      $('setup').innerHTML=picked?'<h2>暂时无法读取此日归档</h2>可选择其他日期或切回「跟随最新」。':
        window.PRIVATE_LOCAL?'<h2>等待本机采集</h2>请确认采集命令已生成快照，再点刷新。':
        '<h2>等待行情快照</h2>暂时没有可用的最新行情。页面会自动检查更新，也可以从顶部选择已归档的交易日。';
    }
  } finally {
    clearTimeout(timeout);
    if(id===requestId){busy=false;state.next=Date.now()+interval();$('refreshBtn').disabled=false;$('refreshBtn').classList.remove('loading');paintStatus();tick()}
  }
}
function tick(){
  if(sample)return;
  const auto=$('autoBtn');auto.disabled=!!state.picked;
  const secs=Math.max(0,Math.ceil((state.next-Date.now())/1000));
  auto.textContent=state.picked?'历史锁定':!state.auto?'已暂停':busy?'检查中':'检查 '+Math.floor(secs/60)+':'+('0'+secs%60).slice(-2);
  auto.classList.toggle('on',state.auto && !state.picked);
  if(!busy && state.auto && !state.picked && !document.hidden && secs<=0)refresh();
}
function reset(view,tab){
  state.view=view;state.tab=tab|| (view==='limit'?'detail':'comp');
  state.filter='all';state.q='';$('searchInput').value='';state.focus='';
  state.sort=({detail:'boards',reson:'appear',diverge:'sd',plate:'rank',each:'rank'})[state.tab]||'score';
  state.order=state.sort==='rank'?1:-1;
  $('viewContainer').scrollTop=0;$('viewContainer').scrollLeft=0;
}
$('datePicker').onchange=e=>{
  state.picked=e.target.value;state.expanded.clear();lastError='';
  data=null;model=null;$('dashboard').hidden=true;$('badgeLimit').textContent=$('badgeHot').textContent='—';
  $('setup').hidden=true;$('subtabs').innerHTML='';paintStatus();return refresh();
};
$('searchInput').oninput=e=>{state.q=e.target.value.trim();$('viewContainer').scrollTop=0;render()};
$('refreshBtn').onclick=()=>refresh(true);
$('autoBtn').onclick=()=>{if(sample)return play();state.auto=!state.auto;if(state.auto)state.next=0;tick()};
document.addEventListener('click',e=>{
  const b=e.target.closest('button,th[data-sort]');if(!b||!model)return;
  const d=b.dataset;
  if(d.frame!=null){pause();showFrame(Number(d.frame));pause();return}
  if(d.view)reset(d.view);
  else if(d.tab)reset(state.view,d.tab);
  else if(d.filter){state.filter=d.filter;$('viewContainer').scrollTop=0;}
  else if(d.list){state.source=d.list;state.sort='rank';state.order=1}
  else if(d.sort){state.order=state.sort===d.sort?-state.order:(['avg','best','rank','firstTime','name'].includes(d.sort)?1:-1);state.sort=d.sort;}
  else if(d.open){if(state.expanded.has(d.open))state.expanded.delete(d.open);else state.expanded.add(d.open)}
  else if(d.jump||d.goto){
    const code=d.jump||d.goto;reset(d.goto||state.view==='hot'?'limit':'hot');
    state.expanded.add(code);state.focus=code;render();
    $('row-'+code)?.scrollIntoView({block:'center',behavior:'smooth'});state.focus='';return;
  } else return;
  render();
});
if(window.PRIVATE_LOCAL){
  $('modeLink').hidden=true;
  $('feedNote').textContent='本机行情由本地采集进程更新，刷新仅检查最新快照。';
}
if(demoRequested) {
  $('modeLink').href='./';$('modeLink').textContent='返回真实行情';
  $('feedNote').textContent='模拟回放 · 所有数据均为示例。';
  if(!sample)throw Error('未找到模拟数据');
  initDemo();
} else {
  setInterval(tick,1000);
  setInterval(paintStatus,30000);
  document.addEventListener('visibilitychange',()=>{if(!document.hidden)tick()});
}
refresh();

