# QA rules for Special Care 360

Rules followed while collecting the QA testing evidence (PR #1, baseline dd5c936).

- Report only real results from actual execution. Never fabricate passes, numbers or screenshots.
- Anything not run is "Not Executed". If a command fails or is blocked, say so.
- During a QA pass, no changes to frontend/, backend/ (except backend/tests), firestore.rules or storage.rules until the change is approved.
- Never weaken or delete tests.
- Firebase emulators and synthetic data only. Never use a real Firebase project or print secrets.
- Read docs/TEST_PROGRESS.md and git status at the start of every session.
- Commit messages must not mention AI or agent names.
