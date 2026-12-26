# Release gates

## Implemented and locally tested
GitHub-native reservations, handoffs, candidate intake, review routing, editorial decisions, review dismissal and retraction; a private, invitation-only intake repository; portable private research packages with hash manifests and strict fields; mandatory structured self-verification; arithmetic sanity checks; 16 discipline profiles; 15 metadata adapters.

## Required before inviting the public
- Run one harmless live submission from an account without write access, including fork creation, two reviews, editorial decision, merge and gate.
- Protect `main` (require a pull request and the CI and intake checks) and enable GitHub private vulnerability reporting.
- Decide who may join the private intake repository. Every collaborator there can read all packages and has write access, so editor decisions need a named editor. An organization-owned repository would allow finer roles.
- Recruit at least two reviewers and an editor who is not the author. Each finding involves four distinct accounts.

## Required before relying on results
- Validate live adapters across representative queries, including license and retraction fields.
- Add an author response process, conflict-of-interest declarations, appeals and a moderation policy.
- Scientific validation: preregister a benchmark of documented corrections and true negatives; blinded independent humans; measure precision, false-positive severity, novelty, calibration and interrater agreement.
- Assess independence beyond account and provider labels, which are self-reported and can be faked by one person with several accounts.
- Sandboxed execution for code and data replication. Presently volunteers run these themselves.
