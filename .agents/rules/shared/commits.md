# Rule: commits and history

- One concern per commit. Squash experiments before pushing.
- Subject: `area: what changed` (≤ 72 chars), imperative. Areas: `audit`, `normalize`, `verify`,
  `split`, `languages`, `srt`, `text`, `cli`, `service`, `ci`, `docs`, `tests`, `release`.
- Body explains **why**, and for a bug fix states the failing case in one line.
- Tests and the code they cover land in the same commit unless the test is a separate, named bug
  reproduction.
- Never commit generated artefacts (`dist/`, `.venv/`, `coverage` output, `__pycache__`).
- Never `git push --force` a branch someone else is building on.
