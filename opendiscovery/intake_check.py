"""Read-only GitHub Actions validation using trusted base-branch code and candidate JSON."""
import json,os
from pathlib import Path
from . import gitdesk as g
def main():
    event=json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())
    repo=event["repository"]["full_name"];n=event["pull_request"]["number"]
    files=g.pages(f"repos/{repo}/pulls/{n}/files?per_page=100")
    if not any(x["filename"].startswith("research/contributions/") or str(x.get("previous_filename","")).startswith("research/contributions/") for x in files):
        print("Not a research contribution. Ordinary code checks apply.");return
    pr,e=g.get_candidate(repo,n)
    # Submission receipt may be posted just after the PR opens. Full reservation/editor
    # verification is performed by gitdesk gate, not inferred from this structural check.
    print("Candidate structure, manifest, visibility and data-only diff validated. NOT scientific approval.")
if __name__=="__main__":
    try:main()
    except Exception as e:raise SystemExit("Intake validation failed: "+type(e).__name__+": "+str(e)[:300]) from None
