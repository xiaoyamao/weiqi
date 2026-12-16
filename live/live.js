'use strict';
const image=document.querySelector('#screen'),empty=document.querySelector('#empty'),status=document.querySelector('#status'),updated=document.querySelector('#updated'),audioButton=document.querySelector('#sound'),audioStatus=document.querySelector('#audio-status');
let socket,url=null,audioContext=null,audioEnabled=false,scheduled=new Set(),pendingVideo=[],clockOffset=0,retry=500,timer,lastVideo=0,lastAudio=0,epoch=0,hasMedia=false;
const timeline=new Timeline();
window.syncMetrics={videoPTS:0,audioPTS:0,videoAge:0,audioAge:0,resets:0,packets:0};
function now(){return performance.now()+clockOffset;}
function expireVideo(){
 image.hidden=true;image.removeAttribute('src');if(url)URL.revokeObjectURL(url);url=null;lastVideo=0;
 // Keep viewer stage mounted; expired pixels are blank, not a new offline session.
 empty.hidden=hasMedia;status.textContent=hasMedia?'已连接 · 低帧率/缓冲中':'已连接 · 等待发布';
 document.querySelector('#empty h2').textContent=hasMedia?'等待新画面':'等待发布端';
 updated.textContent='旧画面已过期清除，等待新帧';
}
function reset(reason='buffering'){
 epoch++;timeline.reset();for(const n of scheduled){try{n.stop();}catch(_){}}scheduled.clear();
 for(const p of pendingVideo)URL.revokeObjectURL(p.url);pendingVideo=[];
 expireVideo();
 if(reason==='disconnected'){empty.hidden=false;document.querySelector('#empty h2').textContent='连接已断开';status.textContent='连接断开 · 重连中';}
 lastVideo=lastAudio=0;audioStatus.textContent='暂无音频';window.syncMetrics.resets++;
}
async function syncClock(){let best=Infinity;for(let i=0;i<5;i++){const a=performance.now();const r=await fetch('https://154.40.58.98:8449/clock',{cache:'no-store'});const data=await r.json(),b=performance.now();if(b-a<best){best=b-a;clockOffset=data.ms-(a+b)/2;}}}
audioButton.onclick=async()=>{
 audioEnabled=!audioEnabled;reset();
 if(audioEnabled){audioContext=audioContext||new AudioContext({sampleRate:48000});await audioContext.resume();}
 else if(audioContext)await audioContext.suspend();
 audioButton.textContent=audioEnabled?'关闭声音':'开启声音';audioButton.setAttribute('aria-pressed',String(audioEnabled));
};
function displayVideo(){
 let p=null;while(pendingVideo.length&&now()>=pendingVideo[0].stamp+300){if(p)URL.revokeObjectURL(p.url);p=pendingVideo.shift();}
 if(!p)return;const age=now()-p.stamp;
 if(age>950){URL.revokeObjectURL(p.url);expireVideo();return;}
 if(url)URL.revokeObjectURL(url);url=p.url;image.src=url;image.hidden=false;empty.hidden=true;lastVideo=now();hasMedia=true;
 status.textContent='直播中';updated.textContent='画面延迟约 '+Math.round(age)+' ms';window.syncMetrics.videoPTS=p.stamp;window.syncMetrics.videoAge=age;
}
function packet(data){
 const v=new DataView(data);if(data.byteLength<13)return;const kind=v.getUint8(0),stamp=v.getFloat64(1,false),seq=v.getUint32(9,false);
 if(!timeline.accept(kind,stamp,seq,now()))return;
 if(kind===1){
 const next=URL.createObjectURL(new Blob([data.slice(13)],{type:'image/jpeg'})),e=epoch,pre=new Image();pre.onload=()=>{if(e!==epoch||now()-stamp>850){URL.revokeObjectURL(next);return;}if(pendingVideo.some(p=>p.stamp>=stamp)){URL.revokeObjectURL(next);return;}pendingVideo.push({url:next,stamp});if(pendingVideo.length>6)URL.revokeObjectURL(pendingVideo.shift().url);};pre.src=next;
 }else if(kind===2&&data.byteLength===19213){
 lastAudio=now();audioStatus.textContent=audioEnabled?'音频同步播放':'音频可用 · 已静音';
 if(!audioEnabled||!audioContext||audioContext.state!=='running')return;
 const delay=timeline.due(stamp,now())/1000;
 if(now()-stamp>650||scheduled.size>5){reset();return;}
 const buffer=audioContext.createBuffer(2,4800,48000);for(let c=0;c<2;c++){const a=buffer.getChannelData(c);for(let i=0;i<4800;i++)a[i]=v.getInt16(13+i*4+c*2,true)/32768;}
 const source=audioContext.createBufferSource();source.buffer=buffer;source.connect(audioContext.destination);source.start(audioContext.currentTime+delay);scheduled.add(source);
 const e=epoch;setTimeout(()=>{if(e===epoch){window.syncMetrics.audioPTS=stamp;window.syncMetrics.audioAge=now()-stamp;window.syncMetrics.packets++;}},delay*1000);
 source.onended=()=>scheduled.delete(source);
 }
}
async function connect(){try{await syncClock();socket=new WebSocket('wss://154.40.58.98:8449/stream');socket.binaryType='arraybuffer';socket.onopen=()=>{retry=500;reset();};socket.onmessage=e=>typeof e.data==='string'?reset():packet(e.data);socket.onerror=()=>socket.close();socket.onclose=()=>{reset('disconnected');timer=setTimeout(connect,retry);retry=Math.min(5000,retry*2);};}catch(_){timer=setTimeout(connect,2000);}}
setInterval(()=>{displayVideo();if(lastVideo&&now()-window.syncMetrics.videoPTS>950)expireVideo();if(lastAudio&&now()-lastAudio>700&&scheduled.size){reset();}},20);
window.addEventListener('pagehide',()=>{clearTimeout(timer);if(socket){socket.onclose=null;socket.close();}reset();});
window.addEventListener('pageshow',e=>{if(e.persisted)connect();});
connect();
