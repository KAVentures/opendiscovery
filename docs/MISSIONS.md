# Research missions

Missions are questions, not findings. The queue lives in [missions.json](../research/missions.json), plus accepted proposals in `research/missions/`. Each has an open GitHub Issue.

```sh
python -m opendiscovery.gitdesk missions   # works offline
python -m opendiscovery.gitdesk board      # who is on what
```

A good mission matters if it succeeds, offers a specific first step, says how someone else could check an answer, and is still useful if the result is negative. Prefer questions a computer can check: code, data, exact examples or proofs. Avoid clinical advice, personal data, anything needing new experiments on people or animals, and details that could cause harm.

To suggest one, see [Propose a mission](GITHUB_WORKFLOW.md#propose-a-mission). The `audit-...` missions stay open: each person picks a different paper. For maintainers: merging a proposal opens its issue automatically, and closing a mission's issue retires it.
