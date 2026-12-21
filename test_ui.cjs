// 无网络、无第三方库的渲染测试，使用 Node.js 20+。
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const els=new Map();
function el(){return {classList:{toggle(){},add(){},remove(){}},after(){},scrollTop:0,scrollLeft:0,innerHTML:'',textContent:''}}
const document={getElementById(id){if(!els.has(id))els.set(id,el());return els.get(id)},
  addEventListener(){},createElement:el,querySelectorAll:()=>[]};
const env=vm.createContext({document,window:{},location:{search:'?demo=1'},URLSearchParams,structuredClone,clearInterval,setInterval,assert});
const evaluate=src=>vm.runInContext(src,env);
for (const file of ['mode','app']) evaluate(fs.readFileSync(__dirname+'/docs/'+file+'.js','utf8'));
evaluate(`
assert.equal(model.limits.length,22);
assert.equal(model.hot.length,30);
assert.equal(model.N,4);
assert.equal($('badgeHot').textContent,30);
assert.equal(model.limMap.get('SZ000721').boardText,'4连板');
assert.equal(model.limMap.get('SZ000721').stat,'10天7板');
for(const i of [0,1,2,3,4,5]) {
  showFrame(i);
  assert.ok(data.limit.items.every(x=>x.lastTime<=data.capturedAt.slice(11,19)));
  if(i===0)assert.ok(model.limits.length<10);
  for(const view of Object.keys(tabs)){
    for(const tab of Object.keys(tabs[view])){
      reset(view,tab);
      state.expanded.add('SZ000721'); render();
      assert.ok($('viewContainer').innerHTML.length>10);
      assert.doesNotMatch($('viewContainer').innerHTML,/NaN|undefined/);
    }
  }
}
reset('limit');state.q='000721';render();assert.equal($('rowHint').textContent,'共 1 只');assert.match($('viewContainer').innerHTML,/西安饮食/);
state.picked='2026-12-17';refresh();
assert.equal(model.limits.length,13);assert.equal(model.N,1);
assert.ok(model.hot.every(x=>x.consensus===null));reset('hot','reson');render();
assert.equal(state.tab,'comp');
assert.doesNotMatch($('subtabs').innerHTML,/共振|分歧/);
assert.doesNotMatch($('viewContainer').innerHTML,/共识度/);
let incomplete=structuredClone(data);
incomplete.limit.brokenCount=null;incomplete.limit.floorCount=null;incomplete.limit.floorCodes=null;
incomplete.limit.items[0].name='<img onerror="1">';incomplete.limit.items[0].sealAmt=null;
incomplete.hots.lists=[];model=calculate(incomplete);data=incomplete;reset('hot','each');render();
assert.match($('viewContainer').innerHTML,/没有可用/);
reset('limit');render();assert.match($('viewContainer').innerHTML,/&lt;img/);
assert.doesNotMatch($('kpiGrid').innerHTML,/NaN|100.0%/);
incomplete.hots.date='2000-01-01';assert.throws(()=>calculate(incomplete),/交易日/);
`);


async function liveChecks(){
  const makeSnapshot=day=>{
    const s=structuredClone(env.window.SAMPLE[day]);
    delete s.demo;s.source='测试行情';s.hots.lists=s.hots.lists.slice(0,1);
    for (const x of s.limit.items)x.concepts=[];
    return s;
  };
  const today=makeSnapshot('2026-12-18');
  const old=makeSnapshot('2026-12-17');
  old.hots.plates=[];
  const responses={'index.json':{dates:[today.date,old.date]},'latest.json':today,
    'history/2026-12-17.json':old};
  const calls=[];
  let delay;
  async function fetch(path,options){
    calls.push(path);
    assert.equal(options.mode,'same-origin');
    assert.equal(options.cache,'no-store');
    assert.match(path,/^\.\/data\/.*\.json\?t=\d+$/);
    const file=path.split('?')[0].slice(7);
    const value=responses[file];
    if(delay && file==='latest.json')await delay;
    return {ok:!!value,status:value?200:404,json:()=>structuredClone(value)};
  }
  const live=vm.createContext({window:{},location:{search:''},document,fetch,assert,URLSearchParams,AbortController,
    structuredClone,clearInterval,setTimeout,clearTimeout,setInterval:()=>0});
  const read=code=>vm.runInContext(code,live);
  const start=async()=>{
    els.clear();
    for(const file of ['mode','app'])await read(fs.readFileSync(__dirname+'/docs/'+file+'.js','utf8'));
  };
  await start();
  assert.equal(live.window.SAMPLE,undefined);
  assert.equal(calls.length,2);assert.equal(read('data.date'),today.date);
  assert.doesNotMatch(read("$('subtabs').innerHTML"),/概念梯队/);
  assert.match(read("$('subtabs').innerHTML"),/行业梯队/);
  read("reset('hot','plate');render()");
  const choose=day=>read("$('datePicker').onchange({target:{value:'"+day+"'}})");
  await choose(old.date);
  assert.equal(read('state.tab'),'comp');assert.equal(read('data.date'),old.date);
  const count=calls.length;
  read("state.next=0;tick()");
  assert.equal(calls.length,count);assert.equal(read("$('autoBtn').textContent"),'历史锁定');
  await choose('');
  assert.equal(read("data.date"),today.date);
  responses['latest.json']=undefined;
  await read('refresh()');
  assert.equal(read('data.date'),today.date);assert.match(read('lastError'),/保留/);
  responses['latest.json']=env.window.SAMPLE[today.date];
  await choose('');
  assert.equal(read('data'),null);assert.equal(read("$('dashboard').hidden"),true);
  assert.equal(read("$('setup').hidden"),false);
  responses['latest.json']=today;
  let finish;
  delay=new Promise(resolve=>finish=resolve);
  const slow=choose('');
  await choose(old.date);
  finish();await slow;
  assert.equal(read('data.date'),old.date);
  responses['history/2026-12-17.json']=today;
  await choose(old.date);assert.equal(read('data'),null);
  console.log('演示、正式入口、自动检查、历史锁定与跨日拒绝、单榜及缺失数据测试通过。');
}
liveChecks().catch(e=>{console.error(e);process.exitCode=1});
