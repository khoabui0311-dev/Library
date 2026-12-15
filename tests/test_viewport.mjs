import {test} from 'node:test';
import assert from 'node:assert/strict';
import {zoomDomains,originalDomains} from '../components/graph-interaction/viewport.mjs';
const panel={id:'p',box:[100,50,500,450],x:{min:100,max:20,scale:'linear'},y:{min:1,max:10000,scale:'log'},y2:{min:2,max:0,scale:'linear'}};
const a={x:200,y:150},b={x:400,y:350};
test('reversed X and independent log Y / reversed linear Y2',()=>{
  assert.deepEqual(zoomDomains(panel,a,b),{x:{limits:[80,40],scale:'linear'},y:{limits:[10,1000],scale:'log'},y2:{limits:[1.5,.5],scale:'linear'}});
});
test('drag direction does not change domain orientation',()=>assert.deepEqual(zoomDomains(panel,b,a),zoomDomains(panel,a,b)));
test('outside end clamps, outside start does not zoom',()=>{
  assert.deepEqual(zoomDomains(panel,a,{x:900,y:900}).x.limits,[80,20]);
  assert.equal(zoomDomains(panel,{x:99,y:150},b),null);
});
test('minimum drag threshold uses independent CSS scaling',()=>{
  assert.equal(zoomDomains(panel,a,{x:210,y:170},{scaleX:.5,scaleY:1}),null);
  assert.ok(zoomDomains(panel,a,{x:210,y:170},{scaleX:1,scaleY:.5}));
  assert.equal(zoomDomains(panel,a,a,{minCss:0}),null);
});
test('right log axis distinct from left linear',()=>{
  const p={...panel,y:{min:0,max:10,scale:'linear'},y2:{min:100,max:1,scale:'log'}};
  const d=zoomDomains(p,a,b);assert.deepEqual(d.y.limits,[2.5,7.5]);assert.ok(Math.abs(d.y2.limits[0]-Math.sqrt(1000))<1e-12);assert.ok(Math.abs(d.y2.limits[1]-Math.sqrt(10))<1e-12);
});
test('original view reset preserves directions and scale, optional Y2',()=>{
  assert.deepEqual(originalDomains(panel),{x:{limits:[100,20],scale:'linear'},y:{limits:[1,10000],scale:'log'},y2:{limits:[2,0],scale:'linear'}});
  const {y2,...p}=panel;assert.equal('y2' in zoomDomains(p,a,b),false);assert.equal('y2' in originalDomains(p),false);
});
test('invalid domain or geometry is rejected',()=>{
  assert.throws(()=>zoomDomains(panel,a,b,{scaleX:0}));assert.throws(()=>zoomDomains(panel,a,{x:NaN,y:0}));
  assert.throws(()=>zoomDomains({...panel,y:{min:0,max:1,scale:'log'}},a,b));
});
