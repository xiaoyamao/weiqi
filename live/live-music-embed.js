/* Live-only host bridge. Playback stays in the canonical /music/ application. */
'use strict';
(() => {
 const host=document.querySelector('[data-live-music]');
 if(!host)return;
 const frame=host.querySelector('iframe'),current=host.querySelector('.music-current');
 host.addEventListener('toggle',()=>{
  if(host.open&&!frame.hasAttribute('src'))frame.src='https://xiaoyamao.github.io/music/?embed=1';
 });
 window.addEventListener('message',event=>{
  if(event.origin!=='https://xiaoyamao.github.io'||event.source!==frame.contentWindow)return;
  if(event.data?.type==='music-current-title'&&typeof event.data.title==='string')current.textContent=event.data.title.slice(0,200)||'展开听歌';
 });
})();
