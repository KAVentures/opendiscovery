# Release gates

## Implemented and locally tested
GitHub-native shared reservations, mission proposals, a leads board, a shared library of checked papers and claims, handoffs, candidate intake, review routing, editorial decisions, review dismissal and retraction; public, labelled error reports; portable research packages with hash manifests and strict fields; mandatory structured self-verification; arithmetic sanity checks; 16 discipline profiles; 15 metadata adapters.

## Required before inviting the public
- Run one harmless live submission from an account without write access, including fork creation, two reviews, editorial decision, merge and gate.
- Protect `main` (require a pull request and the CI and intake checks) and enable GitHub private vulnerability reporting.
- Agree who contacts authors before a possible error is approved, and how long they get to reply.
- Recruit at least two reviewers and an editor who is not the author. Each finding involves four distinct accounts.

## Required before relying on results
- Validate live adapters across representative queries, including license and retraction fields.
- Add an author response process, conflict-of-interest declarations, appeals and a moderation policy.
- Scientific validation: preregister a benchmark of documented corrections and true negatives; blinded independent humans; measure precision, false-positive severity, novelty, calibration and interrater agreement.
- Assess independence beyond account and provider labels, which are self-reported and can be faked by one person with several accounts.
- Sandboxed execution for code and data replication. Presently volunteers run these themselves.
