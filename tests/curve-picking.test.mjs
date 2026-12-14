import {nearestCurve} from "../components/graph-interaction/curve-picking.mjs";
function testPicking(){
  let count=0;
  const eq=(a,b)=>{if(a!==b)throw Error(`${JSON.stringify(a)} != ${JSON.stringify(b)}`);count++};
  const near=(a,b)=>{if(!Number.isFinite(a)||Math.abs(a-b)>1e-10)throw Error(`${a} != ${b}`);count++};
  const rejects=fn=>{let v=false;try{fn()}catch{v=true}eq(v,true)};
  const s={id:"s1",points:[{x:0,y:0,rowId:"a"},{x:10,y:0,rowId:"b"}]};
  let x=nearestCurve({x:5,y:2},[s]);eq(x.kind,"segment");near(x.t,.5);eq(x.rowId,null);eq(x.fromRowId,"a");eq(x.toRowId,"b");near(x.distance,2);
  eq(nearestCurve({x:5,y:2},[s],{mode:"point",radius:3}),null);
  eq(nearestCurve({x:10,y:0},[s]).rowId,"b");
  eq(nearestCurve({x:5,y:8},[s]),null);
  eq(nearestCurve({x:5,y:0},[{...s,points:[s.points[0],null,s.points[1]]}],{radius:1}),null);
  eq(nearestCurve({x:5,y:0},[{...s,points:[s.points[0],{...s.points[1],breakBefore:true}]}],{radius:1}),null);
  eq(nearestCurve({x:5,y:0},[{...s,visible:false}]),null);
  eq(nearestCurve({x:5,y:0},[{...s,points:[s.points[0],{x:0,y:0,rowId:"r"}]}],{radius:1}),null);
  eq(nearestCurve({x:0,y:0},[{...s,points:[s.points[0],{x:0,y:0,rowId:"r"}]}]).rowId,"a");
  eq(nearestCurve({x:5,y:0},[{...s,id:"hidden",visible:false},{...s,id:"active"}]).seriesId,"active");
  eq(nearestCurve({x:5,y:0},[s,{...s,id:"s2"}]).seriesId,"s1");
  eq(nearestCurve({x:5,y:0},[{...s,id:"s2"},s]).seriesId,"s2");
  rejects(()=>nearestCurve({x:0,y:0},[s,s]));rejects(()=>nearestCurve({x:0,y:0},[{id:"a",points:[{x:0,y:0}]}]));
  rejects(()=>nearestCurve({x:0,y:0},[s],{radius:-1}));rejects(()=>nearestCurve({x:NaN,y:0},[s]));
  return count;
}
console.log(testPicking()+" assertions passed");
