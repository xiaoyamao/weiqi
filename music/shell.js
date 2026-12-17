/* Presentation bridge only: all playback and queue state belongs to liveMusic. */
'use strict';
if(new URLSearchParams(location.search).has('embed'))document.body.classList.add('music-embed');
let attempts=0;
(function attach(){
 const music=window.liveMusic;
 if(!music){if(++attempts<200)setTimeout(attach,50);return;}
 const stationRoot=document.querySelector('#stations');
 for(const field of stationRoot.querySelectorAll('fieldset')){
  const legend=field.querySelector('legend');
  const category=document.createElement('details'); category.className='library-category'; category.open=legend.textContent==='TFR';
  const summary=document.createElement('summary');
  const title=document.createElement('strong'); title.textContent=legend.textContent;
  const count=document.createElement('span'); count.textContent=field.querySelectorAll('input').length+' 个电台';
  summary.append(title,count);field.before(category);category.append(summary,field);
 }
 const selectionStatus=document.querySelector('#library-selection');
 function updateSelection(){selectionStatus.textContent='已选择 '+stationRoot.querySelectorAll('input:checked').length+' 个电台 · 选择会更新待播队列';for(const group of stationRoot.querySelectorAll('.library-category'))group.querySelector('summary>span').textContent=group.querySelectorAll('input').length+' 个电台 · 已选 '+group.querySelectorAll('input:checked').length; }
 stationRoot.addEventListener('change',updateSelection);updateSelection();
 const topStatus=document.querySelector('#status');
 function announce(){const track=music.catalog.tracks.find(t=>t.id===music.current());if(topStatus)topStatus.textContent=music.ap.audio.paused?'点击播放，开始听歌':'正在播放';if(track)parent.postMessage({type:'music-current-title',title:track.name},location.origin);}
 ['listswitch','play','pause'].forEach(event=>music.ap.on(event,announce));announce();
}());
