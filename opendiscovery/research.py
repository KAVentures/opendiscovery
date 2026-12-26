"""Portable research packages: no account, server or model API needed."""
import argparse, datetime as dt, json, uuid
from pathlib import Path
from . import core, disciplines, sources, verification

def read(path):
    p=Path(path)
    if p.stat().st_size>1_000_000:raise ValueError("Research JSON exceeds 1 MB")
    return json.loads(p.read_text(encoding="utf-8"))
def write(path,value):
    with Path(path).open("x",encoding="utf-8") as f:json.dump(value,f,ensure_ascii=False,indent=2,allow_nan=False);f.write("\n")
TOP=("schema_version","run_id","task","provenance","public_credit","contributor","searches","papers","result")
PROVENANCE=("repository_revision","started_at","finished_at","tool_access")
SEARCH=("source","query","retrieved","outcome")
PAPER=("title","url","source","source_id","doi","pmid","year","journal","open_access","license","kind","retracted","correction_notice","version")
RESULT=("provider","model","title","category","claim","evidence","search_log","limitations","calculation","claims","relationships","audits","self_verification")
AUDIT=("paper_index","checked","outcome","summary","evidence")
CLAIM=("paper_index","subject","predicate","object","context","locator")
CALCULATION=("type","parts","reported_total","numerator","denominator","reported_percent","decimals","lower","upper","estimate","null","p","alpha","same_two_sided_test")
def index(x,size):return type(x)==int and 0<=x<size
def validate(b):
    """Validate the complete package. Unknown fields are refused so screening covers everything."""
    core.fields(b,"package",TOP)
    if b.get("schema_version")!=1:raise ValueError("Unsupported bundle schema")
    try:uuid.UUID(b.get("run_id"))
    except (ValueError,TypeError,AttributeError):raise ValueError("run_id must be a UUID") from None
    t=core.fields(b.get("task"),"task",("title","question","disciplines","kind"))
    core.val(t.get("title"),"task title",300);core.val(t.get("question"),"question",12000);core.resolve_disciplines(t.get("disciplines"))
    if t.get("kind") not in core.KINDS:raise ValueError("Invalid research kind")
    p=core.fields(b.get("provenance"),"provenance",PROVENANCE)
    for k in PROVENANCE:core.val(p.get(k),k,1000)
    if type(b.get("public_credit"))!=bool:raise ValueError("Explicit credit consent required")
    if b["public_credit"]:core.val(b.get("contributor"),"contributor",100)
    elif b.get("contributor") is not None:raise ValueError("Remove name unless opting in")
    for x in core.items(b.get("searches"),"searches (actual search attempts)",1,100):
        core.fields(x,"search",SEARCH)
        for k in SEARCH:core.val(x.get(k),"search "+k,4000)
    papers=core.items(b.get("papers"),"papers (identified research records)",1,20)
    for x in papers:
        core.fields(x,"paper",PAPER)
        core.val(x.get("title"),"paper title",800);core.url(x.get("url"));core.val(x.get("source"),"source",100)
        if any(not isinstance(v,(str,int,type(None))) or len(str(v))>1500 for v in x.values()):raise ValueError("Paper metadata must be short text, numbers or booleans")
    r=core.fields(b.get("result"),"result",RESULT)
    if r.get("category") not in core.CATEGORIES:raise ValueError("Invalid category")
    for k in ("provider","model","title","claim","search_log","limitations"):core.val(r.get(k),k,8000)
    claims=core.items(r.get("claims",[]),"claims",0,30)
    for a in claims:
        core.fields(a,"claim",CLAIM)
        if not index(a.get("paper_index"),len(papers)):raise ValueError("Portable claims require a valid paper_index")
        for k,n in (("subject",300),("predicate",300),("object",300),("context",2500),("locator",400)):core.val(a.get(k),"claim "+k,n)
    for a in core.items(r.get("relationships",[]),"relationships",0,60):
        core.fields(a,"relationship",("source","target","relation","rationale"))
        if not index(a.get("source"),len(claims)) or not index(a.get("target"),len(claims)) or a["source"]==a["target"] or a.get("relation") not in core.RELATIONS:raise ValueError("Invalid claim relationship")
        core.val(a.get("rationale"),"relationship rationale",2500,10)
    evidence=core.evidence(r.get("evidence"))
    validate_audits(r,len(papers),len(evidence))
    if r.get("calculation") is not None:core.fields(r["calculation"],"calculation",CALCULATION)
    core.calculation(r.get("calculation"))
    return verification.validate(r)
def validate_audits(r,papers,evidence):
    """An audited paper goes into the public library, so it must rest on the paper itself, not its abstract."""
    seen=set();access={}
    for x in (r.get("self_verification") or {}).get("evidence_checks") or []:
        if isinstance(x,dict):access[x.get("index")]=x.get("access")
    for a in core.items(r.get("audits",[]),"audits",0,20):
        core.fields(a,"audit",AUDIT)
        if not index(a.get("paper_index"),papers) or a["paper_index"] in seen:raise ValueError("Each audit needs its own valid paper_index")
        seen.add(a["paper_index"])
        if a.get("outcome") not in core.OUTCOMES:raise ValueError("Audit outcome must be one of: "+", ".join(sorted(core.OUTCOMES)))
        core.val(a.get("summary"),"audit summary",2500,15)
        done=core.items(a.get("checked"),"audit checked",0 if a["outcome"]=="could_not_check" else 1,len(core.CHECKED))
        if any(not isinstance(x,str) or x not in core.CHECKED for x in done) or len(set(done))!=len(done):raise ValueError("Audit checked must list: "+", ".join(sorted(core.CHECKED)))
        used=core.items(a.get("evidence",[]),"audit evidence",0,20)
        if any(not index(i,evidence) for i in used):raise ValueError("Audit evidence must list evidence numbers")
        if a["outcome"]!="could_not_check" and not any(access.get(i) in {"primary_fulltext","primary_data"} for i in used):raise ValueError("An audit needs evidence from the paper's full text or data; otherwise use could_not_check")
def seal(b):
    record=validate(b)
    return {"schema_version":1,"bundle_sha256":verification.hash_value(b),"record":record,"review_status":"unreviewed"}
def check_package(path):
    p=Path(path);b=read(p/"research.json");m=read(p/"manifest.json")
    if seal(b)!=m:raise ValueError("Manifest mismatch; bundle changed or invalid")
    return b,m
def export_package(b,out):
    m=seal(b);p=Path(out);p.mkdir(mode=0o700,parents=True,exist_ok=False)
    write(p/"research.json",b);write(p/"manifest.json",m)
    (p/"README.md").write_text("# OpenDiscovery research package\n\nUNREVIEWED candidate, not an established discovery.\n\nValidate with the originating OpenDiscovery revision: `python -m opendiscovery.research verify PATH`. Review the actual sources independently. Describe published work, not its authors, and make no claim about misconduct or intent.\n",encoding="utf-8")
    (p/".gitignore").write_text(".env*\n*token*\n*lease*\n.od-*\n__pycache__/\n",encoding="utf-8")
    return m
def template(title,question,field,kind):
    now=dt.datetime.now(dt.timezone.utc).isoformat()
    return {"schema_version":1,"run_id":str(uuid.uuid4()),"task":{"title":title,"question":question,"disciplines":[field],"kind":kind},"provenance":{"repository_revision":"replace with actual commit or unknown","started_at":now,"finished_at":"","tool_access":""},"public_credit":False,"contributor":None,"searches":[],"papers":[],"result":{"provider":"","model":"","title":"","category":"negative_result","claim":"","evidence":[],"search_log":"","limitations":"","calculation":None,"claims":[],"relationships":[],"audits":[],"self_verification":verification.template()}}
def main():
    a=argparse.ArgumentParser(description=__doc__);sub=a.add_subparsers(dest="cmd",required=True)
    s=sub.add_parser("search");s.add_argument("query");s.add_argument("--sources",nargs="+",default=["crossref","openalex","datacite"]);s.add_argument("--limit",type=int,default=5)
    i=sub.add_parser("init");i.add_argument("--title",required=True);i.add_argument("--question",required=True);i.add_argument("--field",choices=disciplines.REGISTRY,default="general");i.add_argument("--kind",choices=sorted(core.KINDS),default="audit");i.add_argument("--out",required=True)
    sub.add_parser("fields",help="List disciplines with their method checks and suggested sources")
    v=sub.add_parser("validate");v.add_argument("file")
    e=sub.add_parser("export");e.add_argument("file");e.add_argument("directory")
    c=sub.add_parser("verify");c.add_argument("directory")
    args=a.parse_args()
    try:
        if args.cmd=="search":print(json.dumps(sources.federated(args.query,args.sources,args.limit),ensure_ascii=False,indent=2))
        elif args.cmd=="fields":print(json.dumps(disciplines.all_disciplines(),ensure_ascii=False,indent=2))
        elif args.cmd=="init":write(args.out,template(args.title,args.question,args.field,args.kind))
        elif args.cmd=="validate":print(json.dumps(seal(read(args.file)),indent=2))
        elif args.cmd=="export":print(json.dumps(export_package(read(args.file),args.directory),indent=2))
        elif args.cmd=="verify":print(json.dumps(check_package(args.directory)[1],indent=2))
    except (ValueError,TypeError,KeyError,OSError,core.Error,sources.SourceError) as e:raise SystemExit(str(e)) from None
if __name__=="__main__":main()
