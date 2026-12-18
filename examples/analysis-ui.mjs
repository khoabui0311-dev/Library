// Browser adapter for the existing KPA AnalysisWorkspace. No parser, renderer or solver here.
import {hitTest} from './geometry.mjs';
import {nearestCurve} from './curve-picking.mjs';
const el=(tag,text)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;return n};
const identity=p=>({graph_id:p.graph_id,view_id:p.view_id,base_revision:p.revision});
const context=p=>({...identity(p),dpi:p.dpi,data_sha256:p.data_sha256});
function field(parent,label,id,type,value,choices){
  const wrap=el('label',label+' '), n=el(choices?'select':'input');n.id=id;n.setAttribute('aria-label',label);
  if(choices)for(const v of choices){const o=el('option',v);o.value=v;n.append(o)}else{n.type=type;if(type==='number')n.step='1';}
  if(value!==undefined)n.value=value;n.required=true;wrap.append(n);parent.append(wrap);return n;
}
function integer(n,min=1){const v=n.valueAsNumber;if(!Number.isSafeInteger(v)||v<min)throw Error('Invalid '+n.getAttribute('aria-label'));return v;}
function value(n){const v=n.value.trim();if(!v)throw Error('Required: '+n.getAttribute('aria-label'));return v;}
function encode(bytes){let s='';for(let i=0;i<bytes.length;i+=16384)s+=String.fromCharCode(...bytes.subarray(i,i+16384));return btoa(s);}

export function mountImportPanel({host,api,onImported,report,begin=()=>true,end=()=>{}}){
  const form=el('form');form.id='importForm';const file=field(form,'File','dataFile','file');file.accept='.csv,.tsv,.txt,.xlsx';
  const format=field(form,'Format','dataFormat','text','csv',['csv','xlsx']);
  const id=field(form,'Dataset / graph ID','datasetId','text','');
  const csv=el('div'),xlsx=el('div');csv.className=xlsx.className='toolbar';form.append(csv,xlsx);
  const encoding=field(csv,'Encoding','encoding','text','utf-8',['utf-8','utf-8-sig','utf-16','cp1252']);
  const delimiter=field(csv,'Delimiter','delimiter','text','semicolon',['semicolon','comma','tab']);
  const sheet=field(xlsx,'Sheet','sheet','text','Sheet1');
  const bounds=['First row','Last row','First column','Last column'].map((l,i)=>field(xlsx,l,'bound'+i,'number',[1,6,1,2][i]));
  const headers=field(form,'Header rows','headerRows','number',1);
  const decimal=field(form,'Decimal separator','decimal','text','.', ['.',',']);
  const mapping=el('div');mapping.className='toolbar';form.append(mapping);
  const columns=['X','Y'].map((axis,i)=>({index:field(mapping,axis+' source column (1-based)',axis+'Index','number',i+1),quantity:field(mapping,axis+' quantity',axis+'Quantity','text',''),unit:field(mapping,axis+' unit',axis+'Unit','text','')}));
  const enableLabel=el('label','Add secondary Y axis '),enableY2=el('input');enableY2.type='checkbox';enableY2.id='enableY2';enableLabel.append(enableY2);form.append(enableLabel);
  const secondary=el('div');secondary.className='toolbar';form.append(secondary);
  const y2={index:field(secondary,'Y2 source column (1-based)','Y2Index','number',3),quantity:field(secondary,'Y2 quantity','Y2Quantity','text',''),unit:field(secondary,'Y2 unit','Y2Unit','text','')};
  function toggleY2(){secondary.hidden=!enableY2.checked;for(const n of Object.values(y2))n.disabled=!enableY2.checked;}
  enableY2.onchange=toggleY2;toggleY2();
  const hint=el('p','Column numbers are relative to the selected table rectangle. Declare quantities and units; use 1 for dimensionless. No conversion.');hint.className='hint';form.append(hint);
  const submit=el('button','Import & plot');submit.type='submit';form.append(submit);host.append(form);
  function toggle(){const x=format.value==='xlsx';csv.hidden=x;xlsx.hidden=!x;for(const n of csv.querySelectorAll('input,select'))n.disabled=x;for(const n of xlsx.querySelectorAll('input,select'))n.disabled=!x;}
  format.onchange=toggle;toggle();file.onchange=()=>{if(file.files[0]?.name.toLowerCase().endsWith('.xlsx'))format.value='xlsx';else format.value='csv';toggle();};
  let busy=false,blocked=false;
  form.onsubmit=async e=>{e.preventDefault();if(busy||blocked||!begin())return;busy=true;submit.disabled=true;let committed=false,attempted=false;
    try{const f=file.files[0];if(!f||f.size===0||f.size>1_400_000)throw Error('Select a file up to 1.4 MB (prototype transport limit)');
      const selectedFormat=format.value,graph_id=value(id),selected=enableY2.checked?[...columns,y2]:columns;
      const m=selected.map((c,i)=>({index:integer(c.index)-1,id:['x','y','y2'][i],label:value(c.quantity),quantity:value(c.quantity),unit:value(c.unit)}));
      if(new Set(m.map(c=>c.index)).size!==m.length)throw Error('Choose distinct source columns for X, Y and optional Y2');
      const bindings=[{id:'measured',x_column:'x',y_column:'y',axis:'y',color:'#236b9b'}];
      if(enableY2.checked)bindings.push({id:'measured-y2',x_column:'x',y_column:'y2',axis:'y2',color:'#b85c32'});
      const options={header_rows:integer(headers,0),decimal:decimal.value,mapping:m};
      if(selectedFormat==='csv')Object.assign(options,{encoding:encoding.value,delimiter:{semicolon:';',comma:',',tab:'\t'}[delimiter.value]});
      else Object.assign(options,{sheet:value(sheet),bounds:bounds.map(n=>integer(n))});
      const raw_base64=encode(new Uint8Array(await f.arrayBuffer()));attempted=true;
      const result=await api('/import',{raw_base64,format:selectedFormat,dataset_id:graph_id,graph_id,options,bindings,title:graph_id});
      committed=true;report('Imported '+graph_id);host.closest('details')?.removeAttribute('open');await onImported(result.graph_id);
    }catch(err){if(attempted&&!committed&&!err.definiteRejection)blocked=true;report((committed?'Import saved; open from graph list. ':blocked?'Import response uncertain; refresh graph list before another import. ': '')+String(err));}
    finally{await end();busy=false;submit.disabled=blocked;}
  };
}

export function pickCurveAt(e,image,p,seriesId=null,mode='point'){
  const r=image.getBoundingClientRect(),sx=r.width/p.width,sy=r.height/p.height;
  if(!(sx>0&&sy>0))return null;
  const point={x:e.clientX-r.left,y:e.clientY-r.top};if(hitTest({x:point.x/sx,y:point.y/sy},p.hits)?.kind!=='plot')return null;
  const s=p.series.filter(s=>seriesId===null||s.id===seriesId).map(s=>({...s,points:s.points.map(q=>q?{...q,x:q.x*sx,y:q.y*sy}:null)}));
  return nearestCurve(point,s,{mode,radius:8});
}

// One panel per graph card; all view changes go through the existing workspace.
export function attachAnalysisPanel({article,layer,image,current,api,run,report,mode,seriesId,onResults}){
  if(!['workbook','result'].includes(current()?.context))throw Error('Expected bound graph');
  const details=el('details'),summary=el('summary','Workbook'),tableHost=el('div'),pager=el('div'),reviewHost=el('section'),resultHost=el('section');
  details.append(summary,pager,tableHost);details.open=current().context==='workbook';tableHost.className='workbook-scroll';article.append(details,reviewHost,resultHost);
  let book=null,page=0,selected=null,review=null,markers=[],candidateContext=null;const pageSize=100;
  function clearMarkers(){for(const m of markers)m.remove();markers=[];}
  function paint(points,p){clearMarkers();for(const q of points){if(!q.screen)continue;const m=el('span');m.className='row-marker';m.dataset.role=q.role;m.title=q.role;Object.assign(m.style,{left:100*q.screen.x/p.width+'%',top:100*q.screen.y/p.height+'%'});layer.append(m);markers.push(m);}}
  function drawTable(){if(!book)return;const start=page*pageSize,end=Math.min(start+pageSize,book.row_ids.length);pager.replaceChildren();
    const prev=el('button','Previous rows'),next=el('button','Next rows');prev.type=next.type='button';prev.onclick=()=>{if(page>0){page--;drawTable()}};next.onclick=()=>{if(end<book.row_ids.length){page++;drawTable()}};
    pager.append(prev,el('small',` ${start+1}–${end} / ${book.row_ids.length} `),next);
    const t=el('table'),head=el('thead'),hr=el('tr');hr.append(el('th','Row ID'));for(const c of book.columns)hr.append(el('th',c.label+' ('+c.unit+')'));head.append(hr);t.append(head);const body=el('tbody');
    for(let i=start;i<end;i++){const id=book.row_ids[i],tr=el('tr'),td=el('td'),b=el('button',id);b.type='button';b.setAttribute('aria-pressed',String(selected===id));b.onclick=()=>run(()=>selectRow(id));td.append(b);tr.append(td);tr.dataset.row=id;tr.classList.toggle('selected',selected===id);for(const c of book.columns)tr.append(el('td',c.values[i]===null?'—':String(c.values[i])));body.append(tr);}t.append(body);tableHost.replaceChildren(t);
  }
  async function load(){const p=current();const r=await api('/workbook',identity(p));if(current()!==p)return;book=r.book;summary.textContent=`Workbook · ${book.dataset_id} · ${book.row_ids.length} rows`;drawTable();}
  async function selectRow(id){const p=current(),points=await api('/row',{command:context(p),row_id:id});if(current()!==p)return;selected=id;page=Math.floor(book.row_ids.indexOf(id)/pageSize);details.open=true;drawTable();paint(points,p);report('Source row '+id+' · '+points.filter(q=>q.screen).length+' visible vertices');}
  async function clicked(e){if(mode()!=='pick'||!book)return;const p=current();
    // Explicit target resolves overlapping measured/derived vertices without guessing.
    const pick=pickCurveAt(e,image,p,seriesId());if(!pick)return;
    await run(async()=>{const q=await api('/pick',{command:context(p),pick});if(current()!==p)return;await selectRow(q.source_row_id);report(q.role+' · source row '+q.source_row_id+(q.run_id?' · run '+q.run_id:''));});
  }
  layer.addEventListener('click',clicked);
  function clearReview(){review=null;reviewHost.replaceChildren();}
  function reset(){clearReview();clearMarkers();selected=null;if(book)drawTable();}
  function candidateKey(p,baseline,polarity){return JSON.stringify([p.graph_id,p.base_revision,p.data_sha256,p.series_id,p.view_id,p.row_ids,baseline,polarity]);}
  function present(command,proposal){clearReview();if(current().context!=='workbook')return;review={command,proposal};
    const form=el('form');form.className='review-form';form.append(el('strong','Review analysis range'),el('p',`${proposal.row_ids.length} measured rows · ${proposal.runs.length} acquisition run(s) · no fit executed. X range: ${proposal.bounds.join(' to ')} ${proposal.binding.x_unit}`));
    const rows=el('details');rows.append(el('summary','Selected row IDs'),el('p',proposal.row_ids.join(', ')));form.append(rows);
    const warnings=proposal.warnings||[];let ack=null;if(warnings.length){form.append(el('p',warnings.join('; ')));const l=el('label','I reviewed these selection warnings ');ack=el('input');ack.type='checkbox';l.append(ack);form.append(l);}
    const prefix='analysis-'+current().graph_id;
    const method=field(form,'Method',prefix+'-method','text','Linear fit',['Linear fit','Peak','Signed area']);
    const controls=el('div');form.append(controls);let baseline,polarity,peakRow,anchors;
    const runId=field(form,'Run ID',`run-${current().graph_id}`,'text','run-'+Date.now());const b=el('button','Run linear fit');b.type='submit';form.append(b);reviewHost.append(form);
    function drawMethod(){controls.replaceChildren();baseline=polarity=peakRow=anchors=null;
      b.textContent=method.value==='Linear fit'?'Run linear fit':method.value==='Peak'?'Run peak analysis':'Run signed area';
      if(method.value==='Linear fit')return;
      baseline=field(controls,'Baseline',prefix+'-baseline','text','',['','Measured endpoints','Measured anchors','Zero']);
      polarity=field(controls,'Polarity',prefix+'-polarity','text','',['','positive','negative']);
      anchors=field(controls,'Interior anchor row IDs (comma-separated)',prefix+'-anchors','text','');anchors.required=false;
      if(method.value==='Peak'){peakRow=field(controls,'Peak row ID (optional)',prefix+'-peak','text','');peakRow.required=false;}
      const candidates=el('datalist');candidates.id=prefix+'-candidates';controls.append(candidates);
      if(peakRow)peakRow.setAttribute('list',candidates.id);
      const guidance=el('p');controls.append(guidance);
      function refreshOptions(){
        const interior=baseline.value==='Measured anchors';anchors.disabled=!interior;anchors.parentElement.hidden=!interior;
        candidates.replaceChildren();if(!peakRow)return;
        let saved=null,source=null;try{const signature=candidateKey(proposal,baselineSpec(),polarity.value);if(candidateContext?.signature===signature){saved=candidateContext.candidates;source=candidateContext.source;}}catch{}
        for(const id of (saved?saved.flatMap(k=>k.row_ids):[])){const o=el('option');o.value=id;candidates.append(o);}
        guidance.textContent=saved?`Candidate rows from an explicit ${source==='peak'?'peak':'area'} run (${source==='peak'?'Peak':'Signed area'}) with the same measured rows, view revision, baseline and polarity.`:'Select a measured interior row; the server verifies whether it is a peak. An explicit Peak or Signed area run lists candidates.';
      }
      baseline.onchange=polarity.onchange=anchors.oninput=refreshOptions;refreshOptions();
      controls.append(el('p','Choose baseline and polarity explicitly. Measured anchors include both endpoints and the additional interior rows you specify. Area uses the entire selected measured interval. No smoothing or unit conversion.'));
    }
    function baselineSpec(){
      const choice=value(baseline),ids=proposal.row_ids;
      if(choice==='Zero')return {kind:'zero'};
      const interior=choice==='Measured anchors'?value(anchors).split(',').map(s=>s.trim()):[];
      if(new Set(interior).size!==interior.length||interior.some(id=>!ids.slice(1,-1).includes(id)))throw Error('Interior anchors must be distinct reviewed interior row IDs');
      return {kind:'anchors',row_ids:ids.filter((id,i)=>i===0||i===ids.length-1||interior.includes(id))};
    }
    method.onchange=drawMethod;drawMethod();
    form.onsubmit=e=>{e.preventDefault();if(!review)return;
      const pending=review,linear=method.value==='Linear fit';
      if(linear&&ack&&!ack.checked){report('Review and acknowledge selection warnings first');return;}
      if(!linear&&(warnings.length||proposal.missing_row_ids.length||proposal.masked_row_ids.length||proposal.runs.length!==1||proposal.row_ids.length<2)){report('Peak/area requires one complete contiguous run without selection warnings. Revise the range.');return;}
      let body;
      try{body={reviewed:pending.proposal,command:pending.command,run_id:value(runId)};
        if(linear)body.acknowledge_warnings=!!ack?.checked;
        else{const sign=value(polarity),ids=proposal.row_ids;Object.assign(body,{baseline:baselineSpec(),polarity:sign,mode:method.value==='Peak'?'peak':'area'});
          const peakId=peakRow?.value.trim();if(peakId){if(!ids.includes(peakId))throw Error('Peak row must be in the reviewed selection');body.peak_row_id=peakId;}}
      }catch(err){report(String(err));return;}
      run(async()=>{let out;try{out=await api(linear?'/fit':'/peak-area',body);}catch(err){if(!err.definiteRejection)throw err;report(String(err));return;}
        clearReview();const r=out.result;
        if(linear){resultHost.replaceChildren(el('strong','Run '+r.run_id),el('p',`Slope ${r.parameters.slope} ${r.units.slope.numerator}/${r.units.slope.denominator} · intercept ${r.parameters.intercept} ${r.units.intercept} · R² ${r.statistics.r_squared??'undefined'}`));
          for(const warning of r.warnings||[]){const n=el('p','Warning: '+warning);n.className='result-warning';resultHost.append(n);}
          if(r.assumptions)resultHost.append(el('p','Assumptions and limitations: '+r.assumptions));report('Completed run '+r.run_id+' · '+r.statistics.n+' rows');}
        else{const m=r.measurement,u=r.units,a=m.area,k=m.peak,areaUnit=u.area.factors.join('·');
          resultHost.replaceChildren(el('strong','Run '+r.run_id),el('p',`Actual bounds ${m.actual_x_bounds.join(' to ')} ${u.position} · ${m.acquisition_direction} acquisition`),el('p',`Signed increasing-X area ${a.signed_increasing_x} ${areaUnit} · signed acquisition area ${a.signed_acquisition} ${areaUnit} · polarity-adjusted area ${a.polarity_adjusted} ${areaUnit}`));
          if(k)resultHost.append(el('p',`Peak position ${k.position===null?'not unique ('+k.x_interval.join(' to ')+')':k.position} ${u.position} · signed height ${k.signed_height} ${u.height} · FWHM ${k.fwhm??'undefined'} ${u.fwhm}`));
          resultHost.append(el('p',`Polarity-adjusted area is the net signed integral over the entire selected interval relative to the chosen baseline: opposite-sign contributions cancel, so it can be negative or near zero. It is not an isolated-peak or absolute area. Units are ${areaUnit} (Y unit × X unit); no conversion to charge or other quantities (that would need e.g. scan rate or time).`));
          if(a.polarity_adjusted<0)resultHost.append(el('p','Negative polarity-adjusted area: contributions opposite to the chosen polarity outweigh the rest of the interval.'));
          if(r.assumptions)resultHost.append(el('p','Assumptions and limitations: '+r.assumptions));
          candidateContext={signature:candidateKey(pending.proposal,body.baseline,body.polarity),candidates:m.peak_candidates,source:body.mode};
          if(m.peak_candidates.length)resultHost.append(el('p','Candidate rows: '+m.peak_candidates.map(k=>k.row_ids.join(', ')+' (X '+k.x_interval.join(' to ')+')').join('; ')));
          for(const warning of m.warnings)resultHost.append(el('p',warning));report('Completed run '+r.run_id+' · '+m.rows.length+' rows');}
        await onResults(out.graphs);
      },true);
    };
  }
  return {load,present,clearReview,reset,dispose(){layer.removeEventListener('click',clicked);clearMarkers();clearReview();}};
}
