/* APlayer 1.10.1 is the sole audio element; our visible queue owns advancement. */
(async function(){
'use strict';
const $=s=>document.querySelector(s),status=$('#audio-status'),key='live-music-v1';
try{
 const response=await fetch('music-catalog.json?v=tfr-20261217',{cache:'no-cache'});if(!response.ok)throw Error('曲库加载失败');const catalog=await response.json();
 const tracks=new Map(catalog.tracks.map(t=>[t.id,t])),stations=catalog.groups.flatMap(g=>g.stations),q=new MusicQueue(stations);
 q.select(catalog.defaultStations);let volume=.8;
 try{const saved=JSON.parse(localStorage.getItem(key));if(saved?.state){q.restore(saved.state);if(Number.isFinite(saved.volume))volume=Math.max(0,Math.min(1,saved.volume));}}catch(_){}
 const ap=new APlayer({container:$('#aplayer'),autoplay:false,theme:'#89d5bf',volume,preload:'none',loop:'none',order:'list',listFolded:true,storageName:'live-aplayer-v1',audio:[tracks.get(q.current||q.queue[0])||catalog.tracks[0]]});
 ap.audio.id='background-music';ap.audio.setAttribute('playsinline','');ap.audio.hidden=true;$('#aplayer').append(ap.audio);
 // Never let APlayer's internal ended/error recovery silently select a different track.
 // It owns one track only; reset any delayed library error recovery on source change.
 const save=()=>{try{localStorage.setItem(key,JSON.stringify({state:q.snapshot(),volume:ap.audio.volume}));}catch(_){status.textContent='浏览器不允许保存设置；本次仍可播放';}};
 const el=(tag,text)=>{const node=document.createElement(tag);if(text!==undefined)node.textContent=text;return node;};
 function draw(){
  $('#mode').value=q.mode;$('#queue').replaceChildren();
  q.queue.forEach((id,index)=>{const li=el('li');li.draggable=true;li.dataset.track=id;li.append(el('span',(index+1)+'. '+tracks.get(id).name));
   for(const [action,label] of [['play','立即播放'],['priority','接着播'],['up','↑'],['down','↓'],['remove','移除']]){const b=el('button',label);b.type='button';b.dataset.action=action;b.setAttribute('aria-label',tracks.get(id).name+' '+label);b.onclick=()=>{if(action==='play'){q.queue.splice(index,1);q.current=id;failed.clear();load(true);}else{if(action==='remove')q.remove(id);if(action==='priority')q.priority(id);if(action==='up')q.move(id,index-1);if(action==='down')q.move(id,index+1);}save();draw();};li.append(b);}
   li.ondragstart=e=>e.dataTransfer.setData('text/plain',id);li.ondragover=e=>e.preventDefault();li.ondrop=e=>{e.preventDefault();q.move(e.dataTransfer.getData('text/plain'),index);save();draw();};$('#queue').append(li);
  });
  $('#queue-empty').hidden=q.queue.length>0;$('#current-track').textContent=q.current?'当前：'+tracks.get(q.current).name:'尚未播放';
 }
 const failed=new Set();let generation=0;
 async function load(play){const id=q.current;if(!id){ap.pause();status.textContent='队列已播放完毕 · 可重建队列';draw();save();return;}const gen=++generation;const track=tracks.get(id);if(ap.audio.dataset.track!==id){ap.list.clear();ap.list.add(track);ap.audio.dataset.track=id;}else ap.seek(0);draw();save();if(play){try{await ap.audio.play();if(gen===generation)status.textContent='正在播放：'+track.name;}catch(error){if(gen!==generation)return;if(error.name==='NotAllowedError'){status.textContent='请点击播放以允许声音';}else if(error.name!=='AbortError')skipFailure();}}}
 function advance(natural=false){q.next(natural);load(true);}
 function skipFailure(){const id=q.current;if(!id||failed.has(id)){ap.pause();status.textContent='音频不可用，已停止；请重建队列重试';return;}failed.add(id);q.queue=q.queue.filter(x=>!failed.has(x));if(!q.queue.length){ap.pause();status.textContent='音频加载失败，已停止；请重建队列重试';return;}status.textContent='该音频加载失败，跳过';q.next(false);load(true);}
 ap.audio.addEventListener('ended',()=>advance(true));ap.audio.addEventListener('error',skipFailure);
 ap.audio.addEventListener('play',()=>{if(!q.current){const id=q.next();if(!id){ap.pause();status.textContent='队列为空，请选择电台并重建';return;}if(ap.audio.dataset.track!==id){load(true);return;}draw();save();}$('#sound').textContent='关闭声音';$('#sound').setAttribute('aria-pressed','true');status.textContent='正在播放：'+(tracks.get(q.current)?.name||'');});
 ap.audio.addEventListener('pause',()=>{$('#sound').textContent='开启声音';$('#sound').setAttribute('aria-pressed','false');});
 ap.audio.addEventListener('volumechange',save);
 ap.audio.addEventListener('timeupdate',()=>{$('#music-diagnostics').textContent=ap.audio.currentTime.toFixed(1)+'秒 · 音量'+Math.round(ap.audio.volume*100)+'% · ready '+ap.audio.readyState;});
 $('#sound').onclick=()=>{if(!ap.audio.paused){ap.pause();ap.seek(0);status.textContent='声音已关闭';}else{failed.clear();if(!q.current){q.next();load(true);}else ap.audio.play().catch(e=>status.textContent='播放失败：'+e.name);}};
 $('#next-track').onclick=()=>{failed.clear();advance(false);};$('#rebuild').onclick=()=>{failed.clear();q.rebuild();draw();save();status.textContent='已从所选电台重建待播队列';};$('#mode').onchange=e=>{q.setMode(e.target.value);draw();save();};
 for(const group of catalog.groups){const field=el('fieldset'),legend=el('legend',group.name);field.append(legend);if(!group.stations.length)field.append(el('span',group.status||'待导入'));for(const station of group.stations){const label=el('label'),input=el('input');input.type='checkbox';input.dataset.station=station.id;input.checked=q.selected.includes(station.id);input.onchange=()=>{q.select([...document.querySelectorAll('[data-station]:checked')].map(x=>x.dataset.station));draw();save();};label.append(input,document.createTextNode(station.name+' · '+station.tracks.length+'首'));field.append(label);}$('#stations').append(field);}
 if(q.current)load(false);draw();status.textContent='默认关闭 · 点击开启声音';window.liveMusic={ap,q,catalog,advance};window.addEventListener('pagehide',()=>{save();ap.pause();});
}catch(error){status.textContent='播放器加载失败：'+error.message;}
})();
