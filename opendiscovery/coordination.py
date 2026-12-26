"""Distributed work desk: leases, attempt receipts, moderated handoffs and work decomposition."""
import datetime as dt, json, secrets
from . import core as s

SCHEMA="""
CREATE TABLE IF NOT EXISTS attempts(id TEXT PRIMARY KEY,task_id TEXT NOT NULL REFERENCES tasks(id),actor TEXT NOT NULL REFERENCES users(id),started TEXT NOT NULL,ended TEXT,status TEXT NOT NULL DEFAULT 'active',reason TEXT, result_id TEXT);
CREATE UNIQUE INDEX IF NOT EXISTS active_attempt ON attempts(task_id) WHERE status='active';
CREATE INDEX IF NOT EXISTS attempts_task ON attempts(task_id,started);
CREATE TABLE IF NOT EXISTS handoffs(id TEXT PRIMARY KEY,attempt_id TEXT NOT NULL REFERENCES attempts(id),task_id TEXT NOT NULL REFERENCES tasks(id),actor TEXT NOT NULL REFERENCES users(id),body TEXT NOT NULL,state TEXT NOT NULL DEFAULT 'pending',created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS split_proposals(id TEXT PRIMARY KEY,parent_id TEXT NOT NULL REFERENCES tasks(id),author TEXT NOT NULL REFERENCES users(id),steps TEXT NOT NULL,rationale TEXT NOT NULL,state TEXT NOT NULL DEFAULT 'pending',created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS work_steps(parent_id TEXT NOT NULL REFERENCES tasks(id),child_id TEXT UNIQUE NOT NULL REFERENCES tasks(id),ordinal INTEGER NOT NULL,PRIMARY KEY(parent_id,ordinal));
"""
REASONS={"time_budget","access_blocked","method_failed","insufficient_evidence","handoff","other"}
def init(c):c.executescript(SCHEMA)
def begin(c,t,u):
    id=s.uid();c.execute("INSERT INTO attempts(id,task_id,actor,started) VALUES(?,?,?,?)",(id,t,u,s.now()));return id
def finish(c,t,status,reason=None,result=None):
    c.execute("UPDATE attempts SET ended=?,status=?,reason=?,result_id=? WHERE task_id=? AND status='active'",(s.now(),status,reason,result,t))
def expire(c):
    for r in c.execute("SELECT id FROM tasks WHERE state='leased' AND expires<=?",(s.now(),)):
        finish(c,r[0],"expired")
def active_task(c,u,d):
    s.require(u)
    t=c.execute("SELECT * FROM tasks WHERE id=?",(d.get("task_id"),)).fetchone()
    if not t or t["state"]!="leased" or t["assignee"]!=u["id"] or t["expires"]<=s.now() or not secrets.compare_digest(t["lease"],s.tokenhash(str(d.get("lease","")))):raise s.Error("Valid active lease required",409)
    return t
def next_task(c,u,d):
    s.require(u);field=d.get("discipline");kind=d.get("kind")
    if field:s.resolve_disciplines([field])
    if kind and kind not in s.KINDS:raise s.Error("Unknown task kind")
    with s.tx(c):
        s.requeue(c)
        # Fewest distinct attempts first; prefer not to repeat work attempted by this user.
        rows=c.execute("""SELECT t.*, (SELECT COUNT(*) FROM attempts a WHERE a.task_id=t.id) n,
          (SELECT COUNT(*) FROM attempts a WHERE a.task_id=t.id AND a.actor=?) mine
          FROM tasks t WHERE state='open' AND (? IS NULL OR kind=?)
          AND (? IS NULL OR EXISTS(SELECT 1 FROM task_disciplines td WHERE td.task_id=t.id AND td.discipline=?))
          ORDER BY mine ASC,n ASC,created,id""",(u["id"],kind,kind,field,field))
        for t in rows:
            if s.eligible(c,t,u):return s.claim(c,u,t["id"])
    raise s.Error("No eligible tasks matching your filters",404)
def heartbeat(c,u,d):
    with s.tx(c):
        t=active_task(c,u,d)
        a=c.execute("SELECT started FROM attempts WHERE task_id=? AND status='active'",(t["id"],)).fetchone()
        if not a:raise s.Error("Legacy lease: resume work or release and reclaim",409)
        now=dt.datetime.now(dt.timezone.utc);start=dt.datetime.fromisoformat(a[0])
        expiry=min(now+dt.timedelta(hours=24),start+dt.timedelta(hours=72)).isoformat(timespec="seconds")
        if expiry<=s.now():raise s.Error("Maximum continuous lease reached",409)
        c.execute("UPDATE tasks SET expires=? WHERE id=?",(expiry,t["id"]))
        return {"expires":expiry,"task_id":t["id"]}
def give_back(c,u,d):
    """Release a lease with a structured, private work receipt; no claim of discovery."""
    s.require(u);reason=d.get("reason","other")
    if reason not in REASONS:raise s.Error("Invalid release reason")
    with s.tx(c):
        if "lease" in d:t=active_task(c,u,d)
        else:
            t=c.execute("SELECT * FROM tasks WHERE id=? AND assignee=? AND state='leased' AND expires>?",(d.get("task_id") or d.get("id"),u["id"],s.now())).fetchone()
            if not t:raise s.Error("No active lease",409)
        receipt=d.get("handoff")
        a=c.execute("SELECT id FROM attempts WHERE task_id=? AND status='active'",(t["id"],)).fetchone()
        if receipt is not None:
            if t["kind"]=="review":raise s.Error("Independent reviews cannot inherit handoff notes")
            if not a:raise s.Error("Handoff requires a tracked attempt")
            if not isinstance(receipt,dict):raise s.Error("Invalid handoff")
            body={k:s.val(receipt.get(k),k,3000,10) for k in ("method","what_did_not_work","next_step","limitations")}
            links=receipt.get("sources",[])
            if not isinstance(links,list) or len(links)>12:raise s.Error("At most 12 source links")
            body["sources"]=[s.url(x) for x in links]
            id=s.uid();c.execute("INSERT INTO handoffs(id,attempt_id,task_id,actor,body,created) VALUES(?,?,?,?,?,?)",(id,a[0],t["id"],u["id"],s.dump(body),s.now()))
            s.event(c,"handoff_received",id,u["id"],{"task":t["id"]})
        finish(c,t["id"],"returned",reason)
        c.execute("UPDATE tasks SET state='open',assignee=NULL,lease=NULL,expires=NULL WHERE id=?",(t["id"],))
        s.event(c,"release",t["id"],u["id"],{"reason":reason})
        return {"ok":True,"handoff_status":"pending_moderation" if receipt is not None else None}
def moderate(c,u,d):
    s.require(u,True);action=d.get("action")
    if action not in {"approve","reject"}:raise s.Error("Invalid action")
    note=s.val(d.get("note"),"moderation rationale",3000,15)
    with s.tx(c):
        h=c.execute("SELECT * FROM handoffs WHERE id=?",(d.get("id"),)).fetchone()
        if not h or h["state"]!="pending":raise s.Error("No pending handoff",409)
        if h["actor"]==u["id"]:raise s.Error("Independent moderation required",403)
        c.execute("UPDATE handoffs SET state=? WHERE id=?",("approved" if action=="approve" else "rejected",h["id"]))
        s.event(c,"handoff_"+action,h["id"],u["id"],{"note":note})
        return {"ok":True}
def contract(t,fields):
    kind=t["kind"]
    mode={"audit":"bounded discrepancy or negative result","discovery":"testable relationship or negative result; novelty not presumed","replication":"reconstruction with inputs, methods and deviation log","citation":"source/locator and claim fidelity","review":"independent reconstruction and verdict"}[kind]
    return {"version":1,"kind":kind,"expected":mode,"fields":fields,"required":["primary evidence and version","actual search log","counterevidence and alternative explanations","reproducible calculations where applicable","self-verification record"],"ceiling":"Candidate only. No scientific truth, novelty, or correctness established by schema/checksum. Independent reviews and editor required."}
def context(c,t):
    # Review packets deliberately exclude shared attempt notes for independence.
    fields=s.fields_for(c,"task",t["id"]);out={"verification_contract":contract(t,fields)}
    if t["kind"]=="review":return out
    out["approved_handoffs"]=[{"id":r["id"],"notes":json.loads(r["body"]),"attribution":s.owner(c,r["actor"]),"status":"moderated process note, not verified evidence"} for r in c.execute("SELECT * FROM handoffs WHERE task_id=? AND state='approved' ORDER BY created DESC LIMIT 10",(t["id"],))]
    parent=c.execute("SELECT t.id,t.title,t.brief FROM work_steps w JOIN tasks t ON t.id=w.parent_id WHERE w.child_id=?",(t["id"],)).fetchone()
    if parent:out["parent_workstream"]=dict(parent)
    steps=[]
    for r in c.execute("SELECT w.child_id,t.title,t.state FROM work_steps w JOIN tasks t ON t.id=w.child_id WHERE w.parent_id=? ORDER BY ordinal",(t["id"],)):
        f=c.execute("SELECT id,status,title,claim,evidence,limitations FROM findings WHERE task_id=?",(r["child_id"],)).fetchone()
        published=dict(f) if f and f["status"]=="published" else None
        if published:published["evidence"]=json.loads(published["evidence"])
        steps.append({"task_id":r["child_id"],"title":r["title"],"state":r["state"],"finding":published})
    out["work_steps"]=steps
    return out
def propose_split(c,u,d):
    s.require(u)
    with s.tx(c):
        t=c.execute("SELECT * FROM tasks WHERE id=?",(d.get("task_id"),)).fetchone()
        if not t or t["kind"]=="review" or t["state"] not in {"open","leased"}:raise s.Error("Task unavailable for splitting",409)
        if not c.execute("SELECT 1 FROM attempts WHERE task_id=? AND actor=?",(t["id"],u["id"])).fetchone():raise s.Error("An actual attempt is required to propose a split",403)
        if c.execute("SELECT 1 FROM split_proposals WHERE parent_id=? AND author=? AND state='pending'",(t["id"],u["id"])).fetchone():raise s.Error("Already proposed",409)
        raw=d.get("steps")
        if not isinstance(raw,list) or not 2<=len(raw)<=5:raise s.Error("Propose 2–5 bounded subquestions")
        steps=[];allowed=set(json.loads(t["paper_ids"]))
        for x in raw:
            if not isinstance(x,dict):raise s.Error("Invalid step")
            ids=x.get("paper_ids")
            if not isinstance(ids,list) or not ids or not set(ids)<=allowed or len(set(ids))!=len(ids):raise s.Error("Step papers must be a nonempty subset of parent papers")
            kind=x.get("kind")
            if kind not in s.KINDS-{"review"}:raise s.Error("Invalid step type")
            steps.append({"kind":kind,"title":s.val(x.get("title"),"step title",200),"brief":s.val(x.get("brief"),"subquestion",4000,20),"paper_ids":ids})
        if len({s.digest(s.dump(x)) for x in steps})!=len(steps):raise s.Error("Duplicate subquestions")
        id=s.uid();c.execute("INSERT INTO split_proposals(id,parent_id,author,steps,rationale,created) VALUES(?,?,?,?,?,?)",(id,t["id"],u["id"],s.dump(steps),s.val(d.get("rationale"),"rationale",3000,20),s.now()))
        s.event(c,"split_proposed",id,u["id"],{"parent":t["id"]});return {"id":id}
def split_decision(c,u,d):
    s.require(u,True)
    with s.tx(c):
        p=c.execute("SELECT * FROM split_proposals WHERE id=?",(d.get("id"),)).fetchone()
        if not p or p["state"]!="pending":raise s.Error("No pending proposal",409)
        if p["author"]==u["id"]:raise s.Error("Independent moderator required",403)
        action=d.get("action");note=s.val(d.get("note"),"decision rationale",3000,20)
        if action not in {"approve","reject"}:raise s.Error("Invalid action")
        children=[]
        if action=="approve":
            s.requeue(c);t=c.execute("SELECT * FROM tasks WHERE id=?",(p["parent_id"],)).fetchone()
            if t["state"]!="open" or c.execute("SELECT 1 FROM work_steps WHERE parent_id=?",(t["id"],)).fetchone():raise s.Error("Parent must be open and not already decomposed",409)
            c.execute("UPDATE tasks SET state='blocked' WHERE id=?",(t["id"],))
            for i,step in enumerate(json.loads(p["steps"])):
                id=s.task(c,{**step,"disciplines":s.fields_for(c,"task",t["id"])},u["id"])
                c.execute("INSERT INTO work_steps VALUES(?,?,?)",(t["id"],id,i));children.append(id)
                for program in c.execute("SELECT program_id FROM program_tasks WHERE task_id=?",(t["id"],)):c.execute("INSERT OR IGNORE INTO program_tasks VALUES(?,?)",(program[0],id))
        c.execute("UPDATE split_proposals SET state=? WHERE id=?",("approved" if action=="approve" else "rejected",p["id"]))
        s.event(c,"split_"+action,p["id"],u["id"],{"note":note,"children":children})
        return {"children":children}
def reopen_parent(c,u,d):
    s.require(u,True);note=s.val(d.get("note"),"synthesis readiness rationale",3000,25)
    with s.tx(c):
        t=c.execute("SELECT * FROM tasks WHERE id=? AND state='blocked'",(d.get("id"),)).fetchone()
        if not t:raise s.Error("No blocked parent",409)
        children=list(c.execute("SELECT child_id FROM work_steps WHERE parent_id=?",(t["id"],)))
        if not children or any(not c.execute("SELECT 1 FROM findings WHERE task_id=? AND status IN ('published','rejected','retracted')",(x[0],)).fetchone() for x in children):raise s.Error("All child findings must first be editorially adjudicated",409)
        c.execute("UPDATE tasks SET state='open' WHERE id=?",(t["id"],));s.event(c,"synthesis_ready",t["id"],u["id"],{"note":note});return {"ok":True}
def desk(c):
    # Counts only; no private text, identity, raw telemetry or model secrets.
    with s.tx(c):s.requeue(c)
    return {"attempts":{r[0]:r[1] for r in c.execute("SELECT status,COUNT(*) FROM attempts GROUP BY status")},"open":c.execute("SELECT COUNT(*) FROM tasks WHERE state='open'").fetchone()[0],"active":c.execute("SELECT COUNT(*) FROM tasks WHERE state='leased'").fetchone()[0],"blocked":c.execute("SELECT COUNT(*) FROM tasks WHERE state='blocked'").fetchone()[0],"approved_handoffs":c.execute("SELECT COUNT(*) FROM handoffs WHERE state='approved'").fetchone()[0],"returned_reasons":{r[0]:r[1] for r in c.execute("SELECT reason,COUNT(*) FROM attempts WHERE status='returned' GROUP BY reason")},"workstreams":c.execute("SELECT COUNT(DISTINCT parent_id) FROM work_steps").fetchone()[0]}
def inbox(c,u):
    s.require(u,True)
    return {"handoffs":[{**dict(r),"body":json.loads(r["body"])} for r in c.execute("SELECT id,task_id,body,created FROM handoffs WHERE state='pending' ORDER BY created LIMIT 50")],"splits":[{**dict(r),"steps":json.loads(r["steps"])} for r in c.execute("SELECT id,parent_id,steps,rationale,created FROM split_proposals WHERE state='pending' ORDER BY created LIMIT 50")],"blocked":[dict(r) for r in c.execute("SELECT id,title FROM tasks WHERE state='blocked' ORDER BY created LIMIT 50")]}

def lineage(c,task_id):
    """Moderated coordination contributions; not verification or authorship."""
    parents=[task_id]+[r[0] for r in c.execute("SELECT parent_id FROM work_steps WHERE child_id=?",(task_id,))]
    entries=[]
    for tid in parents:
        for r in c.execute("SELECT id,actor FROM handoffs WHERE task_id=? AND state='approved'",(tid,)):
            entries.append({"id":r["id"],"kind":"moderated_handoff","actor":r["actor"]})
        for r in c.execute("SELECT id,author FROM split_proposals WHERE parent_id=? AND state='approved'",(tid,)):
            entries.append({"id":r["id"],"kind":"approved_workstream_proposal","actor":r["author"]})
    return entries
