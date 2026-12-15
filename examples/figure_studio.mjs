import {attachRangeTool} from './range-tool.mjs';
import {attachOverlay} from './overlay.mjs';
import {hitTest,cssPointToImage,imagePointToData} from './geometry.mjs';
import {nearestCurve} from './curve-picking.mjs';
const $=id=>document.getElementById(id);
let draft=null,busy=false;
const status=s=>{$('status').textContent=s};
const current=()=>controller.current();
function revisionStatus(p){status(`Revision ${p.revision} · data ${p.data_sha256.slice(0,12)}`);}
function coords(e,p){const r=$('plot').getBoundingClientRect();return cssPointToImage({x:e.clientX,y:e.clientY},{x:r.left,y:r.top},r.width/p.width,r.height/p.height);}
function pick(e,p,mode){const q=coords(e,p),r=$('plot').getBoundingClientRect(),sx=r.width/p.width,sy=r.height/p.height;
  return nearestCurve({x:q.x*sx,y:q.y*sy},p.series.map(s=>({...s,points:s.points.map(v=>v?{...v,x:v.x*sx,y:v.y*sy}:null)})),{mode,radius:8});}
function close(){draft=null;$('editor').hidden=true;}
function option(value,label){const o=document.createElement('option');o.value=value;o.textContent=label;return o;}
function refreshTargets(p){const sel=$('target');const prev=sel.value;sel.replaceChildren(option('title|title','Title'));
  for(const key of Object.keys(p.presentation.axes)){sel.append(option('axis-label|'+key,key.toUpperCase()+' label'),option('axis-domain|'+key,key.toUpperCase()+' range / scale'));}
  for(const s of p.presentation.series)sel.append(option('series|'+s.id,'Curve: '+s.label+' ['+s.id+']'));
  if([...sel.options].some(o=>o.value===prev))sel.value=prev;
  const target=$('seriesTarget'), old=target.value;target.replaceChildren(...p.presentation.series.map(s=>option(s.id,s.label)));if([...target.options].some(o=>o.value===old))target.value=old;
}
function lock(flag){busy=flag;for(const id of ['undo','redo','target','editObject','apply','cancel','tool','seriesTarget'])$(id).disabled=flag;$('overlay').style.pointerEvents=flag?'none':'';}
async function send(c){if(busy)return;lock(true);controller.cancel();try{
  const r=await fetch('/edit',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(c)});const p=await r.json();if(!r.ok)throw Error(p.error||'Request failed');
  if(await controller.show(p)){refreshTargets(p);revisionStatus(p);$('selectionReview').textContent='';close();}
}catch(e){status(String(e));}finally{lock(false);}}
function command(kind,object_id,value,p=current()){return {graph_id:p.graph_id,base_revision:p.revision,kind,object_id,value};}
function field(label,id,value,type='text',opts=null){const wrap=document.createElement('label');wrap.textContent=label;const el=document.createElement(opts?'select':'input');el.id=id;if(opts)for(const [v,t] of opts)el.append(option(v,t));else{el.type=type;if(type==='number')el.step='any';}el.value=value;el.required=true;wrap.append(el);$('fields').append(wrap);return el;}
function open(kind,key,p){if(busy)return;const data=p.presentation;draft={kind,key,p};$('fields').replaceChildren();$('editor').hidden=false;$('editTitle').textContent=`Edit ${key}`;
  if(kind==='axis-domain'){const a=data.axes[key];field('From','low',a.limits[0],'number');field('To','high',a.limits[1],'number');field('Scale','scale',a.scale,'text',[['linear','Linear'],['log','Logarithmic']]);}
  else if(kind==='series'){const s=data.series.find(s=>s.id===key);if(!s){close();return;}
    const prop=field('Property','property','label','text',[['label','Label'],['color','Color'],['linewidth','Line width (pt)'],['linestyle','Line style']]);
    function draw(){while($('fields').children.length>1)$('fields').lastChild.remove();const k=prop.value;field(k,'value',s[k],k==='color'?'color':k==='linewidth'?'number':'text',k==='linestyle'?[['-','Solid'],['--','Dashed'],['-.','Dash-dot'],[':','Dotted']]:null);}
    prop.onchange=draw;draw();}
  else field('Label','value',kind==='title'?data.title:data.axes[key].label);
  $('fields').querySelector('input,select').focus();
}
function editHit(h,p){if(busy)return;if(h.kind==='axis-label'||h.kind==='title')open(h.kind,h.object_id,p);
  else if(['xaxis','yaxis','y2axis'].includes(h.kind))open('axis-domain',h.object_id,p);
  else if(h.kind==='series-label')open('series',h.object_id,p);}
const controller=attachOverlay({stage:$('stage'),image:$('plot'),layer:$('overlay'),onEdit:editHit,onMove:send});
async function propose(intent){
  if(intent.kind==='axis-domain'){await send(intent);return;}
  if(busy)return;lock(true);$('selectionReview').textContent='';
  try{const r=await fetch('/selection',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(intent)});const result=await r.json();if(!r.ok)throw Error(result.error);
    $('selectionReview').textContent=`Analysis proposal: ${result.series_id} · ${result.row_ids.length} measured rows · ${result.runs.length} acquisition run(s) · no fit executed. ${result.warnings.join('; ')}`;
  }catch(e){status(String(e))}finally{lock(false)}
}
const rangeTool=attachRangeTool({layer:$('overlay'),image:$('plot'),current,mode:()=>$('tool').value,seriesId:()=>$('seriesTarget').value,onIntent:propose,onError:e=>status(String(e))});
$('tool').onchange=()=>{rangeTool.cancel();controller.cancel();close();$('selectionReview').textContent=''};
$('seriesTarget').onchange=()=>{rangeTool.cancel();$('selectionReview').textContent=''};

$('overlay').addEventListener('dblclick',e=>{const p=current();if(!p||busy)return;const h=hitTest(coords(e,p),p.hits);if(h?.kind==='plot'){const q=pick(e,p,'segment');if(q)open('series',q.seriesId,p);}});
$('overlay').addEventListener('click',e=>{const p=current();if(!p||busy)return;const q=coords(e,p),h=hitTest(q,p.hits);if(h?.kind!=='plot')return;const found=pick(e,p,'point');if(found)status(`${found.seriesId} · source row ${found.rowId}`);else{const a=p.axes[0],v=imagePointToData(q,a.box,a.x,a.y);const v2=a.y2?imagePointToData(q,a.box,a.x,a.y2):null;status(`X ${v.x.toPrecision(5)} · Y₁ ${v.y.toPrecision(5)}${v2?' · Y₂ '+v2.y.toPrecision(5):''}`);}});
$('overlay').addEventListener('pointermove',e=>{const p=current(),o=$('outline');if(!p||busy||e.buttons){o.style.display='none';return;}const h=hitTest(coords(e,p),p.hits);if(!h||h.kind==='plot'){o.style.display='none';return;}const r=$('plot').getBoundingClientRect(),[l,t,b,d]=h.box;Object.assign(o.style,{display:'block',left:l*r.width/p.width+'px',top:t*r.height/p.height+'px',width:(b-l)*r.width/p.width+'px',height:(d-t)*r.height/p.height+'px'});});
$('overlay').addEventListener('pointerleave',()=>{$('outline').style.display='none'});
$('editor').onsubmit=e=>{e.preventDefault();if(!draft||busy)return;const {kind,key,p}=draft;if(kind==='axis-domain')send(command(kind,key,{limits:[$('low').valueAsNumber,$('high').valueAsNumber],scale:$('scale').value},p));else if(kind==='series'){const k=$('property').value;send(command('series-'+k,key,k==='linewidth'?$('value').valueAsNumber:$('value').value,p));}else send(command(kind,key,$('value').value,p));};
$('cancel').onclick=close;$('undo').onclick=()=>send(command('undo'));$('redo').onclick=()=>send(command('redo'));$('editObject').onclick=()=>{if(current()){const [kind,key]=$('target').value.split('|');open(kind,key,current());}};
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&!busy)close();});
try{lock(true);const r=await fetch('/packet');if(!r.ok)throw Error('Initial load failed');const p=await r.json();await controller.show(p);refreshTargets(p);revisionStatus(p);}catch(e){status(String(e));}finally{lock(false);}
