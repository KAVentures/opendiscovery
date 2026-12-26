"""GitHub-native volunteer desk. No OpenDiscovery service, accounts, or model keys."""
import argparse, base64, datetime as dt, json, os, re, subprocess, sys, time, uuid
from pathlib import Path
from . import core, research, verification

DEFAULT="KAVentures/opendiscovery"
MARK="opendiscovery-v1"
ROOT=Path(__file__).resolve().parents[1]
SAFE_PUBLIC={"negative_result","hypothesis","replication"}
class DeskError(ValueError):pass
def gh(*args,data=None):
    command=["gh","api",*args]
    if data is not None:command += ["--input","-"]
    try:r=subprocess.run(command,input=json.dumps(data) if data is not None else None,text=True,capture_output=True,timeout=60)
    except (OSError,subprocess.TimeoutExpired):raise DeskError("GitHub CLI unavailable or timed out; use an authorized GitHub connector or offline mode") from None
    if r.returncode:raise DeskError("GitHub request failed; check existing authentication, permission and network")
    try:return json.loads(r.stdout) if r.stdout.strip() else None
    except ValueError:raise DeskError("Unexpected GitHub response") from None
def pages(path):
    data=gh(path,"--paginate","--slurp")
    if not isinstance(data,list) or any(not isinstance(p,list) for p in data):raise DeskError("Invalid paginated GitHub response")
    return [v for p in data for v in p]
def post(path,body):return gh(path,"--method","POST",data=body)
def actor(obj):return str((obj.get("user") or {}).get("login","")).casefold()
def stamp(x):return dt.datetime.fromisoformat(x.replace("Z","+00:00"))
def utc():return dt.datetime.now(dt.timezone.utc)
def message(payload):return MARK+"\n"+verification.canon(payload)
def parse(obj):
    body=obj.get("body")
    if not isinstance(body,str) or not body.startswith(MARK+"\n") or len(body)>65_000:return None
    # Ignore edited receipts: GitHub's identity and original creation timestamp are authoritative.
    if obj.get("updated_at")!=obj.get("created_at"):return None
    try:v=json.loads(body.split("\n",1)[1]);return v if isinstance(v,dict) else None
    except ValueError:return None
def lease_state(comments,now=None):
    """Advisory canonical lease history from immutable-at-read GitHub comments."""
    now=now or utc();current=None;history=[]
    for c in sorted(comments,key=lambda x:(x.get("created_at",""),x.get("id",0))):
        p=parse(c)
        if not p or not actor(c):continue
        when=stamp(c["created_at"])
        if when>now:continue
        if current and when>=current["expires"]:current=None
        action=p.get("action")
        if action=="claim" and current is None:
            current={"id":c["id"],"actor":actor(c),"started":when,"expires":when+dt.timedelta(hours=24)}
            history.append(current["id"])
        elif current and p.get("lease")==current["id"] and actor(c)==current["actor"]:
            if action=="heartbeat":current["expires"]=min(when+dt.timedelta(hours=24),current["started"]+dt.timedelta(hours=72))
            elif action in {"return","submitted"}:current=None
    if current and current["expires"]<=now:current=None
    return current,history
def missions():return {m["id"]:m for m in research.read(ROOT/"research/missions.json")}
def repo_info(repo):
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+",repo):raise DeskError("Expected owner/repository")
    return gh("repos/"+repo)
def issues(repo):
    rows=pages(f"repos/{repo}/issues?state=open&per_page=100")
    result={}
    for i in rows:
        if "pull_request" in i:continue
        m=re.search(r"<!-- opendiscovery-mission:([a-z0-9-]+) -->",i.get("body") or "")
        if m and m[1] in missions() and m[1] not in result and i.get("author_association") in {"OWNER","MEMBER","COLLABORATOR"}:result[m[1]]=i
    return result
def comments(repo,n):return pages(f"repos/{repo}/issues/{int(n)}/comments?per_page=100")
def note(repo,n,p):return post(f"repos/{repo}/issues/{int(n)}/comments",{"body":message(p)})
def choose(repo,discipline=None,kind=None):
    me=gh("user")["login"].casefold();rows=[]
    for id,i in issues(repo).items():
        m=missions()[id]
        if discipline and m["discipline"]!=discipline or kind and m["kind"]!=kind:continue
        cur,h=lease_state(comments(repo,i["number"]))
        if not cur:rows.append((len(h),id,i,m))
    for _,id,i,m in sorted(rows,key=lambda x:(x[0],x[1])):
        c=note(repo,i["number"],{"action":"claim"})
        cur,_=lease_state(comments(repo,i["number"]))
        if cur and cur["actor"]==me and cur["id"]==c["id"]:
            return {"repo":repo,"mission_id":id,"issue":i["number"],"lease":c["id"],"github_login":me,"mission":m,"prior_process_notes":[{"author":actor(x),"note":(parse(x) or {}).get("process_note"),"status":"unreviewed process note; independently verify"} for x in comments(repo,i["number"]) if (parse(x) or {}).get("action")=="return" and isinstance((parse(x) or {}).get("process_note"),str)][-10:],"expires":cur["expires"].isoformat(),"status":"advisory_reserved"}
    raise DeskError("No matching available mission or another contributor won the reservation")
def owned(state):
    current,_=lease_state(comments(state["repo"],state["issue"]))
    if not current or current["id"]!=state["lease"] or current["actor"]!=gh("user")["login"].casefold():raise DeskError("Lease expired or not owned by current authenticated GitHub account")
    return current
def release(state,reason,method=None):
    owned(state)
    if reason not in {"time_budget","access_blocked","method_failed","insufficient_evidence","handoff","other"}:raise DeskError("Invalid return reason")
    p={"action":"return","lease":state["lease"],"reason":reason}
    if method:p["process_note"]=core.val(method,"public method-only note",500,10)
    return note(state["repo"],state["issue"],p)
def envelope(state,b,m,public=False):
    if research.seal(b)!=m:raise DeskError("Bundle integrity mismatch")
    if state["mission_id"] not in missions():raise DeskError("Unknown mission")
    if missions()[state["mission_id"]]["discipline"] not in b["task"]["disciplines"]:raise DeskError("Bundle discipline must match mission")
    if public and b["result"]["category"] not in SAFE_PUBLIC:raise DeskError("Public intake limited to low-risk negative results, hypotheses and replication reports; use private intake for possible errors or allegations")
    if b.get("public_credit"):raise DeskError("Use GitHub authorship for identity; omit names from package. Public GitHub author is visible.")
    return {"schema_version":1,"mission_id":state["mission_id"],"issue":state["issue"],"lease":state["lease"],"visibility":"public_candidate" if public else "private_candidate","bundle":b,"manifest":m}
def validate_envelope(e,path=None):
    if not isinstance(e,dict) or e.get("schema_version")!=1 or e.get("mission_id") not in missions():raise DeskError("Invalid contribution envelope")
    if type(e.get("issue"))!=int or e["issue"]<1 or type(e.get("lease"))!=int or e["lease"]<1:raise DeskError("Invalid issue or lease receipt")
    v=e.get("visibility")
    if v not in {"public_candidate","private_candidate"}:raise DeskError("Invalid visibility")
    expected=envelope(e,e["bundle"],e["manifest"],v=="public_candidate")
    if e!=expected:raise DeskError("Unexpected or invalid contribution fields")
    run=str(uuid.UUID(e["bundle"]["run_id"]));expected_path=f"research/contributions/{e['mission_id']}/{run}.json"
    if path and path!=expected_path:raise DeskError("Contribution path does not match manifest")
    return expected_path
def safe_public_note(text):
    return core.val(text,"method-only public note",500,10)
def create_pr(state,b,m,public=False):
    repo=state["repo"];info=repo_info(repo);actual_public=not info["private"]
    if actual_public!=public:raise DeskError("Public repository requires explicit public-candidate authorization; private data must go only to a private repository")
    owned(state);e=envelope(state,b,m,public);path=validate_envelope(e)
    me=gh("user")["login"];sha=gh(f"repos/{repo}/git/ref/heads/{info['default_branch']}")["object"]["sha"]
    if info.get("permissions",{}).get("push"):target=repo
    else:
        fork=post(f"repos/{repo}/forks",{})
        target=fork["full_name"]
        # Never sync, overwrite or modify an existing fork's default branch.
        for _ in range(10):
            try:
                f=repo_info(target)
                if (f.get("parent") or {}).get("full_name","").casefold()==repo.casefold():break
            except DeskError:pass
            time.sleep(2)
        else:raise DeskError("Fork not ready or unrelated; keep package locally")
    branch="research/"+b["run_id"];post(f"repos/{target}/git/refs",{"ref":"refs/heads/"+branch,"sha":sha})
    content=base64.b64encode((verification.canon(e)+"\n").encode()).decode()
    gh(f"repos/{target}/contents/{path}","--method","PUT",data={"message":"Add self-verified research candidate","content":content,"branch":branch})
    pr=post(f"repos/{repo}/pulls",{"title":"Research candidate: "+state["mission_id"],"head":(me+":"+branch) if target.casefold()!=repo.casefold() else branch,"base":info["default_branch"],"body":"Unreviewed research candidate. Structural checks are not scientific verification. See the contribution record and independent review protocol.","draft":True})
    # Posting this receipt never asserts publication.
    note(repo,state["issue"],{"action":"submitted","lease":state["lease"],"pr":pr["number"]})
    return {"pr":pr["number"],"url":pr["html_url"],"status":"candidate"}
def get_candidate(repo,n):
    pr=gh(f"repos/{repo}/pulls/{int(n)}")
    files=pages(f"repos/{repo}/pulls/{int(n)}/files?per_page=100")
    if len(files)!=1 or files[0].get("status")!="added" or not files[0]["filename"].startswith("research/contributions/"):raise DeskError("Expected exactly one newly added contribution JSON")
    path=files[0]["filename"]
    head=pr["head"];f=gh(f"repos/{head['repo']['full_name']}/contents/{path}?ref={head['sha']}")
    if f.get("encoding")!="base64" or f.get("size",0)>512_000:raise DeskError("Invalid contribution blob")
    e=json.loads(base64.b64decode(f["content"]));validate_envelope(e,path)
    if not repo_info(repo)["private"] and e["visibility"]!="public_candidate":raise DeskError("Private content is not allowed in public intake")
    return pr,e
def verify_reservation(repo,pr,e):
    issue=gh(f"repos/{repo}/issues/{e['issue']}")
    marker="<!-- opendiscovery-mission:"+e["mission_id"]+" -->"
    if "pull_request" in issue or marker not in (issue.get("body") or "") or issue.get("author_association") not in {"OWNER","MEMBER","COLLABORATOR"}:raise DeskError("Not a recognized mission issue")
    cs=comments(repo,e["issue"])
    # The submitted receipt follows creation; exclude it from the historical lease reconstruction.
    relevant=[c for c in cs if not ((parse(c) or {}).get("action")=="submitted" and (parse(c) or {}).get("pr")==pr["number"])]
    current,_=lease_state(relevant,stamp(pr["created_at"]))
    if not current or current["id"]!=e["lease"] or current["actor"]!=actor(pr):raise DeskError("Candidate author did not hold the recorded mission reservation")
    submits=[(parse(c) or {}).get("pr") for c in cs if actor(c)==actor(pr) and (parse(c) or {}).get("lease")==e["lease"] and (parse(c) or {}).get("action")=="submitted"]
    if submits!=[pr["number"]]:raise DeskError("Exactly one matching submission receipt is required")
    return True
def review_payload(pr,e,r):
    core.evidence(r.get("evidence"));core.val(r.get("provider"),"provider",100);core.val(r.get("model"),"model",150);core.val(r.get("rationale"),"rationale",8000,20)
    if r.get("verdict") not in core.VERDICTS:raise DeskError("Invalid review verdict")
    v=verification.validate(r,review=True)
    return {"action":"review","head":pr["head"]["sha"],"bundle_sha256":e["manifest"]["bundle_sha256"],"result":r,"verification":v}
def submit_review(repo,n,r):
    pr,e=get_candidate(repo,n)
    verify_reservation(repo,pr,e)
    if actor(pr)==gh("user")["login"].casefold():raise DeskError("Cannot review your own contribution")
    return note(repo,n,review_payload(pr,e,r))
def evaluate(pr,e,cs,permission):
    """Only GitHub-authored, exact-version, substantive reviewer and editor receipts count."""
    author=actor(pr);reviews={};editors={}
    for c in sorted(cs,key=lambda x:(x.get("created_at",""),x.get("id",0))):
        p=parse(c);a=actor(c)
        if not p or not a or a==author or p.get("head")!=pr["head"]["sha"] or p.get("bundle_sha256")!=e["manifest"]["bundle_sha256"]:continue
        if p.get("action")=="review":
            try:
                if review_payload(pr,e,p["result"])!=p:continue
            except (ValueError,TypeError,KeyError,AttributeError,core.Error):continue
            reviews[a]={"id":c["id"],"result":p["result"]}
        elif p.get("action")=="editor" and p.get("decision") in {"approve","reject"}:
            try:core.val(p.get("rationale"),"editor rationale",8000,25)
            except core.Error:continue
            if permission(a):editors[a]={"id":c["id"],"decision":p["decision"],"review_ids":p.get("review_ids")}
    ids=sorted(x["id"] for x in reviews.values())
    support=len(reviews)>=2 and all(x["result"]["verdict"]=="support" for x in reviews.values()) and any(x["result"]["provider"].casefold()!=e["bundle"]["result"]["provider"].casefold() for x in reviews.values())
    final=[x for a,x in editors.items() if a not in reviews and x["review_ids"]==ids]
    approved=support and bool(final) and all(x["decision"]=="approve" for x in final)
    return {"reviews":len(reviews),"review_ids":ids,"reviewers":sorted(reviews),"independent_support":support,"editor_approved":approved,"publication_eligible":approved,"published":approved and bool(pr.get("merged")),"status":"editor_approved_and_merged" if approved and pr.get("merged") else "candidate"}
def permission(repo,a):
    try:return gh(f"repos/{repo}/collaborators/{a}/permission").get("permission") in {"admin","maintain","write"}
    except DeskError:return False
def gate(repo,n):
    pr,e=get_candidate(repo,n)
    verify_reservation(repo,pr,e)
    return evaluate(pr,e,comments(repo,n),lambda a:permission(repo,a))
def editorial(repo,n,decision,rationale):
    pr,e=get_candidate(repo,n);me=gh("user")["login"].casefold();status=gate(repo,n)
    if not permission(repo,me) or me==actor(pr) or me in status["reviewers"]:raise DeskError("Independent repository editor with write access required")
    if decision=="approve" and not status["independent_support"]:raise DeskError("Two supportive reviewers, provider diversity and no dissent required")
    p={"action":"editor","head":pr["head"]["sha"],"bundle_sha256":e["manifest"]["bundle_sha256"],"decision":decision,"rationale":core.val(rationale,"editor rationale",8000,25),"review_ids":status["review_ids"]}
    return note(repo,n,p)
def main():
    a=argparse.ArgumentParser(description=__doc__);a.add_argument("--repo",default=DEFAULT);sub=a.add_subparsers(dest="cmd",required=True)
    sub.add_parser("missions");sub.add_parser("board")
    n=sub.add_parser("next");n.add_argument("--discipline");n.add_argument("--kind");n.add_argument("--state",required=True)
    h=sub.add_parser("heartbeat");h.add_argument("--state",required=True)
    r=sub.add_parser("return");r.add_argument("--state",required=True);r.add_argument("--reason",required=True);r.add_argument("--public-process-note")
    x=sub.add_parser("submit");x.add_argument("--state",required=True);x.add_argument("package");x.add_argument("--public-candidate",action="store_true")
    v=sub.add_parser("review");v.add_argument("pr",type=int);v.add_argument("result")
    g=sub.add_parser("gate");g.add_argument("pr",type=int)
    ed=sub.add_parser("editor-decision");ed.add_argument("pr",type=int);ed.add_argument("decision",choices=["approve","reject"]);ed.add_argument("--rationale",required=True)
    args=a.parse_args()
    try:
        if args.cmd=="missions":out=missions()
        elif args.cmd=="board":out=[{"mission":k,"issue":v["number"],"available":lease_state(comments(args.repo,v["number"]))[0] is None} for k,v in issues(args.repo).items()]
        elif args.cmd=="next":
            if Path(args.state).exists():raise DeskError("State file exists; use a new path")
            out=choose(args.repo,args.discipline,args.kind);research.write(args.state,out)
        elif args.cmd=="review":out=submit_review(args.repo,args.pr,research.read(args.result))
        elif args.cmd=="gate":out=gate(args.repo,args.pr)
        elif args.cmd=="editor-decision":out=editorial(args.repo,args.pr,args.decision,args.rationale)
        else:
            state=research.read(args.state)
            if args.repo!=state["repo"]:raise DeskError("State belongs to different repository")
            if args.cmd=="heartbeat":owned(state);out=note(args.repo,state["issue"],{"action":"heartbeat","lease":state["lease"]})
            elif args.cmd=="return":out=release(state,args.reason,args.public_process_note)
            else:
                b,m=research.check_package(args.package);out=create_pr(state,b,m,args.public_candidate)
        if isinstance(out,dict) and "html_url" in out and "body" in out:out={"id":out.get("id"),"url":out["html_url"],"status":"receipt_posted"}
        print(json.dumps(out,ensure_ascii=False,indent=2,default=str))
    except (DeskError,ValueError,TypeError,KeyError,AttributeError,core.Error,OSError) as exc:raise SystemExit(str(exc)) from None
if __name__=="__main__":main()
