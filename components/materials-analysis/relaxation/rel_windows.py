# VitriFit © 2025 Vo Khoa Bui. Academic and Research License. See LICENSE and SOURCE.json.
import math
import sys
from scipy.stats import t as student_t
from rel_policy import temperature_means
from rel_kinetics import R_GAS
from rel_inputs import kinetic_inputs, require_unique_curves, eligibility_for_sample, no_eligible_message


def fit_observed_window(rows, lo, hi, index):
    """Regress observed intervals in one inclusive Celsius window, retaining membership."""
    if not (math.isfinite(lo) and math.isfinite(hi) and lo <= hi):
        raise ValueError("Expected a finite ordered temperature window")
    membership=[]
    points=[]
    for r in rows:
        if not math.isfinite(r["temperature_c"]) or r["temperature_c"] <= -273.15:
            raise ValueError("Temperatures must be finite and above absolute zero")
        if r["parent_excluded"]:
            reason="outside_parent_window"
        elif not lo<=r["temperature_c"]<=hi:
            reason="outside_selected_window"
        elif r["observed"]["status"]!="observed_interpolation":
            reason=r["observed"]["status"]
        else:
            reason=None
            if not math.isfinite(r["reference_time_s"]) or r["reference_time_s"] < 0:
                raise ValueError("Invalid reference time")
            points.append(r)
        membership.append({"run_id":r["run_id"],"revision_id":r["revision_id"],
                           "included":reason is None,"reason":reason})
    temps=[p["temperature_c"] for p in points]
    times=[p["observed"]["elapsed_interval_s"] for p in points]
    raw_means=temperature_means(temps,times)
    means=[{"temperature_c":m["temperature_c"],"x_1000_per_k":1000/(m["temperature_c"]+273.15),
            "mean_ln_interval":m["mean_ln_tau"],"n_replicates":m["n_replicates"]} for m in raw_means]
    n=len(means)
    refs=[p["reference_time_s"] for p in points]
    warnings=[]
    result={"window_index":index,"min_c":lo,"max_c":hi,"membership":membership,
            "n_observations":len(points),"n_distinct_temperatures":n,
            "retained_temperature_range_c":[min(temps),max(temps)] if temps else None,
            "reference_time_range_s":[min(refs),max(refs)] if refs else None,
            "temperature_means":means,"status":"insufficient_distinct_temperatures",
            "Ea_kj_mol":None,"Ea_std_kj_mol":None,"Ea_ci95_kj_mol":None,"ci_df":None,
            "slope_k":None,"intercept":None,"r2_temperature_means":None,"r2_observations":None,
            "fitted_curve":None,"warnings":warnings}
    if len(set(refs))>1:
        warnings.append("Different retained reference times among included curves; the interval is not an intrinsic tau.")
    if any(p["internal_mask_gaps"] for p in points):
        warnings.append("Included curves contain other masked gaps; hidden events cannot be ruled out.")
    no_reach=sum(m["reason"]=="not_reached" for m in membership)
    if no_reach:
        warnings.append(f"{no_reach} selected curve(s) did not reach threshold; complete-case slope may be selection-biased.")
    if n<2:
        return result
    xs=[m["x_1000_per_k"] for m in means]
    ys=[m["mean_ln_interval"] for m in means]
    xbar=math.fsum(xs)/n
    ybar=math.fsum(ys)/n
    dx=[x-xbar for x in xs]
    dy=[y-ybar for y in ys]
    sxx=math.fsum(v*v for v in dx)
    if sxx<=0 or not math.isfinite(sxx):
        result["status"]="numerically_unavailable"
        warnings.append("Inverse-temperature predictor has no resolved variation.")
        return result
    beta=math.fsum(x*y for x,y in zip(dx,dy))/sxx  # slope vs 1000/T
    slope=1000*beta
    ea=beta*R_GAS  # R in J/mol/K; x=1000/T gives Ea in kJ/mol
    intercept=ybar-beta*xbar
    if not all(math.isfinite(v) for v in (beta,slope,ea,intercept)):
        result["status"]="numerically_unavailable"
        warnings.append("Regression parameters are outside numeric range.")
        return result
    prediction=lambda x:ybar+beta*(x-xbar)
    residuals=[y-prediction(x) for x,y in zip(xs,ys)]
    sse=math.fsum(v*v for v in residuals)
    grid=[min(xs)+(max(xs)-min(xs))*i/99 for i in range(100)]
    grid[0],grid[-1]=min(xs),max(xs)
    pred=[prediction(x) for x in grid]
    if not all(math.isfinite(v) for v in pred+[sse]):
        result["status"]="numerically_unavailable"
        return result
    result.update(status="available",Ea_kj_mol=ea,slope_k=slope,intercept=intercept,
                  fitted_curve={"x_1000_per_k":grid,"ln_interval":pred,
                    "measured_window_c":[min(temps),max(temps)],"extrapolated":False})
    if beta<=0:
        warnings.append("Nonpositive slope; slowing on cooling not established.")
    if n==2:
        warnings.append("Two-temperature slope only; R² and conditional Ea uncertainty withheld.")
        return result
    sst=math.fsum(v*v for v in dy)
    if any(not math.isfinite(p[key]) for p in points for key in ("ln_interval", "x_1000_per_k")):
        raise ValueError("Invalid transformed observation")
    raw_y=[p["ln_interval"] for p in points]
    ym=math.fsum(raw_y)/len(raw_y)
    obs_sst=math.fsum((y-ym)**2 for y in raw_y)
    obs_sse=math.fsum((p["ln_interval"]-prediction(p["x_1000_per_k"]))**2 for p in points)
    def r2(err,total):
        score=1-err/total if total>0 else None
        return score if score is not None and math.isfinite(score) else None
    result.update(r2_temperature_means=r2(sse,sst),r2_observations=r2(obs_sse,obs_sst))
    if n==3:
        warnings.append("Only one residual degree of freedom; conditional interval is weak evidence.")
    floor=64*sys.float_info.epsilon*max(1.,*(abs(y) for y in ys))
    if max(map(abs,residuals))<=floor:
        warnings.append("Residual variation is not numerically resolved; no conditional Ea interval.")
        return result
    se=R_GAS*math.sqrt((sse/(n-2))/sxx)
    margin=float(student_t.ppf(.975,n-2))*se
    ends=[ea-margin,ea+margin]
    if math.isfinite(se) and all(math.isfinite(v) for v in ends) and se>0:
        result.update(Ea_std_kj_mol=se,Ea_ci95_kj_mol=ends,ci_df=n-2)
    else:
        warnings.append("Conditional Ea interval numerically unavailable.")
    return result
