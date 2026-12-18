'use strict';
// Chart.js 4.4.8 owns rendering/scales/resizing; adapter only manages bounded move data.
(() => {
 let game=null,points=new Map(),renderPending=false;
 const label=document.querySelector('#go-current');
 function make(id,title,color,percent){
  return new Chart(document.getElementById(id),{type:'line',data:{datasets:[{label:title,data:[],borderColor:color,borderWidth:2,pointRadius:1,spanGaps:false}]},options:{animation:false,normalized:true,parsing:false,responsive:true,maintainAspectRatio:false,plugins:{legend:{display:false},title:{display:true,text:title,color:'#cbd8e2',padding:3},tooltip:{callbacks:{label:c=>c.parsed.y===null?'未知':c.parsed.y.toFixed(1)+(percent?'%':'目')}}},scales:{x:{type:'linear',title:{display:true,text:'手数',color:'#9caebd'},ticks:{color:'#9caebd',maxTicksLimit:7,precision:0},grid:{color:'#213140'}},y:{...(percent?{min:0,max:100}:{suggestedMin:-5,suggestedMax:5}),ticks:{color:'#9caebd',maxTicksLimit:5,callback:v=>v+(percent?'%':'目')},grid:{color:c=>c.tick.value===(percent?50:0)?'#708393':'#213140'}}}}});
 }
 const win=make('winrate-chart','黑方胜率（%）','#89d5bf',true),score=make('score-chart','黑方领先（目）：正黑优 / 负白优','#e8b875',false);
 function render(){
  renderPending=false;
  const sorted=[...points.values()].sort((a,b)=>a.move_number-b.move_number).slice(-1000);
  points=new Map(sorted.map(p=>[p.move_number,p]));
  win.data.datasets[0].data=sorted.map(p=>({x:p.move_number,y:p.winrate===null?null:p.winrate*100}));
  score.data.datasets[0].data=sorted.map(p=>({x:p.move_number,y:p.score_lead}));
  win.update('none');score.update('none');
  const p=sorted.at(-1);
  label.textContent=p?'第'+p.move_number+'手 · 黑胜率 '+(p.winrate===null?'未知':(p.winrate*100).toFixed(1)+'%')+' · '+(p.score_lead===null?'目数未知':p.score_lead===0?'均势 0.0目':(p.score_lead>0?'黑优 +':'白优 ')+p.score_lead.toFixed(1)+'目'):'等待本局胜率与目数数据';
 }
 window.goAnalysis={accept(d){
  if(!d||d.version!==1||!['go_history','go_update'].includes(d.kind))return false;
  if(game!==d.game_id||d.replace){game=d.game_id;points.clear();}
  for(const p of (d.kind==='go_update'?[d.point]:d.points||[])){
   if(p&&Number.isInteger(p.move_number))points.set(p.move_number,p);
  }
  if(!renderPending){renderPending=true;requestAnimationFrame(render);}
  return true;
 },snapshot:()=>({game_id:game,points:[...points.values()]}),charts:{win,score}};
})();
