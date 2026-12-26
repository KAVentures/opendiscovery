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
