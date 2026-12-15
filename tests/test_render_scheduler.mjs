import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createRenderScheduler} from '../components/graph-interaction/render-scheduler.mjs';

const packet = t => ({graph_id:t.graphId,revision:t.revision,dpi:t.dpi});
const turn = () => new Promise(resolve => setImmediate(resolve));
function controlled() {
  const jobs = [];
  const s = createRenderScheduler(t => new Promise((resolve,reject) => jobs.push({t,resolve,reject})));
  return {s,jobs,async done(i,p){jobs[i].resolve(p??packet(jobs[i].t));await turn();}};
}
const req=(s,id,revision,dpi=120)=>s.request({graphId:id,revision,dpi});

test('A1/B1/A2/A3: no graph lost, FIFO fairness and supersession',async()=>{
  const {s,jobs,done}=controlled();s.open('A');s.open('B');
  const a1=req(s,'A',1);await turn();const b1=req(s,'B',1),a2=req(s,'A',2),a3=req(s,'A',3);
  assert.equal((await a2).status,'superseded');assert.equal(jobs.length,1);
  await done(0);assert.equal((await a1).status,'superseded');assert.equal(jobs[1].t.graphId,'B');
  await done(1);assert.equal((await b1).status,'ready');assert.equal(jobs[2].t.revision,3);
  await done(2);assert.equal((await a3).status,'ready');assert.equal(jobs.length,3);
});
test('same revision DPI requests have distinct tickets; decode guard',async()=>{
  const s=createRenderScheduler(async t=>packet(t));s.open('A');
  const first=await req(s,'A',4,80);assert.equal(first.status,'ready');assert.ok(s.isCurrent(first.ticket));
  const second=await req(s,'A',4,240);assert.equal(second.status,'ready');
  assert.notEqual(first.ticket.requestId,second.ticket.requestId);assert.ok(!s.isCurrent(first.ticket));assert.ok(s.isCurrent(second.ticket));
  assert.equal((await req(s,'A',3)).status,'stale');assert.ok(s.isCurrent(second.ticket));
});
test('closed pending and active graph; reopening same ID does not revive old packet',async()=>{
  const {s,jobs,done}=controlled();s.open('A');s.open('B');
  const a=req(s,'A',9);await turn();const b=req(s,'B',3);s.close('B');s.close('A');
  assert.equal((await b).status,'closed');s.open('A');const aNew=req(s,'A',0);await done(0);
  const old=await a;assert.equal(old.status,'closed');assert.ok(!s.isCurrent(old.ticket));assert.equal(jobs[1].t.revision,0);
  await done(1);assert.equal((await aNew).status,'ready');
});
test('renderer error does not block next graph',async()=>{
  const {s,jobs,done}=controlled();s.open('A');s.open('B');
  const a=req(s,'A',1);await turn();const b=req(s,'B',1);jobs[0].reject(new Error('failed'));await turn();
  assert.equal((await a).status,'failed');await done(1);assert.equal((await b).status,'ready');
});
test('stale failure is ignored rather than replacing latest error state',async()=>{
  const {s,jobs,done}=controlled();s.open('A');const a=req(s,'A',1);await turn();const b=req(s,'A',2);
  jobs[0].reject(new Error('old'));await turn();const old=await a;assert.equal(old.status,'superseded');assert.equal(old.error,undefined);
  await done(1);assert.equal((await b).status,'ready');
});
test('wrong graph, revision or DPI is rejected',async()=>{
  for(const patch of [{graph_id:'wrong'},{revision:0},{dpi:75}]){
    const s=createRenderScheduler(async t=>({...packet(t),...patch}));s.open('A');assert.equal((await req(s,'A',1)).status,'failed');
  }
});
test('validation does not enqueue invalid requests',()=>{
  const s=createRenderScheduler(async t=>packet(t));s.open('A');
  assert.throws(()=>s.open('A'));assert.throws(()=>req(s,'B',1));assert.throws(()=>req(s,'A',-1));assert.throws(()=>req(s,'A',1,301));assert.equal(s.close('B'),false);
});
test('coalesces multiple pending requests before execution',async()=>{
  const {s,jobs,done}=controlled();s.open('A');s.open('B');const a=req(s,'A',1);await turn();
  const b1=req(s,'B',1),b2=req(s,'B',2);assert.equal((await b1).status,'superseded');await done(0);assert.equal((await a).status,'ready');
  assert.equal(jobs[1].t.revision,2);await done(1);assert.equal((await b2).status,'ready');
});
