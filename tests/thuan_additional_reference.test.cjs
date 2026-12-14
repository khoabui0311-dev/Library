// Additional source-reference behavior checks; not production certification.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const root=path.join(__dirname,'..','sources','thuan-electrochemistry','excerpts');
const get=(file,ret,pre='')=>new Function(pre+'\n'+fs.readFileSync(path.join(root,file),'utf8')+'\nreturn '+ret)();
let n=0;function check(name,fn){fn();n++;console.log('PASS reference behavior: '+name)}
check('lock-in amplitude, phase, harmonics and THD',()=>{const f=get('lockin.js','lockin','const fin=Number.isFinite,mean=a=>a.reduce((s,v)=>s+v,0)/a.length;');const t=Array.from({length:501},(_,j)=>j/100);const y=t.map(x=>1+.2*x+.03*x*x+2*Math.sin(2*Math.PI*2*x+.4)+.3*Math.sin(2*Math.PI*4*x)+.4*Math.cos(2*Math.PI*6*x));const p=f(t,y,2,0,5);assert.ok(Math.abs(p.amp-2)<1e-9&&Math.abs(p.phase-.4)<1e-9&&Math.abs(p.h2-.3)<1e-9&&Math.abs(p.h3-.4)<1e-9&&Math.abs(p.thd-.25)<1e-9)});check('zero signal THD undefined',()=>{const f=get('lockin.js','lockin','const fin=Number.isFinite,mean=a=>a.reduce((s,v)=>s+v,0)/a.length;');const t=Array.from({length:501},(_,j)=>j/100);assert.ok(Number.isNaN(f(t,t.map(()=>0),2,0,5).thd))});
check('linear-ramp convolution',()=>{const f=get('convolution.js','filt');const t=[0,.1,.8,1.3,4,10];const z=f(t,t.map(x=>2*x),3);assert.ok(Math.max(...Array.from(z,(v,i)=>Math.abs(v-6*(1-Math.exp(-t[i]/3)))))<1e-12)});

check('cycle-named sheet skipped',()=>{const f=get('import_tables.js','parseRows',"const num=x=>typeof x==='number'?x:NaN;");assert.equal(f([['E','I'],[0,1],[1,2],[2,3]],'Cycle 1').skip,true)});
check('timestamp month/day',()=>assert.equal(new Date(get('import_tables.js','startOf')('Acquisition started on : 04/05/2026 10:00:00')).toISOString(),'2026-04-05T10:00:00.000Z'));
console.log(n+' additional reference checks, not scientific release certification.');
