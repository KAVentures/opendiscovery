"""Portable, private-by-default research packages: no account, server or model API needed."""
import argparse, datetime as dt, json, os, re, sys, uuid
from pathlib import Path
from . import core, sources, verification

def read(path):
    p=Path(path)
    if p.stat().st_size>1_000_000:raise ValueError("Research JSON exceeds 1 MB")
    return json.loads(p.read_text(encoding="utf-8"))
def write(path,value):
    with Path(path).open("x",encoding="utf-8") as f:json.dump(value,f,ensure_ascii=False,indent=2,allow_nan=False);f.write("\n")
def validate(b):
    if not isinstance(b,dict) or b.get("schema_version")!=1:raise ValueError("Unsupported bundle schema")
    uuid.UUID(b["run_id"])
    t=b["task"];core.val(t["title"],"task title",300);core.val(t["question"],"question",12000);core.resolve_disciplines(t["disciplines"])
    if t["kind"] not in core.KINDS-{"review"}:raise ValueError("Invalid research kind")
    p=b["provenance"]
    for k in ("repository_revision","started_at","finished_at","tool_access"):core.val(p[k],k,1000)
    if type(b.get("public_credit"))!=bool:raise ValueError("Explicit credit consent required")
    if b["public_credit"]:core.val(b.get("contributor"),"contributor",100)
    elif b.get("contributor") is not None:raise ValueError("Remove name unless opting in")
    log=b["searches"]
    if not isinstance(log,list) or not 1<=len(log)<=100:raise ValueError("Include 1–100 actual search attempts")
    for x in log:
        for k in ("source","query","retrieved","outcome"):core.val(x[k],k,4000)
    papers=b["papers"]
    if not isinstance(papers,list) or not 1<=len(papers)<=20:raise ValueError("Include 1–20 identified research records")
    for x in papers:
        core.val(x["title"],"paper title",800);core.url(x["url"]);core.val(x["source"],"source",100)
    r=b["result"]
    if r.get("category") not in core.CATEGORIES:raise ValueError("Invalid category")
    for k in ("provider","model","title","claim","search_log","limitations"):core.val(r.get(k),k,8000)
    for a in r.get("claims",[]):
        if type(a.get("paper_index"))!=int or not 0<=a["paper_index"]<len(papers):raise ValueError("Portable claims require a valid paper_index")
    core.evidence(r.get("evidence"));core.calculation(r.get("calculation"))
    return verification.validate(r)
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
    (p/"README.md").write_text("# OpenDiscovery research package\n\nUNREVIEWED — private candidate, not an established discovery.\n\nValidate with the originating OpenDiscovery revision: `python -m opendiscovery.research verify PATH`. Review the actual sources independently. No names or allegations should be published without consent and editorial approval.\n",encoding="utf-8")
    (p/".gitignore").write_text(".env*\n*token*\n*lease*\n__pycache__/\n",encoding="utf-8")
    return m
def template(title,question,field,kind):
    now=dt.datetime.now(dt.timezone.utc).isoformat()
    return {"schema_version":1,"run_id":str(uuid.uuid4()),"task":{"title":title,"question":question,"disciplines":[field],"kind":kind},"provenance":{"repository_revision":"replace with actual commit or unknown","started_at":now,"finished_at":"","tool_access":""},"public_credit":False,"contributor":None,"searches":[],"papers":[],"result":{"provider":"","model":"","title":"","category":"negative_result","claim":"","evidence":[],"search_log":"","limitations":"","calculation":None,"self_verification":verification.template()}}
def main():
    a=argparse.ArgumentParser(description=__doc__);sub=a.add_subparsers(dest="cmd",required=True)
    s=sub.add_parser("search");s.add_argument("query");s.add_argument("--sources",nargs="+",default=["crossref","openalex","datacite"]);s.add_argument("--limit",type=int,default=5)
    i=sub.add_parser("init");i.add_argument("--title",required=True);i.add_argument("--question",required=True);i.add_argument("--field",default="general");i.add_argument("--kind",default="audit");i.add_argument("--out",required=True)
    v=sub.add_parser("validate");v.add_argument("file")
    e=sub.add_parser("export");e.add_argument("file");e.add_argument("directory")
    c=sub.add_parser("verify");c.add_argument("directory")
    args=a.parse_args()
    try:
        if args.cmd=="search":print(json.dumps(sources.federated(args.query,args.sources,args.limit),ensure_ascii=False,indent=2))
        elif args.cmd=="init":write(args.out,template(args.title,args.question,args.field,args.kind))
        elif args.cmd=="validate":print(json.dumps(seal(read(args.file)),indent=2))
        elif args.cmd=="export":print(json.dumps(export_package(read(args.file),args.directory),indent=2))
        elif args.cmd=="verify":print(json.dumps(check_package(args.directory)[1],indent=2))
    except (ValueError,TypeError,KeyError,OSError,core.Error,sources.SourceError) as e:raise SystemExit(str(e)) from None
if __name__=="__main__":main()
