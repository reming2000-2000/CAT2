const assert=require('node:assert/strict');
const E=require('../calc');
const P=require('../portable');

const p=Object.fromEntries(Object.entries({...E.defaults,parts:'800000'}).map(([id,value])=>[id,E.decimal(value)]));
const v=E.decimal;
const extraItems=[{id:'custom_7',label:'試運転調整費',amount:v('12300'),tag:'labor'},
 {id:'custom_9',label:'試運転調整費',amount:v('12345'),tag:'other'}];
const order=['custom_9','parts','labor','materials','shipping','removal','protection','overhead','custom_7'];
const adopted={parts:0n,materials:v('40000'),removal:0n,custom_7:v('12300'),custom_9:v('12300')};
const links={protection:{amount:v('15000'),base:p.parts}};
const state={partsRateModes:{materialsRate:'auto',removalRate:'manual'},roundedItems:new Set(['materials','custom_9'])};
const estimate=(mode,overrides=adopted,rateLinks=links)=>({p,extraItems,memos:{custom_7:'固定額／"確認"'},...E.calculate(p,overrides,mode,extraItems,rateLinks,order)});

for(const mode of ['auto','manual','rounded','linked']){
 const overrides=mode==='manual'?{...adopted,overhead:v('55000')}:adopted;
 const rateLinks=mode==='linked'?{...links,overhead:{amount:v('55000'),base:estimate('auto').subtotal}}:links;
 const result=estimate(mode,overrides,rateLinks);
 const rounded=mode==='rounded';
 const memo=P.encode(result,null,mode,rounded,rateLinks,state);
 assert.ok(memo.endsWith('状態：自手／端数=追加1・資材'));
 assert.ok(P.hasCalculationState(memo.replaceAll('\n','\r\n')));
 const data=P.decode(memo);
 assert.deepEqual(data.partsRateModes,state.partsRateModes);
 assert.deepEqual(data.roundedItems,['custom_1','materials']);
 assert.deepEqual(data.result.rows.map(r=>[r.label,r.tag,r.booked]),result.rows.map(r=>[r.label,r.tag,r.booked]));
 assert.equal(data.result.total,result.total);
 assert.equal(data.adopted.custom_2,v('12300'));
 assert.equal(data.adopted.parts,0n);
 assert.equal(data.memos.custom_2,'固定額／"確認"');
 assert.equal(data.mode,mode);
 assert.equal(data.rounded,rounded);
 assert.deepEqual(data.links,rateLinks);
 assert.equal(P.encode({...data.result,p:data.p,extraItems:data.extraItems,memos:data.memos},null,data.mode,data.rounded,data.links,
  {...data,roundedItems:new Set(data.roundedItems)}),memo);

 const converted=P.forImport(data,true);
 assert.deepEqual(converted.roundedItems,['custom_1']);
 assert.deepEqual(converted.links.materials,{amount:v('40000'),base:p.parts});
 assert.deepEqual(converted.links.removal,{amount:0n,base:p.parts});
 assert.equal(converted.result.total,result.total);
 assert.equal(converted.mode,mode==='manual'?'linked':mode);
 assert.deepEqual(P.forImport(data,false).roundedItems,data.roundedItems);

 const oldMemo=P.encode(result,null,mode,rounded,rateLinks);
 const legacy=P.encodeV1(result,'日時',mode,rounded,rateLinks);
 for(const old of [oldMemo,legacy,'見積共有\n状態：添付済み\n'+legacy]){
  assert.ok(!P.hasCalculationState(old));
  const oldData=P.decode(old);
  assert.equal(oldData.result.total,result.total);
  assert.equal(oldData.partsRateModes,undefined);
  assert.equal(oldData.roundedItems,undefined);
  assert.deepEqual(oldData.links,rateLinks);
  assert.deepEqual(oldData.result.rows.map(r=>[r.label,r.tag,r.booked]),result.rows.map(r=>[r.label,r.tag,r.booked]));
 }
}

const memo=P.encode(estimate('auto'),null,'auto',false,links,state);
const body=memo.slice(0,memo.lastIndexOf('\n'));
for(const invalid of ['','自不','自手／端数=','自手／端数=送料','自手／端数=追加3','自手／端数=追加01',
 '自手／端数=運搬','自手／端数=作業','自手／端数=部品','自手／端数=諸経費','自手／端数=養生',
 '自手／端数=資材・資材','自手\n状態：自自']){
 assert.throws(()=>P.decode(body+'\n状態：'+invalid),/状態|端数/,invalid);
}
assert.throws(()=>P.decode(memo+'\n'+'x'.repeat(50000)),/50,000/);
assert.throws(()=>P.encode({...estimate('auto'),extraItems:Array(101).fill(extraItems[0])},null,'auto',false,links,state),/100項目/);
console.log('PASS: 状態行・金額・旧2形式・諸経費4モード・同名追加の順序と状態・明示変換・不正状態と上限');
