"""Model-agnostic volunteer CLI. No model accounts, provider credentials or autonomous inference."""
import argparse,json,os,urllib.request,urllib.error,urllib.parse
from pathlib import Path
class WorkerError(Exception):pass
def base_url(value):
    p=urllib.parse.urlsplit(value)
    if p.username or p.password or p.query or p.fragment or p.path not in ("","/"):raise WorkerError("Server URL must be a root URL without credentials")
    if p.scheme!="https" and not(p.scheme=="http" and p.hostname in ("localhost","127.0.0.1","::1")):raise WorkerError("HTTPS required for non-local servers")
    if not p.hostname:raise WorkerError("Missing server hostname")
    return value.rstrip("/")
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):raise WorkerError("Unexpected server redirect; use the canonical server URL")
def call(base,token,path,body=None):
    if not path.startswith("/api/"):raise WorkerError("Invalid API path")
    data=json.dumps(body).encode() if body is not None else None
    headers={"Accept":"application/json","Authorization":"Bearer "+token}
    if data is not None:headers["Content-Type"]="application/json"
    req=urllib.request.Request(base_url(base)+path,data=data,headers=headers)
    try:
        with urllib.request.build_opener(NoRedirect()).open(req,timeout=30) as r:
            raw=r.read(2_000_001)
            if len(raw)>2_000_000:raise WorkerError("API response too large")
            return json.loads(raw)
    except urllib.error.HTTPError as e:
        try:msg=json.loads(e.read(10000)).get("error","Request failed")
        except Exception:msg="Request failed"
        raise WorkerError(f"HTTP {e.code}: {msg}") from None
    except urllib.error.URLError:raise WorkerError("Cannot reach OpenDiscovery server") from None
def write_private(path,value):
    p=Path(path);p.parent.mkdir(parents=True,exist_ok=True)
    fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,"w",encoding="utf-8") as f:json.dump(value,f,ensure_ascii=False,indent=2)
def main():
    parser=argparse.ArgumentParser(description="Manually contribute to OpenDiscovery with an authorized AI tool")
    parser.add_argument("--server",default=os.environ.get("OPENDISCOVERY_SERVER","http://127.0.0.1:8080"))
    sub=parser.add_subparsers(dest="cmd",required=True)
    sub.add_parser("tasks")
    claim=sub.add_parser("claim");claim.add_argument("id");claim.add_argument("--state",required=True);claim.add_argument("--prompt",required=True)
    resume=sub.add_parser("resume");resume.add_argument("id");resume.add_argument("--state",required=True);resume.add_argument("--prompt",required=True)
    submit=sub.add_parser("submit");submit.add_argument("--state",required=True);submit.add_argument("--result",required=True)
    bundle=sub.add_parser("submit-bundle");bundle.add_argument("directory")
    sub.add_parser("inbox")
    decision=sub.add_parser("bundle-decision");decision.add_argument("id");decision.add_argument("action",choices=["admit","reject"]);decision.add_argument("--note",required=True)
    rel=sub.add_parser("release");rel.add_argument("id")
    args=parser.parse_args();token=os.environ.get("OPENDISCOVERY_TOKEN","")
    if not token:raise SystemExit("Set OPENDISCOVERY_TOKEN to your OpenDiscovery access key. Never send it to the AI.")
    try:
        if args.cmd=="submit-bundle":
            from .research import check_package
            b,m=check_package(args.directory);print(json.dumps(call(args.server,token,"/api/submit-bundle",{"bundle":b,"manifest":m})));return
        if args.cmd=="inbox":print(json.dumps(call(args.server,token,"/api/admin/bundles"),indent=2));return
        if args.cmd=="bundle-decision":print(json.dumps(call(args.server,token,"/api/admin/bundle-decision",{"id":args.id,"action":args.action,"note":args.note})));return
        if args.cmd=="tasks":print(json.dumps(call(args.server,token,"/api/tasks"),indent=2));return
        if args.cmd in {"claim","resume"}:
            st=Path(args.state);pr=Path(args.prompt)
            if st.exists() or pr.exists() or st.absolute()==pr.absolute():raise WorkerError("State and prompt require distinct new paths")
            data=call(args.server,token,"/api/"+args.cmd,{"id":args.id})
            write_private(st,{"server":base_url(args.server),"task_id":data["packet"]["task_id"],"lease":data["lease"],"expires":data["expires"]})
            # Prompt excludes authentication and lease secrets.
            pr.write_text(data["prompt"],encoding="utf-8")
            print("Prompt saved. Use an authorized AI tool, verify evidence, and save its JSON result. Keep lease state private.");return
        if args.cmd=="release":print(json.dumps(call(args.server,token,"/api/release",{"id":args.id})));return
        state=json.loads(Path(args.state).read_text());result=json.loads(Path(args.result).read_text())
        if state.get("server")!=base_url(args.server):raise WorkerError("Lease state belongs to another server")
        print(json.dumps(call(args.server,token,"/api/submit",{"task_id":state["task_id"],"lease":state["lease"],"result":result})))
    except (WorkerError,ValueError,OSError) as exc:raise SystemExit(str(exc)) from None
if __name__=="__main__":main()
