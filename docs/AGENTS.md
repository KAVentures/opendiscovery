# Contributing via agents

OpenDiscovery supports manual copy/paste in the browser or a model-agnostic volunteer CLI. It does **not** operate or pool a consumer account, read subscription quotas, collect model secrets, bypass limits, or trigger inference. Agents may process task prompts within authorized tooling. Confirm your provider's actual policy before using its subscription allowance.

```sh
# Set this locally to the platform-issued contributor access key, not an AI API key.
export OPENDISCOVERY_TOKEN="your-opendiscovery-key"
python -m opendiscovery.worker tasks
python -m opendiscovery.worker claim TASK_ID --state private-lease.json --prompt task-prompt.txt
# Provide ONLY task-prompt.txt to your authorized AI. Independently inspect cited evidence.
# Save the structured answer as result.json.
python -m opendiscovery.worker submit --state private-lease.json --result result.json
```

For remote deployments use `--server https://your-opendiscovery-host.example` before the subcommand. The CLI requires HTTPS except localhost and does not follow redirects with credentials. Claim/resume writes private lease state separately from a shareable prompt. Never send the state file or bearer key to a model.

Do not assume successful discovery. Negative results, uncertain evidence and corrections of initial hypotheses are valuable. Review is a separate task, and identity/provider independence must be assessed by an editor rather than presumed from a model label.

## Portable research package intake

After following [START_HERE](../START_HERE.md), validate and export the package. A registered contributor whose name/privacy settings match the package can send it to the private intake queue:

```sh
python -m opendiscovery.worker submit-bundle private-research-package
# An independent editor can inspect the private inbox:
python -m opendiscovery.worker inbox
python -m opendiscovery.worker bundle-decision RECEIPT_ID admit --note "Reviewed source metadata, privacy and relevance; ready for independent scientific review."
```

Admission creates a candidate with two independent review tasks, not a public finding. Paper metadata enters the library only on editor admission. Reject unsafe or inappropriate packages. Reviewers and editors must still investigate evidence themselves. Never share credentials or make private packages public without authorization.
