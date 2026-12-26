"""Operator-run recurring metadata feeds. No autonomous inference or consumer account access."""
import datetime as dt, json
from . import core as s, sources, planner
SCHEMA="""
CREATE TABLE IF NOT EXISTS metadata_feeds(id TEXT PRIMARY KEY,provider TEXT NOT NULL,query TEXT NOT NULL,disciplines TEXT NOT NULL,result_limit INTEGER NOT NULL,interval_hours INTEGER NOT NULL,auto_queue INTEGER NOT NULL,next_due TEXT NOT NULL,lease TEXT,lease_expires TEXT,enabled INTEGER NOT NULL DEFAULT 1,created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS metadata_feed_runs(id TEXT PRIMARY KEY,feed_id TEXT NOT NULL REFERENCES metadata_feeds(id),started TEXT NOT NULL,finished TEXT,status TEXT NOT NULL,papers INTEGER NOT NULL DEFAULT 0,tasks INTEGER NOT NULL DEFAULT 0,error TEXT);
"""
def init(c):c.executescript(SCHEMA)
def future(hours):return (dt.datetime.now(dt.timezone.utc)+dt.timedelta(hours=hours)).isoformat(timespec="seconds")
def create(c,d,actor=None):
    provider=d.get("provider")
    if provider not in sources.SOURCES:raise s.Error("Unknown source provider")
    fields=s.resolve_disciplines(d.get("disciplines"));query=s.val(d.get("query"),"query",500)
    limit=d.get("limit",25);interval=d.get("interval_hours",24)
    if type(limit)!=int or not 1<=limit<=100 or type(interval)!=int or not 1<=interval<=8760:raise s.Error("Feed limit 1–100, interval 1–8760 hours")
    existing=c.execute("SELECT id FROM metadata_feeds WHERE provider=? AND query=? AND disciplines=?",(provider,query,s.dump(sorted(fields)))).fetchone()
    if existing:raise s.Error("Feed already exists",409)
    id=s.uid()
    c.execute("INSERT INTO metadata_feeds(id,provider,query,disciplines,result_limit,interval_hours,auto_queue,next_due,created) VALUES(?,?,?,?,?,?,?,?,?)",(id,provider,query,s.dump(sorted(fields)),limit,interval,int(d.get("auto_queue",True) is True),s.now(),s.now()))
    s.event(c,"feed_created",id,actor,{"provider":provider,"disciplines":fields})
    return id
def list_feeds(c):
    return [{"id":r["id"],"provider":r["provider"],"query":r["query"],"disciplines":json.loads(r["disciplines"]),"limit":r["result_limit"],"interval_hours":r["interval_hours"],"next_due":r["next_due"],"enabled":bool(r["enabled"]),"leased":bool(r["lease"] and r["lease_expires"]>s.now())} for r in c.execute("SELECT * FROM metadata_feeds ORDER BY created DESC LIMIT 100")]
def run_due(c,max_feeds=10):
    if type(max_feeds)!=int or not 1<=max_feeds<=100:raise s.Error("max_feeds must be 1–100")
    runs=[]
    for _ in range(max_feeds):
        with s.tx(c):
            f=c.execute("SELECT * FROM metadata_feeds WHERE enabled=1 AND next_due<=? AND (lease IS NULL OR lease_expires<=?) ORDER BY next_due,id LIMIT 1",(s.now(),s.now())).fetchone()
            if not f:break
            run=s.uid();c.execute("UPDATE metadata_feed_runs SET status='abandoned',finished=? WHERE feed_id=? AND status='running'",(s.now(),f["id"]));c.execute("UPDATE metadata_feeds SET lease=?,lease_expires=? WHERE id=?",(run,future(.5),f["id"]));c.execute("INSERT INTO metadata_feed_runs(id,feed_id,started,status) VALUES(?,?,?,'running')",(run,f["id"],s.now()))
        try:
            rows=sources.search(f["provider"],f["query"],f["result_limit"])
            with s.tx(c):
                if not c.execute("SELECT 1 FROM metadata_feeds WHERE id=? AND lease=?",(f["id"],run)).fetchone():raise s.Error("Feed lease lost",409)
                ids=list(dict.fromkeys(s.paper(c,{**r,"disciplines":json.loads(f["disciplines"])}) for r in rows))
                tasks=planner.plan(c,ids) if ids and f["auto_queue"] else []
                c.execute("UPDATE metadata_feed_runs SET status='success',finished=?,papers=?,tasks=? WHERE id=?",(s.now(),len(ids),len(tasks),run))
                c.execute("UPDATE metadata_feeds SET lease=NULL,lease_expires=NULL,next_due=? WHERE id=? AND lease=?",(future(f["interval_hours"]),f["id"],run))
                s.event(c,"feed_run",f["id"],None,{"run":run,"papers":len(ids),"tasks":len(tasks)})
                runs.append({"feed_id":f["id"],"status":"success","papers":len(ids),"tasks":len(tasks)})
        except (sources.SourceError,s.Error,ValueError,TypeError) as e:
            # Provider errors contain sanitized messages, not credential-bearing URLs.
            msg=str(e)[:250] if isinstance(e,(sources.SourceError,s.Error)) else "Invalid metadata record"
            with s.tx(c):
                c.execute("UPDATE metadata_feed_runs SET status='failed',finished=?,error=? WHERE id=? AND status='running'",(s.now(),msg,run))
                c.execute("UPDATE metadata_feeds SET lease=NULL,lease_expires=NULL,next_due=? WHERE id=? AND lease=?",(future(min(f["interval_hours"],1)),f["id"],run))
            runs.append({"feed_id":f["id"],"status":"failed","error":msg})
    return runs
