"""Read-only GitHub Actions validation using trusted base-branch code and candidate JSON."""
import json, os
from pathlib import Path
from . import gitdesk as g


def touches(f, prefix):
    return any(str(f.get(k) or "").startswith(prefix) for k in ("filename", "previous_filename"))


def main():
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
    repo = event["repository"]["full_name"]
    n = event["pull_request"]["number"]
    files = g.pr_files(repo, n)
    if any(touches(f, g.RETRACTIONS) for f in files):
        path = g.data_file(files, g.RETRACTIONS)
        g.validate_retraction(repo, g.pr_blob(repo, g.gh(f"repos/{repo}/pulls/{n}"), path), path)
        print("Retraction record validated. It takes effect only if a maintainer merges it.")
    elif any(touches(f, g.PROPOSALS) for f in files):
        path = g.data_file(files, g.PROPOSALS)
        g.validate_proposal(g.pr_blob(repo, g.gh(f"repos/{repo}/pulls/{n}"), path), path)
        print("Mission proposal validated. It joins the queue only if a maintainer merges it.")
    elif any(touches(f, g.CONTRIBUTIONS) for f in files):
        g.get_candidate(repo, n)
        # The submission receipt may be posted just after the PR opens. Full reservation and
        # editor verification is performed by `gitdesk gate`, not by this structural check.
        print("Candidate structure, manifest, visibility and data-only diff validated. NOT scientific approval.")
    else:
        print("Not a research contribution. Ordinary code checks apply.")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        raise SystemExit("Intake validation failed: " + type(e).__name__ + ": " + str(e)[:300]) from None
