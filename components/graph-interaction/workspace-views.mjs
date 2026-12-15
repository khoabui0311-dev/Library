// Compose existing scheduler and guarded overlay; no durable edits are coalesced.
import {createRenderScheduler} from './render-scheduler.mjs';

export function createWorkspaceViews(fetchPreview) {
  const views=new Map();
  const scheduler=createRenderScheduler(async ticket=>{
    const s=views.get(ticket.graphId);
    if(!s||s.revision!==ticket.revision)throw Error('Stale preview revision');
    const p=await fetchPreview({graph_id:ticket.graphId,view_id:s.view,base_revision:ticket.revision},ticket.dpi);
    if(p.view_id!==s.view||p.data_sha256!==s.digest)throw Error('Wrong preview view or data');
    return p;
  });
  const alive=(id,s)=>views.get(id)===s;
  function check(p){
    if(!p||typeof p.graph_id!=='string'||!p.graph_id||typeof p.view_id!=='string'||!p.view_id||typeof p.data_sha256!=='string'||!Number.isSafeInteger(p.revision)||p.revision<0)throw Error('Invalid workspace packet');
  }
  async function mount(p,overlay){
    check(p);const id=p.graph_id;
    if(views.has(id))throw Error('Graph already mounted');
    const s={view:p.view_id,digest:p.data_sha256,revision:p.revision,epoch:0,overlay,updating:true};
    scheduler.open(id);views.set(id,s);
    try{
      const shown=await overlay.show(p,()=>alive(id,s));
      if(!shown)throw Error('Initial display superseded');
      return true;
    }catch(error){if(alive(id,s))detach(id);throw error;}
    finally{s.updating=false;}
  }
  function detach(id){
    const s=views.get(id);if(!s)return false;
    views.delete(id);scheduler.close(id);s.overlay.dispose();return true;
  }
  async function preview(id,dpi){
    const s=views.get(id);if(!s||s.updating)return {status:'unavailable'};
    const epoch=s.epoch;
    const r=await scheduler.request({graphId:id,revision:s.revision,dpi});
    if(r.status!=='ready')return r;
    const valid=()=>alive(id,s)&&s.epoch===epoch&&!s.updating&&scheduler.isCurrent(r.ticket);
    if(!valid())return {status:'superseded'};
    try{return {status:await s.overlay.show(r.packet,valid)?'displayed':'superseded'};}
    catch(error){return {status:valid()?'failed':'superseded',error};}
  }
  // Caller performs durable backend edit separately, then publishes its exact response.
  // Invalidate all old previews even if the revision is unchanged (no-op edit).
  async function publishEdit(p){
    check(p);const id=p.graph_id,s=views.get(id);
    if(!s||s.view!==p.view_id||s.digest!==p.data_sha256||p.revision<s.revision||s.updating)return false;
    s.revision=p.revision;s.epoch++;s.updating=true;
    const epoch=s.epoch;
    try{return await s.overlay.show(p,()=>alive(id,s)&&s.epoch===epoch);}
    finally{s.updating=false;}
  }
  return {mount,detach,preview,publishEdit};
}
