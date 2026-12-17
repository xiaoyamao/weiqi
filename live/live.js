'use strict';
const image=document.querySelector('#screen'),empty=document.querySelector('#empty'),status=document.querySelector('#status'),updated=document.querySelector('#updated'),audioButton=document.querySelector('#sound'),audioStatus=document.querySelector('#audio-status');
let socket,url=null,pendingVideo=[],clockOffset=0,retry=500,timer,lastVideo=0,lastDisplayed=0,epoch=0,hasMedia=false;
const music=document.querySelector('#background-music');
let musicRequest=0,musicPlaying=false,musicMessage='背景音乐已关闭 · 点击开启';
const diagnostics=document.querySelector('#music-diagnostics');
function musicState(message){
 if(message)musicMessage=message;
 const active=!music.paused&&!music.ended;
 audioButton.textContent=active?'关闭声音':'开启声音';
 audioButton.setAttribute('aria-label',active?'关闭声音':'开启声音');
 audioButton.setAttribute('aria-pressed',String(active));
 audioStatus.textContent=musicMessage;
 diagnostics.textContent='背景音乐 · '+(musicPlaying&&!music.paused?'正在输出媒体':'未确认播放')+' · '+music.currentTime.toFixed(1)+'秒 · '+(music.muted?'已静音':'音量'+Math.round(music.volume*100)+'%')+' · ready '+music.readyState+'/network '+music.networkState;
}
music.volume=1;music.muted=false;
music.addEventListener('loadstart',()=>{musicPlaying=false;musicState('正在加载背景音乐…');});
music.addEventListener('waiting',()=>{musicPlaying=false;musicState('背景音乐缓冲中…');});
music.addEventListener('stalled',()=>musicState('音乐网络加载停滞，可单独打开音频重试'));
music.addEventListener('playing',()=>{musicPlaying=true;musicState('背景音乐循环播放');});
music.addEventListener('pause',()=>{musicPlaying=false;musicState('背景音乐已关闭 · 再次开启从头播放');if(music.currentTime)music.currentTime=0;});
music.addEventListener('volumechange',()=>musicState());
music.addEventListener('timeupdate',()=>musicState());
music.addEventListener('error',()=>{musicPlaying=false;musicState('背景音乐加载失败 · 错误码 '+(music.error?.code||0)+' · 请单独打开音频重试');});
audioButton.onclick=async()=>{
 const request=++musicRequest;
 if(!music.paused){music.pause();music.currentTime=0;musicState();return;}
 music.muted=false;music.volume=1;
 if(music.error)music.load();
 musicState('正在请求播放背景音乐…');
 try{await music.play();if(request===musicRequest&&musicPlaying)musicState('背景音乐循环播放');}
 catch(error){if(request===musicRequest){music.pause();musicPlaying=false;musicState('背景音乐播放失败 · '+error.name+' · 请点击重试或使用播放器');}}
};
// Read existing connection metadata only; never open a socket for counting.
const viewerCount=document.querySelector('#viewers');
let viewerTimer,viewerRequest=null,viewerPollActive=true;
async function pollViewers(){
 if(document.hidden||!viewerPollActive||viewerRequest)return;
 clearTimeout(viewerTimer);
 const controller=new AbortController();viewerRequest=controller;
 const timeout=setTimeout(()=>controller.abort(),5000);
 try{
  const response=await fetch('https://154.40.58.98:8449/health',{cache:'no-store',credentials:'omit',signal:controller.signal});
  if(!response.ok)throw new Error('health unavailable');
  const data=await response.json();
  if(!controller.signal.aborted&&Number.isSafeInteger(data.viewers)&&data.viewers>=0){
   const text='当前在线：'+data.viewers;
   if(viewerCount.textContent!==text){viewerCount.textContent=text;viewerCount.setAttribute('aria-label',text+'；按观看连接数统计，非去重人数');}
  }
 }catch(_){/* Retain the last known count, including unknown before first success. */}
 finally{
  clearTimeout(timeout);viewerRequest=null;
  if(viewerPollActive&&!document.hidden)viewerTimer=setTimeout(pollViewers,15000);
 }
}
function pauseViewerCount(){clearTimeout(viewerTimer);if(viewerRequest)viewerRequest.abort();}
document.addEventListener('visibilitychange',()=>{if(document.hidden)pauseViewerCount();else pollViewers();});
window.addEventListener('pagehide',()=>{viewerPollActive=false;pauseViewerCount();});
window.addEventListener('pageshow',e=>{if(e.persisted){viewerPollActive=true;pollViewers();}});
pollViewers();
// Decode serially in arrival order; a bounded overload slot keeps memory finite.
let decoding=false;const MAX_PENDING_VIDEO=16;
window.syncMetrics={videoPTS:0,audioPTS:0,videoAge:0,audioAge:0,resets:0,packets:0};
function now(){return performance.now()+clockOffset;}
function formatLatency(ms){return ms<1000?Math.min(999,Math.max(0,Math.round(ms)))+'ms':(ms/1000).toFixed(1)+'s';}
function expireVideo(){
 image.hidden=true;image.removeAttribute('src');if(url)URL.revokeObjectURL(url);url=null;lastVideo=0;lastDisplayed=0;
 empty.hidden=false;status.textContent='30秒无新画面';
 document.querySelector('#empty h2').textContent=hasMedia?'已超过30秒没有新画面':'等待发布端';
 updated.textContent='—';
}
function checkVideoTimeout(){
 if(lastDisplayed&&performance.now()-lastDisplayed>=30000)expireVideo();
 else if(lastDisplayed&&performance.now()-lastDisplayed>1000){
  status.textContent='直播中';
 }
}
function reset(reason='buffering',preserveDisplay=true){
 if(!preserveDisplay){epoch++;pendingVideo=[];}
 if(!preserveDisplay)expireVideo();
 else if(!lastVideo){empty.hidden=false;if(!hasMedia)document.querySelector('#empty h2').textContent='等待发布端';}
 status.textContent=lastDisplayed?'直播中':(reason==='disconnected'?'未开始':'连接中');
 window.syncMetrics.resets++;
 checkVideoTimeout();
}
// Optional clock mapping is diagnostic only: connection/rendering never waits for it.
async function syncClock(){try{const a=performance.now();const r=await fetch('https://154.40.58.98:8449/clock',{cache:'no-store',signal:AbortSignal.timeout(5000)});const data=await r.json(),b=performance.now();if(Number.isFinite(data.ms))clockOffset=data.ms-(a+b)/2;}catch(_){}}
function displayVideo(){
 if(decoding||!pendingVideo.length)return;
 const p=pendingVideo.shift(),e=epoch,pre=new Image();
 const next=URL.createObjectURL(new Blob([p.data],{type:'image/jpeg'}));decoding=true;
 const done=()=>{decoding=false;displayVideo();};
 pre.onload=()=>{
  if(e!==epoch||pre.naturalWidth>1280||pre.naturalHeight>1280||!pre.naturalWidth){URL.revokeObjectURL(next);done();return;}
  const previous=url;url=next;image.src=url;image.hidden=false;empty.hidden=true;
  lastVideo=p.received;lastDisplayed=performance.now();hasMedia=true;
  if(previous)URL.revokeObjectURL(previous);
  const age=Math.max(0,now()-p.stamp);
  status.textContent='直播中';updated.textContent=formatLatency(age);
  window.syncMetrics.videoPTS=p.stamp;window.syncMetrics.videoAge=age;window.syncMetrics.packets++;
  done();
 };
 pre.onerror=()=>{URL.revokeObjectURL(next);done();};pre.src=next;
}
function packet(data){
 if(!(data instanceof ArrayBuffer)||data.byteLength<13||data.byteLength>1000013)return;
 const v=new DataView(data),kind=v.getUint8(0),stamp=v.getFloat64(1,false);
 if(kind!==1||!Number.isFinite(stamp))return; // PCM remains disabled; timestamps never gate video.
 const p={data:data.slice(13),stamp,received:performance.now()};
 // Normal arrivals all render. Only sustained decode overload replaces the final waiting slot.
 if(pendingVideo.length>=MAX_PENDING_VIDEO)pendingVideo[pendingVideo.length-1]=p;
 else pendingVideo.push(p);
 displayVideo();
}
async function connect(){try{socket=new WebSocket('wss://154.40.58.98:8449/stream');socket.binaryType='arraybuffer';socket.onopen=()=>{retry=500;reset();};socket.onmessage=e=>typeof e.data==='string'?reset():packet(e.data);socket.onerror=()=>socket.close();socket.onclose=()=>{reset('disconnected');timer=setTimeout(connect,retry);retry=Math.min(5000,retry*2);};}catch(_){timer=setTimeout(connect,2000);}}
setInterval(checkVideoTimeout,100);
syncClock();
window.addEventListener('pagehide',()=>{clearTimeout(timer);if(socket){socket.onclose=null;socket.close();}reset('pagehide',false);musicRequest++;music.pause();music.currentTime=0;audioButton.disabled=false;musicState();});
window.addEventListener('pageshow',e=>{if(e.persisted)connect();});
connect();
