"""Deterministic, explainable queue generation; no semantic or novelty claim implied."""
from collections import defaultdict
import re, itertools
from . import core as s
STOP=set("a an and the of for in to from by with on at is are as using study analysis evaluation effect results research approach based model methods new toward towards".split())
def terms(title):return {x for x in re.findall(r"[a-z0-9][a-z0-9-]{2,}",title.lower()) if x not in STOP}
def has_task(c,kind,ids):
    target=sorted(ids)
    return any(sorted(s.json.loads(r[0]))==target for r in c.execute("SELECT paper_ids FROM tasks WHERE kind=? AND finding_id IS NULL",(kind,)))
def plan(c,ids,*,audit=True,cross_fields=True,replication=True,max_pairs=10,actor=None):
    if not isinstance(ids,list) or not 1<=len(ids)<=100 or len(ids)!=len(set(ids)):raise s.Error("Select 1–100 distinct papers")
    if type(max_pairs)!=int or not 0<=max_pairs<=50:raise s.Error("Max pairs must be 0–50")
    papers=[]
    for i in ids:
        r=c.execute("SELECT * FROM papers WHERE id=?",(i,)).fetchone()
        if not r:raise s.Error("Unknown paper ID")
        p=s.paper_detail(c,r);papers.append(p)
    created=[]
    for p in papers:
        if audit and not has_task(c,"audit",[p["id"]]):
            created.append(s.task(c,{"kind":"audit","title":"Audit: "+p["title"][:280],"brief":"Inspect reporting consistency, methods, source claims, original protocol or assumptions, and uncertainty. Record negative findings and avoid unsupported allegations.","paper_ids":[p["id"]],"disciplines":p["disciplines"]},actor))
        # Dataset/software metadata is a reproducibility lead, not proof of data/code availability.
        kinds={a["metadata"].get("kind","").lower() for a in p["sources"]}
        if replication and kinds.intersection({"dataset","software","computationalnotebook","model"}) and not has_task(c,"replication",[p["id"]]):
            created.append(s.task(c,{"kind":"replication","title":"Reproducibility assessment: "+p["title"][:260],"brief":"Check lawful artifact availability, exact versions, documentation, execution requirements and published claims. Execute only if permitted in a safe environment; report actual outcome or inability, never fabricate.","paper_ids":[p["id"]],"disciplines":p["disciplines"]},actor))
    if cross_fields:
        ranked=[]
        for a,b in itertools.combinations(papers,2):
            fa=set(a["disciplines"])-{"general"};fb=set(b["disciplines"])-{"general"}
            if not fa or not fb or fa.intersection(fb):continue
            ta,tb=terms(a["title"]),terms(b["title"]); common=ta&tb
            if len(common)<2:continue
            ranked.append((len(common)/max(len(ta|tb),1),a,b,sorted(common)))
        ranked.sort(key=lambda x:(-x[0],x[1]["id"],x[2]["id"]))
        pair_count=0
        for score,a,b,common in ranked:
            pair=[a["id"],b["id"]]
            if pair_count>=max_pairs:break
            if has_task(c,"discovery",pair):continue
            created.append(s.task(c,{"kind":"discovery","title":"Cross-disciplinary relationship: "+", ".join(common[:5]),"brief":"Lexical overlap only: "+", ".join(common)+". Determine if the shared concepts genuinely align across fields, search for prior connections and counterevidence, compare definitions and settings, then propose a falsifiable hypothesis or negative result. Do not equate shared words with scientific relevance.","paper_ids":pair,"disciplines":sorted(set(a["disciplines"]+b["disciplines"]))[:8]},actor));pair_count+=1
    return created
def create_program(c,d,actor):
    title=s.val(d.get("title"),"program title",300);description=s.val(d.get("description"),"program description",8000,20);fields=s.resolve_disciplines(d.get("disciplines"))
    id=s.uid();c.execute("INSERT INTO research_programs VALUES(?,?,?,?,?)",(id,title,description,s.dump(fields),s.now()));s.event(c,"program",id,actor,{"disciplines":fields});return id
def attach(c,program,task_ids):
    if not c.execute("SELECT 1 FROM research_programs WHERE id=?",(program,)).fetchone():raise s.Error("Unknown program")
    for t in task_ids:c.execute("INSERT OR IGNORE INTO program_tasks VALUES(?,?)",(program,t))
def programs(c):
    return [{"id":r["id"],"title":r["title"],"description":r["description"],"disciplines":s.json.loads(r["disciplines"]),"task_count":r["n"]} for r in c.execute("SELECT p.*, (SELECT count(*) FROM program_tasks t WHERE t.program_id=p.id) n FROM research_programs p ORDER BY created DESC LIMIT 100")]
