/* Presentation bridge only: all playback and queue state belongs to liveMusic. */
'use strict';
if(new URLSearchParams(location.search).has('embed'))document.body.classList.add('music-embed');
let attempts=0;
(function attach(){
 const music=window.liveMusic;
 if(!music){if(++attempts<200)setTimeout(attach,50);return;}
 const topStatus=document.querySelector('#status');
 function announce(){const track=music.catalog.tracks.find(t=>t.id===music.current());if(topStatus)topStatus.textContent=music.ap.audio.paused?'点击播放，开始听歌':'正在播放';if(track)parent.postMessage({type:'music-current-title',title:track.name},location.origin);}
 ['listswitch','play','pause'].forEach(event=>music.ap.on(event,announce));announce();
}());
