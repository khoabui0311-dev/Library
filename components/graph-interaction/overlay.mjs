// KPA experimental DOM adapter; SciPlotStudio architecture reference (MIT, Lê Hoài Phong).
import {hitTest, cssPointToImage, dragExceeded, anchorFromBox} from './geometry.mjs';

// Contract: stage is position:relative; image is display:block, width:100%, no border/padding;
// layer is absolute inset:0, no border/padding. Caller owns graph state and rendering.
export function attachOverlay({stage, image, layer, onEdit, onMove, onSelect=()=>{}}) {
  let packet=null, pending=null, serial=0, drag=null, disposed=false;
  const ghost=document.createElement('div');
  Object.assign(ghost.style,{position:'absolute',border:'1px dashed #2878a8',boxSizing:'border-box',pointerEvents:'none',display:'none'});
  layer.append(ghost);
  layer.style.touchAction='none';
  const rect=()=>image.getBoundingClientRect();
  const pos=e=>({x:e.clientX,y:e.clientY});
  function local(e) {
    const r=rect();
    return cssPointToImage(pos(e),{x:r.left,y:r.top},r.width/packet.width,r.height/packet.height);
  }
  function draw(box, delta={x:0,y:0}) {
    const r=rect(), s=layer.getBoundingClientRect(), sx=r.width/packet.width, sy=r.height/packet.height;
    Object.assign(ghost.style,{display:'block',left:r.left-s.left+(box[0]+delta.x)*sx+'px',top:r.top-s.top+(box[1]+delta.y)*sy+'px',width:(box[2]-box[0])*sx+'px',height:(box[3]-box[1])*sy+'px'});
  }
  function cancel() {
    const d=drag; drag=null; ghost.style.display='none';
    if(d&&layer.hasPointerCapture(d.pointerId))layer.releasePointerCapture(d.pointerId);
  }
  async function show(next, canCommit=()=>true) {
    if(disposed)throw Error('Disposed overlay');
    if(!next||typeof next.graph_id!=='string'||!Number.isInteger(next.revision)||next.revision<0||!Number.isInteger(next.width)||!Number.isInteger(next.height)||next.width<=0||next.height<=0||!Array.isArray(next.axes)||!Array.isArray(next.hits))throw Error('Invalid render packet');
    const latest=pending||packet;
    if(latest&&(next.graph_id!==latest.graph_id||next.revision<latest.revision))return false;
    hitTest({x:-1,y:-1},next.hits);
    const ticket=++serial; pending=next;
    const src='data:image/png;base64,'+next.png;
    try {
      const decoded=new Image(); decoded.src=src; await decoded.decode();
      if(ticket!==serial||disposed||!canCommit())return false;
      if(decoded.naturalWidth!==next.width||decoded.naturalHeight!==next.height)throw Error('Image geometry mismatch');
      cancel(); image.src=src; packet=next; return true;
    } finally {if(ticket===serial)pending=null;}
  }
  function down(e) {
    if(!packet||drag||e.button!==0||!e.isPrimary)return;
    const p=local(e); let h=hitTest(p,packet.hits); onSelect(h,packet);
    if(h&&['legend_entry','series-label'].includes(h.kind)){
      h=hitTest(p,packet.hits.filter(x=>x.kind==='legend'&&x.panel_id===h.panel_id));
    }
    if(!h||!['legend','text'].includes(h.kind))return;
    // A clipped box no longer identifies the real upper-left anchor.
    if(h.box[0]<=0||h.box[1]<=0||h.box[2]>=packet.width||h.box[3]>=packet.height)return;
    const a=packet.axes.find(a=>a.id===h.panel_id);
    if(!a)return;
    drag={h,a,start:pos(e),local:local(e),pointerId:e.pointerId,packet,moved:false};
    layer.setPointerCapture(e.pointerId);
  }
  function move(e) {
    if(!drag||drag.pointerId!==e.pointerId)return;
    if(!drag.moved&&!dragExceeded(drag.start,pos(e)))return;
    drag.moved=true;
    const p=local(e); draw(drag.h.box,{x:p.x-drag.local.x,y:p.y-drag.local.y});
  }
  function up(e) {
    if(!drag||drag.pointerId!==e.pointerId)return;
    const d=drag, p=local(e); cancel();
    if(!d.moved||d.packet!==packet)return;
    const anchor=anchorFromBox(d.h.box,d.a.box,{x:p.x-d.local.x,y:p.y-d.local.y});
    onMove({graph_id:packet.graph_id,base_revision:packet.revision,object_id:d.h.id,panel_id:d.h.panel_id,kind:d.h.kind,anchor});
  }
  function dbl(e) {if(packet&&!drag){const h=hitTest(local(e),packet.hits);if(h)onEdit(h,packet);}}
  function key(e) {if(e.key==='Escape'&&drag){e.preventDefault();cancel();}}
  function pointerCancel(e){if(drag&&e.pointerId===drag.pointerId)cancel();}
  // Chromium may start native drag-and-drop on the layer (e.g. after a double-click selection);
  // that fires pointercancel and silently aborts the object move.
  function nativeDrag(e){e.preventDefault();}
  const listeners=[['pointerdown',down],['pointermove',move],['pointerup',up],['pointercancel',pointerCancel],['lostpointercapture',pointerCancel],['dblclick',dbl],['dragstart',nativeDrag]];
  listeners.forEach(([type,fn])=>layer.addEventListener(type,fn));
  document.addEventListener('keydown',key);
  return {show, cancel, current:()=>packet, editById(id){if(!packet)return false;const h=packet.hits.find(h=>h.id===id);if(!h)return false;onEdit(h,packet);return true;}, dispose(){disposed=true;serial++;cancel();listeners.forEach(([type,fn])=>layer.removeEventListener(type,fn));document.removeEventListener('keydown',key);ghost.remove();}};
}
