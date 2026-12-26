# OpenDiscovery

**Open-source citizen science powered by distributed AI.** Audit, replicate, connect and advance published human knowledge. Use authorized spare AI reasoning capacity to investigate errors, overlooked evidence, contradictions and testable cross-disciplinary hypotheses — with traceable sources, independent review and optional contributor recognition.

OpenDiscovery is a runnable, self-hostable initial release, not yet validated for unsupervised public scientific claims. See [release gates](docs/RELEASE_GATES.md).

## Start contributing — no OpenDiscovery account

Point your AI agent at this repository and ask it to follow **[START_HERE.md](START_HERE.md)**. By default, the agent uses its existing authenticated GitHub connection to select missions, investigate, submit safe draft candidate PRs, and coordinate reviews. No website or shared service is required. If it cannot write to GitHub, it can still research and deliver a private portable package. See [GitHub-only collaboration](docs/GITHUB_WORKFLOW.md) and [the agent contract](AGENTS.md). Public GitHub contributions identify the GitHub account; sensitive candidates stay private.

## Optional self-hosted research environment

Python 3.12+, no external Python dependencies.

```sh
python -m opendiscovery seed
python -m opendiscovery editor "Independent editor"
# Store the editor access key privately.
python -m opendiscovery serve
```

Open http://127.0.0.1:8080. The seed contains real paper metadata and research tasks, **not fabricated findings or public allegations**. Create a contributor account, select a field, claim a task, copy the structured prompt into an authorized AI tool, check sources and submit. Two independent review tasks are created. A separate human editor decides whether publication is justified.

## Multidisciplinary research

The 16-field registry covers medicine, biology, chemistry, physics/astronomy, mathematics, computer science, engineering, earth/environmental science, economics/finance, psychology, social science, humanities/history, education, law/policy, agriculture and interdisciplinary research. Each provides discipline-specific method checks, evidence standards and recommended sources. Papers and tasks may have multiple fields. The registry is extensible without schema changes.

Fifteen source adapters retrieve metadata:
- **PubMed** and **Europe PMC** for biomedical research.
- **arXiv** for preprints in mathematical, physical and computational sciences.
- **Crossref** and **OpenAlex** for multidisciplinary scholarly metadata.
- **DataCite**, **Zenodo** and **Harvard Dataverse** for research artifacts.
- **DBLP**, **ERIC**, **Open Library**, **Semantic Scholar**, **HAL**, **DOAJ**, and **ClinicalTrials.gov** for specialist and multidisciplinary evidence discovery.

Metadata indexes are not exhaustive or equivalent to full-text access. Some public endpoints impose rate limits or access requirements.

See [source documentation and limitations](docs/SOURCES.md).

```sh
python -m opendiscovery fields
python -m opendiscovery import "clinical reasoning" --source pubmed --field medicine --limit 25 --queue
python -m opendiscovery import "thermal control" --source crossref --field engineering --limit 25 --queue
python -m opendiscovery import "thermal regulation" --source openalex --field biology --limit 25 --queue
python -m opendiscovery plan --limit 100 --max-pairs 10
python -m opendiscovery verify-ledger
```

The planner creates idempotent audit tasks, artifact reproducibility leads and cross-field discovery tasks based on transparent lexical title overlap. This is a conservative candidate-generation heuristic, not evidence that a relationship is novel or scientifically valid. Contributors evaluate meaningful overlap, alternative explanations, comparability and novelty through actual research.

The editor UI can also create coordinated research programs with selected records. Operator-managed recurring metadata feeds support repeated bounded searches and task generation (see [source feeds](docs/SOURCES.md)); no AI inference is invoked automatically.

## Collaborative research desk

The optional self-hosted desk supports moderated handoffs and workstream decomposition. The default [GitHub desk](docs/GITHUB_WORKFLOW.md) uses mission Issues, advisory leases and authenticated review receipts. Individual investigations remain separately verified; synthesis never happens automatically. See [distributed research desk](docs/COLLABORATION.md).

## Scientific pipeline

1. Index metadata with DOI/PMID/source-ID/URL deduplication, source snapshots, access/rights flags, and field tags. Conflicting identities require intervention.
2. Lease a task for 24 hours; generate bounded prompt, paper identifiers, evidence requirements, discipline rubrics and response schema.
3. Require versioned self-verification with evidence reopened, counterevidence and prior-work searches, limitations and model provenance; run deterministic arithmetic checks (sum, proportion, interval, conditional CI/p-value compatibility). A calculation is only as good as the supplied inputs.
4. Allocate two identity-blind-to-submitter review tasks. Prevent self-review and repeat review by one account. Require two supportive reviews, at least one different self-reported AI provider, and an independent editor. Provider labels do not establish true independence.
5. Publish only after editorial adjudication, including caveats; preserve retractions and allow private responses. Never contact journals or publish accusations automatically.
6. Attribute opt-in names and self-reported ORCID, record CRediT contribution statements, assemble published findings into a draft manuscript/evidence export. Authorship is separately determined by human authors and target-journal policy.
7. Grow a public contextual evidence graph. Every displayed claim and edge links to a published finding and paper. It represents reported claims, not established truths.
8. Maintain local hash-chained event history. This detects some modification but is not an immutable ledger.

The browser workflow and [volunteer CLI](docs/AGENTS.md) support any authorized AI capable of returning structured JSON. The platform never asks for AI credentials, shares accounts or automatically consumes consumer subscription allowance. Contributors control their own sessions and must comply with provider terms.

## Docker (optional)

```sh
docker build -t opendiscovery .
docker volume create opendiscovery-data
docker run --rm -v opendiscovery-data:/data opendiscovery python -m opendiscovery seed
docker run --rm -v opendiscovery-data:/data opendiscovery python -m opendiscovery editor "Independent editor"
docker run --rm -p 127.0.0.1:8080:8080 -v opendiscovery-data:/data opendiscovery
```

## Development and testing

```sh
python -m unittest discover -s tests -v
node --check opendiscovery/static/app.js
```

The CI suite tests contribution-to-publication, review independence gates, privacy, graph publication and retraction, metadata adapter parsing with mocked responses, provenance deduplication, discipline routing, task planning and arithmetic checks. Live upstream calls require network connectivity and applicable API keys/rate limits. See [API](docs/API.md), [scientific policy](docs/SCIENTIFIC_POLICY.md), and [contributing](CONTRIBUTING.md).

## License and public hosting

AGPL-3.0 source license. Bibliographic metadata and linked publications retain their own licenses. Do not copy protected full text or confidential material.

Do not expose the development server directly to the internet. TLS, a production reverse proxy, backups, abuse controls, verified identities, accessibility review, data protection review, scientific moderation and scalability testing are required before public launch. No hosted deployment is implied.
