"""Maintain the public mission issues, PR labels and leads board. Run by the publish workflow."""
import argparse, re, time
from . import gitdesk as g

LEADS = "<!-- opendiscovery-leads -->"
# Each lead costs several API calls, and a workflow may make 1,000 an hour.
LIMIT = 80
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


def leads_body(rows, known):
    out = [LEADS, "Every result submitted to OpenDiscovery, by how far it has been checked. Updated automatically.",
           "Anyone can build on a lead: point your agent at the repository to review it, or propose a follow-up mission."]
    shown = [r for r in rows if r.get("level") and (r["state"] == "open" or r["level"] in {g.FINDING, g.NOT_CONFIRMED, g.RETRACTED})]
    for label, title, about in SECTIONS:
        group = [r for r in shown if r["level"] == label]
        if not group:
            continue
        out.append(f"## {title} ({len(group)})" + (f"\n{about}" if about else ""))
        out.append("\n".join(f"- #{r['pr']} · {known[r['mission']]['discipline']} · {r['category'].replace('_', ' ')} — {plain(r['claim'])}" for r in group))
    if not shown:
        out.append("No results yet. The first one could be yours.")
    if len(rows) >= LIMIT:
        out.append(f"Only the newest {LIMIT} submissions are listed. See the pull requests for older ones.")
    return "\n\n".join(out)


def publish_leads(repo):
    rows = g.survey(repo, "all", LIMIT)
    for r in rows:
        # Reviewers cannot edit someone else's PR, so the workflow keeps its label current.
        if r.get("level") and r["state"] == "open" and r["title"] != g.labelled(r["level"], r["envelope"]):
            g.relabel(repo, r["pr"], r["level"], r["envelope"])
    body = leads_body(rows, g.missions())
    boards = [i for i in g.pages(f"repos/{repo}/issues?state=open&per_page=100") if "pull_request" not in i and g.trusted(i) and (i.get("body") or "").startswith(LEADS)]
    if not boards:
        return g.post(f"repos/{repo}/issues", {"title": "Leads board", "body": body})["number"]
    board = min(boards, key=lambda i: i["number"])
    if board["body"] != body:
        g.gh(f"repos/{repo}/issues/{board['number']}", "--method", "PATCH", data={"body": body})
    return board["number"]


def main():
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("--repo", default=g.DEFAULT)
    repo = a.parse_args().repo
    try:
        print("New missions:", publish_missions(repo))
        print("Leads board: #%d" % publish_leads(repo))
    except g.DeskError as e:
        raise SystemExit(str(e)) from None


if __name__ == "__main__":
    main()
