import {test} from 'node:test';
import assert from 'node:assert/strict';
import {rangeIntent} from '../components/graph-interaction/range-tool.mjs';
const p={graph_id:'g',revision:4,data_sha256:'digest',axes:[{id:'panel-1',box:[10,20,110,220],x:{min:100,max:1,scale:'log'}}],series:[{id:'s'}]};
test('reversed logarithmic zoom preserves direction',()=>{
  const r=rangeIntent(p,'panel-1',85,35,'zoom');assert.equal(r.kind,'axis-domain');assert.ok(r.value.limits[0]>r.value.limits[1]);assert.ok(Math.abs(r.value.limits[0]-Math.sqrt(1000))<1e-10);assert.ok(Math.abs(r.value.limits[1]-Math.sqrt(10))<1e-10);assert.equal(r.base_revision,4);
});
test('analysis bounds sorted, series and revision explicit',()=>{
  const r=rangeIntent(p,'panel-1',85,35,'analysis','s');assert.equal(r.kind,'analysis-range');assert.equal(r.series_id,'s');assert.equal(r.data_sha256,'digest');assert.ok(r.bounds[0]<r.bounds[1]);assert.equal(r.base_revision,4);assert.equal(r.value,undefined);
});
test('reject missing series, panel, outside or degenerate ranges',()=>{
  for(const args of [['panel-1',10,20,'analysis','unknown'],['bad',10,20,'zoom'],['panel-1',9,20,'zoom'],['panel-1',20,20,'zoom']])assert.throws(()=>rangeIntent(p,...args));
  assert.throws(()=>rangeIntent({...p,axes:[...p.axes,{...p.axes[0],id:'panel-2'}]},'panel-1',20,30,'zoom'));
});
