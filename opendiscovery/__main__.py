import argparse, contextlib, json, os
from . import core as s, sources, disciplines, planner, feeds
from .server import serve
def main():
    p=argparse.ArgumentParser(prog="python -m opendiscovery");p.add_argument("--db",default=os.environ.get("OPENDISCOVERY_DB","data/opendiscovery.sqlite3")); sub=p.add_subparsers(dest="cmd",required=True)
    run=sub.add_parser("serve");run.add_argument("--host",default="127.0.0.1");run.add_argument("--port",default=8080,type=int)
    ed=sub.add_parser("editor");ed.add_argument("name")
    imp=sub.add_parser("import");imp.add_argument("query");imp.add_argument("--source",choices=sources.SOURCES,default="europepmc");imp.add_argument("--field",choices=disciplines.REGISTRY,action="append");imp.add_argument("--limit",type=int,default=25);imp.add_argument("--queue",action="store_true")
    pl=sub.add_parser("plan");pl.add_argument("--limit",type=int,default=100);pl.add_argument("--max-pairs",type=int,default=10)
    feed=sub.add_parser("feed-add");feed.add_argument("query");feed.add_argument("--source",choices=sources.SOURCES,required=True);feed.add_argument("--field",choices=disciplines.REGISTRY,action="append");feed.add_argument("--limit",type=int,default=25);feed.add_argument("--interval-hours",type=int,default=24);feed.add_argument("--no-queue",action="store_true")
    sub.add_parser("feeds");sync=sub.add_parser("sync");sync.add_argument("--max-feeds",type=int,default=10)
    sub.add_parser("seed");sub.add_parser("verify-ledger");sub.add_parser("fields")
    args=p.parse_args()
    if args.cmd=="fields":print(json.dumps(disciplines.all_disciplines(),indent=2));return
    s.init(args.db)
    if args.cmd=="serve":return serve(args.db,args.host,args.port)
    with contextlib.closing(s.db(args.db)) as c:
        if args.cmd=="feed-add":
            with s.tx(c):print(json.dumps({"id":feeds.create(c,{"provider":args.source,"query":args.query,"disciplines":args.field,"limit":args.limit,"interval_hours":args.interval_hours,"auto_queue":not args.no_queue})}))
            return
        if args.cmd=="feeds":print(json.dumps(feeds.list_feeds(c),indent=2));return
        if args.cmd=="sync":
            runs=feeds.run_due(c,args.max_feeds);print(json.dumps(runs));return int(any(x["status"]=="failed" for x in runs))
        if args.cmd=="editor":print(json.dumps(s.register(c,{"name":args.name},"editor")));return
        if args.cmd=="verify-ledger":
            valid=s.verify_chain(c);print("valid" if valid else "INVALID");return 0 if valid else 1
        if args.cmd=="plan":
            ids=[r[0] for r in c.execute("SELECT id FROM papers ORDER BY imported DESC LIMIT ?",(min(max(1,args.limit),100),))]
            with s.tx(c):print(json.dumps({"task_ids":planner.plan(c,ids,max_pairs=args.max_pairs) if ids else []}))
            return
        if args.cmd=="seed":
            papers=[
            {"title":"Large Language Model Influence on Diagnostic Reasoning: A Randomized Clinical Trial","doi":"10.1001/jamanetworkopen.2024.40969","year":2024,"journal":"JAMA Network Open","source":"pilot bibliography","open_access":True,"disciplines":["medicine","computer-science"]},
            {"title":"From tool to teammate in a randomized controlled trial of clinician-AI collaborative workflows for diagnosis","doi":"10.1038/s41746-026-02545-1","year":2026,"journal":"npj Digital Medicine","source":"pilot bibliography","open_access":True,"disciplines":["medicine","computer-science"]},
            {"title":"Attention Is All You Need","doi":"10.48550/arXiv.1706.03762","year":2017,"journal":"arXiv","source":"starter bibliography","disciplines":["computer-science"]},
            {"title":"The FAIR Guiding Principles for scientific data management and stewardship","doi":"10.1038/sdata.2016.18","year":2016,"journal":"Scientific Data","source":"starter bibliography","disciplines":["general","computer-science"]},
            {"title":"Estimating the reproducibility of psychological science","doi":"10.1126/science.aac4716","year":2015,"journal":"Science","source":"starter bibliography","disciplines":["psychology"]}]
        else:
            try:papers=[{**r,"disciplines":args.field or ["general"]} for r in sources.search(args.source,args.query,args.limit)]
            except sources.SourceError as e:raise SystemExit(str(e)) from None
        with s.tx(c):
            ids=list(dict.fromkeys(s.paper(c,r) for r in papers))
            tasks=planner.plan(c,ids) if ids and (args.cmd=="seed" or args.queue) else []
            if args.cmd=="seed" and len(ids)>1 and not planner.has_task(c,"discovery",ids[:2]):tasks.append(s.task(c,{"kind":"discovery","title":"Compare diagnostic reasoning trial designs","brief":"Compare estimands, populations, workflows, comparators and evidence. Look for meaningful unexplained differences without claiming cross-trial causality.","paper_ids":ids[:2]}))
            print(json.dumps({"papers":ids,"task_ids":tasks,"stats":s.public_stats(c)}))
if __name__=="__main__":raise SystemExit(main())
