'use strict';
const image=document.querySelector('#screen'),empty=document.querySelector('#empty'),status=document.querySelector('#status'),updated=document.querySelector('#updated'),audioButton=document.querySelector('#sound'),audioStatus=document.querySelector('#audio-status');
let socket,url=null,pendingVideo=[],clockOffset=0,retry=500,timer,lastVideo=0,lastDisplayed=0,epoch=0,hasMedia=false;
const music=document.querySelector('#background-music');
let musicRequest=0;
function musicState(message){
 const playing=!music.paused&&!music.ended;
 audioButton.textContent=playing?'关闭声音':'开启声音';
 audioButton.setAttribute('aria-label',playing?'关闭声音':'开启声音');
 audioButton.setAttribute('aria-pressed',String(playing));
 audioStatus.textContent=message||(playing?'背景音乐循环播放':'背景音乐已关闭 · 再次开启从头播放');
}
music.volume=1;
music.addEventListener('playing',()=>musicState());
music.addEventListener('pause',()=>musicState());
music.addEventListener('error',()=>musicState('背景音乐加载失败，请重试'));
audioButton.onclick=async()=>{
 const request=++musicRequest;
 if(!music.paused){music.pause();music.currentTime=0;musicState();return;}
 audioButton.disabled=true;
 try{await music.play();if(request===musicRequest)musicState();}
 catch(_){if(request===musicRequest){music.pause();musicState('背景音乐播放失败，请点击重试');}}
 finally{if(request===musicRequest)audioButton.disabled=false;}
};
const timeline=new Timeline();
window.syncMetrics={videoPTS:0,audioPTS:0,videoAge:0,audioAge:0,resets:0,packets:0};
function now(){return performance.now()+clockOffset;}
function expireVideo(){
 image.hidden=true;image.removeAttribute('src');if(url)URL.revokeObjectURL(url);url=null;lastVideo=0;lastDisplayed=0;
 empty.hidden=false;status.textContent='10秒无新画面';
 document.querySelector('#empty h2').textContent=hasMedia?'已超过10秒没有新画面':'等待发布端';
 updated.textContent='等待新画面，收到后自动恢复';
}
function checkVideoTimeout(){
 if(lastDisplayed&&performance.now()-lastDisplayed>=10000)expireVideo();
 else if(lastDisplayed&&performance.now()-lastDisplayed>1000){
  updated.textContent='保留画面 · '+((performance.now()-lastDisplayed)/1000).toFixed(1)+'秒 · 等待新帧';
  status.textContent='等待更新 · 保留画面';
 }
}
function reset(reason='buffering',preserveDisplay=true){
 epoch++;timeline.reset();
 for(const p of pendingVideo)URL.revokeObjectURL(p.url);pendingVideo=[];
 if(!preserveDisplay)expireVideo();
 else if(!lastVideo){empty.hidden=false;if(!hasMedia)document.querySelector('#empty h2').textContent='等待发布端';}
 status.textContent=reason==='disconnected'?'重连中 · 保留上次画面':'缓冲中 · 保留上次画面';
 window.syncMetrics.resets++;
 checkVideoTimeout();
}
async function syncClock(){let best=Infinity;for(let i=0;i<5;i++){const a=performance.now();const r=await fetch('https://154.40.58.98:8449/clock',{cache:'no-store'});const data=await r.json(),b=performance.now();if(b-a<best){best=b-a;clockOffset=data.ms-(a+b)/2;}}}
function displayVideo(){
 let p=null;while(pendingVideo.length&&now()>=pendingVideo[0].stamp+300){if(p)URL.revokeObjectURL(p.url);p=pendingVideo.shift();}
 if(!p)return;const age=now()-p.stamp;
 if(age>950){URL.revokeObjectURL(p.url);return;}
 const previous=url,previousDisplay=lastDisplayed;url=p.url;image.src=url;image.hidden=false;empty.hidden=true;lastVideo=p.received??performance.now();lastDisplayed=performance.now();hasMedia=true;
 if(previous)setTimeout(()=>URL.revokeObjectURL(previous),100);
 status.textContent='直播中';updated.textContent='画面延迟约 '+Math.round(age)+' ms';window.syncMetrics.videoPTS=p.stamp;window.syncMetrics.videoAge=age;
}
function packet(data){
 const v=new DataView(data);if(data.byteLength<13)return;const kind=v.getUint8(0),stamp=v.getFloat64(1,false),seq=v.getUint32(9,false);
 if(kind!==1)return; // Forwarded PC/emulator PCM is deliberately never played.
 if(!timeline.accept(kind,stamp,seq,now()))return;
 if(kind===1){
 const received=performance.now();const next=URL.createObjectURL(new Blob([data.slice(13)],{type:'image/jpeg'})),e=epoch,pre=new Image();pre.onload=()=>{if(e!==epoch||now()-stamp>850){URL.revokeObjectURL(next);return;}if(pendingVideo.some(p=>p.stamp>=stamp)){URL.revokeObjectURL(next);return;}pendingVideo.push({url:next,stamp,received});if(pendingVideo.length>6)URL.revokeObjectURL(pendingVideo.shift().url);};pre.onerror=()=>{URL.revokeObjectURL(next);if(url)checkVideoTimeout();};pre.src=next;
 }
}
async function connect(){try{await syncClock();socket=new WebSocket('wss://154.40.58.98:8449/stream');socket.binaryType='arraybuffer';socket.onopen=()=>{retry=500;reset();};socket.onmessage=e=>typeof e.data==='string'?reset():packet(e.data);socket.onerror=()=>socket.close();socket.onclose=()=>{reset('disconnected');timer=setTimeout(connect,retry);retry=Math.min(5000,retry*2);};}catch(_){timer=setTimeout(connect,2000);}}
setInterval(()=>{displayVideo();checkVideoTimeout();},20);
window.addEventListener('pagehide',()=>{clearTimeout(timer);if(socket){socket.onclose=null;socket.close();}reset('pagehide',false);musicRequest++;music.pause();music.currentTime=0;audioButton.disabled=false;musicState();});
window.addEventListener('pageshow',e=>{if(e.persisted)connect();});
connect();
