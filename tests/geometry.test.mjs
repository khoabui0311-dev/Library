import { axisValueAtFraction, axisFractionAtValue, imagePointToData, dataToImagePoint, cssPointToImage, mplExtentToImageBox, hitTest, dragExceeded, anchorFromBox } from "../components/graph-interaction/geometry.mjs";

function runChecks(){
  let passed=0;
  function eq(a,b){if(a!==b)throw Error(`${a} != ${b}`);passed++}
  function near(a,b){if(!Number.isFinite(a)||Math.abs(a-b)>1e-10*Math.max(1,Math.abs(b)))throw Error(`${a} != ${b}`);passed++}
  function rejects(fn){let yes=false;try{fn()}catch{yes=true}eq(yes,true)}
  const linear={min:0,max:100,scale:"linear"},log={min:1,max:1000,scale:"log"},rev={min:100,max:0,scale:"linear"},rlog={min:10000,max:1,scale:"log"};
  near(axisValueAtFraction(.5,linear),50);near(axisValueAtFraction(.5,{min:1,max:10000,scale:"log"}),100);
  near(axisValueAtFraction(.25,rev),75);near(axisValueAtFraction(.5,rlog),100);
  near(axisFractionAtValue(75,rev),.25);near(axisFractionAtValue(100,rlog),.5);
  rejects(()=>axisValueAtFraction(.5,{min:0,max:100,scale:"log"}));rejects(()=>axisFractionAtValue(0,log));rejects(()=>axisValueAtFraction(.5,{min:1,max:1,scale:"linear"}));rejects(()=>axisValueAtFraction(NaN,linear));
  const box=[10,20,210,120],p={x:110,y:70},d1=imagePointToData(p,box,linear,linear),d2=imagePointToData(p,box,linear,log);
  near(d1.x,50);near(d1.y,50);near(d2.y,Math.sqrt(1000));eq(d2.inside,true);
  const back=dataToImagePoint(d2,box,linear,log);near(back.x,p.x);near(back.y,p.y);
  eq(imagePointToData({x:0,y:70},box,linear,log).inside,false);
  const css=cssPointToImage({x:100,y:140},{x:50,y:40},.5,2);near(css.x,100);near(css.y,50);
  eq(JSON.stringify(mplExtentToImageBox([120,200,220,260],[1,1,4,4],100)),JSON.stringify([20,140,120,200]));
  const hits=[{id:"plot",priority:1,box:[0,0,100,100]},{id:"middle-hidden",priority:5,box:[20,20,50,50],visible:false},{id:"legend",priority:3,box:[20,20,50,50]},{id:"series-c",priority:4,box:[25,25,40,40]}];
  eq(hitTest({x:30,y:30},hits).id,"series-c");eq(hitTest({x:30,y:30},[hits[3],hits[2],hits[1],hits[0]]).id,"series-c");eq(hitTest({x:200,y:200},hits),null);rejects(()=>hitTest({x:30,y:30},[hits[0],hits[0]]));
  eq(dragExceeded({x:0,y:0},{x:3,y:0}),false);eq(dragExceeded({x:0,y:0},{x:4,y:0}),true);
  const anchor=anchorFromBox([20,20,40,40],[0,0,100,100],{x:50,y:0});near(anchor.x,.7);near(anchor.y,.8);
  rejects(()=>imagePointToData(p,[0,0,0,1],linear,log));rejects(()=>cssPointToImage(p,{x:0,y:0},0));
  return passed;
}
console.log(runChecks() + " assertions passed");
