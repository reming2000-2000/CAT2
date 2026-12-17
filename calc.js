/* Decimal fixed point: 12 places, with BigInt to avoid currency floating-point errors. */
(function (root) {
  'use strict';
  const SCALE = 10n ** 12n;
  const maxWorkers=1000000n;
  const defaults = {parts:'0',workers:'0',weekdayWorkers:'0',shipping:'0',materialsRate:'5',removalRate:'3',protectionRate:'2',weekdayLaborPrice:'50000',laborPrice:'58000',workerShipping:'4000',overheadRate:'10',welfareRate:'16.315'};
  // CAT 1's workers/laborPrice are the holiday inputs. Only work.workers is a total.
  const workModes={weekday:'平日',holiday:'休日',mixed:'平日休日混合'};
  const workDays=[
    {id:'weekday',count:'weekdayWorkers',price:'weekdayLaborPrice'},
    {id:'holiday',count:'workers',price:'laborPrice'}
  ];
  const expenseCostIds=['materials','removal','protection','overhead'];
  const laborCostPrice = 36000n * SCALE;
  const items = [['parts','部品代'],['labor','交換作業費'],['materials','消耗資材費'],['shipping','部品送料・運搬交通費'],['removal','撤去品引取費'],['protection','養生・安全対策費'],['overhead','諸経費']];
  const itemTags=[['other','未分類'],...items.filter(([id])=>id!=='overhead')];
  function defaultOrder(extraItems=[]) {return items.flatMap(([id])=>id==='overhead'?[...extraItems.map(item=>item.id),id]:[id]);}
  function arrangeRows(rows,order=[]) {
    if(!order.length)return rows.slice();
    const ids=new Set(rows.map(row=>row.id));
    if(order.length!==rows.length||new Set(order).size!==order.length||order.some(id=>!ids.has(id)))throw new RangeError('表示順の項目・重複・不足を確認してください。');
    const byId=new Map(rows.map(row=>[row.id,row]));return order.map(id=>byId.get(id));
  }
  function decimal(s) { const [a,b=''] = String(s).split('.'); return BigInt(a || '0')*SCALE+BigInt(b.padEnd(12,'0')); }
  const mul=(a,b)=>a*b/SCALE, percent=(a,b)=>a*b/(100n*SCALE);
  function partsRates(parts) {
    // The source overlaps at 500,000 yen; give the explicit "500,000 or less" band priority.
    const band=parts<=500000n*SCALE?0:parts<1000000n*SCALE?1:parts<3000000n*SCALE?2:3;
    return {band,materialsRate:BigInt([7,5,3,2][band])*SCALE,removalRate:BigInt([5,3,2,1][band])*SCALE};
  }
  function parse(raw, kind='money', optional=false) {
    const s=String(raw).normalize('NFKC').trim();
    if (!s) return {value:optional?null:0n,error:''};
    const cleaned=s.replaceAll(',','');
    if (s.includes(',') && !/^\d{1,3}(,\d{3})+(\.\d+)?$/.test(s)) return {value:0n,error:'カンマの位置を確認してください'};
    if (!/^\d+(\.\d+)?$/.test(cleaned)) return {value:0n,error:'0以上の数値を入力してください'};
    const digits=kind==='decimal'||kind==='rate'?3:2;
    if ((cleaned.split('.')[1]||'').length>digits) return {value:0n,error:`小数${digits}桁まで入力できます`};
    const value=decimal(cleaned), max=kind==='rate'?1000n:kind==='decimal'?maxWorkers:1000000000000n;
    if(value>max*SCALE) return {value:0n,error:`上限は${max.toLocaleString('ja-JP')}です`};
    return {value,error:''};
  }
  function format(value) { const sign=value<0n?'-':''; const v=value<0n?-value:value; const fraction=(v%SCALE).toString().padStart(12,'0').replace(/0+$/,''); return sign+(v/SCALE).toLocaleString('ja-JP')+(fraction?'.'+fraction:''); }
  const yen=v=>format(v)+'円';
  const signed=v=>(v>0n?'＋':v<0n?'－':'')+yen(v<0n?-v:v);
  function ratio(diff,base,digits=1,signedValue=true) {
    if(base===0n) return '—（基準額0円）';
    const magnitude=diff<0n?-diff:diff, power=10n**BigInt(digits);
    const scaled=(magnitude*100n*power+base/2n)/base;
    return (signedValue?(diff>0n?'＋':diff<0n?'－':''):'')+(scaled/power).toString()+'.'+(scaled%power).toString().padStart(digits,'0')+'％';
  }
  function workersError(total) {
    return total>maxWorkers*SCALE?'合計作業人員の上限は'+maxWorkers.toLocaleString('ja-JP')+'人です。':'';
  }
  function workBreakdown(p) {
    const mode=p.workMode??'holiday';
    if(!Object.hasOwn(workModes,mode))throw new RangeError('作業モードを確認してください。');
    const lines=[];
    let workers=0n,labor=0n;
    for(const day of workDays){
      if(mode!=='mixed'&&mode!==day.id)continue;
      const count=p[day.count],price=p[day.price],amount=mul(count,price);
      lines.push({id:day.id,count,price,amount});
      workers+=count;labor+=amount;
    }
    return {mode,lines,workers,labor};
  }
  function laborBasis(work,compact=false) {
    return work.lines.map(({id,count,price})=>{
      const label=work.mode==='holiday'?'':workModes[id];
      return label+format(count)+'人'+(compact?'×'+format(price):' × '+yen(price));
    }).join(compact?'+':' ＋ ');
  }
  function copyBasis(p,row,work=workBreakdown(p)) {
    const bases={parts:'基本入力の部品代',labor:laborBasis(work,true),materials:`部品代×${format(p.materialsRate)}％`,removal:`部品代×${format(p.removalRate)}％`,shipping:`${format(work.workers)}人×${format(p.workerShipping)}+${format(p.shipping)}`,protection:`部品代×${format(p.protectionRate)}％`,overhead:`小計×${format(p.overheadRate)}％`};
    const adjustment=row.diff===0n?'':(row.diff>0n?'+':'-')+format(row.diff<0n?-row.diff:row.diff);
    const showPartsRatio=['materials','removal','protection'].includes(row.id)&&row.diff!==0n&&p.parts>0n;
    const partsRatio=showPartsRatio?'（＝部品代'+ratio(row.booked,p.parts,1,false).replace(/\.0％$/,'％')+'）':'';
    return (row.custom?'手入力':bases[row.id])+adjustment+partsRatio;
  }
  function calculate(input,adopted={},overheadMode='manual',extraItems=[],links={},order=[]) {
    const p=input,work=workBreakdown(p);
    const standard={parts:p.parts,materials:percent(p.parts,p.materialsRate),removal:percent(p.parts,p.removalRate),protection:percent(p.parts,p.protectionRate),labor:work.labor,shipping:mul(work.workers,p.workerShipping)+p.shipping};
    function makeRow([id,label]) {
      const link=links[id];
      const adoption=link?(id==='overhead'?subtotal:p.parts)*link.amount/link.base:id==='overhead'&&overheadMode==='auto'?null:id==='overhead'&&overheadMode==='rounded'?roundStandardAmount(standard[id]):adopted[id]??null;
      const booked=adoption??standard[id];return {id,label,tag:id,standard:standard[id],adopted:adoption,booked,diff:booked-standard[id]};
    }
    // Overhead is based on the six direct costs plus any user-added items.
    const rows=items.filter(([id])=>id!=='overhead').map(makeRow);
    for(const item of extraItems){
      const tag=item.tag??'other';if(!itemTags.some(([id])=>id===tag))throw new RangeError('費目タグを確認してください。');
      standard[item.id]=item.amount;rows.push({...makeRow([item.id,item.label]),tag,custom:true});
    }
    const subtotal=rows.reduce((a,r)=>a+r.booked,0n), standardSubtotal=rows.reduce((a,r)=>a+r.standard,0n);
    standard.overhead=percent(subtotal,p.overheadRate);
    const overheadRow=makeRow(items.find(([id])=>id==='overhead'));
    rows.push(overheadRow);
    const welfareRows=rows.filter(row=>row.tag==='labor');
    const welfareBase=welfareRows.reduce((sum,row)=>sum+row.booked,0n),standardWelfareBase=welfareRows.reduce((sum,row)=>sum+row.standard,0n);
    const overhead=overheadRow.booked, welfare=percent(welfareBase,p.welfareRate)/SCALE*SCALE;
    const total=subtotal+overhead+welfare, standardTotal=standardSubtotal+percent(standardSubtotal,p.overheadRate)+percent(standardWelfareBase,p.welfareRate)/SCALE*SCALE;
    const laborCost=mul(work.workers,laborCostPrice)/SCALE*SCALE,welfareCost=mul(welfare,decimal('0.66'))/SCALE*SCALE;
    // Margin is profit / selling price: 38% margin means cost is 62% of booked revenue.
    const costs=Object.fromEntries(expenseCostIds.map(id=>[id,percent(rows.find(row=>row.id===id).booked,62n*SCALE)/SCALE*SCALE]));
    Object.assign(costs,{labor:laborCost,welfare:welfareCost});
    return {work,rows:arrangeRows(rows,order),subtotal,overhead,welfare,welfareBase,standardWelfareBase,total,standardTotal,diff:total-standardTotal,laborCost,welfareCost,costs};
  }
  function adjustmentBreakdown(result,p) {
    const direct=result.rows.filter(row=>row.id!=='overhead').reduce((sum,row)=>sum+row.diff,0n);
    // The baseline uses all standard direct costs, before any adopted amounts.
    const standardSubtotal=result.rows.filter(row=>row.id!=='overhead').reduce((sum,row)=>sum+row.standard,0n);
    const standardWelfare=percent(result.standardWelfareBase,p.welfareRate)/SCALE*SCALE;
    const standardOverhead=result.standardTotal-standardSubtotal-standardWelfare;
    const overhead=result.overhead-standardOverhead,welfare=result.welfare-standardWelfare;
    return {direct,overhead,welfare,total:direct+overhead+welfare};
  }
  function roundingUnit(value) {return (value>=1000000n*SCALE?1000n:100n)*SCALE;}
  function needsChangeReview(standard,booked) {
    if(standard<0n||booked<0n)return false;
    const diff=booked>=standard?booked-standard:standard-booked;
    // Compare the exact ratio, not the rounded percentage shown on screen.
    return diff>=roundingUnit(standard)&&(standard===0n||diff*100n>=standard);
  }
  function roundStandardAmount(value) {
    const unit=roundingUnit(value);
    return value/unit*unit;
  }
  function roundedAdoptions(input,partsAdoption=null,extraItems=[]) {
    const adopted=Object.fromEntries(calculate(input,{},'manual',extraItems).rows.filter(row=>row.id!=='overhead'&&row.id!=='parts').map(row=>[row.id,roundStandardAmount(row.standard)]));
    // Keep the current parts amount; use it with the five rounded costs as the overhead base.
    adopted.overhead=roundStandardAmount(calculate(input,{...adopted,parts:partsAdoption},'manual',extraItems).rows.find(row=>row.id==='overhead').standard);
    return adopted;
  }
  function calculateDiscount(total,value,mode) {
    if(total<0n||value<0n||!['rate','amount'].includes(mode))throw new RangeError('値引の条件を確認してください');
    if(mode==='rate'&&value>100n*SCALE)throw new RangeError('値引率は100％以下で入力してください');
    const amount=mode==='rate'?percent(total,value):value;
    if(amount>total)throw new RangeError('値引額は見積金額以下で入力してください');
    return {amount,after:total-amount,rate:total===0n?'—':ratio(amount,total,2,false).replace(/\.00％$/,'％').replace(/(\.\d)0％$/,'$1％')};
  }
  const api={SCALE,expenseCostIds,laborCostPrice,defaults,workModes,workDays,workBreakdown,workersError,laborBasis,items,itemTags,defaultOrder,arrangeRows,decimal,parse,format,yen,signed,ratio,calculate,adjustmentBreakdown,copyBasis,roundStandardAmount,roundingUnit,needsChangeReview,roundedAdoptions,calculateDiscount,partsRates};
  if(typeof module!=='undefined') module.exports=api; else root.Estimate=api;
})(typeof window!=='undefined'?window:globalThis);
