// Only the personnel fields change. The form remains the source of the estimate.
window.createWorkModes = function(currentWork,onEdit) {
  'use strict';
  const E=window.Estimate;
  const get=id=>document.getElementById(id);
  const modes=get('work-modes'),grid=get('basic-fields');
  const status=get('work-mode-status');
  const radios=Object.fromEntries([...modes.querySelectorAll('input')].map(input=>[input.value,input]));
  const days=E.workDays.map(day=>({...day,input:get(day.count),box:get(day.count).closest('.basic-grid > div')}));
  const shipping=get('shipping').closest('.basic-grid > div');

  // Loading an estimate selects the layout directly, without converting any numbers.
  function select(mode) {
    radios[mode].checked=true;
    modes.dataset.mode=grid.dataset.mode=status.dataset.mode=mode;
    status.textContent=E.workModes[mode];
    for(const {id,input,box} of days){
      if(mode==='mixed'||mode===id)shipping.before(box);
      else{
        input.value='0';
        box.remove();
      }
    }
  }

  modes.addEventListener('change',event=>{
    const from=modes.dataset.mode,to=event.target.value;
    if(from===to)return;
    const invalid=days.find(day=>day.input.isConnected&&day.input.getAttribute('aria-invalid')==='true');
    if(invalid){
      radios[from].checked=true;
      invalid.input.focus();
      return;
    }
    if(to!=='mixed'){
      const {workers:total,lines}=currentWork();
      const target=days.find(day=>day.id===to);
      if(from==='mixed'&&lines.some(day=>day.id!==to&&day.count>0n)&&
         !window.confirm('合計'+E.format(total)+'人をすべて'+E.workModes[to]+'にまとめますか？')){
        radios[from].checked=true;
        radios[from].focus();
        return;
      }
      target.input.value=E.format(total);
    }
    select(to);
    onEdit();
  });

  select('holiday');
  modes.hidden=false;
  return {select,get mode(){return modes.dataset.mode;}};
};
