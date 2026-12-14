"""Independent known-answer utilities. Units are explicit in signatures.
No runtime imports of restricted reference code. No auto scientific assumptions.
"""
from dataclasses import dataclass
import csv, io, re, math, hashlib
import numpy as np

class ValidationError(ValueError): pass

def parse_number(value, *, decimal):
    if decimal not in ('.',','): raise ValidationError('Explicit decimal separator required')
    if isinstance(value,bool): raise ValidationError('Boolean is not a number')
    s=str(value).strip().replace('−','-')
    if decimal==',':
        if '.' in s: raise ValidationError('Conflicting decimal separator')
        s=s.replace(',','.')
    elif ',' in s: raise ValidationError('Conflicting decimal separator')
    if not re.fullmatch(r'[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?',s): raise ValidationError(f'Invalid number: {value!r}')
    x=float(s)
    if not math.isfinite(x): raise ValidationError('Nonfinite number')
    return x

def read_table(text, *, delimiter, header_rows=1):
    """Preserve all CSV fields as strings and stable column IDs; no numeric guessing."""
    if delimiter not in (',',';','\t') or header_rows not in (0,1,2,3): raise ValidationError('Explicit delimiter/header count required')
    rows=list(csv.reader(io.StringIO(text.lstrip('\ufeff')),delimiter=delimiter,strict=True))
    if len(rows)<=header_rows: raise ValidationError('No data rows')
    width=max(map(len,rows));
    if not width: raise ValidationError('Empty table')
    # Ragged tables are not silently padded or truncated.
    if any(len(r)!=width for r in rows): raise ValidationError('Ragged rows; resolve mapping')
    cols=[{'id':f'c{i+1}','label':' '.join(r[i] for r in rows[:header_rows] if r[i]) or f'Column {i+1}'} for i in range(width)]
    return {'columns':cols,'rows':rows[header_rows:],'header_rows':header_rows,'source_sha256':hashlib.sha256(text.encode()).hexdigest()}

def _vec(x,name,*,finite=True):
    a=np.asarray(x,dtype=float)
    if a.ndim!=1 or a.size<2 or (finite and not np.isfinite(a).all()): raise ValidationError(f'Invalid vector {name}')
    return a

def _positive(*v):
    if any(not math.isfinite(x) or x<=0 for x in v): raise ValidationError('Expected finite positive inputs')

def _time(t):
    t=_vec(t,'coordinate')
    if np.any(np.diff(t)<=0): raise ValidationError('Coordinates must be strictly increasing')
    return t

@dataclass(frozen=True)
class Integral:
    value:float
    coverage:float
    omitted_intervals:int

def integrate(x,y,*,allow_partial=False):
    x=_time(x); y=_vec(y,'y',finite=False)
    if len(x)!=len(y): raise ValidationError('Length mismatch')
    dx=np.diff(x); ok=np.isfinite(y[:-1])&np.isfinite(y[1:]); coverage=float(dx[ok].sum()/dx.sum())
    if not ok.any() or (not ok.all() and not allow_partial): raise ValidationError('Incomplete integration coverage')
    return Integral(float(np.sum(dx[ok]*(y[:-1][ok]+y[1:][ok])/2)),coverage,int((~ok).sum()))

def integrate_power(time_s,current_A,voltage_V):
    """Signed energy in J; piecewise linear interpolation of I and V.
    Caller must segment switching discontinuities; no hidden rectification.
    """
    t=_time(time_s); i=_vec(current_A,'current'); v=_vec(voltage_V,'voltage')
    if not len(t)==len(i)==len(v): raise ValidationError('Length mismatch')
    return float(np.sum(np.diff(t)/6*(2*i[:-1]*v[:-1]+i[:-1]*v[1:]+i[1:]*v[:-1]+2*i[1:]*v[1:])))

def conductivity(resistance_ohm, *, geometry, thickness_um, area_cm2=None, gap_cm=None, width_cm=None):
    """S/cm; explicit geometry, no assumed electrode area."""
    _positive(resistance_ohm,thickness_um); thick=thickness_um*1e-4
    if geometry=='through':
        if area_cm2 is None: raise ValidationError('Area required')
        _positive(area_cm2); return thick/(resistance_ohm*area_cm2)
    if geometry=='in-plane':
        if gap_cm is None or width_cm is None: raise ValidationError('Gap and width required')
        _positive(gap_cm,width_cm); return gap_cm/(resistance_ohm*width_cm*thick)
    raise ValidationError('Unknown geometry')

def propagate_sum(covariance):
    """Standard uncertainty of a sum; unknown covariance is not zero."""
    a=np.asarray(covariance,dtype=float)
    if a.ndim!=2 or a.shape[0]!=a.shape[1] or not a.size or not np.isfinite(a).all(): raise ValidationError('Unknown or invalid covariance')
    if not np.allclose(a,a.T,rtol=1e-10,atol=0): raise ValidationError('Covariance must be symmetric')
    scale=max(float(np.max(np.abs(a))),np.finfo(float).tiny)
    if np.min(np.linalg.eigvalsh(a/scale)) < -1e-10: raise ValidationError('Covariance is not PSD')
    return math.sqrt(max(float(a.sum()),0))

def dunn_point(scan_rate_V_s,current_A):
    """OLS in transformed coordinates: I/sqrt(v)=k1 sqrt(v)+k2.
    This is not a full CV analysis. Caller selects a single branch/potential.
    """
    v=_vec(scan_rate_V_s,'scan rate'); i=_vec(current_A,'current',finite=False)
    if len(v)!=len(i) or np.any(v<=0): raise ValidationError('Invalid scan rates')
    ok=np.isfinite(i);v=v[ok];i=i[ok]
    if len(np.unique(v))<3: raise ValidationError('At least three distinct finite scan rates required')
    x=np.sqrt(v); y=i/x; A=np.column_stack((x,np.ones_like(x))); coeff,_,rank,_=np.linalg.lstsq(A,y,rcond=None)
    if rank<2: raise ValidationError('Rank-deficient design')
    residual=y-A@coeff; sse=float(residual@residual); sst=float(np.sum((y-y.mean())**2))
    r2=None if sst==0 else 1-sse/sst
    warnings=[]
    if coeff[0]*coeff[1]<0: warnings.append('opposing coefficient signs: mechanistic interpretation requires review')
    return {'k1':float(coeff[0]),'k2':float(coeff[1]),'r2_transformed':r2,'n':len(v),'n_distinct':len(np.unique(v)),'residual_A':(i-(coeff[0]*v+coeff[1]*x)).tolist(),'warnings':warnings}

def arrhenius(temperature_K,conductivity_S_cm):
    """Unweighted ln(sigma)=ln(sigma0)-Ea/(R*T), Ea J/mol."""
    t=_vec(temperature_K,'temperature'); s=_vec(conductivity_S_cm,'conductivity')
    if len(t)!=len(s) or np.any(t<=0) or np.any(s<=0) or len(np.unique(t))<3: raise ValidationError('Need three distinct positive temperatures and positive conductivity')
    m,b=np.polyfit(1/t,np.log(s),1); residual=np.log(s)-(m/t+b)
    return {'Ea_J_mol':float(-m*8.314462618),'sigma0_S_cm':float(np.exp(b)),'rss_log':float(residual@residual)}

def rc_impedance(frequency_Hz,rs_ohm,r_ohm,c_F):
    """One analytic topology only: Rs + (R || C), complex Z convention."""
    f=_vec(frequency_Hz,'frequency');_positive(r_ohm,c_F)
    if np.any(f<=0) or not math.isfinite(rs_ohm) or rs_ohm<0: raise ValidationError('Invalid frequency or series resistance')
    return rs_ohm+r_ohm/(1+1j*2*np.pi*f*r_ohm*c_F)

def hydrogen_energy(cell_voltage_V,faradaic_efficiency_fraction):
    _positive(cell_voltage_V,faradaic_efficiency_fraction)
    if faradaic_efficiency_fraction>1: raise ValidationError('FE exceeds unity; review measurement')
    return 2*96485.332*cell_voltage_V/(2.01588*faradaic_efficiency_fraction*3600)
