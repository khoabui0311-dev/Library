// Rubber-band zoom geometry, based on SciPlotStudio app.js 1130-1148 (MIT architecture reference).
import {axisValueAtFraction} from './geometry.mjs';

// Coordinates are image pixels, scales are CSS pixels per image pixel.
// A drag must start inside the panel. Clamp the end to the panel, preserve axis direction.
export function zoomDomains(panel, start, end, {scaleX=1,scaleY=1,minCss=6}={}) {
  const box=panel?.box;
  if(!Array.isArray(box)||box.length!==4||!box.every(Number.isFinite)||box[2]<=box[0]||box[3]<=box[1]||
     ![start?.x,start?.y,end?.x,end?.y,scaleX,scaleY,minCss].every(Number.isFinite)||scaleX<=0||scaleY<=0||minCss<0)
    throw new RangeError('Invalid zoom geometry');
  const [l,t,r,b]=box;
  if(start.x<l||start.x>r||start.y<t||start.y>b)return null;
  const x=Math.max(l,Math.min(r,end.x)),y=Math.max(t,Math.min(b,end.y));
  if(Math.abs(x-start.x)*scaleX<minCss||Math.abs(y-start.y)*scaleY<minCss||x===start.x||y===start.y)return null;
  const xf=[(Math.min(x,start.x)-l)/(r-l),(Math.max(x,start.x)-l)/(r-l)];
  const yf=[(b-Math.max(y,start.y))/(b-t),(b-Math.min(y,start.y))/(b-t)];
  const domain=(axis,f)=>({limits:f.map(v=>axisValueAtFraction(v,axis)),scale:axis.scale});
  const out={x:domain(panel.x,xf),y:domain(panel.y,yf)};
  if(panel.y2)out.y2=domain(panel.y2,yf);
  return out;
}

// Reset to the supplied original view, NOT a new autoscale or data analysis.
export function originalDomains(panel) {
  const out={};
  for(const key of ['x','y','y2']){
    const a=panel[key];if(key==='y2'&&!a)continue;
    axisValueAtFraction(0,a);axisValueAtFraction(1,a);
    out[key]={limits:[a.min,a.max],scale:a.scale};
  }
  return out;
}
