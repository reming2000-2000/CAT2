const assert=require('node:assert/strict');
const E=require('../calc'),P=require('../portable'),C=require('../company-import');
const v=E.decimal;
const defaults=Object.fromEntries(Object.entries(E.defaults).map(([k,n])=>[k,v(n)]));
const base={...defaults,parts:v(850000),shipping:v(20000)};
const mixed={...base,workMode:'mixed',weekdayWorkers:v(3),workers:v(2)};
const row=(s,id)=>s.rows.find(r=>r.id===id);
const basis=(s,id)=>E.copyBasis(s.p,row(s,id));
function estimate(p,adopted={},mode='auto',extraItems=[],links={},order){
 return {p,extraItems,memos:{},...E.calculate(p,adopted,mode,extraItems,links,order)};
}
function check(s,conditions){
 for(const [key,value] of Object.entries(conditions))assert.equal(s[key],v(value),key);
}
const h=estimate({...base,workMode:'holiday',workers:v(6),weekdayWorkers:v(999)});
check(h,{subtotal:1327000,overhead:132700,welfare:56776,total:1516476,laborCost:216000});
assert.equal(basis(h,'labor'),'6人×58,000');
assert.equal(basis(h,'shipping'),'6人×4,000+20,000');
const w=estimate({...base,workMode:'weekday',weekdayWorkers:v(5),workers:v(999)});
check(w,{subtotal:1225000,overhead:122500,welfare:40787,total:1388287,laborCost:180000});
assert.equal(basis(w,'labor'),'平日5人×50,000');
const s=estimate(mixed);
check(s,{subtotal:1241000,overhead:124100,welfare:43397,total:1408497,standardTotal:1408497,laborCost:180000});
assert.equal(row(s,'labor').standard,v(266000));
assert.equal(s.rows.filter(r=>r.id==='labor').length,1);
assert.equal(row(s,'shipping').standard,v(40000));
assert.equal(basis(s,'labor'),'平日3人×50,000+休日2人×58,000');
assert.equal(basis(s,'shipping'),'5人×4,000+20,000');
assert.equal(basis(estimate(mixed,{labor:v(270000)}),'labor'),basis(s,'labor')+'+4,000');
assert.equal(basis(estimate(mixed,{labor:0n}),'labor'),basis(s,'labor')+'-266,000');
assert.equal(E.calculateDiscount(s.total,v(10),'rate').after,v('1267647.3'));
const fraction={...mixed,weekdayWorkers:v('0.123'),workers:v('1.001'),weekdayLaborPrice:v('51234.56'),laborPrice:v('60100.11')};
const fractional=estimate(fraction);
assert.equal(row(fractional,'labor').standard,v('66462.06099'));
assert.equal(fractional.laborCost,v(40464));
assert.equal(row(fractional,'shipping').standard,v(24496));
assert.equal(E.roundedAdoptions(fraction).labor,v(66400));
assert.throws(()=>estimate({...mixed,workMode:'unknown'}),/作業モード/);

const settings={partsRateModes:{materialsRate:'auto',removalRate:'manual'},roundedItems:new Set()};
const encode=(s,mode='auto',rounded=false,links={},state=settings)=>P.encode(s,null,mode,rounded,links,state);
function roundTrip(estimate,mode='auto',rounded=false,links={},state=settings){
 const text=encode(estimate,mode,rounded,links,state);
 const d=P.forImport(P.decode(text),false);
 assert.deepEqual(d.p,estimate.p);
 assert.deepEqual(d.result.work,estimate.work);
 assert.equal(d.result.total,estimate.total);
 assert.equal(d.result.standardTotal,estimate.standardTotal);
 assert.deepEqual(d.result.rows.map(r=>[r.label,r.tag,r.standard,r.adopted,r.booked]),
                  estimate.rows.map(r=>[r.label,r.tag,r.standard,r.adopted,r.booked]));
 assert.deepEqual(d.links,links);
 assert.equal(d.mode,mode);
 assert.equal(d.rounded,rounded);
 assert.deepEqual(d.partsRateModes,state.partsRateModes);
 assert.equal(encode({...d,...d.result},d.mode,d.rounded,d.links,{...d,roundedItems:new Set(d.roundedItems)}),text);
 return text;
}
for(const workMode of ['holiday','weekday','mixed']){
 for(const [weekdayWorkers,workers] of [[0n,0n],[v('1.125'),0n],[0n,v(3)],[v(3),v(2)]]){
  const p={...fraction,workMode,weekdayWorkers:workMode==='holiday'?0n:weekdayWorkers,workers:workMode==='weekday'?0n:workers};
  const text=roundTrip(estimate(p));
  assert.ok(text.includes('単価：平日51,234.56円／人・休日60,100.11円／人・運搬4,000円／人'));
  if(workMode==='mixed')assert.ok(text.includes('平日'+E.format(p.weekdayWorkers)+'人・休日'+E.format(p.workers)+'人'));
 }
}
roundTrip(fractional);
const extras=[{id:'custom_5',label:'試運転',tag:'labor',amount:v(12345)},{id:'custom_7',label:'試運転',tag:'other',amount:v(11000)}];
const order=['custom_7','parts','labor','materials','shipping','removal','protection','overhead','custom_5'];
for(const mode of ['manual','auto','linked','rounded']){
 const links={materials:{amount:v(70321),base:base.parts}};
 if(mode==='linked')links.overhead={amount:v(123456),base:v(1180000)};
 const state={...settings,roundedItems:new Set(['custom_5'])};
 const adopted={shipping:0n,labor:v(266000),custom_5:v(12300),...(mode==='manual'?{overhead:0n}:{})};
 const input=estimate(mixed,adopted,mode,extras,links,order);
 input.memos={labor:'同額固定／確認',custom_5:'"外注"',overhead:'確認済み'};
 check(input,{welfareBase:278300,welfare:45404});
 assert.equal(E.adjustmentBreakdown(input,mixed).total,input.diff);
 const text=roundTrip(input,mode,mode==='rounded',links,state);
 assert.match(text,/内訳：追加1=11,000／部品=/);
 assert.match(text,/端数=追加2/);
 const data=P.decode(text);
 assert.equal(data.memos.custom_2,'"外注"');
 assert.equal(data.adopted.shipping,0n);
 assert.equal(data.adopted.labor,v(266000));
 if(mode==='manual')assert.equal(data.adopted.overhead,0n);
}
const memo=roundTrip(s);
for(const [original,bad] of [
 ['平日3人','夜間3人'],['平日3人','平日-3人'],['平日3人','平日3.0001人'],['休日2人','平日2人'],
 ['休日2人','休日2,00人'],['平日3人','平日1,000,000人'],['平日3人・休日2人','5人'],
 ['平日50,000','休日50,000'],['平日50,000','平日50,000.001'],['休日58,000','休日-1'],
 ['休日58,000','休日1,000,000,000,001'],['50,000','50,001'],['1,408,497','1,408,498'],
 ['平日3人・休日2人','休日2人・平日3人'],['平日50,000円／人・休日','作業']
]){
 assert.ok(memo.includes(original));
 assert.throws(()=>P.decode(memo.replace(original,bad)),Error,bad);
}
assert.throws(()=>P.encodeV1(s,'日時','auto',false));
for(const price of [50000,58000,60000]){
 const legacy=estimate({...base,workers:v(6),laborPrice:v(price)},{materials:v(70000)});
 for(const text of [encode(legacy),P.encode(legacy,null,'auto',false),P.encodeV1(legacy,'日時','auto',false)]){
  const d=P.decode(text);
  assert.equal(d.result.work.mode,'holiday');
  assert.equal(d.p.laborPrice,v(price));
  assert.equal(d.p.weekdayLaborPrice,v(50000));
  assert.equal(d.result.total,legacy.total);
  assert.equal(P.forImport(d,true).links.materials.base,v(850000));
 }
}
console.log('PASS: 休日互換・平日・混合・非表示人員・小数・補正・諸経費4モード・旧単価・新メモ往復と不正拒否');

const table=(...rows)=>C.parse(['品名\t数量\t単位\t売価金額\t算定根拠',...rows].join('\n'));
// Read CAT's actual copy strings even when the quantity is given in people.
for(const source of [h,w,s]){
 const work=source.work;
 const doc=table('交換作業費\t'+E.format(work.workers)+'\t人\t270000\t'+basis(source,'labor'));
 const plan=C.plan(doc);
 assert.deepEqual(plan.errors,[]);
 assert.deepEqual(plan.result.work,work);
 assert.equal(plan.data.adopted.labor,v(270000));
}
const labeled=C.plan(table('交換作業費\t5\t名\t270000\t休日5人×58,000'),{},{workMode:'weekday'});
assert.deepEqual(labeled.errors,[]);
assert.equal(labeled.result.work.mode,'holiday');
assert.equal(labeled.result.work.labor,v(290000));
const both=table('平日交換作業費\t3\t人工\t155000\t','交換作業費（休日）\t2\t人工\t115000\t');
const typed=table('交換作業費\t5\t人工\t270000\t平日3人×50,000+休日2人×58,000+4,000');
for(const source of [both,typed]){
 const plan=C.plan(source);
 assert.deepEqual(plan.errors,[]);
 assert.equal(plan.data.p.workMode,'mixed');
 assert.equal(row(plan.result,'labor').standard,v(266000));
 assert.equal(row(plan.result,'labor').adopted,v(270000));
 assert.equal(plan.result.laborCost,v(180000));
}
const unknown=table('交換作業費\t5\t人工\t290000\t');
assert.equal(C.plan(unknown,{},{workMode:'weekday'}).result.work.labor,v(250000));
assert.equal(C.plan(unknown,{},{workMode:'holiday'}).result.work.labor,v(290000));
for(const src of [unknown,table('休日交換作業費\t3\t人工\t150000\t平日3人×50,000'),
 table('交換作業費\t6\t人工\t270000\t平日3人×50,000+休日2人×58,000')]){
 const options={workMode:'mixed'};
 assert.ok(C.plan(src,{},options).errors.length);
 assert.ok(C.plan(src,{},{...options,workers:'2'}).errors.length);
 assert.ok(C.plan(src,{},{...options,workers:'2',weekdayWorkers:'1000000'}).errors.length);
 const plan=C.plan(src,{},{...options,workers:'2',weekdayWorkers:'3'});
 assert.deepEqual(plan.errors,[]);
 assert.equal(plan.result.work.labor,v(266000));
}
console.log('PASS: 社内見積の区分・根拠・固定額・未確定人員・手動配分');
const costNote=C.parse('1\t経費\t交換作業費\t\t1\t270000\t270000\n式\t180000\t180000\t平日3人×50,000+休日2人×58,000+4,000');
for(const doc of [costNote,table('交換作業費\t1\t式\t266000\t平日3人・休日2人')]){
 const plan=C.plan(doc);
 assert.deepEqual(plan.errors,[]);
 assert.equal(plan.result.work.mode,'mixed');
 assert.equal(plan.result.work.labor,v(266000));
}
for(const doc of [table('交換作業費\t1\t式\t120000\t2人×2'),table('交換作業費（平日休日混合）\t3\t人工\t120000\t')]){
 assert.ok(C.plan(doc).errors.length);
}
const named=C.plan(table('交換作業費（平日）\t1\t式\t120000\t3人×50,000'));
assert.deepEqual(named.errors,[]);
assert.equal(named.result.work.mode,'weekday');
assert.equal(named.result.work.labor,v(150000));

// Input limits still apply to both prices and the combined headcount. Derived amounts
// at these limits are checked by recomputing them, including automatic overhead.
const max={...mixed,weekdayWorkers:v(500000),workers:v(500000),weekdayLaborPrice:v('1000000000000'),
 laborPrice:v('1000000000000'),overheadRate:v(150)};
const large=estimate(max,{},'rounded');
const largeText=roundTrip(large,'rounded',true);
assert.ok(large.overhead>v('1000000000000000000'));
assert.throws(()=>P.decode(largeText.replace(E.format(large.total),E.format(large.total+E.SCALE))),/一致/);
assert.throws(()=>P.decode(largeText.replace(E.format(large.overhead),E.format(large.overhead+100n*E.SCALE))),/一致/);
assert.throws(()=>P.decode(largeText.replace('採用：すべて標準','採用：作業=1,000,000,000,001')),/手動採用額/);
console.log('PASS: 入力上限の自動計算額を再現し、改変された総額・端数連動額・上限超過の固定額を拒否');
