'use strict';
const image=document.querySelector('#screen'), empty=document.querySelector('#empty'), status=document.querySelector('#status'), updated=document.querySelector('#updated');
let socket, url=null, last=0, retry=1000, timer, generation=0;
function clear(label='未开播'){
  generation++; window.dispatchEvent(new Event('relayoffline')); image.hidden=true; image.removeAttribute('src');
  if(url){URL.revokeObjectURL(url);url=null;}
  empty.hidden=false; status.textContent=label;status.classList.remove('online');last=0;
}
function connect(){
  socket=new WebSocket('wss://154.40.58.98:8449/view');socket.binaryType='blob';
  socket.onopen=()=>{retry=1000;status.textContent='已连接 · 等待画面';};
  socket.onmessage=event=>{
    if(typeof event.data==='string'){clear();return;}
    const next=URL.createObjectURL(event.data), stamp=++generation;
    const preload=new Image();
    preload.onload=()=>{
      if(stamp!==generation){URL.revokeObjectURL(next);return;}
      if(url)URL.revokeObjectURL(url);url=next;image.src=next;image.hidden=false;empty.hidden=true;
      last=Date.now();updated.textContent='最近画面 '+new Date(last).toLocaleTimeString();status.textContent='直播中';status.classList.add('online');
    };
    preload.onerror=()=>URL.revokeObjectURL(next);preload.src=next;
  };
  socket.onerror=()=>socket.close();
  socket.onclose=()=>{clear('连接断开 · 重连中');clearTimeout(timer);timer=setTimeout(connect,retry);retry=Math.min(15000,retry*2);};
}
setInterval(()=>{if(last&&Date.now()-last>5000)clear('画面超时 · 已清除');},500);
window.addEventListener('pagehide',()=>{clearTimeout(timer);if(socket){socket.onclose=null;socket.close();}clear();});
window.addEventListener('pageshow',event=>{if(event.persisted)connect();});
connect();
