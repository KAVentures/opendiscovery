"""Structural self-review gate; an attestation is not independently verified evidence."""
import hashlib,json
from . import checks as arithmetic, core

class VerificationError(ValueError): pass
def canon(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False)
def hash_value(v):return hashlib.sha256(canon(v).encode()).hexdigest()
def note(v,key):
    if not isinstance(v,str) or not 15<=len(v.strip())<=8000:raise VerificationError("Self-verification requires substantive "+key)
    return v.strip()
def validate(result, *, review=False):
    ev=result.get("evidence")
    if not isinstance(ev,list) or not 1<=len(ev)<=20:raise VerificationError("Require 1–20 evidence entries")
    raw=result.get("self_verification")
    if not isinstance(raw,dict) or raw.get("protocol_version")!=1:raise VerificationError("Missing versioned self_verification record")
    core.fields(raw,"self_verification",template())
    positive=result.get("verdict")=="support" if review else result.get("category")!="negative_result"
    checks=raw.get("evidence_checks")
    if not isinstance(checks,list) or len(checks)!=len(ev):raise VerificationError("Recheck each evidence entry")
    seen=set()
    for x in checks:
        if isinstance(x,dict):core.fields(x,"evidence check",template()["evidence_checks"][0])
        if not isinstance(x,dict) or type(x.get("index"))!=int or not 0<=x["index"]<len(ev) or x["index"] in seen:raise VerificationError("Evidence check indices must be unique and exhaustive")
        seen.add(x["index"])
        if x.get("access") not in {"primary_fulltext","primary_data","abstract","metadata","unavailable"}:raise VerificationError("Declare actual evidence access")
        note(x.get("source_version"),"source version");note(x.get("locator_check"),"locator check")
        if type(x.get("reopened"))!=bool:raise VerificationError("Declare whether you actually reopened each source")
        if positive and (x["access"] not in {"primary_fulltext","primary_data"} or x["reopened"] is not True):raise VerificationError("Positive findings/support require primary evidence reopened; otherwise report uncertainty or negative result")
    for k in ("counterevidence","alternative_explanations","novelty_search","correction_search","calculation_reproduction","remaining_uncertainty"):
        note(raw.get(k),k)
    if raw.get("disposition") not in ({"supported"} if positive else {"negative","inconclusive","rejected"}):raise VerificationError("Disposition conflicts with submission")
    if not review and result.get("category")=="numerical":
        if not isinstance(result.get("calculation"),dict):raise VerificationError("Numerical findings require machine-checkable calculation")
        if not arithmetic.check(result["calculation"])["flag"]:raise VerificationError("The supplied calculation shows no discrepancy; report a negative_result instead of a numerical finding")
    # Bind the attestation to the complete submitted result, including calculation inputs.
    return {"protocol_version":1,"attestation":raw,"result_sha256":hash_value(result),"status":"self_attested_not_independently_verified"}

def template():
    return {"protocol_version":1,"evidence_checks":[{"index":0,"access":"primary_fulltext|primary_data|abstract|metadata|unavailable","source_version":"actual version/date or explicitly unknown","locator_check":"what was checked and observed","reopened":False}],"counterevidence":"searches and contrary evidence","alternative_explanations":"compare definitions, populations, methods","novelty_search":"queries, dates and prior similar work","correction_search":"versions, errata, retractions and unresolved status","calculation_reproduction":"independent recomputation or reason not applicable","remaining_uncertainty":"missing evidence and limits","disposition":"supported|negative|inconclusive|rejected"}
