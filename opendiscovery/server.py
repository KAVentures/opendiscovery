"""Small self-hostable HTTP API and static UI; terminate TLS at a reverse proxy."""
import contextlib, json, os, re, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, parse_qs
from . import core as s, sources, disciplines, planner, coordination
STATIC=Path(__file__).parent/"static"
RATE={}; LOCK=threading.Lock()
class Handler(BaseHTTPRequestHandler):
    server_version="OpenDiscovery/0.2"
    def log_message(self,fmt,*args): pass # avoid logging tokens or private payloads
    def send(self,status,data,mime="application/json; charset=utf-8"):
        if not isinstance(data,bytes): data=s.dump(data).encode()
        self.send_response(status);self.send_header("Content-Type",mime);self.send_header("Content-Length",str(len(data)));self.send_header("Cache-Control","no-store");self.send_header("X-Content-Type-Options","nosniff");self.send_header("Referrer-Policy","no-referrer");self.send_header("X-Frame-Options","DENY");self.send_header("Content-Security-Policy","default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'");self.end_headers();self.wfile.write(data)
    def do_GET(self): self.run("GET")
    def do_POST(self): self.run("POST")
    def run(self,method):
        try:
            path=urlsplit(self.path).path
            if method=="GET" and path in {"/","/app.js","/style.css"}:
                f=STATIC/({"/":"index.html","/app.js":"app.js","/style.css":"style.css"}[path]);return self.send(200,f.read_bytes(),{"/":"text/html; charset=utf-8","/app.js":"application/javascript; charset=utf-8","/style.css":"text/css; charset=utf-8"}[path])
            if not path.startswith("/api/"):raise s.Error("Not found",404)
            if method=="POST":
                with LOCK:
                    # single-instance best-effort limit; production gateway must rate-limit too
                    k=self.client_address[0]; n,t=RATE.get(k,(0,time.monotonic())); current=time.monotonic()
                    if current-t>60:n,t=0,current
                    RATE[k]=(n+1,t)
                    if len(RATE)>10000:RATE.clear()
                    if n>=90:raise s.Error("Too many requests",429)
                if self.headers.get("Content-Type","").split(";")[0]!="application/json":raise s.Error("JSON body required",415)
                try:n=int(self.headers.get("Content-Length","0"))
                except ValueError:raise s.Error("Invalid content length")
                if not 0<n<=512_000:raise s.Error("Invalid body size",413)
                d=json.loads(self.rfile.read(n))
                if not isinstance(d,dict):raise s.Error("Object required")
            else:d={}
            with contextlib.closing(s.db(self.server.dbpath)) as c:
                a=self.headers.get("Authorization","");u=s.auth(c,a[7:] if a.startswith("Bearer ") else "")
                data=self.route(c,u,method,path,d,parse_qs(urlsplit(self.path).query))
                self.send(200,data)
        except s.Error as e:self.send(e.status,{"error":str(e)})
        except sources.SourceError as e:self.send(502,{"error":str(e)})
        except (ValueError,TypeError,KeyError,AttributeError) as e:
            self.send(400,{"error":"Invalid request payload"})
        except Exception as e:
            print("Internal error:",type(e).__name__,flush=True);self.send(500,{"error":"Internal server error"})
    def route(self,c,u,m,p,d,q):
        if m=="GET":
            if p=="/api/desk":return coordination.desk(c)
            if p=="/api/admin/coordination":return coordination.inbox(c,u)
            if p=="/api/overview":return s.public_stats(c)
            if p=="/api/disciplines":return disciplines.all_disciplines()
            if p=="/api/sources":return sources.providers()
            if p=="/api/programs":return planner.programs(c)
            if p=="/api/papers":
                query=str(q.get("q",[""])[0])[:200];field=q.get("discipline",[""])[0];return [s.paper_detail(c,r) for r in c.execute("SELECT * FROM papers WHERE (title LIKE ? OR doi LIKE ?) AND (?='' OR EXISTS(SELECT 1 FROM paper_disciplines d WHERE d.paper_id=papers.id AND d.discipline=?)) ORDER BY imported DESC LIMIT 100",("%"+query+"%","%"+query+"%",field,field))]
            if p=="/api/tasks":
                with s.tx(c):s.requeue(c)
                ts=[]
                for t in c.execute("SELECT * FROM tasks WHERE state='open' ORDER BY created LIMIT 200"):
                    if u and not s.eligible(c,t,u):continue
                    fields=s.fields_for(c,"task",t["id"]); field=q.get("discipline",[""])[0]
                    if field and field not in fields:continue
                    ts.append({"id":t["id"],"kind":t["kind"],"title":t["title"],"paper_ids":json.loads(t["paper_ids"]),"disciplines":fields})
                return ts
            if p=="/api/graph":return s.graph(c,str(q.get("q",[""])[0]))
            if p=="/api/findings":return [s.finding_view(c,f) for f in c.execute("SELECT * FROM findings WHERE status IN ('published','retracted') ORDER BY published DESC LIMIT 100")]
            if p=="/api/contributors":
                return [{"name":r["name"],"orcid":r["orcid"],"findings":r["n"],"reviews":r["v"]} for r in c.execute("SELECT u.name,u.orcid,(SELECT COUNT(*) FROM findings f WHERE f.author=u.id AND f.status='published') n,(SELECT COUNT(*) FROM reviews r JOIN findings f ON f.id=r.finding_id WHERE r.reviewer=u.id AND f.status='published') v FROM users u WHERE public=1 AND role='contributor' ORDER BY n+v DESC LIMIT 100")]
            if p=="/api/me":
                s.require(u);return {"id":u["id"],"name":u["name"],"public":bool(u["public"]),"orcid":u["orcid"],"role":u["role"]}
            if p=="/api/mine":
                s.require(u)
                return {"tasks":[{"id":r["id"],"title":r["title"],"state":r["state"],"expires":r["expires"]} for r in c.execute("SELECT * FROM tasks WHERE assignee=? ORDER BY created DESC LIMIT 100",(u["id"],))],"findings":[s.finding_view(c,f,True) for f in c.execute("SELECT * FROM findings WHERE author=? ORDER BY created DESC LIMIT 100",(u["id"],))],"manuscripts":[{"id":r["id"],"title":r["title"]} for r in c.execute("SELECT * FROM manuscripts") if u["id"] in s.participants(c,json.loads(r["finding_ids"]))]}
            if p=="/api/admin":
                s.require(u,True);return {"findings":[s.finding_view(c,f,True) for f in c.execute("SELECT * FROM findings ORDER BY created DESC LIMIT 200")],"chain_valid":s.verify_chain(c),"manuscripts":[dict(r) for r in c.execute("SELECT * FROM manuscripts ORDER BY created DESC")]}
            if p=="/api/admin/bundles":
                s.require(u,True);return [{"id":r["id"],"state":r["state"],"bundle":json.loads(r["bundle"]),"manifest":json.loads(r["manifest"])} for r in c.execute("SELECT * FROM research_inbox WHERE state='pending' ORDER BY created LIMIT 20")]
            if p=="/api/admin/export":return s.export_manuscript(c,u,q.get("id",[""])[0])
            raise s.Error("Not found",404)
        if p=="/api/register":return s.register(c,d)
        if p=="/api/privacy":s.privacy(c,u,d);return {"ok":True}
        if p=="/api/desk/next":return coordination.next_task(c,u,d)
        if p=="/api/desk/heartbeat":return coordination.heartbeat(c,u,d)
        if p=="/api/desk/split":return coordination.propose_split(c,u,d)
        if p=="/api/admin/handoff":return coordination.moderate(c,u,d)
        if p=="/api/admin/split":return coordination.split_decision(c,u,d)
        if p=="/api/admin/reopen-parent":return coordination.reopen_parent(c,u,d)
        if p=="/api/claim":return s.claim(c,u,d.get("id"))
        if p=="/api/resume":
            s.require(u)
            with s.tx(c):
                t=c.execute("SELECT * FROM tasks WHERE id=? AND assignee=? AND state='leased' AND expires>?",(d.get("id"),u["id"],s.now())).fetchone()
                if not t:raise s.Error("No active lease",409)
                import secrets
                lease=secrets.token_urlsafe(24);c.execute("UPDATE tasks SET lease=? WHERE id=?",(s.tokenhash(lease),t["id"]))
                return {"lease":lease,"expires":t["expires"],"packet":s.packet(c,t),"prompt":s.prompt(s.packet(c,t))}
        if p=="/api/submit":return s.submit(c,u,d)
        if p=="/api/submit-bundle":return s.receive_bundle(c,u,d)
        if p=="/api/admin/bundle-decision":return s.admit_bundle(c,u,d)
        if p=="/api/release":return coordination.give_back(c,u,d)
        if p=="/api/response":
            s.require(u); id=d.get("id")
            with s.tx(c):
                if not c.execute("SELECT 1 FROM findings WHERE id=? AND (author=? OR status IN ('published','retracted'))",(id,u["id"])).fetchone():raise s.Error("Finding unavailable",404)
                c.execute("INSERT INTO responses VALUES(?,?,?,?,?)",(s.uid(),id,u["id"],s.val(d.get("body"),"response",10000,20),s.now()));s.event(c,"response",id,u["id"],{})
            return {"ok":True}
        if p=="/api/approval":s.approve(c,u,d);return {"ok":True}
        s.require(u,True)
        if p=="/api/admin/paper":
            with s.tx(c):return {"id":s.paper(c,d,u["id"])}
        if p=="/api/admin/import":
            fields=s.resolve_disciplines(d.get("disciplines"));provider=d.get("provider","europepmc")
            rows=sources.search(provider,d.get("query"),d.get("limit",25))
            with s.tx(c):
                ids=list(dict.fromkeys(s.paper(c,{**r,"disciplines":fields},u["id"]) for r in rows))
                tasks=planner.plan(c,ids,actor=u["id"]) if ids and d.get("queue") is True else []
                return {"paper_ids":ids,"task_ids":tasks}
        if p=="/api/admin/plan":
            with s.tx(c):return {"task_ids":planner.plan(c,d.get("paper_ids"),max_pairs=d.get("max_pairs",10),actor=u["id"])}
        if p=="/api/admin/program":
            with s.tx(c):
                id=planner.create_program(c,d,u["id"])
                if d.get("paper_ids"):
                    planner.plan(c,d["paper_ids"],actor=u["id"]); selected=set(d["paper_ids"]); ids=[r["id"] for r in c.execute("SELECT id,paper_ids FROM tasks WHERE finding_id IS NULL") if set(json.loads(r["paper_ids"])).issubset(selected)];planner.attach(c,id,ids)
                return {"id":id}
        if p=="/api/admin/task":
            if d.get("kind")=="review":raise s.Error("Review tasks are generated by submission")
            with s.tx(c):return {"id":s.task(c,d,u["id"])}
        if p=="/api/admin/decision":return s.decision(c,u,d)
        if p=="/api/admin/manuscript":return s.manuscript(c,u,d)
        raise s.Error("Not found",404)
def serve(path,host,port):
    s.init(path); server=ThreadingHTTPServer((host,port),Handler);server.dbpath=path
    print(f"OpenDiscovery listening on http://{host}:{server.server_port}",flush=True)
    try:server.serve_forever()
    finally:server.server_close()
