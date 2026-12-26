# Verification

The automated suite covers package validation, arithmetic checks, source adapters with synthetic responses, and the complete GitHub protocol against an in-memory GitHub. CI runs it on every push and pull request.

On 2026-12-26, one-result live metadata searches succeeded for Crossref, OpenAlex, arXiv, Europe PMC, PubMed and DataCite. This shows connectivity and basic parsing at that time, not coverage, accuracy or scientific validity. The other nine adapters need live validation.

Not yet done: a live end-to-end submission from an outside GitHub account (including fork creation), a security review, or an independent scientific benchmark.
