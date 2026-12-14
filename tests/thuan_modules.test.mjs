// Analytical and behavior probes of exact extracted V3 modules, not scientific release certification.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import * as ref from '../sources/thuan-electrochemistry/modules/index.mjs';
const {Memb,Dunn,GCD,Instr,EC,RFB,Piezo,PzGlobal,Kin,XLSXIO,Mpr,Charts,PzSim,PzFit} = ref;
const close=(actual,expected,rtol=1e-8,atol=1e-12)=>assert.ok(Number.isFinite(actual)&&Math.abs(actual-expected)<=atol+rtol*Math.abs(expected),`${actual} != ${expected}`);
test('all 14 module namespaces import',()=>assert.equal(Object.keys(ref).length,14));
test('instrument table with explicit units',()=>{
 const t=Instr.fromRows([['Time/s','Ewe/V','I/mA'],...Array.from({length:6},(_,i)=>[i,.1*i,1+i])],'Data');
 assert.equal(t.n,6);close(t.cols.I[5],.006);close(t.cols.E[5],.5);
});
test('instrument contradictory header limitation remains visible',()=>{
 assert.equal(Instr.unitFactor('I','Current (mA)','A'),.001);
 assert.equal(Instr.unitFactor('t','Time','ms'),1);
});
test('MPR rejects invalid magic',()=>assert.throws(()=>Mpr.parse(new Uint8Array(100)),/not a BioLogic/));
test('CSV quoting and decimal comma export',()=>assert.equal(XLSXIO.csv({rows:[['a;b',.001],['x\ny',2]]},';'),'\ufeff"a;b";0,001\r\n"x\ny";2\r\n'));
test('XLSX writer returns ZIP signature',async()=>{
 const b=await XLSXIO.write([{name:'Synthetic',rows:[['Time (s)','Current (A)'],[0,.001],[1,.002]]}]).arrayBuffer();
 assert.deepEqual([...new Uint8Array(b).slice(0,4)],[80,75,3,4]);
});
test('Dunn signed synthetic coefficients',()=>{
 const items=[5,10,20,50,100].map(v=>({v,pos:[2*v+3*Math.sqrt(v)],neg:[-4*v-5*Math.sqrt(v)]}));
 const a=Dunn.fitPoint(items,[0,1,2,3,4],'pos',0),b=Dunn.fitPoint(items,[0,1,2,3,4],'neg',0);
 close(a.k1,2);close(a.k2,3);close(b.k1,-4);close(b.k2,-5);
});
test('Dunn missing interval limitation',()=>close(Dunn.charges([0,.25,.5,.75,1],[{v:100,pos:[.2,.2,NaN,.2,.2],neg:[-.2,-.2,NaN,-.2,-.2]}],'both')[0],1));
test('circuit evaluator analytical RC and CPE n=1',()=>{
 const f=1/(2*Math.PI*100*1e-4),{tree}=Memb.parseCircuit('R-p(R,C)');
 const z=Memb.zCircuit(tree,{R1:5,R2:100,C1:1e-4},f);close(z[0],55);close(z[1],-50);
 const q=Memb.parseCircuit('R-p(R,CPE)').tree;const y=Memb.zCircuit(q,{R1:5,R2:100,'CPE1.Q':1e-4,'CPE1.n':1},f);close(y[0],55);close(y[1],-50);
});
test('full equivalent circuit fitting recovers independent ideal RC',()=>{
 const {tree}=Memb.parseCircuit('R-p(R,C)');const f=Array.from({length:61},(_,i)=>10**(5-7*i/60));
 const z=f.map(f=>{let w=2*Math.PI*f*100*1e-4;return [5+100/(1+w*w),100*w/(1+w*w)]});
 const fit=Memb.fitCustom({f,x:z.map(a=>a[0]),y:z.map(a=>a[1])},tree,{init:{R1:6,R2:80,C1:.0002},starts:2});
 close(fit.P.R1,5);close(fit.P.R2,100);close(fit.P.C1,1e-4);assert.ok(fit.chi<1e-8);
});
test('conductivity geometry and Arrhenius known answer',()=>{
 close(Memb.sigma(100,{kind:'through',thick:100,area:1}),1e-4);close(Memb.sigma(100,{kind:'in',thick:100,gap:1,width:1}),1);
 const T=[20,30,40,50,60,70,80],s=T.map(t=>10*Math.exp(-40000/(Memb.RG*(t+273.15))));close(Memb.arrhenius(T,s,null,'s').Ea,40000);
});
test('Gaussian peak location height FWHM',()=>{
 const r=Kin.findPeak(x=>2*Math.exp(-.5*((x-.1)/.05)**2),-.3,.5,1,1,'zero',.1);
 assert.ok(r.valid);close(r.E,.1);close(r.h,2);close(r.fwhm,2*Math.sqrt(2*Math.log(2))*.05,1e-4);
});
test('GCD end-to-end ideal triangular cycle',()=>{
 const t=Array.from({length:201},(_,i)=>i/100),V=t.map(x=>x<=1?2*x:4-2*x);
 const info=GCD.build(t,V,1,{rest:false});assert.equal(info.cycles.length,1);
 const g=GCD.cycleMetrics(t,V,info,info.cycles[0],2,{ir:false,rel:false});close(g.Qdis,2);close(g.Cslope,1);close(g.Cint,1);close(g.Edis,2);close(g.CE,100);close(g.EE,100);
});
test('GCD measured current integration limitation: source 3 J vs exact 17/6 J',()=>{
 const info={seg:{segs:[{a:0,st:0,rest:0},{a:3,st:2,en:3,rest:0,b:3}]}};
 const g=GCD.cycleMetrics([0,1,2,3],[0,1,2,1],info,{ch:0,dis:1,chFull:true},2,{ir:false,rel:false,Iarr:[1,1,-1,-3],sd:-1});
 close(g.Qdis,2);close(g.Edis,3);assert.ok(Math.abs(g.Edis-17/6)>.1);
});
test('manual-range Tafel slope and Cdl',()=>{
 const j=Array.from({length:41},(_,i)=>10**(-3+i/20));const E=j.map(v=>.3+.06*Math.log10(v));
 close(EC.tafel(E,j,1,0,{lo:.002,hi:.05}).b,.06);
 const sets=[.005,.01,.02,.05,.1].map(v=>({v,E:[0,.1,.2,.3,.2,.1,0],j:[0,2*v,2*v,2*v,-2*v,-2*v,-2*v]}));close(EC.cdl(sets,.15).C,2);
});
test('hydrogen energy and FE zero limitation',()=>{close(EC.kWhPerKg(2,1),53.1807074054);assert.equal(EC.kWhPerKg(2,0),Infinity)});
test('RFB Nernst independent ideal full cell',()=>{
 const s=[.2,.3,.4,.5,.6,.7,.8],v=s.map(x=>1.2+2*RFB.Rg*298.15/RFB.F*Math.log(x/(1-x)));
 const r=RFB.nernst(s,v);close(r.E0,1.2);close(r.nFull,1);
});
test('piezo harmonic regression with polynomial drift',()=>{
 const t=Array.from({length:501},(_,i)=>i/100),y=t.map(x=>1+.2*x+.03*x*x+2*Math.sin(2*Math.PI*2*x+.4)+.3*Math.sin(2*Math.PI*4*x)+.4*Math.cos(2*Math.PI*6*x));
 const r=Piezo.lockin(t,y,2,0,5);close(r.amp,2);close(r.phase,.4);close(r.h2,.3);close(r.h3,.4);close(r.thd,.25);
});
test('CV digital simulation vs reversible Randles–Sevcik peak (2% tolerance)',()=>{
 const o={T:298.15,n:1,D:1e-5,c:1e-6,A:1,Ru:0,Cdl:0,v:.1,dE:.001,Ei:-.3,Ef:.3,cycles:1,k0:1,alpha:.5,E0:0};
 const r=Piezo.simCV(o),expected=.4463*o.n*Piezo.FC*o.A*o.c*Math.sqrt(o.n*Piezo.FC*o.v*o.D/(Piezo.RG*o.T));
 close(Math.max(...r.I),expected,.02);assert.equal(r.I.length,1200);
});
test('irregular-time exact exponential convolution of a linear ramp',()=>{
 const t=[0,.1,.8,1.3,4,10],z=PzGlobal.filt(t,t.map(x=>2*x),3);z.forEach((v,i)=>close(v,6*(1-Math.exp(-t[i]/3))));
});
test('band solver and inverse-fit linear solver known solution',()=>{
 const A=new PzSim.Band(3,1,1),M=[[4,1,0],[1,4,1],[0,1,4]];M.forEach((r,i)=>r.forEach((v,j)=>{if(Math.abs(i-j)<=1)A.set(i,j,v)}));
 const b=[6,12,14];A.factor().solve(Float64Array.from(b)).forEach((v,i)=>close(v,i+1));PzFit.solve(M,b).forEach((v,i)=>close(v,i+1));
});
test('plot ticks cover requested range',()=>{const t=Charts.niceTicks(-.13,.77,5);assert.ok(t.lo<=-.13&&t.hi>=.77&&t.ticks.length>=2)});
