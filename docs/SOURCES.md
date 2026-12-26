# Literature sources
The adapters return bounded metadata results, not full text. External APIs can change, fail or require credentials. Tests use synthetic provider-shaped responses, not live upstream connectivity. Current imports are deliberately limited to 100 records per call; operators should not interpret search results as exhaustive coverage.

| Provider | Reference | Environment configuration |
|---|---|---|
| PubMed (NCBI E-utilities) | https://www.ncbi.nlm.nih.gov/books/NBK25501/ | Optional NCBI_API_KEY; OPENDISCOVERY_CONTACT |
| Europe PMC | https://europepmc.org/RestfulWebService | None |
| Crossref | https://www.crossref.org/documentation/retrieve-metadata/rest-api/ | OPENDISCOVERY_CONTACT for polite pool |
| OpenAlex | https://help.openalex.org/api/ | OPENALEX_API_KEY where required; review provider quotas |
| arXiv | https://info.arxiv.org/help/api/user-manual.html | Respect query and rate limits; do not loop rapid calls |
| DataCite | https://support.datacite.org/docs/rest-api | Public metadata API |

A provider's access or license metadata is a claim from that provider rather than a blanket grant to copy the resource. No abstracts or full text are stored. Source records retain source ID, import date, sanitized metadata hash, license/access flags and retraction/correction flags where available. Imported tags are editorial/user-selected, not inferred ground truth.

DOI, PMID, source identifier and canonical URL are used for bounded deduplication. Revisions and different editions can materially affect conclusions; inspect version-specific URLs and preserve conflicting records for human review. Access flags can disagree across providers. Metadata snapshots are not a full text archive.

## Recurring operator-controlled metadata feeds

```sh
python -m opendiscovery feed-add "thermal control" --source crossref --field engineering --interval-hours 24
python -m opendiscovery feed-add "thermal regulation" --source openalex --field biology --interval-hours 24
python -m opendiscovery feeds
python -m opendiscovery sync
python -m opendiscovery plan --limit 100
```

Schedule `python -m opendiscovery sync` using an operator-managed scheduler (e.g. cron) on the deployment host if desired. Each due feed is leased transactionally, runs one bounded request, stores a run record, requeues on a later interval and deduplicates results/tasks. A failure is visible and retried at a bounded delay; crashed leases expire. This is repeat query monitoring, not exhaustive historical corpus acquisition or a provider-specific cursor backfill. Review query biases and provider limits. No AI inference is invoked.

## Expanded discovery sources

Nine further metadata adapters: DBLP (CS), ERIC (education), Open Library (books), Semantic Scholar (multidisciplinary), Zenodo (artifacts), HAL (repositories), ClinicalTrials.gov (registry), Harvard Dataverse (datasets), DOAJ (OA articles). Endpoints and documentation are in `opendiscovery/sources.py`. Public APIs can rate-limit or change; a trial registration is not a journal publication, and an indexed item does not guarantee legal full text.

```sh
python -m opendiscovery.research search "reading comprehension" --sources eric crossref openalex --limit 5
```

The federated search records failures and retains overlapping hits for provenance. It does not imply systematic search completeness.

### Additional sources to consult manually / integrate next

CORE (access/key requirements), OpenAIRE Graph, Unpaywall (DOI-specific OA discovery), OpenCitations (citation graph), OSF, Dryad, Figshare, bioRxiv/medRxiv (date feeds), NASA ADS, USGS, OSTI, RePEc, SSRN, World Bank/OECD statistical repositories, national archives and institutional OAI-PMH repositories. These are **not implemented adapters**. Coverage depends on discipline, language, indexing, rights and current endpoint policy. There is no single complete inventory of all openly accessible research.
