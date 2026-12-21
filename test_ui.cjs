// 无网络、无第三方库的渲染测试，使用 Node.js 20+。
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const els=new Map();
function el(){return {classList:{toggle(){},add(){},remove(){}},after(){},scrollTop:0,scrollLeft:0,innerHTML:'',textContent:''}}
const document={getElementById(id){if(!els.has(id))els.set(id,el());return els.get(id)},
  addEventListener(){},createElement:el,querySelectorAll:()=>[]};
const env=vm.createContext({document,window:{},structuredClone,clearInterval,setInterval,assert});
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
reset('limit');state.q='000721';render();assert.equal(csvRows.length,2);
assert.equal(csvRows[1][1],'西安饮食 SZ000721');
state.picked='2026-12-17';refresh();
assert.equal(model.limits.length,13);assert.equal(model.N,1);
assert.ok(model.hot.every(x=>x.consensus===null));reset('hot','reson');render();
assert.match($('viewContainer').innerHTML,/无法比较/);
let incomplete=structuredClone(data);
incomplete.limit.brokenCount=null;incomplete.limit.floorCount=null;incomplete.limit.floorCodes=null;
incomplete.limit.items[0].name='<img onerror="1">';incomplete.limit.items[0].sealAmt=null;
incomplete.hots.lists=[];model=calculate(incomplete);data=incomplete;reset('hot','each');render();
assert.match($('viewContainer').innerHTML,/没有可用/);
reset('limit');render();assert.match($('viewContainer').innerHTML,/&lt;img/);
assert.doesNotMatch($('kpiGrid').innerHTML,/NaN|100.0%/);
incomplete.hots.date='2000-01-01';assert.throws(()=>calculate(incomplete),/交易日/);
`);
console.log('演示回放、全部视图、搜索、缺失字段、转义与跨日拒绝测试通过。');

