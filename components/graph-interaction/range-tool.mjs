// KPA shared horizontal range gesture; uses existing geometry, never runs a fit.
import {axisValueAtFraction, dragExceeded} from './geometry.mjs';

export function rangeIntent(packet, panelId, startX, endX, mode, seriesId=null) {
  const a=packet.axes.find(a=>a.id===panelId);
  if(packet.axes.length!==1||panelId!=='panel-1'||!a||!['zoom','analysis'].includes(mode)||![startX,endX].every(Number.isFinite)||startX===endX)throw new RangeError('Invalid range gesture');
  const [l,,r]=a.box;
  if(startX<l||startX>r||endX<l||endX>r||r<=l)throw new RangeError('Range outside plot');
  const v=[startX,endX].sort((a,b)=>a-b).map(x=>axisValueAtFraction((x-l)/(r-l),a.x));
  const base={graph_id:packet.graph_id,base_revision:packet.revision};
  if(mode==='zoom')return {...base,kind:'axis-domain',object_id:'x',value:{limits:v,scale:a.x.scale}};
  if(!seriesId||!packet.series.some(s=>s.id===seriesId)||typeof packet.data_sha256!=='string')throw new Error('Select one series and a data revision');
  return {...base,kind:'analysis-range',panel_id:panelId,series_id:seriesId,data_sha256:packet.data_sha256,bounds:v.sort((a,b)=>a-b)};
}

// Capture phase gives a range gesture exclusive ownership, without replacing the
// normal overlay for picking/editing/dragging. Cancellation emits no command.
export function attachRangeTool({layer,image,current,mode,seriesId,onIntent,onError=()=>{}}) {
  let drag=null;
  const band=document.createElement('div');
  Object.assign(band.style,{position:'absolute',background:'rgba(40,120,168,.14)',border:'1px dashed #2878a8',pointerEvents:'none',boxSizing:'border-box',display:'none'});
  layer.append(band);
  const css=e=>({x:e.clientX,y:e.clientY});
  function stop(e){e.preventDefault();e.stopImmediatePropagation()}
  function cancel(){const d=drag;drag=null;band.style.display='none';if(d&&layer.hasPointerCapture(d.id))layer.releasePointerCapture(d.id)}
  function down(e){
    const m=mode();if(!['zoom','analysis'].includes(m)||!e.isPrimary||e.button!==0)return;
    stop(e);cancel();const p=current();if(!p)return;
    const rect=image.getBoundingClientRect(),lr=layer.getBoundingClientRect();
    if(rect.width<=0||rect.height<=0)return;
    const x=(e.clientX-rect.left)*p.width/rect.width,y=(e.clientY-rect.top)*p.height/rect.height;
    const a=p.axes.find(a=>x>=a.box[0]&&x<=a.box[2]&&y>=a.box[1]&&y<=a.box[3]);if(!a)return;
    drag={id:e.pointerId,p,a,m,series:seriesId(),rect,lr,x,start:css(e)};layer.setPointerCapture(e.pointerId);
  }
  function valid(d){const r=image.getBoundingClientRect();return current()===d.p&&mode()===d.m&&seriesId()===d.series&&['left','top','width','height'].every(k=>Math.abs(r[k]-d.rect[k])<.5)}
  function endX(d,e){return Math.max(d.a.box[0],Math.min(d.a.box[2],(e.clientX-d.rect.left)*d.p.width/d.rect.width))}
  function move(e){if(!drag||drag.id!==e.pointerId)return;stop(e);const d=drag;if(!valid(d)){cancel();return}if(!dragExceeded(d.start,css(e)))return;
    const x=endX(d,e),sx=d.rect.width/d.p.width,sy=d.rect.height/d.p.height;
    Object.assign(band.style,{display:'block',left:d.rect.left-d.lr.left+Math.min(d.x,x)*sx+'px',top:d.rect.top-d.lr.top+d.a.box[1]*sy+'px',width:Math.abs(x-d.x)*sx+'px',height:(d.a.box[3]-d.a.box[1])*sy+'px'});
  }
  function up(e){if(!drag||drag.id!==e.pointerId)return;stop(e);const d=drag,ok=valid(d)&&dragExceeded(d.start,css(e));const x=endX(d,e);cancel();if(!ok||x===d.x)return;try{onIntent(rangeIntent(d.p,d.a.id,d.x,x,d.m,d.series))}catch(err){onError(err)}}
  function abort(e){if(drag&&drag.id===e.pointerId)cancel()}
  function key(e){if(e.key==='Escape'&&drag){e.preventDefault();cancel()}}
  function suppress(e){if(['zoom','analysis'].includes(mode()))stop(e)}
  const listeners=[['pointerdown',down],['pointermove',move],['pointerup',up],['pointercancel',abort],['lostpointercapture',abort],['click',suppress],['dblclick',suppress]];
  listeners.forEach(([n,f])=>layer.addEventListener(n,f,true));document.addEventListener('keydown',key);
  return {cancel,dispose(){cancel();listeners.forEach(([n,f])=>layer.removeEventListener(n,f,true));document.removeEventListener('keydown',key);band.remove()}};
}
