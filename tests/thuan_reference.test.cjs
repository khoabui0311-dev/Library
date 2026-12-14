// Reference behavior only, including known defects. NOT a release certification.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const root=path.join(__dirname,'..','sources','thuan-electrochemistry','excerpts');
function get(file,ret,pre=''){return new Function(pre+'\n'+fs.readFileSync(path.join(root,file),'utf8')+'\nreturn '+ret)()}
let n=0;function check(name,fn){fn();n++;console.log('PASS reference behavior: '+name)}
check('conductivity',()=>{let f=get('conductivity.js','sigma');assert.equal(f(100,{kind:'through',thick:100,area:1}),.0001);assert.equal(f(100,{kind:'in',thick:100,gap:1,width:1}),1)});
check('sparse cycle limitation',()=>assert.equal(get('cycles.js','cycleInfo')([0,.25,.5,.75,1,.75,.5,.25,0]).cycles.length,0));
check('dense cycle',()=>assert.equal(get('cycles.js','cycleInfo')([...Array.from({length:101},(_,i)=>i/100),...Array.from({length:100},(_,i)=>1-(i+1)/100)]).cycles.length,1));
check('Dunn k1 k2',()=>{let f=get('dunn.js','fitPoint');let a=[5,10,20,50,100].map(v=>({v,pos:[2*v+3*Math.sqrt(v)]}));let p=f(a,[0,1,2,3,4],'pos',0);assert.ok(Math.abs(p.k1-2)<1e-10&&Math.abs(p.k2-3)<1e-10)});
check('two-point limitation',()=>{let f=get('dunn.js','fitPoint');let a=[5,10].map(v=>({v,pos:[2*v+3*Math.sqrt(v)]}));assert.equal(f(a,[0,1],'pos',0).n,2)});
check('missing intervals limitation',()=>assert.equal(get('dunn.js','charges')([0,.25,.5,.75,1],[{v:100,pos:[.2,.2,NaN,.2,.2],neg:[-.2,-.2,NaN,-.2,-.2]}],'both')[0],1));
check('hydrogen energy',()=>assert.ok(Math.abs(get('electrolyzer.js','kWhPerKg')(2,1)-53.1807074054)<1e-9));
check('invalid FE limitation',()=>assert.equal(get('electrolyzer.js','kWhPerKg')(2,0),Infinity));
check('partial frequency limitation',()=>{let f=get('orient.js','orient','const fin=Number.isFinite,mean=a=>a.reduce((s,v)=>s+v,0)/a.length;');assert.ok(Number.isNaN(f({f:[100,10,NaN],x:[1,2,3],y:[3,2,1]}).f[0]))});
check('GCD trapezoid',()=>assert.equal(get('gcd_integration.js','integ')([0,1,2],[0,1,2],0,2),2));
console.log(n+' reference checks, not scientific release certification.');
