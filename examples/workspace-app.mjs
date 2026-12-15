import {mountImportPanel,attachAnalysisPanel,pickCurveAt} from './analysis-ui.mjs';
import {attachOverlay} from './overlay.mjs';
import {attachRangeTool} from './range-tool.mjs';
import {createWorkspaceViews} from './workspace-views.mjs';
import {originalDomains} from './viewport.mjs';
const $=id=>document.getElementById(id), cards=new Map();
const el=(tag,text)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;return n};
const option=(v,t)=>{const n=el('option',t);n.value=v;return n};
async function api(path,body){const r=await fetch(path,body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});if(!r.ok){const e=Error('HTTP '+r.status+' '+await r.text());e.definiteRejection=[400,403,404,409,413,415].includes(r.status);throw e;}return r.json()}
const manager=createWorkspaceViews((c,dpi)=>api('/preview',{...c,dpi}));
const identity=p=>({graph_id:p.graph_id,view_id:p.view_id,base_revision:p.revision});
let clipboard=null,opening=false,checkpoint=null,checkpointBusy=false,active=0,statusTicket=0;
function checkpointControls(){
  const locked=opening||checkpointBusy||active>0;
  $('saveWorkspace').disabled=locked||!checkpoint?.enabled||!checkpoint.dirty;
  $('restoreWorkspace').disabled=locked||!checkpoint?.enabled||checkpoint.generation===0||cards.size>0;
  $('checkpointStatus').textContent=checkpointBusy?'Checkpoint operation…':!checkpoint?'Checkpoint status unknown':!checkpoint.enabled?'Checkpoint disabled':(checkpoint.dirty?'Unsaved changes':'Saved')+' · generation '+checkpoint.generation;
}
async function refreshCheckpoint(){
  const ticket=++statusTicket;
  try{const state=await api('/checkpoint/status',{});if(ticket===statusTicket)checkpoint=state;}
  catch(e){if(ticket===statusTicket)checkpoint=null;globalError(e);}
  checkpointControls();
}
async function checkpointAction(restore){
  if(opening||active||checkpointBusy||!checkpoint?.enabled)return;
  if(restore&&(cards.size||!confirm('Restore the saved checkpoint? Unsaved changes and undo history will be discarded.')))return;
  checkpointBusy=true;statusTicket++;$('workspace').inert=true;$('importPanel').inert=true;$('open').disabled=true;$('refresh').disabled=true;checkpointControls();
  try{checkpoint=await api(restore?'/checkpoint/restore':'/checkpoint/save',{expected_generation:checkpoint.generation,confirm:restore});await refresh();}
  catch(e){globalError(e);}
  finally{await refreshCheckpoint();checkpointBusy=false;$('workspace').inert=false;$('importPanel').inert=false;$('refresh').disabled=false;$('open').disabled=!$('graphs').options.length;checkpointControls();}
}
$('saveWorkspace').onclick=()=>checkpointAction(false);
$('restoreWorkspace').onclick=()=>checkpointAction(true);
window.addEventListener('beforeunload',e=>{if(checkpoint?.enabled&&(checkpoint.dirty||active||checkpointBusy)){e.preventDefault();e.returnValue='';}});
async function refresh(){const graphs=await api('/graphs');$('graphs').replaceChildren(...graphs.filter(g=>!g.open).map(g=>option(g.id,g.id)));$('open').disabled=opening||!$('graphs').options.length;}
function globalError(e){$('global').textContent=String(e)}
function makeCard(p){
  const id=p.graph_id,article=el('article'),title=el('h2',id),bar=el('div'),stage=el('div'),image=el('img'),layer=el('div'),status=el('p'),editor=el('form');
  article.dataset.graph=id;bar.className='toolbar';stage.className='stage';layer.className='layer';image.alt=id+' Matplotlib figure';status.className='status';status.setAttribute('role','status');editor.hidden=true;stage.append(image,layer);article.append(title,bar,stage,status,editor);$('workspace').append(article);
  let busy=false,blocked=false,draft=null,analysis=null;const initial=originalDomains(p.axes[0]);
  const report=t=>{status.textContent=t};const current=()=>ctrl.current();
  const button=(label,fn)=>{const b=el('button',label);b.type='button';b.onclick=()=>fn();bar.append(b);return b};
  const select=(pairs)=>{const s=el('select');s.append(...pairs.map(([v,t])=>option(v,t)));bar.append(s);return s};
  const bound=['workbook','result'].includes(p.context);const tool=select([['edit','Edit'],['zoom','Zoom X'],...(bound?[['pick','Pick row']]:[]),...(p.context==='result'?[]:[['analysis','Analysis range']])]);tool.setAttribute('aria-label','Tool');
  const target=select(p.presentation.series.map(s=>[s.id,s.label]));target.setAttribute('aria-label','Series');
  const dpi=select([['120','120 DPI'],['180','180 DPI'],['240','240 DPI']]);dpi.setAttribute('aria-label','Preview DPI');
  function lock(flag){busy=flag;for(const n of article.querySelectorAll('button,input,select'))n.disabled=flag||blocked;layer.style.pointerEvents=flag||blocked?'none':'';}
  function closeDraft(){draft=null;editor.hidden=true;editor.replaceChildren()}
  function showState(){analysis?.reset();const q=current();title.textContent=q.presentation.title;const old=target.value;target.replaceChildren(...q.presentation.series.map(s=>option(s.id,s.label)));if([...target.options].some(o=>o.value===old))target.value=old;report('Revision '+q.revision+' · '+q.dpi+' DPI · data '+q.data_sha256.slice(0,12));}
  // Fail closed on ambiguous transport/display failure. No automatic replay of edits.
  async function run(fn,mutates=false){if(busy||blocked||checkpointBusy)return;active++;checkpointControls();lock(true);range.cancel();ctrl.cancel();try{await fn()}catch(e){if(mutates){blocked=true;report(String(e)+' — state may differ; restart local demo before editing.');}else report(String(e));}finally{await refreshCheckpoint();active--;checkpointControls();lock(false)}}
  async function edit(c){const q=await api('/edit',c);if(!await manager.publishEdit(q))throw Error('Display not synchronized');closeDraft();showState()}
  function command(extra,q=current()){return {...extra,...identity(q)}}
  function openEditor(h,q){if(busy||blocked||tool.value!=='edit')return;let kind=h.kind,key=h.object_id;
    if(['xaxis','yaxis','y2axis'].includes(kind))kind='axis-domain';if(kind==='series-label')kind='series';
    if(!['title','axis-label','axis-domain','series'].includes(kind))return;
    closeDraft();analysis?.clearReview();draft={q};editor.hidden=false;
    const field=(text,type,value,choices)=>{const label=el('label',text+' '),n=el(choices?'select':'input');if(choices)n.append(...choices.map(([v,t])=>option(v,t)));else{n.type=type;if(type==='number')n.step='any';}n.value=value;n.required=true;label.append(n);editor.append(label);return n};
    let action;
    if(kind==='axis-domain'){const a=q.presentation.axes[key];if(!a){closeDraft();return;}const lo=field('From','number',a.limits[0]),hi=field('To','number',a.limits[1]),scale=field('Scale','text',a.scale,[['linear','Linear'],['log','Logarithmic']]);action=()=>({kind,object_id:key,value:{limits:[lo.valueAsNumber,hi.valueAsNumber],scale:scale.value}});}
    else if(kind==='series'){const series=q.presentation.series.find(s=>s.id===key);if(!series){closeDraft();return;}const prop=field('Property','text','color',[['label','Label'],['color','Color'],['linewidth','Line width'],['linestyle','Line style']]);const holder=el('span');editor.append(holder);let input;const draw=()=>{holder.replaceChildren();const v=prop.value,l=el('label',v+' ');input=el(v==='linestyle'?'select':'input');if(v==='linestyle')input.append(...['-','--','-.',':'].map(s=>option(s,s)));else{input.type=v==='color'?'color':v==='linewidth'?'number':'text';if(v==='linewidth')input.step='any';}input.value=series[v]??(v==='linewidth'?1.5:'-');input.required=true;l.append(input);holder.append(l)};prop.onchange=draw;draw();action=()=>({kind:'series-'+prop.value,object_id:key,value:prop.value==='linewidth'?input.valueAsNumber:input.value});}
    else{const input=field('Label','text',h.text??'');action=()=>({kind,object_id:key,value:input.value});}
    const apply=el('button','Apply');apply.type='submit';const cancel=el('button','Cancel');cancel.type='button';cancel.onclick=closeDraft;editor.append(apply,cancel);editor.onsubmit=e=>{e.preventDefault();if(!draft)return;run(()=>edit(command(action(),q)),true)};editor.querySelector('input,select')?.focus();
  }
  const ctrl=attachOverlay({stage,image,layer,onEdit:openEditor,onMove:c=>run(()=>edit({...c,view_id:current().view_id}),true)});
  const range=attachRangeTool({layer,image,current,mode:()=>tool.value,seriesId:()=>target.value,onError:e=>report(String(e)),onIntent:c=>run(async()=>{const q={...c,view_id:current().view_id};if(c.kind==='axis-domain')await edit(q);else{const s=await api('/selection',q);report('Selected '+s.row_ids.length+' rows · '+s.runs.length+' acquisition runs · no fit. '+s.warnings.join('; '));analysis?.present(q,s);}},c.kind==='axis-domain')});
  tool.onchange=()=>{range.cancel();ctrl.cancel();closeDraft();analysis?.clearReview()};target.onchange=()=>{range.cancel();analysis?.clearReview()};
  layer.addEventListener('dblclick',e=>{if(tool.value!=='edit'||busy||blocked)return;const q=current(),p=pickCurveAt(e,image,q,null,'segment');if(p)openEditor({kind:'series',object_id:p.seriesId},q)});
  button('Undo',()=>run(()=>edit(command({kind:'undo'})),true));button('Redo',()=>run(()=>edit(command({kind:'redo'})),true));
  button('Reset view',()=>run(()=>edit(command({kind:'axis-domains',object_id:'panel-1',value:initial})),true));
  button('Preview',()=>run(async()=>{const r=await manager.preview(id,Number(dpi.value));if(r.status!=='displayed')throw Error(r.status);showState()}));
  button('Copy format',()=>{const s=current().presentation.series;clipboard={version:'kpa-line-style-1',series:Object.fromEntries(s.map((v,i)=>['slot-'+(i+1),Object.fromEntries(['color','linewidth','linestyle'].filter(k=>k in v).map(k=>[k,v[k]]))]))};report('Copied '+s.length+' anonymous style slots')});
  function mappingEditor(template,makeCommand){if(busy||blocked)return;closeDraft();editor.hidden=false;const q=current(),inputs=[];for(const s of q.presentation.series){const label=el('label',s.label),sel=el('select');sel.append(option('','Keep original'),...Object.entries(template.series).map(([k,v])=>option(k,k+' '+(v.color||'')+' '+(v.linestyle||''))));label.append(sel);editor.append(label);inputs.push([s.id,sel]);}const apply=el('button','Apply format');apply.type='submit';const cancel=el('button','Cancel');cancel.type='button';cancel.onclick=closeDraft;editor.append(apply,cancel);editor.onsubmit=e=>{e.preventDefault();const mapping=Object.fromEntries(inputs.filter(([,s])=>s.value).map(([k,s])=>[k,s.value]));if(!Object.keys(mapping).length){report('Select at least one style mapping');return}run(()=>edit(command(makeCommand(mapping),q)),true)}}
  button('Paste format',()=>{const template=clipboard;if(!template)return report('Copy a format first');mappingEditor(template,mapping=>({kind:'style-template',object_id:'graph',value:{template,mapping}}))});
  button('Save template',()=>{const name=prompt('Template ID (ASCII letters, digits, _ or -)');if(!name)return;run(async()=>{const versions=await api('/templates'),old=versions.find(v=>v.id===name);if(old&&!confirm('Append revision after '+old.revision+'?'))return;const r=await api('/template/save',command({name,expected_version:old?.revision??0}));report('Saved '+name+' v'+r.revision)},true)});
  button('Load template',async()=>{if(busy||blocked)return;const name=prompt('Template ID');if(!name)return;const revision=Number(prompt('Exact template revision'));if(!Number.isSafeInteger(revision)||revision<1){report('Invalid revision');return;}let record;await run(async()=>{record=await api('/template/get',{name,revision})});if(record)mappingEditor(record.template,mapping=>({kind:'paste-template',object_id:'graph',value:{name,revision,sha256:record.sha256,mapping}}))});
  button('Close',()=>run(async()=>{await api('/close',identity(current()));analysis?.dispose();range.dispose();manager.detach(id);cards.delete(id);article.remove();await refresh()},true));
  cards.set(id,{ctrl,article});lock(true);return {ctrl,showState,article,range,ready:async()=>{lock(false);if(bound){analysis=attachAnalysisPanel({article,layer,image,current,api,run,report,mode:()=>tool.value,seriesId:()=>target.value,onResults:async graphs=>{await refresh();for(const graphId of Object.values(graphs))await openGraph(graphId);}});await run(()=>analysis.load());}}};
}
async function openGraph(graphId){if(opening||checkpointBusy||cards.has(graphId))return;opening=true;checkpointControls();$('open').disabled=true;try{const p=await api('/open',{graph_id:graphId});const c=makeCard(p);try{await manager.mount(p,c.ctrl);c.showState();await c.ready()}catch(e){c.range.dispose();c.article.remove();cards.delete(p.graph_id);await api('/close',identity(p));throw e}}catch(e){globalError(e)}finally{opening=false;try{await refresh()}catch(e){globalError(e)}await refreshCheckpoint()}}
$('open').onclick=()=>openGraph($('graphs').value);
mountImportPanel({host:$('importPanel'),api,onImported:openGraph,report:t=>$('global').textContent=t,begin:()=>{if(checkpointBusy)return false;active++;checkpointControls();return true;},end:async()=>{await refreshCheckpoint();active--;checkpointControls();}});
$('refresh').onclick=()=>refresh().catch(globalError);
await refresh().catch(globalError);
await refreshCheckpoint();
