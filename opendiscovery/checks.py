"""Deterministic arithmetic sanity checks, never evidence verification."""
import math
class CheckError(ValueError): pass
def finite(x,name):
    if type(x) not in (int,float) or not math.isfinite(x) or abs(x)>1e15:raise CheckError(f"Invalid finite number: {name}")
    return x
def bounded(x,name,low,high):
    v=finite(x,name)
    if not low<=v<=high:raise CheckError(f"{name} outside allowed domain")
    return v
def check(v):
    if v is None:return None
    if not isinstance(v,dict):raise CheckError("Calculation must be an object")
    kind=v.get("type","sum")
    if kind=="sum":
        parts=v.get("parts");total=v.get("reported_total")
        if not isinstance(parts,list) or not 1<=len(parts)<=100 or any(type(x)!=int or abs(x)>10**12 for x in parts) or type(total)!=int or abs(total)>10**12:raise CheckError("Sum requires integer parts and reported_total")
        return {"type":"sum","parts":parts,"reported_total":total,"computed_total":sum(parts),"difference":sum(parts)-total,"flag":sum(parts)!=total,"caveat":"Arithmetic only. Verify each extracted value and whether parts are exhaustive and disjoint."}
    if kind=="percent":
        num=bounded(v.get("numerator"),"numerator",0,1e12);den=bounded(v.get("denominator"),"denominator",1,1e12)
        reported=bounded(v.get("reported_percent"),"reported percent",0,1e6); decimals=v.get("decimals",1)
        if num>den or type(decimals)!=int or not 0<=decimals<=6:raise CheckError("Invalid percentage inputs")
        result=100*num/den;tol=.5*10**(-decimals)
        return {"type":kind,"numerator":num,"denominator":den,"reported_percent":reported,"decimals":decimals,"computed_percent":result,"difference":result-reported,"flag":abs(result-reported)>tol+1e-10,"caveat":"Only comparable raw percentages. Weighted, adjusted or missing-data denominators may differ."}
    if kind=="interval":
        low=finite(v.get("lower"),"lower");high=finite(v.get("upper"),"upper");est=finite(v.get("estimate"),"estimate")
        if low>high:raise CheckError("Interval lower bound exceeds upper bound")
        return {"type":kind,"lower":low,"upper":high,"estimate":est,"flag":not low<=est<=high,"caveat":"Estimate outside interval warrants checking definitions, rounding and whether the interval corresponds to that estimate. Some intervals need not include the estimator."}
    if kind=="ci_p":
        low=finite(v.get("lower"),"lower");high=finite(v.get("upper"),"upper");null=finite(v.get("null"),"null");p=bounded(v.get("p"),"p",0,1);alpha=bounded(v.get("alpha",.05),"alpha",1e-10,.5)
        if low>high or v.get("same_two_sided_test") is not True:raise CheckError("Require stated same two-sided hypothesis/test and matching confidence level")
        excludes=low>null or high<null
        boundary=abs(p-alpha)<1e-10 or low==null or high==null
        return {"type":kind,"lower":low,"upper":high,"null":null,"p":p,"alpha":alpha,"same_two_sided_test":True,"flag":not boundary and excludes!=(p<alpha),"boundary":boundary,"caveat":"Conditional check only. Verify matching estimator, null, test, confidence level, sidedness, multiplicity, rounding and method. Not proof of a statistical error."}
    raise CheckError("Unsupported calculation type")
