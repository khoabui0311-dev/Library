// Experimental JS screen-space picking, adapted in concept from mplcursors
// (c) 2016-present Antony Lee, Zlib license; altered implementation, not upstream.
// License: ../../sources/external/mplcursors/LICENSE.txt
// Pinned reference: src/mplcursors/_pick_info.py:205-258,277-317
// Input points must already be projected into one CSS-pixel frame and clipped by caller.
function nearestCurve(point,series,{mode="segment",radius=6}={}){
  if(!point||![point.x,point.y,radius].every(Number.isFinite)||radius<0||!["segment","point"].includes(mode)||!Array.isArray(series))throw new TypeError("Invalid picking input");
  let best=null, bestDist=radius;
  const ids=new Set();
  const valid=p=>p!==null&&p!==undefined&&Number.isFinite(p.x)&&Number.isFinite(p.y);
  for(const s of series){
    if(!s||typeof s.id!=="string"||!s.id||ids.has(s.id)||!Array.isArray(s.points))throw new TypeError("Invalid or duplicate series");
    ids.add(s.id);
    if(s.visible===false)continue;
    const accept=(x,y,target)=>{
      const distance=Math.hypot(point.x-x,point.y-y);
      if(distance<=bestDist&&(!best||distance<bestDist)){
        bestDist=distance;best={seriesId:s.id,screen:{x,y},distance,...target};
      }
    };
    for(let i=0;i<s.points.length;i++){
      const p=s.points[i];
      if(!valid(p)||p.visible===false)continue;
      if(p.rowId===null||p.rowId===undefined)throw new TypeError("Missing source row identity");
      // A projected vertex is a measured point; an interior projection is not.
      accept(p.x,p.y,{kind:"point",rowId:p.rowId,index:i});
      if(mode!=="segment"||i===0||p.breakBefore===true)continue;
      const a=s.points[i-1];
      if(!valid(a)||a.visible===false)continue;
      const dx=p.x-a.x,dy=p.y-a.y,len2=dx*dx+dy*dy;
      if(!Number.isFinite(len2)||len2===0)continue;
      const t=((point.x-a.x)*dx+(point.y-a.y)*dy)/len2;
      if(t<=0||t>=1)continue;
      accept(a.x+t*dx,a.y+t*dy,{kind:"segment",rowId:null,fromRowId:a.rowId,toRowId:p.rowId,fromIndex:i-1,toIndex:i,t});
    }
  }
  return best;
}
export { nearestCurve };
