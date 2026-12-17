/* Queue is independent of media and live-video lifecycle. */
(function(root){
'use strict';
class MusicQueue {
 constructor(stations){this.stations=stations;this.selected=[];this.queue=[];this.current=null;this.mode='sequential';this.removed=[];this.seen=[];}
 eligible(){return [...new Set(this.selected.flatMap(id=>this.stations.find(s=>s.id===id)?.tracks||[]))];}
 select(ids){this.selected=[...new Set(ids)].filter(id=>this.stations.some(s=>s.id===id));const allowed=this.eligible();this.queue=this.queue.filter(id=>allowed.includes(id));for(const id of allowed)if(id!==this.current&&!this.queue.includes(id)&&!this.removed.includes(id)&&!this.seen.includes(id))this.queue.push(id);}
 move(id,index){const old=this.queue.indexOf(id);if(old<0)return;this.queue.splice(old,1);this.queue.splice(Math.max(0,Math.min(index,this.queue.length)),0,id);}
 remove(id){this.queue=this.queue.filter(x=>x!==id);if(!this.removed.includes(id))this.removed.push(id);}
 priority(id){if(this.queue.includes(id)){this.move(id,0);this.priorityId=id;}}
 shuffle(random=Math.random){for(let i=this.queue.length-1;i>0;i--){const j=Math.floor(random()*(i+1));[this.queue[i],this.queue[j]]=[this.queue[j],this.queue[i]];}}
 setMode(mode,random){if(!['sequential','random','loop','single'].includes(mode))return;this.mode=mode;if(mode==='random')this.shuffle(random);}
 rebuild(){this.removed=[];this.seen=[];this.queue=this.eligible().filter(id=>id!==this.current);if(this.mode==='random')this.shuffle();}
 next(natural=false){if(natural&&this.mode==='single'&&this.current&&this.eligible().includes(this.current)&&(!this.priorityId||this.queue[0]!==this.priorityId))return this.current;if(this.current&&!this.seen.includes(this.current))this.seen.push(this.current);if(!this.queue.length&&['loop','random'].includes(this.mode)){const previous=this.current;this.queue=this.eligible().filter(id=>!this.removed.includes(id));this.seen=[];if(this.mode==='random'){this.shuffle();if(this.queue.length>1&&this.queue[0]===previous)this.queue.push(this.queue.shift());}}this.current=this.queue.shift()||null;this.priorityId=null;return this.current;}
 snapshot(){return {version:1,selected:this.selected,queue:this.queue,current:this.current,mode:this.mode,removed:this.removed,seen:this.seen,priorityId:this.priorityId||null};}
 restore(s){if(!s||s.version!==1)return;const all=new Set(this.stations.flatMap(x=>x.tracks));const clean=a=>[...new Set(Array.isArray(a)?a:[])].filter(x=>all.has(x));this.selected=(Array.isArray(s.selected)?s.selected:[]).filter(id=>this.stations.some(x=>x.id===id));this.priorityId=all.has(s.priorityId)?s.priorityId:null;this.current=all.has(s.current)?s.current:null;this.removed=clean(s.removed);this.seen=clean(s.seen);this.queue=clean(s.queue).filter(id=>id!==this.current&&this.eligible().includes(id));if(['sequential','random','loop','single'].includes(s.mode))this.mode=s.mode;}
}
if(typeof module!=='undefined')module.exports=MusicQueue;else root.MusicQueue=MusicQueue;
})(globalThis);
