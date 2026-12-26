# HTTP API
All endpoints are under /api. Responses and POST bodies are JSON. Authenticate with an Authorization: Bearer <access-key> header. Never transmit it to any model. POST bodies are limited to 512 KB.

| Method | Path | Purpose |
|---|---|---|
| GET | overview, disciplines, sources, programs, papers?q=&discipline=, tasks?discipline=, findings, contributors, graph?q= | Public views |
| POST | register | name, public (boolean), orcid (optional); returns one-time key |
| GET | me, mine | Personal profile, tasks, private findings and related manuscripts |
| POST | privacy | name, public, orcid |
| POST | claim | id (task); returns prompt and lease |
| POST | resume | id; rotate lease secret for active task |
| POST | release | id; release a leased task |
| POST | submit | task_id, lease, result (object following packet schema) |
| POST | response | id (finding), body; private editor response |
| POST | approval | id (manuscript), roles (CRediT list), contribution, approved (draft consent) |
| GET | admin | Editor-only candidates and draft records |
| POST | admin/paper | DOI or PMID or source URL, title, optional metadata |
| POST | admin/import | query, limit, provider, disciplines, queue; bounded metadata via six adapters |
| POST | admin/task | kind, title, brief, paper_ids, optional disciplines |
| POST | admin/plan | paper_ids, max_pairs; create applicable tasks |
| POST | admin/program | title, description, disciplines, optional paper_ids |
| POST | admin/decision | id, action (publish/reject/retract), note |
| POST | admin/manuscript | title, finding_ids |
| GET | admin/export?id= | Draft JSON + Markdown, evidence, and credit statements |

A 409 indicates a state/lease/duplicate conflict. A 403 indicates an authorization error. A 400 indicates invalid evidence or payload. Task availability is not a reservation. The lease token is rotated on resume; old tokens become invalid. Do not copy lease secrets or account keys into AI prompts.

### Portable package intake

Authenticated `POST /api/submit-bundle` accepts `{"bundle": research.json object, "manifest": manifest.json object}` (subject to normal request size limit). The exact hash and self-verification are checked; a duplicate is rejected. Credit consent must match the contributor profile. Pending intake is private. Editor-only `GET /api/admin/bundles` lists pending packages; `POST /api/admin/bundle-decision` takes `id`, `action` (admit/reject), and substantive `note`. Admission transfers to the ordinary candidate pipeline atomically. It is not publication.

### Collaborative desk

Public `GET /api/desk` returns aggregate attempts and return reasons. Authenticated `POST /api/desk/next` accepts optional `discipline` and `kind`; returns a claim packet. `POST /api/desk/heartbeat` accepts task_id and lease. `POST /api/release` accepts task_id (or legacy id), optional lease, reason and structured handoff. `POST /api/desk/split` accepts task_id, rationale and two to five steps. Editor-only `GET /api/admin/coordination` lists pending handoffs/splits and blocked parents; POST endpoints `/api/admin/handoff`, `/api/admin/split` (id, action approve/reject, note) and `/api/admin/reopen-parent` (id, note) moderate the workflow. See [collaboration](COLLABORATION.md).
