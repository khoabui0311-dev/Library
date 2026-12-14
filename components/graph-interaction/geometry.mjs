// Adapted from SciPlotStudio (c) 2026 Lê Hoài Phong; MIT upstream notice in ../../sources/phong-sciplot/original/sciplot/LICENSE.
// Source: app.js 1055–1129; studio.py 897–900. Independent axis scales, full precision and stable IDs added.
// Experimental, not a production graph renderer. No DOM, solver or external dependencies.
function validateAxis(axis) {
  if (!axis || !Number.isFinite(axis.min) || !Number.isFinite(axis.max) || axis.min===axis.max || !["linear","log"].includes(axis.scale) || (axis.scale==="log"&&(axis.min<=0||axis.max<=0))) throw new RangeError("Invalid axis domain or scale");
}

function axisValueAtFraction(f, axis) {
  validateAxis(axis);
  if (!Number.isFinite(f)) throw new RangeError("Invalid fraction");
  const v=axis.scale==="log" ? 10**(Math.log10(axis.min)+f*(Math.log10(axis.max)-Math.log10(axis.min))) : axis.min+f*(axis.max-axis.min);
  if(!Number.isFinite(v)||(axis.scale==="log"&&v<=0))throw new RangeError("Invalid transformed value");
  return v;
}

function axisFractionAtValue(v, axis) {
  validateAxis(axis);
  if(!Number.isFinite(v)||(axis.scale==="log"&&v<=0))throw new RangeError("Invalid data value");
  return axis.scale==="log"?(Math.log10(v)-Math.log10(axis.min))/(Math.log10(axis.max)-Math.log10(axis.min)):(v-axis.min)/(axis.max-axis.min);
}

function validateBox(box) {
  if(!Array.isArray(box)||box.length!==4||!box.every(Number.isFinite)||box[2]<=box[0]||box[3]<=box[1])throw new RangeError("Invalid box");
}

function imagePointToData(point, box, xAxis, yAxis) {
  validateBox(box);
  if(!point||!Number.isFinite(point.x)||!Number.isFinite(point.y))throw new RangeError("Invalid point");
  const fx=(point.x-box[0])/(box[2]-box[0]),fy=(box[3]-point.y)/(box[3]-box[1]);
  return {x:axisValueAtFraction(fx,xAxis),y:axisValueAtFraction(fy,yAxis),fx,fy,inside:fx>=0&&fx<=1&&fy>=0&&fy<=1};
}

function dataToImagePoint(point, box, xAxis, yAxis) {
  validateBox(box);
  const fx=axisFractionAtValue(point.x,xAxis),fy=axisFractionAtValue(point.y,yAxis);
  return {x:box[0]+fx*(box[2]-box[0]),y:box[3]-fy*(box[3]-box[1])};
}

function cssPointToImage(point, origin, scaleX, scaleY=scaleX) {
  if(![point.x,point.y,origin.x,origin.y,scaleX,scaleY].every(Number.isFinite)||scaleX<=0||scaleY<=0)throw new RangeError("Invalid CSS mapping");
  return {x:(point.x-origin.x)/scaleX,y:(point.y-origin.y)/scaleY};
}

function mplExtentToImageBox(extent, tightBoxInches, dpi) {
  validateBox(extent);validateBox(tightBoxInches);
  if(!Number.isFinite(dpi)||dpi<=0)throw new RangeError("Invalid DPI");
  return [extent[0]-tightBoxInches[0]*dpi,tightBoxInches[3]*dpi-extent[3],extent[2]-tightBoxInches[0]*dpi,tightBoxInches[3]*dpi-extent[1]];
}

function hitTest(point, hits) {
  if(!point||![point.x,point.y].every(Number.isFinite)||!Array.isArray(hits))throw new TypeError("Invalid hit test");
  let best=null;const ids=new Set();
  for(const h of hits){
    if(typeof h.id!=="string"||!h.id||ids.has(h.id)||!Number.isFinite(h.priority))throw new TypeError("Invalid or duplicate hit identity");
    ids.add(h.id);validateBox(h.box);
    if(h.visible===false)continue;
    const [l,t,r,b]=h.box;
    if(point.x>=l&&point.x<=r&&point.y>=t&&point.y<=b&&(!best||h.priority>=best.priority))best=h;
  }
  return best;
}

function dragExceeded(start, now, cssThreshold=3) {
  if(![start.x,start.y,now.x,now.y,cssThreshold].every(Number.isFinite)||cssThreshold<0)throw new RangeError("Invalid drag");
  return Math.hypot(now.x-start.x,now.y-start.y)>cssThreshold;
}

function anchorFromBox(objectBox, axesBox, delta={x:0,y:0}) {
  validateBox(objectBox);validateBox(axesBox);
  if(![delta.x,delta.y].every(Number.isFinite))throw new RangeError("Invalid delta");
  return {x:(objectBox[0]+delta.x-axesBox[0])/(axesBox[2]-axesBox[0]),y:(axesBox[3]-objectBox[1]-delta.y)/(axesBox[3]-axesBox[1])};
}

export { axisValueAtFraction, axisFractionAtValue, imagePointToData, dataToImagePoint, cssPointToImage, mplExtentToImageBox, hitTest, dragExceeded, anchorFromBox };
