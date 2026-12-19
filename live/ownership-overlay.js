'use strict';
// Adapted from user handoff e3c13bb8: native canvas and grid-spacing squares.
window.createOwnershipOverlay=function({wrapper,media,controls}){
 const canvas=document.createElement('canvas');canvas.className='ownership-canvas';
 Object.assign(canvas.style,{position:'absolute',pointerEvents:'none'});canvas.setAttribute('aria-hidden','true');wrapper.append(canvas);
 const toggle=document.createElement('input');toggle.type='checkbox';
 const label=document.createElement('label');label.append(toggle,' 显示地盘');
 const slider=document.createElement('input');slider.type='range';slider.min='5';slider.max='70';slider.value='22';slider.setAttribute('aria-label','地盘方块大小，格距百分比');
 const value=document.createElement('span'),note=document.createElement('span');note.className='ownership-note';
 controls.append(label,' 方块大小 ',slider,value,note);
 let snapshot=null;
 const integer=(v,a,b)=>Number.isSafeInteger(v)&&v>=a&&v<=b;
 function valid(d){
  if(!d||d.kind!=='go_ownership'||d.version!==1||typeof d.game_id!=='string'||!/^[A-Za-z0-9_.:-]{1,80}$/.test(d.game_id)||!integer(d.move_number,0,10000)||!Number.isFinite(d.source_ts_ms)||d.source_ts_ms<0||d.source_ts_ms>1e16)return false;
  const n=d.board_size,w=d.source_width,h=d.source_height,g=d.grid;
  return [9,19].includes(n)&&integer(w,1,16384)&&integer(h,1,16384)&&w*h<=64000000&&Array.isArray(g)&&g.length===4&&g.every(v=>integer(v,0,16383))&&g[0]<g[2]&&g[2]<w&&g[1]<g[3]&&g[3]<h&&Array.isArray(d.ownership)&&d.ownership.length===n*n&&d.ownership.every(v=>Number.isFinite(v)&&v>=-1&&v<=1)&&Array.isArray(d.stones)&&d.stones.length===n*n&&d.stones.every(v=>integer(v,0,2));
 }
 function draw(){
  value.textContent=slider.value+'%';note.textContent=snapshot?'黑■ / 白□ · 分析第'+snapshot.move_number+'手，可能滞后；估计地盘，不是死活确认':'等待地盘数据 · 估计地盘，不是死活确认';
  const w=wrapper.getBoundingClientRect(),m=media.getBoundingClientRect();
  if(!snapshot||!toggle.checked||media.hidden||!media.naturalWidth||!m.width||!m.height){canvas.style.display='none';return;}
  const {source_width:sw,source_height:sh,board_size:n,grid,ownership,stones}=snapshot;
  // Locate the actual contained JPEG first, then map original screenshot coordinates.
  const fit=Math.min(m.width/media.naturalWidth,m.height/media.naturalHeight);
  const width=media.naturalWidth*fit,height=media.naturalHeight*fit;
  Object.assign(canvas.style,{display:'block',width:width+'px',height:height+'px',left:(m.left-w.left+(m.width-width)/2+(wrapper.scrollLeft||0)-(wrapper.clientLeft||0))+'px',top:(m.top-w.top+(m.height-height)/2+(wrapper.scrollTop||0)-(wrapper.clientTop||0))+'px'});
  const dpr=Math.min(2,window.devicePixelRatio||1);canvas.width=Math.round(width*dpr);canvas.height=Math.round(height*dpr);
  const ctx=canvas.getContext('2d');if(!ctx)return;ctx.setTransform(dpr,0,0,dpr,0,0);
  const [x1,y1,x2,y2]=grid,dx=(x2-x1)/(n-1),dy=(y2-y1)/(n-1),sx=width/sw,sy=height/sh;
  const side=Math.min(dx*sx,dy*sy)*Math.min(70,Math.max(5,Number(slider.value)||22))/100;
  for(let r=0;r<n;r++)for(let c=0;c<n;c++){
   const i=r*n+c,v=ownership[i];if(stones[i]!==0||Math.abs(v)<=.35)continue;
   const x=(x1+c*dx)*sx,y=(y1+r*dy)*sy;ctx.fillStyle=v>0?'#111':'#fff';ctx.fillRect(x-side/2,y-side/2,side,side);
   if(v<0){ctx.strokeStyle='#555';ctx.lineWidth=1;ctx.strokeRect(x-side/2,y-side/2,side,side);}
  }
 }
 function update(d){snapshot=valid(d)?d:null;draw();}
 const observer=new ResizeObserver(draw);observer.observe(wrapper);observer.observe(media);
 media.addEventListener('load',draw);toggle.addEventListener('change',draw);slider.addEventListener('input',draw);draw();
 return {update,draw,toggle,canvas,destroy(){observer.disconnect();media.removeEventListener('load',draw);toggle.removeEventListener('change',draw);slider.removeEventListener('input',draw);canvas.remove();label.remove();slider.remove();value.remove();note.remove();}};
};
