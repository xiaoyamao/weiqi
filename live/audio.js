'use strict';
const audioButton=document.querySelector('#sound'), audioStatus=document.querySelector('#audio-status');
let audioContext=null, audioSocket=null, audioRetry=1000, audioTimer, playAt=0, audioEnabled=false, audioLast=0, scheduled=new Set();
function resetAudio(){
  for(const node of scheduled){try{node.stop();}catch(_){}}
  scheduled.clear();playAt=0;audioLast=0;audioStatus.textContent='暂无音频';
}
audioButton.addEventListener('click',async()=>{
  audioEnabled=!audioEnabled;
  if(audioEnabled){
    audioContext=audioContext||new AudioContext({sampleRate:48000});await audioContext.resume();
    audioButton.textContent='关闭声音';audioButton.setAttribute('aria-pressed','true');
  }else{resetAudio();if(audioContext)await audioContext.suspend();audioButton.textContent='开启声音';audioButton.setAttribute('aria-pressed','false');}
});
function connectAudio(){
  audioSocket=new WebSocket('wss://154.40.58.98:8449/listen');audioSocket.binaryType='arraybuffer';
  audioSocket.onopen=()=>{audioRetry=1000;};
  audioSocket.onmessage=event=>{
    if(typeof event.data==='string'){resetAudio();return;}
    const packet=event.data;if(packet.byteLength!==19208)return;
    const view=new DataView(packet),stamp=view.getFloat64(0,false);
    audioLast=Date.now();audioStatus.textContent=audioEnabled?'音频接收中':'音频可用 · 已静音';
    // Timestamp rejects stale packets; clocks should be synchronized on publisher PC.
    if(Math.abs(Date.now()-stamp)>5000||!audioEnabled||!audioContext)return;
    if(playAt-audioContext.currentTime>.35)resetAudio();
    const buffer=audioContext.createBuffer(2,4800,48000);
    for(let channel=0;channel<2;channel++){
      const samples=buffer.getChannelData(channel);
      for(let i=0;i<4800;i++)samples[i]=view.getInt16(8+i*4+channel*2,true)/32768;
    }
    const source=audioContext.createBufferSource();source.buffer=buffer;source.connect(audioContext.destination);
    playAt=Math.max(playAt,audioContext.currentTime+.08);source.start(playAt);playAt+=.1;
    scheduled.add(source);source.onended=()=>scheduled.delete(source);
    document.documentElement.dataset.audioPackets=String(Number(document.documentElement.dataset.audioPackets||0)+1);
  };
  audioSocket.onerror=()=>audioSocket.close();
  audioSocket.onclose=()=>{resetAudio();audioTimer=setTimeout(connectAudio,audioRetry);audioRetry=Math.min(15000,audioRetry*2);};
}
setInterval(()=>{if(audioLast&&Date.now()-audioLast>1000)resetAudio();},250);
window.addEventListener('relayoffline',resetAudio);
window.addEventListener('pagehide',()=>{clearTimeout(audioTimer);if(audioSocket){audioSocket.onclose=null;audioSocket.close();}resetAudio();if(audioContext)audioContext.suspend();});
window.addEventListener('pageshow',e=>{if(e.persisted)connectAudio();});
connectAudio();
