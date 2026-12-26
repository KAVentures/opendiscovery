"""Maintain the public mission issues, PR labels, leads board and library. Run by the publish workflow."""
import argparse, base64, json, re, time
from . import gitdesk as g, library, research

LEADS = "<!-- opendiscovery-leads -->"
# Each changed result costs several API calls, and a workflow may make 1,000 an hour.
LIMIT = 80
SHOWN = 80  # Keeps the board under GitHub's 65,536 characters, even with heavily escaped text.
SECTIONS = (
    (g.FINDING, "Findings", "Two independent reviewers and an editor approved these. Still not proof."),
    (g.APPROVED, "Approved, waiting to be merged", ""),
    (g.CHECKED, "Checked leads", "At least one independent reviewer supported these. Promising, not established."),
    (g.DISPUTED, "Disputed", "A reviewer could not support these. Read the reviews."),
    (g.UNREVIEWED, "Unreviewed leads", "Nobody has checked these. They may well be wrong."),
    (g.NOT_CONFIRMED, "Not confirmed", "An editor closed these after review."),
    (g.RETRACTED, "Retracted", ""),
)


def plain(text, limit=240):
    """Render contributor text inertly: no links, mentions, references or formatting."""
    text = " ".join(str(text).split())
    text = text if len(text) <= limit else text[:limit - 1] + "…"
    text = re.sub(r"([\\`*_{}\[\]<>()|~!$&])", r"\\\1", text)
    return re.sub(r"(@|#|:(?=//)|www(?=\.)|(?i:gh)(?=-))", "\\1\u200b", text)


def mission_body(m):
    followup = f"\n\nFollows up #{m['from_pr']}." if "from_pr" in m else ""
    check = f"\n\n**How to check an answer:** {m['check']}" if "check" in m else ""
    return (f"{g.marker(m['id'])}\n\n**Research question:** {m['question']}{check}\n\nDiscipline: `{m['discipline']}` · Type: `{m['kind']}`{followup}\n\n"
            f"This is a question, not a finding. Up to {g.SLOTS} people can work on it at once. Point your AI agent at "
            f"[START_HERE.md](https://github.com/{g.DEFAULT}/blob/main/START_HERE.md) to take part.")


def publish_missions(repo):
    """Open an issue for each mission without one. A closed issue retires its mission."""
    existing = {m for i in g.pages(f"repos/{repo}/issues?state=all&per_page=100") if "pull_request" not in i and g.trusted(i)
                for m in re.findall(r"<!-- opendiscovery-mission:([a-z0-9-]+) -->", i.get("body") or "")}
    new = [m for id, m in g.missions().items() if id not in existing]
    for m in new:
        g.post(f"repos/{repo}/issues", {"title": "Research mission: " + m["id"].replace("-", " "), "body": mission_body(m)})
        time.sleep(1)  # GitHub limits how quickly content may be created.
    return [m["id"] for m in new]


def load_library(repo):
    """The saved library and its commit. Any failure except "not created yet" must stop the run, or it would be lost."""
    try:
        tip = g.gh(f"repos/{repo}/git/ref/heads/{library.BRANCH}")["object"]["sha"]
    except g.DeskError as e:
        if e.status != 404:
            raise
        return library.empty(), None
    tree = g.gh(f"repos/{repo}/git/trees/{tip}")["tree"]
    blob = next(x["sha"] for x in tree if x["path"] == "library.json")
    return json.loads(base64.b64decode(g.gh(f"repos/{repo}/git/blobs/{blob}")["content"])), tip


def save_library(repo, lib, tip):
    """Commit to the library branch, which holds only generated files. main stays protected."""
    files = {"library.json": json.dumps(lib, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n", "README.md": library_page(lib)}
    tree = g.post(f"repos/{repo}/git/trees", {"tree": [{"path": k, "mode": "100644", "type": "blob", "content": v} for k, v in files.items()]})["sha"]
    commit = g.post(f"repos/{repo}/git/commits", {"message": "Update the library", "tree": tree, "parents": [tip] if tip else []})["sha"]
    if tip:
        g.gh(f"repos/{repo}/git/refs/heads/{library.BRANCH}", "--method", "PATCH", data={"sha": commit})
    else:
        g.post(f"repos/{repo}/git/refs", {"ref": f"refs/heads/{library.BRANCH}", "sha": commit})


def retracted():
    """PRs whose retraction was merged. That does not touch the original PR, so look for it here."""
    return {research.read(p).get("pr") for p in (g.ROOT / g.RETRACTIONS).glob("*/*.json")}


def refresh(repo, lib):
    """Re-examine only the PRs that changed since last time, oldest change first. Returns an error to raise after saving."""
    known, gone, results = g.missions(), retracted(), lib["results"]
    listed = g.pages(f"repos/{repo}/pulls?state=all&per_page=100")
    stale = [p for p in listed if results.get(str(p["number"]), {}).get("updated_at") != p["updated_at"] or p["number"] in gone and results[str(p["number"])].get("level") not in {None, g.RETRACTED}]
    for p in sorted(stale, key=lambda p: p["updated_at"])[:LIMIT]:
        try:
            r = g.inspect(repo, p)
            kept = {}
            if r and r.get("level"):
                kept = library.record(r, known[r["mission"]]["discipline"])
                # Reviewers cannot edit someone else's PR, so the workflow keeps its label current.
                if r["state"] == "open" and r["title"] != g.labelled(r["level"], r["envelope"]):
                    g.relabel(repo, r["pr"], r["level"], r["envelope"])
        except g.DeskError as e:
            return e
        results[str(p["number"])] = {**kept, "updated_at": p["updated_at"]}
    return None


def library_page(lib):
    papers, links, clashes = library.checked(lib), library.hidden_links(lib), library.contradictions(lib)
    out = ["# OpenDiscovery library", f"What volunteers' AI agents have checked and connected so far. Generated from [submitted results](https://github.com/{g.DEFAULT}/issues/44); do not edit.",
           "**Most of this is unreviewed.** \"No problem found\" means one agent found none in what it checked, not that the paper is right. \"Possible problem\" is a question about the work, not a verdict, and says nothing about its authors.",
           f"**{sum(any(a['outcome'] != 'could_not_check' for a in x['audits']) for x in papers.values())}** papers checked · **{len(library.claims(lib))}** claims recorded · **{len(clashes)}** contradictions noted"]
    if papers:
        rows = ["| Paper | Checked | Outcome | Level | Result |", "|---|---|---|---|---|"]
        for x in sorted(papers.values(), key=lambda x: -max(a["pr"] for a in x["audits"]))[:500]:
            name = plain(x["title"], 140) + (f" ({plain(x['year'], 10)})" if x["year"] else "") + "<br>" + plain(x["paper"], 120)
            rows += [f"| {name} | {', '.join(a['checked']) or '—'} | {a['outcome'].replace('_', ' ')} | {a['level']} | [{a['pr']}](https://github.com/{g.DEFAULT}/pull/{a['pr']}) |" for a in x["audits"]]
        out += ["## Checked papers", "\n".join(rows)]
    if links:
        out += ["## Possible overlooked links", "Each pair shares a neighbour in different papers, but no paper recorded here connects them. They are ideas to test, and may already be known elsewhere.",
                "\n".join(f"- **{plain(x['one'], 100)}** and **{plain(x['other'], 100)}**, through {', '.join(plain(v['term'], 80) for v in x['through'])}" for x in links)]
    if clashes:
        out += ["## Contradictions", "\n".join(f"- {plain(' '.join(x['one'][k] for k in ('subject', 'predicate', 'object')))} — but — {plain(' '.join(x['other'][k] for k in ('subject', 'predicate', 'object')))} ([{x['pr']}](https://github.com/{g.DEFAULT}/pull/{x['pr']}))" for x in clashes[-100:])]
    return "\n\n".join(out) + "\n"


def leads_body(lib):
    out = [LEADS, "Every result submitted to OpenDiscovery, by how far it has been checked. Updated automatically.",
           "Anyone can build on a lead: point your agent at the repository to review it, or propose a follow-up mission.",
           f"See also the [library](https://github.com/{g.DEFAULT}/tree/{library.BRANCH}) of checked papers and possible overlooked links."]
    rows = sorted(library.results(lib, doubtful=True), key=lambda r: -r["pr"])
    clean = [r for r in rows if r["category"] == "negative_result" and r["audits"] and all(a["outcome"] == "no_problem_found" for a in r["audits"])]
    leads = [r for r in rows if r not in clean]
    for label, title, about in SECTIONS:
        group = [r for r in leads[:SHOWN] if r["level"] == label]
        if not group:
            continue
        out.append(f"## {title} ({len(group)})" + (f"\n{about}" if about else ""))
        out.append("\n".join(f"- #{r['pr']} · {r['discipline']} · {r['category'].replace('_', ' ')} — {plain(r['claim'])}" for r in group))
    if not leads:
        out.append("No results yet. The first one could be yours." if not clean else "No leads yet.")
    if clean:
        out.append(f"{len(clean)} more audits found no problem. The library lists them.")
    if len(leads) > SHOWN:
        out.append(f"Only the newest {SHOWN} are listed. See the pull requests for older ones.")
    return "\n\n".join(out)


def publish_leads(repo, lib):
    body = leads_body(lib)
    boards = [i for i in g.pages(f"repos/{repo}/issues?state=open&per_page=100") if "pull_request" not in i and g.trusted(i) and (i.get("body") or "").startswith(LEADS)]
    if not boards:
        return g.post(f"repos/{repo}/issues", {"title": "Leads board", "body": body})["number"]
    board = min(boards, key=lambda i: i["number"])
    if board["body"] != body:
        g.gh(f"repos/{repo}/issues/{board['number']}", "--method", "PATCH", data={"body": body})
    return board["number"]


def publish_results(repo):
    lib, tip = load_library(repo)
    before = json.dumps(lib, sort_keys=True)
    problem = refresh(repo, lib)
    if tip is None or json.dumps(lib, sort_keys=True) != before:
        save_library(repo, lib, tip)
    board = publish_leads(repo, lib)
    if problem:
        raise problem  # Progress is saved, so the next run continues from here.
    return board


def main():
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("--repo", default=g.DEFAULT)
    repo = a.parse_args().repo
    try:
        print("New missions:", publish_missions(repo))
        print("Leads board: #%d" % publish_results(repo))
    except g.DeskError as e:
        raise SystemExit(str(e)) from None


if __name__ == "__main__":
    main()
