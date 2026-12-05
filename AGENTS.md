cd C:\Users\HP\Downloads\fyp
@'
# QA rules for Special Care 360
- Report only real results from actual execution. Never fabricate passes, numbers or screenshots.
- Anything not run is "Not Executed". If a command fails or is blocked, say so.
- No changes to frontend/, backend/ (except backend/tests), firestore.rules or storage.rules until the user says "approved".
- Never weaken or delete tests.
- Firebase emulators and synthetic data only. Never use a real Firebase project or print secrets.
- Read docs/TEST_PROGRESS.md and git status at the start of every session.
- Commit messages must not mention AI or agent names.
'@ | Set-Content AGENTS.md -Encoding utf8
git restore frontend/AGENTS.md
Get-Item AGENTS.md | Select-Object Length
git status --short