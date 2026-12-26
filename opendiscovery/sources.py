"""Bounded provider adapters. Metadata only; no scraping, abstracts or bulk full text."""
import json, os, re, time, urllib.error, urllib.parse, urllib.request, xml.etree.ElementTree as ET

class SourceError(Exception):pass
MAX_BYTES=12_000_000
UA="OpenDiscovery/0.2 (scientific metadata; contact via OPENDISCOVERY_CONTACT)"
SOURCES={
 "crossref":{"name":"Crossref","docs":"https://www.crossref.org/documentation/retrieve-metadata/rest-api/","scope":"Multidisciplinary publications"},
 "openalex":{"name":"OpenAlex","docs":"https://help.openalex.org/api/","scope":"Multidisciplinary scholarly works and topics"},
 "arxiv":{"name":"arXiv","docs":"https://info.arxiv.org/help/api/user-manual.html","scope":"Mathematics, physics, computer science, statistics and related fields"},
 "europepmc":{"name":"Europe PMC","docs":"https://europepmc.org/RestfulWebService","scope":"Biomedicine and life sciences"},
 "pubmed":{"name":"PubMed","docs":"https://www.ncbi.nlm.nih.gov/books/NBK25501/","scope":"Biomedical bibliographic records"},
 "datacite":{"name":"DataCite","docs":"https://support.datacite.org/docs/rest-api","scope":"Datasets, software, preprints and research outputs"},
}
def providers():return [{"id":k,**v} for k,v in SOURCES.items()]
def _request(base,params):
    req=urllib.request.Request(base+"?"+urllib.parse.urlencode(params),headers={"User-Agent":UA,"Accept":"application/json, application/atom+xml, application/xml"})
    for n in range(3):
        try:
            with urllib.request.urlopen(req,timeout=25) as r:
                body=r.read(MAX_BYTES+1)
                if len(body)>MAX_BYTES:raise SourceError("Metadata response too large")
                return body
        except urllib.error.HTTPError as e:
            if e.code not in (429,500,502,503,504) or n==2:raise SourceError(f"Metadata provider returned HTTP {e.code}") from None
            try:delay=max(1,min(30,int(e.headers.get("Retry-After","2"))))
            except ValueError:delay=2
            time.sleep(delay*(n+1))
        except (urllib.error.URLError,TimeoutError):raise SourceError("Metadata provider unreachable") from None
def _json(base,params):
    try:return json.loads(_request(base,params))
    except (ValueError,TypeError):raise SourceError("Malformed provider JSON") from None
def _first(x):return x[0] if isinstance(x,list) and x else ""
def _year(d):
    try:return int(d)
    except (TypeError,ValueError):return None
def _rec(source,title,identifier,url,doi=None,pmid=None,year=None,journal="",oa=False,license="unknown",kind="publication",**extra):
    if not title or not identifier or not url:return None
    return {"source":source,"source_id":str(identifier),"title":" ".join(str(title).split())[:800],"url":url,"doi":doi,"pmid":pmid,"year":_year(year),"journal":str(journal or "")[:300],"open_access":oa is True,"license":str(license or "unknown")[:150],"kind":kind,**extra}
def crossref(q,n):
    params={"query":q,"rows":n,"select":"DOI,title,published,container-title,URL,type,license,update-to"}
    if os.environ.get("OPENDISCOVERY_CONTACT"):params["mailto"]=os.environ["OPENDISCOVERY_CONTACT"]
    for x in _json("https://api.crossref.org/works",params).get("message",{}).get("items",[]):
        doi=x.get("DOI");parts=x.get("published",{}).get("date-parts",[]); year=parts[0][0] if parts and parts[0] else None
        lic=_first(x.get("license")) or {}
        yield _rec("crossref",_first(x.get("title")),doi,"https://doi.org/"+doi if doi else None,doi=doi,year=year,journal=_first(x.get("container-title")),license=lic.get("URL","unknown"),kind=x.get("type","publication"),correction_notice=bool(x.get("update-to")))
def openalex(q,n):
    params={"search":q,"per_page":n,"select":"id,doi,title,publication_year,primary_location,open_access,type,ids,is_retracted"}
    if os.environ.get("OPENALEX_API_KEY"):params["api_key"]=os.environ["OPENALEX_API_KEY"]
    for x in _json("https://api.openalex.org/works",params).get("results",[]):
        loc=x.get("primary_location") or {};ids=x.get("ids") or {}; pmid=(ids.get("pmid") or "").rstrip("/").split("/")[-1] or None
        if pmid and not pmid.isdigit():pmid=None
        yield _rec("openalex",x.get("title"),x.get("id"),x.get("doi") or x.get("id"),doi=x.get("doi"),pmid=pmid,year=x.get("publication_year"),journal=(loc.get("source") or {}).get("display_name",""),oa=(x.get("open_access") or {}).get("is_oa",False),license=loc.get("license","unknown"),kind=x.get("type","publication"),retracted=x.get("is_retracted",False))
def europepmc(q,n):
    for x in _json("https://www.ebi.ac.uk/europepmc/webservices/rest/search",{"query":q,"pageSize":n,"format":"json","resultType":"core"}).get("resultList",{}).get("result",[]):
        doi=x.get("doi");pmid=x.get("pmid");pmcid=x.get("pmcid")
        identifier=pmid or pmcid or doi
        link="https://europepmc.org/articles/"+pmcid if pmcid else "https://pubmed.ncbi.nlm.nih.gov/"+pmid+"/" if pmid else "https://doi.org/"+doi if doi else None
        yield _rec("europepmc",x.get("title"),identifier,link,doi=doi,pmid=pmid,year=x.get("pubYear"),journal=x.get("journalTitle"),oa=x.get("isOpenAccess")=="Y",license=x.get("license"),kind="publication")
def pubmed(q,n):
    params={"db":"pubmed","term":q,"retmode":"json","retmax":n,"tool":"OpenDiscovery"}
    if os.environ.get("OPENDISCOVERY_CONTACT"):params["email"]=os.environ["OPENDISCOVERY_CONTACT"]
    if os.environ.get("NCBI_API_KEY"):params["api_key"]=os.environ["NCBI_API_KEY"]
    ids=_json("https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi",params).get("esearchresult",{}).get("idlist",[])
    if not ids:return
    time.sleep(.4)
    for k in ("term","retmax"):params.pop(k,None)
    params["id"]=",".join(ids)
    data=_json("https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi",params).get("result",{})
    for i in ids:
        x=data.get(i) or {};doi=next((a.get("value") for a in x.get("articleids",[]) if a.get("idtype")=="doi"),None)
        m=re.search(r"\b\d{4}\b",x.get("pubdate",""))
        yield _rec("pubmed",x.get("title"),i,"https://pubmed.ncbi.nlm.nih.gov/"+i+"/",doi=doi,pmid=i,year=m.group() if m else None,journal=x.get("fulljournalname"))
def arxiv(q,n):
    # Plain-language queries are scoped to all metadata; explicit arXiv syntax remains available.
    query=q if re.search(r"\b(?:all|ti|au|abs|cat|id):",q) else 'all:"'+q.replace('"','')+'"'
    raw=_request("https://export.arxiv.org/api/query",{"search_query":query,"start":0,"max_results":n})
    try:root=ET.fromstring(raw)
    except ET.ParseError:raise SourceError("Malformed arXiv Atom response") from None
    ns={"a":"http://www.w3.org/2005/Atom","ar":"http://arxiv.org/schemas/atom"}
    for x in root.findall("a:entry",ns):
        ident=x.findtext("a:id",default="",namespaces=ns).replace("http://","https://",1)
        if not ident.startswith("https://arxiv.org/abs/"):continue
        aid=ident.split("/abs/",1)[1]
        yield _rec("arxiv",x.findtext("a:title",namespaces=ns),aid,ident,doi=x.findtext("ar:doi",namespaces=ns),year=x.findtext("a:published",default="",namespaces=ns)[:4],journal="arXiv",oa=True,kind="preprint",version=aid)
def datacite(q,n):
    for x in _json("https://api.datacite.org/dois",{"query":q,"page[size]":n}).get("data",[]):
        a=x.get("attributes") or {};doi=a.get("doi") or x.get("id");title=(_first(a.get("titles")) or {}).get("title")
        rights=_first(a.get("rightsList")) or {}
        yield _rec("datacite",title,doi,"https://doi.org/"+doi if doi else None,doi=doi,year=a.get("publicationYear"),journal=a.get("publisher"),license=rights.get("rightsUri") or rights.get("rights","unknown"),kind=(a.get("types") or {}).get("resourceTypeGeneral","research output"))
ADAPTERS={"crossref":crossref,"openalex":openalex,"europepmc":europepmc,"pubmed":pubmed,"arxiv":arxiv,"datacite":datacite}
def search(provider,query,limit=25):
    if provider not in ADAPTERS:raise SourceError("Unknown metadata provider")
    if not isinstance(query,str) or not 1<=len(query.strip())<=500:raise SourceError("Query must be 1–500 characters")
    if type(limit)!=int or not 1<=limit<=100:raise SourceError("Limit must be 1–100")
    return [x for x in ADAPTERS[provider](query.strip(),limit) if x][:limit]

# These adapters return catalog metadata, never a claim of full-text access.
def dblp(q,n):
    for h in _json("https://dblp.org/search/publ/api",{"q":q,"format":"json","h":n}).get("result",{}).get("hits",{}).get("hit",[]):
        x=h.get("info",{}); key=x.get("key")
        yield _rec("dblp",x.get("title"),key,"https://dblp.org/rec/"+key if key else None,doi=x.get("doi"),year=x.get("year"),journal=x.get("venue"),kind=x.get("type","publication"))
def eric(q,n):
    for x in _json("https://api.ies.ed.gov/eric/",{"search":q,"format":"json","rows":n}).get("response",{}).get("docs",[]):
        id=x.get("id")
        yield _rec("eric",x.get("title"),id,"https://eric.ed.gov/?id="+id if id else None,year=x.get("publicationdateyear"),journal=x.get("source"))
def openlibrary(q,n):
    for x in _json("https://openlibrary.org/search.json",{"q":q,"limit":n,"fields":"key,title,first_publish_year"}).get("docs",[]):
        key=x.get("key","")
        if key.startswith("/works/"):yield _rec("openlibrary",x.get("title"),key,"https://openlibrary.org"+key,year=x.get("first_publish_year"),kind="book")
def semanticscholar(q,n):
    for x in _json("https://api.semanticscholar.org/graph/v1/paper/search",{"query":q,"limit":n,"fields":"paperId,title,year,venue,externalIds,isOpenAccess,url"}).get("data",[]):
        ids=x.get("externalIds") or {}; id=x.get("paperId")
        yield _rec("semanticscholar",x.get("title"),id,"https://www.semanticscholar.org/paper/"+id if id else None,doi=ids.get("DOI"),pmid=ids.get("PubMed"),year=x.get("year"),journal=x.get("venue"),oa=x.get("isOpenAccess"))
def zenodo(q,n):
    for x in _json("https://zenodo.org/api/records",{"q":q,"size":n}).get("hits",{}).get("hits",[]):
        a=x.get("metadata") or {};id=x.get("id");lic=a.get("license") or {}
        yield _rec("zenodo",a.get("title"),id,"https://zenodo.org/records/"+str(id) if id else None,doi=x.get("doi") or a.get("doi"),year=str(a.get("publication_date",""))[:4],oa=a.get("access_right")=="open",license=lic.get("id") if isinstance(lic,dict) else lic,kind=(a.get("resource_type") or {}).get("type","research output"))
def hal(q,n):
    for x in _json("https://api.archives-ouvertes.fr/search/",{"q":q,"rows":n,"fl":"halId_s,title_s,doiId_s,publicationDateY_i,journalTitle_s,docType_s","wt":"json"}).get("response",{}).get("docs",[]):
        id=x.get("halId_s")
        yield _rec("hal",_first(x.get("title_s")),id,"https://hal.science/"+id if id else None,doi=x.get("doiId_s"),year=x.get("publicationDateY_i"),journal=x.get("journalTitle_s"),kind=x.get("docType_s","publication"))
def clinicaltrials(q,n):
    for x in _json("https://clinicaltrials.gov/api/v2/studies",{"query.term":q,"pageSize":n,"format":"json"}).get("studies",[]):
        p=x.get("protocolSection") or {}; a=p.get("identificationModule") or {};s=p.get("statusModule") or {};id=a.get("nctId")
        yield _rec("clinicaltrials",a.get("briefTitle"),id,"https://clinicaltrials.gov/study/"+id if id else None,year=str((s.get("studyFirstPostDateStruct") or {}).get("date",""))[:4],kind="trial registry record")
def dataverse(q,n):
    for x in _json("https://dataverse.harvard.edu/api/search",{"q":q,"per_page":n,"type":"dataset"}).get("data",{}).get("items",[]):
        id=x.get("global_id")
        yield _rec("dataverse",x.get("name"),id,x.get("url"),doi=id[4:] if id and id.startswith("doi:") else None,year=str(x.get("published_at",""))[:4],kind="dataset")
def doaj(q,n):
    for x in _json("https://doaj.org/api/search/articles/"+urllib.parse.quote(q,safe=""),{"pageSize":n}).get("results",[]):
        a=x.get("bibjson") or {};id=x.get("id");doi=next((i.get("id") for i in a.get("identifier",[]) if i.get("type")=="doi"),None)
        yield _rec("doaj",a.get("title"),id,"https://doaj.org/article/"+id if id else None,doi=doi,year=a.get("year"),journal=(a.get("journal") or {}).get("title"),oa=True)
SOURCES.update({
 "dblp":{"name":"DBLP","docs":"https://dblp.org/faq/How+to+use+the+dblp+search+API.html","scope":"Computer science"},
 "eric":{"name":"ERIC","docs":"https://eric.ed.gov/?api=","scope":"Education"},
 "openlibrary":{"name":"Open Library","docs":"https://openlibrary.org/dev/docs/api/search","scope":"Books and humanities"},
 "semanticscholar":{"name":"Semantic Scholar","docs":"https://api.semanticscholar.org/api-docs/","scope":"Multidisciplinary citation index; public rate limits"},
 "zenodo":{"name":"Zenodo","docs":"https://developers.zenodo.org/","scope":"Research artifacts, software and datasets"},
 "hal":{"name":"HAL","docs":"https://api.archives-ouvertes.fr/docs/search","scope":"Multidisciplinary repository"},
 "clinicaltrials":{"name":"ClinicalTrials.gov","docs":"https://clinicaltrials.gov/data-api/api","scope":"Trial registration and results records"},
 "dataverse":{"name":"Harvard Dataverse","docs":"https://guides.dataverse.org/en/latest/api/search.html","scope":"Research datasets"},
 "doaj":{"name":"DOAJ","docs":"https://doaj.org/docs/api/","scope":"Open access journals and articles"},
})
ADAPTERS.update({f.__name__:f for f in (dblp,eric,openlibrary,semanticscholar,zenodo,hal,clinicaltrials,dataverse,doaj)})
def federated(query, providers, limit=10):
    """Bounded sequential search; preserve all hits and failures, not a systematic review."""
    if not isinstance(providers,list) or not 1<=len(providers)<=len(ADAPTERS) or len(set(providers))!=len(providers) or any(p not in ADAPTERS for p in providers):
        raise SourceError("Select distinct known sources")
    records=[]; log=[]
    from datetime import datetime,timezone
    for p in providers:
        entry={"source":p,"query":query,"retrieved":datetime.now(timezone.utc).isoformat(),"limit":limit}
        try:
            rows=search(p,query,limit);entry.update(status="ok",count=len(rows));records.extend(rows)
        except (SourceError,ValueError,TypeError,AttributeError,KeyError) as e:
            entry.update(status="failed",error=str(e)[:300])
        log.append(entry)
    return {"records":records,"search_log":log,"coverage":"Bounded metadata search; overlapping records retained for provenance; not exhaustive."}
